"""
Targeted tests for ActivityFillDownAPI (Help v26 pages.txt:1847-1880, 3000, 4837).

Tests the atomic fill down: copy a field value from source to targets.
"""

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.activity_fill_down_api import (
    ActivityFillDownAPI,
    ActivityFillDownFieldNotWritableError,
    ActivityFillDownSourceNotFoundError,
    FILLABLE_FIELDS,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import P6ActivityOperationAPI, ActivityOperationStore
from construction_pm.application.authorization import AuthorizationContext, default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.activity_master_repository import SQLiteActivityMasterRepository, ActivityMaster
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSMaster, WBSParentKind, WBSStatus
from construction_pm.scheduling.time_duration import DurationUnit


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    yield conn
    conn.close()


@pytest.fixture
def scope():
    return BackendScope("tenant-1", "project-1", 1)


@pytest.fixture
def auth():
    return AuthorizationContext(
        tenant_id="tenant-1",
        project_id="project-1",
        user_id="user-1",
        roles=frozenset({"planner"}),
    )


@pytest.fixture
def activity_repo(connection):
    return SQLiteActivityMasterRepository(connection)


@pytest.fixture
def activity_api(activity_repo, wbs_repo):
    # The activity_api needs to see the WBS that was seeded in wbs_repo.
    # Since both use the same connection, the WBS should be visible.
    return P6ActivityMasterAPI(activity_repo, default_project_policy(), wbs_repository=wbs_repo)


@pytest.fixture
def wbs_repo(connection):
    repo = SQLiteWBSMasterRepository(connection)
    # Seed a root WBS so activities can be created.
    repo.save(
        WBSMaster(
            scope=BackendScope("tenant-1", "project-1", 1),
            wbs_id="W-ROOT",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root WBS",
            sequence_number=0,
            status=WBSStatus.ACTIVE,
        )
    )
    return repo


@pytest.fixture
def operation_store(connection):
    store = ActivityOperationStore(connection, placeholder="?")
    store.initialize()
    return store


@pytest.fixture
def activity_operation_api(activity_repo, wbs_repo, operation_store, connection):
    return P6ActivityOperationAPI(
        activity_repository=activity_repo,
        wbs_repository=wbs_repo,
        store=operation_store,
        authorization_policy=default_project_policy(),
        transaction_manager=SQLiteTransactionManager(connection),
    )


@pytest.fixture
def fill_down_api(activity_api, activity_repo):
    return ActivityFillDownAPI(
        activity_api=activity_api,
        activity_repository=activity_repo,
    )


def _make_activity(scope, activity_id, name="Activity", wbs_id="W-ROOT"):
    """Helper to create an ActivityMaster with minimal required fields."""
    return ActivityMaster(
        scope=scope,
        activity_id=activity_id,
        name=name,
        duration_value=Decimal("1"),
        duration_unit=DurationUnit.WORKING_DAY,
        wbs_id=wbs_id,
    )


def test_fill_down_copies_field_to_targets(fill_down_api, activity_api, scope, auth):
    """Happy path: fill down copies source field to all targets."""
    # Create activities A (source), B, C (targets).
    activity_api.create(_make_activity(scope, "A", "Source Activity"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Target B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Target C"), auth_context=auth)

    # Fill down the "name" field from A to B and C.
    result = fill_down_api.fill_down(
        scope,
        source_activity_id="A",
        target_activity_ids=["B", "C"],
        field_name="name",
        auth_context=auth,
        idempotency_key="fill-down-name",
        expected_revision=1,
    )

    assert result.source_activity_id == "A"
    assert result.target_activity_ids == ("B", "C")
    assert result.field_name == "name"
    assert result.project_revision == 2

    # Verify the targets were updated.
    from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
    repo = fill_down_api.activity_repository
    b = repo.get(scope, "B")
    c = repo.get(scope, "C")
    assert b.name == "Source Activity"
    assert c.name == "Source Activity"


def test_fill_down_refuses_non_writable_field(fill_down_api, activity_api, scope, auth):
    """Non-writable field raises ActivityFillDownFieldNotWritableError."""
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)

    with pytest.raises(ActivityFillDownFieldNotWritableError) as exc_info:
        fill_down_api.fill_down(
            scope,
            source_activity_id="A",
            target_activity_ids=["B"],
            field_name="activity_id",  # Not in FILLABLE_FIELDS
            auth_context=auth,
            idempotency_key="fill-down-bad-field",
            expected_revision=1,
        )
    assert "not writable" in str(exc_info.value)


def test_fill_down_refuses_missing_source(fill_down_api, activity_api, scope, auth):
    """Missing source activity raises ActivityFillDownSourceNotFoundError."""
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)

    with pytest.raises(ActivityFillDownSourceNotFoundError) as exc_info:
        fill_down_api.fill_down(
            scope,
            source_activity_id="MISSING",
            target_activity_ids=["B"],
            field_name="name",
            auth_context=auth,
            idempotency_key="fill-down-missing-source",
            expected_revision=1,
        )
    assert "not found" in str(exc_info.value)


def test_fill_down_writable_fields_are_documented():
    """FILLABLE_FIELDS is non-empty and contains expected fields."""
    assert len(FILLABLE_FIELDS) > 0
    assert "name" in FILLABLE_FIELDS
    assert "wbs_id" in FILLABLE_FIELDS
    assert "duration_value" in FILLABLE_FIELDS
