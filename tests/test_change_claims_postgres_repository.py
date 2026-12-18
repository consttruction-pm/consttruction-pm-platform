"""The Postgres change-claim register serves the same protocol SQLite does.

``draft_change_request`` is built over ``ChangeClaimAPI``, which needs the
``ChangeClaimRepository`` protocol. Only the in-memory and SQLite repositories implement it, so
``production_runtime`` passed ``change_claims=None`` and the deployed registry lacked the
capability while preview and the stdio connector answered it
(src/construction_pm/deployment/production_runtime.py). These tests pin the Postgres repository
against that protocol.

The fake connection models the two relations rather than merely recording statements, so the
interesting claims -- a replayed draft returns the same record, a stale revision is refused, a
foreign tenant cannot see the row -- are executed instead of asserted about SQL text. Two shapes
are pinned here that the field register does not have: the draft carries a workflow ``status`` and
evidence references, and the protocol's ``persist`` member is deliberately absent from this
repository, because implementing it would route a deployed draft around the append-only audit
trail the tool's idempotency guarantee rests on.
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
from construction_pm.change_claim_api import (
    ChangeClaimAPI,
    ChangeClaimCreateRequest,
    ChangeClaimReadRequest,
)
from construction_pm.change_claims import (
    ChangeClaim,
    ChangeClaimAudit,
    ChangeClaimConflict,
    ChangeClaimRepository,
    ChangeClaimService,
    ChangeClaimStatus,
    ChangeClaimType,
    PostgresChangeClaimRepository,
)
from construction_pm.deployment import production_runtime as pr

TENANT = "tenant-a"
OTHER_TENANT = "tenant-b"
PROJECT = "project-1"
RESOURCE = "cc-variation-17"
KEY = "exec-0001"
CONTRACT = "p0-change-claim.v1"

_GET_CLAIM = "SELECT revision, resource_type, status, actor_id, occurred_at, payload_json"
_GET_IDEMPOTENCY = "SELECT resource_id, revision, actor_id, status, idempotency_key, fingerprint"


class _Result:
    def __init__(self, row: Any = None) -> None:
        self._row = row

    def fetchone(self):
        return self._row


class _FakePostgres:
    """Two relations, the primary key, and the idempotency unique constraint."""

    def __init__(self) -> None:
        self.claims: dict[tuple[str, str, str], dict[str, Any]] = {}
        self.audits: list[dict[str, Any]] = []
        self.statements: list[tuple[str, tuple]] = []
        self.schema_ready = False

    def execute(self, sql: str, params: tuple = ()) -> _Result:
        self.statements.append((sql, tuple(params)))
        statement = " ".join(sql.split())
        if statement.startswith("SELECT pg_advisory_xact_lock"):
            return _Result((1,))
        if statement.startswith("CREATE TABLE IF NOT EXISTS change_claim ("):
            self.schema_ready = True
            return _Result()
        if statement.startswith("CREATE TABLE IF NOT EXISTS change_claim_audit"):
            if not self.schema_ready:
                raise AssertionError("the audit table must follow the register")
            return _Result()
        if statement.startswith("INSERT INTO change_claim "):
            tenant_id, project_id, resource_id = params[:3]
            self.claims[(tenant_id, project_id, resource_id)] = {
                "revision": params[3],
                "resource_type": params[4],
                "status": params[5],
                "actor_id": params[6],
                "occurred_at": params[7],
                "payload_json": params[8],
                "evidence_refs_json": params[9],
                "contract_version": params[10],
            }
            return _Result()
        if statement.startswith(_GET_CLAIM):
            row = self.claims.get(params)
            if row is None:
                return _Result()
            return _Result(
                (
                    row["revision"],
                    row["resource_type"],
                    row["status"],
                    row["actor_id"],
                    row["occurred_at"],
                    row["payload_json"],
                    row["evidence_refs_json"],
                    row["contract_version"],
                )
            )
        if statement.startswith("INSERT INTO change_claim_audit "):
            key = (params[0], params[1], params[6])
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
                    "resource_id": params[2],
                    "revision": params[3],
                    "actor_id": params[4],
                    "status": params[5],
                    "idempotency_key": params[6],
                    "fingerprint": params[7],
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
                            audit["resource_id"],
                            audit["revision"],
                            audit["actor_id"],
                            audit["status"],
                            audit["idempotency_key"],
                            audit["fingerprint"],
                        )
                    )
            return _Result()
        raise AssertionError(f"unexpected SQL: {sql}")


def claim(**overrides: Any) -> ChangeClaim:
    values: dict[str, Any] = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "resource_id": RESOURCE,
        "revision": 0,
        "resource_type": ChangeClaimType.VARIATION,
        "status": ChangeClaimStatus.DRAFT,
        "actor_id": "u-contract-manager",
        "occurred_at": "2026-12-18T09:15:00+03:30",
        "payload": {
            "reason": "groundwater encountered at level B1",
            "impact_assumption": "14 day extension",
            "estimated_value": "182000 USD",
        },
        "evidence_refs": ("photo-2291", "rfi-77"),
    }
    values.update(overrides)
    return ChangeClaim(**values)


def repository() -> tuple[PostgresChangeClaimRepository, _FakePostgres]:
    connection = _FakePostgres()
    connection.execute("CREATE TABLE IF NOT EXISTS change_claim (tenant_id TEXT NOT NULL)")
    connection.execute(
        "CREATE TABLE IF NOT EXISTS change_claim_audit (tenant_id TEXT NOT NULL)"
    )
    connection.statements.clear()
    return PostgresChangeClaimRepository(connection), connection


def test_constructing_the_repository_sends_no_statement() -> None:
    # CB-15: on the deployed runtime the connection is the request-scoped proxy, so a
    # constructor statement raises while the WSGI app is still being built.
    connection = _FakePostgres()
    PostgresChangeClaimRepository(connection)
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
    # The protocol is not @runtime_checkable, so conformance is shown member by member.
    members = protocol_members(ChangeClaimRepository)
    assert members == {
        "persist",
        "get",
        "put",
        "append_audit",
        "get_idempotency",
        "put_idempotency",
    }
    # ``persist`` is the optional member: ``ChangeClaimService`` prefers a repository that owns an
    # atomic project-revision counter, which is the older P0 ``PostgresChangeClaimStore`` contract.
    # Without it the service takes the get/put/append_audit path, and that audit trail is what the
    # tool's replay guarantee rests on, so its absence is the intended shape rather than a gap.
    served = members - {"persist"}
    for member in served:
        assert callable(getattr(repo, member)), member
    assert not hasattr(repo, "persist")
    service = ChangeClaimService(repo)
    assert service.repository is repo


def test_initialize_creates_both_relations_and_the_idempotency_key() -> None:
    connection = _FakePostgres()
    PostgresChangeClaimRepository(connection).initialize()
    sql = "\n".join(statement for statement, _ in connection.statements)
    assert "CREATE TABLE IF NOT EXISTS change_claim (" in sql
    assert "CREATE TABLE IF NOT EXISTS change_claim_audit (" in sql
    assert "PRIMARY KEY (tenant_id, project_id, resource_id)" in sql
    assert "UNIQUE (tenant_id, project_id, idempotency_key)" in sql
    # The cold-start lock is what keeps two booting instances off each other.
    assert "pg_advisory_xact_lock" in sql
    # This backend has no executescript, no PRAGMA and no SQLite bind character.
    joined = sql.upper()
    assert "EXECUTESCRIPT" not in joined
    assert "PRAGMA" not in joined
    for statement, _ in connection.statements:
        assert "?" not in statement, statement


def test_a_drafted_claim_is_read_back_with_its_status_and_evidence() -> None:
    repo, connection = repository()
    written = claim()
    repo.put(written)
    assert repo.get(TENANT, PROJECT, RESOURCE) == written
    # The timezone offset is part of the record, not something a backend may rebase.
    stored = connection.claims[(TENANT, PROJECT, RESOURCE)]
    assert stored["occurred_at"] == "2026-12-18T09:15:00+03:30"
    assert stored["status"] == "draft"
    assert json.loads(stored["evidence_refs_json"]) == ["photo-2291", "rfi-77"]
    assert json.loads(stored["payload_json"])["estimated_value"] == "182000 USD"


def test_a_second_write_of_one_claim_replaces_it_instead_of_clashing() -> None:
    repo, connection = repository()
    repo.put(claim())
    repo.put(claim(status=ChangeClaimStatus.SUBMITTED))
    assert len(connection.claims) == 1
    assert repo.get(TENANT, PROJECT, RESOURCE).status is ChangeClaimStatus.SUBMITTED


def test_an_absent_claim_reads_as_none_for_another_tenant() -> None:
    repo, _ = repository()
    repo.put(claim())
    assert repo.get(OTHER_TENANT, PROJECT, RESOURCE) is None
    assert repo.get_idempotency(OTHER_TENANT, PROJECT, KEY) is None
    # Scoping is in the statement, not in a filter applied after the read.
    for statement, params in repo.connection.statements:
        if "FROM change_claim" in statement:
            assert "tenant_id=%s" in statement, statement
            assert len(params) >= 3


def test_the_service_records_an_audit_row_then_replays_it() -> None:
    repo, connection = repository()
    service = ChangeClaimService(repo)
    written = service.upsert(claim(), expected_revision=0, idempotency_key=KEY)
    assert [audit["idempotency_key"] for audit in connection.audits] == [KEY]
    assert connection.audits[0]["fingerprint"] == written.fingerprint()
    assert connection.audits[0]["status"] == "draft"

    replay = service.upsert(claim(), expected_revision=0, idempotency_key=KEY)
    assert replay == written
    assert len(connection.audits) == 1, "a replay must not journal a second draft"


def test_a_reused_key_with_different_content_is_refused() -> None:
    repo, _ = repository()
    service = ChangeClaimService(repo)
    service.upsert(claim(), expected_revision=0, idempotency_key=KEY)
    with pytest.raises(ChangeClaimConflict) as refused:
        service.upsert(
            claim(payload={"reason": "different cause"}),
            expected_revision=0,
            idempotency_key=KEY,
        )
    assert "IDEMPOTENCY_KEY_REUSE" in str(refused.value)


def test_a_stale_expected_revision_is_refused_before_any_write() -> None:
    repo, connection = repository()
    service = ChangeClaimService(repo)
    with pytest.raises(ChangeClaimConflict) as refused:
        service.upsert(claim(), expected_revision=4, idempotency_key=KEY)
    assert "REVISION_CONFLICT" in str(refused.value)
    assert connection.claims == {}
    assert connection.audits == []


def test_the_unique_key_is_exercised_not_assumed() -> None:
    # Negative control for the fake: if it stopped enforcing the constraint, the replay test
    # above would pass for the wrong reason.
    repo, connection = repository()
    audit = ChangeClaimAudit(
        TENANT, PROJECT, RESOURCE, 0, "u-1", ChangeClaimStatus.DRAFT, KEY, "digest"
    )
    repo.append_audit(audit)
    with pytest.raises(AssertionError, match="unique constraint"):
        repo.append_audit(audit)


def _deployed_api() -> tuple[ChangeClaimAPI, _FakePostgres]:
    """The exact object graph ``production_runtime._build`` now composes."""

    repo, connection = repository()
    return (
        ChangeClaimAPI(
            service=ChangeClaimService(repo),
            repository=repo,
            authorization=default_project_policy(),
        ),
        connection,
    )


def _create_request(**overrides: Any) -> ChangeClaimCreateRequest:
    values: dict[str, Any] = {
        "contract_version": CONTRACT,
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "resource_id": RESOURCE,
        "revision": 0,
        "resource_type": ChangeClaimType.VARIATION,
        "status": ChangeClaimStatus.DRAFT,
        "actor_id": "u-contract-manager",
        "occurred_at": datetime.fromisoformat("2026-12-18T09:15:00+03:30"),
        "payload": {"reason": "groundwater encountered at level B1"},
        "evidence_refs": ("photo-2291", "rfi-77"),
        "expected_revision": 0,
        "idempotency_key": KEY,
    }
    values.update(overrides)
    return ChangeClaimCreateRequest(**values)


def test_the_deployed_shape_writes_and_reads_back_through_the_default_policy() -> None:
    # Production hands the register the same ``RoleBasedAuthorizationPolicy`` every other
    # deployed API receives, so the round trip goes through real grant checks rather than a
    # permissive stub.
    api, connection = _deployed_api()
    auth = AuthorizationContext(TENANT, PROJECT, "u-contract-manager", frozenset({"planner"}))
    created = api.create(_create_request(), auth_context=auth)
    assert created["resource_id"] == RESOURCE
    assert created["status"] == "draft"
    assert created["occurred_at"] == "2026-12-18T09:15:00+03:30"
    assert created["evidence_refs"] == ["photo-2291", "rfi-77"]
    assert connection.claims[(TENANT, PROJECT, RESOURCE)] is not None

    read_back = api.get(
        ChangeClaimReadRequest(
            contract_version=CONTRACT,
            tenant_id=TENANT,
            project_id=PROJECT,
            resource_id=RESOURCE,
        ),
        auth_context=auth,
    )
    assert read_back == created


def test_a_reader_role_is_refused_the_draft_by_the_composed_policy() -> None:
    # Negative control for the assertion above: a granted-through stub would let a viewer draft a
    # commercial claim, which is the write the deployment only grants to writers.
    api, connection = _deployed_api()
    viewer = AuthorizationContext(TENANT, PROJECT, "u-site-inspector", frozenset({"viewer"}))
    with pytest.raises(AuthorizationError, match=r"project\.write"):
        api.create(_create_request(actor_id="u-site-inspector"), auth_context=viewer)
    assert connection.claims == {}


def test_a_register_gives_the_deployed_tool_registry_the_capability() -> None:
    # Production passes one argument per canonical service, so the presence of the capability in
    # the deployed registry is exactly the presence of a composed register.
    api, _ = _deployed_api()
    names = [
        tool.tool_name
        for tool in build_ai_action_tools(
            idempotency_store=object(),  # type: ignore[arg-type]
            transaction_manager=object(),
            change_claims=api,
        )
    ]
    assert names == ["change.draft_request"]
    # Without the register the family registers nothing at all -- absent, not stubbed -- and this
    # call, which supplies no other capability, cannot even build a registry. That refusal is the
    # shipped guard against a mounted registry silently answering for a capability it lacks.
    with pytest.raises(AIActionRuntimeError, match="AI_ACTION_TOOL_REGISTRY_EMPTY"):
        build_ai_action_tools(
            idempotency_store=object(),  # type: ignore[arg-type]
            transaction_manager=object(),
            change_claims=None,
        )


def test_production_composes_the_register_instead_of_passing_none() -> None:
    # The one guard against a silent revert to the absent capability: the deployed composition
    # must build the Postgres repository and hand its API to the single registry.
    source = Path(pr.__file__).read_text(encoding="utf-8")
    assert "PostgresChangeClaimRepository(connection)" in source
    assert "change_claims=change_claims_api" in source
    assert "change_claims=None" not in source
