"""PostgreSQL twin of the administration store, pinned at the SQL level.

Deployments run on PostgreSQL: the preview runtime's SQLite store proves the
application logic, but only this class can make the Administration surface
durable. These tests assert the dialect-sensitive parts (``%s`` placeholders,
boolean-as-integer columns, ON CONFLICT + revision CAS) without a live server.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.administration_persistence import (
    AdminCurrency,
    AdministrationIdempotencyReuse,
    AdministrationPersistenceError,
    AdministrationPreferences,
    AdministrationRevisionConflict,
    DictionaryEntry,
    PostgresAdministrationStore,
    ONLINE_HELP_DEFAULT_URL,
)

from construction_pm.p6_time_periods import TimePeriods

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


# ------------------------------------------------------------------ currencies
#
# G57530-01 §6 (printed pp. 52-53) runs on the deployment database, so the
# currency statements are pinned here the same way the dictionary ones are:
# ``%s`` placeholders, is_base as an integer, ON CONFLICT plus revision CAS.


def _currency_row(
    currency_id: str = "EUR",
    *,
    name: str = "Euro",
    symbol: str = "\u20ac",
    rate: str = "0.75",
    is_base: int = 0,
    revision: int = 1,
) -> tuple:
    """One row in ``_CURRENCY_COLUMNS`` order."""

    return (
        currency_id,
        name,
        symbol,
        rate,
        is_base,
        ".",
        ",",
        2,
        "minus",
        revision,
        "2026-12-03T12:00:00+00:00",
        "preview-admin",
    )


def _base_row(revision: int = 1) -> tuple:
    """The one base row §6 p.53 keeps, in ``_CURRENCY_COLUMNS`` order."""

    return _currency_row(
        "USD",
        name="U.S. Dollar",
        symbol="$",
        rate="1",
        is_base=1,
        revision=revision,
    )


def _currency(**overrides) -> AdminCurrency:
    payload = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "currency_id": "EUR",
        "name": "Euro",
        "symbol": "\u20ac",
        "exchange_rate": Decimal("0.75"),
    }
    payload.update(overrides)
    return AdminCurrency(**payload)


def test_create_currency_writes_the_row_idempotency_and_audit() -> None:
    connection = FakeConnection(
        Result([]),  # idempotency lookup misses
        Result([_base_row()]),
        Result(rowcount=1),  # the currency insert
    )

    stored = PostgresAdministrationStore(connection).create_currency(
        _currency(),
        idempotency_key="cur-eur",
        actor_id="preview-admin",
        occurred_at=NOW,
    )

    assert stored.revision == 1 and stored.currency_id == "EUR"
    insert_sql, insert_params = connection.calls[2]
    assert "%s" in insert_sql and "?" not in insert_sql
    assert "ON CONFLICT (tenant_id, project_id, currency_id) DO NOTHING" in insert_sql
    # A defined view currency is stored with the base box cleared (INTEGER column).
    assert insert_params[2] == "EUR" and insert_params[6] == 0
    assert insert_params[5] == "0.75"
    audit_sql, audit_params = connection.calls[-1]
    assert "INSERT INTO project_administration_audit" in audit_sql
    assert "currency" in audit_params and "created" in audit_params


def test_create_currency_reports_a_duplicate_id_and_a_missing_base() -> None:
    duplicate = FakeConnection(
        Result([]), Result([_base_row()]), Result(rowcount=0)
    )
    with pytest.raises(AdministrationPersistenceError) as taken:
        PostgresAdministrationStore(duplicate).create_currency(
            _currency(),
            idempotency_key="cur-dup",
            actor_id="preview-admin",
            occurred_at=NOW,
        )
    assert str(taken.value) == "ADMIN_CURRENCY_ID_ALREADY_EXISTS"

    no_base = FakeConnection(Result([]), Result([]))
    with pytest.raises(AdministrationPersistenceError) as missing:
        PostgresAdministrationStore(no_base).create_currency(
            _currency(),
            idempotency_key="cur-nb",
            actor_id="preview-admin",
            occurred_at=NOW,
        )
    assert str(missing.value) == "ADMIN_CURRENCY_BASE_MISSING"


def test_update_currency_rekeys_the_preferences_alongside_the_row() -> None:
    """§6 p.53 changes the base currency by retyping its ID over the old row."""

    connection = FakeConnection(
        Result([_base_row()]),
        Result([]),  # the new ID is not taken
        Result(rowcount=1),  # the CAS update
        Result([]),  # no preferences row yet: the project uses the defaults
    )

    stored = PostgresAdministrationStore(connection).update_currency(
        _currency(currency_id="IRR", name="Iranian Rial", symbol="IR",
                  exchange_rate=Decimal("1"), is_base=True),
        current_currency_id="USD",
        expected_revision=1,
        actor_id="preview-admin",
        occurred_at=NOW,
    )

    assert (stored.currency_id, stored.is_base) == ("IRR", True)
    # The base rate is pinned by the store even though the payload agreed.
    update_sql, update_params = connection.calls[2]
    assert "UPDATE project_administration_currency" in update_sql
    assert "AND revision = %s" in update_sql
    assert update_params[0] == "IRR" and update_params[3] == "1"
    # The preferences row keeps the currency codes, so it is written through the
    # same CAS path the preferences dialog uses.
    rekey_sql, rekey_params = next(
        (sql, params)
        for sql, params in connection.calls
        if "INSERT INTO project_administration_preferences" in sql
    )
    assert "ON CONFLICT (tenant_id, project_id) DO UPDATE" in rekey_sql
    assert rekey_params[2] == "IRR"  # currency
    assert rekey_params[8] == ""  # view_currency stays unset
    # Migration step 33 put password_policy_enabled between the two currency
    # choices, step 37 put the General tab fields after it, step 38 put the
    # Options-tab document list after those and step 39 put the Exception Site List
    # after that; the three JSON tabs of §4 (ID Lengths, Data Limits, Time Periods)
    # ride after the site list, step 41 appends the Online Help pair after them and
    # step 42 the Industry-tab choice after the pair, so a re-key carries every stored
    # value and the CAS revision closes the statement.
    # The flag is 1 because the project had no preferences row at all, and
    # ch.14 printed p.72 marks the checkbox by default (D-605 row 2).
    assert rekey_params[9] == 1  # password_policy_enabled, the printed default
    assert rekey_params[10] == ""  # code_separator
    assert rekey_params[11] == ""  # week_start_day
    assert rekey_params[12] == ""  # default_activity_duration
    assert rekey_params[13] == ""  # invalid_document_types
    assert rekey_params[14] == "[]"  # exception_sites, the stored empty list
    assert json.loads(rekey_params[15]) == {  # id_lengths, defaults here
        "wbs_code": 40,
        "activity_id": 40,
        "resource_id": 40,
        "role_id": 40,
        "cost_account_id": 40,
        "project_id": 40,
    }
    assert json.loads(rekey_params[16]) == {  # data_limits, G57535-02 p.565-566
        "eps_wbs_levels": 50,
        "obs_levels": 25,
        "resource_levels": 25,
        "role_levels": 25,
        "cost_account_levels": 25,
        "activity_code_levels": 25,
        "resource_code_levels": 25,
        "project_code_levels": 25,
        "assignment_code_levels": 25,
        "role_code_levels": 25,
        "activity_codes_per_project": 500,
        "baselines_per_project": None,
        "baselines_copied_with_project": 50,
    }
    assert json.loads(rekey_params[17]) == {  # time_periods, defaults
        "hours_per_day": 8,
        "hours_per_week": 40,
        "hours_per_month": 160,
        "hours_per_year": 2080,
        "use_assigned_calendar_hours": True,
        "abbreviation_hour": "h",
        "abbreviation_day": "d",
        "abbreviation_week": "",
        "abbreviation_month": "",
        "abbreviation_year": "",
    }
    # ch. 14 printed p. 108: the URL field "is populated with the version hosted by
    # Oracle" and the F1 checkbox "is not selected by default". Step 41 puts the pair
    # after the JSON tabs, step 42 the Industry choice after the pair, and step 56 the
    # summarization section after that and step 69 the Earned Value tab after it, which
    # is why the CAS parameter is 26th here.
    assert rekey_params[18] == ONLINE_HELP_DEFAULT_URL
    assert rekey_params[19] == 0  # online_help_f1_enabled
    # Step 42 appends the Industry-tab choice after the Help pair; no row has chosen
    # one yet, so the re-key carries the empty string (ch. 12 printed p. 9, ch. 14 p. 91).
    assert rekey_params[20] == ""  # industry_type
    # Step 56 appends the Options tab's "Select summarization periods" section, and a row
    # that never had the section still gets the printed starting state rather than an empty
    # cell: By calendar marked, both intervals at month, By financial period cleared.
    assert json.loads(rekey_params[24]) == {
        "by_calendar": True,
        "by_financial_period": False,
        "wbs_interval": "month",
        "resource_interval": "month",
    }
    assert json.loads(rekey_params[25]) == {
        "performance_technique": "ACTIVITY_PERCENT_COMPLETE",
        "etc_technique": "REMAINING_COST",
        "performance_factor": None,
        "calculation_mode": "PLANNED_VALUES_PLANNED_DATES",
    }
    assert rekey_params[26] == 0  # expected_revision


def test_update_currency_stale_revision_is_a_conflict() -> None:
    connection = FakeConnection(
        Result([_currency_row("EUR", revision=3)]), Result([]), Result(rowcount=0)
    )

    with pytest.raises(AdministrationRevisionConflict):
        PostgresAdministrationStore(connection).update_currency(
            _currency(),
            current_currency_id="EUR",
            expected_revision=2,
            actor_id="preview-admin",
            occurred_at=NOW,
        )
    assert connection.calls[0][0].startswith("SELECT currency_id, name")


def test_delete_currency_keeps_the_base_row_and_clears_the_view_choice() -> None:
    base = FakeConnection(
        Result([_base_row()])
    )
    with pytest.raises(AdministrationPersistenceError) as refused:
        PostgresAdministrationStore(base).delete_currency(
            tenant_id=TENANT,
            project_id=PROJECT,
            currency_id="USD",
            expected_revision=1,
            actor_id="preview-admin",
            occurred_at=NOW,
        )
    assert str(refused.value) == "ADMIN_CURRENCY_IS_BASE"
    assert not any(sql.startswith("DELETE") for sql, _ in base.calls)

    connection = FakeConnection(Result([_currency_row("EUR")]), Result(rowcount=1))
    PostgresAdministrationStore(connection).delete_currency(
        tenant_id=TENANT,
        project_id=PROJECT,
        currency_id="EUR",
        expected_revision=1,
        actor_id="preview-admin",
        occurred_at=NOW,
    )
    delete_sql, delete_params = connection.calls[1]
    assert "AND revision = %s" in delete_sql
    assert delete_params == (TENANT, PROJECT, "EUR", 1)
    clear_sql, clear_params = connection.calls[2]
    assert "SET view_currency = ''" in clear_sql
    assert clear_params == (TENANT, PROJECT, "EUR")
    assert "deleted" in connection.calls[-1][1]


def test_read_currency_missing_row_uses_the_dialog_error_code() -> None:
    connection = FakeConnection(Result([]))
    with pytest.raises(AdministrationPersistenceError) as missing:
        PostgresAdministrationStore(connection).read_currency(
            TENANT, PROJECT, "JPY"
        )
    assert str(missing.value) == "ADMIN_CURRENCY_NOT_FOUND"


def test_initialize_adds_the_time_periods_cell_to_an_existing_table() -> None:
    """G57530-01 §4 p.39 keeps the tab on the same revision-guarded row as the other two.

    A deployment that already has a preferences table gets the cell through
    ``ALTER TABLE ... IF NOT EXISTS`` beside id_lengths and data_limits, and a row
    without one reads back as an unset tab - the checkbox the Help recommends marking
    (G57535-02 p.161) - rather than failing the record.
    """
    connection = FakeConnection()

    PostgresAdministrationStore(connection).initialize()

    sql = "\n".join(statement for statement, _ in connection.calls)
    assert (
        "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT EXISTS"
        " time_periods TEXT NOT NULL DEFAULT '{}'" in sql
    )
    assert "time_periods TEXT NOT NULL DEFAULT '{}'" in sql  # the CREATE TABLE too


def test_write_preferences_sends_the_tab_as_one_json_cell() -> None:
    """The dialect-sensitive part of §4 p.39: the tab is one TEXT blob beside the
    other two, so the CAS statement names it once and the revision still closes it."""

    connection = FakeConnection(Result(rowcount=1), Result(rowcount=1))
    preferences = AdministrationPreferences(
        tenant_id=TENANT,
        project_id=PROJECT,
        time_periods=TimePeriods.from_payload(
            {
                "hours_per_day": 10,
                "use_assigned_calendar_hours": False,
                "abbreviation_month": "mo",
            }
        ),
    )

    stored = PostgresAdministrationStore(connection).write_preferences(
        preferences, expected_revision=1, actor_id="u1", occurred_at=NOW
    )

    statement, params = connection.calls[0]
    assert "%s" in statement and "?" not in statement
    assert "time_periods = EXCLUDED.time_periods" in statement
    blob = json.loads(params[17])
    assert blob["hours_per_day"] == 10 and blob["use_assigned_calendar_hours"] is False
    assert blob["abbreviation_month"] == "mo"
    assert "owner_exempt" not in blob  # the tab converts, it does not gate (D-44)
    assert params[26] == 1  # the CAS still closes the statement, after steps 41-42, 53, 56
    # and 69
    assert stored.time_periods.hours_per_day == 10
    assert stored.time_periods.use_assigned_calendar_hours is False
