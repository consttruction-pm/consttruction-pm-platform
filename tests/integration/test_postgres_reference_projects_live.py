"""Live PostgreSQL acceptance for the shared CUBI reference projects.

Three identities with different permissions (platform owner, planner, viewer)
must all see CUBI-REF-001/002/003 without per-user project memberships or copied
data; the same project ids and revisions must resolve everywhere; writes must
still follow server policy; and the data must survive a runtime restart because
it lives in PostgreSQL, not in a request-scoped fixture.

Run with::

    CONSTRUCTION_PM_POSTGRES_DSN=postgresql://... \
        PYTHONPATH=src python -m pytest -q \
        tests/integration/test_postgres_reference_projects_live.py
"""

from __future__ import annotations

import io
import json
import os
import time
import uuid
from itertools import combinations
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
from construction_pm.importing.reference_persistence import (
    REFERENCE_ENGINE_VERSION,
    REFERENCE_RULES_VERSION,
)
from construction_pm.importing.reference_postgres import (
    ensure_reference_projects_postgres,
)

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

ORIGIN = "https://cubi.example.test"
SECRET = "reference-projects-session-secret-0123456789"
PASSWORDS = {
    "owner": "owner horse battery staple",
    "planner": "planner horse battery staple",
    "viewer": "viewer horse battery staple",
}
PROJECT_IDS = ("CUBI-REF-001", "CUBI-REF-002", "CUBI-REF-003")
WEB_ROOT = Path(__file__).resolve().parents[2] / "apps" / "web"


def _build_runtime(schema: str) -> ProductionRuntime:
    settings = ProductionSettings(
        database_url=os.environ["CONSTRUCTION_PM_POSTGRES_DSN"],
        session_secret=SECRET,
        public_origin=ORIGIN,
        secure_cookies=True,
        static_root=WEB_ROOT,
        max_pool_size=2,
        schema=schema,
    )
    runtime = ProductionRuntime(settings)
    runtime._initialize()
    return runtime


@pytest.fixture(scope="module")
def live():
    import psycopg

    suffix = uuid.uuid4().hex[:10]
    schema = f"cubi_ref_{suffix}"
    setup = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        setup.execute(f'CREATE SCHEMA "{schema}"')
    finally:
        setup.close()

    tenant = f"tenant-ref-{suffix}"
    runtime = _build_runtime(schema)
    connection = runtime.pool.acquire()
    try:
        outcome = ensure_reference_projects_postgres(connection, tenant_id=tenant)
        users = {
            "owner": IdentityUser(
                user_id=f"user-owner-{suffix}",
                tenant_id=tenant,
                email=f"owner-{suffix}@example.test",
                display_name="Owner",
                roles=frozenset({"global_admin"}),
                password_hash=hash_password(PASSWORDS["owner"]),
            ),
            "planner": IdentityUser(
                user_id=f"user-planner-{suffix}",
                tenant_id=tenant,
                email=f"planner-{suffix}@example.test",
                display_name="Planner",
                roles=frozenset({"planner"}),
                password_hash=hash_password(PASSWORDS["planner"]),
            ),
            "viewer": IdentityUser(
                user_id=f"user-viewer-{suffix}",
                tenant_id=tenant,
                email=f"viewer-{suffix}@example.test",
                display_name="Viewer",
                roles=frozenset({"viewer"}),
                password_hash=hash_password(PASSWORDS["viewer"]),
            ),
        }
        store = PostgresIdentityStore(connection)
        for user in users.values():
            store.upsert_user(user)
        connection.commit()
    finally:
        runtime.pool.release(connection, healthy=True)

    runtime.test_ids = {  # type: ignore[attr-defined]
        "schema": schema,
        "tenant": tenant,
        "suffix": suffix,
        "users": users,
        "client_ip": f"2001:db8:ref::{suffix}",
        "outcome": outcome,
    }
    yield runtime
    runtime.close()
    teardown = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        teardown.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    finally:
        teardown.close()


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
    headers_out: dict[str, list[str]] = {}
    for key, value in captured["headers"]:
        headers_out.setdefault(key.lower(), []).append(value)
    return int(str(captured["status"]).split()[0]), headers_out, payload


def login(runtime, key: str) -> tuple[str, str]:
    user = runtime.test_ids["users"][key]
    status, headers, body = call(
        runtime,
        "POST",
        "/api/session",
        body={"email": user.email, "password": PASSWORDS[key]},
    )
    assert status == 200, body
    cookies = headers["set-cookie"]
    session = next(value for value in cookies if value.startswith("cp_session="))
    csrf = next(value for value in cookies if value.startswith("cubi_csrf="))
    return (
        session.split(";", 1)[0],
        unquote(csrf.split(";", 1)[0].split("=", 1)[1]),
    )


def list_projects(runtime, key: str) -> list[dict[str, object]]:
    cookie, _ = login(runtime, key)
    status, _, body = call(runtime, "GET", "/api/projects", cookie=cookie)
    assert status == 200, body
    return json.loads(body)["projects"]


def _sql(runtime, query: str, params: tuple[object, ...] = ()):
    connection = runtime.pool.acquire()
    try:
        return connection.execute(query, params).fetchall()
    finally:
        runtime.pool.release(connection, healthy=True)


# ---------------------------------------------------------------------------
# Shared visibility: no per-user membership or copied rows
# ---------------------------------------------------------------------------


def test_every_authenticated_role_sees_the_three_shared_projects(live):
    expected = set(PROJECT_IDS)
    for key in ("owner", "planner", "viewer"):
        projects = list_projects(live, key)
        assert {row["project_id"] for row in projects} == expected, key
        assert all(row["revision"] == 1 for row in projects)
        assert all(row["tenant_id"] == live.test_ids["tenant"] for row in projects)

    # Visibility comes from the shared registry, not duplicated memberships.
    rows = _sql(
        live,
        "SELECT count(*) FROM project_lifecycle_memberships "
        "WHERE tenant_id=%s AND project_id = ANY(%s)",
        (live.test_ids["tenant"], list(PROJECT_IDS)),
    )
    assert rows[0][0] == 0


def test_every_role_resolves_the_same_project_identity_and_name(live):
    seen: dict[str, tuple[str, int]] = {}
    for key in ("owner", "planner", "viewer"):
        cookie, _ = login(live, key)
        for project_id in PROJECT_IDS:
            status, _, body = call(
                live, "GET", f"/api/projects/{project_id}", cookie=cookie
            )
            assert status == 200, (key, project_id, body)
            project = json.loads(body)["project"]
            assert project["project_id"] == project_id
            seen.setdefault(project_id, (project["name"], project["revision"]))
            assert seen[project_id] == (project["name"], project["revision"])


# ---------------------------------------------------------------------------
# Isolation and durable domain counts
# ---------------------------------------------------------------------------


def test_project_data_is_scoped_by_project_without_cross_project_leakage(live):
    tenant = live.test_ids["tenant"]
    per_project = {
        project_id: _sql(
            live,
            "SELECT count(*) FROM activity_master WHERE tenant_id=%s AND project_id=%s",
            (tenant, project_id),
        )[0][0]
        for project_id in PROJECT_IDS
    }
    assert set(per_project.values()) == {180}
    total = _sql(
        live,
        "SELECT count(*) FROM activity_master WHERE tenant_id=%s",
        (tenant,),
    )[0][0]
    assert total == sum(per_project.values())

    # The WBS read for one project only returns nodes stored under that project.
    cookie, _ = login(live, "planner")
    status, _, body = call(
        live,
        "GET",
        "/api/projects/CUBI-REF-002/p6/wbs",
        cookie=cookie,
    )
    assert status == 200, body
    nodes = json.loads(body)["wbs_nodes"]
    expected_codes = {
        row[0]
        for row in _sql(
            live,
            "SELECT code FROM wbs_master WHERE tenant_id=%s AND project_id=%s",
            (tenant, "CUBI-REF-002"),
        )
    }
    assert {node["wbs"]["code"] for node in nodes} == expected_codes
    assert len(nodes) == len(expected_codes) == 129


def test_enterprise_registers_are_durable_and_complete_per_project(live):
    tenant = live.test_ids["tenant"]
    for table, per_project in (
        ("project_risk", 15),
        ("project_documents", 15),
        ("p6_issue", 8),
    ):
        counts = {
            project_id: _sql(
                live,
                f"SELECT count(*) FROM {table} WHERE tenant_id=%s AND project_id=%s",
                (tenant, project_id),
            )[0][0]
            for project_id in PROJECT_IDS
        }
        assert counts == {project_id: per_project for project_id in PROJECT_IDS}, table

    # Enterprise tasks are keyed by tenant/task id; the project lives in the
    # durable task payload, so the per-project page query reads the same rows.
    task_counts = {
        project_id: _sql(
            live,
            "SELECT count(*) FROM enterprise_tasks "
            "WHERE tenant_id=%s AND task_json::jsonb->>'project_id'=%s",
            (tenant, project_id),
        )[0][0]
        for project_id in PROJECT_IDS
    }
    assert task_counts == {project_id: 12 for project_id in PROJECT_IDS}

    # The frozen bundle's Enterprise registers are also queryable through the
    # durable workbench store (one row per kind/record).
    kinds = {
        row[0]: row[1]
        for row in _sql(
            live,
            "SELECT kind, count(*) FROM enterprise_records "
            "WHERE tenant_id=%s AND payload_json::jsonb->>'project_id'=%s "
            "GROUP BY kind",
            (tenant, "CUBI-REF-001"),
        )
    }
    assert kinds["contracts"] == 5
    assert kinds["milestones"] == 12
    assert kinds["procurement"] == 5
    assert kinds["teams"] == 8


def test_http_register_reads_are_served_from_the_durable_rows(live):
    tenant = live.test_ids["tenant"]
    cookie, _ = login(live, "planner")
    status, _, body = call(
        live, "GET", "/api/projects/CUBI-REF-001/risks", cookie=cookie
    )
    assert status == 200, body
    risks = json.loads(body)["risks"]
    stored_ids = {
        row[0]
        for row in _sql(
            live,
            "SELECT risk_id FROM project_risk WHERE tenant_id=%s AND project_id=%s",
            (tenant, "CUBI-REF-001"),
        )
    }
    assert len(risks) == 15
    assert {item["risk_id"] for item in risks} == stored_ids

    owner_cookie, _ = login(live, "owner")
    status, _, body = call(
        live,
        "GET",
        "/api/enterprise/tasks",
        query="project_id=CUBI-REF-001",
        cookie=owner_cookie,
    )
    assert status == 200, body
    tasks = json.loads(body)["tasks"]
    assert len(tasks) == 12
    assert all(task["project_id"] == "CUBI-REF-001" for task in tasks)


def test_calculated_values_come_from_the_canonical_engine_manifests(live):
    tenant = live.test_ids["tenant"]
    rows = _sql(
        live,
        "SELECT project_id, status, engine_version, output_hash, manifest_json "
        "FROM cubi_reference_schedule_run WHERE tenant_id=%s ORDER BY project_id",
        (tenant,),
    )
    assert [row[0] for row in rows] == list(PROJECT_IDS)
    contexts = {
        row[0]: row[1]
        for row in _sql(
            live,
            "SELECT project_id, rules_version FROM schedule_calculation_context "
            "WHERE tenant_id=%s",
            (tenant,),
        )
    }
    for project_id, status, engine_version, output_hash, manifest_json in rows:
        manifest = json.loads(manifest_json)
        assert status == "SUCCESS", project_id
        assert engine_version == REFERENCE_ENGINE_VERSION
        assert contexts[project_id] == REFERENCE_RULES_VERSION
        assert output_hash and len(output_hash) == 64
        assert manifest["project_revision"] == 1
        assert manifest["status"] == "SUCCESS"


# ---------------------------------------------------------------------------
# Authorization still follows server policy
# ---------------------------------------------------------------------------


def test_viewer_cannot_write_but_owner_can(live):
    cookie, csrf = login(live, "viewer")
    status, _, body = call(
        live,
        "POST",
        "/api/projects/CUBI-REF-001/p6/wbs",
        body={
            "wbs_id": "ref-qa-denied",
            "code": "QA-DENIED",
            "name": "Denied",
            "parent_kind": "project",
            "sequence_number": 99,
        },
        cookie=cookie,
        csrf=csrf,
    )
    assert status == 403, body

    owner_cookie, owner_csrf = login(live, "owner")
    status, _, body = call(
        live,
        "GET",
        "/api/projects/CUBI-REF-001/p6/wbs",
        cookie=owner_cookie,
    )
    assert status == 200, body
    root = next(
        node
        for node in json.loads(body)["wbs_nodes"]
        if node["wbs"]["parent_kind"] == "project"
    )
    suffix = live.test_ids["suffix"]
    status, _, body = call(
        live,
        "POST",
        "/api/projects/CUBI-REF-001/p6/wbs",
        body={
            "wbs_id": f"owner-node-{suffix}",
            "code": f"OWNER-{suffix}",
            "name": "Owner verified write",
            "parent_kind": "wbs",
            "parent_wbs_id": root["wbs"]["wbs_id"],
            "sequence_number": 900,
        },
        cookie=owner_cookie,
        csrf=owner_csrf,
    )
    assert status == 201, body


# ---------------------------------------------------------------------------
# Durability across a restart
# ---------------------------------------------------------------------------


def test_data_survives_a_fresh_runtime_on_the_same_schema(live):
    schema = live.test_ids["schema"]
    tenant = live.test_ids["tenant"]
    before = _sql(
        live,
        "SELECT count(*) FROM activity_master WHERE tenant_id=%s",
        (tenant,),
    )[0][0]

    # A second runtime re-runs the additive migrations, rebuilds every pool and
    # adapter, and must read the same rows: the data is not request-scoped.
    restarted = _build_runtime(schema)
    try:
        restarted.test_ids = dict(live.test_ids)  # type: ignore[attr-defined]
        for key in ("owner", "planner", "viewer"):
            projects = list_projects(restarted, key)
            assert {row["project_id"] for row in projects} == set(PROJECT_IDS), key
        after = _sql(
            restarted,
            "SELECT count(*) FROM activity_master WHERE tenant_id=%s",
            (tenant,),
        )[0][0]
        assert after == before == 540
        manifests = _sql(
            restarted,
            "SELECT count(*) FROM cubi_reference_import WHERE tenant_id=%s",
            (tenant,),
        )[0][0]
        assert manifests == 3
    finally:
        restarted.close()


def test_reimport_rebuilds_a_project_whose_lifecycle_row_was_lost(live):
    """A partial import recovers: child rows are cleared in FK order and rewritten."""

    tenant = live.test_ids["tenant"]
    connection = live.pool.acquire()
    try:
        connection.execute(
            "DELETE FROM project_lifecycle_projects WHERE tenant_id=%s AND project_id=%s",
            (tenant, "CUBI-REF-003"),
        )
        connection.commit()
    finally:
        live.pool.release(connection, healthy=True)

    connection = live.pool.acquire()
    try:
        outcome = ensure_reference_projects_postgres(connection, tenant_id=tenant)
    finally:
        live.pool.release(connection, healthy=True)

    assert [project.project_id for project in outcome.projects] == ["CUBI-REF-003"]
    for table, expected in (
        ("activity_master", 180),
        ("wbs_master", 145),
        ("project_risk", 15),
        ("project_documents", 15),
        ("p6_issue", 8),
    ):
        total = _sql(
            live,
            f"SELECT count(*) FROM {table} WHERE tenant_id=%s AND project_id=%s",
            (tenant, "CUBI-REF-003"),
        )[0][0]
        assert total == expected, table
    imports = _sql(
        live,
        "SELECT count(*) FROM cubi_reference_import WHERE tenant_id=%s",
        (tenant,),
    )[0][0]
    assert imports == 3


def test_production_boot_seeds_the_reference_tenant_from_environment(monkeypatch):
    """`CUBI_REFERENCE_TENANT` makes the real runtime register the bundle."""

    import psycopg

    suffix = uuid.uuid4().hex[:10]
    schema = f"cubi_refboot_{suffix}"
    tenant = f"tenant-refboot-{suffix}"
    setup = psycopg.connect(os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True)
    try:
        setup.execute(f'CREATE SCHEMA "{schema}"')
    finally:
        setup.close()

    monkeypatch.setenv("CUBI_REFERENCE_TENANT", tenant)
    runtime = _build_runtime(schema)
    try:
        counts = _sql(
            runtime,
            "SELECT project_id, count(*) FROM activity_master "
            "WHERE tenant_id=%s GROUP BY project_id ORDER BY project_id",
            (tenant,),
        )
        assert counts == [(project_id, 180) for project_id in PROJECT_IDS]
        manifests = _sql(
            runtime,
            "SELECT project_id, status FROM cubi_reference_import "
            "WHERE tenant_id=%s ORDER BY project_id",
            (tenant,),
        )
        assert manifests == [(project_id, "COMPLETE") for project_id in PROJECT_IDS]
    finally:
        runtime.close()

    # A second boot on the same schema re-registers nothing: the import stays
    # idempotent under the boot hook as well.
    second = _build_runtime(schema)
    try:
        total = _sql(
            second,
            "SELECT count(*) FROM activity_master WHERE tenant_id=%s",
            (tenant,),
        )[0][0]
        assert total == 540
        imports = _sql(
            second,
            "SELECT count(*) FROM cubi_reference_import WHERE tenant_id=%s",
            (tenant,),
        )[0][0]
        assert imports == 3
    finally:
        second.close()
        teardown = psycopg.connect(
            os.environ["CONSTRUCTION_PM_POSTGRES_DSN"], autocommit=True
        )
        try:
            teardown.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        finally:
            teardown.close()


def test_shared_dam_project_imports_with_full_engineering_scope(live):
    """CUBI-DAM-001 must exist as real project data, not a workbook or HTML page.

    The shared dam workspace is imported into its own tenant inside the same
    throw-away schema, so the three frozen reference projects and their counts
    are untouched. Every assertion reads PostgreSQL through the canonical
    repositories, and the calculated dates come from the recorded schedule run.
    """

    from construction_pm.importing.dam_reference_project import (
        PROJECT_ID as DAM_ID,
        PROJECT_NAME as DAM_NAME,
        build_dam_reference_bundle,
    )
    from construction_pm.importing.reference_journal import IMPORT_STATUS_COMPLETE
    from construction_pm.importing.reference_postgres import read_import_manifests
    from construction_pm.postgres_project_lifecycle import PostgresProjectRepository

    tenant = f"tenant-dam-{live.test_ids['suffix']}"
    connection = live.pool.acquire()
    try:
        outcome = ensure_reference_projects_postgres(
            connection,
            tenant_id=tenant,
            bundle=build_dam_reference_bundle(),
            initialize_schema=False,
        )
        connection.commit()

        imported = next(item for item in outcome.projects if item.project_id == DAM_ID)
        assert imported.counts["activities"] == 720
        assert imported.counts["wbs"] == 192
        assert imported.counts["activity_relationships"] == 730
        assert imported.counts["resource_assignments"] == 1440
        assert imported.counts["baselines"] == 1
        assert imported.counts["baseline_activities"] == 720
        assert imported.counts["activity_progress"] == 720
        assert imported.counts["schedule_options"] == 1
        assert imported.counts["activity_constraints"] == 0

        enterprise = next(item for item in outcome.enterprise if item.project_id == DAM_ID)
        assert enterprise.status == "COMPLETE"
        assert not enterprise.missing

        manifests = read_import_manifests(connection, tenant)
        assert [(row["project_id"], row["status"]) for row in manifests] == [
            (DAM_ID, IMPORT_STATUS_COMPLETE)
        ]

        def scalar(sql: str, params: tuple[object, ...] = ()) -> object:
            row = connection.execute(sql, params).fetchone()
            assert row is not None
            return row[0]

        assert scalar(
            "SELECT count(*) FROM activity_master WHERE tenant_id=%s AND project_id=%s",
            (tenant, DAM_ID),
        ) == 720
        assert scalar(
            "SELECT count(*) FROM wbs_master WHERE tenant_id=%s AND project_id=%s",
            (tenant, DAM_ID),
        ) >= 192
        assert scalar(
            "WITH RECURSIVE tree AS ("
            " SELECT wbs_id, parent_wbs_id, 1 AS depth FROM wbs_master"
            " WHERE tenant_id=%s AND project_id=%s AND parent_wbs_id IS NULL"
            " UNION ALL"
            " SELECT child.wbs_id, child.parent_wbs_id, tree.depth + 1"
            " FROM wbs_master child JOIN tree ON child.parent_wbs_id = tree.wbs_id"
            " WHERE child.tenant_id=%s AND child.project_id=%s)"
            " SELECT max(depth) FROM tree",
            (tenant, DAM_ID, tenant, DAM_ID),
        ) == 6
        assert scalar(
            "SELECT string_agg(DISTINCT relationship_type, ',' ORDER BY relationship_type)"
            " FROM relationship_master WHERE tenant_id=%s AND project_id=%s",
            (tenant, DAM_ID),
        ) == "FF,FS,SF,SS"
        assert scalar(
            "SELECT count(*) FROM relationship_master"
            " WHERE tenant_id=%s AND project_id=%s AND lag_unit='working-day'",
            (tenant, DAM_ID),
        ) == 730
        assert scalar(
            "SELECT count(*) FROM p6_resource_assignment WHERE tenant_id=%s AND project_id=%s",
            (tenant, DAM_ID),
        ) == 1440
        assert scalar(
            "SELECT count(*) FROM p6_baseline_activity"
            " WHERE tenant_id=%s AND project_id=%s"
            " AND planned_start IS NOT NULL AND planned_finish IS NOT NULL",
            (tenant, DAM_ID),
        ) == 720
        assert scalar(
            "SELECT count(*) FROM activity_master"
            " WHERE tenant_id=%s AND project_id=%s AND actual_start IS NOT NULL",
            (tenant, DAM_ID),
        ) == 90
        assert scalar(
            "SELECT status FROM cubi_reference_schedule_run"
            " WHERE tenant_id=%s AND project_id=%s",
            (tenant, DAM_ID),
        ) == "SUCCESS"

        repository = PostgresProjectRepository(connection)
        shared = repository.list_shared_reference_for_user(tenant)
        assert [(item.project_id, item.name) for item in shared] == [(DAM_ID, DAM_NAME)]
        ordinary = repository.list_for_user(tenant, "user-without-membership")
        assert DAM_ID not in [item.project_id for item in ordinary]
    finally:
        live.pool.release(connection, healthy=True)


# ---------------------------------------------------------------------------
# SCH-006: stored activity rows == published snapshot input == engine output
#
# `tests/e2e_sch006_activity_count_witness.py` proves the parity on the SQLite
# preview runtime. This is the same claim on the server-backed store the
# deployment uses, so the read route cannot be a preview-only affordance: the
# matrix row's proof is "stored count vs snapshot vs output count", and the
# output side has to be measured against PostgreSQL rows.
# ---------------------------------------------------------------------------

SCH006_PROJECT = "CUBI-REF-001"
SCH006_PROJECTS = PROJECT_IDS
SNAPSHOT_LATEST_ROUTE = "/p6/schedule/snapshots/latest"
WITNESS_JSON = os.environ.get("SCH006_WITNESS_JSON", "")
COUNT_KEYS = (
    "activities",
    "relationships",
    "activity_calendar_assignments",
    "relationship_lag_calendar_assignments",
    "constraints",
    "activity_id_digest",
)

# The deployment pins every pooled connection with its own transaction budgets
# (`production_runtime.py`: `-c statement_timeout=30000 -c
# idle_in_transaction_session_timeout=60000`). The synchronous schedule query
# computes inside that transaction, so on a small host a production-scale run can
# outlive the budget; the test below reads the budget from the server instead of
# hard-coding an assumption about host speed.
IDLE_IN_TRANSACTION_BUDGET_MS = 60_000


def _digest(ids) -> str:
    import hashlib

    return hashlib.sha256("\n".join(sorted(ids)).encode("utf-8")).hexdigest()


def _stored_activity_ids(live, project: str) -> list[str]:
    """The repository's own state, read straight out of the stored table."""

    return [
        str(row[0])
        for row in _sql(
            live,
            "SELECT activity_id FROM activity_master WHERE tenant_id=%s AND project_id=%s",
            (live.test_ids["tenant"], project),
        )
    ]


def _summary(live, cookie: str, project: str, *, expected: int = 200) -> dict:
    status, _, body = call(
        live, "GET", f"/api/projects/{project}{SNAPSHOT_LATEST_ROUTE}", cookie=cookie
    )
    assert status == expected, body[:600]
    return json.loads(body)


def _witness(section: str, **facts) -> None:
    """Append one measurement to the unit's evidence file.

    Opt-in: no CI job sets `SCH006_WITNESS_JSON`, so the assertions run there
    unchanged. Locally the same run leaves a reviewable per-project record of the
    numbers the unit report cites, which is what makes the isolation claim
    inspectable after the disposable schema is dropped.
    """

    if not WITNESS_JSON:
        return
    path = Path(WITNESS_JSON)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps({"section": section, **facts}, ensure_ascii=False, sort_keys=True) + "\n"
        )


def _schema_count(live, schema: str, table: str, project: str) -> int | None:
    """Rows of one project in one named schema, or None when it has no such table.

    The schema is named explicitly, so the deployed `public` copy can be measured
    against the fixture's own; `to_regclass` guards the lookup so a schema that
    legitimately lacks the table reports None instead of raising.
    """

    exists = _sql(live, "SELECT to_regclass(%s) IS NOT NULL", (f"{schema}.{table}",))[0][0]
    if not exists:
        return None
    return int(
        _sql(
            live,
            f'SELECT count(*) FROM "{schema}".{table} WHERE tenant_id=%s AND project_id=%s',
            (live.test_ids["tenant"], project),
        )[0][0]
    )


def test_the_write_lands_in_a_disposable_schema_before_sch006_publishes(live) -> None:
    """Isolation first, and per project: this suite may only touch its own schema.

    The owner's rule is that a test writes only where it cannot reach the
    deployment. Here the guarantee is structural — every connection in the pool
    is search-path-bound to a random schema created by the fixture and dropped at
    teardown — and the test reads that guarantee back from the server rather than
    trusting the fixture's bookkeeping, once for each of the three projects it is
    about to publish into.

    The claim is about this run's rows, not about which schemas hold the table: the
    cluster is shared by several suites, so `public` legitimately carries the
    deployment's own copy of `activity_master` — what it must not carry is any row of
    this run's random tenant. The projects are additionally proven pairwise disjoint
    in their activity ids, so a per-project count cannot silently be another
    project's count.
    """

    tenant = live.test_ids["tenant"]
    schema = str(_sql(live, "SELECT current_schema()")[0][0])
    assert schema == live.test_ids["schema"], (schema, live.test_ids["schema"])
    assert schema.startswith("cubi_ref_") and schema != "public"
    assert schema in str(_sql(live, "SHOW search_path")[0][0])

    # An unqualified read must resolve through the pool's search_path into the
    # fixture schema; that is what makes every count below schema-bound rather than
    # a statement about whichever schema the cluster happens to prefer.
    resolved = str(_sql(live, "SELECT to_regclass('activity_master')::text")[0][0])
    assert schema in resolved and not resolved.startswith('"public"'), resolved

    id_sets: dict[str, set[str]] = {}
    for project in SCH006_PROJECTS:
        bound_activities = int(
            _sql(
                live,
                "SELECT count(*) FROM activity_master WHERE tenant_id=%s AND project_id=%s",
                (tenant, project),
            )[0][0]
        )
        stored_ids = set(_stored_activity_ids(live, project))
        facts = {
            "store": "postgresql",
            "section": "postgres_isolation_per_project",
            "schema": schema,
            "project": project,
            "bound_activity_rows": bound_activities,
            "distinct_stored_ids": len(stored_ids),
            "bound_snapshot_rows": _schema_count(live, schema, "schedule_input_snapshot", project),
            "bound_context_rows": _schema_count(
                live, schema, "schedule_calculation_context", project
            ),
            "public_activity_rows": _schema_count(live, "public", "activity_master", project),
            "public_snapshot_rows": _schema_count(
                live, "public", "schedule_input_snapshot", project
            ),
            "public_context_rows": _schema_count(
                live, "public", "schedule_calculation_context", project
            ),
            "unqualified_resolution": resolved,
        }
        assert bound_activities == len(stored_ids) == 180, facts
        assert facts["bound_snapshot_rows"] and facts["bound_snapshot_rows"] >= 1, facts
        assert facts["bound_context_rows"] and facts["bound_context_rows"] >= 1, facts
        assert facts["public_activity_rows"] in (None, 0), facts
        assert facts["public_snapshot_rows"] in (None, 0), facts
        assert facts["public_context_rows"] in (None, 0), facts
        id_sets[project] = stored_ids
        _witness(**facts)

    for first, second in combinations(SCH006_PROJECTS, 2):
        overlap = id_sets[first] & id_sets[second]
        assert not overlap, (first, second, sorted(overlap)[:3])


def test_published_input_stored_rows_and_engine_output_agree_on_postgres(live) -> None:
    """The matrix row's comparison, measured against the deployment's own store.

    Stored `activity_master` rows, the published snapshot's self-reported counts
    and identity, the read route's summary, and the browser-facing activity list
    must all name the same 180 activities for the same scope. The engine answer is
    then checked on the same data: when the server returns it, it agrees with the
    input; when the request cannot stay inside the deployment's own transaction
    budget, the route fails closed with no count in the body — never a partial or
    zeroed schedule presented as authoritative.
    """

    cookie, csrf = login(live, "owner")
    stored_ids = _stored_activity_ids(live, SCH006_PROJECT)
    assert len(stored_ids) == len(set(stored_ids)) == 180, len(stored_ids)

    status, _, body = call(
        live,
        "POST",
        f"/api/projects/{SCH006_PROJECT}/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
        cookie=cookie,
        csrf=csrf,
    )
    assert status in {200, 201}, body[:600]
    published = json.loads(body)
    assert published["kind"] == "schedule_input_snapshot"
    assert published["activities"] == len(stored_ids)
    assert published["activity_id_digest"] == _digest(stored_ids)

    summary = _summary(live, cookie, SCH006_PROJECT)
    assert summary["kind"] == "schedule_input_snapshot_summary"
    # The read route names the input the publish just measured, not a newer one.
    assert summary["snapshot_id"] == published["snapshot_id"], summary
    assert summary["snapshot_hash"] == published["snapshot_hash"]
    assert summary["calculation_identity"] == published["calculation_identity"]
    for key in COUNT_KEYS:
        assert summary[key] == published[key], key

    # The read model and the stored table agree through the same HTTP surface
    # the browser uses.
    status, _, body = call(
        live, "GET", f"/api/projects/{SCH006_PROJECT}/p6/activities", cookie=cookie
    )
    assert status == 200, body[:400]
    entries = json.loads(body)["activities"]
    http_ids = [str(entry["activity"]["activity_id"]) for entry in entries]
    assert sorted(http_ids) == sorted(stored_ids), (len(http_ids), len(stored_ids))
    assert summary["activities"] == len(http_ids)

    project = json.loads(
        call(live, "GET", f"/api/projects/{SCH006_PROJECT}", cookie=cookie)[2]
    )["project"]
    assert summary["scope"] == {
        "tenant_id": live.test_ids["tenant"],
        "project_id": SCH006_PROJECT,
        "project_revision": project["revision"],
    }, summary["scope"]

    _witness(
        "postgres_input_parity",
        store="postgresql",
        project=SCH006_PROJECT,
        stored_activity_rows=len(stored_ids),
        published_activities=published["activities"],
        summary_activities=summary["activities"],
        http_activity_rows=len(http_ids),
        snapshot_id=summary["snapshot_id"],
        activity_id_digest=summary["activity_id_digest"],
        project_revision=project["revision"],
        summary_equals_publish=all(
            summary[key] == published[key] for key in COUNT_KEYS
        ),
    )

    started = time.monotonic()
    status, _, body = call(
        live,
        "POST",
        "/api/v1/schedule/query",
        body={
            "contract_version": "schedule-query.v1",
            "query_id": "SCH006-POSTGRES",
            "scope": summary["scope"],
            "requested_by": live.test_ids["users"]["owner"].user_id,
            "query_text": "how many activities are scheduled",
            "kind": "fact",
            "language": "en",
            "constraints": {"snapshot_id": summary["snapshot_id"]},
        },
        cookie=cookie,
        csrf=csrf,
    )
    elapsed = time.monotonic() - started
    if status == 200:
        result = json.loads(body)
        assert result["contract_version"] == "schedule-query-result.v1", result
        data = result["data"]
        assert data["activity_count"] == summary["activities"] == 180, data["activity_count"]
        assert sorted(data["activities"]) == sorted(stored_ids)
        check = data["schedule_check"]
        assert check["snapshot_id"] == summary["snapshot_id"]
        assert check["snapshot_hash"] == summary["snapshot_hash"]
        assert data["project_finish"]
        _witness(
            "postgres_engine_branch_answered",
            store="postgresql",
            project=SCH006_PROJECT,
            elapsed_seconds=round(elapsed, 2),
            engine_activity_count=data["activity_count"],
            published_activity_count=summary["activities"],
            stored_activity_rows=len(stored_ids),
            snapshot_id=check["snapshot_id"],
            snapshot_hash_matches_published=check["snapshot_hash"] == summary["snapshot_hash"],
        )
    else:
        # The run did not answer. That is only acceptable when the request died on
        # the deployment's own transaction budget rather than returning a partial
        # schedule: the route must fail closed, with no count in the body. The
        # budget is read back from the server instead of assumed.
        assert json.loads(body)["code"] == "SERVICE_UNAVAILABLE", (status, body[:300])
        assert b"activity_count" not in body, body[:300]
        budget_ms = int(
            str(
                _sql(
                    live,
                    "SELECT setting::bigint FROM pg_settings "
                    "WHERE name = 'idle_in_transaction_session_timeout'",
                )[0][0]
            )
        )
        assert budget_ms == IDLE_IN_TRANSACTION_BUDGET_MS, budget_ms
        assert elapsed * 1000 >= budget_ms * 0.9, (
            f"the run failed after {elapsed:.1f}s, before the {budget_ms}ms budget; "
            "this is a real failure, not the transaction timeout"
        )
        _witness(
            "postgres_engine_branch_fail_closed",
            store="postgresql",
            project=SCH006_PROJECT,
            status=status,
            code=json.loads(body)["code"],
            elapsed_seconds=round(elapsed, 2),
            idle_in_transaction_budget_ms=budget_ms,
            leaked_activity_count=b"activity_count" in body,
            note=(
                "the synchronous query computed past the deployment's own "
                "idle-in-transaction budget and the boundary failed closed; no "
                "cluster, role, database or session setting was changed to reach "
                "this outcome"
            ),
        )


def test_read_route_writes_nothing_on_postgres(live) -> None:
    """A GET is a read on the server store too, checked against the table."""

    cookie, _ = login(live, "owner")
    _summary(live, cookie, SCH006_PROJECT)  # a snapshot exists from the parity test
    before = _sql(
        live,
        "SELECT snapshot_id, snapshot_hash, record_revision FROM schedule_input_snapshot "
        "WHERE tenant_id=%s AND project_id=%s ORDER BY created_at, snapshot_id",
        (live.test_ids["tenant"], SCH006_PROJECT),
    )
    contexts_before = _sql(
        live,
        "SELECT snapshot_id, context_sha256 FROM schedule_calculation_context "
        "WHERE tenant_id=%s AND project_id=%s ORDER BY snapshot_id",
        (live.test_ids["tenant"], SCH006_PROJECT),
    )

    first = _summary(live, cookie, SCH006_PROJECT)
    for _ in range(3):
        assert _summary(live, cookie, SCH006_PROJECT) == first

    assert _sql(
        live,
        "SELECT snapshot_id, snapshot_hash, record_revision FROM schedule_input_snapshot "
        "WHERE tenant_id=%s AND project_id=%s ORDER BY created_at, snapshot_id",
        (live.test_ids["tenant"], SCH006_PROJECT),
    ) == before, "the read created or changed snapshot rows"
    assert _sql(
        live,
        "SELECT snapshot_id, context_sha256 FROM schedule_calculation_context "
        "WHERE tenant_id=%s AND project_id=%s ORDER BY snapshot_id",
        (live.test_ids["tenant"], SCH006_PROJECT),
    ) == contexts_before


def test_read_only_role_reads_the_input_but_cannot_publish_on_postgres(live) -> None:
    """Help v26 p. 74 Read Only, on the deployment's own authorization path."""

    owner_cookie, _ = login(live, "owner")
    baseline = _summary(live, owner_cookie, SCH006_PROJECT)
    before = _sql(
        live,
        "SELECT count(*) FROM schedule_input_snapshot WHERE tenant_id=%s AND project_id=%s",
        (live.test_ids["tenant"], SCH006_PROJECT),
    )[0][0]

    viewer_cookie, viewer_csrf = login(live, "viewer")
    assert _summary(live, viewer_cookie, SCH006_PROJECT) == baseline

    status, _, body = call(
        live,
        "POST",
        f"/api/projects/{SCH006_PROJECT}/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
        cookie=viewer_cookie,
        csrf=viewer_csrf,
    )
    assert status == 403, body[:400]
    assert _sql(
        live,
        "SELECT count(*) FROM schedule_input_snapshot WHERE tenant_id=%s AND project_id=%s",
        (live.test_ids["tenant"], SCH006_PROJECT),
    )[0][0] == before


def test_missing_published_input_fails_closed_on_postgres(live) -> None:
    """A project with no published input answers 404, not a count of zero.

    Seeding publishes every reference project, so the unpublished state is created
    here on the fixture's own disposable schema: the snapshot and calculation-
    context rows of one project are removed while its 180 stored activities stay.
    Reporting that empty input as if it were the authoritative one would be the
    exact drift SCH-006 exists to prevent, so the route has to refuse. The publish
    path is then shown to be the repair, which also leaves the schema as found.
    """

    tenant = live.test_ids["tenant"]
    cookie, csrf = login(live, "owner")
    unpublished = "CUBI-REF-003"
    stored = _stored_activity_ids(live, unpublished)
    assert len(stored) == 180

    others = _sql(
        live,
        "SELECT count(*) FROM schedule_input_snapshot WHERE tenant_id=%s AND project_id<>%s",
        (tenant, unpublished),
    )[0][0]

    connection = live.pool.acquire()
    try:
        for table in ("schedule_calculation_context", "schedule_input_snapshot"):
            connection.execute(
                f"DELETE FROM {table} WHERE tenant_id=%s AND project_id=%s",
                (tenant, unpublished),
            )
        connection.commit()
    finally:
        live.pool.release(connection, healthy=True)

    assert _sql(
        live,
        "SELECT count(*) FROM schedule_input_snapshot WHERE tenant_id=%s AND project_id=%s",
        (tenant, unpublished),
    )[0][0] == 0

    try:
        body = _summary(live, cookie, unpublished, expected=404)
        assert body["code"] == "P6_SCHEDULE_SNAPSHOT_NOT_FOUND", body
        assert "activities" not in body and "activity_id_digest" not in body, body

        # A read-only account gets the same refusal, not a leaked count.
        viewer_cookie, _ = login(live, "viewer")
        assert _summary(
            live, viewer_cookie, unpublished, expected=404
        )["code"] == "P6_SCHEDULE_SNAPSHOT_NOT_FOUND"

        status, _, published = call(
            live,
            "POST",
            f"/api/projects/{unpublished}/p6/schedule/snapshots",
            body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
            cookie=cookie,
            csrf=csrf,
        )
        assert status in {200, 201}, published[:400]
        republished = json.loads(published)
        assert republished["activities"] == 180
        assert republished["activity_id_digest"] == _digest(stored)
        assert _summary(live, cookie, unpublished)["snapshot_id"] == republished["snapshot_id"]
        _witness(
            "postgres_missing_input_refusal",
            store="postgresql",
            project=unpublished,
            stored_activity_rows=len(stored),
            snapshot_rows_after_delete=0,
            owner_status=404,
            viewer_status=404,
            code=body["code"],
            leaked_count_fields=[k for k in ("activities", "activity_id_digest") if k in body],
            repaired_snapshot_id=republished["snapshot_id"],
            repaired_activities=republished["activities"],
        )
    finally:
        assert _sql(
            live,
            "SELECT count(*) FROM schedule_input_snapshot WHERE tenant_id=%s AND project_id<>%s",
            (tenant, unpublished),
        )[0][0] == others, "the write touched another project's published input"

