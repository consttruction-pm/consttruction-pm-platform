"""The Constraints section is reachable on the deployment, not only in the preview.

``apps/web/src/workspace-activity-details.ts`` opens the constraint table of the activity
details dialog through ``apps/web/src/workspace-constraints.ts``, which calls
``/api/projects/<id>/p6/constraints``. ``build_project_lifecycle_wsgi_app`` serves that path
only when it is given ``constraint_master_repository`` (``production_composition.py:2084``),
and the deployed composition call handed it nothing -- while the same runtime already builds
``PostgresConstraintMasterRepository`` for the assistant's constraint tools. So on the hosted
engine the dialog's reads and writes fell through to ``ROUTE_NOT_FOUND`` and the section
looked empty, and no migration step created ``constraint_master`` either, which is the second
half of the gap: mounting the repository onto a database without the relation would have
turned a missing read into a failed one.

Legs 1-2 are the HTTP contract on a composed application, once per shape. Legs 3-5 are the
registry and the deployed call, read off the tree: a step that commits inside ``_step_scope``
is the CB-15 failure step 63 documents, and a new relation without the step-16 direct-API lock
is a table the Supabase client roles can read.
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
from construction_pm.constraint_master_repository import (
    SQLiteConstraintMasterRepository,
)
from construction_pm.deployment.migrations import PRODUCTION_STEPS
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry
from construction_pm.scheduling.time_duration import DurationUnit


REPO = Path(__file__).resolve().parents[1]
MIGRATIONS = REPO / "src" / "construction_pm" / "deployment" / "migrations.py"
RUNTIME = REPO / "src" / "construction_pm" / "deployment" / "production_runtime.py"

NOW = datetime(2026, 11, 18, 9, 0, tzinfo=timezone.utc)
SCOPE = BackendScope("T-1", "P-1", 9)
CONSTRAINT_BODY = {
    "constraint_id": "C-1",
    "activity_id": "A-1",
    "constraint_type": "START_NO_EARLIER_THAN",
    "constraint_date": "2026-12-01",
}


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
    """One activity, because a constraint on an unknown activity is refused by design."""

    SQLiteActivityMasterRepository(connection).save(
        ActivityMaster(
            scope=SCOPE,
            activity_id="A-1",
            duration_value=Decimal("5"),
            duration_unit=DurationUnit.WORKING_DAY,
            name="Excavate",
        )
    )


def _app(connection: sqlite3.Connection, *, mount_constraints: bool):
    options: dict[str, object] = {}
    if mount_constraints:
        options["constraint_master_repository"] = SQLiteConstraintMasterRepository(connection)
    return build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(connection),
        calendar_registry_factory=lambda: CalendarResolverRegistry(day_resolvers={}),
        calculation_context_repository=SQLiteCalculationContextRepository(connection),
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        activity_master_repository=SQLiteActivityMasterRepository(connection),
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


def test_the_unmounted_composition_leaves_the_constraints_route_unreachable() -> None:
    """The deployed shape before this unit, kept as a leg so the gap stays measurable."""

    connection = sqlite3.connect(":memory:")
    _seed(connection)
    app = _app(connection, mount_constraints=False)
    status, body = _request(
        app, "POST", "/api/projects/P-1/p6/constraints", CONSTRAINT_BODY
    )
    assert status.startswith("404"), (status, body)
    connection.close()


def test_the_mounted_composition_serves_the_constraint_contract() -> None:
    connection = sqlite3.connect(":memory:")
    _seed(connection)
    app = _app(connection, mount_constraints=True)

    status, created = _request(app, "POST", "/api/projects/P-1/p6/constraints", CONSTRAINT_BODY)
    assert status.startswith("200"), (status, created)
    assert created["constraint"]["constraint_id"] == "C-1", created

    status, listed = _request(app, "GET", "/api/projects/P-1/p6/constraints")
    assert status.startswith("200"), (status, listed)
    assert [item["constraint"]["constraint_id"] for item in listed["constraints"]] == ["C-1"], listed

    status, single = _request(app, "GET", "/api/projects/P-1/p6/constraints/C-1")
    assert status.startswith("200"), (status, single)
    assert single["kind"] == "p6_constraint", single
    assert single["constraint"]["constraint_type"] == "START_NO_EARLIER_THAN", single

    status, removed = _request(
        app, "DELETE", "/api/projects/P-1/p6/constraints/C-1", {"expected_revision": 1}
    )
    assert status.startswith("200"), (status, removed)
    assert removed["kind"] == "p6_constraint_delete", removed
    status, after = _request(app, "GET", "/api/projects/P-1/p6/constraints")
    assert [item["constraint"]["constraint_id"] for item in after["constraints"]] == [], after
    connection.close()


def test_a_constraint_on_an_unknown_activity_is_refused_not_stored() -> None:
    """The dialog writes through the same rule the preview applies."""

    connection = sqlite3.connect(":memory:")
    _seed(connection)
    app = _app(connection, mount_constraints=True)
    status, body = _request(
        app,
        "POST",
        "/api/projects/P-1/p6/constraints",
        {**CONSTRAINT_BODY, "constraint_id": "C-2", "activity_id": "A-MISSING"},
    )
    assert status.startswith("4"), (status, body)
    stored = SQLiteConstraintMasterRepository(connection).list(SCOPE)
    assert [item.constraint_id for item in stored] == [], stored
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


def test_the_registry_carries_the_constraint_register_at_its_own_slot() -> None:
    step = PRODUCTION_STEPS[83]
    assert step.version == 84, step.version
    assert step.name == "constraint-register", step.name
    # Later steps append behind this one under rule 2, so the claim is the slot and
    # the neighbours rather than the tail of the registry.
    assert PRODUCTION_STEPS[-1].version > step.version
    assert [item.version for item in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    ), "the registry is not contiguous"


def test_the_constraint_step_is_ddl_only_and_receives_the_direct_api_lock() -> None:
    """No commit inside the step (CB-15), and the new relation gets the step-16 lock.

    ``PostgresConstraintMasterRepository.initialize()`` is DDL-only today; the leg pins that
    rather than the prose, because a future commit inside it would break the deployment
    behind the request proxy instead of failing here.
    """

    body = _step_function("_initialize_constraint_register")
    calls = [node for node in ast.walk(body) if isinstance(node, ast.Call)]
    names = [
        node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
        for node in calls
        if isinstance(node.func, (ast.Attribute, ast.Name))
    ]
    assert "initialize" in names, names
    assert "_harden_tables" in names, names
    hardened = next(node for node in calls if getattr(node.func, "id", "") == "_harden_tables")
    assert "constraint_master" in ast.dump(hardened), ast.dump(hardened)
    assert "commit" not in names, names


# --------------------------------------------------------------------- the deployed call


def test_the_deployed_call_hands_the_repository_the_constraint_api_needs() -> None:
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
        keyword.arg: ast.get_source_segment(text, keyword.value)
        for keyword in calls[0].keywords
        if keyword.arg
    }
    assert handed.get("constraint_master_repository") == "constraint_repository", handed
