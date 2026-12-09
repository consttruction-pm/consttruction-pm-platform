"""Tests for AI action relationship tools — Stage 1.5 Product Capabilities."""
from __future__ import annotations

import json
import sqlite3
from decimal import Decimal
from unittest import TestCase

from src.construction_pm.ai_action_relationship_tools import (
    AIActionExecutionIdempotencyStore,
    build_relationship_create_tool,
)
from src.construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeContext,
    AIActionRuntimeError,
    SQLiteAIActionRuntimeStore,
)
from src.construction_pm.application.authorization import (
    AuthorizationContext,
    InMemoryAuthorizationPolicy,
    Permission,
    Principal,
)
from src.construction_pm.backend_p0.models import BackendScope
from src.construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from src.construction_pm.p6_relationship_api import P6RelationshipAPI
from src.construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from src.construction_pm.scheduling.relationships import RelationshipType
from src.construction_pm.scheduling.time_duration import DurationUnit


def _new_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _seed_activity(conn: sqlite3.Connection, *, tenant_id: str, project_id: str, activity_id: str, revision: int = 1) -> None:
    conn.execute(
        "INSERT INTO wbs_master (tenant_id, project_id, wbs_id, name, project_revision) VALUES (?, ?, ?, ?, ?)",
        (tenant_id, project_id, "WBS-1", "Root WBS", revision),
    )
    conn.execute(
        "INSERT INTO activity_master (tenant_id, project_id, activity_id, name, duration_value, duration_unit, wbs_id, project_revision) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (tenant_id, project_id, activity_id, f"Activity {activity_id}", Decimal("8"), "working_day", "WBS-1", revision),
    )


class RelationshipCreateToolTests(TestCase):
    def setUp(self) -> None:
        self.conn = _new_connection()
        # Initialize schema
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS wbs_master (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                wbs_id TEXT NOT NULL,
                name TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                PRIMARY KEY (tenant_id, project_id, wbs_id)
            );
            CREATE TABLE IF NOT EXISTS activity_master (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                activity_id TEXT NOT NULL,
                name TEXT NOT NULL,
                duration_value TEXT NOT NULL,
                duration_unit TEXT NOT NULL,
                wbs_id TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                PRIMARY KEY (tenant_id, project_id, activity_id)
            );
            CREATE TABLE IF NOT EXISTS relationship_master (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                relationship_id TEXT NOT NULL,
                predecessor_id TEXT NOT NULL,
                successor_id TEXT NOT NULL,
                relationship_type TEXT NOT NULL,
                lag_value TEXT NOT NULL,
                lag_unit TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                record_revision INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (tenant_id, project_id, relationship_id)
            );
        """)

        self.tenant_id = "tenant-1"
        self.project_id = "project-1"
        self.revision = "1"

        # Seed activities
        _seed_activity(self.conn, tenant_id=self.tenant_id, project_id=self.project_id, activity_id="A1000", revision=1)
        _seed_activity(self.conn, tenant_id=self.tenant_id, project_id=self.project_id, activity_id="A1010", revision=1)

        # Build repositories and APIs
        rel_repo = SQLiteRelationshipMasterRepository(self.conn)
        policy = InMemoryAuthorizationPolicy(grants={
            (self.tenant_id, self.project_id): {Permission.PROJECT_WRITE},
        })
        self.rel_api = P6RelationshipAPI(
            repository=rel_repo,
            authorization_policy=policy,
        )

        self.idempotency_store = AIActionExecutionIdempotencyStore(self.conn, placeholder="?")
        self.tool = build_relationship_create_tool(
            relationship_api=self.rel_api,
            idempotency_store=self.idempotency_store,
            transaction_manager=self.conn,
        )

        self.runtime_store = SQLiteAIActionRuntimeStore(self.conn, initialize=True)
        self.runtime = AIActionRuntime(
            store=self.runtime_store,
            tools=[self.tool],
        )

        self.context = AIActionRuntimeContext(
            tenant_id=self.tenant_id,
            project_id=self.project_id,
            subject_id="user-1",
            project_revision_id=self.revision,
        )
        self.auth = AuthorizationContext(
            principal=Principal(subject_id="user-1", tenant_id=self.tenant_id),
        )

    def test_create_fs_relationship_success(self) -> None:
        """Test creating a basic FS relationship."""
        proposal = self.runtime.propose(
            context=self.context,
            tool_name="relationship.create",
            payload={
                "relationship_id": "REL-1",
                "predecessor_id": "A1000",
                "successor_id": "A1010",
            },
        )
        self.runtime.decide(self.context, proposal.proposal_id, approved=True)
        result = self.runtime.execute(self.context, proposal.proposal_id, auth=self.auth)

        self.assertEqual(result["relationship_id"], "REL-1")
        self.assertEqual(result["predecessor_id"], "A1000")
        self.assertEqual(result["successor_id"], "A1010")
        self.assertEqual(result["relationship_type"], "FS")

    def test_create_ss_relationship_with_lag(self) -> None:
        """Test creating SS relationship with lag."""
        proposal = self.runtime.propose(
            context=self.context,
            tool_name="relationship.create",
            payload={
                "relationship_id": "REL-2",
                "predecessor_id": "A1000",
                "successor_id": "A1010",
                "relationship_type": "SS",
                "lag_value": 5,
                "lag_unit": "working_day",
            },
        )
        self.runtime.decide(self.context, proposal.proposal_id, approved=True)
        result = self.runtime.execute(self.context, proposal.proposal_id, auth=self.auth)

        self.assertEqual(result["relationship_type"], "SS")
        self.assertEqual(result["lag_value"], "5")
        self.assertEqual(result["lag_unit"], "working_day")

    def test_reject_self_relationship(self) -> None:
        """Test that self-relationships are rejected."""
        with self.assertRaises(ValueError) as ctx:
            self.runtime.propose(
                context=self.context,
                tool_name="relationship.create",
                payload={
                    "relationship_id": "REL-SELF",
                    "predecessor_id": "A1000",
                    "successor_id": "A1000",  # Same as predecessor
                },
            )
        self.assertIn("SELF_RELATIONSHIP", str(ctx.exception))

    def test_reject_missing_activity(self) -> None:
        """Test that relationships referencing non-existent activities are rejected."""
        with self.assertRaises(AIActionRuntimeError) as ctx:
            self.runtime.propose(
                context=self.context,
                tool_name="relationship.create",
                payload={
                    "relationship_id": "REL-MISSING",
                    "predecessor_id": "A1000",
                    "successor_id": "A9999",  # Does not exist
                },
            )
        self.assertIn("ACTIVITY_INVALID", str(ctx.exception))

    def test_reject_invalid_relationship_type(self) -> None:
        """Test that invalid relationship types are rejected."""
        with self.assertRaises(ValueError) as ctx:
            self.runtime.propose(
                context=self.context,
                tool_name="relationship.create",
                payload={
                    "relationship_id": "REL-TYPE",
                    "predecessor_id": "A1000",
                    "successor_id": "A1010",
                    "relationship_type": "XX",  # Invalid type
                },
            )
        self.assertIn("TYPE_INVALID", str(ctx.exception))

    def test_idempotency_key_prevents_duplicate_execution(self) -> None:
        """Test that the same idempotency key returns the same result."""
        proposal = self.runtime.propose(
            context=self.context,
            tool_name="relationship.create",
            payload={
                "relationship_id": "REL-IDEM",
                "predecessor_id": "A1000",
                "successor_id": "A1010",
            },
            idempotency_key="idem-key-1",
        )
        self.runtime.decide(self.context, proposal.proposal_id, approved=True)

        # First execution
        result1 = self.runtime.execute(
            self.context, proposal.proposal_id, auth=self.auth, idempotency_key="idem-key-1"
        )

        # Second execution with same idempotency key should return same result
        result2 = self.runtime.execute(
            self.context, proposal.proposal_id, auth=self.auth, idempotency_key="idem-key-1"
        )

        self.assertEqual(result1["relationship_id"], result2["relationship_id"])
