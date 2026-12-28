"""The Gateway audit trail on SQLite is durable, scoped and append-only.

§12 requires every capability invocation to be attributable after the fact and
§18 requires that audit to be read back. The MCP/STDIO path runs on the same
SQLite file as the rest of the local platform, so the record has to survive the
process and resist rewriting by whoever holds the file. The read API mirrors
``PostgresAIGatewayStore.read_audit`` exactly, so a deployment that moves to the
canonical backend keeps asking the same question.

The second half of this sink is the write-idempotency journal. Without one the
Gateway answers ``GATEWAY_DURABLE_IDEMPOTENCY_UNAVAILABLE`` for every capability
whose contract carries a side effect, which left the connector able to list the
form tools and unable to run one; these tests pin the claim/replay rules against
the same behaviours ``tests/integration/test_ai_gateway_postgres.py`` checks.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.ai_gateway import (
    AIGatewayError,
    CapabilityContract,
    CapabilityRegistry,
    GatewayPrincipal,
    UniversalCapabilityGateway,
)
from construction_pm.gateway_audit_sqlite import (
    AUDIT_TABLE,
    IDEMPOTENCY_TABLE,
    SQLiteGatewayAuditSink,
)


NOW = datetime(2026, 12, 10, 8, 0, tzinfo=timezone.utc)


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


def _contract(**overrides) -> CapabilityContract:
    """A write contract shaped the way the Gateway requires a side effect to be."""

    values = {
        "capability_id": "form.create",
        "version": "1.0",
        "title": "Create a draft form",
        "description": "Proposes a draft form template for human review.",
        "permission": "form.create",
        "scope": "tenant/project/revision",
        "service_binding": "ai_action_runtime.propose:form.create",
        "side_effect": "write",
        "approval_mode": "human",
        "idempotent": True,
        "revision_required": True,
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
            "additionalProperties": False,
        },
        "output_schema": {
            "type": "object",
            "properties": {"proposal_id": {"type": "string"}},
            "required": ["proposal_id"],
            "additionalProperties": False,
        },
        "supported_hosts": ("internal", "qoder"),
    }
    values.update(overrides)
    return CapabilityContract(**values)


class _Granted:
    """Authorization is not what this file is about; the journal rules are."""

    def __init__(self) -> None:
        self.questions: list[str] = []

    def allowed(self, principal, contract) -> bool:
        self.questions.append(contract.capability_id)
        return True


def _begin(sink, *, key="claim-1", principal=None, contract=None, payload=None, **kwargs):
    return sink.begin_invocation(
        principal or _principal(),
        contract or _contract(),
        idempotency_key=key,
        payload={"name": "Foundation"} if payload is None else payload,
        **kwargs,
    )


def _complete(sink, *, key="claim-1", principal=None, contract=None, response=None, **kwargs):
    return sink.complete_invocation(
        principal or _principal(),
        contract or _contract(),
        idempotency_key=key,
        response={"proposal_id": "proposal-1"} if response is None else response,
        **kwargs,
    )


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

    def test_events_written_inside_one_clock_tick_come_back_in_the_order_they_were_written(
        self, sink
    ):
        """The tie-break is insertion order, not the random id.

        :meth:`record` stamps ``happened_at`` from a wall clock coarse enough that a journal's
        ``invocation_started``/``invocation_succeeded``/``invocation_replayed`` trio can share one
        timestamp, and ``audit_id`` carries a :func:`uuid.uuid4` hex. Ordering a tie by that id made
        "oldest first" a coin flip that CPython's clock resolution decided: on 3.11 the trio above came
        back with the replay first, on 3.13 in order. Written ties are planted here so the leg fails on
        every interpreter if the tie-break ever goes back to ``audit_id``.
        """

        moments = datetime.now(timezone.utc).isoformat()
        for audit_id, event_type in (
            ("gateway-audit-zzz", "invocation_started"),
            ("gateway-audit-aaa", "invocation_succeeded"),
            ("gateway-audit-mmm", "invocation_replayed"),
        ):
            sink.connection.execute(
                f"""
                INSERT INTO {AUDIT_TABLE}
                    (audit_id,happened_at,tenant_id,organization_id,workspace_id,project_id,
                     object_id,revision_id,subject_id,capability_id,version,event_type,metadata_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    audit_id,
                    moments,
                    "tenant-1",
                    None,
                    None,
                    "project-1",
                    None,
                    "3",
                    "user-1",
                    "form_tied",
                    "1.0",
                    event_type,
                    "{}",
                ),
            )
        sink.connection.commit()
        assert [event["event_type"] for event in _read(sink, "form_tied")] == [
            "invocation_started",
            "invocation_succeeded",
            "invocation_replayed",
        ]
        # A limit cuts from the oldest end of a tie too, which is what makes the trio's first two
        # rows readable without the third.
        assert [event["event_type"] for event in _read(sink, "form_tied", limit=2)] == [
            "invocation_started",
            "invocation_succeeded",
        ]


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


class TestWriteJournal:
    """Claim, replay and conflict rules identical to the Postgres journal."""

    def test_a_fresh_claim_belongs_to_this_caller(self, sink):
        assert _begin(sink, occurred_at=NOW) is None
        rows = sink.connection.execute(
            f"SELECT status, response_json IS NULL FROM {IDEMPOTENCY_TABLE}"
        ).fetchall()
        assert rows == [("started", 1)]

    def test_a_completed_claim_replays_the_recorded_response(self, sink):
        _begin(sink)
        response = _complete(sink)
        assert response == {"proposal_id": "proposal-1"}
        # The second caller holding the same key gets the answer, not a second write.
        assert _begin(sink) == response
        assert sink.connection.execute(
            f"SELECT count(*) FROM {IDEMPOTENCY_TABLE}"
        ).fetchone() == (1,)

    def test_the_replayed_response_keeps_nested_json(self, sink):
        _begin(sink)
        response = {
            "proposal_id": "proposal-1",
            "fields": [{"id": "photo", "type": "attachment"}],
            "count": 2,
            "draft": False,
        }
        assert _complete(sink, response=response) == response
        assert _begin(sink) == response

    def test_one_key_cannot_be_reused_for_different_input(self, sink):
        _begin(sink)
        _complete(sink)
        with pytest.raises(AIGatewayError) as excinfo:
            _begin(sink, payload={"name": "Different"})
        assert excinfo.value.code == "GATEWAY_IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_INPUT"

    def test_a_claim_left_started_by_a_crashed_call_is_never_run_twice(self, sink):
        assert _begin(sink) is None
        with pytest.raises(AIGatewayError) as excinfo:
            _begin(sink)
        assert excinfo.value.code == "GATEWAY_INVOCATION_IN_PROGRESS"
        # Key freshness is checked before the claim, so a mutated input under a
        # live claim is still reported as the reuse, not as an in-progress run.
        with pytest.raises(AIGatewayError) as reused:
            _begin(sink, payload={"name": "Different"})
        assert reused.value.code == "GATEWAY_IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_INPUT"

    def test_completion_needs_a_claim_this_caller_holds(self, sink):
        with pytest.raises(AIGatewayError) as excinfo:
            _complete(sink)
        assert excinfo.value.code == "GATEWAY_IDEMPOTENCY_COMPLETION_CONFLICT"

    def test_a_claim_is_completed_once(self, sink):
        _begin(sink)
        _complete(sink)
        with pytest.raises(AIGatewayError) as excinfo:
            _complete(sink, response={"proposal_id": "proposal-tampered"})
        assert excinfo.value.code == "GATEWAY_IDEMPOTENCY_COMPLETION_CONFLICT"
        assert _begin(sink) == {"proposal_id": "proposal-1"}

    def test_a_read_contract_is_not_journalled(self, sink):
        read = _contract(
            side_effect="none", approval_mode="none", idempotent=True,
            revision_required=False,
            service_binding="form_builder_api.list",
        )
        with pytest.raises(AIGatewayError) as excinfo:
            _begin(sink, contract=read)
        assert excinfo.value.code == "GATEWAY_IDEMPOTENCY_NOT_REQUIRED_FOR_READ"

    @pytest.mark.parametrize("key", ["", "   ", "x" * 201, None, 7])
    def test_the_key_shape_is_validated(self, sink, key):
        with pytest.raises(AIGatewayError) as excinfo:
            _begin(sink, key=key)
        assert excinfo.value.code == "GATEWAY_IDEMPOTENCY_KEY_INVALID"

    def test_a_non_finite_input_is_refused_before_the_claim(self, sink):
        with pytest.raises(AIGatewayError) as excinfo:
            _begin(sink, payload={"cvpi": float("nan")})
        assert excinfo.value.code == "GATEWAY_INPUT_INVALID"
        assert sink.connection.execute(
            f"SELECT count(*) FROM {IDEMPOTENCY_TABLE}"
        ).fetchone() == (0,)

    def test_a_non_finite_response_is_refused(self, sink):
        _begin(sink)
        with pytest.raises(AIGatewayError) as excinfo:
            _complete(sink, response={"cvpi": float("inf")})
        assert excinfo.value.code == "GATEWAY_OUTPUT_INVALID"
        # The refusal leaves the claim open, so the write cannot be reported twice.
        with pytest.raises(AIGatewayError) as again:
            _begin(sink)
        assert again.value.code == "GATEWAY_INVOCATION_IN_PROGRESS"

    def test_an_unaware_instant_is_refused(self, sink):
        naive = datetime(2026, 12, 10, 8, 0)
        with pytest.raises(AIGatewayError) as excinfo:
            _begin(sink, occurred_at=naive)
        assert excinfo.value.code == "GATEWAY_TIMESTAMP_MUST_BE_AWARE"
        _begin(sink)
        with pytest.raises(AIGatewayError) as completion:
            _complete(sink, occurred_at=naive)
        assert completion.value.code == "GATEWAY_TIMESTAMP_MUST_BE_AWARE"

    def test_an_unauthenticated_principal_claims_nothing(self, sink):
        with pytest.raises(AIGatewayError) as excinfo:
            _begin(sink, principal=_principal(subject_id="  "))
        assert excinfo.value.code == "GATEWAY_PRINCIPAL_INVALID"

    @pytest.mark.parametrize(
        "other",
        [
            {"organization_id": "org-1", "active_context": "organization"},
            {"project_id": "project-2"},
            {"revision_id": "4"},
            {"object_id": "form-9"},
            {"workspace_id": "ws-1"},
        ],
    )
    def test_another_scope_gets_its_own_namespace(self, sink, other):
        """A replay must never answer for a scope that did not make the call."""

        _begin(sink)
        _complete(sink)
        assert _begin(sink, principal=_principal(**other)) is None

    def test_another_user_gets_its_own_namespace(self, sink):
        _begin(sink)
        _complete(sink)
        assert _begin(sink, principal=_principal(subject_id="user-2")) is None

    def test_a_claim_is_not_visible_until_the_caller_commits(self, tmp_path):
        # A write capability's claim belongs in the caller's transaction: if the
        # canonical effect is rolled back, the journal must forget the claim too.
        path = str(tmp_path / "cubi-journal.db")
        writer = SQLiteGatewayAuditSink(sqlite3.connect(path, timeout=5))
        writer.initialize()
        assert _begin(writer) is None
        reader = SQLiteGatewayAuditSink(sqlite3.connect(path, timeout=5))
        assert reader.connection.execute(
            f"SELECT count(*) FROM {IDEMPOTENCY_TABLE}"
        ).fetchone() == (0,)
        writer.connection.commit()
        assert reader.connection.execute(
            f"SELECT count(*) FROM {IDEMPOTENCY_TABLE}"
        ).fetchone() == (1,)

    def test_a_recorded_result_survives_the_connection(self, tmp_path):
        path = str(tmp_path / "cubi-journal.db")
        first = SQLiteGatewayAuditSink(sqlite3.connect(path, timeout=5))
        first.initialize()
        _begin(first)
        _complete(first)
        # The caller's commit is what makes a claim durable; the journal never
        # commits a write on its own.
        first.connection.commit()
        first.connection.close()
        reopened = SQLiteGatewayAuditSink(sqlite3.connect(path, timeout=5))
        reopened.initialize()
        assert _begin(reopened) == {"proposal_id": "proposal-1"}


class TestWritesBecomeInvokable:
    """Why the journal exists: without it the Gateway refuses every write tool."""

    def _gateway(self, sink, *, journal):
        registry = CapabilityRegistry()
        calls: list[dict] = []

        def execute(contract, principal, payload, idempotency_key):
            calls.append(dict(payload))
            return {"proposal_id": f"proposal-{len(calls)}"}

        registry.register(_contract(), execute)
        gateway = UniversalCapabilityGateway(
            registry,
            authorizer=_Granted(),
            audit_sink=sink,
            invocation_journal=journal,
        )
        return gateway, calls

    def test_a_side_effect_capability_without_a_journal_is_refused(self, sink):
        gateway, calls = self._gateway(sink, journal=None)
        with pytest.raises(AIGatewayError) as excinfo:
            gateway.invoke(
                _principal(), host="qoder", capability_id="form.create",
                version="1.0", payload={"name": "Foundation"},
                idempotency_key="mcp-abc",
            )
        assert excinfo.value.code == "GATEWAY_DURABLE_IDEMPOTENCY_UNAVAILABLE"
        assert calls == []

    def test_the_same_capability_runs_once_and_replays_with_a_journal(self, sink):
        gateway, calls = self._gateway(sink, journal=sink)
        first = gateway.invoke(
            _principal(), host="qoder", capability_id="form.create",
            version="1.0", payload={"name": "Foundation"},
            idempotency_key="mcp-abc",
        )
        replay = gateway.invoke(
            _principal(), host="qoder", capability_id="form.create",
            version="1.0", payload={"name": "Foundation"},
            idempotency_key="mcp-abc",
        )
        assert first == replay == {"proposal_id": "proposal-1"}
        assert calls == [{"name": "Foundation"}]
        events = _read(sink, "form.create")
        assert [event["event_type"] for event in events] == [
            "invocation_started",
            "invocation_succeeded",
            "invocation_replayed",
        ]

    def test_a_different_key_is_a_different_invocation(self, sink):
        gateway, calls = self._gateway(sink, journal=sink)
        for key in ("mcp-abc", "mcp-def"):
            gateway.invoke(
                _principal(), host="qoder", capability_id="form.create",
                version="1.0", payload={"name": "Foundation"},
                idempotency_key=key,
            )
        assert len(calls) == 2
        assert sink.connection.execute(
            f"SELECT count(*) FROM {IDEMPOTENCY_TABLE} WHERE status = 'succeeded'"
        ).fetchone() == (2,)
