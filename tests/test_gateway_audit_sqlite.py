"""The Gateway audit trail on SQLite is durable, scoped and append-only.

§12 requires every capability invocation to be attributable after the fact and
§18 requires that audit to be read back. The MCP/STDIO path runs on the same
SQLite file as the rest of the local platform, so the record has to survive the
process and resist rewriting by whoever holds the file. The read API mirrors
``PostgresAIGatewayStore.read_audit`` exactly, so a deployment that moves to the
canonical backend keeps asking the same question.
"""
from __future__ import annotations

import json
import sqlite3

import pytest

from construction_pm.ai_gateway import AIGatewayError, GatewayPrincipal
from construction_pm.gateway_audit_sqlite import AUDIT_TABLE, SQLiteGatewayAuditSink


def _principal(**overrides) -> GatewayPrincipal:
    values = {
        "subject_id": "user-1",
        "tenant_id": "tenant-1",
        "roles": ("planner",),
        "project_id": "project-1",
        "revision_id": "3",
    }
    values.update(overrides)
    return GatewayPrincipal(**values)


def _read(sink, capability_id, **overrides):
    """One scope read, with the personal-context defaults this path records under."""
    args = {
        "tenant_id": "tenant-1",
        "organization_id": None,
        "subject_id": "user-1",
        "capability_id": capability_id,
        "project_id": "project-1",
    }
    args.update(overrides)
    return sink.read_audit(**args)


@pytest.fixture(name="sink")
def _sink_fixture():
    conn = sqlite3.connect(":memory:")
    audit = SQLiteGatewayAuditSink(conn)
    audit.initialize()
    return audit


class TestRecording:
    def test_initialize_is_idempotent(self, sink):
        sink.initialize()
        sink.record(
            principal=_principal(),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_started",
            metadata={"host": "mcp"},
        )
        assert len(_read(sink, "form_read")) == 1

    def test_record_then_read_back_keeps_scope_and_metadata(self, sink):
        sink.record(
            principal=_principal(),
            capability_id="form_report_export",
            version="1.0",
            event_type="invocation_succeeded",
            metadata={"host": "mcp", "output_keys": ["download"], "bytes": 2048},
        )
        events = _read(sink, "form_report_export")
        assert [event["metadata"] for event in events] == [
            {"host": "mcp", "output_keys": ["download"], "bytes": 2048}
        ]
        assert events[0]["version"] == "1.0"
        assert events[0]["event_type"] == "invocation_succeeded"
        assert events[0]["audit_id"].startswith("gateway-audit-")
        assert events[0]["happened_at"].endswith("+00:00")

    def test_decimal_metadata_is_stored_as_a_string(self, sink):
        # ``default=str`` keeps a Decimal progress figure attributable instead of
        # losing the row, and the strict encoder still rejects a non-finite value.
        from decimal import Decimal

        sink.record(
            principal=_principal(),
            capability_id="form_report_summarize",
            version="1.0",
            event_type="invocation_succeeded",
            metadata={"cvpi": Decimal("0.87")},
        )
        assert [event["metadata"] for event in _read(sink, "form_report_summarize")] == [
            {"cvpi": "0.87"}
        ]

    def test_events_survive_the_connection_when_the_file_is_reopened(self, tmp_path):
        # The in-memory sink this replaced lost the trail when the process exited,
        # so durability against a fresh handle is the behaviour under test.
        db_path = str(tmp_path / "cubi-audit.db")
        first = SQLiteGatewayAuditSink(sqlite3.connect(db_path))
        first.initialize()
        first.record(
            principal=_principal(),
            capability_id="form_create",
            version="1.0",
            event_type="invocation_succeeded",
            metadata={"host": "mcp"},
        )
        second = SQLiteGatewayAuditSink(sqlite3.connect(db_path))
        second.initialize()
        assert [event["metadata"] for event in _read(second, "form_create")] == [
            {"host": "mcp"}
        ]

    def test_read_is_scoped_to_one_principal_and_capability(self, sink):
        sink.record(
            principal=_principal(),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_succeeded",
            metadata={},
        )
        sink.record(
            principal=_principal(subject_id="user-2"),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_succeeded",
            metadata={},
        )
        sink.record(
            principal=_principal(),
            capability_id="form_publish",
            version="1.0",
            event_type="invocation_denied",
            metadata={},
        )
        mine = _read(sink, "form_read")
        assert [event["event_type"] for event in mine] == ["invocation_succeeded"]
        assert len(_read(sink, "form_publish")) == 1

    def test_read_matches_one_project_and_one_organization_exactly(self, sink):
        sink.record(
            principal=_principal(project_id="project-1"),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_started",
            metadata={},
        )
        sink.record(
            principal=_principal(project_id="project-2"),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_denied",
            metadata={},
        )
        sink.record(
            # A personal-context session records with no project and no
            # organization; it must not answer a project-scoped query.
            principal=_principal(project_id=None),
            capability_id="form_read",
            version="1.0",
            event_type="discovery",
            metadata={},
        )
        sink.record(
            principal=_principal(
                project_id=None, organization_id="org-1", active_context="organization"
            ),
            capability_id="form_read",
            version="1.0",
            event_type="organization_discovery",
            metadata={},
        )
        assert [
            event["event_type"] for event in _read(sink, "form_read")
        ] == ["invocation_started"]
        assert [
            event["event_type"] for event in _read(sink, "form_read", project_id="project-2")
        ] == ["invocation_denied"]
        assert [
            event["event_type"]
            for event in _read(sink, "form_read", project_id=None, organization_id=None)
        ] == ["discovery"]
        assert [
            event["event_type"]
            for event in _read(sink, "form_read", project_id=None, organization_id="org-1")
        ] == ["organization_discovery"]
        assert _read(sink, "form_read", project_id="project-9") == ()

    def test_read_returns_oldest_first_and_honours_the_limit(self, sink):
        for index in range(5):
            sink.record(
                principal=_principal(),
                capability_id="form_list",
                version="1.0",
                event_type=f"event-{index}",
                metadata={"index": index},
            )
        events = _read(sink, "form_list", limit=2)
        assert [event["metadata"]["index"] for event in events] == [0, 1]


class TestRefusals:
    def test_unauthenticated_principal_is_refused(self, sink):
        with pytest.raises(AIGatewayError) as excinfo:
            sink.record(
                principal=_principal(subject_id="  "),
                capability_id="form_read",
                version="1.0",
                event_type="invocation_started",
                metadata={},
            )
        assert excinfo.value.code == "GATEWAY_PRINCIPAL_INVALID"

    def test_blank_event_type_is_refused(self, sink):
        with pytest.raises(AIGatewayError) as excinfo:
            sink.record(
                principal=_principal(),
                capability_id="form_read",
                version="1.0",
                event_type="   ",
                metadata={},
            )
        assert excinfo.value.code == "GATEWAY_AUDIT_EVENT_INVALID"

    @pytest.mark.parametrize("metadata", [None, "text", 7])
    def test_non_object_metadata_is_refused(self, sink, metadata):
        with pytest.raises(AIGatewayError) as excinfo:
            sink.record(
                principal=_principal(),
                capability_id="form_read",
                version="1.0",
                event_type="invocation_started",
                metadata=metadata,
            )
        assert excinfo.value.code == "GATEWAY_AUDIT_METADATA_INVALID"
        assert _read(sink, "form_read") == ()

    @pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_metadata_is_refused(self, sink, value):
        # A strict JSON writer must be able to parse what the audit holds, so the
        # row is refused rather than stored with a token no other tool accepts.
        with pytest.raises(AIGatewayError) as excinfo:
            sink.record(
                principal=_principal(),
                capability_id="form_read",
                version="1.0",
                event_type="invocation_started",
                metadata={"measure": value},
            )
        assert excinfo.value.code == "GATEWAY_AUDIT_METADATA_INVALID"
        assert _read(sink, "form_read") == ()

    @pytest.mark.parametrize("limit", [0, -1, 501, True, "10", None])
    def test_read_limit_is_validated(self, sink, limit):
        with pytest.raises(AIGatewayError) as excinfo:
            _read(sink, "form_read", limit=limit)
        assert excinfo.value.code == "GATEWAY_AUDIT_LIMIT_INVALID"

    @pytest.mark.parametrize("blank", ["tenant_id", "subject_id", "capability_id"])
    def test_read_needs_a_full_scope(self, sink, blank):
        args = {
            "tenant_id": "tenant-1",
            "organization_id": None,
            "subject_id": "user-1",
            "capability_id": "form_read",
        }
        args[blank] = "  "
        with pytest.raises(AIGatewayError) as excinfo:
            sink.read_audit(**args)
        assert excinfo.value.code == "GATEWAY_AUDIT_SCOPE_INVALID"


class TestAppendOnly:
    def test_update_is_refused(self, sink):
        sink.record(
            principal=_principal(),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_succeeded",
            metadata={"host": "mcp"},
        )
        with pytest.raises(sqlite3.IntegrityError) as excinfo:
            sink.connection.execute(
                f"UPDATE {AUDIT_TABLE} SET event_type = 'invocation_denied'"
            )
        assert "append-only" in str(excinfo.value)

    def test_delete_is_refused(self, sink):
        sink.record(
            principal=_principal(),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_succeeded",
            metadata={"host": "mcp"},
        )
        with pytest.raises(sqlite3.IntegrityError) as excinfo:
            sink.connection.execute(f"DELETE FROM {AUDIT_TABLE}")
        assert "append-only" in str(excinfo.value)
        assert len(_read(sink, "form_read")) == 1

    def test_metadata_is_stored_as_json_text_with_the_trusted_scope(self, sink):
        sink.record(
            principal=_principal(),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_started",
            metadata={"host": "mcp"},
        )
        row = sink.connection.execute(
            f"SELECT metadata_json, project_id, revision_id, tenant_id, subject_id"
            f" FROM {AUDIT_TABLE}"
        ).fetchone()
        assert json.loads(row[0]) == {"host": "mcp"}
        assert row[1:] == ("project-1", "3", "tenant-1", "user-1")

    def test_a_second_sink_on_the_same_connection_shares_the_trail(self, sink):
        sink.record(
            principal=_principal(),
            capability_id="form_read",
            version="1.0",
            event_type="invocation_succeeded",
            metadata={},
        )
        other = SQLiteGatewayAuditSink(sink.connection)
        assert len(_read(other, "form_read")) == 1
