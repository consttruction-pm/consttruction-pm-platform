"""
Targeted tests for ActivityDissolveAPI (Help v26 pages.txt:11283-11300).

Tests the atomic dissolve: rewire predecessors to successors, then delete the activity.
"""

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.activity_dissolve_api import (
    ActivityDissolveAPI,
    ActivityDissolveRequiresLinksError,
)
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import P6ActivityOperationAPI, ActivityOperationStore
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.application.authorization import AuthorizationContext, default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.activity_master_repository import SQLiteActivityMasterRepository, ActivityMaster
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSMaster, WBSParentKind, WBSStatus
from construction_pm.scheduling.time_duration import DurationUnit
from decimal import Decimal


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
def relationship_repo(connection):
    return SQLiteRelationshipMasterRepository(connection)


@pytest.fixture
def relationship_api(relationship_repo):
    return P6RelationshipAPI(relationship_repo, default_project_policy())


@pytest.fixture
def activity_repo(connection):
    return SQLiteActivityMasterRepository(connection)


@pytest.fixture
def activity_api(activity_repo):
    return P6ActivityMasterAPI(activity_repo, default_project_policy())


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
def dissolve_api(relationship_api, activity_operation_api, relationship_repo):
    return ActivityDissolveAPI(
        relationship_api=relationship_api,
        activity_operation_api=activity_operation_api,
        relationship_repository=relationship_repo,
    )


def _make_activity(scope, activity_id, name="Activity"):
    """Helper to create an ActivityMaster with minimal required fields."""
    return ActivityMaster(
        scope=scope,
        activity_id=activity_id,
        name=name,
        duration_value=Decimal("1"),
        duration_unit=DurationUnit.WORKING_DAY,
        wbs_id="W-ROOT",
    )


def test_dissolve_rewires_predecessors_to_successors(
    dissolve_api, relationship_api, activity_api, scope, auth
):
    """Happy path: activity B has predecessor A and successor C; dissolve B creates A→C."""
    # Create activities A, B, C.
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Activity C"), auth_context=auth)

    # Create relationships A→B (FS) and B→C (FS).
    # For new relationships, expected_revision=0 (or None).
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-A-B",
            predecessor_id="A",
            successor_id="B",
            relationship_type=RelationshipType.FS,
        ),
        auth_context=auth,
        expected_revision=0,
    )
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-B-C",
            predecessor_id="B",
            successor_id="C",
            relationship_type=RelationshipType.FS,
        ),
        auth_context=auth,
        expected_revision=0,
    )

    # Dissolve B.
    result = dissolve_api.dissolve(
        scope,
        "B",
        auth_context=auth,
        idempotency_key="dissolve-B",
        expected_revision=1,
    )

    assert result.activity_id == "B"
    assert len(result.created_relationships) == 1
    assert len(result.removed_relationships) == 2
    assert result.project_revision == 2


def test_dissolve_refuses_without_predecessor(dissolve_api, activity_api, scope, auth):
    """Activity with no predecessor cannot be dissolved (Help 11287-11288)."""
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)

    with pytest.raises(ActivityDissolveRequiresLinksError) as exc_info:
        dissolve_api.dissolve(
            scope,
            "A",
            auth_context=auth,
            idempotency_key="dissolve-A",
            expected_revision=1,
        )
    assert "no predecessor" in str(exc_info.value)


def test_dissolve_refuses_without_successor(dissolve_api, activity_api, relationship_api, scope, auth):
    """Activity with no successor cannot be dissolved (Help 11287-11288)."""
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)

    # Create relationship A→B so B has a predecessor but no successor.
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-A-B",
            predecessor_id="A",
            successor_id="B",
            relationship_type=RelationshipType.FS,
        ),
        auth_context=auth,
        expected_revision=0,
    )

    with pytest.raises(ActivityDissolveRequiresLinksError) as exc_info:
        dissolve_api.dissolve(
            scope,
            "B",
            auth_context=auth,
            idempotency_key="dissolve-B",
            expected_revision=1,
        )
    assert "no successor" in str(exc_info.value)
