"""Live PostgreSQL acceptance for the production financial-period register.

``GET/POST /api/projects/{id}/p6/financial-periods`` backs the Administration
window's Periods tab and the profile Earned Value series. Before this module
existed, the API was never passed to the production composition, so the
deployed app answered ``ROUTE_NOT_FOUND`` even though the handler, repository
and migration existed. These tests drive the real WSGI application exported by
``api/index.py`` against a throw-away PostgreSQL schema and prove the register
reads and writes the same durable rows the EVM series measures against.

Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_production_financial_periods_postgres_live.py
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
SECRET = "financial-periods-session-secret-0123456789"
ADMIN_PASSWORD = "admin horse battery staple"
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"


def _call(runtime, method, path, *, body=None, cookie="", csrf=""):
    from wsgiref.util import setup_testing_defaults

    environ: dict[str, object] = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = path
    environ["wsgi.url_scheme"] = "https"
    environ["HTTP_ORIGIN"] = ORIGIN
    environ["HTTP_X_FORWARDED_PROTO"] = "https"
    environ["HTTP_X_FORWARDED_FOR"] = "203.0.113.11"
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
    return int(str(captured["status"]).split()[0]), captured["headers"], payload


@pytest.fixture(scope="module")
def runtime():
    import psycopg

    schema = f"cubi_finper_{uuid.uuid4().hex[:10]}"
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
            scheduling_worker_token="financial-periods-worker-token-0123456789",
        )
    )
    instance._initialize()

    suffix = uuid.uuid4().hex[:8]
    tenant = f"tenant-{suffix}"
    project = f"project-{suffix}"
    admin = IdentityUser(
        user_id=f"user-admin-{suffix}",
        tenant_id=tenant,
        email=f"admin-{suffix}@example.test",
        display_name="Admin",
        roles=frozenset({"project_admin", "enterprise_admin"}),
        password_hash=hash_password(ADMIN_PASSWORD),
    )
    connection = instance.pool.acquire()
    try:
        PostgresIdentityStore(connection).upsert_user(admin)
        connection.execute(
            "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) "
            "VALUES (%s, %s, %s)",
            (tenant, project, "Financial Period Project"),
        )
        connection.execute(
            "INSERT INTO project_lifecycle_memberships (tenant_id, project_id, user_id) "
            "VALUES (%s, %s, %s)",
            (tenant, project, admin.user_id),
        )
        connection.commit()
    finally:
        instance.pool.release(connection, healthy=True)

    instance.test_ids = {  # type: ignore[attr-defined]
        "schema": schema,
        "tenant": tenant,
        "project": project,
        "admin": admin,
    }
    yield instance
    instance.close()
    teardown = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        teardown.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    finally:
        teardown.close()


def _login(runtime):
    admin = runtime.test_ids["admin"]
    status, headers, body = _call(
        runtime,
        "POST",
        "/api/session",
        body={"email": admin.email, "password": ADMIN_PASSWORD},
    )
    assert status == 200, body
    cookies = [value for key, value in headers if key.lower() == "set-cookie"]
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf_cookie = next(value for value in cookies if value.startswith("cubi_csrf="))
    csrf = unquote(csrf_cookie.split(";", 1)[0].split("=", 1)[1])
    return session.split(";", 1)[0], csrf


def test_financial_period_register_is_mounted_and_round_trips(runtime):
    project = runtime.test_ids["project"]
    cookie, csrf = _login(runtime)
    path = f"/api/projects/{project}/p6/financial-periods"

    status, _, body = _call(runtime, "GET", path, cookie=cookie, csrf=csrf)
    assert status == 200, body
    listing = json.loads(body)
    assert listing["contract_version"] == "p6-financial-period-api.v1"
    assert listing["financial_periods"] == []

    created = {
        "period_id": "2026-12",
        "name": "December 2026",
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
        "status": "OPEN",
    }
    status, _, body = _call(
        runtime, "POST", path, body=created, cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    period = json.loads(body)["financial_period"]
    assert period["period_id"] == "2026-12"
    assert period["status"] == "OPEN"

    status, _, body = _call(runtime, "GET", path, cookie=cookie, csrf=csrf)
    assert status == 200, body
    listing = json.loads(body)
    assert [item["financial_period"]["period_id"] for item in listing["financial_periods"]] == [
        "2026-12"
    ]

    status, _, body = _call(
        runtime, "GET", f"{path}/2026-12", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    assert json.loads(body)["financial_period"]["name"] == "December 2026"

    status, _, body = _call(
        runtime, "GET", f"{path}/missing-period", cookie=cookie, csrf=csrf
    )
    assert status == 404
    assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_NOT_FOUND"


def test_created_period_is_the_durable_row_the_series_reads(runtime):
    project = runtime.test_ids["project"]
    tenant = runtime.test_ids["tenant"]
    cookie, csrf = _login(runtime)
    status, _, body = _call(
        runtime,
        "POST",
        f"/api/projects/{project}/p6/financial-periods",
        body={
            "period_id": "2027-01",
            "name": "January 2027",
            "start_date": "2027-01-01",
            "end_date": "2027-01-31",
            "status": "CLOSED",
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body

    connection = runtime.pool.acquire()
    try:
        row = connection.execute(
            "SELECT period_id, name, start_date, end_date, status "
            "FROM p6_financial_period WHERE tenant_id=%s AND project_id=%s "
            "AND period_id=%s",
            (tenant, project, "2027-01"),
        ).fetchone()
        connection.rollback()
    finally:
        runtime.pool.release(connection, healthy=True)
    assert row == ("2027-01", "January 2027", "2027-01-01", "2027-01-31", "CLOSED")


# --------------------------------------------------------------------------- calendars
# Admin, Financial Period Calendars (printed pp. 21-24) and Ch.14, Assign Financial
# Period Calendars. The register was composed only in the preview runtime, so every
# /p6/financial-period-calendar* route answered ROUTE_NOT_FOUND in the deployed app
# and no migration step created the tables the register reads.


def _calendar_paths(project: str) -> tuple[str, str]:
    root = f"/api/projects/{project}/p6/"
    return root + "financial-period-calendars", root + "financial-period-calendar"


def _period_free_project(runtime) -> str:
    """A second project of the same tenant, so p.24's delete rules can be told apart."""

    project = f"project-{uuid.uuid4().hex[:8]}"
    admin = runtime.test_ids["admin"]
    connection = runtime.pool.acquire()
    try:
        connection.execute(
            "INSERT INTO project_lifecycle_projects (tenant_id, project_id, name) "
            "VALUES (%s, %s, %s)",
            (runtime.test_ids["tenant"], project, "Calendar Project"),
        )
        connection.execute(
            "INSERT INTO project_lifecycle_memberships (tenant_id, project_id, user_id) "
            "VALUES (%s, %s, %s)",
            (runtime.test_ids["tenant"], project, admin.user_id),
        )
        connection.commit()
    finally:
        runtime.pool.release(connection, healthy=True)
    return project


def test_the_calendar_register_is_mounted_and_keeps_one_default(runtime):
    register, _ = _calendar_paths(runtime.test_ids["project"])
    cookie, csrf = _login(runtime)

    status, _, body = _call(runtime, "GET", register, cookie=cookie, csrf=csrf)
    assert status == 200, body
    listing = json.loads(body)
    assert listing["contract_version"] == "p6-financial-period-calendar-api.v1"
    assert listing["financial_period_calendars"] == []
    assert listing["default_calendar_id"] is None

    # p.21: Add, type the Financial Period Calendar Name, mar the Default option.
    status, _, body = _call(
        runtime,
        "POST",
        register,
        body={"calendar_id": "fy-2026", "name": "Fiscal Year 2026", "is_default": True},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assert json.loads(body)["financial_period_calendar"]["is_default"] is True

    # p.21 speaks of one default calendar for the organization, so the second
    # Default moves the flag instead of adding a competitor.
    status, _, body = _call(
        runtime,
        "POST",
        register,
        body={"calendar_id": "q-2026", "name": "Quarterly 2026", "is_default": True},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body

    status, _, body = _call(runtime, "GET", register, cookie=cookie, csrf=csrf)
    assert status == 200, body
    listing = json.loads(body)
    rows = {
        item["financial_period_calendar"]["calendar_id"]: item["financial_period_calendar"]
        for item in listing["financial_period_calendars"]
    }
    assert sorted(rows) == ["fy-2026", "q-2026"]
    assert [row["calendar_id"] for row in rows.values() if row["is_default"]] == ["q-2026"]
    assert listing["default_calendar_id"] == "q-2026"

    # p.22 step 2: Modify renames the selected row and keeps its identity.
    status, _, body = _call(
        runtime,
        "PUT",
        f"{register}/fy-2026",
        body={"name": "Corporate Fiscal Year"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    renamed = json.loads(body)["financial_period_calendar"]
    assert renamed == {"calendar_id": "fy-2026", "name": "Corporate Fiscal Year", "is_default": False}

    connection = runtime.pool.acquire()
    try:
        stored = connection.execute(
            "SELECT calendar_id, name, is_default FROM p6_financial_period_calendar "
            "WHERE tenant_id=%s ORDER BY calendar_id",
            (runtime.test_ids["tenant"],),
        ).fetchall()
        connection.rollback()
    finally:
        runtime.pool.release(connection, healthy=True)
    assert [tuple(row) for row in stored] == [
        ("fy-2026", "Corporate Fiscal Year", 0),
        ("q-2026", "Quarterly 2026", 1),
    ]


def test_assigning_a_calendar_to_a_project_and_the_default_in_between(runtime):
    project = runtime.test_ids["project"]
    register, in_force = _calendar_paths(project)
    cookie, csrf = _login(runtime)

    _call(
        runtime,
        "POST",
        register,
        body={"calendar_id": "fy-2026", "name": "Fiscal Year 2026", "is_default": True},
        cookie=cookie,
        csrf=csrf,
    )
    _call(
        runtime,
        "POST",
        register,
        body={"calendar_id": "q-2026", "name": "Quarterly 2026"},
        cookie=cookie,
        csrf=csrf,
    )

    # p.21 step 4: a project with no calendar of its own reads through the default.
    status, _, body = _call(runtime, "GET", in_force, cookie=cookie, csrf=csrf)
    assert status == 200, body
    assert json.loads(body) == {
        "contract_version": "p6-financial-period-calendar-api.v1",
        "kind": "p6_financial_period_calendar_effective",
        "tenant_id": runtime.test_ids["tenant"],
        "project_id": project,
        "calendar_id": "fy-2026",
        "assigned": False,
        "financial_period_calendar": {
            "calendar_id": "fy-2026",
            "name": "Fiscal Year 2026",
            "is_default": True,
        },
    }

    status, _, body = _call(
        runtime,
        "PUT",
        in_force,
        body={"calendar_id": "q-2026"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 200, body
    assignment = json.loads(body)
    assert assignment["assigned"] is True
    assert assignment["calendar_id"] == "q-2026"
    assert assignment["financial_period_calendar"]["name"] == "Quarterly 2026"

    # Ch.14 refuses a calendar the organization has not defined.
    status, _, body = _call(
        runtime,
        "PUT",
        in_force,
        body={"calendar_id": "no-such-calendar"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 404, body
    assert json.loads(body)["code"] == "P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND"

    # p.24 deletes a calendar "containing the period you want to delete": this
    # project's periods are cut along q-2026, so the row stays. Either refusal means
    # the same thing here — the register still depends on the calendar — and which
    # code answers depends on whether this project's period register has any row,
    # which it does when the tests above have run and not when they have been skipped.
    status, _, body = _call(
        runtime, "DELETE", f"{register}/q-2026", cookie=cookie, csrf=csrf
    )
    assert status == 409, body
    assert json.loads(body)["code"] in {
        "FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS",
        "FINANCIAL_PERIOD_CALENDAR_IN_USE",
    }

    # OK assigned it; taking the assignment back returns the project to the default.
    status, _, body = _call(runtime, "DELETE", in_force, cookie=cookie, csrf=csrf)
    assert status == 200, body
    assert json.loads(body)["assigned"] is False
    status, _, body = _call(runtime, "GET", in_force, cookie=cookie, csrf=csrf)
    assert status == 200, body
    effective = json.loads(body)
    assert effective["calendar_id"] == "fy-2026"
    assert effective["assigned"] is False

    connection = runtime.pool.acquire()
    try:
        left = connection.execute(
            "SELECT project_id, calendar_id FROM p6_financial_period_calendar_assignment "
            "WHERE tenant_id=%s",
            (runtime.test_ids["tenant"],),
        ).fetchall()
        connection.rollback()
    finally:
        runtime.pool.release(connection, healthy=True)
    assert [tuple(row) for row in left] == []


def test_a_calendar_no_period_lives_in_deletes(runtime):
    """p.24: Delete removes the selected calendar once nothing depends on it."""

    project = _period_free_project(runtime)
    register, in_force = _calendar_paths(project)
    cookie, csrf = _login(runtime)

    _call(
        runtime,
        "POST",
        register,
        body={"calendar_id": "fy-2026", "name": "Fiscal Year 2026", "is_default": True},
        cookie=cookie,
        csrf=csrf,
    )
    _call(
        runtime,
        "POST",
        register,
        body={"calendar_id": "extra", "name": "Extra Calendar"},
        cookie=cookie,
        csrf=csrf,
    )

    status, _, body = _call(
        runtime, "DELETE", f"{register}/extra", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    assert json.loads(body)["deleted"] is True

    # The assigned calendar is the one a period delete would orphan, so it refuses;
    # after Unassign the same command succeeds.
    status, _, body = _call(
        runtime, "PUT", in_force, body={"calendar_id": "fy-2026"}, cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    status, _, body = _call(
        runtime, "DELETE", f"{register}/fy-2026", cookie=cookie, csrf=csrf
    )
    assert status == 409, body
    assert json.loads(body)["code"] == "FINANCIAL_PERIOD_CALENDAR_IN_USE"

    status, _, body = _call(runtime, "DELETE", in_force, cookie=cookie, csrf=csrf)
    assert status == 200, body
    status, _, body = _call(
        runtime, "DELETE", f"{register}/fy-2026", cookie=cookie, csrf=csrf
    )
    assert status == 200, body
    assert json.loads(body)["deleted"] is True

    status, _, body = _call(runtime, "GET", register, cookie=cookie, csrf=csrf)
    assert status == 200, body
    remaining = {
        item["financial_period_calendar"]["calendar_id"]
        for item in json.loads(body)["financial_period_calendars"]
    }
    # The other tests of this tenant may still have calendars of their own; what
    # must be gone are the two this test deleted.
    assert remaining.isdisjoint({"extra", "fy-2026"})
    # With nothing left to follow, this project says so instead of inventing a calendar.
    status, _, body = _call(runtime, "GET", in_force, cookie=cookie, csrf=csrf)
    assert status == 200, body
    assert json.loads(body)["calendar_id"] is None
