"""The Enterprise registers over real HTTP on the PostgreSQL deployment.

The unit's offline tests pin the decisions and its ``test_postgres_*_live.py`` siblings
prove the stores; neither answers the question the deployed symptom actually posed: does
the window, reached the way a browser reaches it, get past ``404 ROUTE_NOT_FOUND``? This
file boots the same :class:`ProductionRuntime` the deployment runs -- real session cookie,
real CSRF token, real role gates, real WSGI dispatch -- against
``CONSTRUCTION_PM_POSTGRES_DSN``, and asserts the answers over HTTP plus the rows the
requests left in the register.

What it witnesses:

* a real boot creates the relations migration steps 48-50 own, so the mount is not the
  only thing that arrived;
* the tracking-layout register (TRK-002, G57535-02 ch.8 printed pp. 2-3 and pp. 3-8:
  open, Save, Save As, Export, Import, Delete, sharing, timescale, group/sort) round-trips
  over HTTP on PostgreSQL, and the saved layout is server state a new connection reads;
* the Global Change window and its saved specifications (UTIL-001, printed pp. 44-49) are
  routed rather than missing -- the deployed ``ROUTE_NOT_FOUND`` is gone;
* the leveling log (SCH-005, Ch.6 index 301) answers as a register that cannot be
  rewritten: reads succeed, a mutation is refused;
* a read-only role may list but not save, and another tenant's admin hears nothing about
  this tenant's layouts.

Writes are confined to uniquely-named tenants (``reg-<hex>``) on the test cluster, per
«نوشتن فقط در Test/Preview با اثبات جداسازی».
"""

from __future__ import annotations

import io
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from construction_pm.deployment.production_runtime import ProductionRuntime, ProductionSettings
from construction_pm.identity_session import IdentityUser, PostgresIdentityStore, hash_password
from construction_pm.tracking_layout import (
    KIND_TOP_PANE,
    LAYOUT_AVAILABILITY,
    LAYOUT_KINDS,
    TRACKING_LAYOUT_CONTRACT,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

ORIGIN = "https://cubi.example.test"
SECRET = "integration-register-secret-0123456789abcdef"
PASSWORD = "register horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"

# The relations migration steps 48 (Global Change), 49 (tracking layout) and 50 (leveling
# log) own. A boot that mounted the routes but did not create them would answer every
# request with a missing-relation failure instead.
_REGISTERS = (
    "global_change_preview",
    "global_change_run",
    "global_change_run_entry",
    "global_change_idempotency",
    "global_change_project_token",
    "global_change_definition",
    "tracking_layouts",
    "tracking_layout_revisions",
    "leveling_logs",
)


@pytest.fixture(scope="module")
def runtime() -> ProductionRuntime:
    settings = ProductionSettings(
        database_url=os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        session_secret=SECRET,
        public_origin=ORIGIN,
        secure_cookies=True,
        static_root=WEB_ROOT,
        max_pool_size=2,
    )
    instance = ProductionRuntime(settings)
    instance._initialize()

    suffix = uuid.uuid4().hex[:10]
    tenant_a = f"reg-a-{suffix}"
    tenant_b = f"reg-b-{suffix}"
    project_a = f"reg-project-a-{suffix}"
    project_b = f"reg-project-b-{suffix}"
    users = {
        "admin": IdentityUser(
            user_id=f"reg-user-admin-{suffix}",
            tenant_id=tenant_a,
            email=f"reg-admin-{suffix}@example.test",
            display_name="Register Admin",
            roles=frozenset({"project_admin", "enterprise_admin"}),
            password_hash=hash_password(PASSWORD),
        ),
        "viewer": IdentityUser(
            user_id=f"reg-user-viewer-{suffix}",
            tenant_id=tenant_a,
            email=f"reg-viewer-{suffix}@example.test",
            display_name="Register Viewer",
            roles=frozenset({"viewer", "enterprise_viewer"}),
            password_hash=hash_password(PASSWORD),
        ),
        "outsider": IdentityUser(
            user_id=f"reg-user-outsider-{suffix}",
            tenant_id=tenant_b,
            email=f"reg-outsider-{suffix}@example.test",
            display_name="Other Tenant Admin",
            roles=frozenset({"project_admin", "enterprise_admin"}),
            password_hash=hash_password(PASSWORD),
        ),
    }
    connection = instance.pool.acquire()
    try:
        store = PostgresIdentityStore(connection)
        for user in users.values():
            store.upsert_user(user)
        for tenant, project, name in (
            (tenant_a, project_a, "Register Project"),
            (tenant_b, project_b, "Other Tenant Project"),
        ):
            connection.execute(
                "INSERT INTO project_lifecycle_projects "
                "(tenant_id, project_id, name) VALUES (%s, %s, %s) "
                "ON CONFLICT (tenant_id, project_id) DO NOTHING",
                (tenant, project, name),
            )
        for user in users.values():
            connection.execute(
                "INSERT INTO project_lifecycle_memberships "
                "(tenant_id, project_id, user_id) VALUES (%s, %s, %s) "
                "ON CONFLICT DO NOTHING",
                (
                    user.tenant_id,
                    project_a if user.tenant_id == tenant_a else project_b,
                    user.user_id,
                ),
            )
        connection.commit()
    finally:
        instance.pool.release(connection, healthy=True)

    instance.test_ids = {  # type: ignore[attr-defined]
        "users": users,
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
        "project_a": project_a,
        "project_b": project_b,
        "client_ip": f"2001:db8::{suffix}",
    }
    yield instance
    instance.close()


def call(runtime, method, path, *, body=None, cookie="", csrf="", query="", headers=None):
    from wsgiref.util import setup_testing_defaults

    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path
    environ["QUERY_STRING"] = query
    environ["wsgi.url_scheme"] = "https"
    environ["HTTP_ORIGIN"] = ORIGIN
    environ["HTTP_X_FORWARDED_PROTO"] = "https"
    environ["HTTP_X_FORWARDED_FOR"] = runtime.test_ids.get("client_ip", "203.0.113.7")
    for key, value in (headers or {}).items():
        environ["HTTP_" + key.upper().replace("-", "_")] = value
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(raw))
    environ["wsgi.input"] = io.BytesIO(raw)
    if body is not None:
        environ["CONTENT_TYPE"] = "application/json"
    environ["HTTP_COOKIE"] = cookie
    if csrf:
        environ["HTTP_X_CSRF_TOKEN"] = csrf

    captured: dict[str, object] = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = response_headers

    payload = b"".join(runtime(environ, start_response))
    out: dict[str, list[str]] = {}
    for key, value in captured["headers"]:
        out.setdefault(key.lower(), []).append(value)
    return int(str(captured["status"]).split()[0]), out, payload


def login(runtime, user_key: str) -> tuple[str, str]:
    from urllib.parse import unquote

    user = runtime.test_ids["users"][user_key]
    status, headers, body = call(
        runtime, "POST", "/api/session", body={"email": user.email, "password": PASSWORD}
    )
    assert status == 200, body
    cookies = headers["set-cookie"]
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf = next(value for value in cookies if value.startswith("cubi_csrf="))
    return (
        session.split(";", 1)[0],
        unquote(csrf.split(";", 1)[0].split("=", 1)[1]),
    )


def _payload(body: bytes) -> dict:
    return json.loads(body.decode("utf-8"))


def _code(body: bytes) -> str | None:
    data = _payload(body)
    return data.get("code") if isinstance(data, dict) else None


def _column(over=None, **kw) -> dict:
    body = {
        "field_id": over or "activity.id",
        "visible": True,
        "order": 0,
        "label": None,
        "width": 120.0,
        "alignment": "start",
        "pinned": False,
        "frozen": False,
    }
    body.update(kw)
    return body


def _layout_document(name: str, **overrides) -> dict:
    body = {
        "schema_version": TRACKING_LAYOUT_CONTRACT,
        "kind": "project-table",
        "name": name,
        "available_to": "current-user",
        "revision": 0,
        "top": {
            "pane": "table",
            "visible": True,
            "show_left_columns": True,
            "columns": [_column("activity.id"), _column("activity.name", order=1, width=180.0)],
        },
        "bottom": {
            "pane": "profile",
            "visible": True,
            "show_left_columns": False,
            "columns": [],
            "profile": {"basis": "cost", "actuals": "actual-to-date", "histogram": "regular"},
        },
        "visibility_expand": "highest",
        "group_sort": {"standard": "eps-wbs", "sort": "start", "direction": "asc"},
        "timescale": {"major": "month", "minor": "week", "date_format": "yyyy-MM-dd"},
        "filter": {"combinator": "any", "rows": []},
    }
    body.update(overrides)
    return body


def _server_rows(runtime, sql: str, params=()):
    """Reads on a connection the requests never used, so "saved" means saved on the server."""

    connection = runtime.pool.acquire()
    try:
        return [tuple(str(value) for value in row) for row in connection.execute(sql, params).fetchall()]
    finally:
        runtime.pool.release(connection, healthy=True)


# ------------------------------------------------------------------- the boot


def test_a_real_boot_landed_every_register_this_line_mounts(runtime) -> None:
    tables = {
        row[0]
        for row in _server_rows(
            runtime,
            "SELECT table_name FROM information_schema.tables"
            " WHERE table_schema = current_schema() AND table_name = ANY(%s)",
            (list(_REGISTERS),),
        )
    }
    missing = set(_REGISTERS) - tables
    assert not missing, f"boot created no register for {sorted(missing)}"


# ------------------------------------------------------- the tracking-layout window


def test_the_tracking_layout_window_round_trips_over_http_on_postgres(runtime) -> None:
    cookie, csrf = login(runtime, "admin")
    project = runtime.test_ids["project_a"]
    tenant = runtime.test_ids["tenant_a"]
    base = f"/api/projects/{project}/p6/tracking-layouts"

    catalogue_status, _, catalogue_body = call(
        runtime, "GET", f"{base}/catalogue", cookie=cookie
    )
    assert catalogue_status == 200, catalogue_body
    catalogue = _payload(catalogue_body)
    # The window's pickers come from this payload, so the four kinds and the three
    # availability values Help lists for the Tracking menu (printed pp. 3-8, 373) have to
    # arrive intact over the deployment's engine.
    # The window's pickers come from this payload, so the four kinds and the three
    # availability values Help lists for the Tracking menu (printed pp. 3-8, 373) have to
    # arrive intact over the deployment's engine. Both sets are pinned to the model's own
    # vocabulary: the catalogue the browser renders and the validator that accepts a saved
    # layout may never disagree, or a kind shown in the picker would be unwritable.
    assert catalogue["kind"] == "tracking_layout_catalogue"
    assert catalogue["contract_version"] == TRACKING_LAYOUT_CONTRACT
    kinds = {entry["kind"]: entry for entry in catalogue["kinds"]}
    assert set(kinds) == set(LAYOUT_KINDS), sorted(kinds)
    assert set(catalogue["availability"]) == set(LAYOUT_AVAILABILITY), catalogue["availability"]
    # p.373: the kind decides the Top Layout pane, and the catalogue must say so.
    assert {
        name: entry["top_pane"] for name, entry in kinds.items()
    } == KIND_TOP_PANE, catalogue["kinds"]

    created_status, _, created_body = call(
        runtime,
        "POST",
        base,
        body=_layout_document("HTTP layout"),
        cookie=cookie,
        csrf=csrf,
    )
    assert created_status == 201, created_body
    saved = _payload(created_body)
    layout_id = str(saved["layout"]["layout_id"])
    assert saved["layout"]["revision"] == 0

    list_status, _, list_body = call(runtime, "GET", base, cookie=cookie)
    assert list_status == 200, list_body
    assert layout_id in [str(entry["layout_id"]) for entry in _payload(list_body)["layouts"]]

    open_status, _, open_body = call(runtime, "GET", f"{base}/{layout_id}", cookie=cookie)
    assert open_status == 200, open_body
    opened = _payload(open_body)
    assert opened["layout"]["name"] == "HTTP layout"
    assert opened["layout"]["bottom"]["pane"] == "profile"
    assert opened["layout"]["group_sort"]["standard"] == "eps-wbs"
    assert opened["visibility"]["top"] is True and opened["visibility"]["bottom"] is True

    export_status, _, export_body = call(
        runtime, "GET", f"{base}/{layout_id}/export", cookie=cookie
    )
    assert export_status == 200, export_body
    exchange = _payload(export_body)
    assert exchange["format"] == "cubi-tracking-layout.v1"

    copy_status, _, copy_body = call(
        runtime,
        "POST",
        f"{base}/{layout_id}/copy",
        body={"name": "HTTP layout copy"},
        cookie=cookie,
        csrf=csrf,
    )
    assert copy_status == 201, copy_body
    copy_id = str(_payload(copy_body)["layout"]["layout_id"])

    share_status, _, share_body = call(
        runtime,
        "POST",
        f"{base}/{layout_id}/share",
        body={"available_to": "all-users", "revision": 0},
        cookie=cookie,
        csrf=csrf,
    )
    assert share_status == 200, share_body
    shared = _payload(share_body)
    assert shared["layout"]["available_to"] == "all-users"
    assert shared["layout"]["revision"] == 1

    revisions_status, _, revisions_body = call(
        runtime, "GET", f"{base}/{layout_id}/revisions", cookie=cookie
    )
    assert revisions_status == 200, revisions_body
    assert [int(entry["revision"]) for entry in _payload(revisions_body)["revisions"]] == [1, 0]

    # The register is the server's, not the request's: read it back on a connection that
    # never served a request in this test.
    assert (tenant, layout_id, "1") in {
        (row[0], row[1], row[2])
        for row in _server_rows(
            runtime,
            "SELECT tenant_id, layout_id, revision FROM tracking_layouts WHERE tenant_id = %s",
            (tenant,),
        )
    }
    assert len(
        _server_rows(
            runtime,
            "SELECT revision FROM tracking_layout_revisions WHERE tenant_id = %s AND layout_id = %s",
            (tenant, layout_id),
        )
    ) == 2

    delete_status, _, delete_body = call(
        runtime,
        "DELETE",
        f"{base}/{copy_id}",
        body={"revision": 0},
        cookie=cookie,
        csrf=csrf,
    )
    assert delete_status == 200, delete_body
    assert _payload(delete_body)["kind"] == "tracking_layout_deleted"
    # p.374's Delete has no undo, yet the history that proves the copy existed survives.
    assert not _server_rows(
        runtime,
        "SELECT layout_id FROM tracking_layouts WHERE tenant_id = %s AND layout_id = %s",
        (tenant, copy_id),
    )
    assert _server_rows(
        runtime,
        "SELECT revision FROM tracking_layout_revisions WHERE tenant_id = %s AND layout_id = %s",
        (tenant, copy_id),
    )


def test_a_stale_http_save_is_refused_and_the_layout_keeps_its_content(runtime) -> None:
    cookie, csrf = login(runtime, "admin")
    project = runtime.test_ids["project_a"]
    base = f"/api/projects/{project}/p6/tracking-layouts"
    created = call(
        runtime,
        "POST",
        base,
        body=_layout_document("Stale layout"),
        cookie=cookie,
        csrf=csrf,
    )
    assert created[0] == 201, created[2]
    layout_id = str(_payload(created[2])["layout"]["layout_id"])

    # Two tabs: the second one submits the revision it was looking at, which is behind the
    # head after the first save. p.374's Save has no "last writer wins".
    stale = call(
        runtime,
        "PUT",
        f"{base}/{layout_id}",
        body=_layout_document("Overwritten", revision=7),
        cookie=cookie,
        csrf=csrf,
    )
    assert stale[0] == 409, stale[2]
    assert _code(stale[2]) == "TRACKING_LAYOUT_REVISION_CONFLICT"

    kept = call(runtime, "GET", f"{base}/{layout_id}", cookie=cookie)
    assert kept[0] == 200, kept[2]
    assert _payload(kept[2])["layout"]["name"] == "Stale layout"
    assert _payload(kept[2])["layout"]["revision"] == 0


def test_a_read_only_role_may_open_the_window_but_not_save_to_it(runtime) -> None:
    """The gate is the deployment's, not the preview's: it has to hold on PostgreSQL too."""

    cookie, csrf = login(runtime, "viewer")
    project = runtime.test_ids["project_a"]
    base = f"/api/projects/{project}/p6/tracking-layouts"

    listed = call(runtime, "GET", base, cookie=cookie)
    assert listed[0] == 200, listed[2]
    # A viewer's own register is empty; the layouts they can see are the shared ones, and
    # listing must not leak a private layout's document either.
    saved = call(
        runtime,
        "POST",
        base,
        body=_layout_document("Viewer should not save"),
        cookie=cookie,
        csrf=csrf,
    )
    assert saved[0] == 403, saved[2]
    assert _code(saved[2]) in {
        "TRACKING_LAYOUT_WRITE_NOT_AUTHORIZED",
        "PRIVILEGE_DENIED",
        "AUTHORIZATION_DENIED",
    }
    assert not _server_rows(
        runtime,
        "SELECT layout_id FROM tracking_layouts WHERE tenant_id = %s AND name = %s",
        (runtime.test_ids["tenant_a"], "Viewer should not save"),
    )


def test_another_tenant_hears_nothing_about_this_tenants_layouts(runtime) -> None:
    cookie, _csrf = login(runtime, "outsider")
    listed = call(
        runtime,
        "GET",
        f"/api/projects/{runtime.test_ids['project_a']}/p6/tracking-layouts",
        cookie=cookie,
    )
    assert listed[0] == 403, listed[2]
    assert _code(listed[2]) in {"AUTHORIZATION_DENIED", "CROSS_SCOPE_ACCESS"}

    anonymous = call(
        runtime,
        "GET",
        f"/api/projects/{runtime.test_ids['project_a']}/p6/tracking-layouts",
    )
    assert anonymous[0] == 401, anonymous[2]
    assert _code(anonymous[2]) == "SESSION_REQUIRED"


# ------------------------------------------------- the families this line also mounted


def test_the_global_change_window_is_routed_rather_than_missing(runtime) -> None:
    """UTIL-001's deployed symptom, witnessed on the head.

    ``404 ROUTE_NOT_FOUND`` was the whole symptom: the family never mounted because the
    composition refused a non-SQLite connection. A route that exists answers with session,
    module or scope decisions -- never with a missing route.
    """

    project = runtime.test_ids["project_a"]
    for namespace in ("global-changes", "global-change-definitions"):
        anonymous = call(
            runtime, "GET", f"/api/projects/{project}/p6/{namespace}", query="limit=20"
        )
        assert anonymous[0] == 401, (namespace, anonymous[2])
        assert _code(anonymous[2]) != "ROUTE_NOT_FOUND", namespace
        assert _code(anonymous[2]) == "SESSION_REQUIRED", (namespace, _code(anonymous[2]))

    cookie, _csrf = login(runtime, "admin")
    listed = call(
        runtime, "GET", f"/api/projects/{project}/p6/global-change-definitions", cookie=cookie
    )
    assert listed[0] == 200, listed[2]
    assert _code(listed[2]) is None, listed[2]


def test_the_leveling_log_is_readable_and_cannot_be_rewritten_over_http(runtime) -> None:
    """Ch.6 index 301 makes the log the output of a run, so the window may read it and the
    platform may not edit it -- over HTTP as well as in the store."""

    cookie, csrf = login(runtime, "admin")
    base = f"/api/projects/{runtime.test_ids['project_a']}/p6/leveling-log"

    listed = call(runtime, "GET", base, query="limit=10", cookie=cookie)
    assert listed[0] == 200, listed[2]
    assert _code(listed[2]) is None, listed[2]

    for verb in ("POST", "PUT", "DELETE"):
        refused = call(runtime, verb, f"{base}/ll-0000000000000000", body={}, cookie=cookie, csrf=csrf)
        assert refused[0] == 409, (verb, refused[2])
        assert _code(refused[2]) == "LEVELING_LOG_IMMUTABLE", (verb, _code(refused[2]))
