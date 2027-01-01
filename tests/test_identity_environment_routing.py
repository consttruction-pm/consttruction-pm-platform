"""Connection tests for the visual-identity environment document.

The identity line designed five environments (Workbench, Enterprise, Scenario,
Reports and the CUBI AI surface) and they are attached to the product as one
session-gated document family under ``/identity``. These tests pin two things at
once: the new family behaves like the other workspace documents at the HTTP
boundary, and the Engineering workspace is untouched by its presence — the old
routes, the Engineering shell and the Engineering stylesheet all resolve exactly
as they did before the connection.
"""

from __future__ import annotations

import io
import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import unquote
from wsgiref.util import setup_testing_defaults

import pytest

from construction_pm.deployment.production_web import (
    IDENTITY_PATH,
    ProductionWebApp,
    StaticSite,
    _safe_next,
)
from construction_pm.deployment.workspace_routes import (
    WORKSPACE_ROUTES,
    resolve_workspace_path,
)
from construction_pm.identity_session import (
    IdentityService,
    IdentityUser,
    SQLiteIdentityStore,
    hash_password,
)

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://cubi.example.test"
SECRET = "identity-test-session-secret-0123456789"
PASSWORD = "correct horse battery staple"

IDENTITY_DOCUMENT = (
    '<!doctype html><title>CUBI Identity</title>'
    '<link rel="stylesheet" href="/identity/assets/css/app.css">'
    '<script type="module" src="/identity/bridge.js"></script>'
)
ENGINEERING_DOCUMENT = "<!doctype html><title>CUBI Workspace</title>"


class StubApi:
    def __init__(self) -> None:
        self.project_ids: tuple[str, ...] = ("p1",)

    def __call__(self, environ, start_response):
        payload = (
            {"projects": [{"project_id": pid} for pid in self.project_ids]}
            if environ["PATH_INFO"] == "/api/projects"
            else {"ok": True}
        )
        body = json.dumps(payload).encode()
        start_response(
            "200 OK",
            [("Content-Type", "application/json"), ("Content-Length", str(len(body)))],
        )
        return [body]


@pytest.fixture()
def site_root(tmp_path: Path) -> Path:
    (tmp_path / "index.html").write_text("<!doctype html><title>CUBI</title>", encoding="utf-8")
    (tmp_path / "app.html").write_text(ENGINEERING_DOCUMENT, encoding="utf-8")
    (tmp_path / "enterprise.html").write_text(
        "<!doctype html><title>CUBI Enterprise Workbench</title>", encoding="utf-8"
    )
    (tmp_path / "login.html").write_text("<!doctype html><title>CUBI Login</title>", encoding="utf-8")
    (tmp_path / "ai-workbench.html").write_text('<div id="aiw-root"></div>', encoding="utf-8")
    (tmp_path / "styles.css").write_text(":root{--cp-ink:#000}.cp-app{}", encoding="utf-8")
    # The identity mount: one document plus the design files it owns.
    (tmp_path / "identity.html").write_text(IDENTITY_DOCUMENT, encoding="utf-8")
    assets = tmp_path / "identity" / "assets"
    (assets / "css").mkdir(parents=True)
    (assets / "js").mkdir(parents=True)
    (assets / "fonts").mkdir(parents=True)
    (assets / "css" / "app.css").write_text(".cubi-app{display:grid}", encoding="utf-8")
    (assets / "js" / "app.js").write_text("export const routes = 1", encoding="utf-8")
    # Stage 2's second seam: the resolver that decides which dataset a screen reads.
    (assets / "js" / "source.js").write_text(
        'export const MODE_LIVE = "live-cubi"', encoding="utf-8"
    )
    (tmp_path / "identity" / "bridge.js").write_text("export {}", encoding="utf-8")
    (assets / "fonts" / "inter-latin.woff2").write_bytes(b"fontbytes")
    return tmp_path


@pytest.fixture()
def identity_service() -> IdentityService:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    store = SQLiteIdentityStore(connection)
    store.initialize()
    for user_id, email, roles in (
        ("user-planner", "planner@example.test", {"planner"}),
        ("user-reader", "reader@example.test", {"reader"}),
    ):
        store.upsert_user(
            IdentityUser(
                user_id=user_id,
                tenant_id="tenant-a",
                email=email,
                display_name=user_id,
                roles=frozenset(roles),
                password_hash=hash_password(PASSWORD),
            )
        )
    return IdentityService(store, csrf_secret=SECRET)


@pytest.fixture()
def app(identity_service: IdentityService, site_root: Path) -> ProductionWebApp:
    return ProductionWebApp(
        api_app=StubApi(),
        identity=identity_service,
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
    cookie: str = "",
    query: str = "",
) -> tuple[int, dict[str, list[str]], bytes]:
    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path
    environ["QUERY_STRING"] = query
    environ["wsgi.url_scheme"] = "https"
    environ["CONTENT_LENGTH"] = "0"
    environ["wsgi.input"] = io.BytesIO(b"")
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


def login(app, email: str) -> str:
    body = json.dumps({"email": email, "password": PASSWORD}).encode()
    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = "POST"
    environ["PATH_INFO"] = "/api/session"
    environ["CONTENT_TYPE"] = "application/json"
    environ["CONTENT_LENGTH"] = str(len(body))
    environ["wsgi.input"] = io.BytesIO(body)
    environ["HTTP_ORIGIN"] = ORIGIN
    environ["wsgi.url_scheme"] = "https"
    captured: dict[str, object] = {}
    app(environ, lambda status, headers: captured.setdefault("headers", headers))
    cookie_rows = [
        value
        for key, value in captured["headers"]
        if key.lower() == "set-cookie" and value.startswith("cp_session=")
    ]
    assert cookie_rows, "login did not issue a session cookie"
    return cookie_rows[0].split(";", 1)[0]


# -- the route family -------------------------------------------------------


def test_identity_joins_the_workspace_route_family() -> None:
    assert "identity" in WORKSPACE_ROUTES
    # Every existing document is still in the family, in its existing order.
    assert WORKSPACE_ROUTES[:6] == (
        "app",
        "enterprise",
        "cubi",
        "ai-workbench",
        "workbench",
        "admin",
    )


def test_rewritten_identity_paths_resolve_and_never_fall_back_to_app() -> None:
    def resolve(query: str) -> str:
        return resolve_workspace_path({"PATH_INFO": "/api/shell", "QUERY_STRING": query})

    assert resolve("__path=identity") == "/identity"
    assert resolve("__path=identity%2F") == "/identity"
    assert resolve("__path=identity%2Fenterprise") == "/identity/enterprise"
    assert resolve("__path=identity&project=p1") == "/identity"
    # An unknown segment still falls back to the Engineering entry: adding the
    # family cannot turn a bad rewrite into a path outside the workspace.
    assert resolve("__path=identity-evil") == "/app"


def test_identity_deep_link_survives_the_login_round_trip() -> None:
    assert _safe_next("/identity/") == "/identity/"
    assert _safe_next("/identity") == "/identity/"
    assert _safe_next("/identity/enterprise?project=p1") == "/identity/enterprise?project=p1"
    # Only the project id rides along, and nothing outside the family does.
    assert _safe_next("/identity/enterprise?next=//evil.test") == "/identity/enterprise"
    assert _safe_next("/identity%2F..%2F..%2Fetc") == "/workbench/"


# -- the document gate ------------------------------------------------------


def test_identity_document_requires_a_session_and_keeps_the_target(app) -> None:
    status, headers, _ = call(app, "GET", "/identity/enterprise", query="project=p1")
    assert status == 302
    location = unquote(headers["location"][0])
    assert location.startswith("/login?next=/identity/enterprise")
    assert "project=p1" in location


def test_signed_in_visitor_receives_the_identity_document(app) -> None:
    cookie = login(app, "planner@example.test")
    status, headers, body = call(app, "GET", "/identity/", cookie=cookie)
    assert status == 200
    assert headers["cache-control"] == ["no-store"]
    assert b"CUBI Identity" in body
    # The Engineering shell is never answered on an identity address, and the
    # identity document arrives without the Engineering stylesheet.
    assert b"CUBI Workspace" not in body
    assert b"/styles.css" not in body


@pytest.mark.parametrize("path", ["/identity", "/identity/", "/identity/reports"])
def test_every_identity_environment_address_serves_the_document(app, path: str) -> None:
    cookie = login(app, "planner@example.test")
    status, _, body = call(app, "GET", path, cookie=cookie)
    assert status == 200
    assert b"CUBI Identity" in body


def test_identity_enterprise_requires_the_enterprise_grant(app) -> None:
    cookie = login(app, "reader@example.test")
    status, headers, _ = call(app, "GET", "/identity/enterprise", cookie=cookie)
    assert status == 303
    assert headers["location"] == ["/workbench/"]


def test_identity_enterprise_opens_for_an_entitled_account(app) -> None:
    cookie = login(app, "planner@example.test")
    status, _, body = call(app, "GET", "/identity/enterprise", cookie=cookie)
    assert status == 200
    assert b"CUBI Identity" in body


def test_identity_shell_missing_is_reported_not_silently_engineering(tmp_path: Path, identity_service) -> None:
    (tmp_path / "index.html").write_text("<title>CUBI</title>", encoding="utf-8")
    (tmp_path / "app.html").write_text(ENGINEERING_DOCUMENT, encoding="utf-8")
    bare = ProductionWebApp(
        api_app=StubApi(),
        identity=identity_service,
        site=StaticSite(tmp_path),
        public_origin=ORIGIN,
        secure_cookies=True,
        readiness=lambda: {"status": "ready"},
    )
    cookie = login(bare, "planner@example.test")
    status, _, body = call(bare, "GET", "/identity/", cookie=cookie)
    assert status == 503
    assert json.loads(body)["code"] == "IDENTITY_SHELL_MISSING"
    assert ENGINEERING_DOCUMENT.encode() not in body


# -- the design assets ------------------------------------------------------


def test_identity_assets_are_static_files(app) -> None:
    # Design files carry no user data, so they are served like any other static
    # asset: no session, a real content type, and never the Engineering shell.
    status, headers, body = call(app, "GET", "/identity/assets/css/app.css")
    assert status == 200
    assert headers["content-type"][0].startswith("text/css")
    assert b"display:grid" in body
    status, headers, body = call(app, "GET", "/identity/bridge.js")
    assert status == 200
    assert headers["content-type"][0].startswith("text/javascript")
    # Stage 2 added one module to the family: the data-source resolver. It is an
    # ordinary static asset, served exactly like the bridge, with no route table of
    # its own — its reads go to the /api addresses the platform already serves.
    status, headers, body = call(app, "GET", "/identity/assets/js/source.js")
    assert status == 200
    assert headers["content-type"][0].startswith("text/javascript")
    assert b"CUBI Workspace" not in body
    status, headers, _ = call(app, "GET", "/identity/assets/fonts/inter-latin.woff2")
    assert status == 200
    assert headers["content-type"] == ["font/woff2"]


def test_identity_asset_traversal_cannot_escape_the_web_root(app, tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.css"
    outside.write_text("body{color:red}", encoding="utf-8")
    status, _, _ = call(app, "GET", "/identity/..%2F..%2Foutside.css")
    assert status == 404


# -- engineering is untouched ----------------------------------------------


def test_engineering_routes_still_resolve_to_the_engineering_shell(app) -> None:
    cookie = login(app, "planner@example.test")
    for path in ("/app", "/app/", "/app/activities/"):
        status, _, body = call(app, "GET", path, cookie=cookie)
        assert status == 200, path
        assert b"CUBI Workspace" in body, path


def test_engineering_stylesheet_is_untouched_by_the_identity_mount(app) -> None:
    status, headers, body = call(app, "GET", "/styles.css")
    assert status == 200
    assert b"--cp-ink" in body
    assert b".cubi-app" not in body
    assert headers["content-type"][0].startswith("text/css")


# -- the deployment staging -------------------------------------------------


def test_vercel_config_maps_the_identity_family_to_the_shell() -> None:
    config = json.loads((ROOT / "apps" / "web" / "vercel.json").read_text(encoding="utf-8"))
    rewrites = {entry["source"]: entry["destination"] for entry in config["rewrites"]}
    assert rewrites["/identity"] == "/api/shell?__path=identity"
    assert rewrites["/identity/"] == "/api/shell?__path=identity/"
    assert rewrites["/identity/:path*"] == "/api/shell?__path=identity/:path*"
    assert rewrites["/identity/:path*/"] == "/api/shell?__path=identity/:path*"
    # Existing Engineering routes are unchanged by the additions.
    assert rewrites["/app"] == "/api/shell?__path=app"
    assert rewrites["/app/:path*"] == "/api/shell?__path=app/:path*"
    no_store = {
        entry["source"]: [item["value"] for item in entry["headers"]]
        for entry in config["headers"]
    }
    assert "no-store" in no_store["/identity"]
    assert "no-store" in no_store["/identity/"]


def test_build_scripts_stage_the_identity_document_and_assets() -> None:
    runtime_stage = (ROOT / "apps" / "web" / "scripts" / "prepare-vercel-runtime.mjs").read_text(
        encoding="utf-8"
    )
    assert '"identity.html"' in runtime_stage
    assert 'join(webRoot, "identity")' in runtime_stage

    root_build = (ROOT / "scripts" / "vercel_build.sh").read_text(encoding="utf-8")
    assert "apps/web/identity.html" in root_build
    assert "apps/web/identity/." in root_build

    pages_build = (ROOT / "apps" / "web" / "scripts" / "assemble-pages-site.mjs").read_text(
        encoding="utf-8"
    )
    assert 'join(root, "identity")' in pages_build


def test_mounted_identity_files_match_the_reviewed_design_deliverable() -> None:
    """The mount is the reviewed document, its design files and its two seams.

    Only the two deployment-level edits are allowed in the document: absolute
    asset addresses and the connection bridge tag. No environment file,
    stylesheet or font was rewritten. Stage 2 added two modules of its own —
    ``bridge.js`` for the carried context and ``assets/js/source.js`` for the
    dataset a screen reads — and neither one is a copy of a design file.
    """
    mounted = ROOT / "apps" / "web" / "identity.html"
    document = mounted.read_text(encoding="utf-8")
    assert IDENTITY_PATH + "/assets/css/app.css" in document
    assert IDENTITY_PATH + "/bridge.js" in document
    # The environments never load the Engineering sheet or bundle.
    assert "/styles.css" not in document
    assert "main.bundle.js" not in document
    for asset in (
        "identity/assets/css/tokens.css",
        "identity/assets/css/app.css",
        "identity/assets/css/engineering.css",
        "identity/assets/js/app.js",
        "identity/assets/js/data.js",
        "identity/assets/js/source.js",
        "identity/assets/fonts/inter-latin.woff2",
        "identity/assets/fonts/vazirmatn-arabic.woff2",
        "identity/tokens/cubi.design-tokens.json",
        "identity/assets/brand/cubi-platform-logo-primary.svg",
    ):
        assert (ROOT / "apps" / "web" / asset).is_file(), asset

    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    # The resolver is a seam rather than a renamed copy of the sample module: it names
    # both datasets it chooses between, and its reads address the endpoint family the
    # measured contract documents. It loads nothing of the Engineering sheet or bundle.
    assert '"identity-sample-set"' in resolver
    assert '"live-cubi"' in resolver
    for address in ("/api/session", "/api/projects", "p6/earned-value", "/api/enterprise/"):
        assert address in resolver, address
    # Stage 5 lands the fifth visual environment; map item 21 adds the resources pool, map item 22 the
    # activity schedule, map item 23 the WBS hierarchy, map item 25 the Gantt track, item 26 the network, item
    # 27 the cost family and item 28 the calendars register, each a data id reached through a tab. The pin
    # carries the whole bound list rather than a count: a surface leaves the sample set only when its own
    # leg is written.
    assert 'BOUND_ENVIRONMENTS = ["enterprise", "scenario", "reports", "assistant", "workbench", "resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"]' in " ".join(
        resolver.split()
    )
    # Engineering is not in the list above, and cannot be: only seven of its tabs are bound, which is what
    # the per-tab resolver below is for.
    assert 'BOUND_TABS = { engineering: ["resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"] }' in " ".join(resolver.split())
    assert 'const BOUND_ENVIRONMENTS = ["enterprise", "scenario", "reports", "assistant", "workbench", "resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"]' in resolver
    # The two lists that must move together: the resolver's and the Workbench card's.
    bridge = (ROOT / "apps" / "web" / "src" / "identity-environments.ts").read_text(
        encoding="utf-8"
    )
    live = bridge.split("export const IDENTITY_LIVE_ENVIRONMENTS", 1)[1].split("];", 1)[0]
    for environment in ("enterprise", "scenario", "reports", "assistant", "workbench"):
        assert f'"{environment}"' in live, environment
    assert live.count('"') == 10, "the card list carries exactly the five identities, nothing extra"
    assert '"resources"' not in live, (
        "the served environment card still names five environments: the sixth bound surface is one tab "
        "inside Engineering, and relabelling the environment would claim its other nine tabs too"
    )
    assert "/styles.css" not in resolver
    assert "main.bundle.js" not in resolver
    # The bound side of the seam is empty of the sample module: the file that renders the four
    # Enterprise/Scenario/Reports/Assistant environments reads the resolver and the copy table, and
    # imports nothing from ``data.js``. That is the checkable form of "bound".
    screens = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(
        encoding="utf-8"
    )
    assert "data.js" not in screens, "no bound screen may import the labelled sample module"
    # The Workbench lives in ``screens-core.js``, which also renders the Engineering prototype
    # screens, so the file as a whole keeps its ``data.js`` import. The bound Workbench block is
    # pinned separately below: it reads the resolver, and names no sample dataset at all.


def test_workbench_screen_reads_the_bound_routes_and_prints_only_served_values() -> None:
    """The bound Workbench reads the four routes that already answer for a session, and prints
    nothing the prototype authored.

    Measured on the composed runtime: ``/api/projects`` answers five register rows,
    ``/api/session/portfolio`` answers ``cubi-portfolio-selection.v1``, ``workbench/context`` answers
    ``cubi-ai-workbench.v1`` and ``/risks`` answers fifteen rows under ``p6-risk-api.v1``. No route
    serves an agenda, a pinned-project list or a next-action queue — ``tasks``, ``milestones``,
    ``news``, ``decisions`` and ``p6/layouts`` answer 404 ``ROUTE_NOT_FOUND`` — so those prototype
    blocks are deleted rather than relabelled, and their absence is pinned here and in the witness.
    """
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    whole_screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(
        encoding="utf-8"
    )
    # Only the Workbench block: the Engineering screens below it are the untouched prototype.
    screen = whole_screen.split("============================== Workbench", 1)[1].split(
        "============================== Engineering", 1
    )[0]
    printed = re.sub(r"/\*.*?\*/", "", screen, flags=re.S)
    # The workbench block only: the shell's actor section lives below it and is censused in
    # ``test_shell_chip_paints_the_served_actor_and_holds_no_invented_person``, so the chip's two
    # GETs are not counted as reads this screen makes.
    work = resolver.split("============================== workbench binding", 1)[1].split(
        "============================== the shell's actor", 1
    )[0]
    work_printed = re.sub(r"/\*.*?\*/", "", work, flags=re.S)
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(
        encoding="utf-8"
    )

    # The reads are exactly the four the screen paints, and each one is a GET of a measured route.
    reads = sorted(
        (m[0] or m[1]) for m in re.findall(r'readJson\(`([^`]+)`\)|readJson\("([^"]+)"\)', work_printed)
    )
    assert reads == sorted([
        "${base}/risks", "${base}/workbench/context", "/api/projects", "/api/session/portfolio",
    ]), reads
    assert 'const base = `/api/projects/${encoded(projectId)}`' in work_printed
    for address in ("/api/projects", "/api/session/portfolio", "workbench/context", "/risks"):
        assert address in resolver, address
    for contract in ("cubi-ai-workbench.v1", "cubi-portfolio-selection.v1", "p6-risk-api.v1"):
        assert contract in resolver, contract
    # The context is mapped by the assistant's own mapper rather than a second field list, so one
    # change to ``cubi-ai-workbench.v1`` cannot be painted twice in two shapes.
    assert "assistantContextModel(contextRead.payload, projectId)" in " ".join(work.split())
    assert work.count("function assistantContextModel") == 0
    # A route that was never measured is not called: the agenda, the pinning list and the
    # next-action queue have no server behind them.
    for absent in ("/tasks", "/milestones", "/news", "/decisions", "p6/layouts", "calendar-exceptions"):
        assert absent not in work_printed, absent

    # Every section the resolver reports has exactly one addressable place in the document.
    keys = re.findall(r'WORKBENCH_SECTION_KEYS = \[([^\]]*)\]', " ".join(resolver.split()))[0]
    sections = [key.strip().strip('"') for key in keys.split(",") if key.strip()]
    assert sections == ["context", "studios", "register", "portfolio", "risks"], sections
    for section in sections:
        assert f'data-wb-section="{section}"' in screen, section
    assert screen.count("data-wb-section=") == len(sections), screen.count("data-wb-section=")

    # The screen's only data source is the resolver.
    screens_other = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(
        encoding="utf-8"
    )
    source_imports = re.findall(r'import \{([^}]*)\} from "\./source\.js";', whole_screen)
    assert any(
        "workbenchView" in chunk and "workbenchSections" in chunk for chunk in source_imports
    ), source_imports
    for sample in (
        "wbsNodes", "resourceHistogram", "activityCodeSets", "udfDefs", "activityDetails",
        "calendars", "resources", "roles", "project.", "scenario.", "reports.", "DEMO_DATA_DATE",
    ):
        assert sample not in printed, f"the bound workbench reads no sample dataset ({sample})"

    # What the prototype authored is gone, not re-labelled: the greeting, the timed agenda, the
    # pinned fleet, the impact-sorted actions and the invented money/percentage pulse.
    for invented in (
        "Northwind Rail", "Harbour Water", "Metro Line", "Coastal Flood", "Airport Terminal",
        "Hydrogen Plant", "Sara", "D. Whitfield", "PRJ-24", "Pinned", "Selected by you",
        "Sorted by impact", "Next actions", "Always on", "At risk", "On track", "Overrun",
        "Reports due", "EMEA", "demo-toast", "09:30", "11:00", "14:00", "45m", "90m", "€", "%",
        "2.1", "4 / 6", "412.8",
    ):
        assert invented not in printed, invented
    # Nothing here is computed: a figure, a percentage or a duration derived in the browser would be
    # a claim no route made.
    for derived in ("toFixed(", "Math.round", "Math.floor", "reduce(", "new Date(", "Date.parse"):
        assert derived not in printed, derived

    # Controls: a register row opens the live workspace, a refusal re-asks, and both are routed.
    assert 'data-action="open-live-project"' in printed
    assert 'href="#/engineering/activities"' in printed
    for case in ("open-live-project", "source-retry"):
        assert f'case "{case}"' in app, case
    assert 'if (name === "workbench" && workbenchState().status === "idle") loadWorkbench();' in " ".join(
        app.split()
    )
    assert 'else if (state.route.name === "workbench") loadWorkbench({ force: true });' in " ".join(
        app.split()
    )
    # One section-frame primitive for the whole family, hoisted so the fifth binding does not
    # duplicate the refusal markup the other four already print.
    assert "export function dataState" in whole_screen
    assert "function dataState" not in screens_other
    assert 'healthBadge, dataState } from "./screens-core.js"' in screens_other


def test_workbench_copy_is_translated_in_both_bundles() -> None:
    """The Workbench's own chrome exists in English and Persian, and no key prints raw."""
    i18n = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(
        encoding="utf-8"
    )
    bundles = i18n.split("export function t(", 1)[0]
    en, fa = bundles.split("  fa: {", 1)
    en = en.split("  en: {", 1)[1]
    for key in (
        "wb.liveNote", "wb.due", "wb.dueMore", "wb.dueEmpty", "wb.register", "wb.registerSub",
        "wb.registerMore", "wb.checkout", "wb.portfolioEmpty", "wb.contextEmpty", "wb.pulseNote",
        # The switch's own five: a control that writes needs its pending, accepted and refused
        # sentences in both bundles, or a refusal would print a key instead of the route's code.
        "wb.groupLabel", "wb.groupHint", "wb.groupPending", "wb.groupOk", "wb.groupRefused",
    ):
        assert en.count(f'"{key}"') == 1, key
        assert fa.count(f'"{key}"') == 1, key
    # The invented strings have no entry to fall back on, in either language.
    for gone in ("wb.greeting", "wb.resume", "wb.agenda1", "wb.projects", "wb.nextActions",
                 "wb.action1", "wb.pulseOnTrack", "wb.envProjects", "proj.nwx", "proj.updated"):
        assert f'"{gone}"' not in bundles, gone


def test_scenario_screen_reads_the_scenario_service_and_no_invented_arithmetic() -> None:
    """The bound Scenario screen is limited to what the scenario routes answer.

    Measured on ``src/construction_pm/http/scenario_routes.py``: the reads are
    ``menu-state``, the detail reflection, ``reflections``, ``copy-baselines``,
    ``source-links`` and ``merge/history``; the only writes offered are the platform's
    own reflection create and its dry-run merge preview. A real merge is deliberately
    not wired, because it writes to the source project.
    """
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    whole_screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(
        encoding="utf-8"
    )
    # Only the Scenario block is under test; the Enterprise heatmap has a server risk
    # level of its own, which is a different read and a different claim.
    screen = whole_screen.split("============================== Scenario", 1)[1].split(
        "============================== Reports", 1
    )[0]
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(
        encoding="utf-8"
    )
    for address in (
        "scenario/menu-state",
        "scenario/reflections",
        "scenario/copy-baselines",
        "scenario/source-links",
        "scenario/merge/history",
        "scenario/merge/preview",
    ):
        assert address in resolver, address
    # The dry-run is the only merge call the resolver makes, and it is a POST.
    merge_paths = re.findall(r"scenario/merge[a-z/]*", resolver)
    assert sorted(set(merge_paths)) == ["scenario/merge/history", "scenario/merge/preview"], merge_paths
    # The prototype's invented assumption arithmetic is gone from both halves.
    for invented in ("riskScore", "peakCrew", "assumptionDays", "scenarioMetrics"):
        assert invented not in screen, invented
    # Every control the screen offers is routed to a platform call.
    for action in ("scenario-refresh", "scenario-create", "scenario-preview"):
        assert f'data-action="{action}"' in screen, action
        assert f'case "{action}"' in app, action
    assert 'data-action="assumption"' not in screen
    assert 'case "apply-scenario"' not in app


def test_served_witness_reads_the_scenario_sections_it_claims() -> None:
    """The browser acceptance leg is pinned to the same section keys the resolver builds.

    The witness may only assert on a section it can address, and it must compare the
    painted screen with a direct read of the same routes rather than with a fixture of
    its own — otherwise a green witness would prove nothing about the service.
    """
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(
        encoding="utf-8"
    )
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    witness = (ROOT / "apps" / "web" / "e2e" / "preview-e2e.mjs").read_text(encoding="utf-8")
    keys = re.findall(r'SCENARIO_SECTION_KEYS = \[([^\]]*)\]', " ".join(resolver.split()))[0]
    sections = [key.strip().strip('"') for key in keys.split(",") if key.strip()]
    assert len(sections) == 7 and "merge" in sections and "link" in sections, sections
    for section in sections:
        assert f'data-scn-section="{section}"' in screen, section
    assert screen.count("data-scn-section=") == len(sections), screen.count("data-scn-section=")
    journey = witness.split("async function runIdentityScenarioJourney", 1)[1].split(
        "async function runIdentityReportsJourney", 1
    )[0]
    # The journey exists, runs on the served runtime, and re-reads the gating route.
    assert "await runIdentityScenarioJourney(identityPage, baseUrl);" in witness
    for address in ("/api/projects/", "scenario/menu-state", "scenario/copy-baselines", "scenario/reflections"):
        assert address in journey, address
    # A closed control is proven closed by the absence of a request, not by its styling.
    assert "window.fetch = function" in journey
    assert 'method !== "GET"' in journey


def test_reports_screen_reads_the_earned_value_model_and_prints_only_served_values() -> None:
    """The bound Reports document is limited to the reads the platform answers, and every
    printed figure is the string a read sent rather than a number the browser arrived at.

    Measured on the composed runtime: the project's own ``p6/baselines`` and
    ``p6/financial-periods`` rows state what a measure is taken against, the two earned-value
    routes take one request shape each, ``p6/wbs`` is the only thing that names a rollup, and
    ``GET …/reports`` answers ``reports: []``, so an export has nothing to run.
    """
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    whole_screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(
        encoding="utf-8"
    )
    # Only the Reports block is under test; the sample copy the comment above it names is the
    # history of what was deleted, and the bound AI block has its own test below.
    screen = whole_screen.split("============================== Reports", 1)[1].split(
        "============================== AI Assistant", 1
    )[0]
    printed = re.sub(r"/\*.*?\*/", "", screen, flags=re.S)
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(
        encoding="utf-8"
    )
    for address in (
        "p6/financial-periods",
        "p6/earned-value",
        "p6/earned-value/periods",
        "p6/activity-period-actuals",
        "p6/expenses",
        "reports/catalogue",
        "workbench/context",
    ):
        assert address in resolver, address
    flat = " ".join(resolver.split())
    # One request shape serves both measures, so the series cannot drift from the snapshot.
    assert "{ ...request, contract_version: EVM_PERIOD_CONTRACT }" in flat
    # A currency is sent only where the project's own cost records agree on one.
    assert "currencies.length === 1" in flat
    # The export is a definition run, and with no definition the resolver refuses before it asks.
    assert "NO_REPORT_DEFINITION" in flat
    assert "period_earned_value_available" in resolver
    # The exact server answer stays addressable on the painted document: the KPI tile carries it.
    assert 'data-served="${esc(value)}"' in screen
    # The prototype's authored report is gone, not re-labelled. Its currency sign and its
    # headline figures are the ones the witness also refuses to see painted.
    for invented in (
        "Sara Ahmadi",
        "D. Whitfield",
        "PM-100",
        "ME-500",
        "October 2026",
        "Guideway",
        "PRJ-2401",
        "SC-03",
        "7.58",
        "€",
    ):
        assert invented not in printed, invented
    assert "renderCharts" not in printed
    assert ".slice(0, 1)" not in printed
    # Every control the document offers is routed to a platform call.
    for action in ("rep-refresh", "rep-export", "rep-print", "rep-period"):
        assert f'data-action="{action}"' in screen, action
    for case in ("rep-refresh", "rep-export", "rep-print"):
        assert f'case "{case}"' in app, case
    assert 'el.matches(\'[data-action="rep-period"]\')' in app


def test_assistant_screen_reads_the_workbench_routes_and_prints_only_served_values() -> None:
    """The bound Assistant document asks only the routes that answer a sentence, and every field it
    paints is a member of one of those answers rather than a line the prototype wrote.

    Measured on the composed runtime: ``workbench/context`` names the actor, the two permissions and
    the studios the workbench mounts, ``workbench/command`` turns a typed sentence into a plan and
    its own refusal code, ``ai/actions/proposals`` serves the runtime ledger, and
    ``ai/assistant/turn`` answers 503 ``AI_ASSISTANT_NOT_CONFIGURED`` because the preview never sets
    ``CUBI_AI_ENABLED`` — so the turn frame prints that literal code instead of an answer.
    """
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    whole_screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(
        encoding="utf-8"
    )
    # The bound AI block only. The Workbench screen that stage 5 bound lives in screens-core.js,
    # not in this file, so this slice cannot reach authored Workbench copy from either side.
    screen = whole_screen.split("============================== AI Assistant", 1)[1].split(
        "============================== Settings", 1
    )[0]
    printed = re.sub(r"/\*.*?\*/", "", screen, flags=re.S)
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(
        encoding="utf-8"
    )
    for address in (
        "workbench/context",
        "workbench/command",
        "ai/assistant/turn",
        "ai/actions/proposals",
    ):
        assert address in resolver, address
    # One contract per read, because a screen that paints a contract's members has to know which
    # contract answered.
    for contract in ("cubi-ai-workbench.v1", "ai-assistant-turn.v1", "ai-action-runtime.v1"):
        assert contract in resolver, contract
    flat = " ".join(resolver.split())
    # The turn route's own caps are met before it is asked, so a long session is not answered by a
    # rejection the document would then have to explain.
    assert "kept.length < MAX_TURN_HISTORY" in flat
    assert ".slice(0, 4000)" in flat
    assert "MAX_TURN_HISTORY_CHARS" in flat
    assert "command.slice(0, MAX_TURN_MESSAGE)" in flat
    # A correlation id is a request token only: the plan card prints the one the server echoed back.
    assert "correlation_id: correlationId" in flat
    assert "correlationId: payload.correlation_id || null" in flat
    assert "plan.correlationId" in printed
    assert "exchange.correlationId" not in printed
    # Two codes are the client's own observation and are named as such, never dressed as platform
    # answers: an unexpected contract_version, and a turn asked without the revision it requires.
    assert '"CONTRACT_MISMATCH"' in flat
    assert '"NO_PROJECT_REVISION"' in flat
    # The exact server answer stays addressable on the painted document: the surface rows carry it.
    assert 'data-served="${esc(value == null ? "" : String(value))}"' in screen
    # What the prototype authored is gone, not re-labelled. These are the strings the witness also
    # refuses to see painted.
    for invented in (
        "Sara Ahmadi",
        "D. Whitfield",
        "PM-100",
        "ME-500",
        "October 2026",
        "Guideway",
        "PRJ-2401",
        "SC-03",
        "A240",
        "Guardrails",
        "Sources",
        "Verified",
        "€",
        "7.58",
    ):
        assert invented not in printed, invented
    # Nothing here is computed: a figure, a percentage or a duration derived in the browser would be
    # a claim no route made.
    for derived in ("toFixed(", "Math.round", "Math.floor", "reduce("):
        assert derived not in printed, derived
    # Every control the document offers is routed to a read, to a refusal, or to the resolver.
    for action in (
        "ai-submit",
        "ai-question",
        "ai-clear",
        "ai-compact",
        "open-assistant-page",
        "close-assistant",
        "source-retry",
    ):
        assert f'data-action="{action}"' in screen, action
    # A refused read offers to be re-asked, and only the newest exchange does: the shared frame
    # prints the literal server code, so the block below never re-words a refusal. Stage 5 hoisted
    # that one frame primitive into ``screens-core.js`` for all five environments to share, so the
    # markup is pinned there and the import is pinned here.
    frame_source = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(
        encoding="utf-8"
    )
    assert 'retryAction: "ai-retry"' in screen
    assert 'healthBadge, dataState } from "./screens-core.js"' in whole_screen
    assert "const retry = section.retryable && retryAction" in frame_source
    assert 'esc(section.code || "SOURCE_UNAVAILABLE")' in frame_source
    assert 'data-action="${esc(retryAction)}"' in frame_source
    for case in ("ai-question", "ai-retry", "ai-clear"):
        assert f'case "{case}"' in app, case
    assert 'closest(\'[data-action="ai-submit"]\')' in app
    assert "askAssistant(value, { lang: state.lang })" in app


def test_served_witness_reads_the_reports_sections_it_claims() -> None:
    """The Reports browser leg is pinned to the section keys the resolver builds, and to the
    string comparison that keeps it from rounding its own way into a passing figure.
    """
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(
        encoding="utf-8"
    )
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    witness = (ROOT / "apps" / "web" / "e2e" / "preview-e2e.mjs").read_text(encoding="utf-8")
    keys = re.findall(r'REPORT_SECTION_KEYS = \[([^\]]*)\]', " ".join(resolver.split()))[0]
    sections = [key.strip().strip('"') for key in keys.split(",") if key.strip()]
    assert len(sections) == 7 and "meta" in sections and "definitions" in sections, sections
    for section in sections:
        assert f'data-rep-section="{section}"' in screen, section
    assert screen.count("data-rep-section=") == len(sections), screen.count("data-rep-section=")
    journey = witness.split("async function runIdentityReportsJourney", 1)[1].split(
        "async function runIdentityAssistantJourney", 1
    )[0]
    assert "await runIdentityReportsJourney(identityPage, baseUrl);" in witness
    for address in (
        "/p6/financial-periods",
        "/p6/earned-value",
        "/reports/catalogue",
        "/workbench/context",
        "/p6/activity-period-actuals",
    ):
        assert address in journey, address
    # The leg asks the same routes the document asked, and it asks them with the document's
    # own bodies: nothing here is answered by a fixture.
    assert "window.__repCalls" in journey
    assert 'call.method === "POST"' in journey
    # Comparison is on served strings, so a rounded figure cannot pass as the read's answer.
    assert "data-served" in journey
    assert ".title" in journey
    # A written request would change the project the register is read from.
    assert 'method === "PUT"' in journey or '"PUT"' in journey


def test_served_witness_reads_the_assistant_sections_it_claims() -> None:
    """The Assistant browser leg is pinned to the section keys the resolver builds, to the request
    shapes the two sentence routes parse, and to the refusal the turn route states for itself.
    """
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(
        encoding="utf-8"
    )
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    witness = (ROOT / "apps" / "web" / "e2e" / "preview-e2e.mjs").read_text(encoding="utf-8")
    keys = re.findall(r'ASSISTANT_SECTION_KEYS = \[([^\]]*)\]', " ".join(resolver.split()))[0]
    sections = [key.strip().strip('"') for key in keys.split(",") if key.strip()]
    assert sections == ["head", "studios", "plan", "turn", "proposals"], sections
    for section in sections:
        assert f'data-ai-section="{section}"' in screen, section
    # A section the resolver does not build may not be claimed by a screen, or witnessed either.
    assert set(re.findall(r'data-ai-section="([a-z]+)"', screen)) == set(sections)
    journey = witness.split("async function runIdentityAssistantJourney", 1)[1].split(
        "async function runIdentityWorkbenchJourney", 1
    )[0]
    assert "await runIdentityAssistantJourney(identityPage, baseUrl);" in witness
    # The leg is exported beside the other three, because a leg no harness can import is a leg
    # nothing counts: the export block, not just the call site, is the contract.
    assert "runIdentityAssistantJourney," in witness
    for address in (
        "/workbench/context",
        "/workbench/command",
        "/ai/assistant/turn",
        "/ai/actions/proposals",
        "/preview/health",
    ):
        assert address in journey, address
    # The leg reads the preview's own AI configuration instead of setting one, and compares the
    # painted turn frame with the code and status the route sent for the document's own body.
    assert "turn_surface_composed" in journey
    assert "health.enabled" in journey
    assert "asked.turn_frame" in journey
    assert "turnCall.status" in journey
    # Comparison is on served strings, and on the shapes the server validates.
    assert "data-served" in journey
    assert "commandBody.correlation_id" in journey
    assert "expected_revision" in journey
    assert "Array.isArray(turnBody.history)" in journey
    # An approval control would be a write surface this page was never given.
    assert "approval_controls === 0" in journey
    # The leg itself sends nothing: every request it compares is one the document made.
    assert 'method: "POST"' not in journey, "the assistant leg may not write through the platform"
    for other_family in ("/p6/", "/scenario/", "CUBI_AI_ENABLED: "):
        assert other_family not in journey, other_family


def test_served_witness_reads_the_workbench_sections_it_claims() -> None:
    """The Workbench browser leg is pinned to the section keys the resolver builds, to the four
    routes it may read, and to the rule that its target comes from the platform rather than from a
    project id this file could have typed.
    """
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(
        encoding="utf-8"
    )
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    witness = (ROOT / "apps" / "web" / "e2e" / "preview-e2e.mjs").read_text(encoding="utf-8")
    keys = re.findall(r'WORKBENCH_SECTION_KEYS = \[([^\]]*)\]', " ".join(resolver.split()))[0]
    sections = [key.strip().strip('"') for key in keys.split(",") if key.strip()]
    assert sections == ["context", "studios", "register", "portfolio", "risks"], sections
    for section in sections:
        assert f'data-wb-section="{section}"' in screen, section
    # A section the resolver does not build may not be claimed by a screen, or witnessed either.
    assert set(re.findall(r'data-wb-section="([a-z]+)"', screen)) == set(sections)
    journey = witness.split("async function runIdentityWorkbenchJourney", 1)[1].split(
        "async function runIdentityPortfolioGroupJourney", 1
    )[0]
    assert "await runIdentityWorkbenchJourney(identityPage, baseUrl);" in witness
    # The leg is exported beside the other four, because a leg no harness can import is a leg
    # nothing counts: the export block, not just the call site, is the contract.
    assert "runIdentityWorkbenchJourney," in witness
    for address in (
        '"/api/projects"',
        '"/api/session/portfolio"',
        "/workbench/context",
        '"/risks"',
        '"/api/session"',
    ):
        assert address in journey, address
    # The witnessed project is chosen from the register and the risk census the platform answered,
    # so no project id authored in this file can be what the leg compares against.
    assert "risk_register_census" in journey
    assert "candidates.census.find" in journey
    assert "CUBI-REF" not in journey, "the workbench leg may not name a project of its own"
    # The read census is closed and complete: nothing outside the four routes, and each of them read.
    assert "readAllowed" in journey
    assert "outside.length === 0" in journey
    assert "reads.some((name) => pattern.test(name.split(\"?\")[0]))" in journey
    # Resource timing has no method, so the no-write rule needs its own counter, installed before the
    # document exists and taken back once the tally is read. Pinned here: a leg that loses the injection
    # would still pass its path census and start claiming a read-only load it never measured.
    assert "Page.addScriptToEvaluateOnNewDocument" in journey
    assert "Page.removeScriptToEvaluateOnNewDocument" in journey
    assert "loadWrites.length === 0" in journey
    # The shell's chip read is split off before either census runs, and the split rather than a widened
    # allowlist is what keeps the ban closed: pinned both ways, so an edit that admits the catalogue
    # route into ``readAllowed`` or that drops ``screenReadsOnly`` fails here instead of in CI.
    assert "const screenPaths = screenReadsOnly(loadPaths);" in journey
    assert "screenPaths.every(isAllowedRead)" in journey
    allowlist = journey.split("const readAllowed = [", 1)[1].split("];", 1)[0]
    assert "enterprise" not in allowlist, "a screen allowlist may not admit the shell's catalogue read"
    # The leg itself sends nothing: every request it compares is one the document made.
    assert 'method: "POST"' not in journey, "the workbench leg may not write through the platform"
    # Comparison is on served strings, so a rounded or authored figure cannot pass as the read.
    assert "data-served" in journey
    assert "attr(row.querySelector(\".wb-agenda__time\"), \"data-served\")" in journey
    assert "JSON.stringify(card.served) === JSON.stringify([row.domain, row.revision, row.checkout])" in journey
    # The caps the leg compares are the resolver's own, stated here so a moved constant is noticed.
    for constant in ("MAX_WORKBENCH_ROWS = 6", "MAX_WORKBENCH_DUE = 4"):
        assert constant in " ".join(resolver.split()), constant
    assert "WB_ROW_CAP = 6" in journey and "WB_DUE_CAP = 4" in journey
    # An answered landing screen has no refusal frame to click, and the leg states that instead of
    # simulating one: the reload is witnessed by re-entering the document for another project.
    assert "state_boxes === 0" in journey
    assert "retry_controls === 0" in journey
    assert "second.project === other" in journey
    # The refusal and emptiness shapes are still witnessed, because they are answers too.
    assert "frame_code === null" in journey
    assert "server's own code instead of rows" in journey
    # Nothing the prototype authored survives, and no dictionary key leaks onto the page.
    assert "Next actions" in journey and "sample set" in journey
    assert "no unresolved dictionary key reaches the page" in journey
    # The screen is read-only, and no other environment family is this leg's business.
    assert 'method: "POST"' not in journey, "the workbench leg may not write through the platform"
    for other_family in ("/p6/", "/scenario/", "/ai/assistant/turn", "/ai/actions/", "CUBI_AI_ENABLED"):
        assert other_family not in journey, other_family
    # A painted row must be a real address, and the document must stay inside the identity family
    # until that exit is witnessed; both responsive and Persian halves read the same served values.
    assert 'location.pathname === "/app"' in journey
    assert "390px viewport" in journey
    assert 'document.documentElement.dir === "rtl"' in journey

    # The half of the per-environment rule that used to rest on this document moved with the
    # binding, exactly as it moved off /identity/ai in stage 4. The Enterprise leg now witnesses
    # the closed set from the module the served document imports, so no leg has to claim an
    # unbound identity environment that this build no longer has.
    enterprise = witness.split("async function runIdentityEnterpriseJourney", 1)[1].split(
        "async function runIdentityScenarioJourney", 1
    )[0]
    assert 'await import("/identity/assets/js/source.js")' in enterprise
    assert ("the browser's own bound list must be the five visual environments plus the seven tab ids the register, "
            in enterprise), "map item 28 widens the bound list this leg asserts on, and its sentence has to say so"
    assert '"the schedule, the hierarchy, the track, the logic, the costs and the calendars add: "' in enterprise, "the message must name all seven reads it now counts"
    assert 'lastBound.modes["portfolio-board"] === lastBound.mode_sample' in enterprise
    assert "the fifth identity environment states its live read" in enterprise
    assert "identity-sample-set" not in enterprise, "no identity document is unbound in this build"


def test_served_witness_switches_the_portfolio_group_it_reads() -> None:
    """The group leg is the identity family's only write, so it is pinned harder than a read leg.

    The map's open item said a switching unit has to bring the route's own refusal codes with it, so
    the pins below are about exactly that: the verb and member the leg may send, the reads it owes
    afterwards, the served values it compares the paint against, the literal code a refusal has to
    reach the page in, and the fact that it leaves the session holding the group it was found on.
    """
    witness = (ROOT / "apps" / "web" / "e2e" / "preview-e2e.mjs").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(
        encoding="utf-8"
    )
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(
        encoding="utf-8"
    )
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    leg = witness.split("async function runIdentityPortfolioGroupJourney", 1)[1].split(
        "async function waitForHttp", 1
    )[0]
    # Called last in the identity profile, because the legs above must be witnessed against the
    # selection they find, and exported beside them: an unimported leg is a leg nothing counts.
    assert "await runIdentityPortfolioGroupJourney(identityPage, baseUrl);" in witness
    assert "runIdentityPortfolioGroupJourney," in witness
    # Nothing about the contract is authored here: the key, the counts and the group list are taken
    # from the answer the selection route gives before the leg writes to it.
    assert "cubi-portfolio-selection.v1" in leg
    assert "opened.groups.find" in leg
    assert "opened.visible.filter" in leg
    for authored in ("CUBI-REF", "industrial", "infrastructure", '"all"'):
        assert authored not in leg, authored
    # One write per choice, on the route the pulse already reads, carrying only its documented member.
    assert 'JSON.stringify({ portfolio_key: target.key })' in leg
    assert 'JSON.stringify({ portfolio_key: "" })' in leg
    assert "portfolio_key: opened.current" in leg
    assert "writes.length === 1" in leg
    assert 'chosen[0].method === "POST"' in leg
    # A successful choice is followed by the whole screen being asked again, never patched locally.
    assert "rereads.every(isAllowedPath)" in leg
    assert "/api/projects/${encodeURIComponent(projectId)}/workbench/context" in leg
    assert "/api/projects/${encodeURIComponent(projectId)}/risks" in leg
    # The tally needs its own counter, installed before the document and taken back after it: a leg
    # that lost the injection would still pass every path census above.
    assert "Page.addScriptToEvaluateOnNewDocument" in leg
    assert "Page.removeScriptToEvaluateOnNewDocument" in leg
    assert "loadWrites.length === 0" in leg
    # The load census splits the shell's people read through the harness helper instead of widening its
    # own allowlist: a leg that absorbed the chip route would pass the census while proving nothing about
    # the screen, so the split is required and the route is banned from the leg's own list.
    assert "screenReadsOnly(loadCalls" in leg, "the load census must split the shell read the harness way"
    assert "/api/enterprise/users" not in leg, "the group leg may not name the chip route in its own allowlist"
    assert "legCalls.filter((call) => call.method !== \"GET\").length === 3" in leg
    # Every comparison is a served value: the register the route answers, the rows the screen prints,
    # and the pulse cells that must survive the choice for it to stay reversible.
    assert "served.current === target.key" in leg
    assert "served.persisted === true" in leg
    assert "JSON.stringify(served.visible) === JSON.stringify(expected)" in leg
    assert "after.cards.length === Math.min(served.visible.length, WB_ROW_CAP)" in leg
    assert "JSON.stringify(after.pulse) === JSON.stringify(before.pulse)" in leg
    assert "after.cards.length < before.cards.length" in leg
    # The refusal half of the map's condition: the route's literal code, read off the served
    # attribute, and a refusal that spends no read and stores nothing.
    assert 'refusal.action_served === "PORTFOLIO_REQUEST_INVALID"' in leg
    assert "refusedWindow.length === 1" in leg
    assert "refusal.select_value === target.key" in leg
    # Restoring is witnessed by the route and the register, not only by the click.
    assert "restored.current === opened.current" in leg
    assert "JSON.stringify(restored.visible) === JSON.stringify(opened.visible)" in leg
    assert "JSON.stringify(restoredPaint.cards) === JSON.stringify(before.cards)" in leg
    # The page is still clean: no skeleton, no leaked dictionary key, no console error, no exception.
    assert "after.skeletons === 0" in leg
    assert "no unresolved dictionary key reaches the page after the switch" in leg
    assert "newConsoleErrors.length === 0" in leg
    assert "the group switch must throw no page exception" in leg
    # The control the leg drives is the served list, routed to the resolver's own write.
    assert 'data-action="wb-group"' in screen
    assert 'selectPortfolioGroup(el.value || null);' in app
    assert "export async function selectPortfolioGroup" in resolver
    # A write note belongs to the load it was answered on, so re-entering the document clears it.
    assert "action: null" in resolver


def test_no_existing_document_references_the_identity_family() -> None:
    """Style isolation, proven on the shipped documents.

    The identity theme is scoped to its own document: none of the pre-existing
    surfaces loads an identity stylesheet, module or font, so the connection
    cannot repaint Engineering, Enterprise or the public site.
    """
    for name in (
        "app.html",
        "index.html",
        "enterprise.html",
        "ai-workbench.html",
        "login.html",
    ):
        document = (ROOT / "apps" / "web" / name).read_text(encoding="utf-8")
        assert "/identity" not in document, name
        assert "identity/assets" not in document, name
        assert "bridge.js" not in document, name

    # The Engineering stylesheet gained no identity rule, and the identity sheet
    # owns none of the workspace's ``--cp-`` token namespace.
    styles = (ROOT / "apps" / "web" / "styles.css").read_text(encoding="utf-8")
    assert "--cubi-font-ui" not in styles
    identity_sheet = (ROOT / "apps" / "web" / "identity" / "assets" / "css" / "app.css").read_text(
        encoding="utf-8"
    )
    assert "--cp-" not in identity_sheet


def test_shell_chip_paints_the_served_actor_and_holds_no_invented_person() -> None:
    """The account chip in the shell chrome is bound to the session, not authored.

    Measured on the composed runtime: ``GET /api/session`` answers ``user_id``, ``tenant_id``,
    ``roles`` and ``expires_at`` and no display name
    (``construction_pm/http/project_lifecycle_routes.py:1988``), while the name the platform keeps
    for a user is the enterprise catalogue's ``display_name``, seeded as ``display_name or user_id``
    (``construction_pm/enterprise_workbench_http.py:264``). The chip repeats that same fallback, so
    the prototype's person has no route left to be painted through: the document carries empty
    slots, the read carries two GETs, and every printed member is one of those two answers.
    """
    document = (ROOT / "apps" / "web" / "identity.html").read_text(encoding="utf-8")
    chip = document.split('<button class="user-chip"', 1)[1].split("</button>", 1)[0]
    for slot in ('data-actor="initials"', 'data-actor="name"', 'data-actor="role"'):
        assert slot in chip, slot
    # An empty avatar is the unresolved state; a two-letter monogram is a claim about a person.
    assert 'data-actor="initials"></span>' in chip
    for invented in ("Sara Ahmadi", "Project Controls", "CUBI EMEA"):
        assert invented not in document, invented

    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(
        encoding="utf-8"
    )
    topbar = app.split("============================== Topbar controls", 1)[1].split(
        "============================== Boot", 1
    )[0]
    printed = re.sub(r"/\*.*?\*/", "", topbar, flags=re.S)
    for invented in ("Sara Ahmadi", "Project Controls", "CUBI EMEA", "ai.role", "preparedBy"):
        assert invented not in printed, invented
    # Every member the sheet prints is one the actor read returned, and the sheet reads the same
    # object the chip paints, so the two can never name different people.
    assert "identityActorState()" in printed
    for served in ("actor.userId", "actor.tenantId", "actor.roles", "actor.displayName"):
        assert served in printed, served
    # The chip is an account surface, so it no longer borrows the sample project as its own.
    assert "project.id" not in printed
    boot = app.split("============================== Boot", 1)[1]
    assert "loadIdentityActor().then(paintActorChip)" in boot
    assert "function paintActorChip()" in app
    assert 'chip.dataset.actorStatus = actor.status' in app

    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(
        encoding="utf-8"
    )
    # Cut where the section ends, not where the file does: a later unit appends its own section
    # below the shell's, and a marker-to-EOF slice charges that section's tokens to the chip.
    tail = resolver.split("============================== the shell's actor", 1)[1]
    block = re.split(r"\n/\* ={16,} ", tail, maxsplit=1)[0]
    # The bound has to bite: the write this screen does not make exists in the file and lives
    # below the boundary. Erasing the section fails the reads above; widening the slice fails here.
    below = tail[len(block) :]
    assert "postJson" in below, "the chip census must bound the block, not lose the write"
    flat = " ".join(block.split())
    # Two reads, both already mounted, and neither of them a write.
    assert 'readJson("/api/session")' in flat
    assert 'readJson("/api/enterprise/users", { limit: 200 })' in flat
    assert block.count("readJson(") == 2
    assert "postJson" not in block
    assert '"cubi-enterprise-users.v1"' in flat
    # The fallback is the platform's own, and it is stated rather than hidden.
    assert '"session-user-id"' in flat
    assert '"enterprise-users"' in flat
    assert '"ACTOR_NOT_IN_CATALOGUE"' in flat
    assert '"CONTRACT_MISMATCH"' in flat
    # Initials render a stored name; an identifier never becomes a monogram.
    assert 'initials: stored ? initialsOf(stored) : ""' in flat
    # A session that refuses blocks the chip instead of dressing it in a placeholder identity.
    assert 'status: "blocked"' in flat

    i18n = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(
        encoding="utf-8"
    )
    bundles = i18n.split("export function t(", 1)[0]
    en, fa = bundles.split("  fa: {", 1)
    en = en.split("  en: {", 1)[1]
    for key in ("common.account", "common.tenant", "common.roles", "common.identityNote"):
        assert en.count(f'"{key}"') == 1, key
        assert fa.count(f'"{key}"') == 1, key
    # The assistant's role was the human's role on this sheet; with the binding it has no entry
    # to fall back on in either language.
    assert '"ai.role"' not in bundles

    # And the served witness carries the shell: every per-screen read census splits this one GET out
    # rather than admitting it, and the Enterprise leg witnesses the painted chip itself, so the split
    # is paid for and the shell has a CI carriage beside its locally-run harness.
    witness = (ROOT / "apps" / "web" / "e2e" / "preview-e2e.mjs").read_text(encoding="utf-8")
    assert "const SHELL_ACTOR_PATH = /^\\/api\\/enterprise\\/users$/;" in witness
    assert witness.count("screenReadsOnly(") >= 5, witness.count("screenReadsOnly(")
    enterprise = witness.split("async function runIdentityEnterpriseJourney", 1)[1].split(
        "async function runIdentityScenarioJourney", 1
    )[0]
    assert 'chip.name === chip.served.display_name' in enterprise
    assert 'chip.role === chip.served.roles.join(" · ")' in enterprise
    assert "identity shell chip paints the actor the two routes named" in enterprise
    for invented in ("Sara Ahmadi", "Project Controls Lead", "CUBI EMEA", "NWX-2"):
        assert invented in enterprise, invented


def test_scripted_over_cap_register_case_exists_and_both_caps_agree() -> None:
    """Item 18 is closed by a scripted case, so the case is pinned too: what it plants, what it
    refuses, and the two caps it leans on. The bounding bites in both directions, because the block
    is cut at the next section banner and that banner's own code is then refused *inside* the block
    — a slice that swallowed the chip section would fail rather than certify a wider file.
    """
    suite = (ROOT / "apps" / "web" / "identity-source.test.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    witness = (ROOT / "apps" / "web" / "e2e" / "preview-e2e.mjs").read_text(encoding="utf-8")
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(
        encoding="utf-8"
    )
    block = suite.split("the register's over-cap branch", 1)[1].split("the shell's actor chip", 1)[0]
    assert "actorSession(" not in block, "the over-cap block may not swallow the chip section"
    assert "const WB_REGISTER" in suite, "the served fixture the extra rows are cloned from"
    # The branch is taken, and the numbers that state it are the route's own.
    assert "capRegister(3)" in block and "registerCount, 8" in block
    assert "registerTruncated, true" in block
    assert block.count("registerTruncated, true") == 2, block.count("registerTruncated, true")
    assert "the over-cap branch is taken and stated, not hidden" in block, "the primary assert names its reason"
    assert "seven.view.registerTruncated, true" in block, "the seven-row cut is named separately"
    assert 'view.register.map((row) => row.projectId)' in block
    assert 'eight.slice(0, 6).map((row) => row.project_id)' in block
    assert 'data-action="open-live-project"' in block
    assert 'for (const cut of ["CUBI-CAP-002", "CUBI-CAP-003"])' in block
    assert 'faNote.includes("8")' in block and 'faNote.includes("6")' in block
    # The boundary, both ways: exactly the cap is not a cut, and one row over is.
    assert "capRegister(1)" in block and "capRegister(2)" in block
    assert "registerTruncated, false" in block
    assert "the cap is a cap, not a rounding" in block
    # A refusal may not borrow the truncation note: it saw nothing to cut.
    assert "registerStatus: 503" in block
    assert "PROJECTS_UNAVAILABLE" in block
    # The planted rows travel the route the screen reads, through the fixture's own knob.
    assert "registerRows || WB_REGISTER" in suite
    assert "? { projects: registerRows || WB_REGISTER }" in suite
    # Both caps are the same measured number, and neither file quietly moves it.
    assert "const MAX_WORKBENCH_ROWS = 6;" in resolver
    assert witness.count("const WB_ROW_CAP = 6;") == 2, witness.count("const WB_ROW_CAP = 6;")
    flat_map = " ".join(map_doc.split())
    assert "has still never been *witnessed*" in flat_map, "item 18 keeps the served gap open"
    assert "cannot drift apart" in flat_map

def test_scripted_enterprise_cap_statement_and_the_dictionary_that_shadowed_it() -> None:
    """Item 19 closes on two halves, so both are pinned: the scripted over-cap cases, and the dictionary the
    truncation sentence reads from. The collision made that branch unprovable twice over - a cut nobody had
    reached, and a sentence keyed to a variable no call site sends - so the durable guard here is the census
    (no key declared twice in either bundle, and every placeholder the sentence asks for supplied by the one
    call site) rather than a message about one key. Item 20 was appended after this section, so both the suite
    slice and the map slice are bounded on their lower end as well: a census that runs to the end of the file
    would certify item 19 from item 20's wording, which is the same scoping failure item 19's own control
    caught against item 18.
    """
    suite = (ROOT / "apps" / "web" / "identity-source.test.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    screens = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(encoding="utf-8")
    i18n = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(encoding="utf-8")
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(
        encoding="utf-8"
    )

    block = suite.split("the Enterprise register's cap statement", 1)[1].split(
        "the KPI card's own denominator", 1
    )[0]
    assert "the KPI card's own denominator" not in block, "item 19's suite slice stops at item 20's banner"
    assert "wb.registerMore" not in block, "the Enterprise block may not swallow the Workbench cases"
    assert "MAX_WORKBENCH_ROWS" not in block, "the workbench cap is item 18's business, not this section's"
    # What is planted, and the two numbers that must differ.
    assert "const ENT_CAP = 12;" in block, "the suite names the client cap it measures against"
    assert "entRegisterCase(12)" in block
    assert "view.reads.register, 14" in block, "register is the route's own size, not the rows kept"
    assert "view.reads.projects, ENT_CAP" in block
    assert "view.reads.truncated, true" in block
    assert "view.rows.length, ENT_CAP" in block
    assert "view.reads.answered, 1" in block, "the cut says nothing about which rows earned value"
    # The cut precedes the fan-out, so the dropped rows are unread rather than merely unshown.
    assert "paths.filter((p) => p.includes(id)).length, 0" in block
    assert "`/api/projects/${row.project_id}/p6/baselines`" in block, "kept rows are answered, not lost"
    assert "CUBI-ECAP-11" in block and "CUBI-ECAP-12" in block
    assert "CUBI-ECAP-01" in block and "CUBI-ECAP-10" in block
    # The painted table is the route's first twelve, in the served order.
    assert 'data-action="open-live-project" data-code="' in block
    assert "rows.slice(0, ENT_CAP).map((r) => r.project_id)" in block
    # And the printed sentence is the dictionary's own, filled: no brace word reaches the document.
    assert 'assert.equal(/\\{\\w+\\}/.test(noteEn), false' in block
    assert 'noteEn.includes("register has 14 projects")' in block
    assert 'noteEn.includes("the first 12 are read")' in block
    assert "assert.notEqual(noteEn, noteFa," in block, "the Persian page carries the Persian sentence"
    # The boundary, both ways: twelve is whole, thirteen is a cut.
    assert "entRegisterCase(10)" in block and "entRegisterCase(11)" in block
    assert "at.view.reads.truncated, false" in block
    assert "over.view.reads.truncated, true" in block
    assert "at.noteEn.includes" in block, "nothing cut means nothing stated"
    # A refusal may not borrow the truncation sentence: it saw no register to cut.
    assert "registerStatus: 503" in block and "state.view, null" in block
    assert '"PROJECTS_UNAVAILABLE"' in block

    # The resolver keeps the two counts apart on purpose, and the suite's cap is its cap.
    assert "const MAX_REGISTER_ROWS = 12;" in resolver
    assert "const rows = allRows.slice(0, MAX_REGISTER_ROWS);" in resolver
    assert "register: rows.length" in resolver, "register is read from the uncut array"
    assert "truncated: rows.length > MAX_REGISTER_ROWS" in resolver
    assert block.count("const ENT_CAP = 12;") == 1

    # One call site, and every placeholder the surviving sentence asks for is what it sends.
    calls = [line for line in screens.splitlines() if "ent.readsTruncated" in line]
    assert len(calls) == 1, len(calls)
    sent = set(re.findall(r"(\w+): view\.reads\.\w+", calls[0]))
    assert sent == {"register", "projects"}, sorted(sent)

    bundles = i18n.split("export function t(", 1)[0]
    en_body, fa_body = bundles.split("  fa: {", 1)
    en_body = en_body.split("  en: {", 1)[1]
    for name, body in (("en", en_body), ("fa", fa_body)):
        keys = re.findall(r'^\s+"([^"]+)":', body, re.M)
        dupes = sorted({key for key in keys if keys.count(key) > 1})
        assert not dupes, (name, dupes)
        assert body.count('"ent.readsTruncated"') == 1, name
        raw = re.search(r'^\s+"ent\.readsTruncated": "([^"]+)"', body, re.M).group(1)
        asked = set(re.findall(r"\{(\w+)\}", raw))
        assert asked, name
        assert asked <= sent, (name, sorted(asked - sent))

    # The map claims are read from item 19's own block: "has still never been *witnessed*" is item 18's
    # sentence too, and item 20 repeats it for its own card, so a census over the whole document - or even over
    # everything below item 19's title - would certify item 19 from somebody else's wording.
    tail = map_doc.split("19. **The Enterprise cap statement", 1)[1]
    assert "20. **The register-counting KPI card" in tail, "item 19's lower boundary has to exist to be cut at"
    item = " ".join(tail.split("20. **The register-counting KPI card", 1)[0].split())
    assert "18. **The register's over-cap branch" not in item, "item 19's slice may not reach back into item 18"
    assert "20. **The register-counting KPI card" not in item, "nor forward into item 20"
    assert "Register capped at {max} projects for this load." in item, "item 19 quotes what the collision printed"
    assert "counts the whole register" in item, "and keeps the KPI divergence registered rather than repaired"
    assert "has still never been *witnessed*" in item, "the served half stays open for item 19 too"


def test_the_painted_kpi_basis_states_the_denominator_the_cap_creates() -> None:
    """Item 20's product change is one comparison in one card and one tooltip argument. That is small enough to
    get right by accident, so the pin refuses the accident from four directions: the dictionary pair exists in
    both bundles and is declared once each; the call site actually hands t() the variables the sentence asks
    for; the basis switch and the truncation flag are the *same* comparison, so a future edit cannot move one
    without the other going red; and item 20's own map block still says the two halves it owes - that the
    basis is scripted rather than served, and that a `title` is hover-only rather than a disclosure.
    """
    suite = (ROOT / "apps" / "web" / "identity-source.test.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    screens = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(encoding="utf-8")
    i18n = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(encoding="utf-8")
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(
        encoding="utf-8"
    )

    # The suite slice: item 20's own block, bounded below by nothing (it is the last section) and above by the
    # item-19 banner, so the cases counted here cannot be item 19's.
    block = suite.split("the KPI card's own denominator", 1)[1]
    assert "the Enterprise register's cap statement" not in block, "item 20's slice may not swallow item 19"
    assert "entRegisterCase(12)" in block and "entRegisterCase(10)" in block and "entRegisterCase(11)" in block
    assert 'active.value, "14"' in block, "the unit keeps the card's number and changes only its claim"
    assert 'basisVars, { register: 14, projects: 12 }' in block
    assert 'titles[0].title.includes("12 read")' in block
    assert 'assert.notEqual(faTitles[0].title, titles[0].title' in block
    assert 'titles[0].title, "From your project register"' in block, "inert inside the cap is asserted, not assumed"

    # One basis slot in the whole surface, and it sends what the sentence asks for. Measured across every file
    # that paints a KPI card, because item 20's claim is about the surface rather than one module: three sites
    # print `class="card kpi"`, one of them carries a tooltip, and a slot that silently gained a second author
    # would let the basis be filled in one place and left literal in another.
    core = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    slots = [line for line in screens.splitlines() if 'class="card kpi"' in line]
    titled = [line for line in screens.splitlines() if 'class="card kpi" title=' in line]
    assert len(slots) == 2, len(slots)
    assert len(titled) == 1, len(titled)
    assert 'class="card kpi"' in core and 'class="card kpi" title=' not in core, "the Workbench cards state no basis"
    assert "t(L, k.basisKey, k.basisVars)" in titled[0], "a tooltip built without the vars prints its own braces"

    # Both bundles declare the pair exactly once, ask for the same two variables, and keep the plain basis plain.
    bundles = i18n.split("export function t(", 1)[0]
    en_body, fa_body = bundles.split("  fa: {", 1)
    en_body = en_body.split("  en: {", 1)[1]
    for name, body in (("en", en_body), ("fa", fa_body)):
        keys = re.findall(r'^\s+"([^"]+)":', body, re.M)
        dupes = sorted({key for key in keys if keys.count(key) > 1})
        assert not dupes, (name, dupes)
        assert body.count('"ent.kpiBasisRegisterTruncated"') == 1, name
        assert body.count('"ent.kpiBasisRegister"') == 1, name
        raw = re.search(r'^\s+"ent\.kpiBasisRegisterTruncated": "([^"]+)"', body, re.M).group(1)
        assert set(re.findall(r"\{(\w+)\}", raw)) == {"register", "projects"}, (name, raw)
        plain = re.search(r'^\s+"ent\.kpiBasisRegister": "([^"]+)"', body, re.M).group(1)
        assert "{" not in plain, (name, plain)

    # The switch and the flag are one decision written three times over two objects; pin the count, not just the
    # presence, because a fourth copy is how a card and a note start disagreeing.
    assert resolver.count("rows.length > MAX_REGISTER_ROWS") == 3, resolver.count("rows.length > MAX_REGISTER_ROWS")
    assert 'basisKey: rows.length > MAX_REGISTER_ROWS ? "ent.kpiBasisRegisterTruncated" : "ent.kpiBasisRegister"' in resolver
    assert "basisVars: rows.length > MAX_REGISTER_ROWS ? { register: rows.length, projects: mapped.length } : null" in resolver
    assert "truncated: rows.length > MAX_REGISTER_ROWS" in resolver, "item 19's flag keeps its own literal"

    # Item 20's map block, bounded: the title above and the section boundary below.
    tail = map_doc.split("20. **The register-counting KPI card", 1)[1].split(
        "## 5. The data contract the screens bind to", 1
    )[0]
    assert "19. **The Enterprise cap statement" not in tail, "item 20's slice may not reach back into item 19"
    item = " ".join(tail.split())
    assert "hover-only" in item, "the tooltip is not sold as a visible disclosure"
    assert "scripted, never served" in item, "and the served half stays open in words"
    assert "90fda1bf0" in map_doc, "the header books #2874's landing, which is what this unit's map edit is for"
    assert "item 19's collision in a different slot" in item, "the class the unit belongs to is named in its own block"
    # Every source.js and i18n.js coordinate here carries this unit's insertions: item 23 appended a resolver to
    # source.js and 138 lines to i18n.js, and each number was read back at the position it moved to rather than
    # shifted blind (the pre-rebase head's content at 2352 is that tree's at 2354, 2449/2451, 2469/2471, 2254/2256, 1743/1745,
    # and the dictionary key `i18n.js:893` fa is the tree's `i18n.js:1031`). The route coordinates are in a file
    # this unit never opened, so they keep their numbers. Item 25 then inserted four lines above the actor read in
    # source.js and 220 more into i18n.js, so the six moved numbers below are the map's own as this tree carries
    # them: 2655-2741 to 2659-2745, 2752 to 2756, 2772-2779 to 2776-2783, 2557 to 2561, 1745 to 1749, the `t()`
    # lookup at 1246 to 1466, and the fa shadowing key at 1031 to 1251. The map carries each re-pointed value, so
    # the pin follows the document instead of freezing an older head's arithmetic: unit 26 put 132 dictionary
    # rows above 1466 and 1251, item 27 put 114 more above them, so the pair the map carries here is 1712 and
    # 1497 and the loop asserts those. Neither unit added a line to this file above the loop.
    for coord in ("source.js:2659-2745", "source.js:2756", "source.js:2776-2783", "source.js:2561",
                  "source.js:1749", "i18n.js:1712", "i18n.js:151", "i18n.js:1497",
                  "project_lifecycle_routes.py:11438", "project_lifecycle_routes.py:11589",
                  "project_lifecycle_routes.py:11645", "project_lifecycle_routes.py:12217"):
        assert coord in map_doc, f"{coord} is a coordinate this unit's insertions moved and re-measured"
    assert "eighteen lines stale" in item, "and the drift the census found stays written down"


def test_resources_tab_reads_the_resource_register_and_prints_only_served_values() -> None:
    """Map item 21: Engineering's Resources tab becomes the first surface bound inside an environment that
    stays sample, so the pin has to hold two things apart at once. The screen may read only the three
    routes the register answers, and the live label may reach only the tab that reads them.

    Measured on the composed runtime, for ``CUBI-REF-001``: ``p6/resources`` answers 40 rows under
    ``p6-resource-api.v1``, ``p6/resource-assignments`` answers 240 rows under
    ``p6-resource-read-api.v1``, ``p6/resource-spreads`` answers **404 ``ROUTE_NOT_FOUND``**, ``?limit=3``
    on the pool still answers 40 rows, and an anonymous session is refused with 401 ``SESSION_REQUIRED``
    while planner and viewer are not - so the tab claims no permission state either.
    """
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    whole_screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(encoding="utf-8")

    # The per-tab mode: seven tabs of Engineering are bound - the register (item 21), the schedule (item 22),
    # the hierarchy (item 23), the track (item 25), the network (item 26), the cost family (item 27) and the
    # calendars register (item 28) - and nothing else about that environment changes. The list is carried
    # whole so an eighth tab can only join it by rewriting this pin.
    assert 'const BOUND_TABS = { engineering: ["resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"] };' in resolver
    assert "if (tab && (BOUND_TABS[environment] || []).includes(tab)) return environmentDataMode(tab);" in resolver
    assert "if (environment === \"resources\") return resources;" in resolver

    # The three reads, in the routes' own names, plus the two contracts the screen was written against.
    for address in ("p6/resources", "p6/resource-assignments", "p6/resource-spreads"):
        assert address in resolver, address
    for contract in ('"p6-resource-api.v1"', '"p6-resource-read-api.v1"'):
        assert contract in resolver, contract
    flat = " ".join(resolver.split())
    # The pool is the spine: an answerless pool blocks the screen instead of painting assignments alone.
    assert "if (!poolRead.ok) return failResources(poolRead.error);" in flat
    # Nothing is asked for that the route would ignore, and the sums are said to be sums.
    assert "p6/resources?limit" not in flat
    assert "assignmentsWithoutPoolRow" in resolver
    assert "dataDate: null," in resolver

    # The screen slice: renderResources only, bounded below by the Costs screen it hands over to.
    screen = whole_screen.split("export function renderResources", 1)[1].split("export function renderCosts", 1)[0]
    printed = re.sub(r"/\*.*?\*/", "", screen, flags=re.S)
    for frame in ("dataState(L, sections.pool", "dataState(L, sections.assignments", "dataState(L, sections.usage"):
        assert frame in screen, frame
    assert "resourcesView()" in screen and "resourcesSections()" in screen
    assert "eng.resColUnitsCalc" in screen and "eng.resColCostCalc" in screen, "the computed columns name themselves"
    assert "data-res-usage" in screen, "the refused curve keeps a place on the page"
    assert "data-res-provenance" in screen, "and the read census is printed rather than held in a comment"

    # The sample pool is not reachable from this screen any more, in the imported names or the helpers.
    for sample in ("resBook(", "roleDefs", "resourceAssignments", "resourceShifts", "DEMO_DATA_DATE",
                   "DEFAULT_RESOURCE_PRICE_PER_UNIT", "DEFAULT_PROJECT_CALENDAR", "RES_TYPE_LABEL",
                   "lineChart(", "money("):
        assert sample not in printed, f"{sample}: a bound screen cannot read the shipped sample or draw an invented curve"
    for action in ('data-action="res-add"', 'data-action="res-modify"', 'data-action="res-delete"',
                   'data-action="undo"', 'data-action="res-gran"', 'data-action="res-goto-activity"'):
        assert action not in screen, f"{action}: a read surface does not offer this write"
    assert screen.count("eng.resWritesLocked") == 3, "the three write controls are refused with a reason, not removed"

    # Wiring: the tab loads on entry, retries only itself, and the shell chip follows the tab.
    assert "surfaceMode(state.route.name, state.route.sub) === MODE_LIVE" in app
    assert 'if (name === "engineering" && state.route.sub === "resources" && resourcesState().status === "idle") loadResources();' in app
    assert 'state.route.name === "engineering" && state.route.sub === "resources") loadResources({ force: true })' in app
    assert 'const served = (resourcesView() || {}).rows || [];' in app, "a selection is accepted only for a row the register answered"


def test_the_bound_resources_copy_is_translated_in_both_bundles() -> None:
    """Every label the bound screen prints exists in both bundles, and no sentence asks for a variable
    its call site does not send: an unfilled ``{parent}`` reaching the document is the same class of
    defect as an invented number, and this unit ships six keys that take one."""
    i18n = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    en = i18n.split("  en: {", 1)[1].split("  fa: {", 1)[0]
    fa = i18n.split("  fa: {", 1)[1].split("\n};", 1)[0]
    slice_ = screen.split("export function renderResources", 1)[1].split("export function renderCosts", 1)[0]
    keys = sorted(set(re.findall(r'"(eng\.res[A-Za-z0-9_]+|state\.retry)"', slice_)))
    assert keys, "the bound screen reads its copy from the bundle"
    for key in keys:
        assert f'"{key}"' in en, f"{key} missing from the English bundle"
        assert f'"{key}"' in fa, f"{key} missing from the Persian bundle"
    for key in keys:
        raw = re.search(r'"%s": "([^"]*)"' % re.escape(key), en)
        if not raw:
            continue
        asked = set(re.findall(r"\{(\w+)\}", raw.group(1)))
        if not asked:
            continue
        sent = re.findall(r't\(L, "%s", \{([^}]*)\}' % re.escape(key), slice_)
        assert sent, f'{key} asks for {sorted(asked)} but the screen never passes variables'
        supplied = set(re.findall(r"(\w+):", " ".join(sent)))
        assert asked <= supplied, f"{key} asks for {sorted(asked)}, the call site sends {sorted(supplied)}"


def test_served_resources_witness_reads_the_routes_and_frames_it_claims() -> None:
    """Item 21 is the one unit of this line whose central claim can only be witnessed on a served runtime.

    Items 18-20 were proven with scripted transports, which is enough when the claim is about an answer. This
    claim is about a *refusal* — `p6/resource-spreads` is 404 on this composition — and a fixture can be written
    to refuse anything, so the proof is a browser leg. An unpinned leg is not evidence: it can stop comparing
    and still print a green line. This pin reads the leg and refuses that, in both directions — the leg may only
    address routes the resolver actually reads and frames the screen actually publishes, its target must come
    from the served register, and the three measurements that each cost a red run on the way to green (the
    frozen load census, the body-level error code, the tab-boundary selectors) must still be in the file.
    """
    witness = (ROOT / "apps" / "web" / "e2e" / "identity-resources-pool.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    sample = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "data.js").read_text(encoding="utf-8")

    # It boots through the shared harness and stamps its report with the head it ran against, so a green leg
    # can never be quoted as evidence for some other tree.
    assert 'import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";' in witness
    assert 'import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";' in witness
    assert "await ensurePreview(baseUrl, log)" in witness
    assert "stampWitnessReport(report, scenarios)" in witness
    assert "head = gitHead()" in witness
    assert 'if (report.status !== "passed") process.exitCode = 1;' in witness, "a red leg must be a red run"

    # Routes: the leg reads exactly what the resolver reads. The set is taken from the leg rather than
    # searched for one string at a time, because the same route is named twice in it (once to render, once to
    # probe) and a pin that only needs one copy to exist lets a renamed half of the leg through.
    for route in ("/p6/resources", "/p6/resource-assignments", "/p6/resource-spreads"):
        assert f"readJson(`${{base}}{route}`)" in resolver, route
    legs = set(re.findall(r'"/p6/(resource[a-z-]*)"', witness))
    assert legs == {"resources", "resource-assignments", "resource-spreads"}, legs
    assert "RP-READS-three-routes-were-asked" in witness
    assert "RP-READS-no-extra-pool-route" in witness
    assert 'const POOL_CONTRACT = "p6-resource-api.v1";' in witness
    assert 'const ASSIGN_CONTRACT = "p6-resource-read-api.v1";' in witness
    assert "p6-resource-api.v1" in resolver and "p6-resource-read-api.v1" in resolver

    # Frames: every selector the leg reads is one the bound screen publishes, so a deleted note or a renamed
    # row class fails here instead of silently shrinking the leg to a fetch test.
    for selector in ("tr.res-row", "[data-res-usage]", "[data-res-provenance]"):
        assert selector in witness, selector
    assert 'class="res-row' in screen and "data-res-usage" in screen and "data-res-provenance" in screen

    # The refusal is compared against the answer's own body. The first served run read the code off the
    # envelope, was red, and was wrong: `send()` builds `{ok, status, error}` and the platform's code sits on
    # the JSON body, so the leg has to name `body?.code` to be comparing anything.
    assert "read.truth.spreads.body?.code" in witness
    assert "read.truth.spreads.code" not in witness, "the code is on the answer's body, not the envelope"
    assert "RP-REFUSAL-section-code" in witness
    assert "RP-REFUSAL-not-sold-as-retryable" in witness
    assert "RP-REFUSAL-pool-still-painted" in witness

    # The project is picked by probing the served register for a pool that answers rows on the measured
    # contract, so no id authored in this file can be what the leg agrees with.
    assert 'fetch("/api/projects"' in witness
    assert "RP-ENTRY-the-answering-pool-is-on-the-measured-contract" in witness
    assert "CUBI-REF" not in witness, "the witness may not name a project of its own"

    # The load census is frozen when the document paints. Without the split the harness's own `?limit=3`
    # probe — the request that proves the route ignores a limit — is counted as one of the screen's reads,
    # which is the second red run.
    assert "loadCensus = requests.slice();" in witness
    assert "RP-READS-the-probe-belongs-to-the-harness" in witness
    assert "RP-READS-limit-was-not-asked-for" in witness

    # The ban list is the shipped sample pool, checked against the file that authors it: a name nothing writes
    # anywhere is a check that cannot fail, and so proves nothing about the bound screen.
    invented = re.findall(r"^const INVENTED = \[([^\]]*)\]", witness, re.M)[0]
    names = [n.strip().strip('"') for n in invented.split(",") if n.strip()]
    assert len(names) >= 5, names
    for name in names:
        assert name in sample, f"{name} is banned by the witness but authored nowhere, so the ban never bites"

    # The tab boundary is witnessed from both sides, on selectors the sibling tab really paints — the leg
    # first waited on `tr[data-act]` and `.eng-sub`, which that screen does not publish, and timed out. Map
    # item 22 bound the activities tab, item 25 the gantt route, item 26 relationships and item 28 the
    # calendars register, so the sample sibling now is progress; checking any of the bound tabs here would
    # ask a served screen to prove it is sample.
    assert '"#/engineering/resources"' in witness and '"#/engineering/progress"' in witness
    assert '"#/engineering/activities"' not in witness, \
        "the resources leg no longer has an activities tab to call sample"
    assert '"#/engineering/gantt"' not in witness, \
        "map item 25 binds the gantt route, so this leg may not call it the sample side"
    assert '"#/engineering/relationships"' not in witness, \
        "map item 26 binds the relationships route, so this leg may not call it the sample side"
    assert '"#/engineering/costs"' not in witness and '"#/engineering/calendars"' not in witness, \
        "map items 27 and 28 bind the costs tab and the calendars register, so a sibling leg has to pick an unbound tab for its sample side"
    assert 'querySelectorAll(".detail-table tbody tr")' in witness, \
        "the leg must wait on what the sibling tab publishes"
    assert 'querySelectorAll(".rel-page-table tbody tr")' not in witness, \
        "the authored link table map item 26 deleted cannot be waited on"
    assert 'querySelectorAll("tr.row-activity")' not in witness \
        and 'querySelector(".eng-viewbar")' not in witness, \
        "the schedule this leg waited on is deleted, so the wait could only ever time out"
    assert "RP-CHIP-sibling-tab-holds-no-bound-rows" in witness
    assert "RP-CHIP-resources-tab-carries-the-served-project" in witness

    # A read unit does not get to write through the platform, and the leg proves the screen offers no write.
    assert 'method: "POST"' not in witness, "the resources leg may not write through the platform"
    assert "RP-CLEAN-writes-are-refused-not-offered" in witness
    assert "RP-CLEAN-provenance-is-on-the-page" in witness

    # Item 26's sibling re-run caught this leg charging the identity shell's cold boot to the pool: the ledger
    # carried `503 /api/admin/dashboard`, a read the chrome issues beside the tab's contract. The refusal claim
    # is about `/p6/` reads and the chrome's failures are reported separately, so pin both halves.
    assert 'apiFailures.filter((entry) => String(entry.url).includes("/p6/"))' in witness, \
        "the refusal claim must count the tab's own reads, not the chrome's"
    assert "RP-QUIET-the-chrome-failed-on-nothing-but-its-own-dashboard" in witness, \
        "separating the chrome's reads needs a claim of its own, not a silent filter"
    assert "shell_failures: observed.shell_failures || []" in witness, \
        "the report has to carry the chrome's failures for the map to state them"

    # Item 21's map block owes two statements a green suite would otherwise imply: that only reads are bound,
    # and that the served leg was red before it was green. Refusing the softening is the point.
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(encoding="utf-8")
    item = map_doc.split("21. **The Engineering resources tab", 1)[1].split(
        "22. **The Engineering activities tab", 1
    )[0]
    for claim in ("What stays open", "46/46", "38/43", "45/46", "404 `ROUTE_NOT_FOUND`", "still names five",
                  "dataDate: null", "assignmentsWithoutPoolRow", "not a sixth identity environment",
                  "20/20", "5/6 green", "11/12 red", "6/6 green", "second round of reds",
                  "183 `preview-e2e.mjs:NN` cites", "left to their owners", "bit 9/9",
                  "3490 tests, 3490 pass, 0 fail"):
        assert claim in item, claim


def test_the_enterprise_leg_follows_the_bound_list_it_compares_against() -> None:
    """A leg that writes the bound set into an assertion owns a claim about the module, and item 21 moved it.

    ``runIdentityEnterpriseJourney`` imports the served ``source.js`` inside the page and compares the
    module's own ``BOUND_ENVIRONMENTS`` with a literal. The literal named five ids until this unit added
    the register's data id, so the leg went red at that comparison before the rest of it could run —
    measured on a booted preview, not reasoned about: ``LEG RED runIdentityEnterpriseJourney`` with
    ``ASSERTION_FAILED: the browser's own bound list must be the five visual identities:
    ["enterprise","scenario","reports","assistant","workbench","resources"]``. Widening the literal is
    only honest if the leg also asks the served module the tab question, otherwise seven ids in a list
    would be read by the next unit as seven environments; both halves are pinned below, and the phrase the
    leg used to assert is refused so the set cannot be quietly re-narrowed.

    Map item 22 moved the same literal a second time, and with it the tab half: the activities tab is live
    now, so the sample proof of the boundary moved to ``engineering:gantt``. A pin that only counted ids
    would have stayed green through a screen that began claiming a read it does not make.

    Map item 23 moves it a third time — the WBS hierarchy is the eighth id, and the third live tab — so the
    literal below is now checked twice: against the set this unit measures on the served runtime, and against
    the register as ``source.js`` actually ships it. The second comparison is the one a browser run cannot
    make cheaply: the leg and the module are two files, and nothing but this line says they still name the
    same nine ids.

    Map item 25 moves it a fourth time: the Gantt track is the ninth id and the fourth live tab, which is the
    third time this leg has lost the tab it called sample. The pinned set below therefore keeps one tab no
    unit has bound (``costs``) next to the address that names no tab at all (``summary``), so the sample half
    of the rule is still witnessed after the binding rather than inferred from a count.

    Map item 26 moves it a fifth time: the relationship network is the tenth id and the fifth live tab, so
    the two survivors of the sample half are exactly those - ``costs``, which no unit has bound, and
    ``summary``, which is not a tab. The leg walks all seven addresses, so a tab that became live without
    a leg of its own still shows up as a mismatch rather than as one more id in a list nobody reads. A
    sixth tab joins the register by rewriting these paragraphs, not by editing a number.

    Map item 27 moves it a sixth time: the cost family is the eleventh id and the sixth live tab, so the tab this
    leg kept as the unwitnessed half of its sample rule is now a bound one. The walk therefore gains a tab no unit
    has bound (``progress``) beside ``summary``, which names no tab at all, so the sample half stays a read rather
    than a count of the ids the register carries.

    Map item 28 moves it a seventh time: the calendars register is the twelfth id and the seventh live tab, so
    the walk gains ``calendars`` and the sample half keeps ``progress`` beside ``summary``. The literal is
    rewritten here again - a tab joins the register by rewriting these paragraphs, not by editing a number.
    """
    legs = (ROOT / "apps" / "web" / "e2e" / "preview-e2e.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    journey = legs.split("async function runIdentityEnterpriseJourney", 1)[1].split(
        "async function runIdentityScenarioJourney", 1
    )[0]
    assert 'JSON.stringify(["enterprise", "scenario", "reports", "assistant", "workbench", "resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars"])' in journey
    shipped = re.search(r"const BOUND_ENVIRONMENTS = \[[^\]]*\]", " ".join(resolver.split())).group(0)
    shipped_ids = shipped[len("const BOUND_ENVIRONMENTS = ["):].rstrip("]")
    assert f"JSON.stringify([{shipped_ids}])" in " ".join(journey.split()), (
        "the leg's literal and the shipped register moved apart, so the served comparison the leg performs "
        "is between the module and a list nobody maintains")
    assert "five visual identities" not in legs, "the leg still names a set the served module no longer holds"
    # The tab question is asked of the module, over the tabs a visitor can actually reach.
    assert 'mod.surfaceMode("engineering", tab)' in journey
    assert 'surfaces["engineering:" + tab]' in journey
    assert 'for (const tab of ["resources", "activities", "wbs", "gantt", "relationships", "costs", "calendars", "progress", "summary"])' in journey
    assert 'lastBound.surfaces["engineering:relationships"] === lastBound.mode_live' in journey
    # And the sample half of the rule survives the widening, read rather than assumed.
    assert "lastBound.modes.engineering === lastBound.mode_sample" in journey
    assert 'lastBound.surfaces["engineering:resources"] === lastBound.mode_live' in journey
    assert 'lastBound.surfaces["engineering:activities"] === lastBound.mode_live' in journey, \
        "map item 22 binds the activities tab, and the leg that owns the bound list says so"
    assert 'lastBound.surfaces["engineering:wbs"] === lastBound.mode_live' in journey, \
        "map item 23 binds the wbs tab, and the leg that owns the bound list says so"
    assert 'lastBound.surfaces["engineering:gantt"] === lastBound.mode_live' in journey, \
        "map item 25 binds the gantt route, and the leg that owns the bound list says so"
    assert 'lastBound.surfaces["engineering:costs"] === lastBound.mode_live' in journey, \
        "map item 27 binds the costs tab, and the leg that owns the bound list says so"
    assert 'lastBound.surfaces["engineering:progress"] === lastBound.mode_sample' in journey, \
        "the sample half is still witnessed, and witnessed on a tab no unit has bound"
    assert 'lastBound.surfaces["engineering:summary"] === lastBound.mode_sample' in journey
    assert '.concat("portfolio-board", "engineering")' in journey, "the environment must be in the census it asserts on"


def test_activities_tab_reads_the_served_schedule_and_prints_only_served_values() -> None:
    """Map item 22: the second tab bound inside an environment that stays sample.

    The pin holds the reads apart from the page, because a screen that reads four routes can still lie about
    which of them answered. ``p6/activities`` and ``p6/wbs`` are the two rows are painted from,
    ``p6/relationships`` is the network the logic card folds, and ``p6/layouts`` is the one address this tab
    shows as refused. Measured on the composed runtime: ``p6/activities`` answers 200 rows under
    ``p6-activity-master-api.v1`` and ``p6/wbs`` 200 under ``p6-wbs-master-api.v1``; ``p6/relationships``
    answers **200** under ``p6-relationship-api.v1`` — the route is composed whenever the runtime is handed a
    relationship repository (`http/production_composition.py:2238-2246`, kwarg at :2395) and the preview hands
    it one (`preview/runtime.py:3178`), so the first cut of this tab, which framed that read as a refusal and
    printed ``SOURCE_UNREACHABLE`` over the 238 edges it had just served, was wrong about its own runtime. The
    bare ``p6/layouts`` collection address does 404 ``ROUTE_NOT_FOUND``, because the composed route is
    ``/p6/layouts/{scope}/{view_id}`` and an activity answer carries no view id to ask with.
    """
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    whole_screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(encoding="utf-8")
    shell = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-eng.js").read_text(encoding="utf-8")

    # The schedule family, in the routes' own names, and the three contracts the screen was written against.
    flat = " ".join(resolver.split())
    for address in ("p6/activities", "p6/wbs", "p6/relationships", "p6/layouts"):
        assert address in resolver, address
    for contract in ('"p6-activity-master-api.v1"', '"p6-wbs-master-api.v1"', '"p6-relationship-api.v1"'):
        assert contract in resolver, contract
    # The schedule is the spine: its refusal blocks the screen, the node read's only narrows the codes.
    assert "if (!scheduleRead.ok) return failActivities(scheduleRead.error);" in flat
    assert "assignmentsWithoutPoolRow" in resolver and "activitiesWithoutWbsNode" in resolver
    assert "ACTIVITY_CARRIED_FIELDS" in resolver, "the census of carried optional fields is a read, not a guess"
    assert "dataDate: null," in resolver.split("async function runActivities", 1)[1], (
        "the activity envelope sends no data date, so the bound view publishes none")
    assert "p6/activities?limit" not in flat, "the screen asks for nothing the route would ignore"
    # The reads, enumerated out of the read body instead of asserted one at a time: the three routes the tab
    # binds and the one it shows as refused are present by address, no fifth address can be added quietly,
    # and the doc comment elsewhere in the module that discusses a write route can neither satisfy nor defeat it.
    read = resolver.split("async function runActivities", 1)[1].split("export function loadActivities", 1)[0]
    assert re.findall(r"readJson\(`\$\{base\}([^`]*)`\)", read) == [
        "/p6/activities", "/p6/wbs", "/p6/relationships", "/p6/layouts"], (
        "the tab asks exactly four reads of the composed runtime, in the order it lists them")
    for write in ("activity-operations", "progress-history", "period-actuals", "POST"):
        assert write not in read, f"{write} is a route this read must not touch"

    # The screen slice: renderActivities only, bounded below by the Costs screen it hands over to.
    screen = whole_screen.split("export function renderActivities", 1)[1].split("export function renderCosts", 1)[0]
    printed = re.sub(r"/\*.*?\*/", "", screen, flags=re.S)
    assert "activitiesView()" in printed and "activitiesSections()" in printed
    assert "resBook" not in printed, "the sample resource book is unreachable from this renderer"
    assert 'data-act-provenance' in printed, "the read census belongs on the page"
    # Each refusal card carries a hook built from its own section key, so a witness finds it by name instead
    # of by the order the cards happen to print in. The literal below is the template, not a guessed id.
    assert 'data-act-${key}' in printed, "a refusal card has to be addressable by the read it reports"
    assert 'refusalCard("layout", "eng.actLayoutCard", "/p6/layouts")' in printed, (
        "a refusal that names no address is indistinguishable from an empty card")
    # The network is served here, so it is a card that reads the fold: its own hooks, its own census, and no
    # branch that could frame an answered read as a refusal.
    assert "${logicCard()}" in printed, "the edges the relationship read answered are printed by a served card"
    assert 'data-act-logic data-act-links=' in printed, "a witness counts the printed edges off a hook, not off prose"
    assert 'data-act-logic-status=' in printed, "and reads the status the route answered off the same card"
    assert 'data-act-logic-census' in printed, "the whole-read census belongs on the page"
    assert 'data-act-link="' in printed, "each printed edge is addressable by the id the read sent"
    assert "SOURCE_UNREACHABLE" not in printed, (
        "item 22's shipped defect was a card inventing a refusal code for a read the route answered")
    assert "ACTIVITY_RELATIONSHIP_CONTRACT" in resolver, "the fold is written against one contract, named"
    assert printed.count('disabled title="${esc(t(L, "eng.actWritesLocked"))}"') == 3, (
        "the three write controls are refused with a reason, not removed and not offered")
    for invented in ("Site survey and geotechnical investigation", "A100", "M700", "€ "):
        assert invented not in printed, f"{invented} is an authored row, and it has no place in the bound screen"
    assert "17" not in re.sub(r"\bdata-\w+", "", printed).replace("1033", ""), (
        "the sample activity count is not printed by the bound screen")

    # The application half: a bound tab is only bound if the document reads for it, repaints on it, and
    # refuses writes on it. Each of these four lines was added by this unit; each is the only place it runs.
    assert 'if (name === "engineering" && state.route.sub === "activities" && activitiesState().status === "idle") loadActivities();' in app
    assert 'else if (state.route.name === "engineering" && state.route.sub === "activities") loadActivities({ force: true });' in app
    assert 'const actRow = e.target.closest("tr[data-act]");' in app, "a served row is selectable by clicking it"
    assert 'e.target.closest("tr[data-res]")' in app, (
        "map item 21 shipped the pool rows with cursor:pointer and no handler; the whole-row hit is here now")
    # Map item 25 deleted the authored schedule that made the gantt route a destination, so the command
    # bar's way back to a schedule has to end where the platform serves one.
    assert 'case "back-schedule": navigateTo("#/engineering/activities"); break;' in app, (
        "back-schedule must send the operator to the bound schedule, not to a deleted workspace")
    assert 'state.eng.view = "split"' not in app, "the sample view modes went with the workspace"

    # The shell hands the tab over and stops counting sample rows on it.
    assert 'else if (sub === "activities") body = renderActivities(state);' in shell
    nav = shell.split('<nav class="eng-nav"', 1)[1].split("</nav>", 1)[0]
    assert "activities.length" not in nav, "the chip counts the read, not the sample module"
    assert 'activitiesState().status === "ready"' in nav, "and it shows no number before the read answers"


def test_the_bound_activities_copy_is_translated_in_both_bundles() -> None:
    """Every label the bound schedule prints exists in both bundles, and no sentence asks for a variable its
    call site does not send. Item 21 wrote this rule for the pool; the same defect class is what a second
    screen would ship by accident, so the check is re-run over the new keys rather than trusted."""
    i18n = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    en = i18n.split("  en: {", 1)[1].split("  fa: {", 1)[0]
    fa = i18n.split("  fa: {", 1)[1].split("\n};", 1)[0]
    slice_ = screen.split("export function renderActivities", 1)[1].split("export function renderCosts", 1)[0]
    keys = sorted(set(re.findall(r'"(eng\.act[A-Za-z0-9_]+|state\.retry|common\.name)"', slice_)))
    assert len(keys) >= 30, f"the bound screen reads its copy from the bundle, found {len(keys)}"
    for key in keys:
        assert f'"{key}"' in en, f"{key} missing from the English bundle"
        assert f'"{key}"' in fa, f"{key} missing from the Persian bundle"
    for key in keys:
        raw = re.search(r'"%s": "([^"]*)"' % re.escape(key), en)
        if not raw:
            continue
        asked = set(re.findall(r"\{(\w+)\}", raw.group(1)))
        if not asked:
            continue
        sent = re.findall(r't\(L, "%s", \{([^}]*)\}' % re.escape(key), slice_)
        assert sent, f"{key} asks for {sorted(asked)} but the screen never passes variables"
        supplied = set(re.findall(r"(\w+):", " ".join(sent)))
        assert asked <= supplied, f"{key} asks for {sorted(asked)}, the call site sends {sorted(supplied)}"
    # The Persian gaps sentence is the one the paint test reads, so the pin reads it here as well.
    assert "پیوندهای روابط" in re.search(r'"eng\.actGapLogic": "([^"]*)"', fa).group(1)
    # A sentence about the runtime is a claim about it, in both bundles. The first cut of the write-lock reason
    # said the preview *composes* `/p6/activity-operations`; nothing on this tab ever establishes that — the leg
    # measures a GET to the address being refused by name (AT-ROUTES-activity-operations-refused-to-a-get), which
    # says nothing about the POST — so the pin refuses the composition claim. And the reason is printed while the
    # schedule read has not answered yet, so it may not quote a status code either: identity-source.test.mjs holds
    # the same rule for the pending paint ("a read that has not run yet has no code to print").
    for bundle, text in (("en", en), ("fa", fa)):
        locked = re.search(r'"eng\.actWritesLocked": "([^"]*)"', text).group(1)
        assert "/p6/activity-operations" in locked, f"{bundle} refuses a write without naming the address"
        assert "this preview composes" not in locked and "ترکیب می\u200cکند" not in locked, (
            f"{bundle} claims a composition this tab never measured: {locked[:120]}")
        assert "404" not in locked and "ROUTE_NOT_FOUND" not in locked, (
            f"{bundle} prints a status code on a surface that has not read: {locked[:120]}")


def test_served_activities_witness_reads_the_routes_and_frames_it_claims() -> None:
    """Item 22's claim is that a route answered 200 and the screen had been calling it a refusal, which only a
    served runtime can decide.

    A fixture can be written to answer anything, including the 238-edge network that this tab first framed as
    ``SOURCE_UNREACHABLE``, so the unit's evidence is a browser leg — and a leg is only evidence while something
    reads it. Every line below refuses a way the leg could go soft: addressing a route the resolver never reads
    (so a green network check means nothing), reading an attribute the screen never paints (so the check passes
    on an empty hook list), counting its own probes among the screen's loads, naming a project instead of taking
    one from the register, steering the reload finding around instead of measuring it, or stamping a report
    without the head it ran against. The three measurements that each cost a red run — the frozen load census,
    the body-level code, and the plain ``data-dir`` edge attributes — are pinned by name.
    """
    witness = (ROOT / "apps" / "web" / "e2e" / "identity-activities-tab.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    sample = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "data.js").read_text(encoding="utf-8")

    # Shared harness, and a report that says which tree it witnessed: `witness-boot.test.mjs` enforces the shape,
    # these lines enforce that this leg joined it.
    assert 'import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";' in witness
    assert 'import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";' in witness
    assert "await ensurePreview(baseUrl, log)" in witness
    assert "stampWitnessReport(report, scenarios)" in witness
    assert "head = gitHead()" in witness
    assert "gitHead: head," in witness and "testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head," in witness
    assert 'if (witness) await witness.stop();' in witness
    assert 'writeFileSync(join(outDir, "identity-activities-tab.json")' in witness
    assert 'if (report.status !== "passed") process.exitCode = 1;' in witness, "a red leg must be a red run"

    # Routes: the leg asks the runtime the same six questions twice, in resolver order, and the four it claims as
    # the screen's reads are exactly the four the resolver makes. Enumerated rather than searched one at a time:
    # an added fifth address has to be refused here, not merely be absent from a list nobody reads.
    grabs = re.findall(r'grab\(base \+ "(/p6/[a-z?=_0-9.-]*)"', witness)
    assert len(grabs) == 12, f"the schedule probe and the route probe must ask the same six questions: {grabs}"
    assert grabs[:6] == grabs[6:], "the two blocks drifted apart, so one of them is not measuring the other"
    read_block = resolver.split("async function runActivities", 1)[1].split("export function loadActivities", 1)[0]
    assert re.findall(r"readJson\(`\$\{base\}([^`]*)`\)", read_block) == [
        "/p6/activities", "/p6/wbs", "/p6/relationships", "/p6/layouts"], "the resolver's reads moved"
    assert grabs[:4] == re.findall(r"readJson\(`\$\{base\}([^`]*)`\)", read_block), (
        "the leg probes four addresses the bound screen does not read, so its agreement proves nothing")
    assert set(re.findall(r'"/p6/([a-z-]+)"', witness)) == {
        "activities", "wbs", "relationships", "layouts", "activity-operations"}, "a route was added to the leg"

    # The refused set is a claim about this composition. The relationship read is not in it: that is the defect
    # this unit fixed, and a leg that still expected a 4xx there could not fail for it.
    claimed = re.findall(r"^const CLAIMED = \[(.*)\]", witness, re.M)[0]
    assert "/p6/relationships" not in claimed, "the network read is bound; a 4xx against it is a fault, not an expected no"
    assert "/p6/layouts" in claimed and "/p6/activity-operations" in claimed, claimed
    assert 'const SCHEDULE_CONTRACT = "p6-activity-master-api.v1";' in witness
    assert 'const NODES_CONTRACT = "p6-wbs-master-api.v1";' in witness
    assert 'const REL_CONTRACT = "p6-relationship-api.v1";' in witness
    for contract in ("p6-activity-master-api.v1", "p6-wbs-master-api.v1", "p6-relationship-api.v1"):
        assert contract in resolver, contract
    for probe in ("AT-ROUTES-relationships-answer-edges", "AT-ROUTES-a-relationship-row-is-the-dto-the-resolver-folds",
                  "AT-ROUTES-bare-layouts-refused", "AT-ROUTES-activity-operations-refused-to-a-get",
                  "AT-ROUTES-limit-is-ignored-by-the-route"):
        assert probe in witness, probe

    # Frames: every selector and dataset key the leg reads is one the bound screen publishes, so a renamed hook
    # fails the pin instead of quietly shrinking the leg to a fetch test.
    for selector in ('tr[data-act]', "tr.act-group", "[data-act-panel]", "[data-act-provenance]",
                     "[data-act-logic]", "[data-act-layout]", "[data-act-open]", ".detail-table tbody tr", ".legend-item",
                     ".statusbar__demo", '[data-field="actFilter"]'):
        assert selector in witness, selector
    assert '.rel-page-table tbody tr' not in witness \
        and '[data-action="add-relationship"]' not in witness, \
        "map item 26 deleted the authored link table, so this leg may not wait on it or look for its control"
    assert 'data-act-link="' in screen and "data-act-logic data-act-links=" in screen
    assert 'data-dir="${dir}"' in screen and 'data-end="' in screen and 'data-missing="' in screen
    for key in ("tr.dataset.actLink", "tr.dataset.dir", "tr.dataset.type", "tr.dataset.end", "tr.dataset.missing",
                "card.dataset.actLinks", "card.dataset.actLogicStatus", "card.dataset.actEdges"):
        assert key in witness, key
    assert "dataset.actDir" not in witness and "dataset.actType" not in witness, \
        "the edge rows carry plain attributes; a dataset guess reads undefined and passes on an empty list"

    # The refusal is compared against the answer's own body, and the answered read against its own absence.
    assert "read.truth.layouts.body?.code" in witness
    assert "read.truth.layouts.code" not in witness, "`send()` puts the code on the JSON body, not the envelope"
    assert "AT-REFUSAL-the-answered-network-is-not-framed-as-a-refusal" in witness
    assert 'record("AT-REFUSAL-no-invented-code-reaches-the-logic-card",\n        !read.dom.logicText.includes("SOURCE_UNREACHABLE")' in witness
    assert 'read.resolver.refused?.logic === null' in witness

    # The load census is frozen at paint, so the harness's own `?limit=3` and write probes cannot be charged to
    # the screen, and the screen's four addresses cannot be counted from prose.
    assert "loadCensus = requests.slice();" in witness
    assert '"/p6/activities,/p6/layouts,/p6/relationships,/p6/wbs"' in witness
    assert "AT-CLEAN-the-load-asked-no-limit" in witness
    assert 'method: "POST"' not in witness, "the activities leg may not write through the platform"
    assert "AT-CLEAN-no-write-was-ever-sent" in witness and "AT-CLEAN-writes-are-refused-not-offered" in witness

    # The cell probe is the check that a printed column came from the row the route sent for that id. Without
    # awaitPromise the evaluate returns a Promise and every cell compares against undefined, so the promise flag
    # is pinned inside that one block rather than anywhere in the file.
    assert "awaitPromise: true" in witness
    assert """'tr[data-act][data-id="' + CSS.escape(id) + '"]'""" in witness
    cell_probe = witness.split("const cellsById = await page.evaluate", 1)[1].split("observed.printed_cells", 1)[0]
    assert "awaitPromise: true" in cell_probe, "the cell read is the one place an unresolved Promise paints nothing"
    assert "AT-PAINT-the-name-column-is-the-served-name" in witness
    assert "AT-PAINT-codes-come-from-the-node-read" in witness
    assert "AT-PAINT-no-code-is-borrowed-from-the-activity-row" in witness
    assert "AT-PAINT-no-data-date-is-published" in witness

    # The project comes from the served register, probed for a schedule that answers rows on the measured
    # contract, so no id authored in this file can be what the leg agrees with.
    assert 'fetch("/api/projects"' in witness
    assert "AT-ENTRY-the-answering-schedule-is-on-the-measured-contract" in witness
    assert "CUBI-REF" not in witness, "the witness may not name a project of its own"

    # The ban list is the shipped sample schedule, checked against the file that authors it: a name nothing
    # writes anywhere is a check that cannot fail.
    invented = re.findall(r"^const INVENTED = \[([^\]]*)\]", witness, re.M)[0]
    names = [n.strip().strip('"') for n in invented.split(",") if n.strip()]
    assert len(names) >= 5, names
    for name in names:
        assert name in sample, f"{name} is banned by the witness but authored nowhere, so the ban never bites"

    # The reload finding is measured, not steered around: the CDP reload of the address the visitor is on, its
    # cause named from the document that causes it, and the deep-link half run separately on the address where
    # the fragment survives. `page.evaluate(`location.reload()`)` is refused because that is the mechanism whose
    # result the leg first mistook for a browser quirk.
    assert 'page.cdp.send("Page.reload", { ignoreCache: false })' in witness
    assert "page.evaluate(`location.reload()" not in witness
    assert "identity/bridge.js:161 writes the hash from the path" in witness
    assert "AT-RELOAD-a-path-shaped-address-returns-its-own-environment" in witness
    assert '`${baseUrl}/identity/?project=${encodeURIComponent(target)}#/engineering/activities`' in witness
    assert 'page.cdp.send("Page.navigate", { url: deepHref })' in witness
    assert 'restored.hash === "#/engineering/activities"' in witness
    assert "AT-RELOAD-the-panel-comes-back-with-the-same-activity" in witness

    # The tab boundary is witnessed from both sides, and the sample side is the progress tab: map items 22, 25,
    # 26 and 28 bound activities, the gantt route, relationships and the calendars register, so each tab that
    # used to be the sample half of this comparison is now a served screen of its own.
    assert '"#/engineering/activities"' in witness and '"#/engineering/progress"' in witness
    assert '"#/engineering/gantt"' not in witness, \
        "the gantt route answers nine reads now; it cannot be the sample half of this comparison"
    assert '"#/engineering/relationships"' not in witness, \
        "map item 26 binds the relationships route, so this leg may not call it the sample side"
    assert '"#/engineering/costs"' not in witness and '"#/engineering/calendars"' not in witness, \
        "map items 27 and 28 bind the costs tab and the calendars register, so a sibling leg has to pick an unbound tab for its sample side"
    assert 'document.querySelectorAll(".detail-table tbody tr")' in witness, \
        "the progress tab is only sample while its rows come from the shipped module, so the leg has to see them"
    assert "AT-CHIP-sibling-tab-is-labelled-sample" in witness
    assert "AT-CHIP-sibling-tab-holds-no-bound-rows" in witness
    assert "AT-CHIP-returning-restores-the-live-label" in witness
    assert witness.count('await scenario("AT-') >= 12, "the leg collapsed to fewer served scenarios than it shipped with"

    # Item 22's map block owes the statements a green suite would otherwise imply: that the refusal it prints is
    # the only one this runtime gives, that the code was caught inventing one, and that the leg went red on the
    # way to green. Refusing the softening is the point.
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(encoding="utf-8")
    item = map_doc.split("22. **The Engineering activities tab", 1)[1].split(
        "23. **The Engineering wbs tab", 1
    )[0]
    for claim in ("What was wrong here before this unit changed anything.", "What stays open",
                  "SOURCE_UNREACHABLE", "238 edges", "404 `ROUTE_NOT_FOUND`", "?limit=3",
                  "`dataDate` is published `null`", "activitiesWithoutWbsNode", "LAYOUT_NOT_BOUND",
                  "identity/bridge.js:153-163", "identity-activities-tab.mjs",
                  "77/2", "80/2", "82/82", "99/99"):
        assert claim in item, claim


def test_wbs_tab_reads_the_served_hierarchy_and_prints_only_served_values() -> None:
    """Map item 23: the third tab bound inside an environment that stays sample.

    The pin keeps the two reads apart from each other and from the page, because a screen that folds a
    hierarchy can still invent one. Measured on the composed runtime over every project the register answers
    (``D:/Temp/u23/probe-live.log``): ``p6/wbs`` answers 200 with the nodes under
    ``p6-wbs-master-api.v1`` - 145 rows for ``CUBI-REF-003``, 129 for ``CUBI-REF-001``, 7 for
    ``cubi-preview-rps-01``, 3 for ``cubi-preview-nse-02`` - and ``p6/activities`` answers 200 with the
    schedule under ``p6-activity-master-api.v1`` (180, 180, 14 and 6 rows). Every node answer carries
    ``percent_complete`` null, because the technique is ``activities`` everywhere and never ``milestones``,
    and every node answer carries the ``milestones`` member itself as an empty list, so an empty milestone
    column is a served fact here rather than a missing field. The write family composes on this runtime
    (``POST /p6/wbs`` answers 201, ``http/project_lifecycle_routes.py:4875-4883``), so the card says the
    screen chose not to use it instead of claiming the address is absent.
    """
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    whole_screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(encoding="utf-8")
    shell = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-eng.js").read_text(encoding="utf-8")

    # The hierarchy family, in the routes' own names, with the two contracts the fold was written against.
    view_block = resolver.split("function buildWbsView", 1)[1].split("function buildWbsSections", 1)[0]
    for address in ("p6/wbs", "p6/activities"):
        assert address in resolver, address
    for contract in ('"p6-wbs-master-api.v1"', '"p6-activity-master-api.v1"'):
        assert contract in resolver, contract
    # Exactly two reads, enumerated out of the read body: a third address cannot join quietly, and the routes
    # the activities tab binds are not this tab's business.
    read = resolver.split("async function runWbs", 1)[1].split("function failWbs", 1)[0]
    assert re.findall(r"readJson\(`\$\{base\}([^`]*)`\)", read) == ["/p6/wbs", "/p6/activities"], (
        "the tab asks exactly two reads of the composed runtime, in the order it lists them")
    for other in ("POST", "milestones", "relationships", "layouts", "resource", "?limit"):
        assert other not in read, f"{other} is an address or a verb this read must not touch"

    # The node read is the spine: its refusal blocks the tab, the schedule refusal only removes the counts.
    assert "if (!nodesRead.ok) return failWbs(nodesRead.error);" in read
    assert "const scheduleRows = scheduleRead.ok ? (scheduleRead.payload.activities || []) : null;" in resolver
    assert "countsAnswered: scheduleRows !== null," in resolver
    assert "for (const n of nodes) n.activityCount = under.has(n.id) ? under.get(n.id) : (scheduleRows ? 0 : null);" in resolver, (
        "a node with no activity under it is a served zero, and an unanswered schedule is a stated absence")

    # The tree is the answer's parent links, not a code split: `1.COM` and `1.CON` are siblings whose prefix
    # means nothing to the platform, and a project with duplicate codes would merge them into one branch.
    assert 'const roots = nodes.filter((n) => n.parentKind === "project" || !n.parent || !byId.has(n.parent));' in view_block
    assert ".split(\".\")" not in view_block and "code.slice" not in view_block and "code.indexOf" not in view_block, (
        "the hierarchy is never rebuilt from a code prefix")
    assert "const kids = new Map();" in view_block, "children are grouped by the parent id the answer named"
    assert "n.parentMissing = Boolean(n.parent) && !known;" in view_block, (
        "an answered parent that is not in the list is counted, not quietly made a root")

    # A parent chain that loops cannot recurse forever, and a node the roots cannot reach is printed anyway.
    assert "const walk = (node, depth, seen) => {" in resolver
    assert "const next = new Set(seen);" in resolver and "if (next.has(child.id)) continue;" in resolver
    assert "const detachedNodes = unreachable.size;" in resolver
    assert "{ node: n, depth: 0, detached: true }" in resolver
    assert "duplicateIds: nodes.length - byId.size," in resolver, "a repeated wbs_id is a census, not a silent Map overwrite"

    # A null percentage stays null, and an empty member stays distinguishable from an absent one.
    assert "percent: w.percent_complete === undefined ? null : w.percent_complete," in resolver
    assert "const carried = Array.isArray(row && row.milestones) ? row.milestones.length : null;" in resolver
    assert "milestonesCarried: nodes.every((n) => n.milestoneRows !== null) && nodes.length > 0," in resolver

    # The write family is stated, never used: the route the unit measured and an explicit attempt flag.
    assert 'writes: { composed: true, attempted: false, route: "POST \u2026/p6/wbs \u2192 201 (project_lifecycle_routes.py:4875-4883)" },' in resolver
    assert 'writes: { composed: true, attempted: false, route: "POST \u2026/p6/wbs" },' in resolver.split("function pendingWbsView", 1)[1]

    # The screen slice: renderWbs only, bounded below by the Costs screen it hands over to.
    screen = whole_screen.split("export function renderWbs", 1)[1].split("export function renderCosts", 1)[0]
    printed = re.sub(r"/\*.*?\*/", "", screen, flags=re.S)
    assert "wbsView()" in printed and "wbsSections()" in printed
    assert "wbsNodes" not in printed and "wbsGridRow" not in printed, (
        "the sample hierarchy this tab used to render is authored in data.js; the bound screen may not reach it")
    # Every hook a witness needs is published as an address, not as prose a substring test would hope to find.
    for hook in ("data-wbs-tree", 'data-wbs-nodes="', 'data-wbs-roots="', 'data-wbs-depth="', 'data-wbs-mode="',
                 "data-wbs-shape", "data-wbs-panel", "data-wbs-counts", "data-wbs-count-census", "data-wbs-tally",
                 "data-wbs-gaps", "data-wbs-writes", "data-wbs-provenance", "data-wbs-open",
                 'data-wbs data-id="${esc(node.id)}"', 'data-depth="${depth}"', 'data-detached="true"',
                 'data-orphan="true"', 'data-field="wbsFilter"', 'data-action="wbs-mode"'):
        assert hook in printed, hook
    # The count a card declares is the read's own, and it is declared even where it is zero or null.
    assert 'data-wbs-answered="${view && view.countsAnswered ? "true" : "false"}"' in printed
    # A percentage the answer did not compute is worded as an absence; a zero would be this document claiming
    # a completion the platform declined.
    assert "node.percent == null ? na :" in " ".join(printed.split()), "percentCell must branch on null, not on a default"
    assert "percent || 0" not in printed and "percent ?? 0" not in printed
    assert 'const na = `<span class="tertiary">${esc(t(L, "eng.wbsNoValue"))}</span>`;' in printed
    # An empty milestones member prints as a number; only a member the answer omitted prints as an absence.
    assert "node.milestoneRows == null" in printed and "milestoneCell" in printed
    # The milestone address is named with its path parameter, the form the route answers, not a filled-in id.
    assert "GET \u2026/p6/wbs/:wbs_id/milestones" in printed
    assert "{wbs_id}" not in printed, "a template placeholder must not reach the page"
    assert printed.count('disabled title="${esc(t(L, "eng.wbsWritesLocked"))}"') == 3, (
        "the three write controls are refused with a reason, not removed and not offered")
    # The header is the eleven columns the answer fills; the four undelivered fields are a card, not a column.
    head = re.search(r"<thead>.*?</thead>", printed, re.S).group(0)
    columns = head.count("<th>") + head.count('<th class')
    assert columns == 11, f"the bound table prints {columns} columns"
    for undelivered in ("Start", "Finish", "Cost", "Baseline", "Rollup", "Roll-up"):
        assert undelivered not in head, f"{undelivered} is not answered by /p6/wbs and has no column"
    for invented in ("PM-100", "CW-221", "SY-620", "Project management", "Civil works", "Superstructure"):
        assert invented not in printed, f"{invented} is an authored node, and it has no place in the bound screen"

    # The application half: the tab reads for itself, repaints on reload, and persists its own window.
    assert 'if (name === "engineering" && state.route.sub === "wbs" && wbsState().status === "idle") loadWbs();' in app
    assert 'else if (state.route.name === "engineering" && state.route.sub === "wbs") loadWbs({ force: true });' in app
    assert 'const wbsRow = e.target.closest("tr[data-wbs]");' in app, "a served row is selectable by clicking it"
    assert 'case "wbs-mode": if (WBS_MODES.includes(el.dataset.mode)) wbsSet({ mode: el.dataset.mode }); break;' in app
    assert 'el.matches(\'[data-field="wbsFilter"]\')' in app, "the filter is a typed input, not a re-read"
    assert "wbs: state.eng.wbs," in app and 'const WBS_MODES = ["tree", "list"];' in app
    assert 'typeof storedEng.wbs.sel === "string" ? storedEng.wbs.sel.slice(0, 60) : null' in app, (
        "a stored selection is capped and typed before it reaches the page")

    # The shell hands the tab over and counts the read, not the sample module.
    assert 'if (sub === "wbs") body = renderWbs(state);' in shell
    nav = shell.split('<nav class="eng-nav"', 1)[1].split("</nav>", 1)[0]
    assert "wbsNodes.length" not in nav and "activities.length" not in nav, "the chip counts the read, not the sample module"
    assert 'key === "wbs" && wbsState().status === "ready"' in nav, "and it shows no number before the read answers"
    assert '(((wbsView() || {}).nodes) || []).length' in nav


def test_the_bound_wbs_copy_is_translated_in_both_bundles() -> None:
    """Item 23 ships a third screen. Item 21 wrote this rule for the pool and item 22 re-ran it for the
    schedule, because the defect class - a label that reaches the page as its own key, or a sentence asking
    for a variable its call site never sends - is one a new screen reproduces by accident rather than on
    purpose.
    """
    i18n = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    en = i18n.split("  en: {", 1)[1].split("  fa: {", 1)[0]
    fa = i18n.split("  fa: {", 1)[1].split("\n};", 1)[0]
    slice_ = screen.split("export function renderWbs", 1)[1].split("export function renderCosts", 1)[0]
    keys = sorted(set(re.findall(r'"(eng\.wbs[A-Za-z0-9_]+|state\.retry|common\.status)"', slice_)))
    assert len(keys) >= 60, f"the bound screen reads its copy from the bundle, found {len(keys)}"
    for key in keys:
        assert f'"{key}"' in en, f"{key} missing from the English bundle"
        assert f'"{key}"' in fa, f"{key} missing from the Persian bundle"
    for key in keys:
        raw = re.search(r'"%s": "([^"]*)"' % re.escape(key), en)
        if not raw:
            continue
        asked = set(re.findall(r"\{(\w+)\}", raw.group(1)))
        if not asked:
            continue
        sent = re.findall(r't\(L, "%s", \{([^}]*)\}' % re.escape(key), slice_)
        assert sent, f"{key} asks for {sorted(asked)} but the screen never passes variables"
        supplied = set(re.findall(r"(\w+):", " ".join(sent)))
        assert asked <= supplied, f"{key} asks for {sorted(asked)}, the call site sends {sorted(supplied)}"
    # The two sentences that make claims about the runtime are pinned as sentences, in both bundles: the
    # milestone gap has to say which address does answer, and the write card has to count what this screen
    # sent rather than what the platform is capable of.
    for bundle, text in (("en", en), ("fa", fa)):
        gap = re.search(r'"eng\.wbsGapMilestones": "([^"]*)"', text).group(1)
        assert "{route}" in gap and "200" in gap, f"{bundle} states the milestone gap without the address that answers"
        sent = re.search(r'"eng\.wbsWritesSent": "([^"]*)"', text).group(1)
        assert "{n}" in sent, f"{bundle} states a write count the screen cannot compute"
        locked = re.search(r'"eng\.wbsWritesLocked": "([^"]*)"', text).group(1)
        assert "read" in locked.lower() or "\u062e\u0648\u0627\u0646\u062f\u0646" in locked, (
            f"{bundle} refuses the write without saying what this surface does send")
        route = re.search(r'"eng\.wbsWritesRoute": "([^"]*)"', text).group(1)
        assert "{route}" in route and "201" in route, f"{bundle} states a write route without its measured answer"
    # The absence has a word of its own in both bundles; a screen that prints "-" for a field the platform
    # never sent would leave a reader to guess whether zero and unanswered are the same thing here.
    for bundle, text_ in (("en", en), ("fa", fa)):
        assert re.search(r'"eng\.wbsNoValue": "([^"]*)"', text_).group(1).strip(), f"{bundle} has no word for an unanswered field"
        assert re.search(r'"eng\.wbsMemberAbsent": "([^"]*)"', text_).group(1).strip(), f"{bundle} cannot tell an empty member from a missing one"
        assert re.search(r'"eng\.wbsCountsUnavailable": "([^"]*)"', text_).group(1).strip(), f"{bundle} has no wording for an unanswered count"


def test_served_wbs_witness_reads_the_routes_and_frames_it_claims() -> None:
    """Item 23's distinguishing claim is that ``GET /p6/wbs/{id}/milestones`` answers 200 with the kind
    ``p6_wbs_milestones`` while the collection carries an empty ``milestones`` member for every node.

    A fixture can be written to answer anything, including an address the composed runtime does not have, so
    the unit's evidence is a browser leg - and a leg is only evidence while something reads it. Every line
    below refuses a way this leg could go soft: probing one address but claiming the tree came from it,
    reading a dataset key the screen never publishes (a check that passes on an empty hook list), counting its
    own per-node probes among the screen's loads, accepting an authored hierarchy as the answer, naming a
    project instead of taking one from the register, or stamping a report that does not say which tree it ran
    against. The three measurements that each cost a red run in this unit - the frozen load census, the
    exact code span, and the null-guarded panel fact - are pinned by name.
    """
    witness = (ROOT / "apps" / "web" / "e2e" / "identity-wbs-tree.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    sample = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "data.js").read_text(encoding="utf-8")

    # Shared harness, and a report that says which tree it witnessed: witness-boot.test.mjs enforces the
    # shape, these lines enforce that this leg joined it.
    assert 'import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";' in witness
    assert 'import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";' in witness
    assert "await ensurePreview(baseUrl, log)" in witness
    assert "stampWitnessReport(report, scenarios)" in witness
    assert "head = gitHead()" in witness
    assert "gitHead: head," in witness and "testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head," in witness
    assert "if (witness) await witness.stop();" in witness
    assert 'writeFileSync(join(outDir, "identity-wbs-tree.json")' in witness
    assert 'if (report.status !== "passed") process.exitCode = 1;' in witness, "a red leg must be a red run"

    # Routes: the leg asks the runtime the same two questions twice, in the resolver's own order, and the two
    # it claims as the screen's reads are exactly the two the resolver makes. The per-node pair is built from
    # an id the answer sent, so it cannot be the source of the tree it is checking.
    grabs = re.findall(r'grab\(base \+ "(/p6/[a-z?=_0-9.-]*)"', witness)
    assert len(grabs) == 4, f"the schedule probe and the route probe must ask the same two questions: {grabs}"
    assert grabs[:2] == grabs[2:], "the two blocks drifted apart, so one of them is not measuring the other"
    read_block = resolver.split("async function runWbs", 1)[1].split("function failWbs", 1)[0]
    assert re.findall(r"readJson\(`\$\{base\}([^`]*)`\)", read_block) == ["/p6/wbs", "/p6/activities"], (
        "the resolver's reads moved")
    assert grabs[:2] == ["/p6/wbs", "/p6/activities"], (
        "the leg probes addresses the bound screen does not read, so its agreement proves nothing")
    assert witness.count('grab(base + "/p6/wbs/" + encodeURIComponent(firstId))') == 2, (
        "the per-node probe is built from an id the answer sent, and it is asked in both blocks")
    assert witness.count('encodeURIComponent(firstId) + "/milestones"') == 2
    assert set(re.findall(r'"(/p6/[a-z/_-]+)"', witness)) == {"/p6/activities", "/p6/wbs", "/p6/wbs/"}, (
        "a route address was added to the leg")
    assert 'const NODES_CONTRACT = "p6-wbs-master-api.v1";' in witness
    assert 'const SCHEDULE_CONTRACT = "p6-activity-master-api.v1";' in witness
    for contract in ("p6-wbs-master-api.v1", "p6-activity-master-api.v1"):
        assert contract in resolver, contract

    # The vocabularies are the enumerated ones the unit measured, carried as lists so an added member is a
    # red pin and not a quietly widening check.
    assert 'const PARENT_KINDS = ["project", "wbs"];' in witness
    assert 'const STATUSES = ["planned", "active", "inactive", "what_if"];' in witness
    assert 'const TECHNIQUES = ["activities", "milestones"];' in witness
    for probe in ("WB-ROUTES-status-vocabulary-is-the-enumerated-one",
                  "WB-ROUTES-technique-vocabulary-is-the-enumerated-one",
                  "WB-ROUTES-percent-is-null-unless-the-technique-computes-one",
                  "WB-ROUTES-the-milestones-member-is-carried-on-every-node",
                  "WB-ROUTES-the-collection-has-only-its-two-top-members"):
        assert probe in witness, probe
    # The one claim only a served runtime can decide, and the refusal to accept it from the collection.
    assert "WB-ROUTES-the-milestone-address-answers-200" in witness
    assert "WB-ROUTES-the-milestone-answer-is-the-address-it-was-asked-for" in witness
    assert "WB-MILESTONES-the-milestone-address-answered-this-very-session" in witness
    assert "p6_wbs_milestones" in witness, "the leg must check the kind the address answers, not just a 200"
    assert "WB-MILESTONES-the-address-is-named-with-its-parameter" in witness
    assert "WB-MILESTONES-no-unfilled-placeholder-reaches-the-page" in witness
    # Nothing is expected to be refused on this tab, so an empty refusal set is the claim, and a fixture
    # that started answering 4xx would fail the leg rather than pass it.
    assert re.findall(r"^const CLAIMED = \[(.*)\]", witness, re.M) == [""], (
        "both reads on this tab answer; a 4xx expectation here is a softening, not a guard")
    assert "WB-REFUSAL-the-answered-schedule-is-not-refused" in witness
    assert "WB-REFUSAL-no-invented-fault-code-is-on-the-page" in witness

    # Frames: every selector and dataset key the leg reads is one the bound screen publishes, so a renamed
    # hook fails the pin instead of quietly shrinking the leg to a fetch test.
    for selector in ("tr.wbs-row", "[data-wbs-tree]", "[data-wbs-panel]", "[data-wbs-counts]",
                     "[data-wbs-count-census]", "[data-wbs-tally]", "[data-wbs-shape]", "[data-wbs-gaps]",
                     "[data-wbs-writes]", "[data-wbs-provenance]", "[data-wbs-open]", ".pkg-code",
                     '[data-action="wbs-mode"]', '[data-field="wbsFilter"]', '.eng-nav a[href='):
        assert selector in witness, selector
    for hook in ("data-wbs-tree", "data-wbs-nodes", "data-wbs-id", "data-detached", "data-orphan",
                 "data-selected", "data-wbs-answered", 'data-field="wbsFilter"', 'data-action="wbs-mode"'):
        assert hook in screen, hook
    # The rows carry plain attributes; `dataset.wbsDepth` belongs to the table, `dataset.depth` to the row.
    assert "row.dataset.depth" in witness and "row.dataset.parentKind" in witness
    assert "table.dataset.wbsDepth" in witness or "t.dataset.wbsDepth" in witness
    assert "panel.dataset.wbsId" in witness
    assert "row.dataset.wbsDepth" not in witness and "row.dataset.wbsNodes" not in witness, (
        "a dataset guess on the wrong element reads undefined and passes on an empty list")
    # The code column is compared as its own span, so a null code must leave it empty rather than print the
    # word null, and a code that prefixes another node's cannot borrow that row's text.
    assert "codeSpan" in witness and "WB-PAINT-the-code-column-is-the-served-code" in witness
    assert "factPrinted" in witness and "WB-VIEW-the-panel-facts-are-the-answer-s-own" in witness

    # The recomputation is the harness's own fold, not a call into the shipped module, so the two can disagree.
    for own in ("function foldNodes", "function recompute", "unreachableCount", "activitiesWithoutNode",
                "duplicateCodes", "milestonesCarried"):
        assert own in witness, own
    assert "WB-PAINT-the-order-is-the-answers-own-walk" in witness
    assert "WB-PAINT-every-parent-precedes-its-child" in witness
    assert "WB-PAINT-no-node-is-printed-twice" in witness

    # The load census is frozen at paint, so the harness's own per-node probes cannot be charged to the
    # screen, and the screen's two addresses cannot be counted from prose.
    assert "loadCensus = requests.slice();" in witness
    assert '"/p6/activities,/p6/wbs"' in witness
    assert "WB-CLEAN-the-load-never-went-down-a-node-path" in witness
    assert "WB-CLEAN-the-load-asked-no-query" in witness
    assert "WB-CLEAN-the-card-does-not-count-its-own-probes" in witness
    assert 'method: "POST"' not in witness, "the wbs leg may not write through the platform"
    assert "WB-ROUTES-the-leg-never-sent-a-write" in witness and "WB-CLEAN-no-write-was-ever-sent" in witness
    assert "WB-CLEAN-writes-are-refused-not-offered" in witness

    # The project comes from the served register, probed for a hierarchy that answers on the measured
    # contract, so no id authored in this file can be what the leg agrees with.
    assert 'fetch("/api/projects"' in witness
    assert "WB-ENTRY-the-target-is-the-richest-hierarchy-in-the-register" in witness
    assert "WB-ENTRY-the-answering-read-is-on-the-measured-contract" in witness
    assert "CUBI-REF" not in witness, "the witness may not name a project of its own"

    # The ban list is the shipped sample hierarchy, checked against the file that authors it: a name nothing
    # writes anywhere is a check that cannot fail.
    invented = re.findall(r"^const INVENTED = \[([^\]]*)\]", witness, re.M)[0]
    names = [n.strip().strip('"') for n in invented.split(",") if n.strip()]
    assert len(names) >= 5, names
    for name in names:
        assert name in sample, f"{name} is banned by the witness but authored nowhere, so the ban never bites"

    # The reload finding is measured, not steered around: the CDP reload of the address the visitor is on,
    # its cause named from the document that causes it, and the deep-link half run separately on the address
    # where the fragment survives.
    assert 'page.cdp.send("Page.reload", { ignoreCache: false })' in witness
    assert "page.evaluate(`location.reload()" not in witness
    assert "identity/bridge.js" in witness
    assert "WB-RELOAD-a-path-shaped-address-returns-its-own-environment" in witness
    assert '`${baseUrl}/identity/?project=${encodeURIComponent(target)}#/engineering/wbs`' in witness
    assert 'page.cdp.send("Page.navigate", { url: deepHref })' in witness
    assert 'restored.hash === "#/engineering/wbs"' in witness
    assert "WB-RELOAD-the-stored-window-is-the-one-persisted" in witness, (
        "the window the leg seeds has to be the one the module writes back")

    # The tab boundary is witnessed from both sides, and the sample side is the progress tab: map items 23, 25,
    # 26 and 28 bound the hierarchy, the gantt route, relationships and the calendars register, so every tab
    # this leg compared itself against is a served screen now. Progress is the one that draws the module's own
    # milestones and legend, and it is the one that emits no served node.
    assert '"#/engineering/wbs"' in witness and '"#/engineering/progress"' in witness
    assert '"#/engineering/gantt"' not in witness, \
        "map item 25 binds the gantt route; the hierarchy compares itself against an unbound tab"
    assert '"#/engineering/relationships"' not in witness, \
        "map item 26 binds the relationships route, so this leg may not call it the sample side"
    assert '"#/engineering/costs"' not in witness and '"#/engineering/calendars"' not in witness, \
        "map items 27 and 28 bind the costs tab and the calendars register, so a sibling leg has to pick an unbound tab for its sample side"
    assert 'document.querySelectorAll(".detail-table tbody tr")' in witness, \
        "progress stays sample only while its rows come from the shipped module, so the leg has to count them"
    assert "WB-CHIP-sibling-tab-is-labelled-sample" in witness
    assert "WB-CHIP-sibling-tab-holds-no-bound-rows" in witness
    assert "WB-CHIP-returning-restores-the-live-label" in witness
    assert witness.count('await scenario("WB-') >= 14, "the leg collapsed to fewer served scenarios than it shipped with"
    assert len(re.findall(r'record\("WB-', witness)) >= 120, "checks were dropped from the leg, not only renamed"

    # Item 23's own sentences are pinned the way item 22's are. A claim that leaves the document is a claim this
    # unit stopped proving, and the served figures are the ones a reader would otherwise take from a fixture: the
    # red chain, the battery count, the two contracts, the route that answers empty, the coordinate the map had
    # to re-read for this unit's own insertions, and the honest state of the booted leg.
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(encoding="utf-8")
    item = map_doc.split("23. **The Engineering wbs tab", 1)[1].split(
        "## 5. The data contract the screens bind to", 1
    )[0]
    for claim in (
        "What was wrong here before this unit changed anything.", "What stays open", "Coordinates:",
        "p6-wbs-master-api.v1", "p6-activity-master-api.v1", "p6_wbs_milestones", "WBS-CUBI-REF-003",
        "renderWbsExplorer", "countsAnswered: scheduleRows !== null", "detachedNodes", "duplicateIds",
        "milestonesCarried", "percent_complete_technique", "preview-rps-01", "4875-4883", "data-wbs-tree",
        "82 cases, 79 pass / 3 fail", "96 pass / 0 fail in 4431 ms", "7 defects, 7 caught",
        "39 passed / 2 failed", "1 failed / 43 passed", "routing-6-i18nstale.log", "125 checks over 14",
        "identity-wbs-tree.mjs", "The booted WBS leg ran at head 190c357cf", "Seven Engineering tabs remain",
        "eng.wbsSummary", "no sender anywhere in the", "149** resolvable coordinates", "**68** resolve where they",
        "7 plants, 7 caught", "src/construction_pm/http/project_lifecycle_routes.py", "source.js:580", ":586-589",
        "test_identity_environment_routing.py:1460",
    ):
        assert claim in item, claim


def test_app_boot_reads_its_stored_view_after_the_vocabularies_it_needs() -> None:
    """A stored Engineering view is restored while the module is still evaluating, so every vocabulary that
    restore reads has to be declared above it.

    ``RES_TABS`` sat two thousand lines below the restore when item 21 landed: opening the Resources tab,
    reloading the document, and nothing else was enough to hit the temporal dead zone, because the saved
    payload exists by then and the ``const`` does not. The identity document threw during module evaluation
    and never booted. The pin is textual because the failure is a load order, and the browser leg in
    ``identity-activities-tab.mjs`` is what shows the reload case running instead.
    """
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(encoding="utf-8")
    restore = app.index("const storedEng = readEngView();")
    assert restore > 0
    for name in ("RES_TABS", "RES_GRANS", "ACT_TABS", "ACT_MODES"):
        declared = app.index(f"const {name} =")
        assert declared < restore, f"{name} is read by the restore at {restore} and declared at {declared}"
        used = app.index(f"{name}.includes(storedEng")
        assert declared < used, f"{name} is used at {used} before it is declared at {declared}"
    # Both bound tabs' view state round-trips, and neither stores a selection the reads did not answer.
    assert "res: state.eng.res," in app and "act: state.eng.act," in app
    assert 'typeof storedEng.act.sel === "string" ? storedEng.act.sel.slice(0, 60) : null' in app


def test_served_gantt_witness_reads_the_routes_and_frames_it_claims() -> None:
    """Item 25's distinguishing claim is that two of the nine addresses the bound tab spends are refused by the
    routes - ``/p6/schedule/snapshots`` answers 405, ``/p6/comparisons/latest`` answers 409 - and that the tab
    prints those answered codes instead of a critical path or a baseline comparison.

    A fixture can answer anything, including a 200 the composed runtime never gives, so the refusal codes have to
    come from a served runtime; and a leg is evidence only while something reads it. Every line below refuses a
    way this leg could go soft: probing fewer than the nine addresses the resolver spends, typing a refusal code
    into the harness instead of reading it from the route, charging its own probes to the screen's load, taking a
    bar's geometry from a class name rather than from the served pair, comparing a wrapper dataset through a
    whitelist that drifts from the renderer's own marker list, naming a project of its own instead of ranking the
    register, or accepting the authored schedule it exists to exclude.
    """
    witness = (ROOT / "apps" / "web" / "e2e" / "identity-gantt-served.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    sample = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "data.js").read_text(encoding="utf-8")

    # Shared harness, and a report that names the tree it witnessed.
    assert 'import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";' in witness
    assert 'import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";' in witness
    assert "await ensurePreview(baseUrl, log)" in witness
    assert "stampWitnessReport(report, scenarios)" in witness
    assert "head = gitHead()" in witness and "gitHead: head," in witness
    assert "testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head," in witness
    assert "if (witness) await witness.stop();" in witness
    assert 'writeFileSync(join(outDir, "identity-gantt-served.json")' in witness
    assert 'if (report.status !== "passed") process.exitCode = 1;' in witness, "a red leg must be a red run"

    # Nine addresses: seven made together, two only because an answer names them. The leg's in-page block and the
    # route-side block are the same seven in the same order, and the resolver's own block is those seven plus the
    # two derived ones - so a read added to the screen without being witnessed is a red pin here.
    assert re.findall(r'grab\(base \+ "(/p6/[a-z/._-]+)"\)', witness) == [
        "/p6/activities", "/p6/schedule/settings", "/p6/baselines", "/p6/constraints",
        "/p6/relationships", "/p6/schedule/snapshots", "/p6/comparisons/latest",
    ], "the leg's parallel probes moved away from the seven the resolver spends"
    assert re.search(r'const seven = \[\["activities", "/p6/activities"\], \["settings", "/p6/schedule/settings"\],',
                     witness), "the route-side block no longer asks the same seven in the same order"
    read_block = resolver.split("async function runGantt", 1)[1].split("function failGantt", 1)[0]
    assert re.findall(r"readJson\(`\$\{base\}(/p6/[a-z/._-]+)`\)", read_block) == [
        "/p6/activities", "/p6/schedule/settings", "/p6/baselines", "/p6/constraints",
        "/p6/relationships", "/p6/schedule/snapshots", "/p6/comparisons/latest",
    ], "the resolver's seven parallel reads changed shape"
    assert "${base}/p6/baselines/${encoded(chosen.id)}/activities" in read_block, (
        "the window read must stay addressed by the id the list answers")
    assert "${base}/p6/calendars/${encoded(namedCalendar.calendar_id)}/${encoded(namedCalendar.calendar_version)}/day-facts" in read_block, (
        "the exception layer must stay addressed by the calendar the settings read names")
    assert read_block.count("readJson(") == 9, "a tenth address joined the tab"
    for follow in ('"/p6/baselines/" + encodeURIComponent(String(chosen.baseline_id)) + "/activities"',
                   '"/p6/calendars/" + encodeURIComponent(String(cal.calendar_id)) + "/"'):
        assert witness.count(follow) == 2, f"{follow} is asked in only one of the two blocks"
    for contract in ("p6-activity-master-api.v1", "p6-project-schedule-settings-api.v1", "p6-baseline-api.v1",
                     "p6-baseline-activity-api.v1", "p6-constraint-api.v1", "p6-relationship-api.v1",
                     "p6-calendar-day-facts.v1"):
        assert contract in witness and contract in resolver, contract
    assert 'const CLAIMED = ["/p6/schedule/snapshots", "/p6/comparisons/latest"];' in witness, (
        "the two expected refusals are an enumerated list, not prose")

    # The codes are read, never retyped: the leg's own text must not contain a refusal code it intends to match.
    for code in ("P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED", "COMPARISONS_NOT_A_REFLECTION",
                 "error.comparisons.not_a_reflection", "error.request.invalid"):
        assert code not in witness, f"{code} is typed into the harness, so the leg no longer reads it from a route"
    for code in ("SCHEDULE_SNAPSHOT_NOT_READABLE", "BASELINE_COMPARISON_NOT_READABLE"):
        assert witness.count(f'"{code}"') == 2, f"{code} must appear only in the negative that excludes the client code"
    for code in ("SCHEDULE_SNAPSHOT_NOT_READABLE", "BASELINE_COMPARISON_NOT_READABLE", "PROJECT_CALENDAR_NOT_NAMED"):
        assert f'{{ code: "{code}", retryable: false }}' in resolver, code

    # Frames: every hook the leg reads is one the bound screen publishes, so a renamed hook fails the pin instead
    # of quietly turning the leg into a fetch test.
    for hook in ("[data-gantt-served]", "[data-gantt-table]", "[data-gantt-ruler]", "[data-gantt-chart]",
                 "[data-gantt-timebase]", "[data-gantt-baseline]", "[data-gantt-constraints]", "[data-gantt-logic]",
                 "[data-gantt-calendar]", "[data-gantt-refusals]", "[data-gantt-gaps]", "[data-gantt-provenance]",
                 "[data-gantt-panel]", "[data-gantt-census]", "[data-gantt-axis-note]", "[data-gantt-legend]",
                 "[data-gantt-bar]", "[data-gantt-constraint]", "[data-gantt-exception]", "tr.gs-row",
                 '[data-action="source-retry"]', '[data-field="ganttFilter"]', ".eng-nav a[href="):
        assert hook in witness, hook
    for hook in ("data-gantt-served", "data-gantt-row", "data-gantt-bar", "data-gantt-axis-dates",
                 "data-gantt-axis-values", "data-gantt-cpm-code", "data-gantt-comparison-code",
                 "data-gantt-links-drawn", "data-gantt-exception", "data-field=\"ganttFilter\"",
                 "data-action=\"source-retry\""):
        assert hook in screen, hook
    # The fifteen wrapper markers are the renderer's own list, held by the leg as a list rather than as a
    # comparison against whatever the element happens to carry.
    assert 'const WRAPPER_KEYS = ["ganttRows", "ganttBaselineBars", "ganttActualBars", "ganttPainted", "ganttUnpainted",' in witness
    assert len(re.findall(r'"gantt[A-Za-z]+"', witness.split("const WRAPPER_KEYS = [", 1)[1].split("];", 1)[0])) == 15
    markers = re.findall(r'data-gantt-([a-z-]+)="\$\{', screen.split("data-gantt-served", 1)[1].split('">', 1)[0])
    assert len(markers) == 15, markers
    # The bars carry their own served dates, so a percentage the harness cannot recompute is a disagreement.
    for own in ("function recompute(read)", "function foldRefusal(read)", "async function readChart(page, projectId)",
                "LOAD_READS", "FOLLOW_UPS", "CRITICALITY_SETTINGS", "NOT_DRAWN", "TEMPLATE_KEYS"):
        assert own in witness, own
    for probe in ("GT-ROUTES-the-seven-parallel-addresses-answer-as-the-tab-says",
                  "GT-PAINT-the-wrapper-declares-the-answer-s-own-figures",
                  "GT-BARS-every-painted-bar-is-a-served-pair",
                  "GT-AXIS-the-axis-is-the-union-of-served-dates",
                  "GT-CARDS-the-provenance-line-prints-the-nine-statuses-as-answered",
                  "GT-REFUSAL-the-screen-prints-the-answered-codes",
                  "GT-VIEW-a-filter-asks-the-server-nothing",
                  "GT-CHIP-the-gantt-count-is-the-master-s-row-count",
                  "GT-CLEAN-everything-the-session-asked-was-a-get",
                  "GT-RELOAD-the-reopened-document-asks-the-addresses-the-first-load-asked",
                  "GT-QUIET-everything-asked-across-the-documents-was-a-get"):
        assert probe in witness or probe.split("-")[0] + "-" in witness, probe
    assert witness.count("const truth = recompute(") >= 8, (
        "the fold is recomputed in every scenario that compares a figure to it")

    # The load census is frozen at paint, so the leg's own route probes cannot be charged to the screen, and the
    # nine paths are compared as a set rather than counted.
    assert "loadCensus = requests.slice();" in witness
    assert 'method: "POST"' not in witness, "the gantt leg may not write through the platform"
    assert 'const loadedPaths = (loadCensus || []).map((entry) => pathOf(entry.url)).filter((p) => p.includes("/p6/")).sort();' in witness
    assert "/p6/schedule/snapshots" in witness and "/p6/comparisons/latest" in witness

    # The project is ranked out of the served register by the figures only a runtime can give, and no id authored
    # in this file can be what the leg agrees with.
    assert 'fetch("/api/projects"' in witness
    assert "GT-ENTRY-register-non-empty" in witness
    assert "GT-ENTRY-the-target-is-the-richest-schedule-in-the-register" in witness
    assert "GT-ENTRY-the-answering-read-is-on-the-measured-contract" in witness
    assert "CUBI-REF" not in witness, "the witness may not name a project of its own"
    invented = re.findall(r'^const INVENTED = \[([^\]]*)\]', witness, re.M)[0]
    names = [n.strip().strip('"') for n in invented.split(",") if n.strip()]
    assert len(names) >= 8, names
    for name in names:
        assert name in sample, f"{name} is banned by the witness but authored nowhere, so the ban never bites"

    # The reload finding is measured: a CDP reload of the live address, then the deep-link half on the address
    # where the fragment survives, and the stored window is the one the module writes back.
    assert 'page.cdp.send("Page.reload", { ignoreCache: false })' in witness
    assert "page.evaluate(`location.reload()" not in witness
    assert 'const deepHref = `${baseUrl}/identity/?project=${encodeURIComponent(target)}#/engineering/gantt`;' in witness
    assert 'page.cdp.send("Page.navigate", { url: deepHref })' in witness
    assert 'painted === true && after.hash === "#/engineering/gantt" && after.tab === "#/engineering/gantt"' in witness
    assert 'const KEY = "cubi-design-proto:eng-view:v1";' in witness

    # The boundary is witnessed from both sides. Unit 25 could still use the relationships tab as its sample half;
    # map items 26 and 28 served relationships and the calendars register, so the track now compares itself
    # against progress, and the chip claim inverts with it. screens-eng.js:92-102 prints a tab's count only while
    # that tab's own state is ready, so the edge figure an authored table advertised may never come back.
    assert '"#/engineering/gantt"' in witness and '"#/engineering/progress"' in witness
    assert "GT-CHIP-the-progress-tab-is-not-a-served-track" in witness
    assert "GT-CHIP-the-progress-tab-risk-list-is-the-module-s-critical-activities" in witness
    assert "GT-CHIP-no-tab-without-an-answered-read-prints-a-count" in witness
    assert '["costs", "progress", "baselines", "calendars", "reports", "relationships"]' in witness, (
        "the chip negative is carried as a list, and map item 27 moves costs into its bound-but-unopened half")
    assert "GT-CHIP-the-header-claims-no-authored-edge-count" in witness
    # The scope-chip walk retired with the calendars sample side: map item 28 made that tab the register's, so
    # the claims move from the book's three scopes to the risk list the module authors and the authored
    # milestones beside it. The retired names are carried below as gone, not asserted as live.
    assert "GT-CHIP-the-progress-tab-milestones-are-the-screen-s-own-authored-rows" in witness
    assert "GT-CHIP-the-progress-tab-asks-the-platform-nothing" in witness
    assert ".cal-tab[data-scope=" not in witness, "the scope walk retired with the calendars sample side"
    assert "(m.calendars || []).map((c) => [String(c.id), String(c.scope)])" not in witness, \
        "a book harvest cannot outlive the tab that drew the book"
    for gone in ("GT-CHIP-the-relationships-tab-is-not-a-served-track",
                 "GT-CHIP-the-relationships-chip-counts-the-module-not-the-read",
                 "GT-CHIP-the-unbound-tabs-print-no-count-and-relationships-does",
                 "GT-CHIP-the-calendars-tab-is-not-a-served-track",
                 "GT-CHIP-the-calendars-tab-rows-are-the-module-s-book",
                 "GT-CHIP-the-calendars-tab-prints-the-selected-scope-of-the-module-s-book",
                 "GT-CHIP-each-calendars-scope-chip-prints-its-own-authored-rows"):
        assert gone not in witness, \
            f"{gone} asks a served tab to prove it is sample"
    assert witness.count('await scenario("GT-') >= 14, "the leg collapsed to fewer served scenarios than it shipped with"
    assert len(re.findall(r'record\("GT-', witness)) >= 180, "checks were dropped from the leg, not only renamed"
    assert len(set(re.findall(r'await scenario\("(GT-[A-Z]+)"', witness))) == 14


def test_map_item_25_states_the_facts_its_own_leg_measured() -> None:
    """The document is part of this unit's deliverable, so its sentences are pinned the way item 23's are.

    Item 25 is the first item whose claims are mostly *numbers a served runtime answered*, which is exactly the
    class of claim a later edit can soften without noticing: a refusal re-described as a gap, a census taken from
    a fixture, a leg that has not run written as though it had. The slice is bounded on both ends - it must start
    on this item's own heading and stop at the section header, so a claim cannot be satisfied by an earlier item.
    """
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(encoding="utf-8")
    head = map_doc.index("25. **The Engineering gantt tab")
    item = map_doc[head:map_doc.index("## 5. The data contract the screens bind to", head)]
    assert "24. **" not in item, "the slice reached back into item 24, so a claim there would pass here"
    for claim in (
        "What was wrong here before this unit changed anything.", "What stays open", "Coordinates:", "Gates.",
        "p6-project-schedule-settings-api.v1", "p6-baseline-activity-api.v1", "p6-calendar-day-facts.v1",
        "P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED", "COMPARISONS_NOT_A_REFLECTION",
        "error.comparisons.not_a_reflection", "SCHEDULE_SNAPSHOT_NOT_READABLE", "PROJECT_CALENDAR_NOT_NAMED",
        "2026-01-01 off local", "CUBI-REF-002-CAL-SITE", "START_NO_EARLIER_THAN", "FS 143", "59 carry a lag",
        "449 distinct days", "842 values", "routes_sent 25", "2026-09-01..2027-07-31", "renderScheduleWorkspace",
        "getUTCDay()", "sampleSurface", "add-wbs", "toggle-wbs", "eng.gtTitle", "192 checks over 14",
        "108 tests / 108 pass / 0 fail", "44 passed", "179/187", "189/192", "boot-leg-5.log", "gate-source-6.log",
        "identity-gantt-served.mjs", "0 coordinates do not resolve", "Relationships is the last",
    ):
        assert claim in item, claim
    # The four figures of the served suite move together; a claim that drops one while keeping another is a claim
    # this unit stopped proving.
    assert item.count("192/192") >= 2, "the leg's pass count is stated once without its scenario count"
    assert "no write" in item and "zero" in item, "the tab's read-only claim has to be in the pinned slice"


def test_the_bound_gantt_screen_leaves_no_control_orphaned() -> None:
    """A bound screen owns its controls in both directions: it may not offer one the shell cannot answer, and it
    may not delete the last sender of a control that other surfaces still paint.

    Item 25 removed the authored schedule workspace from `screens-eng.js` - the grid, the dock, the resizer, the
    three view-mode buttons, the filter strip and the legend - and those handlers stay in `app.js`. That is the
    hazard this pin exists for: a future pass deletes a case that is still reachable, or a screen adds a button
    that does nothing. Both directions are measured here rather than argued, and the two handlers item 23 recorded
    as sender-less are pinned so the pair cannot quietly grow.
    """
    app = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "app.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    eng = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-eng.js").read_text(encoding="utf-8")
    other = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-other.js").read_text(encoding="utf-8")

    # Forward direction: the served track emits three interactive hooks and the shell answers each by name.
    block = screen.split("export function renderGanttServed", 1)[1].split(
        "/** The constraint window as the read answered it", 1)[0]
    assert sorted(set(re.findall(r'data-action="([a-z0-9-]+)"', block))) == ["source-retry"]
    assert sorted(set(re.findall(r'data-field="([A-Za-z]+)"', block))) == ["ganttFilter"]
    assert 'case "source-retry":' in app and 'el.matches(\'[data-field="ganttFilter"]\')' in app
    assert 'const gtRow = e.target.closest("tr[data-gantt-row]");' in app
    assert "if (gtRow) ganttSelectRow(gtRow.dataset.id);" in app
    assert re.search(r'else if \(state\.route\.name === "engineering" && state\.route\.sub === "gantt"\) loadGantt\(\{ force: true \}\);', app)
    assert 'if (name === "engineering" && state.route.sub === "gantt" && ganttState().status === "idle") loadGantt();' in app

    # The five preference cases the strip of the sample bar dropped, restored because their senders live outside
    # it - four painted by Settings and the bound Activities drawer, one by the sample portfolio ternary.
    for case in ("density", "set-theme", "set-lang", "detail-tab", "open-project"):
        assert f'case "{case}":' in app, case
    for key in ("set-theme", "set-lang", "density"):
        assert f'data-action="{key}"' in other, f"{key} has no sender left in the settings screen"
    assert 'data-action="${live ? "open-live-project" : "open-project"}"' in other
    assert "open-project" in other
    assert 'role="tab"' in eng, "the drawer tab rail is what still sends detail-tab"

    # Backward direction: the pair item 23 recorded stays exactly a pair.
    for dead in ("add-wbs", "toggle-wbs"):
        assert f'case "{dead}"' in app
        assert f'"{dead}"' not in screen and f'"{dead}"' not in eng and f'"{dead}"' not in other, (
            f"{dead} has a sender again, so the map sentence about it is stale")

    # The island item 25 stopped routing stays unreachable: app.js imports the live screen from screens-eng.js
    # and never the duplicate that renders the sample workspace.
    core_import = re.search(r'import \{([^}]*)\} from "\./screens-core\.js";', app).group(1)
    eng_import = re.search(r'import \{([^}]*)\} from "\./screens-eng\.js";', app).group(1)
    assert "renderEngineering" in eng_import and "renderEngineering" not in core_import
    assert "renderGanttServed" in re.search(r'import \{([^}]*)\} from "\./screens-core\.js";', eng).group(1)
    for orphan in ("eng-view", "gantt-zoom", "resize-start"):
        assert f'data-action="{orphan}"' in screen, orphan
        assert f'"{orphan}"' not in app and f'"{orphan}"' not in eng, (
            f"{orphan} is answered again, so the dead-island note in item 25 is stale")


def test_served_relationships_witness_reads_the_routes_and_frames_it_claims() -> None:
    """Item 26's distinguishing claim is that the tab spends five GETs and four answer, while
    ``GET /p6/schedule/snapshots`` answers 405 with the route's own code - and that the lag register answers 200
    with an empty ``assignments`` member, a state the screen has to print as an answered-empty register rather
    than as a refusal, which no fixture-following harness can tell apart.

    A leg is evidence only while something reads it, so every line below refuses one way this leg could go soft:
    probing fewer than the five addresses the resolver spends, typing a route's code into the harness, charging
    its own entry probes to the tab's load, scoping a card claim to a wrapper that carries the same marker,
    comparing a painted sentence against a dictionary key it never harvested, accepting the authored sixteen
    links as the answer, naming a project of its own, or taking a figure from the screen instead of recomputing
    it from the same five envelopes.
    """
    witness = (ROOT / "apps" / "web" / "e2e" / "identity-relationships-served.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    dictionary = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(encoding="utf-8")

    # Shared harness, and a report that says which network it witnessed: witness-boot.test.mjs enforces the shape,
    # these lines enforce that this leg joined it.
    assert 'import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";' in witness
    assert 'import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";' in witness
    assert "await ensurePreview(baseUrl, log)" in witness
    assert "stampWitnessReport(report, scenarios)" in witness
    assert "head = gitHead()" in witness and "gitHead: head," in witness
    assert "testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head," in witness
    assert "if (witness) await witness.stop();" in witness
    assert 'writeFileSync(join(outDir, "identity-relationships-served.json")' in witness
    assert 'if (report.status !== "passed") process.exitCode = 1;' in witness, "a red leg must be a red run"

    # Five addresses, in the resolver's own order, and the leg's in-page block is the only list: a read added to
    # the screen without being witnessed is a red pin here rather than an unchecked claim.
    reads = re.findall(r'\["(\w+)", "(/p6/[a-z/-]+)", (?:[A-Z_]+|null)\]', witness)
    assert reads == [("edges", "/p6/relationships"), ("overrides", "/p6/relationships/lag-calendar"),
                     ("activities", "/p6/activities"), ("settings", "/p6/schedule/settings"),
                     ("cpm", "/p6/schedule/snapshots")], f"the leg's read list moved: {reads}"
    read_block = resolver.split("async function runRelationships", 1)[1].split("function failRelationships", 1)[0]
    assert re.findall(r"readJson\(`\$\{base\}([^`]*)`\)", read_block) == [path for _, path in reads], (
        "the resolver reads addresses the leg does not probe, so their agreement proves nothing")
    assert read_block.count("readJson(") == 5, "a sixth address joined the tab"
    assert set(re.findall(r'"(/p6/[a-z/_-]+)"', witness)) == {path for _, path in reads}, (
        "a route address was added to the leg")
    for contract in ("p6-relationship-api.v1", "p6-relationship-lag-api.v1", "p6-activity-master-api.v1",
                     "p6-project-schedule-settings-api.v1"):
        assert contract in witness and contract in resolver, contract
    assert 'const CLAIMED = ["/p6/schedule/snapshots"];' in witness, (
        "the one expected refusal is an enumerated list, not prose")

    # The codes are read, never retyped: the leg's own text may not carry the string it intends to match, and the
    # client-side codes it does name are named only inside the negative that excludes them from the answers.
    for code in ("P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED", "error.request.invalid"):
        assert code not in witness, f"{code} is typed into the harness, so the leg no longer reads it from a route"
    for probe in ("RL-ROUTES-the-snapshot-read-refuses-a-get",
                  "RL-ROUTES-the-refusal-carries-a-code-and-a-message-key",
                  "RL-REFUSAL-the-resolver-folded-the-same-refusal",
                  "RL-REFUSAL-a-refusal-note-appears-under-a-card-exactly-when-its-read-refused",
                  "RL-CARDS-the-override-card-distinguishes-empty-from-unread"):
        assert probe in witness, probe

    # Frames: a card marker is scoped to the card element because the wrapper beside it carries the same name, so
    # an unscoped query reads the whole page as that one card. The marker count is the negative control.
    assert '"div.card[data-rel-" + name + "]"' in witness, "card claims are no longer scoped to the card element"
    assert '"div.context-note[data-rel-provenance]"' in witness, (
        "the provenance line is a context-note in the shipped markup; a div.card query for it matches nothing")
    assert ('const CARD_NAMES = ["network", "endpoints", "lag", "overrides", "calendar", "refusals", "gaps", '
            '"provenance"];') in witness
    assert "cardMarks: CARD_NAMES.map(" in witness and "RL-CARDS-each-card-marker-names-one-card" in witness
    for hook in ("[data-rel-served]", "tr.rl-row", '[data-action="rel-filter"]', "rel-write-blocked",
                 "[data-rel-census]", "[data-rel-integrity]", "[data-rel-provenance]", "[data-rel-table]",
                 "skeleton", "state-box"):
        assert hook in witness, hook
    emitted = set(re.findall(r"data-rel-([a-z-]+)", screen))
    for name in ("network", "endpoints", "lag", "overrides", "calendar", "refusals", "gaps", "provenance",
                 "served", "census", "integrity", "table"):
        assert name in emitted, f"{name} is scoped by the leg but emitted by no card"
    assert len(emitted) == 39, f"the served relationships markup changed shape: {len(emitted)} markers"

    # The wrapper census is the renderer's own list, held by the leg as 29 names rather than compared against
    # whatever the element happens to carry, and every edge row is checked against the seven members measured.
    wrapper = witness.split("const WRAPPER_KEYS = [", 1)[1].split("];", 1)[0]
    assert len(re.findall(r'"[A-Za-z]+"', wrapper)) == 29, "the wrapper marker list changed size"
    assert '"revDistinct"' in wrapper, "the revision marker is the odd name in the list; losing it loses a check"
    assert "RL-CENSUS-the-wrapper-declares-all-twenty-nine" in witness
    assert "RL-CENSUS-every-declared-marker-is-derived" in witness
    members = witness.split("const MEASURED_EDGE_MEMBERS = [", 1)[1].split("]", 1)[0]
    assert sorted(re.findall(r'"([a-z_]+)"', members)) == ["lag_unit", "lag_value", "predecessor_id",
                                                            "record_revision", "relationship_id",
                                                            "relationship_type", "successor_id"], members
    assert "RL-ROUTES-every-edge-carries-the-measured-members" in witness
    assert "RL-ROUTES-the-edges-carry-a-string-lag" in witness

    # Every sentence the leg compares painted text against has to be one the harvest carries. A key missing from
    # TEMPLATE_KEYS is not an error at the page: it is an empty string that every painted line contains, which
    # turns a negative claim red for a reason that has nothing to do with the screen.
    used = set(re.findall(r'T\["([A-Za-z0-9._-]+)"\]', witness))
    used |= set(re.findall(r'fill\(T, "([A-Za-z0-9._-]+)"', witness))
    used |= set(re.findall(r'templates\["([A-Za-z0-9._-]+)"\]', witness))
    harvested = set(re.findall(r'"([A-Za-z0-9._-]+)"',
                               witness.split("const TEMPLATE_KEYS = [", 1)[1].split("];", 1)[0]))
    assert used <= harvested, f"the leg compares against sentences it never harvests: {sorted(used - harvested)}"
    for key in sorted(harvested):
        assert dictionary.count(f'"{key}":') >= 2, f"{key} is absent from one of the two bundles"

    # The recomputation is the harness's own fold over the same five envelopes, and the pair helper is the one the
    # ledger actually yields: p6Reads returns objects, p6Pairs returns [method, path].
    for own in ("function recompute", "function foldRefusal",
                "const p6Reads = (ledger) => (ledger || []).filter(isP6);",
                "const p6Pairs = (ledger) => p6Reads(ledger).map((entry) => [entry.method, pathOfUrl(entry.url)]);",
                "tabLedgerFrom = sessionRequests.length;", "const tabLedger = sessionRequests.slice(tabLedgerFrom);"):
        assert own in witness, own
    assert "RL-CENSUS-painted-plus-unpainted-is-the-edge-count" in witness
    assert "RL-PAINT-the-resolver-reports-the-same-project" in witness
    assert 'method: "POST"' not in witness, "the relationships leg may not write through the platform"
    assert "RL-CLEAN-nothing-but-GET-was-ever-sent" in witness
    assert "RL-CLEAN-the-entry-probes-the-tab-is-not-charged-for-were-themselves-reads-only" in witness
    assert "RL-FILTER-restoring-all-costs-nothing-and-repaints-every-edge" in witness
    assert "RL-RETRY-the-retry-asked-nothing-else" in witness

    # The project is ranked out of the served register, so no id authored in this file can be what the leg agrees
    # with, and the register's own answers are what the entry probe checks.
    assert 'fetch("/api/projects"' in witness
    assert "response.json()" in witness, "the register answers an envelope; mapping over the Response is not a read"
    for probe in ("RL-ENTRY-register-non-empty", "RL-ENTRY-a-relationship-read-answers-edges",
                  "RL-ENTRY-the-answering-read-is-on-the-measured-contract",
                  "RL-ENTRY-the-lag-register-answers-empty-everywhere",
                  "RL-ENTRY-every-project-answers-lag-as-a-string"):
        assert probe in witness, probe
    assert "CUBI-REF" not in witness, "the witness may not name a project of its own"

    # The authored network is excluded by name from the file that authors it, and the ban is measured against the
    # module the page imports rather than a list this file types.
    assert 'await import("/identity/assets/js/data.js")' in witness
    for probe in ("RL-SAMPLE-the-module-still-authors-sixteen-links",
                  "RL-SAMPLE-no-painted-edge-is-an-authored-pair",
                  "RL-SAMPLE-the-sample-table-and-affordances-are-gone",
                  "RL-SAMPLE-the-bound-tab-has-no-sample-filter-input",
                  "RL-SAMPLE-the-still-sample-note-names-three-tabs-not-four"):
        assert probe in witness, probe
    assert "rel-page-table" in witness and '"filter-relationships"' in witness

    # The reload finding is measured: a CDP reload of the live address, then the deep link on the address where
    # the fragment survives, and the stored narrowing is the key the module writes back. The reopened document has
    # to be painted, not merely present, or the wait harvests the loading frame.
    assert 'page.cdp.send("Page.reload", { ignoreCache: false })' in witness
    assert "page.evaluate(`location.reload()" not in witness
    assert 'const deepHref = `${baseUrl}/identity/?project=${encodeURIComponent(target)}#/engineering/relationships`;' in witness
    assert 'page.cdp.send("Page.navigate", { url: deepHref })' in witness
    assert 'const KEY = "cubi-design-proto:eng-view:v1";' in witness or '"cubi-design-proto:eng-view:v1"' in witness
    assert "relTypeFilter" in witness
    assert '&& !wrap.querySelector(".skeleton") && document.querySelectorAll("tr.rl-row").length > 0; })()`' in witness, (
        "the reload wait has to require painted rows, not just a stored value on the select")
    assert "RL-RELOAD-a-stored-narrowing-reapplies-without-a-second-read" in witness

    # The tab boundary is witnessed from both sides. Seven of the ten Engineering tabs are bound now, so the
    # sample half of the rail is the three the screen's own usage note names, and a bound tab this session never
    # opened may print no number either - the claim `resources`, `costs` and `calendars` all belong to.
    assert '"#/engineering/relationships"' in witness
    for sample_tab in ("progress", "baselines", "reports"):
        assert f'"{sample_tab}"' in witness, sample_tab
    assert '"#/engineering/resources"' in witness, "the bound-but-unopened side lost resources"
    assert '"#/engineering/costs"' in witness and '"#/engineering/calendars"' in witness, (
        "map items 27 and 28 bind costs and calendars, so they leave the sample list and join this one")
    assert "RL-NAV-a-bound-tab-the-visitor-never-opened-prints-no-number" in witness
    assert "RL-NAV-the-sample-tabs-carry-no-count" in witness
    assert "RL-NAV-the-chip-is-not-the-authored-edge-count" in witness

    # Sixteen scenarios and the count of checks the green run reported: the leg may be extended by this unit, not
    # shortened by a later one.
    assert witness.count('await scenario("RL-') == 16
    assert len(set(re.findall(r'await scenario\("(RL-[A-Z]+)"', witness))) == 16
    assert len(re.findall(r'record\(["`]RL-', witness)) >= 150, "checks were dropped from the leg, not only renamed"
    assert "record(`RL-FILTER-${ty}-costs-the-platform-nothing`" in witness, (
        "the per-type filter checks are generated, so the count above cannot be read as the run's own")


def test_map_item_26_states_the_facts_its_own_leg_measured() -> None:
    """Item 26's claims are numbers a served runtime answered, which is the class of claim a later edit can soften
    without noticing: a 405 re-described as a gap, an answered-empty override register re-described as a refusal, a
    chip taken from the authored array instead of the read, a leg that has not run written as though it had.

    The slice is bounded on both ends - it starts on this item's own heading and stops at the section header - so a
    claim cannot be satisfied from item 25. Every string below is an artifact field, a shipped sentence or a gate
    figure this unit measured; a future edit that shortens one here has to change the measurement that produced it.
    """
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(encoding="utf-8")
    head = map_doc.index("26. **The Engineering relationships tab")
    item = map_doc[head:map_doc.index("## 5. The data contract the screens bind to", head)]
    assert "25. **The Engineering gantt" not in item, "the slice reached back into item 25, so a claim there would pass here"
    for claim in (
        "What was wrong here before this unit changed anything.", "What this unit bound.", "Five GETs and no write.",
        "What the runtime answered, as its own artifact records it",
        "What this unit deleted, and what deleting it exposed.", "Gates.", "Coordinates:", "What stays open.",
        "p6-relationship-api.v1", "p6-relationship-lag-api.v1", "p6-activity-master-api.v1",
        "p6-project-schedule-settings-api.v1", "P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED", "error.request.invalid",
        "RELATIONSHIP_EDITS_NOT_BOUND", "expected_revision", "routes_sent 9", "238 edges", "FS 143", "SS 65",
        "FF 30", "SF 0", "working-day", "238 joined on both ends", "cyclic no", "answered, and it is empty",
        "169 checks over 16", "25/48", "167/168", "rl-run5.log", "121 tests / 121 pass / 0 fail", "47 passed",
        "1 failed / 48 passed", "49 passed", "identity-relationships-served.mjs", "eng.rlTitle",
        "eng.rlOverrideEmpty", "renderRelationshipsPage", "state.eng.links.length", "0 coordinates do not resolve",
        "CUBI-REF-001", "relRows", "boundDetails", "source.js:4226",
    ):
        assert claim in item, claim
    for key in ("eng.relationshipsTitle", "eng.relationshipsSub", "eng.predecessorId", "eng.successorId"):
        assert key in item, f"{key} is this unit's orphan and has to be named, not summarised"
    # The leg's figures move together; a pass count without its scenario count, or a re-run without the settle
    # history, is a claim this unit stopped proving.
    assert item.count("169/169") >= 2, "the leg's pass count is stated once without its re-run"
    assert "no write" in item and "zero" in item, "the tab's read-only claim has to be in the pinned slice"
    # The register sentence is the one a reader uses to decide what the next unit is, so it is pinned as a count.
    assert "Five of the ten Engineering tabs are bound now" in item, "the live tab count is not stated as a count"
    assert "the next unit" not in item, "this item may not leave a tab described as still coming"


def test_served_costs_witness_reads_the_routes_and_frames_it_claims() -> None:
    """Item 27's distinguishing claim is that a tab which reaches its figures through two POSTs still wrote nothing:
    ``/p6/earned-value`` and ``/p6/earned-value/periods`` are read boundaries behind read-only route names, and the
    leg brackets the tab's own navigation with ``GET /api/projects/<id>`` so a moved revision goes red. It is also
    the precision claim - the boundary answers a thirty-place ``cost_performance_index`` and the screen it replaced
    typed ``0.98``.

    A leg is evidence only while something reads it, so every line below refuses one way this leg could go soft:
    probing fewer than the eight requests the resolver spends, restating a route's refusal code as a literal the
    harness compares against, letting a verb other than the two declared read POSTs into the session, scoping a
    card claim to a wrapper that carries the same marker, dropping the revision bracket, taking a figure from the
    screen instead of the route that answered it, naming a project of its own, or accepting the prototype's
    authored money and percentages anywhere on the bound surface.
    """
    witness = (ROOT / "apps" / "web" / "e2e" / "identity-costs-served.mjs").read_text(encoding="utf-8")
    resolver = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "source.js").read_text(encoding="utf-8")
    screen = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "screens-core.js").read_text(encoding="utf-8")
    dictionary = (ROOT / "apps" / "web" / "identity" / "assets" / "js" / "i18n.js").read_text(encoding="utf-8")

    # Shared harness, and a report that says which network it witnessed: witness-boot.mjs enforces the shape,
    # these lines enforce that this leg joined it.
    assert 'import { ensurePreview, stampWitnessReport } from "./witness-boot.mjs";' in witness
    assert 'import { artifactsDir, gitHead, launchChrome, Page } from "./preview-e2e.mjs";' in witness
    assert "await ensurePreview(baseUrl, log)" in witness
    assert "stampWitnessReport(report, scenarios)" in witness
    assert "head = gitHead()" in witness and "gitHead: head," in witness
    assert "testedCodeSha: process.env.CUBI_TESTED_CODE_SHA ?? head," in witness
    assert "if (witness) await witness.stop();" in witness
    assert 'writeFileSync(join(outDir, "identity-costs-served.json")' in witness
    assert 'if (report.status !== "passed") process.exitCode = 1;' in witness, "a red leg must be a red run"

    # Eight requests in the resolver's own order - six reads, then the two POSTs built from them - and the leg's
    # table is the only list: a resolver that starts asking something else is a disagreement, not an absorbable diff.
    reads = re.findall(r'^\s*\["(\w+)", "(GET|POST)", "(/[a-z0-9/-]+)", (?:[A-Z_]+|null)\]', witness, re.M)
    assert reads == [
        ("accounts", "GET", "/p6/cost-accounts"), ("expenses", "GET", "/p6/expenses"),
        ("periods", "GET", "/p6/financial-periods"), ("actuals", "GET", "/p6/activity-period-actuals"),
        ("baselines", "GET", "/p6/baselines"), ("context", "GET", "/workbench/context"),
        ("evm", "POST", "/p6/earned-value"), ("series", "POST", "/p6/earned-value/periods"),
    ], f"the leg's request list moved: {reads}"
    read_block = resolver.split("async function runCosts", 1)[1].split("function failCosts", 1)[0]
    assert re.findall(r"readJson\(`\$\{base\}([^`]*)`\)", read_block) == [p for _, m, p in reads if m == "GET"], (
        "the resolver reads addresses the leg does not probe, so their agreement proves nothing")
    assert re.findall(r"postJson\(`\$\{base\}([^`]*)`", read_block) == [p for _, m, p in reads if m == "POST"]
    assert read_block.count("readJson(") == 6 and read_block.count("postJson(") == 2, (
        "the load grew a request neither the leg nor this pin knows about")
    assert set(re.findall(r'"(/p6/[a-z0-9/_-]+)"', witness)) | {"/workbench/context"} == {p for _, _, p in reads}, (
        "a route address was added to the leg")
    for contract in ("p6-cost-account-api.v1", "p6-expense-api.v1", "p6-financial-period-api.v1",
                     "p6-activity-period-actual-api.v1", "p6-baseline-api.v1", "p6-earned-value-read-model.v1",
                     "p6-earned-value-period-series.v1"):
        assert contract in witness and contract in resolver, contract

    # The codes are read, never retyped. The one refusal code this leg may hold as a literal is the one this
    # client owns; a platform code quoted here would let the harness match a screen that typed it too.
    assert witness.count("COST_EDITS_NOT_BOUND") == 3, "the client's own code is the only literal this leg holds"
    for code in ("EVM_BASELINE_ID_REQUIRED", "EVM_CURRENCY_REQUIRED", "ROUTE_NOT_FOUND"):
        assert f'"{code}"' not in witness, f"{code} is quoted in the harness, so the leg no longer reads it from a route"
    for probe in ("CS-ENTRY-a-posted-snapshot-without-a-baseline-refuses-with-its-own-code",
                  "CS-ENTRY-the-earned-value-address-answers-nothing-to-a-get",
                  "CS-REFUSAL-the-evm-code-marker-is-empty-because-the-read-answered",
                  "CS-REFUSAL-the-series-code-marker-is-empty-because-the-read-answered",
                  "CS-REFUSAL-no-refusal-this-leg-cannot-name-appeared"):
        assert probe in witness, probe
    assert 'const CLAIMED_REFUSALS = ["/p6/earned-value", "/p6/earned-value/periods"];' in witness, (
        "the two expected refusals are an enumerated list, not prose")

    # The revision bracket is this leg's own reason to exist: a POST that moved the project would make the tab's
    # "eight reads and no write" sentence false, and three separate checks hold it.
    assert "const revisionBefore = await rev();" in witness and "const revisionAfter = await rev();" in witness
    for probe in ("CS-ROUTES-the-revision-bracket-closed-equal",
                  "CS-ENTRY-the-two-posted-reads-left-the-project-revision-alone",
                  "CS-CLEAN-the-bracket-closed-equal-across-the-tab-s-own-navigation",
                  "CS-CLEAN-the-project-revision-the-tab-reported-is-the-scope-s-own",
                  "CS-ROUTES-the-scope-in-the-envelope-agrees-with-the-bracket"):
        assert probe in witness, probe

    # No write verb, anywhere in the session, and the ledger the claim is read from is the whole session's.
    for verb in ('method: "PUT"', 'method: "PATCH"', 'method: "DELETE"'):
        assert verb not in witness, verb
    assert "let tabLedgerFrom = 0;" in witness and "tabLedgerFrom = sessionRequests.length;" in witness
    assert "sessionRequests.slice(tabLedgerFrom).filter((entry) => entry.method !== \"GET\")" in witness
    assert witness.count('method: "POST"') == 7, "the leg's own probes grew past the two read boundaries it declares"
    for probe in ("CS-CLEAN-every-post-was-a-declared-read-boundary",
                  "CS-LOAD-only-the-two-declared-addresses-were-posted",
                  "CS-RETRY-the-retry-sent-nothing-but-the-two-declared-posts",
                  "CS-CLEAN-the-tab-named-every-address-it-asked-for"):
        assert probe in witness, probe

    # Frames: a card marker is scoped to the card element because the wrapper beside it carries the same name, so
    # an unscoped query reads the whole page as that one card. The provenance line is a context-note in the
    # shipped markup, which a `div.card` query would match against nothing.
    assert '"div.card[data-cost-" + name + "]"' in witness, "card claims are no longer scoped to the card element"
    assert '"div.context-note[data-cost-provenance]"' in witness
    assert 'const CARD_NAMES = ["inputs", "precision", "rollups", "accounts", "expenses", "actuals", "periods", "series",' in witness
    assert "CS-CARDS-no-card-empties-into-a-typed-placeholder" in witness
    assert "CS-PAINT-every-card-mounted-exactly-once" in witness
    assert "CS-PAINT-seven-frames-answer-and-the-edits-frame-is-the-client-s-own" in witness, (
        "the eighth frame is this client's own refusal; a leg that counts eight ready frames is claiming a write bound")
    for hook in ("[data-cost-served]", "data-cost-figure", "data-cost-rollup-row", "data-cost-account-row",
                 "data-cost-expense-row", "data-cost-actual-row", "data-cost-period-row", "data-cost-series-row",
                 "cost-write-blocked", "skeleton", "state-box"):
        assert hook in witness, hook
    emitted = set(re.findall(r"data-cost-([a-z-]+)", screen))
    assert len(emitted) == 61, f"the served costs markup changed shape: {len(emitted)} markers"
    assert "kpis" in emitted and "figure" in emitted, "the KPI chips are the precision claim's only carrier"

    # The wrapper census is the renderer's own list, held by the leg as 48 names rather than compared against
    # whatever the element happens to carry, and the two measured member sets are what the rows still have to carry.
    wrapper = witness.split("const WRAPPER_KEYS = [", 1)[1].split("];", 1)[0]
    assert len(re.findall(r'"[A-Za-z]+"', wrapper)) == 48, "the wrapper marker list changed size"
    assert '"costEditsCode"' in wrapper and '"costPveva"' in wrapper, (
        "the two markers that carry this tab's refusals are the ones a rewritten list loses first")
    assert "CS-CENSUS-the-wrapper-declares-no-marker-this-leg-cannot-check" in witness
    assert "CS-CENSUS-every-wrapper-marker-matches-its-payload" in witness
    # The arithmetic-total row was removed at the first booted run: it re-derived each marker's census key by
    # name-mangling a wrapper name, and no shipped name survives that mangling, so it measured this file's spelling
    # rather than the tab. What replaces it is the table plus the one double measurement the tab admits to, and the
    # row that refused to pass an integer it could not name - which is how the scope revision surfaced.
    assert "CS-CENSUS-no-census-marker-restates-another-marker-s-count" in witness, (
        "the tab's whole money claim is that it counts served rows instead of restating one count twice")
    assert "CS-CENSUS-the-painted-rollup-count-is-the-answered-one" in witness
    assert "CS-CENSUS-every-integer-marker-is-a-count-or-a-revision-this-leg-can-name" in witness, (
        "an integer the leg cannot name is a figure the tab may be typing")
    for const, members in (("MEASURED_ACCOUNT_MEMBERS", ["account_id", "description", "name", "parent_account_id"]),
                           ("MEASURED_ACTUAL_MEMBERS", ["actual_cost", "actual_id", "actual_units", "activity_id",
                                                         "currency", "note", "period_id", "unit"])):
        row = witness.split(f"const {const} = [", 1)[1].split("]", 1)[0]
        assert sorted(re.findall(r'"([a-z_]+)"', row)) == sorted(members), const
    assert 'const MONEY_FIELDS = ["planned_cost", "actual_cost", "remaining_cost", "at_completion_cost"];' in witness, (
        "the no-amount badge has to rest on four named members, not on a scan for anything money-shaped")

    # Every sentence the leg compares painted text against has to be one the harvest carries, and one the shipped
    # dictionary holds in both bundles. A key missing from TEMPLATE_KEYS reads as an empty string every line contains.
    used = set(re.findall(r'T\["([A-Za-z0-9._-]+)"\]', witness))
    used |= set(re.findall(r'fill\(T, "([A-Za-z0-9._-]+)"', witness))
    used |= set(re.findall(r'templates\["([A-Za-z0-9._-]+)"\]', witness))
    harvested = set(re.findall(r'"([A-Za-z0-9._-]+)"', witness.split("const TEMPLATE_KEYS = [", 1)[1].split("];", 1)[0]))
    assert len(harvested) == 77, f"the harvested sentence list changed size: {len(harvested)}"
    assert used <= harvested, f"the leg compares against sentences it never harvests: {sorted(used - harvested)}"
    for key in sorted(harvested):
        assert dictionary.count(f'"{key}":') >= 2, f"{key} is absent from one of the two bundles"

    # Precision, which is the claim a fixture cannot make: the route's characters have to survive to the page.
    for probe in ("CS-KPI-cpi-arrives-longer-than-two-places-and-is-printed-that-way",
                  "CS-KPI-no-header-figure-was-rounded-to-a-short-string",
                  "CS-KPI-the-six-chips-are-the-read-model-s-own-member-names",
                  "CS-KPI-the-variance-carries-the-sign-the-route-gave-it"):
        assert probe in witness, probe
    assert "const SNAPSHOT_MEMBERS = [" in witness and witness.count("SNAPSHOT_MEMBERS") >= 4
    # The prototype's money, percentages and rounded indices are named once, as the negative they are used for.
    assert witness.count("const AUTHORED_FIGURES = [") == 1
    for literal in ('"128M"', '"0.98"', '"82%"'):
        assert witness.count(literal) == 1, f"{literal} appears outside the authored-figure list, so a claim is being matched against itself"
    for probe in ("CS-SAMPLE-the-renderCosts-function-is-not-what-painted",
                  "CS-SAMPLE-no-authored-figure-the-reads-did-not-also-answer",
                  "CS-SAMPLE-the-data-module-does-not-decide-a-printed-figure",
                  "CS-SAMPLE-the-currency-is-the-read-s-and-not-the-header-s",
                  "CS-SAMPLE-the-legacy-toolbar-entry-is-gone"):
        assert probe in witness, probe

    # Re-read behaviour: a retry and a reload have to ask the same eight and answer the same figures, which is the
    # only way the painted numbers are known to come from the platform rather than from a cache.
    for probe in ("CS-RETRY-the-retry-asked-the-same-eight-addresses", "CS-RETRY-the-figures-did-not-change",
                  "CS-RETRY-the-rows-were-re-painted-not-cached",
                  "CS-RELOAD-the-document-asked-the-eight-addresses-again", "CS-RELOAD-the-answers-are-the-same-figures"):
        assert probe in witness, probe
    assert "function foldRefusal(entry)" in witness, "a refusal folded by hand is a refusal this leg described rather than read"

    # The project is ranked out of the served register, so no id authored in this file can be what the leg agrees
    # with, and the navigation claims are stated against the shell's own tab list.
    assert 'fetch("/api/projects"' in witness
    assert "response.json()" in witness, "the register answers an envelope; mapping over the Response is not a read"
    assert "CUBI-REF" not in witness, "the witness may not name a project of its own"
    for probe in ("CS-NAV-the-ten-tabs-are-the-shell-s-own-list",
                  "CS-NAV-a-bound-tab-this-session-never-opened-prints-no-number",
                  "CS-NAV-every-still-sample-tab-has-no-count",
                  "CS-NAV-the-costs-chip-is-current"):
        assert probe in witness, probe
    assert '"#/engineering/costs"' in witness, "the tab is opened by the route a visitor uses"
    TAB_CUT = 'const tabRequests = (ledger, from) => (ledger || []).slice(from).filter(isApi).filter(isTabRead);'
    assert TAB_CUT in witness, (
        "the tab's traffic is cut out of the session ledger twice - API requests, then the tab's own eight reads - so"
        " the identity shell's boot is not charged to the window the census measures")
    assert "const tab = tabRequests(sessionRequests, tabLedgerFrom);" in witness

    # Twenty-one scenarios and the checks the leg declares: the leg may be extended by a later unit, not shortened.
    assert witness.count('await scenario("CS-') == 21
    assert len(set(re.findall(r'await scenario\("(CS-[A-Z]+)"', witness))) == 21
    assert len(re.findall(r'record\(["`]CS-', witness)) == 169, "checks were dropped from the leg, not only renamed"
def test_map_item_27_states_the_facts_its_own_probe_measured() -> None:
    """Item 27 is the first bound tab whose figures arrive through two POSTs, so the softenings this pin refuses are
    specific to it: a read boundary re-described as a write, an unpopulated register member re-described as an
    amount, a served decimal rounded on the page, one open period quietly generalised, and - the claim this unit
    cannot make yet - a booted leg written up as though it had run.

    The slice is bounded on both ends - it stops at item 28's heading now that the unit after it has landed - so
    no claim can be satisfied from item 26. Each string is verbatim text that
    came out of `git show` at the cut base, out of the four cost probe logs, out of the shipped files, or out of a
    gate this unit ran, and the comparison collapses runs of whitespace because the document wraps mid-sentence.
    A future edit that changes one of these has to change the measurement behind it.
    """
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(encoding="utf-8")
    assert map_doc.count("27. **The Engineering costs tab") == 1, "the document carries two item 27s"
    head = map_doc.index("27. **The Engineering costs tab")
    item = map_doc[head:map_doc.index("28. **The Engineering calendars tab", head)]
    assert "26. **The Engineering relationships" not in item, (
        "the slice reached back into item 26, so a claim there would pass here")
    flat = " ".join(item.split())

    # The paragraph order the register uses for a binding unit, so a later edit cannot drop the honest one.
    for section in (
        "What was wrong here before this unit changed anything.", "What this unit bound.",
        "Six GETs, two POSTs, and no write verb.", "What the runtime answered, as the probe records it",
        "The screen.", "What this unit deleted, and what deleting it left behind.", "Gates.", "Coordinates:",
        "What stays open.",
    ):
        assert section in flat, section

    # The cut base, as that head holds it: the invented chips, both authored arrays, the page-side subtraction, the
    # toolbar command and the dead twin. These are the claims a rebase can silently invalidate.
    for base in (
        "`21.9M`", "`0.98`", "[148, 3068, 3696, 806, 0, 0]", "[164, 6260, 6000, 3216, 2720, 3920]",
        "va = w.cost - forecast", "renderCosts", "`demoFeature`", "entry at `screens-eng.js:134`",
        "`BOUND_TABS` read", "relationships\"] }",
    ):
        assert base in flat, base

    # The read family and its boundaries, named the way the shipped code names them.
    for bound in (
        "eleven ids now", "`source.js:34`", "five 200 GETs, two 404 GETs and two 400 POSTs",
        "logged to `D:/Temp/u27/probe-cost.log`", "`/p6/earned-value/periods`",
        "read boundaries behind read-only route names", "ROUTE_NOT_FOUND", "EVM_BASELINE_ID_REQUIRED",
        "etc_method: PF_CPI", "COST_EDIT_NOT_BOUND", "`project_lifecycle_routes.py:12503`",
    ):
        assert bound in flat, bound

    # What the platform answered. The register carries no amount, no expense names a WBS element, one period of
    # twenty-three is open, and the decimals are printed to the precision the read model chose.
    for served in (
        "**no amount member on any of them**", "`wbs_id` on none of them", "`distinct_periods 1`",
        "`CUBI-REF-001-PER-23`", "`data_date` 2026-11-22", "revision was 1 before and 1 after",
        "planned_value 185888888.7371428571428571429", "cost_performance_index 0.9746582427716610500744935249",
        "thirty places", "`wbs_rollups` 48", "`period_earned_value_available` **false**",
        "EARNED_VALUE_IS_CURRENT_PROGRESS_SNAPSHOT", "PERIOD_ACTUAL_COST_EXCLUDES_EXPENSES",
        "PLANNED_VALUE_IS_TIME_PHASED_AT_PERIOD_END",
    ):
        assert served in flat, served

    # The screen and the dictionary, measured in this tree.
    for here in (
        "`renderCostsServed` at `screens-core.js:2391-2704`", "314 lines and 24,688 characters",
        "61 distinct `data-cost-*` markers", "`data-cost-requests` at `:2496` says eight", "56 `eng.cs*` keys",
        "`:3128-3132` that counted six bound surfaces at that head", "is 527 lines at the cut base and 528",
        "`eng.costsTools` is not orphaned",
    ):
        assert here in flat, here

    # The gates. 131 identity-source tests, 50 routing tests as shipped, the pin that makes it 51, and the booted
    # legs: this unit's leg green on the file that ships, and both siblings this unit moved green at this head. The
    # leg's declared shape is still asserted from its source because `.gitignore:20` keeps the artifact out of every
    # checkout - the reason changed, the assertion did not.
    for gate in (
        "131 tests / 131 pass / 0 fail", "**50** (**50 passed**)", "makes it **51**", "`pin27-bite.py`",
        "five plants, five reds, the map byte-identical afterwards",
        "The control ran a second time after the booted leg rewrote that paragraph",
        "**1 failed**, then **1 passed** as shipped",
        "1790 lines, 21 scenarios, 169 declared checks", "169 declared checks", "then **186/186**",
        "identity-costs-served.json` records `status passed`", "booted-27-merged.log",
        "act-merged.log", "res-merged.log", "four shipping states", "head `45ee01970`",
        "a green artifact has to be the artifact of the file that ships",
        "cs-run6.log", "cs-run7.log", "cs-run8.log",
        "harness-selectors.test.mjs:3803", "71 tests / 71 pass / 0 fail",
        "the escape is doubled, and the harness suite answers", "`.gitignore:20`",
        "**169/169** over 16 scenarios", "**194/194** over 14 scenarios",
        "answered **47/47** over 10 scenarios", "**99/99**", "**125/125**",
        "every one of the six bound tabs has a booted",
        "the pin asserts the leg's declared shape from its source instead of a result",
        "**82** map numbers", "**24** hand needles", "`apply-27o.py` re-pointed **10** coordinate values in **8**",
        "0 coordinates do not resolve", "`resolve-27.py`", "**650** tokens document-wide",
        "carries it as a merge and re-emits", "`:2404`->`:2421` (twice)",
        "`:3178`->`:3195`", "`:3224`->`:3241`", "`:3417-3428`->`:3434-3445`", "`:3481`->`:3498`",
        "runtime.py:2431-2433", "sat above that file's insertions at the head item 27 measured",
        "E2E passed (181 recorded checks)", "head `c1fb94e3d`",
    ):
        assert gate in flat, gate
    assert "booted leg is *not* part of this unit's green column" not in flat, (
        "the leg ran booted at this head, so the paragraph may not still disclaim the run it made")
    assert "identity-costs-served.json` exists at this head" not in flat, (
        "the missing-artifact sentence describes a state this unit has since measured past")
    for stale in ("1666 lines", "163 declared checks", "54/75, then 175/182, then 185/186, then 54/75",
                  "the log named above is the run on the bytes"):
        assert stale not in flat, f"{stale} is the leg's shape before the booted run repaired it"
    assert "runtime.py:2414-2416" not in flat, (
        "main's #2920 put 17 lines above that read, so the paragraph must carry the destination it moved to")
    for invented in ("31 passed", "186 scenarios", "two open periods",
                  "ten bound tabs", "served witness for every Engineering tab",
                  "main moved to `3aefe9b1c` before this unit landed, so nothing here is certified"):
        assert invented not in flat, f"{invented} is a figure this unit never measured"

    # What remains open, as a count. The five-tab sentence may appear here only as a quotation of item 26, and the
    # boot-comment cite this unit could not prove by offset is registered as exactly that.
    assert "What stays open. **Six of the ten Engineering tabs are bound now**" in flat
    assert flat.count("Five of the ten") == 1 and 'item 26\'s "Five of the ten' in flat, (
        "a stale tab count is stated as this head's own rather than quoted as item 26's")
    assert "Progress, baselines, calendars and reports were the four still the prototype" in flat
    assert "the four that remain the prototype's have none" in flat
    assert "This count is a correction this unit owes the reader" in flat, (
        "the register may not quietly un-count a tab it once claimed, the correction has to be readable")
    assert flat.count("reports and summary") == 0, (
        "the shell's tab inventory has no summary entry, so the unbound set is four and may not be listed as five")
    # The booted run answered the follow-up this paragraph used to promise, and the composed journey's stop is
    # registered together with the control that shows it is not this unit's. Both halves are measurements: two
    # managed previews that answered 48 identical ok steps and stopped on one assertion, and the environment flag
    # whose absence caused the earlier stop that was the operator's own.
    assert "Two follow-ups are this unit's own, because the third ran" in flat, (
        "the open list still promises a booted run this unit already made")
    for closed in (
        "48 ok steps in the same order", "pv-base27.log", "pv-run27b.log", "preview-e2e.mjs:1385",
        "preview-e2e.mjs:2282", "preview-e2e.mjs:5553", "CUBI_AI_ACTIONS_ENABLED",
        "ROUTE_NOT_FOUND",
    ):
        assert closed in flat, f"the preview-e2e disclosure lost {closed}"
    assert "Three follow-ups are this unit's own" not in flat, (
        "item 26 may say three; here the legs ran, and the honest count is two")
    assert "still have to run at this head" not in flat
    # The one live cite this unit corrected by reading rather than by shifting.
    assert "Reading rather than shifting also caught a cite" in flat, (
        "the source.js:3069 move is a live edit this unit made in a file it already opens")
    for coord in ("source.js:3069", "preview-e2e.mjs:6273", "`:6275`"):
        assert coord in flat, f"the coordinate paragraph lost {coord}"
    assert "no `/p6/progress` path exists" in flat
    assert "item 26 cited as `app.js:3126-3129`" in flat, (
        "the one cite the offset sweep could not prove has to be named, not quietly rewritten")
def test_map_item_28_states_the_facts_its_own_leg_measured() -> None:
    """Item 28 is the first bound tab whose screen is appended after the costs renderer rather than before it,
    and the first whose load is a catalog followed by whatever the catalog names. The softenings this pin
    refuses are specific to it: a follow-up addressed by anything but the catalog's own id and version, an
    answered-empty usage register re-described as a refusal, a served name translated on the page, the shell's
    own boot reads charged to the tab's census, the scope walk kept for a screen that has no scope chips, and a
    month grid drawn from a working-day expansion no route answers.

    The slice is bounded on both ends - it starts on this item's own heading and stops at the section header,
    this item being the last before it - so no claim can be satisfied from item 27. Each string is verbatim text
    that came out of `D:/Temp/ivid/probe-cal.log`, out of `apps/web/e2e/artifacts/identity-calendars-served.json`,
    out of the shipped files, or out of a gate this unit ran, and the comparison collapses runs of whitespace
    because the document wraps mid-sentence. A future edit that changes one of these has to change the
    measurement behind it.
    """
    map_doc = (ROOT / "docs" / "design" / "CUBI_IDENTITY_DATA_BINDING_MAP_2026-12-23.md").read_text(encoding="utf-8")
    assert map_doc.count("28. **The Engineering calendars tab") == 1, "the document carries two item 28s"
    head = map_doc.index("28. **The Engineering calendars tab")
    item = map_doc[head:map_doc.index("## 5. The data contract the screens bind to", head)]
    assert "27. **The Engineering costs tab" not in item, (
        "the slice reached back into item 27, so a claim there would pass here")
    flat = " ".join(item.split())

    for section in (
        "What was wrong here before this unit changed anything.", "What this unit bound.",
        "and no write verb.", "What the runtime answered", "What the platform does not answer here",
        "The screen.", "What this unit deleted, and what deleting it left behind.", "Gates.", "Coordinates:",
        "What stays open.",
    ):
        assert section in flat, section

    for bound in (
        "twelve ids now", "`source.js:34`", "p6-calendar-read-api.v1", "p6-calendar-usage-api.v1",
        "p6-calendar-day-facts.v1", "One catalog GET, three follow-ups per calendar it names",
        "by the catalog's own `calendar_id` and `calendar_version`", "an answerless catalog blocks the tab",
        "folded with the route's own code", "no write verb",
    ):
        assert bound in flat, bound

    for served in (
        "`Office Calendar`", "`Specialist / Shift Calendar`", "`Site Calendar`", "nine members each",
        "163 rows for the office calendar", "72 `activity_calendar_assignment`",
        "78 `resource_assignment_calendar`", "13 `resource_calendar_assignment`",
        "**zero for the shift calendar with an empty `counts`**", "an answered-empty register, not a refusal",
        "and 297 for the site calendar", "`holidays`", "`time_period_factors`", "`working_weekdays`",
        "`2026-01-01`, `working` false, source `local`", "five projects the probe reached",
    ):
        assert served in flat, served

    for dependency in (
        "No route answers a", "working-day expansion", "this binding refuses to fake that computation",
        "a server dependency named here",
    ):
        assert dependency in flat, dependency

    for here in (
        "`renderCalendarsServed` at `screens-core.js:2710`", "the file's last screen (2830 lines here)",
        "`data-cal-row` and `data-cal-version`", "`data-cal-catalog`", "`data-cal-detail`",
        "the chip rule at `:92-102` gained its seventh arm", "528 lines at the cut base and 528 here",
        "the unreachable duplicate `renderEngineering` still routes to it at `:388`",
        "This unit orphans no sentence",
    ):
        assert here in flat, here

    for gate in (
        "135 tests / 135 pass / 0 fail", "makes it **52**", "71 tests / 71 pass / 0 fail",
        "12 tests / 12 pass", "38 of 40", "`u2k4-caleg-fix.py`", "`u2k5-wbs-quiet.py`",
        "`pin28-bite.py`", "three plants, three reds", "the map byte-identical afterwards",
        "**42/42**", "**126/126**", "**186/186**", "**169/169**",
        "**194/194**", "**863** checks over **100** scenarios",
    ):
        assert gate in flat, gate

    assert "booted leg is *not* part of this unit's green column" not in flat
    for stale in ("ZZCA", "ZZTOKENS", "the next unit", "reports and summary", "Five of the ten",
                  "31 passed", "186 scenarios", "ten bound tabs", "two open periods"):
        assert stale not in flat, f"{stale} is either an unfilled placeholder or a figure this unit never measured"

    assert "What stays open. **Seven of the ten Engineering tabs are bound now**" in flat
    assert flat.count("Six of the ten") == 1 and 'item 27\'s "Six of the ten' in flat, (
        "a stale tab count is stated as this head's own rather than quoted as item 27's")
    assert "Progress, baselines and reports are still the prototype" in flat
    assert "were the four still the prototype's at that head" not in flat, (
        "the frozen form lives in item 27's paragraph, not here")
    assert "**698** tokens document-wide" in flat
    assert "**669** name a line in this tree" in flat
    assert "**29** name neither" in flat
    assert "Inside this item **0 coordinates do not resolve**" in flat
    assert "the portfolio group selection and the over-cap branch stay Deferred" in flat, (
        "the owner's two deferrals are named as Deferred, never as done")
    assert "`registerTruncated` status, which needs the owner's input and permission" in flat
