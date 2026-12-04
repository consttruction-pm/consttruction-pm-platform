"""PostgreSQL twin of the administration store, pinned at the SQL level.

Deployments run on PostgreSQL: the preview runtime's SQLite store proves the
application logic, but only this class can make the Administration surface
durable. These tests assert the dialect-sensitive parts (``%s`` placeholders,
boolean-as-integer columns, ON CONFLICT + revision CAS) without a live server.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from construction_pm.administration_persistence import (
    AdministrationIdempotencyReuse,
    AdministrationPersistenceError,
    AdministrationPreferences,
    AdministrationRevisionConflict,
    DictionaryEntry,
    PostgresAdministrationStore,
)

TENANT = "T-1"
PROJECT = "P-1"
NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


class Result:
    def __init__(self, rows=(), rowcount: int = 1) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class FakeConnection:
    def __init__(self, *results: Result) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self.results = list(results)

    def execute(self, sql: str, params=()):
        self.calls.append((sql, tuple(params)))
        if self.results:
            return self.results.pop(0)
        return Result()


def _entry(**overrides) -> DictionaryEntry:
    payload = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "dictionary_code": "cost_category",
        "entry_id": "LABOUR",
        "label": "Labour",
        "sequence": 10,
        "is_active": True,
        "revision": 1,
    }
    payload.update(overrides)
    return DictionaryEntry(**payload)


def test_initialize_creates_every_table_and_index_without_committing() -> None:
    connection = FakeConnection()

    PostgresAdministrationStore(connection).initialize()

    sql = "\n".join(statement for statement, _ in connection.calls)
    for table in (
        "project_administration_preferences",
        "project_administration_dictionary",
        "project_administration_audit",
        "project_administration_idempotency",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in sql
    assert "idx_admin_audit_scope" in sql
    assert "COMMIT" not in sql.upper()


def test_write_preferences_uses_revision_cas_and_audits() -> None:
    connection = FakeConnection(Result(rowcount=1), Result(rowcount=1))
    preferences = AdministrationPreferences(
        tenant_id=TENANT,
        project_id=PROJECT,
        currency="USD",
        unit_of_measure="hour",
        date_display="gregorian",
        decimal_places=2,
        fiscal_year_start_month=1,
        revision=3,
    )

    stored = PostgresAdministrationStore(connection).write_preferences(
        preferences, expected_revision=3, actor_id="u1", occurred_at=NOW
    )

    statement, params = connection.calls[0]
    assert "%s" in statement and "?" not in statement
    assert "ON CONFLICT (tenant_id, project_id) DO UPDATE" in statement
    assert "WHERE project_administration_preferences.revision = %s" in statement
    assert params[-1] == 3
    assert stored.revision == 4
    audit_statement, audit_params = connection.calls[1]
    assert "INSERT INTO project_administration_audit" in audit_statement
    assert audit_params[3] == "project-preferences"


def test_write_preferences_stale_revision_is_a_conflict() -> None:
    connection = FakeConnection(Result(rowcount=0))
    preferences = AdministrationPreferences(tenant_id=TENANT, project_id=PROJECT)

    with pytest.raises(AdministrationRevisionConflict):
        PostgresAdministrationStore(connection).write_preferences(
            preferences, expected_revision=1, actor_id="u1", occurred_at=NOW
        )


def test_create_dictionary_entry_writes_row_idempotency_and_audit() -> None:
    connection = FakeConnection(
        Result(),  # no cached idempotency record
        Result(rowcount=1),  # dictionary insert
        Result(rowcount=1),  # idempotency insert
        Result(rowcount=1),  # audit insert
    )

    stored = PostgresAdministrationStore(connection).create_dictionary_entry(
        _entry(), idempotency_key="key-1", actor_id="u1", occurred_at=NOW
    )

    insert_sql, insert_params = connection.calls[1]
    assert "INSERT INTO project_administration_dictionary" in insert_sql
    assert "ON CONFLICT (tenant_id, project_id, dictionary_code, entry_id)" in insert_sql
    assert insert_params[6] == 1  # bool stored as integer
    assert stored.revision == 1
    assert stored.is_active is True
    assert "INSERT INTO project_administration_idempotency" in connection.calls[2][0]
    assert "INSERT INTO project_administration_audit" in connection.calls[3][0]


def test_create_dictionary_entry_duplicate_is_reported() -> None:
    connection = FakeConnection(Result(), Result(rowcount=0))

    with pytest.raises(AdministrationPersistenceError) as error:
        PostgresAdministrationStore(connection).create_dictionary_entry(
            _entry(), idempotency_key="key-1", actor_id="u1", occurred_at=NOW
        )

    assert str(error.value) == "ADMIN_DICTIONARY_ID_ALREADY_EXISTS"


def test_create_dictionary_entry_replayed_key_with_new_payload_is_rejected() -> None:
    connection = FakeConnection(Result(rows=[("other-hash", "{}")]))

    with pytest.raises(AdministrationIdempotencyReuse):
        PostgresAdministrationStore(connection).create_dictionary_entry(
            _entry(), idempotency_key="key-1", actor_id="u1", occurred_at=NOW
        )


def test_update_dictionary_entry_carries_expected_revision() -> None:
    connection = FakeConnection(
        Result(
            rows=[("Labour", 10, 1, 2, "2026-01-01T00:00:00Z", "u1", None, "{}")]
        ),
        Result(rowcount=1),
        Result(rowcount=1),
    )

    stored = PostgresAdministrationStore(connection).update_dictionary_entry(
        _entry(label="Labour v2"), expected_revision=2, actor_id="u1", occurred_at=NOW
    )

    update_sql, update_params = connection.calls[1]
    assert "UPDATE project_administration_dictionary" in update_sql
    assert "AND revision = %s" in update_sql
    assert update_params[-1] == 2
    assert stored.revision == 3


def test_delete_dictionary_entry_stale_revision_is_a_conflict() -> None:
    connection = FakeConnection(
        Result(
            rows=[("Labour", 10, 1, 2, "2026-01-01T00:00:00Z", "u1", None, "{}")]
        ),
        Result(rowcount=0),
    )

    with pytest.raises(AdministrationRevisionConflict):
        PostgresAdministrationStore(connection).delete_dictionary_entry(
            tenant_id=TENANT,
            project_id=PROJECT,
            dictionary_code="cost_category",
            entry_id="LABOUR",
            expected_revision=1,
            actor_id="u1",
            occurred_at=NOW,
        )
def test_detach_unit_of_measure_nulls_the_column_and_keeps_the_resource() -> None:
    """G57530-01 §5 p.51: the deleted unit leaves the resource, not the row."""
    connection = FakeConnection(
        Result(rows=[("p6_resource_master",)]),  # to_regclass
        Result(rowcount=2),  # the detach update
    )

    detached = PostgresAdministrationStore(connection).detach_entry_assignments(
        TENANT, PROJECT, "unit_of_measure", ("KG", "EA")
    )

    update_sql, update_params = connection.calls[1]
    assert "%s" in update_sql and "?" not in update_sql
    assert "UPDATE p6_resource_master SET unit_of_measure = NULL" in update_sql
    assert update_params == (TENANT, PROJECT, "KG", "EA")
    assert detached == {"resources": 2}


def test_detach_is_quiet_without_the_table_or_an_untracked_dictionary() -> None:
    connection = FakeConnection(Result())  # to_regclass finds nothing
    store = PostgresAdministrationStore(connection)

    assert store.detach_entry_assignments(
        TENANT, PROJECT, "unit_of_measure", ("KG",)
    ) == {}
    assert store.detach_entry_assignments(
        TENANT, PROJECT, "cost_category", ("LABOUR",)
    ) == {}
    assert [sql for sql, _ in connection.calls] == ["SELECT to_regclass(%s)"]
