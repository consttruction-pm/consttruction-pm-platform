"""TOOLS-005b half A — the Project Baseline field can name the current project.

Help, "Select a baseline for summarization" (ch. 11 register p. 434, printed p. 11 of 31,
``docs/reference/help/engineering-v26/pages.txt:23527-23532``):

    1. Choose Project, Assign Baselines.
    2. In the Project field, select the project to which you want to assign a project baseline.
    3. In the Project Baseline field, select the baseline you want to use to summarize baseline
       project data. If you want to use the current project to summarize baseline project data,
       select the current project.

The slot store already existed (BAS-001) and could only hold a snapshot id, so the third
sentence's second choice had nowhere to be recorded and no summarizer path at all. These tests pin
the widened slot: what a ``CURRENT_PROJECT`` value stores, where Help refuses it, how the audit
trail distinguishes the two kinds, and that a register written by migration step 46 is widened
rather than discarded.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_assignment import (
    BASELINE_ROLE_PRIMARY,
    BASELINE_ROLE_PROJECT,
    BASELINE_SOURCE_BASELINE,
    BASELINE_SOURCE_CURRENT_PROJECT,
    P6BaselineAssignmentError,
    P6BaselineAssignmentService,
    P6BaselineRoleAssignment,
    SQLiteP6BaselineRoleAssignmentRepository,
)
from construction_pm.p6_baseline_assignment_api import (
    P6_BASELINE_ASSIGNMENT_API_VERSION,
    P6BaselineAssignmentAPI,
)
from construction_pm.p6_baseline_repository import (
    P6Baseline,
    SQLiteP6BaselineRepository,
)

TENANT = "tenant-a"
PROJECT = "project-a"


def scope(revision: int = 7) -> BackendScope:
    return BackendScope(TENANT, PROJECT, revision)


def auth(role: str = "planner", user: str = "u1") -> AuthorizationContext:
    s = scope()
    return AuthorizationContext(
        tenant_id=s.tenant_id,
        project_id=s.project_id,
        user_id=user,
        roles=frozenset({role}),
    )


class Harness:
    def __init__(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.transactions = SQLiteTransactionManager(self.connection)
        self.baselines = SQLiteP6BaselineRepository(self.connection)
        self.baseline_activities = SQLiteP6BaselineActivityRepository(self.connection)
        self.assignments = SQLiteP6BaselineRoleAssignmentRepository(self.connection)
        self.policy = default_project_policy()
        self.service = P6BaselineAssignmentService(
            repository=self.assignments,
            baseline_repository=self.baselines,
            baseline_activity_repository=self.baseline_activities,
            transaction_manager=self.transactions,
            clock=lambda: "2026-12-17T09:00:00Z",
        )
        self.api = P6BaselineAssignmentAPI(
            service=self.service, authorization_policy=self.policy
        )

    def seed_snapshot(self, baseline_id: str = "B-1", *, budget: str = "1000") -> None:
        item = scope()
        self.baselines.upsert(
            P6Baseline(
                scope=item,
                baseline_id=baseline_id,
                name=f"Baseline {baseline_id}",
                baseline_type="PRIMARY",
                source_revision=item.project_revision,
                created_at="2026-11-01T09:00:00Z",
            )
        )
        self.baseline_activities.save_many(
            (
                P6BaselineActivity(
                    scope=item,
                    baseline_id=baseline_id,
                    activity_id="A",
                    planned_start=date(2026, 11, 2),
                    planned_finish=date(2026, 11, 6),
                    budgeted_cost=Decimal(budget),
                    currency="USD",
                    wbs_id="W-1",
                ),
            )
        )


def test_project_slot_can_hold_the_current_project() -> None:
    h = Harness()
    assignment, replaced = h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        None,
        assigned_by="u1",
        source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
    )
    assert replaced is False
    assert assignment.source_kind == BASELINE_SOURCE_CURRENT_PROJECT
    assert assignment.baseline_id is None
    stored = h.service.read(scope(), BASELINE_ROLE_PROJECT)
    assert stored is not None and stored.baseline_id is None
    assert stored.source_kind == BASELINE_SOURCE_CURRENT_PROJECT


def test_summary_resolves_the_current_project_slot_without_a_snapshot() -> None:
    h = Harness()
    h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        None,
        assigned_by="u1",
        source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
    )
    payload = h.service.summary(scope()).to_payload()
    entry = payload["roles"][BASELINE_ROLE_PROJECT]
    assert entry["source_kind"] == BASELINE_SOURCE_CURRENT_PROJECT
    # Nothing is invented: no name, no type, no activity count — the slot names the live project,
    # and a dialog that showed a fabricated baseline row would misreport the register.
    assert entry["baseline_id"] is None
    assert entry["name"] is None
    assert entry["baseline_type"] is None
    assert entry["activity_count"] is None
    assert entry["assigned_by"] == "u1"
    assert payload["assigned_roles"] == [BASELINE_ROLE_PROJECT]


def test_current_project_source_is_refused_for_a_comparison_role() -> None:
    h = Harness()
    with pytest.raises(P6BaselineAssignmentError) as refused:
        h.service.assign(
            scope(),
            BASELINE_ROLE_PRIMARY,
            None,
            assigned_by="u1",
            source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
        )
    assert "BASELINE_CURRENT_SOURCE_ROLE_NOT_ALLOWED" in str(refused.value)
    assert h.service.read(scope(), BASELINE_ROLE_PRIMARY) is None


def test_api_refuses_a_current_project_request_that_also_names_a_baseline() -> None:
    h = Harness()
    h.seed_snapshot()
    with pytest.raises(ValueError) as refused:
        h.api.assign(
            scope(),
            BASELINE_ROLE_PROJECT,
            "B-1",
            expected_revision=scope().project_revision,
            replace=False,
            auth_context=auth(),
            source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
        )
    assert "BASELINE_CURRENT_SOURCE_BASELINE_FORBIDDEN" in str(refused.value)
    # The refused write stored nothing, so the slot is still empty.
    assert h.service.read(scope(), BASELINE_ROLE_PROJECT) is None


def test_baseline_source_still_requires_a_snapshot_id() -> None:
    h = Harness()
    with pytest.raises(ValueError):
        h.api.assign(
            scope(),
            BASELINE_ROLE_PROJECT,
            None,
            expected_revision=scope().project_revision,
            replace=False,
            auth_context=auth(),
        )
    with pytest.raises(ValueError):
        h.api.assign(
            scope(),
            BASELINE_ROLE_PROJECT,
            "B-missing",
            expected_revision=scope().project_revision,
            replace=False,
            auth_context=auth(),
        )


def test_reassigning_the_same_source_is_a_no_op() -> None:
    h = Harness()
    first, _ = h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        None,
        assigned_by="u1",
        source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
    )
    second, replaced = h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        None,
        assigned_by="u2",
        replace=True,
        source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
    )
    assert replaced is False
    assert second.assigned_by == first.assigned_by == "u1"
    assert len(h.service.history(scope(), BASELINE_ROLE_PROJECT)) == 1


def test_moving_from_the_current_project_to_a_snapshot_records_the_previous_source() -> None:
    h = Harness()
    h.seed_snapshot()
    h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        None,
        assigned_by="u1",
        source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
    )
    # The slot is filled, so a second choice needs the explicit opt-in the snapshot case uses.
    with pytest.raises(P6BaselineAssignmentError) as refused:
        h.service.assign(
            scope(),
            BASELINE_ROLE_PROJECT,
            "B-1",
            assigned_by="u1",
        )
    assert "BASELINE_ROLE_ALREADY_ASSIGNED:PROJECT" in str(refused.value)
    moved, replaced = h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        "B-1",
        assigned_by="u1",
        replace=True,
    )
    assert replaced is True
    assert moved.source_kind == BASELINE_SOURCE_BASELINE
    assert moved.previous_baseline_id is None
    assert moved.previous_source_kind == BASELINE_SOURCE_CURRENT_PROJECT
    history = h.service.history(scope(), BASELINE_ROLE_PROJECT)
    assert [row.source_kind for row in history] == [
        BASELINE_SOURCE_CURRENT_PROJECT,
        BASELINE_SOURCE_BASELINE,
    ]
    assert history[1].previous_source_kind == BASELINE_SOURCE_CURRENT_PROJECT


def test_project_baseline_source_reads_the_field_a_summarize_run_consumes() -> None:
    h = Harness()
    h.seed_snapshot("B-1")
    assert h.api.project_baseline_source(
        scope(), auth_context=auth("viewer")
    ) is None
    h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        "B-1",
        assigned_by="u1",
    )
    assert h.api.project_baseline_source(scope(), auth_context=auth("viewer")) == {
        "kind": BASELINE_SOURCE_BASELINE,
        "baseline_id": "B-1",
        "assigned_at": "2026-12-17T09:00:00Z",
        "assigned_by": "u1",
    }
    h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        None,
        assigned_by="u1",
        replace=True,
        source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
    )
    moved = h.api.project_baseline_source(scope(), auth_context=auth("viewer"))
    assert moved is not None
    assert moved["kind"] == BASELINE_SOURCE_CURRENT_PROJECT
    assert moved["baseline_id"] is None


def test_project_baseline_source_needs_project_read() -> None:
    h = Harness()
    h.seed_snapshot()
    with pytest.raises(AuthorizationError):
        h.api.project_baseline_source(
            scope(),
            auth_context=AuthorizationContext(
                tenant_id=TENANT,
                project_id=PROJECT,
                user_id="u9",
                roles=frozenset({"outsider"}),
            ),
        )


def test_an_old_shaped_sqlite_register_is_widened_in_place() -> None:
    """Migration step 46's shape survives the widening, including its audit sequence."""
    connection = sqlite3.connect(":memory:")
    SQLiteP6BaselineRepository(connection)  # creates p6_baseline
    with connection:
        connection.execute(
            "CREATE TABLE p6_baseline_role_assignment ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, "
            "project_revision INTEGER NOT NULL, role TEXT NOT NULL, "
            "baseline_id TEXT NOT NULL, assigned_at TEXT NOT NULL, "
            "assigned_by TEXT NOT NULL, previous_baseline_id TEXT, "
            "PRIMARY KEY (tenant_id, project_id, role))"
        )
        connection.execute(
            "CREATE TABLE p6_baseline_role_assignment_history ("
            "history_sequence INTEGER PRIMARY KEY AUTOINCREMENT, "
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, "
            "project_revision INTEGER NOT NULL, role TEXT NOT NULL, "
            "baseline_id TEXT NOT NULL, previous_baseline_id TEXT, "
            "assigned_at TEXT NOT NULL, assigned_by TEXT NOT NULL, action TEXT NOT NULL)"
        )
        item = scope()
        SQLiteP6BaselineRepository(connection).upsert(
            P6Baseline(
                scope=item,
                baseline_id="B-old",
                name="Old snapshot",
                baseline_type="SECONDARY",
                source_revision=item.project_revision,
                created_at="2026-10-01T09:00:00Z",
            )
        )
        SQLiteP6BaselineRepository(connection).upsert(
            P6Baseline(
                scope=item,
                baseline_id="B-later",
                name="Later snapshot",
                baseline_type="SECONDARY",
                source_revision=item.project_revision,
                created_at="2026-11-01T09:00:00Z",
            )
        )
        connection.execute(
            "INSERT INTO p6_baseline_role_assignment VALUES (?,?,?,?,?,?,?,?)",
            (TENANT, PROJECT, item.project_revision, BASELINE_ROLE_PRIMARY, "B-old",
             "2026-10-02T09:00:00Z", "u0", None),
        )
        connection.execute(
            "INSERT INTO p6_baseline_role_assignment_history "
            "(history_sequence,tenant_id,project_id,project_revision,role,baseline_id,"
            "previous_baseline_id,assigned_at,assigned_by,action) VALUES (10,?,?,?,?,?,?,?,?,?)",
            (TENANT, PROJECT, item.project_revision, BASELINE_ROLE_PRIMARY, "B-old",
             None, "2026-10-02T09:00:00Z", "u0", "ASSIGN"),
        )

    transactions = SQLiteTransactionManager(connection)
    service = P6BaselineAssignmentService(
        repository=SQLiteP6BaselineRoleAssignmentRepository(connection),
        baseline_repository=SQLiteP6BaselineRepository(connection),
        baseline_activity_repository=SQLiteP6BaselineActivityRepository(connection),
        transaction_manager=transactions,
        clock=lambda: "2026-12-17T09:00:00Z",
    )
    carried = service.read(scope(), BASELINE_ROLE_PRIMARY)
    assert carried is not None
    assert carried.baseline_id == "B-old"
    assert carried.source_kind == BASELINE_SOURCE_BASELINE
    # The history row kept its addressable sequence, and a new write continues from it.
    old_history = service.history(scope(), BASELINE_ROLE_PRIMARY)
    assert len(old_history) == 1 and old_history[0].source_kind == BASELINE_SOURCE_BASELINE
    service.assign(
        scope(),
        BASELINE_ROLE_PRIMARY,
        "B-later",
        assigned_by="u1",
        replace=True,
    )
    rows = connection.execute(
        "SELECT history_sequence, action, source_kind, previous_baseline_id, baseline_id "
        "FROM p6_baseline_role_assignment_history ORDER BY history_sequence"
    ).fetchall()
    assert [row[0] for row in rows] == [10, 11]
    assert rows[1][1] == "REASSIGN"
    assert [row[2] for row in rows] == [BASELINE_SOURCE_BASELINE, BASELINE_SOURCE_BASELINE]
    assert rows[1][3] == "B-old" and rows[1][4] == "B-later"


def test_a_current_project_slot_needs_no_snapshot_row() -> None:
    """The widened column is what makes the choice storable at all: no ``p6_baseline`` row exists."""
    h = Harness()
    columns = {
        str(row[1]): row[3]
        for row in h.connection.execute("PRAGMA table_info(p6_baseline_role_assignment)")
    }
    assert columns["baseline_id"] == 0
    assert columns["source_kind"] == 1
    h.service.assign(
        scope(),
        BASELINE_ROLE_PROJECT,
        None,
        assigned_by="u1",
        source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
    )
    stored = h.connection.execute(
        "SELECT baseline_id, source_kind FROM p6_baseline_role_assignment"
    ).fetchall()
    assert stored == [(None, BASELINE_SOURCE_CURRENT_PROJECT)]


def test_contract_version_is_still_pinned() -> None:
    h = Harness()
    with pytest.raises(ValueError):
        h.api.assign(
            scope(),
            BASELINE_ROLE_PROJECT,
            None,
            expected_revision=scope().project_revision,
            replace=False,
            auth_context=auth(),
            source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
            contract_version="p6-baseline-assignment-api.v0",
        )
    assert P6_BASELINE_ASSIGNMENT_API_VERSION == "p6-baseline-assignment-api.v1"


def test_repository_refuses_an_unknown_source_kind() -> None:
    h = Harness()
    with pytest.raises(P6BaselineAssignmentError):
        h.assignments.assign(
            P6BaselineRoleAssignment(
                scope=scope(),
                role=BASELINE_ROLE_PROJECT,
                baseline_id=None,
                assigned_at="2026-12-17T09:00:00Z",
                assigned_by="u1",
                source_kind="LIVE",
            ),
            replace=False,
        )
    with pytest.raises(P6BaselineAssignmentError):
        h.assignments.assign(
            P6BaselineRoleAssignment(
                scope=scope(),
                role=BASELINE_ROLE_PROJECT,
                baseline_id="B-1",
                assigned_at="2026-12-17T09:00:00Z",
                assigned_by="u1",
                source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
            ),
            replace=False,
        )
