from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone
import json
import sqlite3

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.project_schedule_settings_repository import (
    ProjectScheduleSettings,
    ProjectScheduleSettingsPersistenceError,
    PostgresProjectScheduleSettingsRepository,
    SQLiteProjectScheduleSettingsRepository,
    _from_payload,
    _payload,
)
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode
from construction_pm.scheduling.calendar_context import CalendarReference, RelationshipLagCalendar
from construction_pm.scheduling.calendar_system import CalendarSystem
from construction_pm.scheduling.schedule_options import (
    CriticalActivityPathType,
    OutOfSequenceScheduleType,
    PriorityListItem,
    PrioritySortOrder,
    ScheduleMode,
    ScheduleOptions,
    StartToStartLagCalculationType,
    TotalFloatCalculationType,
)


def scope(revision: int = 7, tenant: str = "T-1", project: str = "P-1") -> BackendScope:
    return BackendScope(tenant, project, revision)


def date_settings(revision: int = 7) -> ProjectScheduleSettings:
    options = ScheduleOptions(
        mode=ScheduleMode.ALAP,
        compute_total_float_type=TotalFloatCalculationType.FINISH_FLOAT,
        critical_activity_float_threshold=0.5,
        critical_activity_path_type=CriticalActivityPathType.LONGEST_PATH,
        make_open_ended_activities_critical=True,
        multiple_float_paths_enabled=True,
        maximum_multiple_float_paths=12,
        multiple_float_paths_ending_activity_object_id="END-1",
        multiple_float_paths_ending_activity_short_name="END",
        multiple_float_paths_use_total_float=False,
        min_float_to_preserve=4,
        out_of_sequence_schedule_type=OutOfSequenceScheduleType.PROGRESS_OVERRIDE,
        start_to_start_lag_calculation_type=StartToStartLagCalculationType.ACTUAL_START,
        relationship_lag_calendar=RelationshipLagCalendar.SUCCESSOR,
        use_expected_finish_dates=True,
        recalculate_resource_costs=True,
        calculate_float_based_on_finish_date=True,
        ignore_other_project_relationships=True,
        include_external_res_ass=True,
        level_all_resources=True,
        level_within_float=True,
        over_allocation_percentage=12.5,
        resource_list=("R-1", "R-2"),
        priority_list=(
            PriorityListItem("Total Float", PrioritySortOrder.ASCENDING),
            PriorityListItem("Late Start", PrioritySortOrder.DESCENDING),
        ),
        external_project_priority_limit=9,
        preserve_scheduled_early_and_late_dates=True,
        data_date=date(2026, 10, 15),
    )
    return ProjectScheduleSettings(
        scope=scope(revision),
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference(
            "CAL-PROJECT", "v3", "working-day", CalendarSystem.GREGORIAN
        ),
        project_start=date(2026, 10, 1),
        project_finish=date(2027, 3, 31),
        schedule_options=options,
        project_leveling_priority=23,
    )


def test_project_schedule_settings_round_trip_preserves_all_options_and_calendar_identity():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteProjectScheduleSettingsRepository(connection)
    original = date_settings()

    stored = repo.save(original, expected_revision=0)
    loaded = repo.get(scope())

    assert stored.record_revision == 1
    assert loaded == stored
    assert loaded is not None
    assert loaded.project_calendar == original.project_calendar
    assert loaded.schedule_options == original.schedule_options
    assert loaded.schedule_options.data_date == date(2026, 10, 15)
    assert loaded.schedule_options.resource_list == ("R-1", "R-2")
    assert loaded.schedule_options.priority_list == original.schedule_options.priority_list
    assert loaded.project_leveling_priority == 23


def test_project_schedule_settings_update_requires_exact_record_revision():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteProjectScheduleSettingsRepository(connection)
    repo.save(date_settings(), expected_revision=0)

    changed = replace(
        date_settings(),
        project_finish=date(2027, 4, 30),
        project_leveling_priority=24,
    )
    saved = repo.save(changed, expected_revision=1)
    assert saved.record_revision == 2
    assert repo.get(scope()) == saved

    with pytest.raises(ProjectScheduleSettingsPersistenceError, match="REVISION_CONFLICT"):
        repo.save(changed, expected_revision=1)


def test_project_schedule_settings_fails_closed_on_missing_or_stale_project_revision():
    repo = SQLiteProjectScheduleSettingsRepository(sqlite3.connect(":memory:"))
    assert repo.get(scope()) is None
    repo.save(date_settings())

    with pytest.raises(ProjectScheduleSettingsPersistenceError, match="REVISION_CONFLICT"):
        repo.get(scope(8))
    with pytest.raises(ProjectScheduleSettingsPersistenceError, match="REVISION_CONFLICT"):
        repo.save(date_settings(revision=8), expected_revision=1)


def test_project_schedule_settings_rejects_calendar_mode_mismatch_and_naive_datetime():
    with pytest.raises(
        ProjectScheduleSettingsPersistenceError,
        match="PROJECT_CALENDAR_KIND_MODE_MISMATCH",
    ):
        ProjectScheduleSettings(
            scope=scope(),
            mode=AuthoritativeScheduleMode.DATE_BASED,
            project_calendar=CalendarReference("CAL-1", "1", "working-time"),
            project_start=date(2026, 10, 1),
            schedule_options=ScheduleOptions(),
            project_leveling_priority=10,
        ).validate()

    with pytest.raises(
        ProjectScheduleSettingsPersistenceError,
        match="TIMEZONE_REQUIRED_FOR_PROJECT_START",
    ):
        ProjectScheduleSettings(
            scope=scope(),
            mode=AuthoritativeScheduleMode.TIME_AWARE,
            project_calendar=CalendarReference("CAL-1", "1", "working-time"),
            project_start=datetime(2026, 10, 1, 8, 0),
            schedule_options=ScheduleOptions(),
            project_leveling_priority=10,
        ).validate()


def test_time_aware_project_schedule_settings_preserve_timezone_precision():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteProjectScheduleSettingsRepository(connection)
    original = ProjectScheduleSettings(
        scope=scope(),
        mode=AuthoritativeScheduleMode.TIME_AWARE,
        project_calendar=CalendarReference(
            "CAL-TIME", "2026.10", "working-time", CalendarSystem.GREGORIAN
        ),
        project_start=datetime.fromisoformat("2026-10-01T08:15:30.123456+02:00"),
        project_finish=datetime.fromisoformat("2026-10-31T17:45:00.654321+02:00"),
        schedule_options=ScheduleOptions(data_date=date(2026, 10, 15)),
        project_leveling_priority=10,
    )

    repo.save(original, expected_revision=0)
    loaded = repo.get(scope())

    assert loaded == replace(original, record_revision=1)
    assert loaded is not None
    assert loaded.project_start.isoformat() == "2026-10-01T08:15:30.123456+02:00"
    assert loaded.project_finish.isoformat() == "2026-10-31T17:45:00.654321+02:00"


def test_sqlite_settings_repository_preserves_caller_owned_transaction(tmp_path):
    database = str(tmp_path / "settings-transaction.sqlite")
    writer = sqlite3.connect(database)
    repo = SQLiteProjectScheduleSettingsRepository(writer)
    original = date_settings()

    reader = sqlite3.connect(database)
    reader_repo = SQLiteProjectScheduleSettingsRepository(reader)

    writer.execute("BEGIN")
    repo.save(original, expected_revision=0)
    assert reader_repo.get(scope()) is None

    writer.rollback()
    assert reader_repo.get(scope()) is None
    reader.close()
    writer.close()


def test_sqlite_settings_repository_detects_payload_tampering():
    connection = sqlite3.connect(":memory:")
    repo = SQLiteProjectScheduleSettingsRepository(connection)
    repo.save(date_settings())
    connection.execute(
        "UPDATE project_schedule_settings SET canonical_payload=? WHERE tenant_id=? AND project_id=?",
        ('{"tampered":true}', "T-1", "P-1"),
    )
    connection.commit()

    with pytest.raises(ProjectScheduleSettingsPersistenceError, match="SETTINGS_HASH_MISMATCH"):
        repo.get(scope())


@pytest.fixture(scope="module")
def postgres_dsn():
    import os

    dsn = os.getenv("P6_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("P6_TEST_POSTGRES_DSN is not configured")
    return dsn


def test_postgres_project_schedule_settings_round_trip(postgres_dsn):
    psycopg = pytest.importorskip("psycopg")
    connection = psycopg.connect(postgres_dsn)
    repo = PostgresProjectScheduleSettingsRepository(connection)
    repo.initialize()
    connection.commit()
    try:
        connection.execute("DELETE FROM project_schedule_settings WHERE tenant_id=%s AND project_id=%s", ("T-1", "P-1"))
        connection.commit()
        original = date_settings()
        with connection.transaction():
            stored = repo.save(original, expected_revision=0)
        assert stored.record_revision == 1
        assert repo.get(scope()) == stored
    finally:
        connection.execute("DELETE FROM project_schedule_settings WHERE tenant_id=%s AND project_id=%s", ("T-1", "P-1"))
        connection.commit()
        connection.close()


def test_the_calculations_link_option_round_trips_and_defaults_unmarked():
    """Help Ch.16 printed p.13 of 79 states the checkbox; the record is what remembers it.

    The default is the unmarked box rather than a guess, and because the option lives on the
    settings record it travels with the project, not with one window's request (audit decision
    D6).
    """

    connection = sqlite3.connect(":memory:")
    repo = SQLiteProjectScheduleSettingsRepository(connection)

    assert date_settings().link_planned_and_at_completion is False
    off = repo.save(date_settings(), expected_revision=0)
    assert off.link_planned_and_at_completion is False

    on = repo.save(
        replace(date_settings(), link_planned_and_at_completion=True),
        expected_revision=off.record_revision,
    )
    assert on.link_planned_and_at_completion is True
    assert repo.get(scope()).link_planned_and_at_completion is True
    # The stored payload states the field, so a reader outside this class sees it too.
    row = connection.execute(
        "SELECT canonical_payload FROM project_schedule_settings"
    ).fetchone()[0]
    assert json.loads(row)["link_planned_and_at_completion"] is True


def test_a_record_written_before_the_option_existed_reads_as_unmarked():
    """No migration rewrites history: a schema_version 1 payload is Help's unmarked box.

    Refusing it would lock every project that stored settings before this option existed out
    of its own schedule window, and the option's absence is exactly the state pages.txt:39734
    describes for a checkbox nobody marked.
    """

    payload = _payload(date_settings())
    del payload["link_planned_and_at_completion"]
    payload["schema_version"] = 1
    legacy = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    loaded = _from_payload(scope(), legacy, record_revision=1)

    assert loaded.link_planned_and_at_completion is False
    assert loaded.scope == scope()
    assert loaded.project_leveling_priority == 23


def test_a_current_record_that_omits_the_option_is_a_truncated_write():
    """Version 2 always writes the key, so a v2 payload without it is damage, not age."""

    payload = _payload(date_settings())
    del payload["link_planned_and_at_completion"]
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))

    with pytest.raises(ProjectScheduleSettingsPersistenceError) as refused:
        _from_payload(scope(), raw, record_revision=1)

    assert "INVALID_STORED_SETTINGS_PAYLOAD" in str(refused.value)


def test_a_foreign_link_value_is_refused_by_validation_and_by_the_stored_payload():
    """The box has two states; a string, a number or null is a contract mistake either way."""

    with pytest.raises(ProjectScheduleSettingsPersistenceError) as refused:
        replace(date_settings(), link_planned_and_at_completion="yes").validate()
    assert "INVALID_LINK_PLANNED_AND_AT_COMPLETION" in str(refused.value)

    payload = _payload(date_settings())
    payload["link_planned_and_at_completion"] = "yes"
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with pytest.raises(ProjectScheduleSettingsPersistenceError) as stored:
        _from_payload(scope(), raw, record_revision=1)
    # A damaged record reports the payload it damaged, the way every other field in this
    # decoder does; the field-named code above is what a caller writing the setting hears.
    assert "INVALID_STORED_SETTINGS_PAYLOAD" in str(stored.value)
