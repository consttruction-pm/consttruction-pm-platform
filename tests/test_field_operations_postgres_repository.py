"""The Postgres field-operation register serves the same protocol SQLite does.

``log_field_event`` is built over ``FieldOperationAPI``, which needs the five-method
``FieldOperationRepository`` protocol. Only the in-memory and SQLite repositories
implemented it, so ``production_runtime`` passed ``field_operations=None`` and the deployed
registry lacked the capability while preview and the stdio connector answered it
(src/construction_pm/deployment/production_runtime.py). These tests pin the Postgres
repository against that protocol.

The fake connection models the two relations rather than merely recording statements, so
the interesting claims -- a replayed execution returns the same record, a stale revision is
refused, a foreign tenant cannot see the row -- are actually executed instead of asserted
about SQL text. ``?`` placeholders are the failure this repository exists to avoid: the
deployment binds with psycopg2, so a ``?`` would raise inside a live write.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from construction_pm.ai_action_runtime import AIActionRuntimeError
from construction_pm.ai_action_tool_registry import build_ai_action_tools
from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.deployment import production_runtime as pr
from construction_pm.field_operations import (
    FieldOperation,
    FieldOperationAudit,
    FieldOperationConflict,
    FieldOperationRepository,
    FieldOperationService,
    FieldOperationType,
    PostgresFieldOperationRepository,
)
from construction_pm.field_operations_api import (
    FieldOperationAPI,
    FieldOperationCreateRequest,
    FieldOperationReadRequest,
)

TENANT = "tenant-a"
OTHER_TENANT = "tenant-b"
PROJECT = "project-1"
OPERATION = "fo-equipment-breakdown"
KEY = "exec-0001"

_GET_OPERATION = "SELECT revision, operation_type, occurred_at, actor_id, payload_json"
_GET_IDEMPOTENCY = "SELECT operation_id, revision, actor_id, idempotency_key, fingerprint"


class _Result:
    def __init__(self, row: Any = None) -> None:
        self._row = row

    def fetchone(self):
        return self._row


class _FakePostgres:
    """Two relations, the primary key, and the idempotency unique constraint."""

    def __init__(self) -> None:
        self.operations: dict[tuple[str, str, str], dict[str, Any]] = {}
        self.audits: list[dict[str, Any]] = []
        self.statements: list[tuple[str, tuple]] = []
        self.schema_ready = False

    def execute(self, sql: str, params: tuple = ()) -> _Result:
        self.statements.append((sql, tuple(params)))
        statement = " ".join(sql.split())
        if statement.startswith("SELECT pg_advisory_xact_lock"):
            return _Result((1,))
        if statement.startswith("CREATE TABLE IF NOT EXISTS field_operation ("):
            self.schema_ready = True
            return _Result()
        if statement.startswith("CREATE TABLE IF NOT EXISTS field_operation_audit"):
            if not self.schema_ready:
                raise AssertionError("the audit table must follow the register")
            return _Result()
        if statement.startswith("INSERT INTO field_operation "):
            tenant_id, project_id, operation_id = params[:3]
            self.operations[(tenant_id, project_id, operation_id)] = {
                "revision": params[3],
                "operation_type": params[4],
                "occurred_at": params[5],
                "actor_id": params[6],
                "payload_json": params[7],
                "location_ref": params[8],
            }
            return _Result()
        if statement.startswith(_GET_OPERATION):
            row = self.operations.get(params)
            if row is None:
                return _Result()
            return _Result(
                (
                    row["revision"],
                    row["operation_type"],
                    row["occurred_at"],
                    row["actor_id"],
                    row["payload_json"],
                    row["location_ref"],
                )
            )
        if statement.startswith("INSERT INTO field_operation_audit "):
            key = (params[0], params[1], params[5])
            if any(
                (a["tenant_id"], a["project_id"], a["idempotency_key"]) == key
                for a in self.audits
            ):
                # psycopg2 raises UniqueViolation here; the constraint is the point.
                raise AssertionError("duplicate key value violates unique constraint")
            self.audits.append(
                {
                    "tenant_id": params[0],
                    "project_id": params[1],
                    "operation_id": params[2],
                    "revision": params[3],
                    "actor_id": params[4],
                    "idempotency_key": params[5],
                    "fingerprint": params[6],
                }
            )
            return _Result()
        if statement.startswith(_GET_IDEMPOTENCY):
            for audit in self.audits:
                if (
                    audit["tenant_id"],
                    audit["project_id"],
                    audit["idempotency_key"],
                ) == params:
                    return _Result(
                        (
                            audit["operation_id"],
                            audit["revision"],
                            audit["actor_id"],
                            audit["idempotency_key"],
                            audit["fingerprint"],
                        )
                    )
            return _Result()
        raise AssertionError(f"unexpected SQL: {sql}")


def operation(**overrides: Any) -> FieldOperation:
    values: dict[str, Any] = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "operation_id": OPERATION,
        "revision": 0,
        "operation_type": FieldOperationType.ISSUE,
        "occurred_at": "2026-12-18T07:30:00+03:30",
        "actor_id": "u-site-engineer",
        "payload": {"equipment": "crane-2", "state": "out_of_service"},
        "location_ref": "zone-b",
    }
    values.update(overrides)
    return FieldOperation(**values)


def repository() -> tuple[PostgresFieldOperationRepository, _FakePostgres]:
    connection = _FakePostgres()
    connection.execute(
        "CREATE TABLE IF NOT EXISTS field_operation (tenant_id TEXT NOT NULL)"
    )
    connection.execute(
        "CREATE TABLE IF NOT EXISTS field_operation_audit (tenant_id TEXT NOT NULL)"
    )
    connection.statements.clear()
    return PostgresFieldOperationRepository(connection), connection


def test_constructing_the_repository_sends_no_statement() -> None:
    # CB-15: on the deployed runtime the connection is the request-scoped proxy, so a
    # constructor statement raises while the WSGI app is still being built.
    connection = _FakePostgres()
    PostgresFieldOperationRepository(connection)
    assert connection.statements == []


def protocol_members(protocol: type) -> set[str]:
    # ``Protocol.__protocol_attrs__`` is 3.12+ and the CI matrix still runs 3.11, so the member set
    # is read off the class body instead. Every protocol member is a method, so a public callable is
    # exactly the protocol surface.
    return {
        name for name, value in vars(protocol).items() if not name.startswith("_") and callable(value)
    }


def test_the_service_can_be_built_over_the_postgres_repository() -> None:
    repo, _ = repository()
    # The protocol is not @runtime_checkable, so conformance is shown member by member: every
    # name the service calls must exist on this repository, and the set must not drift.
    members = protocol_members(FieldOperationRepository)
    assert members == {
        "get",
        "put",
        "append_audit",
        "get_idempotency",
        "put_idempotency",
    }
    for member in members:
        assert callable(getattr(repo, member)), member
    service = FieldOperationService(repo)
    assert service.repository is repo


def test_initialize_creates_both_relations_and_the_idempotency_key() -> None:
    connection = _FakePostgres()
    PostgresFieldOperationRepository(connection).initialize()
    sql = "\n".join(statement for statement, _ in connection.statements)
    assert "CREATE TABLE IF NOT EXISTS field_operation (" in sql
    assert "CREATE TABLE IF NOT EXISTS field_operation_audit (" in sql
    assert "PRIMARY KEY (tenant_id, project_id, operation_id)" in sql
    assert "UNIQUE (tenant_id, project_id, idempotency_key)" in sql
    # The cold-start lock is what keeps two booting instances off each other.
    assert "pg_advisory_xact_lock" in sql
    # This backend has no executescript, no PRAGMA and no SQLite bind character.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    for statement, _ in connection.statements:
        assert "?" not in statement, statement


def test_a_logged_event_is_read_back_with_its_evidence_and_timestamp() -> None:
    repo, connection = repository()
    written = operation()
    repo.put(written)
    assert repo.get(TENANT, PROJECT, OPERATION) == written
    # The timezone offset is part of the record, not something a backend may rebase.
    stored = connection.operations[(TENANT, PROJECT, OPERATION)]
    assert stored["occurred_at"] == "2026-12-18T07:30:00+03:30"
    assert json.loads(stored["payload_json"]) == {
        "equipment": "crane-2",
        "state": "out_of_service",
    }


def test_a_second_write_of_one_operation_replaces_it_instead_of_clashing() -> None:
    repo, connection = repository()
    repo.put(operation())
    repo.put(operation(payload={"equipment": "crane-2", "state": "returned_to_service"}))
    assert len(connection.operations) == 1
    assert repo.get(TENANT, PROJECT, OPERATION).payload == {
        "equipment": "crane-2",
        "state": "returned_to_service",
    }


def test_an_absent_operation_reads_as_none_for_another_tenant() -> None:
    repo, _ = repository()
    repo.put(operation())
    assert repo.get(OTHER_TENANT, PROJECT, OPERATION) is None
    assert repo.get_idempotency(OTHER_TENANT, PROJECT, KEY) is None
    # Scoping is in the statement, not in a filter applied after the read.
    for statement, params in repo.connection.statements:
        if "FROM field_operation" in statement:
            assert "tenant_id=%s" in statement, statement
            assert len(params) >= 3


def test_the_service_records_an_audit_row_then_replays_it() -> None:
    repo, connection = repository()
    service = FieldOperationService(repo)
    written = service.upsert(operation(), expected_revision=0, idempotency_key=KEY)
    assert [audit["idempotency_key"] for audit in connection.audits] == [KEY]
    assert connection.audits[0]["fingerprint"] == written.fingerprint()

    replay = service.upsert(operation(), expected_revision=0, idempotency_key=KEY)
    assert replay == written
    assert len(connection.audits) == 1, "a replay must not journal a second event"


def test_a_reused_key_with_different_content_is_refused() -> None:
    repo, _ = repository()
    service = FieldOperationService(repo)
    service.upsert(operation(), expected_revision=0, idempotency_key=KEY)
    with pytest.raises(FieldOperationConflict) as refused:
        service.upsert(
            operation(payload={"equipment": "crane-9"}),
            expected_revision=0,
            idempotency_key=KEY,
        )
    assert "IDEMPOTENCY_KEY_REUSE" in str(refused.value)


def test_a_stale_expected_revision_is_refused_before_any_write() -> None:
    repo, connection = repository()
    service = FieldOperationService(repo)
    with pytest.raises(FieldOperationConflict) as refused:
        service.upsert(operation(), expected_revision=4, idempotency_key=KEY)
    assert "REVISION_CONFLICT" in str(refused.value)
    assert connection.operations == {}
    assert connection.audits == []


def test_the_unique_key_is_exercised_not_assumed() -> None:
    # Negative control for the fake: if it stopped enforcing the constraint, the replay test
    # above would pass for the wrong reason.
    repo, connection = repository()
    audit = FieldOperationAudit(TENANT, PROJECT, OPERATION, 0, "u-1", KEY, "digest")
    repo.append_audit(audit)
    with pytest.raises(AssertionError, match="unique constraint"):
        repo.append_audit(audit)


def _deployed_api() -> tuple[FieldOperationAPI, _FakePostgres]:
    """The exact object graph ``production_runtime._build`` now composes."""

    repo, connection = repository()
    return (
        FieldOperationAPI(
            service=FieldOperationService(repo),
            repository=repo,
            authorization=default_project_policy(),
        ),
        connection,
    )


def _create_request(**overrides: Any) -> FieldOperationCreateRequest:
    values: dict[str, Any] = {
        "contract_version": "field-operation.v1",
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "operation_id": OPERATION,
        "revision": 0,
        "operation_type": FieldOperationType.ISSUE,
        "occurred_at": datetime.fromisoformat("2026-12-18T07:30:00+03:30"),
        "actor_id": "u-site-engineer",
        "payload": {"equipment": "crane-2", "state": "out_of_service"},
        "expected_revision": 0,
        "idempotency_key": KEY,
        "location_ref": "zone-b",
    }
    values.update(overrides)
    return FieldOperationCreateRequest(**values)


def test_the_deployed_shape_writes_and_reads_back_through_the_default_policy() -> None:
    # Production hands the register the same ``RoleBasedAuthorizationPolicy`` every other
    # deployed API receives, so the round trip here goes through real grant checks rather than
    # the permissive stub ``test_ai_action_field_tools`` uses.
    api, connection = _deployed_api()
    auth = AuthorizationContext(TENANT, PROJECT, "u-site-engineer", frozenset({"planner"}))
    created = api.create(_create_request(), auth_context=auth)
    assert created["operation_id"] == OPERATION
    assert created["occurred_at"] == "2026-12-18T07:30:00+03:30"
    assert created["payload"] == {"equipment": "crane-2", "state": "out_of_service"}
    assert connection.operations[(TENANT, PROJECT, OPERATION)] is not None

    read_back = api.get(
        FieldOperationReadRequest(
            contract_version="field-operation.v1",
            tenant_id=TENANT,
            project_id=PROJECT,
            operation_id=OPERATION,
        ),
        auth_context=auth,
    )
    assert read_back == created


def test_a_reader_role_is_refused_the_write_by_the_composed_policy() -> None:
    # Negative control for the assertion above: a granted-through stub would let a viewer write
    # a field event, which is the capability the deployment is only supposed to expose to writers.
    api, connection = _deployed_api()
    viewer = AuthorizationContext(TENANT, PROJECT, "u-site-inspector", frozenset({"viewer"}))
    with pytest.raises(AuthorizationError, match=r"project\.write"):
        api.create(_create_request(actor_id="u-site-inspector"), auth_context=viewer)
    assert connection.operations == {}


def test_a_register_gives_the_deployed_tool_registry_the_capability() -> None:
    # Production passes one argument per canonical service, so the presence of the capability in
    # the deployed registry is exactly the presence of a composed register.
    api, _ = _deployed_api()
    names = [
        tool.tool_name
        for tool in build_ai_action_tools(
            idempotency_store=object(),  # type: ignore[arg-type]
            transaction_manager=object(),
            field_operations=api,
        )
    ]
    assert names == ["field.log_event"]
    # Without the register the family registers nothing at all -- absent, not stubbed -- and this
    # call, which supplies no other capability, cannot even build a registry. That refusal is the
    # shipped guard against a mounted registry silently answering for a capability it lacks.
    with pytest.raises(AIActionRuntimeError, match="AI_ACTION_TOOL_REGISTRY_EMPTY"):
        build_ai_action_tools(
            idempotency_store=object(),  # type: ignore[arg-type]
            transaction_manager=object(),
            field_operations=None,
        )


def test_production_composes_the_register_instead_of_passing_none() -> None:
    # The one guard against a silent revert to the absent capability: the deployed composition
    # must build the Postgres repository and hand its API to the single registry.
    source = Path(pr.__file__).read_text(encoding="utf-8")
    assert "PostgresFieldOperationRepository(connection)" in source
    assert "field_operations=field_operations_api" in source
    assert "field_operations=None" not in source
