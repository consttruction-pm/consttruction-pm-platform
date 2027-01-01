"""File > Backup / Restore is reachable on the deployment, not only in the preview.

``apps/web`` opens the backup dialog against ``/api/projects/<id>/backup``: create a
versioned snapshot (project or layouts), list the captures, read one back with its
content, and record a restore run against it (G57535-02 ch. 15). ``build_project_lifecycle_wsgi_app``
serves those doors only when it is handed ``backup_api``, and the deployed call handed
nothing -- while the preview builds ``BackupAPI(BackupService(SQLiteBackupStore(...)))``
itself. On the hosted engine every door answered ``ROUTE_NOT_FOUND`` and the dialog could
not capture a single snapshot, and no migration step created the relations either: a
mount without step 86 would have turned the empty read into a failed one.

The legs run the real routes over a composed application, once per shape: the unmounted
shape answers 404, the mounted shape captures/lists/reads/restores with the envelope the
dialog parses, and an idempotent re-create is answered from the store rather than
captured twice. The registry leg and the deployed-call leg are read off the tree, because
a missing keyword is a silent default and a missing migration step is a boot that
completes into a database without the relation.
"""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
import sqlite3

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.backup_api import BackupAPI
from construction_pm.backup_application import BackupService
from construction_pm.backup_persistence import SQLiteBackupStore
from construction_pm.deployment.migrations import PRODUCTION_STEPS
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.p6_layout_definition_repository import SQLiteP6LayoutRepository
from construction_pm.p6_resource_master_repository import SQLiteP6ResourceRepository
from construction_pm.relationship_master_repository import (
    SQLiteRelationshipMasterRepository,
)
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository


REPO = Path(__file__).resolve().parents[1]
MIGRATIONS = REPO / "src" / "construction_pm" / "deployment" / "migrations.py"
RUNTIME = REPO / "src" / "construction_pm" / "deployment" / "production_runtime.py"

NOW = datetime(2026, 11, 18, 9, 0, tzinfo=timezone.utc)
SCOPE = BackendScope("T-1", "P-1", 9)
CREATE_BODY = {"kind": "project", "label": "Before EPS renumber", "idempotency_key": "key-1"}


class _Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class _Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary("P-1", tenant_id, "Project One", 9),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != "P-1":
            return None
        return ProjectSummary("P-1", tenant_id, "Project One", 9)

    def record_defaults_application_for_user(self, tenant_id, user_id, project_id, **changes):
        return None


def _lifecycle_api() -> ProjectLifecycleAPI:
    session = AuthenticatedSession(
        "s1", "u1", "T-1", frozenset({"project_admin"}), NOW + timedelta(hours=1)
    )
    return ProjectLifecycleAPI(
        ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
    )


def _seed(connection: sqlite3.Connection) -> None:
    """One activity, so a project capture has a section that counts something."""

    SQLiteActivityMasterRepository(connection).save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="A-1",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Excavate",
        )
    )


def _app(connection: sqlite3.Connection, *, mount_backup: bool):
    options: dict[str, object] = {}
    if mount_backup:
        from construction_pm.p6_resource_master_api import P6ResourceAPI

        options["backup_api"] = BackupAPI(
            BackupService(
                SQLiteBackupStore(connection),
                SQLiteActivityMasterRepository(connection),
                SQLiteWBSMasterRepository(connection),
                SQLiteRelationshipMasterRepository(connection),
                P6ResourceAPI(
                    repository=SQLiteP6ResourceRepository(connection),
                    authorization_policy=default_project_policy(),
                    calendar_repository=None,
                ),
                SQLiteP6LayoutRepository(connection),
                default_project_policy(),
                SQLiteTransactionManager(connection),
            )
        )
    return build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(connection),
        calendar_registry_factory=lambda: CalendarResolverRegistry(day_resolvers={}),
        calculation_context_repository=SQLiteCalculationContextRepository(connection),
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        activity_master_repository=SQLiteActivityMasterRepository(connection),
        wbs_master_repository=SQLiteWBSMasterRepository(connection),
        **options,
    )


def _request(app, method: str, path: str, payload: dict | None = None):
    body = json.dumps(payload or {}).encode("utf-8") if payload is not None else b""
    status: list[str] = []
    chunks: list[bytes] = []
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "HTTP_COOKIE": "cp_session=s1",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    chunks.extend(app(environ, lambda value, headers: status.append(value)))
    raw = b"".join(chunks)
    return status[0], (json.loads(raw) if raw else {})


# --------------------------------------------------------------------- the composed routes


def test_the_unmounted_composition_leaves_the_backup_doors_unreachable() -> None:
    """The deployed shape before this unit, kept as a leg so the gap stays measurable."""

    connection = sqlite3.connect(":memory:")
    _seed(connection)
    app = _app(connection, mount_backup=False)
    status, body = _request(app, "POST", "/api/projects/P-1/backup", CREATE_BODY)
    assert status.startswith("404"), (status, body)
    connection.close()


def test_the_mounted_composition_serves_the_backup_contract() -> None:
    connection = sqlite3.connect(":memory:")
    _seed(connection)
    app = _app(connection, mount_backup=True)

    status, created = _request(app, "POST", "/api/projects/P-1/backup", CREATE_BODY)
    assert status.startswith("201"), (status, created)
    assert created["contract_version"] == "p6-backup-api.v1", created
    assert created["snapshot_id"] == "BKP-1", created

    status, listed = _request(app, "GET", "/api/projects/P-1/backup")
    assert status.startswith("200"), (status, listed)
    assert [item["snapshot_id"] for item in listed["snapshots"]] == ["BKP-1"], listed

    status, single = _request(app, "GET", "/api/projects/P-1/backup/BKP-1")
    assert status.startswith("200"), (status, single)
    assert single["label"] == "Before EPS renumber", single

    status, restored = _request(
        app,
        "POST",
        "/api/projects/P-1/backup/BKP-1/restore",
        {"mode": "merge", "idempotency_key": "restore-1"},
    )
    assert status.startswith("200"), (status, restored)
    assert restored["run_id"] == "RSR-1", restored

    status, runs = _request(app, "GET", "/api/projects/P-1/backup/restores")
    assert [item["run_id"] for item in runs["runs"]] == ["RSR-1"], runs
    connection.close()


def test_an_idempotent_recreate_is_answered_from_the_store_not_captured_twice() -> None:
    connection = sqlite3.connect(":memory:")
    _seed(connection)
    app = _app(connection, mount_backup=True)
    status, first = _request(app, "POST", "/api/projects/P-1/backup", CREATE_BODY)
    assert status.startswith("201"), (status, first)
    status, second = _request(app, "POST", "/api/projects/P-1/backup", CREATE_BODY)
    assert status.startswith("201"), (status, second)
    # The same idempotency key is answered from the store: the same capture, marked
    # replayed, rather than a second snapshot with the same label.
    assert second["replayed"] is True, second
    assert second["snapshot_id"] == first["snapshot_id"], second
    status, listed = _request(app, "GET", "/api/projects/P-1/backup")
    assert len(listed["snapshots"]) == 1, listed
    connection.close()


# ------------------------------------------------------------------- the migration registry


def _step_function(name: str) -> ast.FunctionDef:
    tree = ast.parse(MIGRATIONS.read_text(encoding="utf-8"))
    matches = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    assert len(matches) == 1, [node.name for node in matches]
    return matches[0]


def test_the_registry_carries_the_backup_register_at_its_own_slot() -> None:
    step = PRODUCTION_STEPS[85]
    assert step.version == 86, step.version
    assert step.name == "backup-register", step.name
    # Later steps append behind this one under rule 2, so the claim is the slot and
    # the neighbours rather than the tail of the registry.
    assert PRODUCTION_STEPS[-1].version >= step.version
    assert [item.version for item in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    ), "the registry is not contiguous"


def test_the_backup_step_is_ddl_only_and_receives_the_direct_api_lock() -> None:
    """No commit inside the step (CB-15), and the three relations get the step-16 lock."""

    body = _step_function("_initialize_backup_register")
    calls = [node for node in ast.walk(body) if isinstance(node, ast.Call)]
    names = [
        node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
        for node in calls
        if isinstance(node.func, (ast.Attribute, ast.Name))
    ]
    assert "initialize_schema" in names, names
    assert "_harden_tables" in names, names
    hardened = next(node for node in calls if getattr(node.func, "id", "") == "_harden_tables")
    dumped = ast.dump(hardened)
    for table in ("project_backup_snapshot", "project_backup_restore_run", "project_backup_idempotency"):
        assert table in dumped, table
    assert "commit" not in names, names


# --------------------------------------------------------------------- the deployed call


def test_the_deployed_call_hands_the_backup_api_the_dialog_needs() -> None:
    text = RUNTIME.read_text(encoding="utf-8")
    tree = ast.parse(text)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "build_project_lifecycle_wsgi_app"
    ]
    assert len(calls) == 1, [node.lineno for node in calls]
    handed = {
        keyword.arg: ast.get_source_segment(text, keyword.value) or ""
        for keyword in calls[0].keywords
        if keyword.arg
    }
    assert handed.get("backup_api") == "backup_api", handed
