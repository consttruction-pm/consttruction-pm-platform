from __future__ import annotations

import gzip
import json
import sqlite3
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_repository import (
    P6Baseline,
    SQLiteP6BaselineRepository,
)
from construction_pm.preview.runtime import PreviewRuntimeError, open_preview_runtime
from construction_pm.preview.server import build_preview_application
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    DemoUser,
    PRIVATE_OWNER_USER,
)

RPS_PROJECT = "preview-rps-01"
RPS_REVISION = 7
RPS_TENANT = "cubi-preview-tenant"


def _web_root(tmp_path: Path) -> Path:
    root = tmp_path / "web"
    source = root / "dist" / "web" / "src"
    source.mkdir(parents=True)
    (source / "landing-entry.js").write_text("export {};\n", encoding="utf-8")
    (root / "app.html").write_text(
        '<!doctype html><html><body><div id="app" aria-live="polite"></div>'
        '<script type="module" src="/dist/main.bundle.js"></script></body></html>',
        encoding="utf-8",
    )
    (root / "enterprise.html").write_text(
        '<!doctype html><html><body><div id="cubi-app"></div></body></html>',
        encoding="utf-8",
    )
    (root / "styles.css").write_text("body { margin: 0; }\n", encoding="utf-8")
    (root / "ai-workbench.html").write_text(
        '<!doctype html><html><body><div id="aiw-root"></div></body></html>',
        encoding="utf-8",
    )
    (root / "ai-workbench.css").write_text(".aiw-shell { min-height: 100vh; }\n", encoding="utf-8")
    (root / "cubi-platform-logo-primary.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"></svg>\n',
        encoding="utf-8",
    )
    # The visual-identity family is one document plus the design files it loads.
    # The synthetic copies carry the same markers as the real files — the identity
    # document shares the #app root id with Engineering and differs by its own
    # bundle — so a test can prove which document actually answered.
    (root / "identity.html").write_text(
        '<!doctype html><html><body><div class="cubi-app" id="app"></div>'
        '<script type="module" src="/identity/assets/js/app.js"></script></body></html>',
        encoding="utf-8",
    )
    (root / "identity" / "assets" / "css").mkdir(parents=True)
    (root / "identity" / "assets" / "js").mkdir(parents=True)
    (root / "identity" / "bridge.js").write_text("export {};\n", encoding="utf-8")
    (root / "identity" / "assets" / "js" / "source.js").write_text(
        'export const MODE_LIVE = "live-cubi";\n', encoding="utf-8"
    )
    (root / "identity" / "assets" / "css" / "tokens.css").write_text(
        ":root { --radius-2: 8px; }\n", encoding="utf-8"
    )
    return root


def _request(
    app,
    method: str,
    path: str,
    *,
    body: bytes = b"",
    cookie: str | None = None,
    headers: dict[str, str] | None = None,
    content_type: str = "application/json",
):
    parsed_path = urlsplit(path)
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": parsed_path.path or "/",
        "QUERY_STRING": parsed_path.query,
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    if body:
        environ["CONTENT_TYPE"] = content_type
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status
        captured["headers"] = response_headers

    chunks = b"".join(app(environ, start_response))
    status_code = int(str(captured["status"]).split(" ", 1)[0])
    response_headers = {
        str(key).lower(): str(value)
        for key, value in captured.get("headers", [])  # type: ignore[union-attr]
    }
    return status_code, response_headers, chunks


def _session_cookie(headers: dict[str, str]) -> str:
    raw = headers["set-cookie"]
    return raw.split(";", 1)[0].split("=", 1)[1]


def _scope_headers() -> dict[str, str]:
    return {
        "X-Tenant-Id": RPS_TENANT,
        "X-Project-Id": RPS_PROJECT,
        "X-Project-Revision": str(RPS_REVISION),
    }


def test_preview_database_guard_refuses_and_preserves_foreign_sqlite(tmp_path: Path) -> None:
    database = tmp_path / "workspace.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("CREATE TABLE real_work (id INTEGER PRIMARY KEY, title TEXT)")
    connection.execute("INSERT INTO real_work(title) VALUES ('do not lose')")
    connection.commit()
    connection.close()

    with pytest.raises(PreviewRuntimeError) as excinfo:
        open_preview_runtime(database, reset=True)

    assert excinfo.value.code == "PREVIEW_DATABASE_NOT_OWNED"
    connection = sqlite3.connect(database)
    try:
        assert connection.execute("SELECT title FROM real_work").fetchall() == [
            ("do not lose",)
        ]
        assert (
            connection.execute(
                "SELECT name FROM sqlite_master WHERE name='preview_meta'"
            ).fetchone()
            is None
        )
    finally:
        connection.close()


def test_preview_reset_replaces_a_stale_seed_after_ownership_check(tmp_path: Path) -> None:
    database = tmp_path / "preview.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    runtime.close()
    connection = sqlite3.connect(database)
    connection.execute(
        "UPDATE preview_meta SET value='cubi-preview-seed.stale' WHERE key='seed_version'"
    )
    connection.commit()
    connection.close()

    refreshed = open_preview_runtime(database, reset=True)
    try:
        assert refreshed.health()["seed_version"] == "cubi-preview-seed.v4"
    finally:
        refreshed.close()


def test_preview_runtime_serves_real_calculated_reads_and_rejects_stale_revision(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        health = runtime.health()
        assert health["mode"] == "local-full-stack-preview"
        assert health["seed_version"] == "cubi-preview-seed.v4"
        # Two curated fixtures plus the three DEMO/SYNTHETIC reference
        # projects persisted from the frozen bundle.
        assert health["project_count"] == 5
        assert health["demo_project_count"] == 5
        # 20 fixture activities + 180 per reference project.
        assert health["activity_count"] == 560

        session = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            runtime.app, "GET", "/api/session", cookie=session.session_id
        )
        assert status == 200
        assert json.loads(body)["roles"] == ["planner"]

        status, _, body = _request(
            runtime.app, "GET", "/api/projects", cookie=session.session_id
        )
        assert status == 200
        projects = {
            project["project_id"]: project
            for project in json.loads(body)["projects"]
        }
        assert set(projects) == {
            "preview-rps-01",
            "preview-nse-02",
            "CUBI-REF-001",
            "CUBI-REF-002",
            "CUBI-REF-003",
        }
        rps = projects["preview-rps-01"]
        assert rps["name"] == "Riverside Pump Station Upgrade"
        assert rps["start_date"] == "2026-09-21"
        assert rps["date_system"] == "gregorian"
        assert rps["primary_calendar_id"] == "CUBI-RPS-CAL"
        nse = projects["preview-nse-02"]
        assert nse["start_date"] == "2027-02-02"
        assert nse["date_system"] == "jalali"
        assert nse["primary_calendar_id"] == "CUBI-NSE-CAL"

        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/v1/workspace/control-room/read",
            cookie=session.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        envelope = json.loads(body)
        assert envelope["contract_version"] == "workspace-control-room-read.v1"
        workspace = envelope["workspace"]
        assert len(workspace["activities"]) == 14
        assert [column["id"] for column in workspace["columns"]][:2] == [
            "activity.id",
            "activity.name",
        ]
        assert len(workspace["columns"]) == 20

        a130 = next(
            activity
            for activity in workspace["activities"]
            if activity["id"] == "A130"
        )
        assert a130["wbs_id"] == "2 Civil works"
        assert a130["cells"]["activity.early_start"] == "2026-10-07"
        # Remaining work cannot be performed before the data date (2026-10-12):
        # five remaining working days project the finish to 2026-10-16.
        assert a130["cells"]["activity.early_finish"] == "2026-10-16"
        assert a130["cells"]["activity.total_float"] == 0
        assert a130["cells"]["activity.is_critical"] is True
        assert a130["gantt"] == {
            "start": "2026-10-07",
            "finish": "2026-10-16",
            "progressPercent": 37.5,
            "critical": True,
        }

        stale_headers = {**_scope_headers(), "X-Project-Revision": "8"}
        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/v1/workspace/control-room/read",
            cookie=session.session_id,
            headers=stale_headers,
        )
        assert status == 400
        assert json.loads(body)["code"] == "REVISION_CONFLICT"
    finally:
        runtime.close()


def test_preview_v2_workspace_read_projects_persisted_wbs_tree(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        # 10 fixture nodes + root/EPS/WBS nodes for the three reference projects.
        assert runtime.health()["wbs_node_count"] == 413
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/v2/workspace/control-room/read",
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        envelope = json.loads(body)
        assert envelope["contract_version"] == "workspace-control-room-read.v2"
        workspace = envelope["workspace"]
        assert workspace["contract_version"] == "workspace-control-room.v2"
        assert workspace["context"] == {
            "tenant_id": RPS_TENANT,
            "project_id": RPS_PROJECT,
            "revision": RPS_REVISION,
        }

        nodes = workspace["wbs_nodes"]
        assert [node["wbs_id"] for node in nodes] == [
            "WBS-RPS-ROOT",
            "WBS-RPS-PM",
            "WBS-RPS-CIVIL",
            "WBS-RPS-PROC",
            "WBS-RPS-ENV",
            "WBS-RPS-MEP",
            "WBS-RPS-COM",
        ]
        root = nodes[0]
        assert root["parent_kind"] == "project"
        assert root["parent_wbs_id"] is None
        assert root["local_code"] == "1"
        civil = next(node for node in nodes if node["wbs_id"] == "WBS-RPS-CIVIL")
        assert civil["parent_kind"] == "wbs"
        assert civil["parent_wbs_id"] == "WBS-RPS-ROOT"
        assert civil["local_code"] == "2"
        assert civil["name"] == "Civil works"
        assert civil["record_revision"] == 1

        activities = workspace["activities"]
        assert len(activities) == 14
        a130 = next(item for item in activities if item["id"] == "A130")
        assert a130["wbs_id"] == "WBS-RPS-CIVIL"
        assert a130["cells"]["activity.wbs"] == "2 Civil works"
        assert a130["cells"]["activity.early_start"] == "2026-10-07"

        # The second demo project in the same tenant must keep its own tree.
        nse_headers = {
            "X-Tenant-Id": RPS_TENANT,
            "X-Project-Id": "preview-nse-02",
            "X-Project-Revision": "2",
        }
        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/v2/workspace/control-room/read",
            cookie=planner.session_id,
            headers=nse_headers,
        )
        assert status == 200
        nse = json.loads(body)["workspace"]
        assert [node["wbs_id"] for node in nse["wbs_nodes"]] == [
            "WBS-NSE-ROOT",
            "WBS-NSE-DESIGN",
            "WBS-NSE-PROC",
        ]
        assert all(
            not item["wbs_id"].startswith("WBS-RPS-") for item in nse["activities"]
        )

        # Stale revision fails closed instead of serving a different revision.
        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/v2/workspace/control-room/read",
            cookie=planner.session_id,
            headers={**_scope_headers(), "X-Project-Revision": "8"},
        )
        assert status == 409
        assert json.loads(body)["code"] == "STALE_WORKSPACE_READ_SCOPE"
    finally:
        runtime.close()


def test_preview_wbs_and_activity_write_path_persists_and_rejects_invalid_links(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, _, body = _request(
            runtime.app,
            "POST",
            "/api/projects",
            cookie=admin.session_id,
            body=json.dumps(
                {"project_id": "preview-wbs-01", "name": "WBS acceptance project"}
            ).encode("utf-8"),
        )
        assert status == 201
        context = json.loads(body)["context"]
        headers = {
            "X-Tenant-Id": context["tenant_id"],
            "X-Project-Id": context["project_id"],
            "X-Project-Revision": str(context["revision"]),
        }
        root_id = "WBS-preview-wbs-01"
        wbs_path = "/api/projects/preview-wbs-01/p6/wbs"
        activity_path = "/api/projects/preview-wbs-01/p6/activities"

        def wbs_create(payload: dict, cookie: str = admin.session_id):
            return _request(
                runtime.app,
                "POST",
                wbs_path,
                cookie=cookie,
                headers=headers,
                body=json.dumps(
                    {"contract_version": "p6-wbs-master-api.v1", **payload}
                ).encode("utf-8"),
            )

        def wbs_update(wbs_id: str, payload: dict):
            return _request(
                runtime.app,
                "PATCH",
                f"{wbs_path}/{wbs_id}",
                cookie=admin.session_id,
                headers=headers,
                body=json.dumps(
                    {"contract_version": "p6-wbs-master-api.v1", **payload}
                ).encode("utf-8"),
            )

        def activity_create(payload: dict, cookie: str = admin.session_id):
            return _request(
                runtime.app,
                "POST",
                activity_path,
                cookie=cookie,
                headers=headers,
                body=json.dumps(
                    {"contract_version": "p6-activity-master-api.v1", **payload}
                ).encode("utf-8"),
            )

        # A new project starts with exactly one project-parent WBS root.
        status, _, body = _request(
            runtime.app, "GET", wbs_path, cookie=admin.session_id, headers=headers
        )
        assert status == 200
        nodes = json.loads(body)["wbs_nodes"]
        assert [node["wbs"]["wbs_id"] for node in nodes] == [root_id]
        assert nodes[0]["wbs"]["parent_kind"] == "project"

        status, _, body = wbs_create(
            {
                "wbs_id": "WBS-WBS01-DESIGN",
                "parent_kind": "wbs",
                "parent_wbs_id": root_id,
                "code": "2",
                "name": "Design",
                "sequence_number": 10,
            }
        )
        assert status == 201
        assert json.loads(body)["wbs"]["record_revision"] == 1

        status, _, body = wbs_create(
            {
                "wbs_id": "WBS-WBS01-SITE",
                "parent_kind": "wbs",
                "parent_wbs_id": root_id,
                "code": "3",
                "name": "Site preparation",
                "sequence_number": 20,
            }
        )
        assert status == 201

        # Sibling codes are unique, parents must exist, and cycles are rejected.
        status, _, body = wbs_create(
            {
                "wbs_id": "WBS-WBS01-DUP",
                "parent_kind": "wbs",
                "parent_wbs_id": root_id,
                "code": "2",
                "name": "Duplicate code",
                "sequence_number": 30,
            }
        )
        assert status == 400
        assert json.loads(body)["code"] == "WBS_SIBLING_CODE_CONFLICT"

        status, _, body = wbs_create(
            {
                "wbs_id": "WBS-WBS01-ORPHAN",
                "parent_kind": "wbs",
                "parent_wbs_id": "WBS-RPS-CIVIL",
                "code": "9",
                "name": "Foreign parent",
                "sequence_number": 40,
            }
        )
        assert status == 400
        assert json.loads(body)["code"] == "WBS_PARENT_NOT_FOUND_OR_SCOPE_MISMATCH"

        status, _, body = wbs_update(
            root_id,
            {
                "parent_kind": "wbs",
                "parent_wbs_id": "WBS-WBS01-DESIGN",
                "expected_revision": 1,
            },
        )
        assert status == 400
        assert json.loads(body)["code"] == "WBS_HIERARCHY_CYCLE"

        status, _, body = wbs_update(
            "WBS-WBS01-DESIGN", {"name": "Detailed design", "expected_revision": 1}
        )
        assert status == 200
        assert json.loads(body)["wbs"]["record_revision"] == 2
        status, _, body = wbs_update(
            "WBS-WBS01-DESIGN", {"name": "Stale write", "expected_revision": 1}
        )
        assert status == 409
        assert json.loads(body)["code"] == "REVISION_CONFLICT"

        # Activities require a canonical WBS and reject a foreign-project node.
        status, _, body = activity_create(
            {
                "activity_id": "NEW-101",
                "name": "No hierarchy link",
                "duration_value": 2,
                "duration_unit": "working-day",
            }
        )
        assert status == 400
        assert json.loads(body)["code"] == "WBS_REQUIRED"

        status, _, body = activity_create(
            {
                "activity_id": "NEW-102",
                "name": "Foreign WBS",
                "duration_value": 2,
                "duration_unit": "working-day",
                "wbs_id": "WBS-RPS-CIVIL",
            }
        )
        assert status == 400
        assert json.loads(body)["code"] == "WBS_NOT_FOUND_OR_SCOPE_MISMATCH"

        status, _, body = activity_create(
            {
                "activity_id": "NEW-100",
                "name": "Concept design",
                "duration_value": 5,
                "duration_unit": "working-day",
                "wbs_id": "WBS-WBS01-DESIGN",
            }
        )
        assert status == 201
        assert json.loads(body)["activity"]["wbs_id"] == "WBS-WBS01-DESIGN"

        # The write is visible through the real read service, including a WBS
        # node that intentionally has no activity.
        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/v2/workspace/control-room/read",
            cookie=admin.session_id,
            headers=headers,
        )
        assert status == 200
        workspace = json.loads(body)["workspace"]
        assert [node["wbs_id"] for node in workspace["wbs_nodes"]] == [
            root_id,
            "WBS-WBS01-DESIGN",
            "WBS-WBS01-SITE",
        ]
        assert [(item["id"], item["wbs_id"]) for item in workspace["activities"]] == [
            ("NEW-100", "WBS-WBS01-DESIGN")
        ]
        assert all(
            item["wbs_id"] != "WBS-WBS01-SITE" for item in workspace["activities"]
        )

        # Independently verify the persisted rows, not only the HTTP projection.
        stored_nodes = runtime.connection.execute(
            "SELECT wbs_id,parent_wbs_id,code,sequence_number FROM wbs_master "
            "WHERE tenant_id=? AND project_id=? ORDER BY sequence_number",
            (RPS_TENANT, "preview-wbs-01"),
        ).fetchall()
        assert [tuple(row) for row in stored_nodes] == [
            (root_id, None, "1", 0),
            ("WBS-WBS01-DESIGN", root_id, "2", 10),
            ("WBS-WBS01-SITE", root_id, "3", 20),
        ]
        stored_assignment = runtime.connection.execute(
            "SELECT wbs_id FROM activity_wbs_assignment "
            "WHERE tenant_id=? AND project_id=? AND activity_id=?",
            (RPS_TENANT, "preview-wbs-01", "NEW-100"),
        ).fetchone()
        assert stored_assignment == ("WBS-WBS01-DESIGN",)

        # Unauthorized principals and foreign tenant scopes fail closed.
        newcomer = runtime.sessions.create(DEMO_USERS_BY_ROLE["newcomer"])
        status, _, body = _request(
            runtime.app,
            "GET",
            wbs_path,
            cookie=newcomer.session_id,
            headers=headers,
        )
        assert status == 403
        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/v2/workspace/control-room/read",
            cookie=admin.session_id,
            headers={**headers, "X-Tenant-Id": "another-tenant"},
        )
        assert status == 403
        assert json.loads(body)["code"] == "CROSS_SCOPE_ACCESS"
    finally:
        runtime.close()

    # A service restart re-reads the same persisted tree from SQLite.
    reopened = open_preview_runtime(database)
    try:
        admin = reopened.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        headers = {
            "X-Tenant-Id": RPS_TENANT,
            "X-Project-Id": "preview-wbs-01",
            "X-Project-Revision": "0",
        }
        status, _, body = _request(
            reopened.app,
            "GET",
            "/api/v2/workspace/control-room/read",
            cookie=admin.session_id,
            headers=headers,
        )
        assert status == 200
        workspace = json.loads(body)["workspace"]
        assert [node["wbs_id"] for node in workspace["wbs_nodes"]] == [
            "WBS-preview-wbs-01",
            "WBS-WBS01-DESIGN",
            "WBS-WBS01-SITE",
        ]
        assert workspace["activities"][0]["wbs_id"] == "WBS-WBS01-DESIGN"
        assert workspace["activities"][0]["cells"]["activity.wbs"] == "2 Detailed design"
    finally:
        reopened.close()


def test_preview_project_deep_link_survives_login_and_rejects_external_redirects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CUBI_PREVIEW_PUBLIC_DEMO", "1")
    runtime = open_preview_runtime(
        tmp_path / "deep-link-preview.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        status, headers, _ = _request(
            app, "GET", "/app?project=preview-rps-01"
        )
        assert status == 302
        assert headers["location"] == (
            "/login?next=%2Fapp%3Fproject%3Dpreview-rps-01%26view%3Dlive"
        )

        status, _, body = _request(
            app,
            "GET",
            "/login?next=%2Fapp%3Fproject%3Dpreview-rps-01%26view%3Dlive",
        )
        assert status == 200
        assert (
            b'<input type="hidden" name="next" '
            b'value="/app?project=preview-rps-01&amp;view=live">'
        ) in body

        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=viewer&next=%2Fapp%3Fproject%3Dpreview-rps-01%26view%3Dlive",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        assert headers["location"] == "/app?project=preview-rps-01&view=live"

        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=viewer&next=https%3A%2F%2Fevil.example%2F",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        # An unknown or external destination never silently becomes the
        # Engineering workspace; it resolves to the Personal Workbench.
        assert headers["location"] == "/workbench/"
        assert headers["location"] != "/app?view=live"
    finally:
        runtime.close()


def test_the_retired_enterprise_route_redirects_to_the_canonical_document(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(
        tmp_path / "enterprise-route.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)
        for path in ("/enterprise", "/enterprise/"):
            status, headers, _ = _request(app, "GET", path + "?project=alpha")
            assert status == 308
            assert headers["location"].startswith("/cubi/")
            assert "/app" not in headers["location"]
    finally:
        runtime.close()


def test_cubi_documents_are_gated_and_public_entry_pages_are_anonymous(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(
        tmp_path / "cubi-gate.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        # The public entry documents render without a session. `/login` is the
        # canonical sign-in path used by the shared shell and the workbench.
        for path in ("/cubi", "/cubi/", "/cubi/login"):
            status, _, body = _request(app, "GET", path)
            assert status == 200, path
            assert b'id="cubi-app"' in body

        status, _, body = _request(app, "GET", "/login")
        assert status == 200
        assert b'name="role"' in body

        # Every other Enterprise document redirects to the sign-in card with
        # the requested document preserved.
        status, headers, _ = _request(app, "GET", "/cubi/enterprise/dashboard")
        assert status == 302
        assert headers["location"].startswith("/login?next=%2Fcubi%2Fenterprise%2Fdashboard")

        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=enterprise&next=%2Fcubi%2Fenterprise%2Fdashboard",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        assert headers["location"] == "/cubi/enterprise/dashboard"
        cookie = _session_cookie(headers)

        status, _, body = _request(app, "GET", "/cubi/enterprise/dashboard", cookie=cookie)
        assert status == 200
        assert b'id="cubi-app"' in body

        # One role authority (CUBI-ARCH-ROLE-001): a Planner is an Engineering
        # role, so it opens the Enterprise reporting area without a separate
        # enterprise_* grant. The shell is reporting/view-only; the API still
        # decides every record.
        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=planner&next=%2Fworkbench%2F",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        planner = _session_cookie(headers)
        status, _, body = _request(
            app, "GET", "/cubi/enterprise/dashboard", cookie=planner
        )
        assert status == 200
        assert b'id="cubi-app"' in body
    finally:
        runtime.close()
def test_enterprise_documents_answer_a_route_level_303_for_a_non_engineering_session(
    tmp_path: Path,
) -> None:
    """G2: the Enterprise redirect is server behaviour, not just UI behaviour.

    The browser suites show the tab disappearing; this pins the route itself.
    A preview session whose unified roles carry no Engineering read role is
    moved off every ``/cubi/enterprise`` document with ``303 -> /workbench/``,
    ``Cache-Control: no-store`` and an empty body, while the same session stays
    valid for the Personal Workbench and the API answers its own 403. A legacy
    ``enterprise_viewer`` token is admitted only because it translates to the
    Engineering ``viewer`` role (CUBI-ARCH-ROLE-001), never because Enterprise is
    a role of its own.
    """

    runtime = open_preview_runtime(
        tmp_path / "cubi-303.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        # Organization-access labels are not Engineering roles, so this session
        # has no read entitlement for the Enterprise data area.
        outsider = runtime.sessions.create(
            DemoUser(
                "preview-field-worker",
                "Field worker",
                "کارگر",
                "field",
                frozenset({"field_worker"}),
            )
        )

        for path in (
            "/cubi/enterprise",
            "/cubi/enterprise/",
            "/cubi/enterprise/dashboard",
            "/cubi/enterprise/organizations",
        ):
            status, headers, body = _request(app, "GET", path, cookie=outsider.session_id)
            assert status == 303, (path, status)
            assert headers["location"] == "/workbench/", path
            assert headers["cache-control"] == "no-store", path
            assert body == b"", path
            # The redirect must not rotate or clear the caller's session.
            assert "cp_session=" not in headers.get("set-cookie", ""), path

        # The move is to a surface the session may use, and the session stays
        # live: the same cookie opens the Personal Workbench.
        status, _, body = _request(app, "GET", "/workbench/", cookie=outsider.session_id)
        assert status == 200, status
        assert b'id="app"' in body
        assert b'cubi-login-path' in body

        # Route and API agree about the same session.
        status, _, body = _request(
            app, "GET", "/api/enterprise/organizations", cookie=outsider.session_id
        )
        assert status == 403, status
        assert json.loads(body)["code"] == "ENTERPRISE_ACCESS_DENIED"

        # And there is no second role/grant register to redirect towards.
        for method in ("GET", "POST"):
            for path in ("/api/enterprise/roles", "/api/enterprise/grants"):
                status, _, body = _request(
                    app, method, path, cookie=outsider.session_id, body=b"{}"
                )
                assert status == 404, (method, path, status)
                assert json.loads(body)["code"] == "ROUTE_NOT_FOUND", (method, path)

        # One role authority: the legacy Enterprise synonym opens the document
        # because it unifies to the Engineering ``viewer`` read role.
        legacy = runtime.sessions.create(
            DemoUser(
                "preview-legacy-viewer",
                "Legacy viewer",
                "بازبین",
                "legacy",
                frozenset({"enterprise_viewer"}),
            )
        )
        status, _, body = _request(
            app, "GET", "/cubi/enterprise/dashboard", cookie=legacy.session_id
        )
        assert status == 200, status
        assert b'id="cubi-app"' in body

        # The owner exception (D-44) opens it too, without any project role.
        owner = runtime.sessions.create(PRIVATE_OWNER_USER)
        status, _, body = _request(
            app, "GET", "/cubi/enterprise/dashboard", cookie=owner.session_id
        )
        assert status == 200, status
        assert b'id="cubi-app"' in body
    finally:
        runtime.close()




def test_preview_server_guards_login_banner_static_files_and_logout(
    tmp_path: Path,
) -> None:
    web_root = _web_root(tmp_path)
    # The shipped build keeps the brand artwork in `public/`, not at the web
    # root, so drop the fixture's root copy to exercise the real request path.
    (web_root / "cubi-platform-logo-primary.svg").unlink()
    public = web_root / "public"
    public.mkdir()
    (public / "cubi-platform-logo-primary.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"></svg>', encoding="utf-8"
    )
    runtime = open_preview_runtime(
        tmp_path / "preview.sqlite3",
        web_root=web_root,
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        status, headers, _ = _request(app, "GET", "/app")
        assert status == 302
        assert headers["location"] == "/login?next=%2Fapp%3Fview%3Dlive"

        status, _, body = _request(app, "GET", "/preview/health")
        assert status == 200
        health = json.loads(body)
        assert health["production"] is False
        assert health["demo_data"] is True
        assert health["database"].endswith("preview.sqlite3")

        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=planner&next=%2Fapp",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        assert headers["location"] == "/app?view=live"
        cookie = _session_cookie(headers)

        status, _, body = _request(app, "GET", "/app", cookie=cookie)
        assert status == 200
        assert b"LOCAL PREVIEW" in body
        assert b"preview-planner" in body

        status, _, body = _request(app, "GET", "/api/session", cookie=cookie)
        assert status == 200
        assert json.loads(body)["roles"] == ["planner"]

        status, _, body = _request(app, "GET", "/dist/web/src/landing-entry.js")
        assert status == 200
        assert body.startswith(b"export {};")

        # The built site requests brand assets from the root even though their
        # source lives under `public/`; the preview must serve them, not 404.
        status, headers, body = _request(app, "GET", "/cubi-platform-logo-primary.svg")
        assert status == 200
        assert headers["content-type"] == "image/svg+xml"
        assert body == b"<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>"

        # A default browser favicon probe must resolve to the canonical CUBI logo.
        status, headers, body = _request(app, "GET", "/favicon.ico")
        assert status == 200
        assert headers["content-type"] == "image/svg+xml"
        assert body == b"<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>"

        status, _, _ = _request(app, "GET", "/.preview/cubi-preview.sqlite3")
        assert status == 404

        status, _, _ = _request(app, "GET", "/api/session")
        assert status == 401

        # The product sign-out contract is DELETE /api/session; the preview
        # revokes the demo session and clears the cookie.
        status, headers, _ = _request(app, "DELETE", "/api/session", cookie=cookie)
        assert status == 204
        assert "Max-Age=0" in headers["set-cookie"]
        status, _, _ = _request(app, "GET", "/api/session", cookie=cookie)
        assert status == 401

        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=planner",
            content_type="application/x-www-form-urlencoded",
        )
        cookie = _session_cookie(headers)

        status, headers, _ = _request(app, "POST", "/preview/logout", cookie=cookie)
        assert status == 303
        assert headers["location"] == "/login"

        status, _, _ = _request(app, "GET", "/api/session", cookie=cookie)
        assert status == 401
    finally:
        runtime.close()


def test_preview_compresses_large_text_assets_for_slow_public_relays(
    tmp_path: Path,
) -> None:
    web_root = _web_root(tmp_path)
    styles = web_root / "styles.css"
    styles.write_text(
        "body { margin: 0; }\n" + (".cp-workspace { display: grid; }\n" * 400),
        encoding="utf-8",
    )
    runtime = open_preview_runtime(
        tmp_path / "preview.sqlite3",
        web_root=web_root,
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        status, headers, body = _request(
            app,
            "GET",
            "/styles.css",
            headers={"Accept-Encoding": "gzip"},
        )
        assert status == 200
        assert headers["content-encoding"] == "gzip"
        assert headers["vary"] == "Accept-Encoding"
        assert headers["cache-control"] == "public, max-age=60"
        assert len(body) < len(styles.read_bytes())
        assert gzip.decompress(body) == styles.read_bytes()

        # Clients that do not advertise gzip must still receive readable bytes.
        status, headers, body = _request(app, "GET", "/styles.css")
        assert status == 200
        assert "content-encoding" not in headers
        assert body == styles.read_bytes()

        # API and authenticated shells must never be cached by shared relays.
        status, headers, _ = _request(app, "GET", "/api/session")
        assert status == 401
        assert headers["cache-control"] == "no-store"
    finally:
        runtime.close()


def test_preview_can_serve_the_workspace_bundle_from_a_cdn(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    web_root = _web_root(tmp_path)
    (web_root / "app.html").write_text(
        '<!doctype html><html><head>'
        '<link rel="stylesheet" href="/styles.css" />'
        "</head><body><div id=\"app\"></div>"
        '<script type="module" src="/dist/main.bundle.js"></script>'
        '<script type="module" src="/dist/global-assistant-launcher.bundle.js"></script>'
        "</body></html>",
        encoding="utf-8",
    )
    monkeypatch.setenv(
        "CUBI_PREVIEW_ASSET_BASE",
        "https://cdn.example.test/cubi/assets/",
    )
    runtime = open_preview_runtime(
        tmp_path / "preview.sqlite3",
        web_root=web_root,
        reset=True,
    )
    try:
        app = build_preview_application(runtime)
        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=planner&next=%2Fapp",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        cookie = _session_cookie(headers)

        status, _, body = _request(app, "GET", "/app", cookie=cookie)
        assert status == 200
        shell = body.decode("utf-8")
        # Only the static bundle moves to the CDN; API calls stay same-origin.
        assert (
            'href="https://cdn.example.test/cubi/assets/styles.css"' in shell
        )
        # Three directory levels keep the bundle's ../../../ brand-asset
        # resolution inside the CDN ref instead of collapsing to /gh/.
        assert (
            'src="https://cdn.example.test/cubi/assets/apps/web/dist/main.bundle.js"'
            in shell
        )
        assert 'src="/dist/main.bundle.js"' not in shell
        # The launcher keeps its same-origin URL because it derives /app/ from it.
        assert 'src="/dist/global-assistant-launcher.bundle.js"' in shell
    finally:
        runtime.close()


def test_preview_interchange_round_trip_uses_real_codec_and_mappings(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        export_path = (
            f"/api/projects/{RPS_PROJECT}/p6/interchange/PRIMAVERA_XML/export"
        )
        export_payload = {
            "values": [{"activity.id": "A130", "activity.name": "Earthworks"}],
            "extensions": [{"p6.primavera.xml.object": "Activity"}],
        }
        status, _, body = _request(
            runtime.app,
            "POST",
            export_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
            body=json.dumps(export_payload).encode("utf-8"),
        )
        assert status == 200
        exported = json.loads(body)
        assert exported["contract_version"] == "p6-interchange-api.v1"
        assert exported["format"] == "PRIMAVERA_XML"
        assert exported["document"]["encoding"] == "utf-8"
        document = exported["document"]["data"]
        assert "<Id>A130</Id>" in document
        assert "<Name>Earthworks</Name>" in document

        import_path = (
            f"/api/projects/{RPS_PROJECT}/p6/interchange/PRIMAVERA_XML/import"
        )
        status, _, body = _request(
            runtime.app,
            "POST",
            import_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
            body=document.encode("utf-8"),
            content_type="application/xml",
        )
        assert status == 200
        imported = json.loads(body)
        assert imported["rows"] == [
            {
                "values": {"activity.id": "A130", "activity.name": "Earthworks"},
                "extensions": {"p6.primavera.xml.object": "Activity"},
                "warnings": [],
            }
        ]

        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, _, body = _request(
            runtime.app,
            "POST",
            import_path,
            cookie=viewer.session_id,
            headers=_scope_headers(),
            body=document.encode("utf-8"),
            content_type="application/xml",
        )
        assert status == 403
        assert "AUTHORIZATION_PERMISSION_DENIED" in json.loads(body)["code"]
    finally:
        runtime.close()


def test_preview_layout_survives_runtime_restart_and_viewer_write_is_denied(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    layout_path = f"/api/projects/{RPS_PROJECT}/p6/layouts/project/activity"

    runtime = open_preview_runtime(database, reset=True)
    try:
        session = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            runtime.app,
            "GET",
            layout_path,
            cookie=session.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        layout = json.loads(body)
        assert layout["revision"] == 1

        columns = layout["columns"]
        columns[0]["visible"] = False
        payload = {
            "revision": 2,
            "columns": columns,
            "metadata": {"source": "preview-runtime-test"},
        }
        status, _, body = _request(
            runtime.app,
            "POST",
            layout_path,
            cookie=session.session_id,
            headers=_scope_headers(),
            body=json.dumps(payload).encode("utf-8"),
        )
        assert status == 200
        assert json.loads(body)["revision"] == 2
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            reopened.app,
            "GET",
            layout_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        stored = json.loads(body)
        assert stored["revision"] == 2
        assert stored["columns"][0]["visible"] is False

        viewer = reopened.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        denied_payload = {
            "revision": 3,
            "columns": stored["columns"],
            "metadata": {},
        }
        status, _, body = _request(
            reopened.app,
            "POST",
            layout_path,
            cookie=viewer.session_id,
            headers=_scope_headers(),
            body=json.dumps(denied_payload).encode("utf-8"),
        )
        assert status == 403
        assert json.loads(body)["code"] == "AUTHORIZATION_PERMISSION_DENIED"

        status, _, body = _request(
            reopened.app, "GET", "/api/session", cookie=viewer.session_id
        )
        assert status == 200
        assert json.loads(body)["roles"] == ["viewer"]
    finally:
        reopened.close()


def test_preview_resource_capacity_read_uses_registered_effective_dated_ceilings(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    list_path = f"/api/projects/{RPS_PROJECT}/p6/resource-capacities"
    profile_path = f"{list_path}/RPS-CIVIL-CREW"

    runtime = open_preview_runtime(database, reset=True)
    try:
        # 3 fixture segments + 30 labour availability segments per reference project.
        assert runtime.health()["capacity_segment_count"] == 93
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            runtime.app,
            "GET",
            list_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        payload = json.loads(body)
        assert payload["contract_version"] == "p6-resource-capacity-read-api.v1"
        assert len(payload["capacities"]) == 2
        first, second = payload["capacities"]
        assert first["capacity"]["resource_id"] == "RPS-CIVIL-CREW"
        assert first["capacity"]["max_units"] == "8"
        assert first["capacity"]["unit_basis"] == "day"
        assert first["capacity"]["hours_per_time_period"] == "8"
        assert first["capacity"]["units_per_hour"] == "1"
        assert first["capacity"]["effective_from"] == "2026-09-21"
        assert first["capacity"]["effective_to"] == "2026-10-14"
        assert first["capacity"]["source"] == "preview-fixture:RPS-rev7-capacity-1"
        assert second["capacity"]["max_units"] == "12"
        assert second["capacity"]["effective_from"] == "2026-10-15"
        assert second["capacity"]["effective_to"] is None
        assert len(first["capacity"]["identity"]) == 64
        assert first["capacity"]["identity"] != second["capacity"]["identity"]

        status, _, body = _request(
            runtime.app,
            "GET",
            profile_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        profile = json.loads(body)
        assert profile["kind"] == "resource_capacity_profile"
        assert profile["status"] == "REGISTERED"
        assert profile["resource_id"] == "RPS-CIVIL-CREW"
        assert [segment["max_units"] for segment in profile["segments"]] == [
            "8",
            "12",
        ]

        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, _, body = _request(
            runtime.app,
            "GET",
            profile_path,
            cookie=viewer.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        assert json.loads(body)["status"] == "REGISTERED"

        status, _, body = _request(
            runtime.app,
            "GET",
            f"{list_path}/UNREGISTERED-RESOURCE",
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 404
        assert json.loads(body)["code"] == "RESOURCE_CAPACITY_NOT_REGISTERED"
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            reopened.app,
            "GET",
            profile_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        persisted = json.loads(body)
        assert [segment["max_units"] for segment in persisted["segments"]] == [
            "8",
            "12",
        ]
        assert persisted["segments"][1]["source"] == "preview-fixture:RPS-rev7-capacity-2"
    finally:
        reopened.close()


def test_preview_resource_master_round_trip_seeds_facts_and_persists_hierarchy(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    list_path = f"/api/projects/{RPS_PROJECT}/p6/resources"

    runtime = open_preview_runtime(database, reset=True)
    try:
        # 2 fixture resources + 30 labour and 10 equipment resources per project.
        assert runtime.health()["resource_count"] == 122
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        status, _, body = _request(
            runtime.app, "GET", list_path,
            cookie=planner.session_id, headers=_scope_headers(),
        )
        assert status == 200
        payload = json.loads(body)
        assert payload["contract_version"] == "p6-resource-api.v1"
        assert len(payload["resources"]) == 1
        seeded = payload["resources"][0]
        assert seeded["scope"] == {
            "tenant_id": RPS_TENANT,
            "project_id": RPS_PROJECT,
            "project_revision": RPS_REVISION,
        }
        assert seeded["kind"] == "p6_resource"
        assert seeded["resource"] == {
            "resource_id": "RPS-CIVIL-CREW",
            "name": "Riverside Civil Crew",
            "resource_type": "labor",
            "parent_resource_id": None,
            "calendar_id": "CUBI-RPS-CAL",
            "default_units_per_time": None,
            "unit_of_measure": "crew",
            "email": None,
            "is_active": True,
            "record_revision": 1,
        }

        create_payload = {
            "resource_id": "RPS-CIVIL-CREW-NIGHT",
            "name": "Riverside Civil Night Shift",
            "resource_type": "labor",
            "parent_resource_id": "RPS-CIVIL-CREW",
            "calendar_id": "CUBI-RPS-CAL",
            "default_units_per_time": "4",
            "unit_of_measure": "crew",
            "email": None,
            "is_active": True,
        }
        status, _, body = _request(
            runtime.app, "POST", list_path,
            body=json.dumps(create_payload).encode(),
            cookie=planner.session_id, headers=_scope_headers(),
        )
        assert status == 200
        created = json.loads(body)["resource"]
        assert created["resource_id"] == "RPS-CIVIL-CREW-NIGHT"
        assert created["parent_resource_id"] == "RPS-CIVIL-CREW"
        assert created["record_revision"] == 1

        # A create must not silently overwrite the seeded master.
        status, _, body = _request(
            runtime.app, "POST", list_path,
            body=json.dumps({
                **create_payload,
                "resource_id": "RPS-CIVIL-CREW",
                "parent_resource_id": None,
            }).encode(),
            cookie=planner.session_id, headers=_scope_headers(),
        )
        assert status == 409
        assert json.loads(body)["code"] == "RESOURCE_ALREADY_EXISTS"

        status, _, body = _request(
            runtime.app, "POST", list_path,
            body=json.dumps({**create_payload, "resource_id": "RPS-CIVIL-CREW-DAY"}).encode(),
            cookie=viewer.session_id, headers=_scope_headers(),
        )
        assert status == 403

        status, _, body = _request(
            runtime.app, "GET", list_path,
            cookie=planner.session_id, headers=_scope_headers(),
        )
        assert status == 200
        assert [item["resource"]["resource_id"] for item in json.loads(body)["resources"]] == [
            "RPS-CIVIL-CREW",
            "RPS-CIVIL-CREW-NIGHT",
        ]

        patch_payload = {
            **create_payload,
            "name": "Night Shift Crew",
            "is_active": False,
            "expected_revision": 1,
        }
        item_path = f"{list_path}/RPS-CIVIL-CREW-NIGHT"
        status, _, body = _request(
            runtime.app, "PATCH", item_path,
            body=json.dumps(patch_payload).encode(),
            cookie=planner.session_id, headers=_scope_headers(),
        )
        assert status == 200
        updated = json.loads(body)["resource"]
        assert (updated["name"], updated["is_active"], updated["record_revision"]) == (
            "Night Shift Crew", False, 2,
        )

        status, _, body = _request(
            runtime.app, "PATCH", item_path,
            body=json.dumps(patch_payload).encode(),
            cookie=planner.session_id, headers=_scope_headers(),
        )
        assert status == 409
        assert json.loads(body)["code"] == "REVISION_CONFLICT"
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            reopened.app, "GET", list_path,
            cookie=planner.session_id, headers=_scope_headers(),
        )
        assert status == 200
        resources = json.loads(body)["resources"]
        assert [item["resource"]["resource_id"] for item in resources] == [
            "RPS-CIVIL-CREW",
            "RPS-CIVIL-CREW-NIGHT",
        ]
        assert resources[1]["resource"]["record_revision"] == 2
    finally:
        reopened.close()


def test_preview_resource_capacity_write_closes_open_segment_and_persists(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    list_path = f"/api/projects/{RPS_PROJECT}/p6/resource-capacities"
    runtime = open_preview_runtime(database, reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        payload = {
            "contract_version": "p6-resource-capacity-write-api.v1",
            "expected_revision": RPS_REVISION,
            "resource_id": "RPS-CIVIL-CREW",
            "max_units": "10",
            "unit_basis": "day",
            "hours_per_time_period": "8",
            "effective_from": "2026-11-01",
            "effective_to": None,
            "close_open_segment": True,
        }

        def submit(body: dict, cookie: str):
            return _request(
                runtime.app,
                "POST",
                list_path,
                cookie=cookie,
                headers=_scope_headers(),
                body=json.dumps(body).encode("utf-8"),
            )

        status, _, body = submit(payload, viewer.session_id)
        assert status == 403
        assert "AUTHORIZATION_PERMISSION_DENIED" in json.loads(body)["code"]

        status, _, body = submit(
            {**payload, "expected_revision": RPS_REVISION - 1},
            planner.session_id,
        )
        assert status == 409
        assert json.loads(body)["code"] == "REVISION_CONFLICT"

        status, _, body = submit(
            {
                **payload,
                "max_units": "9",
                "effective_from": "2026-10-20",
                "close_open_segment": False,
            },
            planner.session_id,
        )
        assert status == 409
        assert json.loads(body)["code"] == "CAPACITY_SEGMENTS_OVERLAP"

        status, _, body = submit(payload, planner.session_id)
        assert status == 200
        written = json.loads(body)
        assert written["contract_version"] == "p6-resource-capacity-write-api.v1"
        assert written["kind"] == "resource_capacity_write"
        assert written["status"] == "REGISTERED"
        assert written["capacity"]["max_units"] == "10"
        assert written["capacity"]["effective_from"] == "2026-11-01"
        assert written["capacity"]["effective_to"] is None
        assert written["capacity"]["source"] == "manual-entry:preview-planner"
        assert len(written["capacity"]["identity"]) == 64
        assert written["superseded"]["effective_to"] == "2026-10-31"
        assert written["superseded"]["identity"] != written["superseded"][
            "replacement_identity"
        ]

        status, _, body = _request(
            runtime.app,
            "GET",
            list_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        active = [item["capacity"] for item in json.loads(body)["capacities"]]
        assert [
            (item["max_units"], item["effective_from"], item["effective_to"])
            for item in active
        ] == [
            ("8", "2026-09-21", "2026-10-14"),
            ("12", "2026-10-15", "2026-10-31"),
            ("10", "2026-11-01", None),
        ]
        assert written["superseded"]["identity"] not in {
            item["identity"] for item in active
        }

        resolve_path = f"{list_path}/RPS-CIVIL-CREW/resolve"

        def resolve(period: str, basis: str | None = "week"):
            return _request(
                runtime.app,
                "POST",
                resolve_path,
                cookie=planner.session_id,
                headers=_scope_headers(),
                body=json.dumps(
                    {
                        "contract_version": "p6-resource-capacity-read-api.v1",
                        "period": period,
                        "basis": basis,
                        "hours_per_time_period": None
                        if basis is None
                        else "40",
                    }
                ).encode("utf-8"),
            )

        status, _, body = resolve("2026-11-02")
        assert status == 200
        resolved = json.loads(body)
        assert resolved["kind"] == "resource_capacity_value"
        assert resolved["status"] == "RESOLVED"
        assert resolved["basis"] == "week"
        assert resolved["capacity"] == "50"
        assert resolved["source"] == "manual-entry:preview-planner"

        status, _, body = resolve("2026-10-16")
        assert status == 200
        assert json.loads(body)["capacity"] == "60"

        status, _, body = resolve("2026-09-01")
        assert status == 409
        assert json.loads(body)["code"] == "CAPACITY_SEGMENT_NOT_EFFECTIVE"
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            reopened.app,
            "GET",
            f"/api/projects/{RPS_PROJECT}/p6/resource-capacities/RPS-CIVIL-CREW",
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        persisted = json.loads(body)
        assert [segment["max_units"] for segment in persisted["segments"]] == [
            "8",
            "12",
            "10",
        ]
        assert persisted["segments"][1]["effective_to"] == "2026-10-31"
        assert persisted["segments"][2]["source"] == "manual-entry:preview-planner"
    finally:
        reopened.close()


def test_preview_project_creation_initializes_real_workspace_and_persists(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            runtime.app,
            "POST",
            "/api/projects",
            cookie=planner.session_id,
            body=json.dumps(
                {"project_id": "preview-new-01", "name": "New preview project"}
            ).encode("utf-8"),
        )
        assert status == 403
        assert json.loads(body)["code"] == "AUTHORIZATION_PERMISSION_DENIED"

        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, _, body = _request(
            runtime.app,
            "POST",
            "/api/projects",
            cookie=admin.session_id,
            body=json.dumps(
                {"project_id": "preview-new-01", "name": "New preview project"}
            ).encode("utf-8"),
        )
        assert status == 201
        context = json.loads(body)["context"]
        assert context["project_id"] == "preview-new-01"
        new_headers = {
            "X-Tenant-Id": context["tenant_id"],
            "X-Project-Id": context["project_id"],
            "X-Project-Revision": str(context["revision"]),
        }

        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/v1/workspace/control-room/read",
            cookie=planner.session_id,
            headers=new_headers,
        )
        assert status == 200
        workspace = json.loads(body)["workspace"]
        assert workspace["activities"] == []
        assert len(workspace["columns"]) == 20
        assert workspace["columns"][0]["id"] == "activity.id"

        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/projects/preview-new-01/p6/layouts/project/activity",
            cookie=planner.session_id,
            headers=new_headers,
        )
        assert status == 200
        assert json.loads(body)["revision"] == 1

        status, _, body = _request(
            runtime.app,
            "GET",
            "/api/projects/preview-new-01/p6/resource-capacities",
            cookie=planner.session_id,
            headers=new_headers,
        )
        assert status == 200
        assert json.loads(body)["capacities"] == []

        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, _, body = _request(
            runtime.app,
            "POST",
            "/api/projects",
            cookie=viewer.session_id,
            body=json.dumps(
                {"project_id": "preview-viewer-01", "name": "Denied"}
            ).encode("utf-8"),
        )
        assert status == 403
        assert json.loads(body)["code"] == "AUTHORIZATION_PERMISSION_DENIED"
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        projects = reopened.store.list_for_user(
            "cubi-preview-tenant", DEMO_USERS_BY_ROLE["planner"].user_id
        )
        assert "preview-new-01" in [project.project_id for project in projects]
        created = next(
            project for project in projects if project.project_id == "preview-new-01"
        )
        assert created.name == "New preview project"
    finally:
        reopened.close()


def test_public_demo_login_is_read_only_and_warns_about_shared_fixture_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CUBI_PREVIEW_PUBLIC_DEMO", "1")
    runtime = open_preview_runtime(
        tmp_path / "public-preview.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        status, _, body = _request(app, "GET", "/preview/login")
        assert status == 200
        assert b"PUBLIC READ-ONLY DEMO" in body
        assert b"shared fixture data" in body.lower()
        assert b"confidential information" in body.lower()
        assert b'value="viewer"' in body
        assert b'value="planner"' not in body
        assert b'value="admin"' not in body

        status, headers, body = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=planner&next=%2Fapp",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 403
        assert "set-cookie" not in headers
        assert b"read-only" in body.lower()

        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=viewer&next=%2Fapp",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        cookie = _session_cookie(headers)

        status, _, body = _request(app, "GET", "/app", cookie=cookie)
        assert status == 200
        assert b"PUBLIC DEMO" in body
        assert b"preview-viewer" in body

        status, _, body = _request(app, "GET", "/preview/health")
        assert status == 200
        health = json.loads(body)
        assert health == {
            "status": "ok",
            "production": False,
            "demo_data": True,
            "public_demo": True,
            "read_only": True,
        }
        # Anonymous readiness probes must not disclose internal deployment or
        # tenant details that are present in the runtime's private health data.
        for internal_key in (
            "database",
            "web_root",
            "tenant_id",
            "project_count",
            "demo_project_count",
            "activity_count",
            "wbs_node_count",
            "capacity_segment_count",
            "rate_fact_count",
            "resource_count",
            "session_count",
            "assistant",
        ):
            assert internal_key not in health
        assert str(tmp_path) not in body.decode("utf-8")
        assert RPS_TENANT not in body.decode("utf-8")

        status, _, body = _request(app, "GET", "/api/session", cookie=cookie)
        assert status == 200
        assert json.loads(body)["roles"] == ["viewer"]
    finally:
        runtime.close()


def test_preview_project_metadata_edit_is_revision_guarded_and_survives_restart(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, _, body = _request(
            runtime.app,
            "POST",
            "/api/projects",
            cookie=admin.session_id,
            body=json.dumps(
                {
                    "project_id": "preview-meta-01",
                    "name": "Metadata project",
                    "description": "Original scope",
                    "start_date": "2026-11-02",
                    "date_system": "jalali",
                }
            ).encode("utf-8"),
        )
        assert status == 201
        assert json.loads(body)["context"]["revision"] == 0

        status, _, body = _request(
            runtime.app, "GET", "/api/projects/preview-meta-01",
            cookie=admin.session_id,
        )
        assert status == 200
        created = json.loads(body)["project"]
        assert created["description"] == "Original scope"
        assert created["start_date"] == "2026-11-02"
        assert created["date_system"] == "jalali"

        status, _, body = _request(
            runtime.app,
            "PATCH",
            "/api/projects/preview-meta-01",
            cookie=admin.session_id,
            body=json.dumps(
                {
                    "name": "Metadata project renamed",
                    "description": "Revised scope",
                    "start_date": "2026-11-09",
                    "date_system": "gregorian",
                    "primary_calendar_id": "CAL-EDIT",
                    "expected_revision": 0,
                }
            ).encode("utf-8"),
        )
        assert status == 200
        updated = json.loads(body)["project"]
        assert updated["settings_revision"] == 1
        assert updated["revision"] == 0, (
            "a metadata edit must not move the workspace data revision that "
            "persisted WBS/activity rows are stamped with"
        )
        assert updated["name"] == "Metadata project renamed"
        assert updated["primary_calendar_id"] == "CAL-EDIT"

        status, _, body = _request(
            runtime.app,
            "PATCH",
            "/api/projects/preview-meta-01",
            cookie=admin.session_id,
            body=json.dumps(
                {"name": "Stale overwrite", "expected_revision": 0}
            ).encode("utf-8"),
        )
        assert status == 409
        assert json.loads(body)["code"] == "PROJECT_REVISION_CONFLICT"

        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, _, _ = _request(
            runtime.app,
            "PATCH",
            "/api/projects/preview-meta-01",
            cookie=viewer.session_id,
            body=json.dumps(
                {"name": "Viewer edit", "expected_revision": 1}
            ).encode("utf-8"),
        )
        assert status == 403
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            reopened.app, "GET", "/api/projects/preview-meta-01",
            cookie=planner.session_id,
        )
        assert status == 200
        persisted = json.loads(body)["project"]
        assert persisted["name"] == "Metadata project renamed"
        assert persisted["description"] == "Revised scope"
        assert persisted["start_date"] == "2026-11-09"
        assert persisted["date_system"] == "gregorian"
        assert persisted["primary_calendar_id"] == "CAL-EDIT"
        assert persisted["settings_revision"] == 1
        assert persisted["revision"] == 0
    finally:
        reopened.close()



def test_expired_preview_session_recovers_through_login_and_clears_stale_cookie(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(
        tmp_path / "preview.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)
        stale_cookie = "session-from-a-previous-render-instance"

        status, headers, body = _request(
            app, "GET", "/api/session", cookie=stale_cookie
        )
        assert status == 401
        assert json.loads(body)["code"] == "SESSION_NOT_FOUND"
        assert "Max-Age=0" in headers["set-cookie"]

        status, headers, body = _request(
            app, "GET", "/app?project=preview-rps-01", cookie=stale_cookie
        )
        assert status == 302
        assert headers["location"] == (
            "/login?next=%2Fapp%3Fproject%3Dpreview-rps-01%26view%3Dlive"
        )
        assert "Max-Age=0" in headers["set-cookie"]

        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=planner&next=%2Fapp%3Fproject%3Dpreview-rps-01%26view%3Dlive",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        assert headers["location"] == "/app?project=preview-rps-01&view=live"
        refreshed_cookie = _session_cookie(headers)

        status, _, body = _request(
            app, "GET", "/api/session", cookie=refreshed_cookie
        )
        assert status == 200
        assert json.loads(body)["roles"] == ["planner"]
    finally:
        runtime.close()


def test_preview_resource_rate_read_uses_registered_effective_dated_prices(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    list_path = f"/api/projects/{RPS_PROJECT}/p6/resource-rates"
    profile_path = f"{list_path}/RPS-CIVIL-CREW"

    runtime = open_preview_runtime(database, reset=True)
    try:
        # 3 fixture facts + 30 labour rates and 10 equipment rates per project.
        assert runtime.health()["rate_fact_count"] == 123
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            runtime.app,
            "GET",
            list_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        payload = json.loads(body)
        assert payload["contract_version"] == "p6-resource-rate-read-api.v1"
        assert len(payload["rates"]) == 2
        first, second = payload["rates"]
        assert first["resource_id"] == "RPS-CIVIL-CREW"
        assert first["rate"] == "480"
        assert first["basis"] == "per_day"
        assert first["currency"] == "USD"
        assert first["unit"] == "crew-day"
        assert first["effective_from"] == "2026-09-21"
        assert first["effective_to"] == "2026-10-14"
        assert first["source"] == "preview-fixture:RPS-rev7-rate-1"
        assert second["rate"] == "525"
        assert second["effective_from"] == "2026-10-15"
        assert second["effective_to"] is None
        assert len(first["identity"]) == 64
        assert first["identity"] != second["identity"]

        status, _, body = _request(
            runtime.app,
            "GET",
            profile_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        profile = json.loads(body)
        assert profile["kind"] == "resource_rate_profile"
        assert profile["status"] == "REGISTERED"
        assert profile["resource_id"] == "RPS-CIVIL-CREW"
        assert [item["rate"] for item in profile["rates"]] == ["480", "525"]

        resolve_path = f"{profile_path}/resolve"

        def resolve(period: str):
            return _request(
                runtime.app,
                "POST",
                resolve_path,
                cookie=planner.session_id,
                headers=_scope_headers(),
                body=json.dumps(
                    {
                        "contract_version": "p6-resource-rate-read-api.v1",
                        "period": period,
                    }
                ).encode("utf-8"),
            )

        status, _, body = resolve("2026-10-01")
        assert status == 200
        resolved = json.loads(body)
        assert resolved["kind"] == "resource_rate_value"
        assert resolved["status"] == "RESOLVED"
        assert resolved["rate"] == "480"
        assert resolved["source"] == "preview-fixture:RPS-rev7-rate-1"

        status, _, body = resolve("2026-10-20")
        assert status == 200
        assert json.loads(body)["rate"] == "525"

        status, _, body = resolve("2026-09-01")
        assert status == 409
        assert json.loads(body)["code"] == "RATE_NOT_EFFECTIVE"

        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        status, _, body = _request(
            runtime.app,
            "GET",
            profile_path,
            cookie=viewer.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        assert json.loads(body)["status"] == "REGISTERED"

        status, _, body = _request(
            runtime.app,
            "GET",
            f"{list_path}/UNREGISTERED-RESOURCE",
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 404
        assert json.loads(body)["code"] == "RESOURCE_RATE_NOT_REGISTERED"
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            reopened.app,
            "GET",
            profile_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        persisted = json.loads(body)
        assert [item["rate"] for item in persisted["rates"]] == ["480", "525"]
        assert persisted["rates"][1]["source"] == "preview-fixture:RPS-rev7-rate-2"
    finally:
        reopened.close()


def test_preview_resource_rate_write_closes_open_interval_and_persists(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview.sqlite3"
    list_path = f"/api/projects/{RPS_PROJECT}/p6/resource-rates"
    runtime = open_preview_runtime(database, reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        payload = {
            "contract_version": "p6-resource-rate-write-api.v1",
            "expected_revision": RPS_REVISION,
            "resource_id": "RPS-CIVIL-CREW",
            "rate": "600",
            "basis": "per_day",
            "currency": "USD",
            "unit": "crew-day",
            "effective_from": "2026-11-01",
            "effective_to": None,
            "close_open_segment": True,
        }

        def submit(body: dict, cookie: str):
            return _request(
                runtime.app,
                "POST",
                list_path,
                cookie=cookie,
                headers=_scope_headers(),
                body=json.dumps(body).encode("utf-8"),
            )

        status, _, body = submit(payload, viewer.session_id)
        assert status == 403
        assert "AUTHORIZATION_PERMISSION_DENIED" in json.loads(body)["code"]

        status, _, body = submit(
            {**payload, "expected_revision": RPS_REVISION - 1},
            planner.session_id,
        )
        assert status == 409
        assert json.loads(body)["code"] == "REVISION_CONFLICT"

        status, _, body = submit(
            {
                **payload,
                "rate": "510",
                "effective_from": "2026-10-20",
                "close_open_segment": False,
            },
            planner.session_id,
        )
        assert status == 409
        assert json.loads(body)["code"] == "RATE_INTERVALS_OVERLAP"

        status, _, body = submit(payload, planner.session_id)
        assert status == 200
        written = json.loads(body)
        assert written["contract_version"] == "p6-resource-rate-write-api.v1"
        assert written["kind"] == "resource_rate_write"
        assert written["status"] == "REGISTERED"
        assert written["rate"]["rate"] == "600"
        assert written["rate"]["effective_from"] == "2026-11-01"
        assert written["rate"]["effective_to"] is None
        assert written["rate"]["source"] == "manual-entry:preview-planner"
        assert len(written["rate"]["identity"]) == 64
        assert written["superseded"]["effective_to"] == "2026-10-31"
        assert written["superseded"]["identity"] != written["superseded"][
            "replacement_identity"
        ]

        status, _, body = _request(
            runtime.app,
            "GET",
            list_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        active = json.loads(body)["rates"]
        assert [
            (item["rate"], item["effective_from"], item["effective_to"])
            for item in active
        ] == [
            ("480", "2026-09-21", "2026-10-14"),
            ("525", "2026-10-15", "2026-10-31"),
            ("600", "2026-11-01", None),
        ]
        assert written["superseded"]["identity"] not in {
            item["identity"] for item in active
        }

        status, _, body = _request(
            runtime.app,
            "POST",
            f"{list_path}/RPS-CIVIL-CREW/resolve",
            cookie=planner.session_id,
            headers=_scope_headers(),
            body=json.dumps(
                {
                    "contract_version": "p6-resource-rate-read-api.v1",
                    "period": "2026-11-02",
                }
            ).encode("utf-8"),
        )
        assert status == 200
        resolved = json.loads(body)
        assert resolved["rate"] == "600"
        assert resolved["source"] == "manual-entry:preview-planner"
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            reopened.app,
            "GET",
            list_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        persisted = json.loads(body)["rates"]
        assert [item["rate"] for item in persisted] == ["480", "525", "600"]
        assert persisted[-1]["source"] == "manual-entry:preview-planner"
    finally:
        reopened.close()


def test_preview_earned_value_route_uses_persisted_baseline_and_project_calendar(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        scope = BackendScope(RPS_TENANT, RPS_PROJECT, RPS_REVISION)
        baselines = SQLiteP6BaselineRepository(runtime.connection)
        baselines.upsert(
            P6Baseline(
                scope,
                "EV-B1",
                "EVM Preview Baseline",
                "PRIMARY",
                RPS_REVISION,
                "2026-10-01T10:00:00Z",
                None,
            )
        )
        SQLiteP6BaselineActivityRepository(runtime.connection).save_many(
            (
                P6BaselineActivity(
                    scope,
                    "EV-B1",
                    "A130",
                    date(2026, 10, 5),
                    date(2026, 10, 9),
                    Decimal("1000"),
                    "USD",
                    None,
                    "ACTIVITY_PERCENT_COMPLETE",
                ),
            )
        )
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            runtime.app,
            "POST",
            f"/api/projects/{RPS_PROJECT}/p6/earned-value",
            cookie=planner.session_id,
            body=json.dumps(
                {
                    "baseline_id": "EV-B1",
                    "data_date": "2026-10-12",
                    "currency": "USD",
                    "etc_method": "PF_ONE",
                }
            ).encode("utf-8"),
        )
        assert status == 200
        measurement = json.loads(body)
        assert measurement["contract_version"] == "p6-earned-value-read-model.v1"
        assert measurement["kind"] == "p6_earned_value_read_model"
        assert measurement["scope"]["project_revision"] == RPS_REVISION
        assert Decimal(measurement["earned_value"]["planned_value"]) == Decimal(
            "1000.00"
        )
        assert Decimal(measurement["earned_value"]["earned_value"]) == Decimal(
            "375.00"
        )
        assert Decimal(
            measurement["earned_value"]["estimate_to_complete"]
        ) == Decimal("625.00")
        assert measurement["earned_value"]["etc_method"] == "PF_ONE"
    finally:
        runtime.close()


def test_preview_resource_calendar_assignment_is_validated_in_the_service(
    tmp_path: Path,
) -> None:
    database = tmp_path / "preview-calendar-assignment.sqlite3"
    list_path = f"/api/projects/{RPS_PROJECT}/p6/resources"

    runtime = open_preview_runtime(database, reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        payload = {
            "resource_id": "RPS-CAL-GUARD",
            "name": "Calendar guard crew",
            "resource_type": "labor",
            "calendar_id": "CAL-NOT-STORED",
            "is_active": True,
        }
        status, _, body = _request(
            runtime.app,
            "POST",
            list_path,
            body=json.dumps(payload).encode(),
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 409
        assert json.loads(body)["code"] == "RESOURCE_CALENDAR_NOT_FOUND"

        status, _, body = _request(
            runtime.app,
            "GET",
            list_path,
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        stored_ids = [item["resource"]["resource_id"] for item in json.loads(body)["resources"]]
        assert "RPS-CAL-GUARD" not in stored_ids

        payload["calendar_id"] = "CUBI-RPS-CAL"
        status, _, body = _request(
            runtime.app,
            "POST",
            list_path,
            body=json.dumps(payload).encode(),
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        assert json.loads(body)["resource"]["calendar_id"] == "CUBI-RPS-CAL"
    finally:
        runtime.close()

    reopened = open_preview_runtime(database)
    try:
        planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        status, _, body = _request(
            reopened.app,
            "GET",
            f"{list_path}/RPS-CAL-GUARD",
            cookie=planner.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        assert json.loads(body)["resource"]["calendar_id"] == "CUBI-RPS-CAL"
    finally:
        reopened.close()


def test_preview_checkout_blocks_every_write_domain_for_other_users(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview-checkout.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])

        status, _, body = _request(
            runtime.app, "GET", "/api/projects", cookie=admin.session_id
        )
        assert status == 200
        project = next(
            item
            for item in json.loads(body)["projects"]
            if item["project_id"] == RPS_PROJECT
        )

        status, _, body = _request(
            runtime.app,
            "POST",
            f"/api/projects/{RPS_PROJECT}/checkout",
            cookie=admin.session_id,
            body=json.dumps(
                {
                    "checked_out": True,
                    "expected_revision": project["settings_revision"],
                }
            ).encode(),
        )
        assert status == 200, body
        assert json.loads(body)["project"]["checked_out_by"] == "preview-admin"

        status, _, body = _request(
            runtime.app,
            "GET",
            f"/api/projects/{RPS_PROJECT}/p6/wbs",
            cookie=admin.session_id,
        )
        assert status == 200
        root_wbs_id = json.loads(body)["wbs_nodes"][0]["wbs"]["wbs_id"]

        writes = (
            (
                f"/api/projects/{RPS_PROJECT}/p6/activities",
                {
                    "activity_id": "A-CHECKOUT",
                    "duration_value": "2",
                    "duration_unit": "working-day",
                    "wbs_id": root_wbs_id,
                },
            ),
            (
                f"/api/projects/{RPS_PROJECT}/p6/wbs",
                {
                    "wbs_id": "W-CHECKOUT",
                    "parent_kind": "project",
                    "code": "W-CHECKOUT",
                    "name": "Checkout probe",
                },
            ),
            (
                f"/api/projects/{RPS_PROJECT}/p6/relationships",
                {
                    "relationship_id": "R-CHECKOUT",
                    "predecessor_id": "A130",
                    "successor_id": "A140",
                    "relationship_type": "FS",
                    "lag_value": "0",
                    "lag_unit": "working-day",
                },
            ),
            (
                f"/api/projects/{RPS_PROJECT}/p6/cost-accounts",
                {"account_id": "CA-CHECKOUT", "name": "Checkout probe"},
            ),
        )
        for path, payload in writes:
            status, _, body = _request(
                runtime.app,
                "POST",
                path,
                cookie=planner.session_id,
                body=json.dumps(payload).encode(),
            )
            assert status == 409, (path, status, body)
            assert json.loads(body)["code"] == "PROJECT_CHECKED_OUT_BY_OTHER", path

        # Nothing was persisted by the rejected writes.
        status, _, body = _request(
            runtime.app,
            "GET",
            f"/api/projects/{RPS_PROJECT}/p6/activities",
            cookie=planner.session_id,
        )
        assert status == 200
        assert "A-CHECKOUT" not in {
            item["activity"]["activity_id"] for item in json.loads(body)["activities"]
        }

        # The holder keeps write access.
        status, _, body = _request(
            runtime.app,
            "POST",
            f"/api/projects/{RPS_PROJECT}/p6/activities",
            cookie=admin.session_id,
            body=json.dumps(writes[0][1]).encode(),
        )
        assert status == 201, body
    finally:
        runtime.close()


def test_ai_workbench_shell_is_gated_and_never_served_as_the_workspace(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(
        tmp_path / "ai-workbench-route.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        status, headers, _ = _request(
            app, "GET", "/ai-workbench?project=preview-rps-01&lang=fa"
        )
        assert status == 302
        location = headers["location"]
        assert location.startswith("/login?next=%2Fai-workbench")
        # The requested project and interface language survive sign-in.
        assert "project%3Dpreview-rps-01" in location
        assert "lang%3Dfa" in location

        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=(
                b"role=planner&next=%2Fai-workbench%3Fproject%3Dpreview-rps-01"
                b"%26lang%3Dfa"
            ),
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        assert headers["location"] == "/ai-workbench?lang=fa&project=preview-rps-01"
        cookie = _session_cookie(headers)

        status, headers, body = _request(
            app,
            "GET",
            "/ai-workbench?project=preview-rps-01&lang=fa",
            cookie=cookie,
        )
        assert status == 200
        assert b'id="aiw-root"' in body
        # The Workbench is never the general Engineering workspace document.
        assert b'id="app"' not in body

        status, headers, body = _request(app, "GET", "/ai-workbench.css", cookie=cookie)
        assert status == 200
        assert b".aiw-shell" in body

        # An undocumented query parameter is dropped instead of being
        # reflected into the post-login destination.
        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=(
                b"role=planner&next=%2Fai-workbench%3Fproject%3Dp1"
                b"%26redirect%3D%2F%2Fevil.test"
            ),
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        assert headers["location"] == "/ai-workbench"
    finally:
        runtime.close()


def test_preview_reports_global_administration_as_not_mounted(tmp_path: Path) -> None:
    # CUBI-ARCH-ROLE-001 / D-44: the preview mounts no administration service, so
    # it must not answer with a role denial. 503 NOT_MOUNTED is a capability gap;
    # a 403 would tell a platform owner they are unauthorized in this runtime.
    runtime = open_preview_runtime(
        tmp_path / "global-admin-denied.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)
        for path in ("/api/admin/dashboard", "/api/admin/users"):
            status, _, body = _request(app, "GET", path)
            assert status == 503
            assert json.loads(body) == {"code": "GLOBAL_ADMINISTRATION_NOT_MOUNTED"}
    finally:
        runtime.close()


def test_private_staging_can_witness_the_platform_owner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # D-44 / D-59: global_admin is never a public demo persona and is never
    # assignable, but a token-gated staging session must be able to witness the
    # owner's authority against the real preview runtime: every project, with no
    # membership, no grant and no security profile of its own.
    monkeypatch.setenv("CUBI_PREVIEW_PRIVATE_ACCESS_TOKEN", "witness-token")
    runtime = open_preview_runtime(
        tmp_path / "owner-staging.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        # The public demo login never offers the owner identity.
        status, _, body = _request(app, "GET", "/preview/login")
        assert status == 200
        assert 'value="owner"' not in body.decode("utf-8")

        # Without the token the owner identity is unreachable.
        status, _, _ = _request(
            app,
            "POST",
            "/preview/private-login",
            body=b"access_token=wrong&identity=owner",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 403

        # The staging default identity is unchanged: a project administrator.
        status, headers, _ = _request(
            app,
            "POST",
            "/preview/private-login",
            body=b"access_token=witness-token",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        admin_cookie = _session_cookie(headers)
        _, _, body = _request(app, "GET", "/api/session", cookie=admin_cookie)
        assert json.loads(body)["roles"] == ["project_admin"]

        # The owner identity is reached only behind the token.
        status, headers, _ = _request(
            app,
            "POST",
            "/preview/private-login",
            body=b"access_token=witness-token&identity=owner",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        owner_cookie = _session_cookie(headers)
        _, _, body = _request(app, "GET", "/api/session", cookie=owner_cookie)
        owner_session = json.loads(body)
        assert owner_session["user_id"] == "preview-owner"
        assert owner_session["roles"] == ["global_admin"]

        # The owner session holds no membership, profile or module grant in the
        # seeded database, yet sees every project the staging admin sees.
        member_rows = runtime.connection.execute(
            "SELECT COUNT(*) FROM preview_project_member WHERE user_id = 'preview-owner'"
        ).fetchone()[0]
        profiles = runtime.connection.execute(
            "SELECT COUNT(*) FROM user_security_profiles WHERE user_id = 'preview-owner'"
        ).fetchone()[0]
        grants = runtime.connection.execute(
            "SELECT COUNT(*) FROM user_module_access WHERE user_id = 'preview-owner'"
        ).fetchone()[0]
        assert (member_rows, profiles, grants) == (0, 0, 0)

        _, _, body = _request(app, "GET", "/api/projects", cookie=owner_cookie)
        owner_projects = {item["project_id"] for item in json.loads(body)["projects"]}
        _, _, body = _request(app, "GET", "/api/projects", cookie=admin_cookie)
        admin_projects = {item["project_id"] for item in json.loads(body)["projects"]}
        assert admin_projects <= owner_projects
        assert {"preview-rps-01", "CUBI-REF-001"} <= owner_projects

        # Authority, not a wildcard read: the owner opens a project it has no
        # membership in and the scoped read answers.
        status, _, _ = _request(
            app, "POST", "/api/projects/preview-rps-01/open", cookie=owner_cookie
        )
        assert status == 200
        status, _, _ = _request(
            app,
            "GET",
            "/api/projects/preview-rps-01/p6/activities?limit=1",
            cookie=owner_cookie,
        )
        assert status == 200

        # A normal project_admin without membership is still refused, so the owner
        # bypass removed no restriction the Help keeps in place.
        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=newcomer",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303
        newcomer_cookie = _session_cookie(headers)
        status, _, body = _request(
            app,
            "GET",
            "/api/projects/preview-rps-01/p6/activities?limit=1",
            cookie=newcomer_cookie,
        )
        assert status == 403
        assert json.loads(body)["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"
    finally:
        runtime.close()


def test_workspace_read_stays_200_after_a_level_resources_run_stores_leveling(tmp_path: Path) -> None:
    """CB-16: the Level Resources Run must never break the next workspace open.

    The dialog's Run stores the leveling options through the settings CAS and
    publishes a snapshot that requests resource leveling. The workspace read
    evaluates the newest snapshot through its own schedule provider, so that
    provider must resolve persisted leveling inputs the way the production
    composition's provider does -- a run on screen used to turn the next
    workspace open into a 400 SCHEDULE_LEVELING_INPUT_REQUIRED.
    """
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        app = runtime.app
        session = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])

        def _read():
            return _request(
                app,
                "GET",
                "/api/v2/workspace/control-room/read",
                cookie=session.session_id,
                headers=_scope_headers(),
            )

        # Baseline: the seeded project reads before anything is leveled.
        status, _, body = _read()
        assert status == 200
        assert json.loads(body)["contract_version"] == "workspace-control-room-read.v2"

        status, _, body = _request(
            app,
            "GET",
            f"/api/projects/{RPS_PROJECT}/p6/schedule/settings",
            cookie=session.session_id,
            headers=_scope_headers(),
        )
        assert status == 200
        stored = json.loads(body)

        # The exact write the dialog's Run makes: leveling off, no resource
        # list, one stored priority row (the row the engine can apply).
        options = dict(stored.get("schedule_options") or {})
        options["level_all_resources"] = False
        options["resource_list"] = None
        options["priority_list"] = [
            {"field_name": "total_float", "sort_order": "DESCENDING"}
        ]
        payload = {
            "contract_version": stored["contract_version"],
            "expected_record_revision": stored["record_revision"],
            "mode": stored["mode"],
            "project_calendar_id": stored["project_calendar"]["calendar_id"],
            "project_calendar_version": stored["project_calendar"]["calendar_version"],
            "project_calendar_system": stored["project_calendar"]["system"],
            "project_start": stored["project_start"],
            "project_finish": stored["project_finish"],
            "schedule_options": options,
            "project_leveling_priority": stored.get("project_leveling_priority") or 10,
        }
        status, _, body = _request(
            app,
            "POST",
            f"/api/projects/{RPS_PROJECT}/p6/schedule/settings",
            body=json.dumps(payload).encode("utf-8"),
            cookie=session.session_id,
            headers=_scope_headers(),
        )
        assert status == 200, body[:400]

        status, _, body = _request(
            app,
            "POST",
            f"/api/projects/{RPS_PROJECT}/p6/schedule/snapshots",
            body=json.dumps(
                {"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"}
            ).encode("utf-8"),
            cookie=session.session_id,
            headers=_scope_headers(),
        )
        assert status == 201, body[:400]

        # The read the failing page made: still a read, never a validation 400.
        status, _, body = _read()
        assert status == 200, body[:400]
        assert json.loads(body)["contract_version"] == "workspace-control-room-read.v2"
    finally:
        runtime.close()


def test_identity_documents_are_gated_and_their_design_files_stay_static(
    tmp_path: Path,
) -> None:
    """The served preview attaches the identity family without touching Engineering.

    ``/identity`` is the same session-gated document the deployed boundary serves:
    an anonymous visitor goes to sign-in with the requested environment preserved,
    a signed-in visitor gets ``identity.html`` and never the Engineering or
    Enterprise shell, and the files below ``/identity`` stay ordinary static assets
    because a stylesheet or a font carries no user data. The Enterprise environment
    reuses the grant the Enterprise document already requires, so the connection
    invents no role and no second authority.
    """

    runtime = open_preview_runtime(
        tmp_path / "cubi-identity-preview.sqlite3",
        web_root=_web_root(tmp_path),
        reset=True,
    )
    try:
        app = build_preview_application(runtime)

        # 1. Anonymous: the document is a signed-in surface, so it redirects.
        for path in ("/identity", "/identity/", "/identity/reports"):
            status, headers, body = _request(app, "GET", path)
            assert status == 302, (path, status)
            assert body == b"", path
            assert headers["cache-control"] == "no-store", path
            assert "cp_session=" in headers.get("set-cookie", ""), path
        status, headers, _ = _request(app, "GET", "/identity/enterprise")
        assert status == 302
        assert headers["location"] == "/login?next=%2Fidentity%2Fenterprise"

        # 2. A design file is not a signed-in surface. The document cannot render
        #    if its own stylesheet were gated, and a stylesheet holds nothing
        #    private, so it is answered as a static asset with no session.
        status, headers, body = _request(app, "GET", "/identity/assets/css/tokens.css")
        assert status == 200, status
        assert headers["content-type"].startswith("text/css"), headers["content-type"]
        assert b"--radius-2" in body
        assert headers["cache-control"] == "public, max-age=60"
        status, bridge_headers, _ = _request(app, "GET", "/identity/bridge.js")
        assert status == 200, status
        assert bridge_headers["content-type"].startswith("text/javascript"), bridge_headers
        # Stage 2's resolver is served the same way: it owns no route of its own, so
        # every read it makes goes to a /api address this application already gates.
        status, headers, body = _request(app, "GET", "/identity/assets/js/source.js")
        assert status == 200, status
        assert headers["content-type"].startswith("text/javascript"), headers["content-type"]
        assert b"live-cubi" in body
        assert headers["cache-control"] == "public, max-age=60"

        # 3. Sign-in keeps the requested environment and the project it was opened
        #    with, and no other query rides through the login page.
        status, headers, _ = _request(
            app,
            "POST",
            "/preview/login",
            body=b"role=planner&next=%2Fidentity%2F%3Fproject%3Dnorth-1%26token%3Dx",
            content_type="application/x-www-form-urlencoded",
        )
        assert status == 303, status
        assert headers["location"] == "/identity/?project=north-1"
        planner = _session_cookie(headers)

        status, headers, body = _request(app, "GET", "/identity/", cookie=planner)
        assert status == 200, status
        assert b'class="cubi-app" id="app"' in body
        assert b"/dist/main.bundle.js" not in body, "an /identity address never serves Engineering"
        assert b'id="cubi-app"' not in body, "an /identity address never serves Enterprise"
        assert headers["cache-control"] == "no-store"

        # A path-shaped environment deep link is the same document; the connection
        # bridge turns it into the environment route the document owns, so the
        # preview has no route table of its own for it.
        status, _, body = _request(app, "GET", "/identity/reports", cookie=planner)
        assert status == 200, status
        assert b'class="cubi-app" id="app"' in body

        # 4. One role authority: a Planner opens the identity Enterprise
        #    environment because planner is an Engineering read role, and an
        #    account with no Engineering read role is moved off it to the
        #    Workbench, which states the missing grant.
        status, _, body = _request(app, "GET", "/identity/enterprise", cookie=planner)
        assert status == 200, status
        assert b'class="cubi-app" id="app"' in body

        outsider = runtime.sessions.create(
            DemoUser(
                "preview-identity-outsider",
                "Field worker",
                "کارگر",
                "identity-field",
                frozenset({"field_worker"}),
            )
        )
        status, headers, body = _request(
            app, "GET", "/identity/enterprise", cookie=outsider.session_id
        )
        assert status == 303, status
        assert headers["location"] == "/workbench/"
        assert headers["cache-control"] == "no-store"
        assert body == b""
        # The same session still reads the environments it is entitled to, and the
        # redirect did not rotate its cookie.
        assert "cp_session=" not in headers.get("set-cookie", "")
        status, _, body = _request(app, "GET", "/identity/workbench", cookie=outsider.session_id)
        assert status == 200, status
        assert b'class="cubi-app" id="app"' in body

        # 5. A traversal above the family never reaches another document.
        for path in ("/identity/../app.html", "/identity/assets/../../enterprise.html"):
            status, _, body = _request(app, "GET", path, cookie=planner)
            assert status == 404, (path, status)
            assert b'id="app"' not in body, path
            assert b'id="cubi-app"' not in body, path

        # 6. An uninstalled document is reported as missing, not answered with a
        #    shell that belongs to a different environment.
        (runtime.web_root / "identity.html").unlink()
        status, _, body = _request(app, "GET", "/identity/", cookie=planner)
        assert status == 503, status
        assert json.loads(body)["code"] == "IDENTITY_SHELL_MISSING"

        # 7. The Engineering surfaces this branch must not disturb still answer
        #    their own documents from the same application.
        status, _, body = _request(app, "GET", "/app?view=live", cookie=planner)
        assert status == 200, status
        assert b'id="app"' in body
        status, _, body = _request(app, "GET", "/cubi")
        assert status == 200, status
        assert b'id="cubi-app"' in body
    finally:
        runtime.close()
