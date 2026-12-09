"""
HTTP-level witness for dissolve and fill down routes.

Tests the actual HTTP routes with real requests, verifying 2xx/4xx responses.
"""

import json
import sqlite3
from decimal import Decimal

import pytest

from construction_pm.activity_dissolve_api import ActivityDissolveAPI
from construction_pm.activity_fill_down_api import ActivityFillDownAPI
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
from construction_pm.http.dissolve_routes import DissolveHttpRoutes, build_dissolve_routes
from construction_pm.http.fill_down_routes import FillDownHttpRoutes, build_fill_down_routes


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
def relationship_api(relationship_repo, activity_repo):
    return P6RelationshipAPI(
        relationship_repo,
        default_project_policy(),
        activity_repository=activity_repo,
    )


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
def fill_down_api(activity_api, activity_repo):
    return ActivityFillDownAPI(
        activity_api=activity_api,
        activity_repository=activity_repo,
    )


@pytest.fixture
def dissolve_routes(dissolve_api):
    return build_dissolve_routes(dissolve_api=dissolve_api)


@pytest.fixture
def fill_down_routes(fill_down_api):
    return build_fill_down_routes(fill_down_api=fill_down_api)


def _make_activity(scope, activity_id, name="Activity", wbs_id="W-ROOT", duration=1):
    """Helper to create an ActivityMaster."""
    return ActivityMaster(
        scope=scope,
        activity_id=activity_id,
        name=name,
        duration_value=Decimal(str(duration)),
        duration_unit=DurationUnit.WORKING_DAY,
        wbs_id=wbs_id,
    )


def test_http_dissolve_happy_path(dissolve_routes, activity_api, relationship_api, scope, auth):
    """HTTP dissolve: 200 OK with rewired relationships."""
    # Setup: A --FS--> B --SS--> C
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Activity C"), auth_context=auth)
    
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-AB",
            predecessor_id="A",
            successor_id="B",
            relationship_type=RelationshipType.FS,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        auth_context=auth,
        expected_revision=0,
    )
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-BC",
            predecessor_id="B",
            successor_id="C",
            relationship_type=RelationshipType.SS,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        auth_context=auth,
        expected_revision=0,
    )
    
    # HTTP request
    body = json.dumps({
        "tenant_id": "tenant-1",
        "project_id": "project-1",
        "project_revision": 1,
        "user_id": "user-1",
        "idempotency_key": "dissolve-B-http",
        "expected_revision": 1,
    }).encode("utf-8")
    
    status, headers, response_body = dissolve_routes.handle(
        "POST",
        "/p6/activities/B/dissolve",
        body=body,
    )
    
    assert status == 200
    response = json.loads(response_body)
    assert response["activity_id"] == "B"
    assert len(response["removed_relationships"]) == 2
    assert len(response["created_relationships"]) == 1
    print("PASS: HTTP dissolve 200 OK")


def test_http_dissolve_not_found(dissolve_routes, scope, auth):
    """HTTP dissolve: 404 for non-existent activity."""
    body = json.dumps({
        "tenant_id": "tenant-1",
        "project_id": "project-1",
        "project_revision": 1,
        "user_id": "user-1",
    }).encode("utf-8")
    
    status, headers, response_body = dissolve_routes.handle(
        "POST",
        "/p6/activities/NONEXISTENT/dissolve",
        body=body,
    )
    
    assert status == 404
    response = json.loads(response_body)
    assert "error" in response
    print("PASS: HTTP dissolve 404 not found")


def test_http_dissolve_requires_links(dissolve_routes, activity_api, scope, auth):
    """HTTP dissolve: 422 for activity without relationships."""
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    
    body = json.dumps({
        "tenant_id": "tenant-1",
        "project_id": "project-1",
        "project_revision": 1,
        "user_id": "user-1",
    }).encode("utf-8")
    
    status, headers, response_body = dissolve_routes.handle(
        "POST",
        "/p6/activities/A/dissolve",
        body=body,
    )
    
    assert status == 422
    response = json.loads(response_body)
    assert "REQUIRES_LINKS" in response["error"]
    print("PASS: HTTP dissolve 422 requires links")


def test_http_fill_down_happy_path(fill_down_routes, activity_api, scope, auth):
    """HTTP fill down: 200 OK with updated targets."""
    activity_api.create(_make_activity(scope, "SRC", "Source Name"), auth_context=auth)
    activity_api.create(_make_activity(scope, "T1", "Target 1"), auth_context=auth)
    activity_api.create(_make_activity(scope, "T2", "Target 2"), auth_context=auth)
    
    body = json.dumps({
        "tenant_id": "tenant-1",
        "project_id": "project-1",
        "project_revision": 1,
        "user_id": "user-1",
        "source_activity_id": "SRC",
        "target_activity_ids": ["T1", "T2"],
        "field_name": "name",
        "idempotency_key": "fill-down-http",
        "expected_revision": 1,
    }).encode("utf-8")
    
    status, headers, response_body = fill_down_routes.handle(
        "POST",
        "/p6/activities/fill-down",
        body=body,
    )
    
    assert status == 200
    response = json.loads(response_body)
    assert response["source_activity_id"] == "SRC"
    assert set(response["target_activity_ids"]) == {"T1", "T2"}
    assert response["field_name"] == "name"
    print("PASS: HTTP fill down 200 OK")


def test_http_fill_down_field_not_writable(fill_down_routes, activity_api, scope, auth):
    """HTTP fill down: 422 for non-writable field."""
    activity_api.create(_make_activity(scope, "SRC", "Source"), auth_context=auth)
    activity_api.create(_make_activity(scope, "T1", "Target"), auth_context=auth)
    
    body = json.dumps({
        "tenant_id": "tenant-1",
        "project_id": "project-1",
        "project_revision": 1,
        "user_id": "user-1",
        "source_activity_id": "SRC",
        "target_activity_ids": ["T1"],
        "field_name": "activity_id",  # Not writable
        "expected_revision": 1,
    }).encode("utf-8")
    
    status, headers, response_body = fill_down_routes.handle(
        "POST",
        "/p6/activities/fill-down",
        body=body,
    )
    
    assert status == 422
    response = json.loads(response_body)
    assert "NOT_WRITABLE" in response["error"]
    print("PASS: HTTP fill down 422 field not writable")


def test_http_fill_down_missing_field(fill_down_routes):
    """HTTP fill down: 400 for missing required field."""
    body = json.dumps({
        "tenant_id": "tenant-1",
        "project_id": "project-1",
    }).encode("utf-8")
    
    status, headers, response_body = fill_down_routes.handle(
        "POST",
        "/p6/activities/fill-down",
        body=body,
    )
    
    assert status == 400
    response = json.loads(response_body)
    assert "MISSING_REQUIRED_FIELD" in response["error"]
    print("PASS: HTTP fill down 400 missing field")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
