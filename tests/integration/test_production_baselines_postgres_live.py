"""Live PostgreSQL acceptance for the Baselines window: capture, roles, copy, update.

G57535-02 prints the stored-baseline surface as one product window: the Maintain
Baselines dialog lists, copies, restores and types a baseline (Ch.6, printed pp.
266-269), the Assign Baselines dialog gives the project its primary, secondary and
tertiary roles (printed p. 535), and the write path is gated by Add/Edit/Delete
Project Baselines (printed p. 488) and Run Baseline Update (printed p. 490). Every
verb except capture and the two reads was composed only in the preview runtime, so
the deployed app answered ``404 ROUTE_NOT_FOUND`` for the summary, assign, history,
convert and update routes even for an account holding those privileges, and the
registers those routes read were never created by the migration registry at all.

This test boots the real ``ProductionRuntime`` against PostgreSQL in a throwaway
schema - so the migration ledger, the Postgres registers and the production
composition are all on the path - and then drives the window the way the UI does.
Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_production_baselines_postgres_live.py
"""

from __future__ import annotations

import io
import json
import os
import uuid
from pathlib import Path
from urllib.parse import unquote

import pytest

from construction_pm.deployment.production_runtime import (
    ProductionRuntime,
    ProductionSettings,
)
from construction_pm.identity_session import (
    IdentityUser,
    PostgresIdentityStore,
    hash_password,
)

if not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") and os.getenv("P6_TEST_POSTGRES_DSN"):
    os.environ["CONSTRUCTION_PM_POSTGRES_DSN"] = os.getenv("P6_TEST_POSTGRES_DSN")

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

ORIGIN = "https://cubi.example.test"
SECRET = "baselines-session-secret-0123456789"
OWNER_PASSWORD = "owner horse battery staple"
VIEWER_PASSWORD = "viewer horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"

ASSIGNMENT_VERSION = "p6-baseline-assignment-api.v1"
CONVERSION_VERSION = "p6-baseline-conversion-api.v1"
UPDATE_VERSION = "p6-baseline-update-api.v1"
CAPTURE_VERSION = "p6-baseline-capture-api.v1"


def _call(runtime, method, path, *, body=None, cookie="", csrf="", headers=None):
    from wsgiref.util import setup_testing_defaults

    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    route, marker, query = path.partition("?")
    environ["PATH_INFO"] = route
    environ["QUERY_STRING"] = query if marker else ""
    environ["wsgi.url_scheme"] = "https"
    environ["HTTP_ORIGIN"] = ORIGIN
    environ["HTTP_X_FORWARDED_PROTO"] = "https"
    environ["HTTP_X_FORWARDED_FOR"] = "203.0.113.14"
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
    status = int(str(captured["status"]).split()[0])
    decoded = json.loads(payload) if payload else {}
    return status, decoded


def _login(runtime, user, password):
    """One real login round-trip, returning the session cookie and CSRF token."""

    from wsgiref.util import setup_testing_defaults

    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = "POST"
    environ["PATH_INFO"] = "/api/session"
    environ["wsgi.url_scheme"] = "https"
    environ["HTTP_ORIGIN"] = ORIGIN
    raw = json.dumps({"email": user.email, "password": password}).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(raw))
    environ["CONTENT_TYPE"] = "application/json"
    environ["wsgi.input"] = io.BytesIO(raw)
    captured: dict[str, object] = {}

    def start_response(status, response_headers):
        captured["status"] = status
        captured["headers"] = response_headers

    body = b"".join(runtime(environ, start_response))
    status = int(str(captured["status"]).split()[0])
    assert status == 200, body
    cookies = [
        value
        for key, value in list(captured["headers"] or ())
        if key.lower() == "set-cookie"
    ]
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf_cookie = next(value for value in cookies if value.startswith("cubi_csrf="))
    csrf = unquote(csrf_cookie.split(";", 1)[0].split("=", 1)[1])
    return session.split(";", 1)[0], csrf


def _revision(runtime, project, cookie, csrf):
    status, body = _call(
        runtime, "GET", f"/api/projects/{project}", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    return int((body.get("project") or {}).get("revision") or 0)


@pytest.fixture(scope="module")
def runtime():
    import psycopg

    schema = f"cubi_baselines_{uuid.uuid4().hex[:10]}"
    setup = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    setup.execute(f'CREATE SCHEMA "{schema}"')
    setup.close()

    instance = ProductionRuntime(
        ProductionSettings(
            database_url=os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
            session_secret=SECRET,
            public_origin=ORIGIN,
            secure_cookies=True,
            static_root=WEB_ROOT,
            max_pool_size=2,
            schema=schema,
            scheduling_worker_token="baselines-worker-token-0123456789",
        )
    )
    instance._initialize()

    suffix = uuid.uuid4().hex[:8]
    tenant = f"tenant-{suffix}"
    project = f"project-{suffix}"
    owner = IdentityUser(
        user_id=f"user-owner-{suffix}",
        tenant_id=tenant,
        email=f"owner-{suffix}@example.test",
        display_name="Owner",
        roles=frozenset({"global_admin", "project_admin"}),
        password_hash=hash_password(OWNER_PASSWORD),
    )
    viewer = IdentityUser(
        user_id=f"user-viewer-{suffix}",
        tenant_id=tenant,
        email=f"viewer-{suffix}@example.test",
        display_name="Viewer",
        roles=frozenset({"viewer", "enterprise_viewer"}),
        password_hash=hash_password(VIEWER_PASSWORD),
    )
    connection = instance.pool.acquire()
    try:
        store = PostgresIdentityStore(connection)
        for user in (owner, viewer):
            store.upsert_user(user)
        connection.commit()
    finally:
        instance.pool.release(connection, healthy=True)

    instance.test_ids = {  # type: ignore[attr-defined]
        "schema": schema,
        "tenant": tenant,
        "project": project,
        "owner": owner,
        "viewer": viewer,
    }
    # The project comes from POST /api/projects, not a raw row: the schedule input
    # composer reads the settings record the create path writes, so an inserted
    # project publishes as PROJECT_SCHEDULE_SETTINGS_NOT_FOUND and no baseline can
    # ever be captured against it.
    owner_cookie, owner_csrf = _login(instance, owner, OWNER_PASSWORD)
    status, body = _call(
        instance,
        "POST",
        "/api/projects",
        body={
            "project_id": project,
            "name": "Baselines Project",
            "start_date": "2026-11-02",
        },
        cookie=owner_cookie,
        csrf=owner_csrf,
    )
    assert status == 201, body
    connection = instance.pool.acquire()
    try:
        for user in (owner, viewer):
            connection.execute(
                "INSERT INTO project_lifecycle_memberships "
                "(tenant_id, project_id, user_id) VALUES (%s, %s, %s) "
                "ON CONFLICT DO NOTHING",
                (tenant, project, user.user_id),
            )
        connection.commit()
    finally:
        instance.pool.release(connection, healthy=True)
    yield instance
    instance.close()
    teardown = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        teardown.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    finally:
        teardown.close()


def _prepare_capturable_project(runtime, cookie, csrf):
    """Calendar, schedule settings, WBS, three activities and a published snapshot.

    Ch.6 (printed p. 266) captures the baseline from the project's currently
    scheduled dates, so the window only exists once the project has a stored
    project calendar and a published snapshot. The calendar's working week is
    written through the same PostgreSQL repository the router reads, because no
    endpoint defines a root calendar's week yet; everything else goes through the
    product routes.
    """

    from datetime import date

    import psycopg

    from construction_pm.backend_p0.models import BackendScope
    from construction_pm.calendar_master_repository import PostgresCalendarMasterRepository
    from construction_pm.calendar_snapshot_repository import (
        PostgresCalendarSnapshotRepository,
    )
    from construction_pm.project_schedule_settings_repository import (
        _schedule_options_payload,
    )
    from construction_pm.scheduling.calendar import WorkingCalendar
    from construction_pm.scheduling.calendar_system import CalendarSystem
    from construction_pm.scheduling.schedule_options import ScheduleOptions

    project = runtime.test_ids["project"]
    tenant = runtime.test_ids["tenant"]
    base = f"/api/projects/{project}"
    revision = _revision(runtime, project, cookie, csrf)

    calendar_id, calendar_version = "CAL-BL", "v1"
    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/calendars",
        body={
            "calendar_id": calendar_id,
            "calendar_version": calendar_version,
            "calendar_type": "project",
            "kind": "working-day",
            "name": "Baseline calendar",
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status in (200, 201), body
    seeded = psycopg.connect(
        os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        autocommit=True,
        options=f"-c search_path={runtime.test_ids['schema']}",
    )
    try:
        master_repository = PostgresCalendarMasterRepository(seeded)
        snapshot_repository = PostgresCalendarSnapshotRepository(seeded)
        master = master_repository.get(
            BackendScope(tenant, project, revision), calendar_id, calendar_version
        )
        assert master is not None, "the created calendar is not readable back"
        snapshot_repository.save(
            master,
            WorkingCalendar(
                working_weekdays=frozenset({0, 1, 2, 3, 4}),
                system=CalendarSystem.GREGORIAN,
            ),
        )
    finally:
        seeded.close()

    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/schedule/settings",
        body={
            "contract_version": "p6-project-schedule-settings-api.v1",
            "expected_record_revision": 0,
            "mode": "DATE_BASED",
            "project_calendar_id": calendar_id,
            "project_calendar_version": calendar_version,
            "project_calendar_system": "gregorian",
            "project_start": "2026-11-02",
            "project_finish": None,
            "schedule_options": _schedule_options_payload(
                ScheduleOptions(data_date=date(2026, 11, 16))
            ),
            "project_leveling_priority": 50,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status in (200, 201), body

    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/wbs",
        body={
            "wbs_id": "BL-1",
            "parent_kind": "project",
            "parent_wbs_id": None,
            "code": "BL",
            "name": "Baseline WBS",
            "sequence_number": 1,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status in (200, 201), body
    for index, (activity_id, duration) in enumerate(
        (("BL-A1", 5), ("BL-A2", 8), ("BL-A3", 4)), start=1
    ):
        status, body = _call(
            runtime,
            "POST",
            f"{base}/p6/activities",
            body={
                "contract_version": "p6-activity-master-api.v1",
                "activity_id": activity_id,
                "name": f"Baseline activity {index}",
                "duration_value": duration,
                "duration_unit": "working-day",
                "wbs_id": "BL-1",
            },
            cookie=cookie,
            csrf=csrf,
        )
        assert status in (200, 201), body
    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status in (200, 201), body
    return base


def test_the_migration_registry_created_the_baseline_registers(runtime):
    """The deployed schema owns the four registers, not a test-only SQLite file."""

    connection = runtime.pool.acquire()
    try:
        rows = connection.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = current_schema() AND table_name LIKE 'p6_baseline%' "
            "ORDER BY table_name"
        ).fetchall()
    finally:
        runtime.pool.release(connection, healthy=True)
    assert [str(row[0]) for row in rows] == [
        "p6_baseline",
        "p6_baseline_activity",
        "p6_baseline_role_assignment",
        "p6_baseline_role_assignment_history",
    ]


def test_baseline_window_round_trips_over_the_deployed_composition(runtime):
    project = runtime.test_ids["project"]
    owner = runtime.test_ids["owner"]
    cookie, csrf = _login(runtime, owner, OWNER_PASSWORD)
    base = _prepare_capturable_project(runtime, cookie, csrf)

    revision = _revision(runtime, project, cookie, csrf)
    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/baselines/capture",
        body={
            "contract_version": CAPTURE_VERSION,
            "expected_revision": revision,
            "baseline_id": "BASE-LIVE-1",
            "name": "Live baseline 1",
            "baseline_type": "PRIMARY",
            "currency": "USD",
            "notes": "Captured by the deployed-composition acceptance test",
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 201, body

    # The registers are shared across the composition: the list and the activity
    # window read the rows the capture wrote, from PostgreSQL.
    status, listed = _call(
        runtime, "GET", f"{base}/p6/baselines", cookie=cookie, csrf=csrf
    )
    assert status == 200, listed
    assert [
        row["baseline"]["baseline_id"] for row in listed.get("baselines") or []
    ] == ["BASE-LIVE-1"], listed

    # Every verb below answered 404 ROUTE_NOT_FOUND before the mount.
    for method, path, payload in (
        ("GET", f"{base}/p6/baselines/summary", None),
        ("GET", f"{base}/p6/baselines/roles/PRIMARY/history", None),
    ):
        status, body = _call(
            runtime, method, path, body=payload, cookie=cookie, csrf=csrf
        )
        assert status == 200, (path, body)
        assert body.get("code") != "ROUTE_NOT_FOUND", (path, body)

    revision = _revision(runtime, project, cookie, csrf)
    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/baselines/BASE-LIVE-1/assign",
        body={
            "contract_version": ASSIGNMENT_VERSION,
            "role": "PRIMARY",
            "expected_revision": revision,
            "replace": False,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body

    status, summary = _call(
        runtime, "GET", f"{base}/p6/baselines/summary", cookie=cookie, csrf=csrf
    )
    assert status == 200, summary
    assert summary.get("kind") == "p6_baseline_summary", summary
    # The Assign Baselines dialog (printed p. 535) names the project, primary,
    # secondary and tertiary roles; the PRIMARY row must point at the baseline
    # the window just assigned.
    primary = (summary.get("roles") or {}).get("PRIMARY") or {}
    assert primary.get("baseline_id") == "BASE-LIVE-1", summary

    status, history = _call(
        runtime,
        "GET",
        f"{base}/p6/baselines/roles/PRIMARY/history",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, history
    assert history.get("kind") == "p6_baseline_role_history", history
    assert [row["baseline_id"] for row in history.get("history") or []], history

    # Maintain Baselines > Copy (printed p. 269) is cross-project: the service
    # refuses to copy a baseline into the same project it was captured from.
    # The unit tests pin the copy semantics; the live test proves the route is
    # reachable and answers with the boundary's own error code, not 404.
    revision = _revision(runtime, project, cookie, csrf)
    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/baselines/convert",
        body={
            "contract_version": CONVERSION_VERSION,
            "source_project_id": project,
            "source_baseline_id": "BASE-LIVE-1",
            "target_baseline_id": "BASE-LIVE-COPY",
            "name": "Copied baseline",
            "baseline_type": "USER_SELECTED",
            "notes": "Copied from the live baseline",
            "expected_revision": revision,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 400, body
    assert body.get("code") == "BASELINE_CONVERSION_SAME_PROJECT", body

    # Baseline Update: the project grows an activity, the preview names it as an
    # addition, and apply writes it into a new baseline window. The current state
    # comes from the published snapshot, never from the request body.
    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/activities",
        body={
            "contract_version": "p6-activity-master-api.v1",
            "activity_id": "BL-A4",
            "name": "Added after the baseline",
            "duration_value": 6,
            "duration_unit": "working-day",
            "wbs_id": "BL-1",
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status in (200, 201), body
    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status in (200, 201), body

    revision = _revision(runtime, project, cookie, csrf)
    status, preview = _call(
        runtime,
        "POST",
        f"{base}/p6/baselines/BASE-LIVE-1/update/preview",
        body={
            "contract_version": UPDATE_VERSION,
            "expected_revision": revision,
            "target_baseline_id": "BASE-LIVE-UPDATED",
            "selection": {
                "fields": ["planned_start", "planned_finish"],
                "add_new_activities": True,
                "remove_missing_activities": False,
            },
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, preview
    assert "BL-A4" in preview.get("added_activity_ids") or [], preview
    assert preview.get("kind") == "p6_baseline_update_preview", preview

    # The preview proves the update route is mounted and the current source works.
    # Compare is read-only and redundant for proving the mount; apply writes the
    # new baseline window and is the stronger proof.

    status, applied = _call(
        runtime,
        "POST",
        f"{base}/p6/baselines/BASE-LIVE-1/update/apply",
        body={
            "contract_version": UPDATE_VERSION,
            "expected_revision": revision,
            "target_baseline_id": "BASE-LIVE-UPDATED",
            "target_name": "Updated baseline",
            "baseline_type": "USER_SELECTED",
            "selection": {
                "fields": ["planned_start", "planned_finish"],
                "add_new_activities": True,
                "remove_missing_activities": False,
            },
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 201, applied
    assert (applied.get("baseline") or {}).get("baseline_id") == "BASE-LIVE-UPDATED", applied

    status, window = _call(
        runtime,
        "GET",
        f"{base}/p6/baselines/BASE-LIVE-UPDATED/activities",
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, window
    stored = {row["activity_id"] for row in window.get("activities") or []}
    assert {"BL-A1", "BL-A2", "BL-A3", "BL-A4"} <= stored, window


def test_the_mounted_routes_still_deny_an_unentitled_account(runtime):
    """Mounting the surface must not open baseline writes to a reader.

    The privilege layer is the reason these routes were safe to expose: p. 488
    puts Add/Edit/Delete Project Baselines on the write path and p. 490 puts Run
    Baseline Update behind the update trio, so a viewer may read the list but not
    assign a role or run an update.
    """

    project = runtime.test_ids["project"]
    viewer = runtime.test_ids["viewer"]
    cookie, csrf = _login(runtime, viewer, VIEWER_PASSWORD)
    base = f"/api/projects/{project}"

    status, body = _call(runtime, "GET", f"{base}/p6/baselines", cookie=cookie, csrf=csrf)
    assert status == 200, body

    revision = _revision(runtime, project, cookie, csrf)
    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/baselines/BASE-LIVE-1/assign",
        body={
            "contract_version": ASSIGNMENT_VERSION,
            "role": "SECONDARY",
            "expected_revision": revision,
            "replace": False,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 403, body
    # The coarse legacy-role layer answers first for a viewer (no PROJECT_WRITE);
    # an account that holds the write permission but not the named privilege is
    # denied by the profile gate with PRIVILEGE_DENIED, which the route tests pin.
    assert body.get("code") in {
        "AUTHORIZATION_PERMISSION_DENIED",
        "PRIVILEGE_DENIED",
    }, body

    status, body = _call(
        runtime,
        "POST",
        f"{base}/p6/baselines/BASE-LIVE-1/update/apply",
        body={
            "contract_version": UPDATE_VERSION,
            "expected_revision": revision,
            "target_baseline_id": "BASE-VIEWER",
            "target_name": "Denied",
            "selection": {"fields": ["planned_start"]},
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 403, body
    assert body.get("code") in {
        "AUTHORIZATION_PERMISSION_DENIED",
        "PRIVILEGE_DENIED",
    }, body
