"""
End-to-end in-process tests for ActivityDissolveAPI and ActivityFillDownAPI.

Tests both services with isolated data in a single transaction, verifying
the complete workflow from activity creation through dissolve/fill down.
"""

import sqlite3
from decimal import Decimal

import pytest

from construction_pm.activity_dissolve_api import ActivityDissolveAPI
from construction_pm.activity_fill_down_api import (
    ActivityFillDownAPI,
    ActivityFillDownFieldNotWritableError,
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
def relationship_repo(connection):
    return SQLiteRelationshipMasterRepository(connection)


@pytest.fixture
def wbs_repo(connection):
    repo = SQLiteWBSMasterRepository(connection)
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
def activity_api(activity_repo, wbs_repo):
    return P6ActivityMasterAPI(
        activity_repo,
        default_project_policy(),
        wbs_repository=wbs_repo,
    )


@pytest.fixture
def relationship_api(relationship_repo):
    return P6RelationshipAPI(relationship_repo, default_project_policy())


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


@pytest.fixture
def fill_down_api(activity_api, activity_repo, connection):
    return ActivityFillDownAPI(
        activity_api=activity_api,
        activity_repository=activity_repo,
        transaction_manager=SQLiteTransactionManager(connection),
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


def test_e2e_services_can_be_instantiated(
    dissolve_api, fill_down_api
):
    """
    End-to-end: verify both services can be instantiated with all dependencies.

    This is a smoke test that verifies the service composition works.
    """
    assert dissolve_api is not None
    assert fill_down_api is not None
    assert dissolve_api.relationship_api is not None
    assert dissolve_api.activity_operation_api is not None
    assert fill_down_api.activity_api is not None


def test_e2e_dissolve_refuses_missing_links(dissolve_api, activity_api, scope, auth):
    """
    End-to-end dissolve refusal: activity without relationships cannot be dissolved.
    """
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)

    with pytest.raises(Exception) as exc_info:
        dissolve_api.dissolve(
            scope,
            "A",
            auth_context=auth,
            idempotency_key="dissolve-A",
            expected_revision=1,
        )
    assert "no predecessor" in str(exc_info.value).lower() or "no successor" in str(exc_info.value).lower()


def test_e2e_fill_down_refuses_non_writable_field(fill_down_api, activity_api, scope, auth):
    """
    End-to-end fill down refusal: non-writable field raises the coded error.

    The call shape is the repaired one (``activity_fill_down_api.py``): each target carries its own
    revision instead of one ``expected_revision`` shared by every row, and there is no
    ``idempotency_key`` because nothing in the store consulted one.
    """
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)

    with pytest.raises(ActivityFillDownFieldNotWritableError) as exc_info:
        fill_down_api.fill_down(
            scope,
            "A",
            "activity_id",  # Not in FILLABLE_FIELDS
            {"B": 1},
            auth_context=auth,
        )
    assert exc_info.value.code == "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE"


def test_e2e_fill_down_fills_a_name_through_the_composed_services(
    fill_down_api, activity_api, activity_repo, scope, auth
):
    """The same door Help describes, walked over the services this file composes for dissolve."""

    activity_api.create(_make_activity(scope, "A1350", "Foundation pour"), auth_context=auth)
    activity_api.create(_make_activity(scope, "A1840", "Row 1840"), auth_context=auth)
    activity_api.create(_make_activity(scope, "A1850", "Row 1850"), auth_context=auth)

    result = fill_down_api.fill_down(
        scope, "A1350", "name", {"A1840": 1, "A1850": 1}, auth_context=auth
    )

    # pages.txt:1863-1864: the value of the first selected row reaches the rows listed after it.
    assert activity_repo.get(scope, "A1840").name == "Foundation pour"
    assert activity_repo.get(scope, "A1850").name == "Foundation pour"
    assert [cell.activity_id for cell in result.cells] == ["A1840", "A1850"]
