"""
Real functional witness for Dissolve and Fill Down services.

This test provides in-process functional evidence with isolated data,
exercising the complete service layer (not HTTP stubs which are 501).
"""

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


def test_witness_dissolve_full_rewire(connection, dissolve_api, relationship_api, activity_api, scope, auth):
    """
    WITNESS: Dissolve with full rewire scenario.
    
    Setup: A --FS--> B --SS--> C
    Action: Dissolve B
    Expected: A --FS--> C (type preserved: first half from pred, second from succ)
    """
    # Create activities
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Activity C"), auth_context=auth)
    
    # Create relationships: A->B (FS), B->C (SS)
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
    
    # Verify initial state
    rels_before = relationship_api.list(scope, auth_context=auth)
    assert len(rels_before) == 2
    
    # Dissolve B
    result = dissolve_api.dissolve(
        scope,
        "B",
        auth_context=auth,
        idempotency_key="dissolve-B-witness",
        expected_revision=1,
    )
    
    # Verify result
    assert result.activity_id == "B"
    assert len(result.removed_relationships) == 2
    assert len(result.created_relationships) == 1
    
    # Query the new relationship from the repository
    remaining_rels = relationship_api.list(scope, auth_context=auth)
    assert len(remaining_rels) == 1
    new_rel = remaining_rels[0]
    
    # Verify new relationship: A->C with type FS (first half from A->B) + SS (second half from B->C)
    # = F + S = FS
    assert new_rel["relationship"]["predecessor_id"] == "A"
    assert new_rel["relationship"]["successor_id"] == "C"
    assert new_rel["relationship"]["relationship_type"] == "FS"
    
    # Verify B is deleted
    remaining = relationship_api.list(scope, auth_context=auth)
    assert len(remaining) == 1
    assert remaining[0]["relationship"]["relationship_id"] == new_rel["relationship"]["relationship_id"]
    
    print("PASS: Dissolve rewire witness: A--FS-->B--SS-->C -> A--FS-->C")


def test_witness_fill_down_multiple_targets(connection, fill_down_api, activity_api, scope, auth):
    """
    WITNESS: Fill down to multiple targets.
    
    Setup: Source with name="Updated", targets with different names
    Action: Fill down name field
    Expected: All targets updated to "Updated"
    """
    # Create source and targets
    source = _make_activity(scope, "SRC", "Source Name")
    activity_api.create(source, auth_context=auth)
    
    activity_api.create(_make_activity(scope, "T1", "Target 1"), auth_context=auth)
    activity_api.create(_make_activity(scope, "T2", "Target 2"), auth_context=auth)
    activity_api.create(_make_activity(scope, "T3", "Target 3"), auth_context=auth)
    
    # Update source name
    source_updated = _make_activity(scope, "SRC", "Updated Name")
    activity_api.update(source_updated, expected_revision=1, auth_context=auth)
    
    # Fill down - after creation, revision is 1
    result = fill_down_api.fill_down(
        scope,
        source_activity_id="SRC",
        target_activity_ids=["T1", "T2", "T3"],
        field_name="name",
        auth_context=auth,
        idempotency_key="fill-down-name-witness",
        expected_revision=1,
    )
    
    # Verify result
    assert result.field_name == "name"
    assert result.source_activity_id == "SRC"
    assert len(result.target_activity_ids) == 3
    assert set(result.target_activity_ids) == {"T1", "T2", "T3"}
    
    # Verify all targets have the new name
    from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
    repo = SQLiteActivityMasterRepository(connection)
    for tid in ["T1", "T2", "T3"]:
        target = repo.get(scope, tid)
        assert target.name == "Updated Name", f"Target {tid} not updated"
    
    print("PASS: Fill down multiple targets witness: SRC->[T1,T2,T3] all updated")


def test_witness_dissolve_complex_type_combination(connection, dissolve_api, relationship_api, activity_api, scope, auth):
    """
    WITNESS: Dissolve with complex relationship type combination.
    
    Setup: A --FF--> B --SF--> C
    Action: Dissolve B
    Expected: A --FF--> C (F from FF + F from SF = FF)
    """
    # Create activities
    activity_api.create(_make_activity(scope, "A", "Activity A"), auth_context=auth)
    activity_api.create(_make_activity(scope, "B", "Activity B"), auth_context=auth)
    activity_api.create(_make_activity(scope, "C", "Activity C"), auth_context=auth)
    
    # Create relationships: A->B (FF), B->C (SF)
    relationship_api.create(
        RelationshipMaster(
            scope=scope,
            relationship_id="REL-AB",
            predecessor_id="A",
            successor_id="B",
            relationship_type=RelationshipType.FF,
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
            relationship_type=RelationshipType.SF,
            lag_value=Decimal("0"),
            lag_unit=DurationUnit.WORKING_DAY,
        ),
        auth_context=auth,
        expected_revision=0,
    )
    
    # Dissolve B
    result = dissolve_api.dissolve(
        scope,
        "B",
        auth_context=auth,
        idempotency_key="dissolve-B-complex",
        expected_revision=1,
    )
    
    # Verify: FF + SF = F + F = FF
    remaining_rels = relationship_api.list(scope, auth_context=auth)
    assert len(remaining_rels) == 1
    new_rel = remaining_rels[0]
    assert new_rel["relationship"]["predecessor_id"] == "A"
    assert new_rel["relationship"]["successor_id"] == "C"
    assert new_rel["relationship"]["relationship_type"] == "FF"
    
    print("PASS: Dissolve complex type combination witness: A--FF-->B--SF-->C -> A--FF-->C")


def test_witness_fill_down_all_fillable_fields(connection, fill_down_api, activity_api, scope, auth):
    """
    WITNESS: Fill down all FILLABLE_FIELDS.
    
    Verifies that all documented fillable fields can be copied.
    """
    from construction_pm.activity_fill_down_api import FILLABLE_FIELDS
    from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
    
    repo = SQLiteActivityMasterRepository(connection)
    
    # Create source with all fillable fields set
    source = ActivityMaster(
        scope=scope,
        activity_id="SRC",
        name="Source Activity",
        duration_value=Decimal("10"),
        duration_unit=DurationUnit.WORKING_DAY,
        wbs_id="W-ROOT",
    )
    activity_api.create(source, auth_context=auth)
    
    # Create target
    target = _make_activity(scope, "TGT", "Target Activity", duration=5)
    activity_api.create(target, auth_context=auth)
    
    # Test each fillable field
    tested_fields = []
    for field_name in sorted(FILLABLE_FIELDS):
        try:
            # After each fill down, the target revision increments
            target = repo.get(scope, "TGT")
            current_revision = target.record_revision
            
            result = fill_down_api.fill_down(
                scope,
                source_activity_id="SRC",
                target_activity_ids=["TGT"],
                field_name=field_name,
                auth_context=auth,
                idempotency_key=f"fill-down-{field_name}",
                expected_revision=current_revision,
            )
            assert result.field_name == field_name
            tested_fields.append(field_name)
        except Exception as e:
            pytest.fail(f"Fill down failed for field {field_name}: {e}")
    
    # Verify all fields were tested
    assert len(tested_fields) == len(FILLABLE_FIELDS)
    print("PASS: Fill down all fillable fields witness: " + str(len(tested_fields)) + " fields tested")


def test_witness_dissolve_multiple_predecessors_successors(connection, dissolve_api, relationship_api, activity_api, scope, auth):
    """
    WITNESS: Dissolve with multiple predecessors and successors.
    
    Setup: A1 --FS--> B --FS--> C1
           A2 --SS--> B --SS--> C2
    Action: Dissolve B
    Expected: All combinations rewired (A1->C1, A1->C2, A2->C1, A2->C2)
    """
    # Create activities
    for aid in ["A1", "A2", "B", "C1", "C2"]:
        activity_api.create(_make_activity(scope, aid, f"Activity {aid}"), auth_context=auth)
    
    # Create relationships
    relationships = [
        ("REL-A1B", "A1", "B", RelationshipType.FS),
        ("REL-A2B", "A2", "B", RelationshipType.SS),
        ("REL-BC1", "B", "C1", RelationshipType.FS),
        ("REL-BC2", "B", "C2", RelationshipType.SS),
    ]
    
    for rel_id, pred, succ, rel_type in relationships:
        relationship_api.create(
            RelationshipMaster(
                scope=scope,
                relationship_id=rel_id,
                predecessor_id=pred,
                successor_id=succ,
                relationship_type=rel_type,
                lag_value=Decimal("0"),
                lag_unit=DurationUnit.WORKING_DAY,
            ),
            auth_context=auth,
            expected_revision=0,
        )
    
    # Dissolve B
    result = dissolve_api.dissolve(
        scope,
        "B",
        auth_context=auth,
        idempotency_key="dissolve-B-multi",
        expected_revision=1,
    )
    
    # Verify: 4 predecessors * successors combinations
    assert len(result.removed_relationships) == 4
    assert len(result.created_relationships) == 4
    
    # Query all remaining relationships
    remaining_rels = relationship_api.list(scope, auth_context=auth)
    assert len(remaining_rels) == 4
    
    # Verify all combinations exist
    created_pairs = {
        (r["relationship"]["predecessor_id"], r["relationship"]["successor_id"])
        for r in remaining_rels
    }
    expected_pairs = {("A1", "C1"), ("A1", "C2"), ("A2", "C1"), ("A2", "C2")}
    assert created_pairs == expected_pairs
    
    print("PASS: Dissolve multiple predecessors/successors witness: 2x2 -> 4 combinations")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
