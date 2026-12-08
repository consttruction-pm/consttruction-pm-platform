"""Report groups and batches: durable outline/registry contracts (CB-07).

Tools > Reports > Report Groups organizes register reports into a named
outline (unlimited levels); Batch Reports runs an ordered list of register
reports as a unit. Both are Engineering Help features backed by a stored
contract with authorization, CAS and append-only audit.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    Permission,
    RoleBasedAuthorizationPolicy,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.report_organizations import (
    ReportBatch,
    ReportGroup,
    ReportOrganizationAuthorizationError,
    ReportOrganizationError,
    ReportOrganizationRevisionConflict,
    ReportOrganizationService,
    SQLiteReportOrganizationStore,
)
from construction_pm.report_parameters import ReportParameterBinding
from construction_pm.report_persistence import ReportDefinition, SQLiteReportStore

TENANT = "tenant-org"
PROJECT = "project-org"
USER = "planner-org"
NOW = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)


def _policy() -> RoleBasedAuthorizationPolicy:
    return RoleBasedAuthorizationPolicy(
        {
            "planner": frozenset({Permission.PROJECT_READ, Permission.PROJECT_WRITE}),
            "viewer": frozenset({Permission.PROJECT_READ}),
        }
    )


def _context(role: str = "planner", user: str = USER) -> AuthorizationContext:
    return AuthorizationContext(TENANT, PROJECT, user, frozenset({role}))


@pytest.fixture()
def env(tmp_path: Path):
    connection = sqlite3.connect(tmp_path / "organizations.sqlite3")
    reports = SQLiteReportStore(connection)
    reports.initialize()
    store = SQLiteReportOrganizationStore(connection)
    store.initialize()
    transactions = SQLiteTransactionManager(connection)
    service = ReportOrganizationService(store, reports, _policy(), transactions)
    reports.create_definition(
        ReportDefinition(
            tenant_id=TENANT,
            project_id=PROJECT,
            report_id="RPT-1",
            name="Activities",
            subject="activities",
            columns=("activity_id", "name"),
            parameters=(
                ReportParameterBinding("status", required=False, default="Completed"),
            ),
        ),
        idempotency_key="definition-key",
        actor_id=USER,
        occurred_at=NOW,
    )
    yield SimpleNamespace(
        connection=connection,
        reports=reports,
        store=store,
        service=service,
        transactions=transactions,
    )
    connection.close()


def _group(group_id: str, **overrides) -> ReportGroup:
    data = dict(
        tenant_id=TENANT,
        project_id=PROJECT,
        group_id=group_id,
        name=group_id.replace("-", " ").title(),
        parent_id=None,
        position=0,
    )
    data.update(overrides)
    return ReportGroup(**data)


def _batch(batch_id: str, **overrides) -> ReportBatch:
    data = dict(
        tenant_id=TENANT,
        project_id=PROJECT,
        batch_id=batch_id,
        name=batch_id.replace("-", " ").title(),
        report_ids=("RPT-1",),
    )
    data.update(overrides)
    return ReportBatch(**data)


# -- groups ------------------------------------------------------------------


def test_group_crud_revisions_and_audit(env) -> None:
    created = env.service.create_group(
        _group("GRP-FOUNDATIONS"), context=_context(), actor_id=USER, occurred_at=NOW
    )
    assert created.group_id == "GRP-FOUNDATIONS"
    assert created.revision == 1
    assert created.parent_id is None

    child = env.service.create_group(
        _group("GRP-PILES", parent_id="GRP-FOUNDATIONS", position=2),
        context=_context(),
        actor_id=USER,
        occurred_at=NOW,
    )
    assert child.parent_id == "GRP-FOUNDATIONS"

    listed = env.service.list_groups(tenant_id=TENANT, project_id=PROJECT, context=_context())
    assert [item.group_id for item in listed] == ["GRP-FOUNDATIONS", "GRP-PILES"]

    with pytest.raises(ReportOrganizationError, match="ALREADY_EXISTS"):
        env.service.create_group(
            _group("GRP-FOUNDATIONS"), context=_context(), actor_id=USER, occurred_at=NOW
        )
    with pytest.raises(KeyError):
        env.service.create_group(
            _group("GRP-ORPHAN", parent_id="GRP-MISSING"),
            context=_context(),
            actor_id=USER,
            occurred_at=NOW,
        )

    updated = env.service.update_group(
        _group("GRP-PILES", name="Piling Works", position=5, parent_id="GRP-FOUNDATIONS"),
        expected_revision=1,
        context=_context(),
        actor_id=USER,
        occurred_at=NOW,
    )
    assert updated.name == "Piling Works"
    assert updated.revision == 2

    with pytest.raises(ReportOrganizationRevisionConflict):
        env.service.update_group(
            _group("GRP-PILES", name="Again"),
            expected_revision=1,
            context=_context(),
            actor_id=USER,
            occurred_at=NOW,
        )

    # Deleting the parent while the child exists is refused.
    with pytest.raises(ReportOrganizationError, match="REPORT_GROUP_NOT_EMPTY"):
        env.service.delete_group(
            tenant_id=TENANT,
            project_id=PROJECT,
            group_id="GRP-FOUNDATIONS",
            expected_revision=1,
            context=_context(),
            actor_id=USER,
            occurred_at=NOW,
        )
    env.service.delete_group(
        tenant_id=TENANT,
        project_id=PROJECT,
        group_id="GRP-PILES",
        expected_revision=2,
        context=_context(),
        actor_id=USER,
        occurred_at=NOW,
    )
    env.service.delete_group(
        tenant_id=TENANT,
        project_id=PROJECT,
        group_id="GRP-FOUNDATIONS",
        expected_revision=1,
        context=_context(),
        actor_id=USER,
        occurred_at=NOW,
    )
    remaining = env.service.list_groups(tenant_id=TENANT, project_id=PROJECT, context=_context())
    assert remaining == ()

    events = env.connection.execute(
        """SELECT entity_type, entity_id, revision, event_type
           FROM project_report_audit WHERE tenant_id = ? ORDER BY rowid""",
        (TENANT,),
    ).fetchall()
    group_events = [row for row in events if row[0] == "report_group"]
    assert [(row[1], row[2], row[3]) for row in group_events] == [
        ("GRP-FOUNDATIONS", 1, "created"),
        ("GRP-PILES", 1, "created"),
        ("GRP-PILES", 2, "updated"),
        ("GRP-PILES", 3, "deleted"),
        ("GRP-FOUNDATIONS", 2, "deleted"),
    ]


def test_group_update_refuses_move_under_own_descendant(env) -> None:
    env.service.create_group(
        _group("GRP-A"), context=_context(), actor_id=USER, occurred_at=NOW
    )
    env.service.create_group(
        _group("GRP-B", parent_id="GRP-A"), context=_context(), actor_id=USER, occurred_at=NOW
    )
    env.service.create_group(
        _group("GRP-C", parent_id="GRP-B"), context=_context(), actor_id=USER, occurred_at=NOW
    )
    with pytest.raises(ReportOrganizationError, match="REPORT_GROUP_PARENT_CYCLE"):
        env.service.update_group(
            _group("GRP-A", parent_id="GRP-C"),
            expected_revision=1,
            context=_context(),
            actor_id=USER,
            occurred_at=NOW,
        )


def test_group_authorization_boundaries(env) -> None:
    with pytest.raises(ReportOrganizationAuthorizationError, match="CROSS_SCOPE"):
        env.service.list_groups(
            tenant_id="tenant-other", project_id=PROJECT, context=_context()
        )
    # Viewer may read but not write.
    read = env.service.list_groups(tenant_id=TENANT, project_id=PROJECT, context=_context("viewer"))
    assert read == ()
    with pytest.raises(ReportOrganizationAuthorizationError, match="PERMISSION_DENIED"):
        env.service.create_group(
            _group("GRP-VIEWER"), context=_context("viewer"), actor_id=USER, occurred_at=NOW
        )
    # The session user must match the actor recorded on the write.
    with pytest.raises(ReportOrganizationAuthorizationError, match="ACTOR_MISMATCH"):
        env.service.create_group(
            _group("GRP-GHOST"),
            context=_context(user="planner-someone-else"),
            actor_id=USER,
            occurred_at=NOW,
        )


# -- batches -----------------------------------------------------------------


def test_batch_validation_and_known_members(env) -> None:
    created = env.service.create_batch(
        _batch("BAT-MONTHLY"), context=_context(), actor_id=USER, occurred_at=NOW
    )
    assert created.report_ids == ("RPT-1",)
    assert created.revision == 1

    with pytest.raises(ReportOrganizationError, match="REPORT_BATCH_MEMBER_DUPLICATE"):
        env.service.create_batch(
            _batch("BAT-DUP", report_ids=("RPT-1", "RPT-1")),
            context=_context(),
            actor_id=USER,
            occurred_at=NOW,
        )
    with pytest.raises(ReportOrganizationError, match="REPORT_BATCH_MEMBERS_REQUIRED"):
        env.service.create_batch(
            _batch("BAT-EMPTY", report_ids=()),
            context=_context(),
            actor_id=USER,
            occurred_at=NOW,
        )
    with pytest.raises(KeyError):
        env.service.create_batch(
            _batch("BAT-GHOST", report_ids=("RPT-1", "RPT-MISSING")),
            context=_context(),
            actor_id=USER,
            occurred_at=NOW,
        )

    updated = env.service.update_batch(
        _batch("BAT-MONTHLY", name="Monthly package"),
        expected_revision=1,
        context=_context(),
        actor_id=USER,
        occurred_at=NOW,
    )
    assert updated.name == "Monthly package"
    assert updated.revision == 2

    with pytest.raises(ReportOrganizationRevisionConflict):
        env.service.update_batch(
            _batch("BAT-MONTHLY"),
            expected_revision=1,
            context=_context(),
            actor_id=USER,
            occurred_at=NOW,
        )

    env.service.delete_batch(
        tenant_id=TENANT,
        project_id=PROJECT,
        batch_id="BAT-MONTHLY",
        expected_revision=2,
        context=_context(),
        actor_id=USER,
        occurred_at=NOW,
    )
    assert env.service.list_batches(tenant_id=TENANT, project_id=PROJECT, context=_context()) == ()


# -- HTTP surface -------------------------------------------------------------


def _request(app, method: str, path: str, *, body: dict | None = None, cookie=None):
    raw = b"" if body is None else json.dumps(body).encode()
    path_info, _, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path_info,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def test_group_batch_http_crud_and_run(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    project = "preview-rps-01"
    base = f"/api/projects/{project}/reports"
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        for report_id in ("RPT-HTT", "RPT-HTT2"):
            status, body = _request(
                runtime.app,
                "POST",
                base,
                body={
                    "report_id": report_id,
                    "name": report_id,
                    "subject": "activities",
                    "columns": ["activity_id", "name"],
                    "idempotency_key": f"key-{report_id}",
                },
                cookie=planner.session_id,
            )
            assert status == 200, body[:400]

        status, body = _request(
            runtime.app,
            "POST",
            f"{base}/groups",
            body={"group_id": "GRP-HTT", "name": "Progress", "position": 0},
            cookie=planner.session_id,
        )
        assert status == 200, body[:400]
        created = json.loads(body)
        assert created["group_id"] == "GRP-HTT"
        assert created["revision"] == 1
        assert created["contract_version"] == "p6-report-api.v1"

        status, body = _request(
            runtime.app,
            "POST",
            f"{base}/groups",
            body={"group_id": "GRP-HTT-KID", "name": "Piles", "parent_id": "GRP-HTT"},
            cookie=planner.session_id,
        )
        assert status == 200, body[:400]

        status, body = _request(
            runtime.app,
            "GET",
            f"{base}/groups",
            cookie=viewer.session_id,
        )
        assert status == 200, body[:400]
        assert [item["group_id"] for item in json.loads(body)["groups"]] == [
            "GRP-HTT",
            "GRP-HTT-KID",
        ]

        status, body = _request(
            runtime.app,
            "PATCH",
            f"{base}/groups/GRP-HTT",
            body={"name": "Progress v26", "position": 3, "expected_revision": 1},
            cookie=planner.session_id,
        )
        assert status == 200, body[:400]
        assert json.loads(body)["revision"] == 2

        status, body = _request(
            runtime.app,
            "DELETE",
            f"{base}/groups/GRP-HTT",
            cookie=planner.session_id,
        )
        assert status == 400, body[:300]

        status, body = _request(
            runtime.app,
            "DELETE",
            f"{base}/groups/GRP-HTT?expected_revision=2",
            cookie=planner.session_id,
        )
        assert status == 409, body[:300]
        assert json.loads(body)["code"] == "REPORT_GROUP_NOT_EMPTY"

        status, body = _request(
            runtime.app,
            "POST",
            f"{base}/groups",
            body={"group_id": "GRP-VIEWER", "name": "x"},
            cookie=viewer.session_id,
        )
        assert status == 403, body[:300]
        assert json.loads(body)["code"] == "REPORT_ORGANIZATION_PERMISSION_DENIED"

        status, body = _request(
            runtime.app,
            "POST",
            f"{base}/batches",
            body={
                "batch_id": "BAT-HTT",
                "name": "Monthly package",
                "report_ids": ["RPT-HTT", "RPT-HTT2"],
            },
            cookie=planner.session_id,
        )
        assert status == 200, body[:400]
        assert json.loads(body)["report_ids"] == ["RPT-HTT", "RPT-HTT2"]

        status, body = _request(
            runtime.app,
            "POST",
            f"{base}/batches",
            body={
                "batch_id": "BAT-GHOST",
                "name": "Broken",
                "report_ids": ["RPT-HTT", "RPT-MISSING"],
            },
            cookie=planner.session_id,
        )
        assert status == 404, body[:300]
        assert json.loads(body)["code"] == "REPORT_NOT_FOUND"

        status, body = _request(
            runtime.app,
            "POST",
            f"{base}/batches/BAT-HTT/run",
            cookie=planner.session_id,
        )
        assert status == 200, body[:400]
        run = json.loads(body)
        assert run["batch_id"] == "BAT-HTT"
        assert [item["status"] for item in run["results"]] == ["stored", "stored"]
        assert all(item["row_count"] > 0 for item in run["results"])
        assert all(item["run_id"] for item in run["results"])

        # A member deleted after batch creation is answered per-member.
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{base}/RPT-HTT2?expected_revision=1",
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        status, body = _request(
            runtime.app,
            "POST",
            f"{base}/batches/BAT-HTT/run",
            cookie=planner.session_id,
        )
        assert status == 200, body[:400]
        run = json.loads(body)
        assert run["results"][0]["status"] == "stored"
        assert run["results"][1]["status"] == "error"
        assert run["results"][1]["error_code"]

        status, body = _request(
            runtime.app,
            "DELETE",
            f"{base}/batches/BAT-HTT?expected_revision=1",
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["deleted"] is True

        status, body = _request(
            runtime.app,
            "GET",
            f"{base}/groups/GRP-HTT-KID",
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{base}/groups/GRP-HTT-KID?expected_revision=1",
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]

        status, body = _request(
            runtime.app,
            "GET",
            f"{base}/groups/GRP-GONE",
            cookie=planner.session_id,
        )
        assert status == 404, body[:300]
        assert json.loads(body)["code"] == "REPORT_GROUP_NOT_FOUND"
    finally:
        runtime.close()
