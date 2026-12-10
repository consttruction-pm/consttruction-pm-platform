"""Create test database with real project data for MCP integration testing."""
import sqlite3
import hashlib
import json
from datetime import datetime
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleInput
from construction_pm.scheduling.calculation_context import CalculationContext


def create_test_database(db_path: str) -> None:
    """Create a test database with project data and snapshots."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    
    # Create repositories (they create their own schemas in __init__)
    from construction_pm.schedule_input_snapshot_repository import SQLiteScheduleInputSnapshotRepository
    repo = SQLiteScheduleInputSnapshotRepository(conn)
    
    from construction_pm.ai_action_activity_tools import SQLiteAIActionExecutionIdempotencyStore
    idem_store = SQLiteAIActionExecutionIdempotencyStore(conn)
    
    from construction_pm.backend_p0.transactions import SQLiteTransactionManager
    tx_mgr = SQLiteTransactionManager(conn)
    
    # Create test project data
    project_id = "test-project-cmp01"
    tenant_id = "default"
    
    # Revision 0: Baseline (3 activities)
    activities_rev0 = {
        "activities": [
            {"id": "ACT-001", "name": "Foundation", "original_duration": 10, "start_date": "2026-01-01"},
            {"id": "ACT-002", "name": "Framing", "original_duration": 15, "start_date": "2026-01-11"},
            {"id": "ACT-003", "name": "Roofing", "original_duration": 8, "start_date": "2026-01-26"},
        ]
    }
    
    # Revision 1: Modified (durations changed, dates shifted)
    activities_rev1 = {
        "activities": [
            {"id": "ACT-001", "name": "Foundation", "original_duration": 12, "start_date": "2026-01-01"},
            {"id": "ACT-002", "name": "Framing", "original_duration": 18, "start_date": "2026-01-13"},
            {"id": "ACT-003", "name": "Roofing", "original_duration": 10, "start_date": "2026-01-31"},
        ]
    }
    
    # Create snapshots using the proper API
    scope_rev0 = BackendScope(
        tenant_id=tenant_id,
        project_id=project_id,
        project_revision=0,
    )
    
    scope_rev1 = BackendScope(
        tenant_id=tenant_id,
        project_id=project_id,
        project_revision=1,
    )
    
    # Build schedule inputs
    schedule_input_rev0 = AuthoritativeScheduleInput(
        tenant_id=tenant_id,
        project_id=project_id,
        project_revision=0,
        activities=activities_rev0["activities"],
        relationships=[],
        calendars=[],
    )
    
    schedule_input_rev1 = AuthoritativeScheduleInput(
        tenant_id=tenant_id,
        project_id=project_id,
        project_revision=1,
        activities=activities_rev1["activities"],
        relationships=[],
        calendars=[],
    )
    
    context_rev0 = CalculationContext(
        tenant_id=tenant_id,
        project_id=project_id,
        project_version=0,
    )
    
    context_rev1 = CalculationContext(
        tenant_id=tenant_id,
        project_id=project_id,
        project_version=1,
    )
    
    # Build and save snapshots
    snapshot_rev0 = build_snapshot(
        schedule_input=schedule_input_rev0,
        context=context_rev0,
        created_at=datetime.utcnow(),
    )
    
    snapshot_rev1 = build_snapshot(
        schedule_input=schedule_input_rev1,
        context=context_rev1,
        created_at=datetime.utcnow(),
    )
    
    repo.save(snapshot_rev0)
    repo.save(snapshot_rev1)
    
    conn.commit()
    conn.close()
    
    print(f"Test database created: {db_path}")
    print(f"Project: {project_id}")
    print(f"Revision 0: 3 activities (baseline)")
    print(f"Revision 1: 3 activities (modified)")
    print(f"Snapshot IDs: {snapshot_rev0.snapshot_id}, {snapshot_rev1.snapshot_id}")


if __name__ == "__main__":
    import sys
    db_path = sys.argv[1] if len(sys.argv) > 1 else "test_mcp_integration.db"
    create_test_database(db_path)
