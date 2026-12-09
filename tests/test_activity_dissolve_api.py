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
from construction_pm.p6_activity_operations import P6ActivityOperationAPI
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scope import AuthorizationContext, BackendScope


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
    return AuthorizationContext(tenant_id="tenant-1", project_id="project-1", user_id="user-1")


@pytest.fixture
def relationship_api(connection):
    repo = SQLiteRelationshipMasterRepository(connection)
    return P6RelationshipAPI(repo, default_project_policy=None)


@pytest.fixture
def activity_api(connection):
    from construction_pm.activity_master_repository import SQLiteActivityMasterRepository

    repo = SQLiteActivityMasterRepository(connection)
    return P6ActivityMasterAPI(repo, default_project_policy=None)


@pytest.fixture
def activity_operation_api(connection, activity_api):
    return P6ActivityOperationAPI(
        activity_api=activity_api,
        transaction=SQLiteTransactionManager(connection),
        default_project_policy=None,
    )


@pytest.fixture
def dissolve_api(relationship_api, activity_operation_api):
    return ActivityDissolveAPI(
        relationship_api=relationship_api,
        activity_operation_api=activity_operation_api,
    )


def test_dissolve_rewires_predecessors_to_successors(
    dissolve_api, relationship_api, scope, auth
):
    """Happy path: activity B has predecessor A and successor C; dissolve B creates A→C."""
    # Create activities A, B, C.
    activity_api = dissolve_api.activity_operation_api._activity_api
    activity_api.create(
        scope,
        activity_id="A",
        activity_name="Activity A",
        auth_context=auth,
        idempotency_key="create-A",
    )
    activity_api.create(
        scope,
        activity_id="B",
        activity_name="Activity B",
        auth_context=auth,
        idempotency_key="create-B",
    )
    activity_api.create(
        scope,
        activity_id="C",
        activity_name="Activity C",
        auth_context=auth,
        idempotency_key="create-C",
    )

    # Create relationships A→B (FS) and B→C (FS).
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-A-B",
            predecessor_id="A",
            successor_id="B",
            relationship_type=RelationshipType.FS,
        ),
        auth_context=auth,
        expected_revision=1,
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
        expected_revision=1,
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
    activity_api.create(
        scope,
        activity_id="A",
        activity_name="Activity A",
        auth_context=auth,
        idempotency_key="create-A",
    )
    activity_api.create(
        scope,
        activity_id="B",
        activity_name="Activity B",
        auth_context=auth,
        idempotency_key="create-B",
    )

    with pytest.raises(ActivityDissolveRequiresLinksError) as exc_info:
        dissolve_api.dissolve(
            scope,
            "A",
            auth_context=auth,
            idempotency_key="dissolve-A",
            expected_revision=1,
        )
    assert "no predecessor" in str(exc_info.value)


def test_dissolve_refuses_without_successor(dissolve_api, activity_api, scope, auth):
    """Activity with no successor cannot be dissolved (Help 11287-11288)."""
    activity_api.create(
        scope,
        activity_id="A",
        activity_name="Activity A",
        auth_context=auth,
        idempotency_key="create-A",
    )
    activity_api.create(
        scope,
        activity_id="B",
        activity_name="Activity B",
        auth_context=auth,
        idempotency_key="create-B",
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
