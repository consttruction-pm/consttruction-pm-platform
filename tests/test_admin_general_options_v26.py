"""Admin, Admin Preferences - General tab as G57535-02 (ch. 12) describes it.

The printed procedure (ch. 12 printed p. 5) is three controls and nothing else:
step 2 "Click the General tab, then type a new code separator character in the
Code Separator section", step 3 "In the Starting Day of Week section, select the
day on which you want the workweek to begin", and "In the Activity Duration
section, type a default activity duration in minutes, hours, days, weeks, months,
or years". The field definitions (ch. 14 printed p. 72) add the scope: the
separator is "the character that separates cost account and activity codes to
indicate hierarchy levels", and the week start is "the first day of the week for
global, project, and resource calendars" - a note on p. 5 repeats that it "applies
to all global, project, and resource calendars". The same chapter (printed p. 3)
says "While all users can view these settings, a user must have special security
privileges to edit them", and no printed page gives a starting value for any of the
three, so an unset General tab is the shipped default (Decision Register
D-601/D-602/D-603/D-604).

The route-level tests drive the same HTTP surface the web client uses, so every
assertion is a behaviour an administrator can observe in the dialog box.

The end of the file covers the same dialog's Options tab. Two of its printed fields
are implemented: Invalid document types - ch. 12 printed p. 3 "type a comma-separated
list of file types in the Invalid document types field", defined in ch. 14 printed
p. 108 as the types "P6 Professional should not accept for upload of documents"
(D-606) - and the Exception Site List of ch. 12 printed p. 4, whose rows are stored,
read back and refused here (D-607).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

from construction_pm.administration_persistence import (
    RECOMMENDED_INVALID_DOCUMENT_TYPES,
    AdministrationPersistenceError,
    AdministrationPreferences,
    INDUSTRY_TYPES,
    ONLINE_HELP_DEFAULT_URL,
    PostgresAdministrationStore,
    SQLiteAdministrationStore,
    WEEK_START_DAYS,
    parse_invalid_document_types,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from tests.test_admin_currencies_v26 import _request
from tests.test_administration_api import BASE
from tests.test_postgres_administration_store import FakeConnection, Result
from tests.test_preview_documents import DOCUMENTS, _binary_request, _payload

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)

# The fields every preferences body carries, so a General-tab test changes only
# what it is about.
_BASE = {
    "currency": "USD",
    "unit_of_measure": "day",
    "date_display": "gregorian",
    "decimal_places": 2,
    "fiscal_year_start_month": 1,
    "wbs_category_name": "Project Phase",
}


def _body(**overrides) -> dict:
    payload = dict(_BASE)
    payload.update(overrides)
    return payload


def _entity(**overrides) -> AdministrationPreferences:
    payload = {
        "tenant_id": "T",
        "project_id": "P",
        "currency": "USD",
        "unit_of_measure": "day",
        "date_display": "gregorian",
        "decimal_places": 2,
        "fiscal_year_start_month": 1,
        "wbs_category_name": "Project Phase",
    }
    payload.update(overrides)
    return AdministrationPreferences(**payload)


def _put(app, cookie: str, body: dict):
    return _request(app, "PUT", f"{BASE}/preferences", body=body, cookie=cookie)


# -- the printed defaults -------------------------------------------------


def test_an_unset_general_tab_keeps_every_field_blank(tmp_path: Path) -> None:
    """No printed page gives a starting value, so nothing is pre-filled."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["code_separator"] == ""
        assert saved["week_start_day"] == ""
        assert saved["default_activity_duration"] == ""
        assert saved["invalid_document_types"] == ""
        assert saved["revision"] == 0
    finally:
        runtime.close()


def test_the_general_tab_round_trips(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=0,
                code_separator="/",
                week_start_day="saturday",
                default_activity_duration="5d",
            ),
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["revision"] == 1
        assert saved["code_separator"] == "/"
        assert saved["week_start_day"] == "saturday"
        assert saved["default_activity_duration"] == "5d"

        status, body = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert status == 200, body[:400]
        reread = json.loads(body)
        assert (
            reread["code_separator"],
            reread["week_start_day"],
            reread["default_activity_duration"],
        ) == ("/", "saturday", "5d")
    finally:
        runtime.close()


# -- global code separator -------------------------------------------------


@pytest.mark.parametrize("separator", ["/", "-", ".", ":", "_"])
def test_a_single_printable_separator_is_accepted(separator: str) -> None:
    """p. 5 step 2 types "a new code separator character", one at a time."""

    assert _entity(code_separator=separator).validate() is None


@pytest.mark.parametrize("separator", ["//", "/-", " ", "\t", "\n"])
def test_a_separator_that_is_not_one_visible_character_is_refused(
    separator: str,
) -> None:
    with pytest.raises(AdministrationPersistenceError) as error:
        _entity(code_separator=separator).validate()
    assert str(error.value) == "INVALID_ADMIN_CODE_SEPARATOR"


def test_the_separator_route_refuses_a_multi_character_value(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app, admin.session_id, _body(expected_revision=0, code_separator="//")
        )
        assert status == 400, body[:400]
        assert json.loads(body)["code"] == "INVALID_ADMIN_CODE_SEPARATOR"
        # The refused write leaves the stored row untouched.
        status, body = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert json.loads(body)["code_separator"] == ""
    finally:
        runtime.close()


# -- starting day of week --------------------------------------------------


def test_the_seven_printed_weekdays_are_the_only_choices() -> None:
    """p. 5 step 3 selects a day of the week from the list (D-602)."""

    assert WEEK_START_DAYS == (
        "sunday",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
    )
    for day in WEEK_START_DAYS:
        assert _entity(week_start_day=day).validate() is None
    for day in ("funday", "mon", "SATURDAY ", None):
        with pytest.raises(AdministrationPersistenceError) as error:
            _entity(week_start_day=day).validate()
        assert str(error.value) == "INVALID_ADMIN_WEEK_START_DAY"


def test_the_route_normalizes_the_week_start_choice(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, week_start_day="  SUNDAY  "),
        )
        assert status == 200, body[:400]
        assert json.loads(body)["week_start_day"] == "sunday"
    finally:
        runtime.close()


# -- default activity duration --------------------------------------------


@pytest.mark.parametrize("duration", ["1m", "90h", "5d", "2w", "1mo", "1y"])
def test_the_six_printed_duration_units_are_accepted(duration: str) -> None:
    """p. 5 step 3 types a duration "in minutes, hours, days, weeks, months, or
    years" - and the stored form is a whole count plus one of those six units."""

    assert _entity(default_activity_duration=duration).validate() is None


@pytest.mark.parametrize(
    "duration",
    ["5", "d", "5x", "5h30", "2.5d", "-3d", "d5", "5 minutes", None, 5],
)
def test_a_duration_outside_that_form_is_refused(duration: object) -> None:
    with pytest.raises(AdministrationPersistenceError) as error:
        _entity(default_activity_duration=duration).validate()
    assert str(error.value) == "INVALID_ADMIN_ACTIVITY_DURATION"


def test_the_route_normalizes_a_typed_duration(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, default_activity_duration=" 5D "),
        )
        assert status == 200, body[:400]
        # "5D" is the day unit the printed list names, not a different measure.
        assert json.loads(body)["default_activity_duration"] == "5d"
    finally:
        runtime.close()


# -- absent key means unchanged -------------------------------------------


def test_a_body_without_the_general_keys_keeps_the_stored_values(
    tmp_path: Path,
) -> None:
    """The Preferences dialog sends the fields it shows; a key it never mentions
    means "unchanged", the same rule p. 59 sets for the password policy."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=0,
                code_separator="-",
                week_start_day="monday",
                default_activity_duration="2w",
            ),
        )
        assert status == 200, body[:400]

        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=1, unit_of_measure="hour"),
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["unit_of_measure"] == "hour"
        assert (
            saved["code_separator"],
            saved["week_start_day"],
            saved["default_activity_duration"],
        ) == ("-", "monday", "2w")
    finally:
        runtime.close()


def test_an_empty_general_value_clears_it_rather_than_keeping_it(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=0,
                code_separator=":",
                week_start_day="friday",
                default_activity_duration="1mo",
            ),
        )
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=1,
                code_separator="",
                week_start_day="",
                default_activity_duration="",
            ),
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert (
            saved["code_separator"],
            saved["week_start_day"],
            saved["default_activity_duration"],
        ) == ("", "", "")
        assert saved["revision"] == 2
    finally:
        runtime.close()


def test_a_stale_revision_still_refuses_the_general_write(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        _put(runtime.app, admin.session_id, _body(expected_revision=0, code_separator="/"))
        status, body = _put(
            runtime.app, admin.session_id, _body(expected_revision=0, code_separator="-")
        )
        assert status == 409, body[:400]
        assert json.loads(body)["code"] == "ADMIN_PREFERENCES_REVISION_CONFLICT"
    finally:
        runtime.close()


# -- who may edit ---------------------------------------------------------


def test_every_role_can_view_the_general_tab_and_only_admins_edit_it(
    tmp_path: Path,
) -> None:
    """ch. 12 printed p. 3: all users can view the preferences, editing needs the
    security privilege."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, code_separator="/", week_start_day="sunday"),
        )
        for account in (viewer, planner):
            status, body = _request(
                runtime.app, "GET", f"{BASE}/preferences", cookie=account.session_id
            )
            assert status == 200, body[:400]
            saved = json.loads(body)
            assert (saved["code_separator"], saved["week_start_day"]) == ("/", "sunday")
            status, body = _put(
                runtime.app,
                account.session_id,
                _body(expected_revision=1, code_separator="-"),
            )
            assert status == 403, body[:400]
    finally:
        runtime.close()


# -- the stores ------------------------------------------------------------


def test_the_sqlite_store_converges_a_database_predating_the_general_tab(
    tmp_path: Path,
) -> None:
    """Migration step 37 is Postgres-only, so a stored SQLite file from before the
    General tab has to gain its columns on open, keeping what it already stored."""

    connection = sqlite3.connect(tmp_path / "stored.sqlite3")
    connection.execute(
        """CREATE TABLE project_administration_preferences (
            tenant_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            currency TEXT NOT NULL,
            unit_of_measure TEXT NOT NULL,
            date_display TEXT NOT NULL,
            decimal_places INTEGER NOT NULL,
            fiscal_year_start_month INTEGER NOT NULL,
            wbs_category_name TEXT NOT NULL DEFAULT 'Project Phase',
            view_currency TEXT NOT NULL DEFAULT '',
            password_policy_enabled INTEGER NOT NULL DEFAULT 0,
            revision INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            PRIMARY KEY (tenant_id, project_id)
        )"""
    )
    connection.execute(
        """INSERT INTO project_administration_preferences
           (tenant_id, project_id, currency, unit_of_measure, date_display,
            decimal_places, fiscal_year_start_month, wbs_category_name,
            view_currency, password_policy_enabled, revision, updated_at,
            updated_by)
           VALUES ('T', 'P', 'USD', 'day', 'gregorian', 2, 1, 'Project Phase',
                   'EUR', 1, 4, '2026-12-05T00:00:00+00:00', 'preview-admin')"""
    )
    connection.commit()

    store = SQLiteAdministrationStore(connection)
    store.initialize()

    before = store.read_preferences("T", "P")
    assert (before.code_separator, before.week_start_day) == ("", "")
    # Migration step 38's column converges in the same open, unset rather than 404.
    assert before.invalid_document_types == ""
    # Step 39's site column converges on the empty list, which launches nothing.
    assert before.exception_sites == ()
    assert (before.revision, before.view_currency, before.password_policy_enabled) == (
        4,
        "EUR",
        True,
    )

    store.write_preferences(
        _entity(
            tenant_id="T",
            project_id="P",
            currency="USD",
            unit_of_measure="day",
            date_display="gregorian",
            decimal_places=2,
            fiscal_year_start_month=1,
            wbs_category_name="Project Phase",
            view_currency="EUR",
            password_policy_enabled=True,
            code_separator="/",
            week_start_day="wednesday",
            default_activity_duration="8h",
            invalid_document_types=".exe, .js",
        ),
        expected_revision=4,
        actor_id="preview-admin",
        occurred_at=NOW,
    )
    after = store.read_preferences("T", "P")
    assert (
        after.code_separator,
        after.week_start_day,
        after.default_activity_duration,
    ) == ("/", "wednesday", "8h")
    assert after.invalid_document_types == ".exe, .js"
    assert after.revision == 5
    connection.close()


def test_the_postgres_twin_selects_and_writes_the_general_columns() -> None:
    stored = _entity(
        tenant_id="T",
        project_id="P",
        currency="USD",
        unit_of_measure="day",
        date_display="gregorian",
        decimal_places=2,
        fiscal_year_start_month=1,
        wbs_category_name="Project Phase",
        code_separator="/",
        week_start_day="saturday",
        default_activity_duration="5d",
        invalid_document_types=".exe, .js",
        # The shape a preferences dialog posts: a marked row as the tab's pair, a bare
        # string as an unmarked row (ch. 12 printed p. 4: "Marked websites are
        # launchable by users").
        exception_sites=[
            {"template": "https://*.magnacorp.com", "is_launchable": True},
            "https://www.magnacorp.com/document",
        ],
        # Industry tab (ch. 12 printed p. 9, ch. 14 printed p. 91): one of the four keys.
        industry_type="utilities_oil_gas",
    )
    connection = FakeConnection(Result(rowcount=1), Result(), Result(rowcount=1))

    PostgresAdministrationStore(connection).write_preferences(
        stored, expected_revision=0, actor_id="preview-admin", occurred_at=NOW
    )

    insert_sql, insert_params = connection.calls[0]
    for column in (
        "code_separator",
        "week_start_day",
        "default_activity_duration",
        "invalid_document_types",
        "exception_sites",
        "online_help_url",
        "online_help_f1_enabled",
        "industry_type",
    ):
        assert column in insert_sql, column
    # Index 9 is the policy flag, and the entity never set it: ch. 14 printed p. 72
    # marks the checkbox by default, so an untouched dialog writes 1 (step 40).
    assert insert_params[9:14] == (1, "/", "saturday", "5d", ".exe, .js")
    # The list is stored as one array in the tab's own order, with every row normalized
    # to the same {"template", "is_launchable"} shape.
    assert json.loads(insert_params[14]) == [
        {"template": "https://*.magnacorp.com", "is_launchable": True},
        {"template": "https://www.magnacorp.com/document", "is_launchable": False},
    ]
    # The integrated row keeps the three Preferences tabs as JSON cells beside the
    # General columns (id_lengths, data_limits, time_periods); step 41 appends the
    # Online Help pair after them, step 42 the Industry-tab choice after the pair, and
    # step 56 the Options tab's summarization section after that, so the CAS parameter
    # that closes the statement sits four places further along than it did before
    # either line landed.
    assert json.loads(insert_params[15]) == json.loads(
        json.dumps(stored.id_lengths.as_dict())
    )
    assert json.loads(insert_params[16]) == json.loads(
        json.dumps(stored.data_limits.as_dict())
    )
    assert json.loads(insert_params[17]) == json.loads(
        json.dumps(stored.time_periods.as_dict())
    )
    # The Online Help pair follows the JSON tabs (step 41). The entity set neither
    # field, so the write carries the URL printed as the default and the unmarked
    # checkbox (ch. 14 printed p. 108).
    assert insert_params[18:20] == (ONLINE_HELP_DEFAULT_URL, 0)
    # The Industry tab's choice follows the Online Help pair (step 42); the entity chose
    # Utilities, so the write carries its key unchanged.
    assert insert_params[20] == "utilities_oil_gas"
    assert insert_params[21] == 1  # the revision this write produces
    # Step 56 appends the "Select summarization periods" section last (ch. 11 printed p. 9,
    # ch. 14 printed p. 108); this entity never set it, so the cell holds the printed
    # starting state rather than an empty object.
    assert json.loads(insert_params[24]) == {
        "by_calendar": True,
        "by_financial_period": False,
        "wbs_interval": "month",
        "resource_interval": "month",
    }
    # The Earned Value tab follows the summarization section (ch. 12 printed p. 7,
    # ch. 14 printed p. 57). This entity never opened it, so the cell holds the three
    # values CUBI measured with before the tab existed, not an empty object.
    assert json.loads(insert_params[25]) == {
        "performance_technique": "ACTIVITY_PERCENT_COMPLETE",
        "etc_technique": "REMAINING_COST",
        "performance_factor": None,
        "calculation_mode": "PLANNED_VALUES_PLANNED_DATES",
    }
    assert insert_params[26] == 0  # the CAS revision
    # The row carries one bound value per placeholder; a column added without its
    # placeholder (or the reverse) would fail only against a live Postgres server.
    assert insert_sql.count("%s") == len(insert_params)

    reader = FakeConnection(
        Result(
            [
                (
                    "USD",
                    "day",
                    "gregorian",
                    2,
                    1,
                    "Project Phase",
                    "",
                    0,
                    "/",
                    "saturday",
                    "5d",
                    ".exe,.js",
                    '[{"template":"https://*.magnacorp.com","is_launchable":true}]',
                    '{}',
                    '{}',
                    '{"hours_per_day": 8}',
                    "http://intranet.example/p6help/",
                    1,
                    "utilities_oil_gas",
                    7,
                    "2026-12-06T00:00:00+00:00",
                    "preview-admin",
                    # Step 56's cell closes the SELECT list (ch. 11 printed p. 9). This row
                    # records the opposite of the printed default for one box only, so the
                    # read below proves the section comes from the cell and not from defaults.
                    '{"by_calendar": false, "by_financial_period": true,'
                    ' "wbs_interval": "week", "resource_interval": "day"}',
                    # Step 69's cell closes the SELECT list (ch. 12 printed p. 7 of 49,
                    # ch. 14 printed p. 57 of 187). This row stores a technique, a factor and
                    # a mode no default produces, so the read below proves the tab comes from
                    # the cell rather than from the shipped section.
                    '{"performance_technique": "FIFTY_FIFTY",'
                    ' "etc_technique": "USER_PF",'
                    ' "performance_factor": "1.25",'
                    ' "calculation_mode": "BASELINE_AT_COMPLETION_CURRENT_DATES"}',
                )
            ]
        )
    )
    row = PostgresAdministrationStore(reader).read_preferences("T", "P")
    select_sql = reader.calls[0][0]
    assert "code_separator, week_start_day" in select_sql
    assert "default_activity_duration, invalid_document_types" in select_sql
    assert "exception_sites, id_lengths" in select_sql
    assert "online_help_url, online_help_f1_enabled, industry_type" in select_sql
    assert "revision, updated_at, updated_by" in select_sql
    assert "updated_by, summarize_periods" in " ".join(select_sql.split())
    # The tab closes the list, which is what keeps every index the readers above rely on.
    assert "summarize_periods, earned_value" in " ".join(select_sql.split())
    assert (row.code_separator, row.week_start_day, row.default_activity_duration) == (
        "/",
        "saturday",
        "5d",
    )
    assert row.invalid_document_types == ".exe,.js"
    assert [(site.template, site.is_launchable) for site in row.exception_sites] == [
        ("https://*.magnacorp.com", True)
    ]
    # The pair is read back from the columns the tab wrote, in the positions step 41
    # gives them (ch. 12 printed p. 8, ch. 14 printed p. 108).
    assert row.online_help_url == "http://intranet.example/p6help/"
    assert row.online_help_f1_enabled is True
    assert row.industry_type == "utilities_oil_gas"
    assert row.as_dict()["industry_terminology"] == "budgeted"
    assert row.as_dict()["industry_startup_window"] == "projects"
    assert row.revision == 7
    # The row read here stores 0, which is an administrator who cleared the box; the
    # marked default of p. 72 applies to an absent row, never to a stored decision.
    assert row.password_policy_enabled is False
    # The summarization section reads from that last cell rather than from the shipped
    # defaults: the stored row flips both boxes against their printed starting state and
    # moves both intervals, so a reader that ignored the cell could not reproduce it.
    assert row.summarize_periods.as_dict() == {
        "by_calendar": False,
        "by_financial_period": True,
        "wbs_interval": "week",
        "resource_interval": "day",
    }
    assert row.as_dict()["summarize_periods_modes"] == ["financial"]
    # The Earned Value tab reads its own last cell the same way: 50/50 with a user factor
    # and the At-Completion mode are none of them a default (ch. 14 printed p. 57).
    assert row.earned_value.as_dict() == {
        "performance_technique": "FIFTY_FIFTY",
        "etc_technique": "USER_PF",
        "performance_factor": "1.25",
        "calculation_mode": "BASELINE_AT_COMPLETION_CURRENT_DATES",
    }
    assert row.as_dict()["earned_value"] == row.earned_value.as_dict()
    assert (
        row.as_dict()["earned_value_labels"]
        == {
            "performance_technique": "50/50% Complete",
            "etc_technique": "PF =",
            "calculation_mode": "The baseline's At Completion values and current dates",
        }
    )


# -- the default duration reaches the activities it is meant for ----------
#
# ch. 12 printed p. 5: "You can specify the default activity duration for new
# activities added in all projects", with the note "the new default applies only
# to activities added after the change; existing activities are not affected".
# Those two sentences are the whole scope of these four tests (D-603).

ACTIVITY_PATH = "/api/projects/preview-rps-01/p6/activities"


def _create_activity(app, cookie: str, activity_id: str, **extra):
    payload = {
        "contract_version": "p6-activity-master-api.v1",
        "activity_id": activity_id,
        "name": "Default duration probe",
        "wbs_id": "WBS-RPS-CIVIL",
        **extra,
    }
    return _request(
        app, "POST", ACTIVITY_PATH, body=payload, cookie=cookie
    )


def test_the_stored_default_duration_becomes_a_new_activities_duration(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        saved = _put(
            runtime.app, admin.session_id, _body(expected_revision=0, default_activity_duration="3d")
        )
        assert saved[0] == 200, saved[1][:400]
        status, body = _create_activity(runtime.app, admin.session_id, "A-DEF-DAY")
        assert status == 201, body[:400]
        activity = json.loads(body)["activity"]
        assert (activity["duration_value"], activity["duration_unit"]) == (
            "3",
            "working-day",
        )
    finally:
        runtime.close()


def test_a_stored_hour_default_is_applied_as_working_hours(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, default_activity_duration="6h"),
        )
        status, body = _create_activity(runtime.app, admin.session_id, "A-DEF-HOUR")
        assert status == 201, body[:400]
        activity = json.loads(body)["activity"]
        assert (activity["duration_value"], activity["duration_unit"]) == (
            "6",
            "working-hour",
        )
    finally:
        runtime.close()


def test_an_unset_default_duration_still_requires_a_duration(tmp_path: Path) -> None:
    """No printed starting value (D-601), so an unset field changes nothing."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _create_activity(runtime.app, admin.session_id, "A-NO-DEF")
        assert status == 400, body[:400]
        assert "duration" in json.loads(body).get("code", "").lower()
    finally:
        runtime.close()


def test_a_default_the_activity_contract_cannot_hold_is_left_unapplied(
    tmp_path: Path,
) -> None:
    """A week/month/year/minute default needs the Time Periods conversion factors.

    The activity contract stores working days or working hours, and ch. 12's Time
    Periods tab is the page that prints the factors ("The values specified for
    Hours per Time Period are used to convert hours to other time increments").
    Until that tab is implemented the stored default is deliberately not applied
    with an invented factor, so the create request is refused exactly as an unset
    one is.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        revision = 0
        for stored in ("2w", "1mo", "1y", "45m"):
            saved = _put(
                runtime.app,
                admin.session_id,
                _body(expected_revision=revision, default_activity_duration=stored),
            )
            assert saved[0] == 200, (stored, saved[1][:400])
            revision = json.loads(saved[1])["revision"]
            status, body = _create_activity(
                runtime.app, admin.session_id, f"A-UNAPPLIED-{stored}"
            )
            assert status == 400, (stored, body[:400])
    finally:
        runtime.close()


def _activity_row(app, cookie: str, activity_id: str) -> dict:
    """Read one activity through the list route the web table uses."""

    status, body = _request(app, "GET", ACTIVITY_PATH, cookie=cookie)
    assert status == 200, body[:400]
    return next(
        item["activity"]
        for item in json.loads(body)["activities"]
        if item["activity"]["activity_id"] == activity_id
    )


def test_the_default_never_rewrites_an_activity_that_already_exists(
    tmp_path: Path,
) -> None:
    """ch. 12 printed p. 5 note: "existing activities are not affected"."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        stored = _activity_row(runtime.app, admin.session_id, "A140")
        saved = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, default_activity_duration="3d"),
        )
        assert saved[0] == 200, saved[1][:400]
        current = _activity_row(runtime.app, admin.session_id, "A140")
        assert (current["duration_value"], current["duration_unit"]) == (
            stored["duration_value"],
            stored["duration_unit"],
        )
    finally:
        runtime.close()


# -- the Options tab's invalid document types reach the upload path --------
#
# ch. 12 printed p. 3: "Prevent users from uploading potentially harmful files as
# documents in P6 Professional by providing a list of invalid file types. Oracle
# recommends that at least the default values of .exe, .com, .bat, .cmd, .vbs, .js,
# and .msi should be entered in this field." Its procedure is "Click the Options tab,
# then type a comma-separated list of file types in the Invalid document types
# field", and ch. 14 printed p. 108 defines the same field under Document Security as
# "a comma-separated list of file types P6 Professional should not accept for upload of
# documents" (D-606). The p. 3 note bounds the claim: "This is not intended to replace
# robust virus checking software and procedures", so none of these tests presents the
# list as the scan gate.

DOC_PATH = DOCUMENTS


def _upload(
    app,
    cookie: str,
    document_id: str,
    *,
    data: bytes,
    content_type: str,
    filename: str,
):
    return _binary_request(
        app,
        "POST",
        f"{DOC_PATH}/{document_id}/content",
        data=data,
        content_type=content_type,
        filename=filename,
        idempotency_key=f"types-{document_id}-{filename}",
        cookie=cookie,
    )


def _make_document(app, cookie: str, document_id: str) -> None:
    status, body = _request(
        app,
        "POST",
        DOC_PATH,
        body=_payload(
            document_id=document_id,
            title="Invalid type probe",
            idempotency_key=f"idem-types-{document_id}",
        ),
        cookie=cookie,
    )
    assert status == 200, body[:300]


def test_the_printed_recommendation_is_seven_dotted_types() -> None:
    assert RECOMMENDED_INVALID_DOCUMENT_TYPES == (
        ".exe",
        ".com",
        ".bat",
        ".cmd",
        ".vbs",
        ".js",
        ".msi",
    )
    # The list is printed with a space after every comma, so the parser has to read
    # the printed form and the compressed form alike.
    printed = ", ".join(RECOMMENDED_INVALID_DOCUMENT_TYPES)
    assert parse_invalid_document_types(printed) == frozenset(
        RECOMMENDED_INVALID_DOCUMENT_TYPES
    )
    assert parse_invalid_document_types(printed.replace(" ", "")) == parse_invalid_document_types(
        printed
    )
    # Unset blocks nothing; a malformed entry blocks nothing either, because a
    # consumer must never guess which half of a broken list was meant.
    assert parse_invalid_document_types("") == frozenset()
    assert parse_invalid_document_types("   ") == frozenset()
    assert parse_invalid_document_types("exe") is None


def test_the_options_tab_stores_the_comma_separated_list(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        printed = ", ".join(RECOMMENDED_INVALID_DOCUMENT_TYPES)
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, invalid_document_types=printed),
        )
        assert status == 200, body[:400]
        assert json.loads(body)["invalid_document_types"] == printed
        read = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert json.loads(read[1])["invalid_document_types"] == printed
    finally:
        runtime.close()


@pytest.mark.parametrize(
    "stored",
    ["exe", "*.exe", ".exe;", ".exe,,.com", ".exe .com", ".averylongtype"],
)
def test_a_type_the_field_would_not_have_accepted_is_refused(
    tmp_path: Path, stored: str
) -> None:
    """Every printed entry is a dot plus the type, so other spellings are refused."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, invalid_document_types=stored),
        )
        assert status == 400, body[:300]
        assert json.loads(body)["code"] == "INVALID_ADMIN_DOCUMENT_TYPES"
    finally:
        runtime.close()


def test_a_body_without_the_key_keeps_the_stored_list(tmp_path: Path) -> None:
    """A preferences write that omits the field must not silently clear it."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        first = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, invalid_document_types=".csv"),
        )
        assert first[0] == 200, first[1][:300]
        revision = json.loads(first[1])["revision"]
        second = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=revision, week_start_day="sunday"),
        )
        assert second[0] == 200, second[1][:300]
        assert json.loads(second[1])["invalid_document_types"] == ".csv"
    finally:
        runtime.close()


def test_a_listed_type_is_refused_at_upload_whatever_the_file_is_called(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        saved = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, invalid_document_types=".csv, .txt"),
        )
        assert saved[0] == 200, saved[1][:300]
        _make_document(runtime.app, planner.session_id, "DOC-TYPES-1")

        # The name claims a PDF, but the bytes are CSV: p. 3 blocks the type, so the
        # server-derived type decides and a typed filename cannot dodge it.
        blocked = _upload(
            runtime.app,
            planner.session_id,
            "DOC-TYPES-1",
            data=b"a,b\n1,2\n",
            content_type="text/csv",
            filename="ledger.pdf",
        )
        assert blocked[0] == 400, blocked[2][:300]
        assert json.loads(blocked[2])["code"] == "INVALID_DOCUMENT_TYPE"

        listed_text = _upload(
            runtime.app,
            planner.session_id,
            "DOC-TYPES-1",
            data=b"blocked too\n",
            content_type="text/plain",
            filename="notes.txt",
        )
        assert listed_text[0] == 400, listed_text[2][:300]
        assert json.loads(listed_text[2])["code"] == "INVALID_DOCUMENT_TYPE"

        # An unlisted type is untouched by the field.
        allowed = _upload(
            runtime.app,
            planner.session_id,
            "DOC-TYPES-1",
            data=b"%PDF-1.7\nallowed\n%%EOF\n",
            content_type="application/pdf",
            filename="plan.pdf",
        )
        assert allowed[0] == 201, allowed[2][:300]
        assert json.loads(allowed[2])["content"]["version"] == 1
    finally:
        runtime.close()


def test_an_unset_list_and_an_unmatchable_type_block_nothing(tmp_path: Path) -> None:
    """The field starts empty, and a type the product never derives cannot block a
    real upload - the accept-list in document_storage.py is the separate gate."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        _make_document(runtime.app, planner.session_id, "DOC-TYPES-2")
        unset = _upload(
            runtime.app,
            planner.session_id,
            "DOC-TYPES-2",
            data=b"a,b\n1,2\n",
            content_type="text/csv",
            filename="open.csv",
        )
        assert unset[0] == 201, unset[2][:300]

        revision = json.loads(
            _request(
                runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
            )[1]
        )["revision"]
        saved = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=revision, invalid_document_types=".exe, .msi"),
        )
        assert saved[0] == 200, saved[1][:300]
        _make_document(runtime.app, planner.session_id, "DOC-TYPES-3")
        still_allowed = _upload(
            runtime.app,
            planner.session_id,
            "DOC-TYPES-3",
            data=b"a,b\n1,2\n",
            content_type="text/csv",
            filename="still-open.csv",
        )
        assert still_allowed[0] == 201, still_allowed[2][:300]
    finally:
        runtime.close()


# -- the Exception Site List of the same tab (ch. 12 printed p. 4, D-607) --
#
# The printed tab is one template per row plus its checkbox, and p. 4 prints two rules
# for a template: it "must begin with one of the following: https:// http:// ftps://
# ftp:// mailto: telnet:" and "Site list paths cannot contain spaces. Use %20 in place
# of a space." Everything below is the storage of those rows through the same
# preferences surface the dialog uses; the launchable check itself is
# tests/test_exception_sites_v26.py.

_PRINTED_LIST = [
    {"template": "https://*.magnacorp.com", "is_launchable": True},
    {"template": "https://apps.magnacorp.com", "is_launchable": False},
]


def _preferences(runtime, session_id: str) -> dict:
    status, body = _request(
        runtime.app, "GET", f"{BASE}/preferences", cookie=session_id
    )
    assert status == 200, body[:300]
    return json.loads(body)


def test_the_site_list_round_trips_in_the_tabs_own_order(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, exception_sites=_PRINTED_LIST),
        )
        assert status == 200, body[:400]
        # The dialog's list is sortable, so what comes back is what was typed, in
        # order, with each row's checkbox.
        assert json.loads(body)["exception_sites"] == _PRINTED_LIST
        assert _preferences(runtime, admin.session_id)["exception_sites"] == _PRINTED_LIST
    finally:
        runtime.close()


def test_a_bare_template_is_stored_as_an_unmarked_row(tmp_path: Path) -> None:
    """"Checkbox: Marked websites are launchable by users" - a row with no checkbox is
    a row that launches nothing, which is the state a bare template is typed into."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, exception_sites=["https://www.magnacorp.com/document"]),
        )
        assert status == 200, body[:400]
        assert json.loads(body)["exception_sites"] == [
            {"template": "https://www.magnacorp.com/document", "is_launchable": False}
        ]
    finally:
        runtime.close()


@pytest.mark.parametrize(
    "template",
    [
        "www.magnacorp.com/document",  # no printed scheme
        "file:///share/documents",  # a scheme p. 4 does not list
        "https://www.magnacorp.com/Rice B/1MCSbdcXKQ",  # a path with a space
        "",  # nothing was typed
    ],
)
def test_a_template_the_field_would_not_have_accepted_is_refused(
    tmp_path: Path, template: str
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, exception_sites=[{"template": template}]),
        )
        assert status == 400, body[:300]
        assert json.loads(body)["code"] == "INVALID_ADMIN_SITE_TEMPLATE"
    finally:
        runtime.close()


@pytest.mark.parametrize(
    "payload",
    [
        "https://www.magnacorp.com",  # a typed string where the tab keeps a list
        [{"template": "https://a.example", "is_launchable": "yes"}],  # not a checkbox
        [42],  # not a row at all
    ],
)
def test_a_payload_that_is_not_a_site_list_is_refused(
    tmp_path: Path, payload: object
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, exception_sites=payload),
        )
        assert status == 400, body[:300]
        assert json.loads(body)["code"] == "INVALID_ADMIN_SITE_TEMPLATE"
    finally:
        runtime.close()


def test_a_write_that_never_mentions_the_list_keeps_the_stored_rows(
    tmp_path: Path,
) -> None:
    """A General-tab save comes from a dialog without the site control, so it must not
    clear the list (the same keep rule the document type list follows)."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        first = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, exception_sites=_PRINTED_LIST),
        )
        assert first[0] == 200, first[1][:300]
        second = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=json.loads(first[1])["revision"],
                week_start_day="sunday",
            ),
        )
        assert second[0] == 200, second[1][:300]
        assert json.loads(second[1])["exception_sites"] == _PRINTED_LIST
    finally:
        runtime.close()


def test_an_empty_list_clears_the_stored_rows(tmp_path: Path) -> None:
    """An explicit empty list is the tab with its rows deleted, not a dialog that left
    the control out, so it stores the empty array that launches nothing."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        first = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, exception_sites=_PRINTED_LIST),
        )
        assert first[0] == 200, first[1][:300]
        second = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=json.loads(first[1])["revision"], exception_sites=[]),
        )
        assert second[0] == 200, second[1][:300]
        assert json.loads(second[1])["exception_sites"] == []
        assert _preferences(runtime, admin.session_id)["exception_sites"] == []
    finally:
        runtime.close()


def test_choosing_a_view_currency_keeps_the_site_list(tmp_path: Path) -> None:
    """Admin, Currencies writes the same preferences row, so the site rows ride along
    with it instead of being dropped."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        saved = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, exception_sites=_PRINTED_LIST),
        )
        assert saved[0] == 200, saved[1][:300]
        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/preferences/view-currency",
            body={
                "currency_id": "USD",
                "expected_revision": json.loads(saved[1])["revision"],
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:300]
        assert _preferences(runtime, admin.session_id)["exception_sites"] == _PRINTED_LIST
    finally:
        runtime.close()


# -- the one printed default on this dialog (ch. 14 printed p. 72, D-605 row 2) --
#
# Every other field of the dialog has no printed starting value, which is why D-601
# leaves them blank. The Password Policy checkbox is the exception: "The Enable password
# policy checkbox is marked by default. … password limitations are not put into effect
# until this checkbox is marked. If this checkbox is not marked, passwords can be up to
# 20 characters in length, according to the original password policy."


def test_the_password_policy_checkbox_starts_marked(tmp_path: Path) -> None:
    """A project nobody has configured shows the marked box, so the 8/alpha+numeric
    rule of G57530-01 p. 59 is what its Add dialog enforces from the first boot."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        saved = _preferences(runtime, admin.session_id)
        assert saved["password_policy_enabled"] is True
        # The rest of the dialog still has no printed default (D-601).
        assert saved["code_separator"] == ""
        assert saved["week_start_day"] == ""
        assert saved["exception_sites"] == []
    finally:
        runtime.close()


def test_an_unrelated_write_keeps_a_cleared_checkbox_cleared(tmp_path: Path) -> None:
    """Clearing the box is a decision; a later General-tab save that never mentions it
    must not restore the marked default."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        first = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, password_policy_enabled=False),
        )
        assert first[0] == 200, first[1][:300]
        assert json.loads(first[1])["password_policy_enabled"] is False
        second = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=json.loads(first[1])["revision"],
                code_separator="|",
            ),
        )
        assert second[0] == 200, second[1][:300]
        assert json.loads(second[1])["password_policy_enabled"] is False
        assert _preferences(runtime, admin.session_id)["password_policy_enabled"] is False
    finally:
        runtime.close()


def test_a_stored_cleared_row_is_not_retro_fitted(tmp_path: Path) -> None:
    """Migration step 40 moves the column default, never the rows: an existing 0 is
    indistinguishable from an administrator who cleared the box, and p. 72 prints no
    rule for overwriting one."""

    connection = sqlite3.connect(tmp_path / "deployed.sqlite3")
    connection.execute(
        """CREATE TABLE project_administration_preferences (
            tenant_id TEXT NOT NULL,
            project_id TEXT NOT NULL,
            currency TEXT NOT NULL,
            unit_of_measure TEXT NOT NULL,
            date_display TEXT NOT NULL,
            decimal_places INTEGER NOT NULL,
            fiscal_year_start_month INTEGER NOT NULL,
            wbs_category_name TEXT NOT NULL DEFAULT 'Project Phase',
            view_currency TEXT NOT NULL DEFAULT '',
            password_policy_enabled INTEGER NOT NULL DEFAULT 0,
            revision INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            PRIMARY KEY (tenant_id, project_id)
        )"""
    )
    connection.execute(
        """INSERT INTO project_administration_preferences VALUES
           ('T', 'P', 'USD', 'day', 'gregorian', 2, 1, 'Project Phase',
            '', 0, 3, '2026-12-05T00:00:00+00:00', 'preview-admin')"""
    )
    connection.commit()

    store = SQLiteAdministrationStore(connection)
    store.initialize()

    assert store.read_preferences("T", "P").password_policy_enabled is False
    connection.close()


# -- the Industry tab's four printed choices (D-612) ----------------------
#
# ch. 14 printed p. 91 names the four choices and says the choice "causes the
# application to use terminology and default settings for calculations that most
# closely align with the selected industry"; ch. 12 printed p. 9 prints the table
# that spells the two effects this product can carry: the terminology examples and
# the default startup window.


def test_the_industry_list_is_the_printed_four() -> None:
    assert INDUSTRY_TYPES == (
        "engineering_construction",
        "government_aerospace_defense",
        "high_technology_manufacturing_others",
        "utilities_oil_gas",
    )


@pytest.mark.parametrize(
    "industry,terminology,startup_window",
    [
        ("engineering_construction", "budgeted", "activities"),
        ("government_aerospace_defense", "planned", "projects"),
        ("high_technology_manufacturing_others", "planned", "projects"),
        ("utilities_oil_gas", "budgeted", "projects"),
    ],
)
def test_the_four_printed_industry_rows_map_to_their_printed_effects(
    industry: str, terminology: str, startup_window: str
) -> None:
    entity = _entity(industry_type=industry)
    entity.validate()
    saved = entity.as_dict()
    assert saved["industry_type"] == industry
    assert saved["industry_terminology"] == terminology
    assert saved["industry_startup_window"] == startup_window


def test_an_unset_industry_choice_derives_nothing() -> None:
    """Neither page prints a starting industry, so an unset row invents none."""

    entity = _entity()
    assert entity.industry_type == ""
    entity.validate()
    saved = entity.as_dict()
    assert saved["industry_terminology"] is None
    assert saved["industry_startup_window"] is None


def test_a_choice_outside_the_printed_four_is_refused() -> None:
    with pytest.raises(AdministrationPersistenceError) as error:
        _entity(industry_type="mining").validate()
    assert str(error.value) == "INVALID_ADMIN_INDUSTRY_TYPE"


def test_the_industry_choice_round_trips_and_survives_an_unrelated_write(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, industry_type="utilities_oil_gas"),
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        assert saved["industry_type"] == "utilities_oil_gas"
        assert saved["industry_terminology"] == "budgeted"
        assert saved["industry_startup_window"] == "projects"

        # A later General-tab write never mentions the Industry tab, so the route keeps
        # the stored choice instead of falling back to the empty string.
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=1, code_separator="/"),
        )
        assert status == 200, body[:400]
        assert json.loads(body)["industry_type"] == "utilities_oil_gas"

        status, body = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert status == 200, body[:400]
        assert json.loads(body)["industry_type"] == "utilities_oil_gas"
    finally:
        runtime.close()


# -- the Options tab's Online Help pair (step 41) --------------------------
#
# G57535-02 ch. 12 printed p. 8 is the procedure ("In the P6 Professional Online Help
# URL field: Leave the default URL to launch the version of the Help hosted by Oracle…
# Remove the URL to disable the Online Help option from the Help menu for all users…
# Select the Always launch Online Help for the F1 shortcut key and context-sensitive
# help option… Click OK"), and ch. 14 printed p. 108 is the field definition that
# prints both starting states. The tests below drive that procedure over the same HTTP
# surface the dialog uses, so a passing assertion is a behaviour an administrator can
# observe; the tab's own control lives in apps/web/src/workspace-administration.ts,
# which belongs to the parallel Administration line, so the surface stays backend-only
# here and is reported that way (D-606, D-612 precedent).


def test_the_help_url_starts_at_the_printed_default(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        saved = _preferences(runtime, admin.session_id)
        # ch. 14 printed p. 108: the field "is populated with the version hosted by
        # Oracle", and the F1 checkbox "is not selected by default".
        assert saved["online_help_url"] == ONLINE_HELP_DEFAULT_URL
        assert saved["online_help_f1_enabled"] is False
        assert saved["online_help_enabled"] is True
    finally:
        runtime.close()


def test_removing_the_url_disables_the_help_menu_option(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, online_help_url="", online_help_f1_enabled=False),
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        # p. 8 makes a removed URL a decision, not a gap: the stored row keeps the
        # empty string and the derived flag is what the Help menu reads.
        assert saved["online_help_url"] == ""
        assert saved["online_help_enabled"] is False
        assert _preferences(runtime, admin.session_id)["online_help_enabled"] is False
    finally:
        runtime.close()


def test_a_marked_f1_checkbox_with_a_blank_url_is_refused(tmp_path: Path) -> None:
    """p. 108 makes the checkbox unreachable once the URL is blank, so the combination
    describes a dialog that cannot be shown."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, online_help_url="", online_help_f1_enabled=True),
        )
        assert status == 400, body[:400]
        assert json.loads(body)["code"] == "INVALID_ADMIN_ONLINE_HELP"
        # The refused write moves no row: the revision is still the one before it.
        assert _preferences(runtime, admin.session_id)["revision"] == 0
    finally:
        runtime.close()


def test_the_route_trims_the_typed_url_the_way_the_field_does(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=0,
                online_help_url="  http://intranet.example/p6help/  ",
                online_help_f1_enabled=True,
            ),
        )
        assert status == 200, body[:400]
        saved = json.loads(body)
        # validate() refuses an untrimmed value, so a stored row is always the trimmed
        # text; the F1 checkbox rides along because the URL it needs is present.
        assert saved["online_help_url"] == "http://intranet.example/p6help/"
        assert saved["online_help_f1_enabled"] is True
        assert saved["online_help_enabled"] is True
    finally:
        runtime.close()


def test_an_unrelated_write_keeps_the_help_pair(tmp_path: Path) -> None:
    """A preferences body from a dialog with no Online Help control must not hand the
    Help menu its printed default back (ch. 12 printed p. 8)."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        first = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=0,
                online_help_url="http://intranet.example/p6help/",
                online_help_f1_enabled=True,
            ),
        )
        assert first[0] == 200, first[1][:400]
        second = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=1, invalid_document_types=".csv"),
        )
        assert second[0] == 200, second[1][:400]
        saved = json.loads(second[1])
        assert saved["online_help_url"] == "http://intranet.example/p6help/"
        assert saved["online_help_f1_enabled"] is True
        assert saved["invalid_document_types"] == ".csv"
    finally:
        runtime.close()


def test_the_help_pair_and_the_industry_choice_keep_each_other(tmp_path: Path) -> None:
    """The two Options-tab fields landed on different lines and share one row, so each
    write has to leave the other alone (p. 8 and p. 9 read together)."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        help_write = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, online_help_url="http://intranet.example/p6help/"),
        )
        assert help_write[0] == 200, help_write[1][:400]
        industry_write = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=1, industry_type="government_aerospace_defense"),
        )
        assert industry_write[0] == 200, industry_write[1][:400]
        saved = json.loads(industry_write[1])
        assert saved["industry_type"] == "government_aerospace_defense"
        assert saved["online_help_url"] == "http://intranet.example/p6help/"
        back = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=2, online_help_url=""),
        )
        assert back[0] == 200, back[1][:400]
        assert json.loads(back[1])["industry_type"] == "government_aerospace_defense"
    finally:
        runtime.close()


def test_a_fifth_industry_choice_is_refused_over_http(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, industry_type="mining"),
        )
        assert status == 400, body[:400]
        assert json.loads(body)["code"] == "INVALID_ADMIN_INDUSTRY_TYPE"
    finally:
        runtime.close()


def test_the_help_and_industry_fields_follow_the_same_edit_gate(tmp_path: Path) -> None:
    """G57535-02 ch. 14 printed p. 3: "While all users can view these settings, a user
    must have special security privileges to edit them" - the new fields inherit the
    preferences gate rather than opening a second one."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=0, industry_type="utilities_oil_gas"),
        )
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        saved = _preferences(runtime, viewer.session_id)
        assert saved["industry_type"] == "utilities_oil_gas"
        assert saved["online_help_url"] == ONLINE_HELP_DEFAULT_URL
        for key, value in (
            ("online_help_url", "http://intranet.example/p6help/"),
            ("industry_type", "engineering_construction"),
        ):
            status, body = _put(
                runtime.app,
                viewer.session_id,
                _body(expected_revision=1, **{key: value}),
            )
            assert status == 403, body[:400]
    finally:
        runtime.close()
def test_the_help_pair_and_industry_choice_survive_a_relogin(tmp_path: Path) -> None:
    """Signing out and back in restores the Options-tab values unchanged.

    The acceptance point is that the two merged Preferences commits are stored
    server-side, not in whatever the dialog happens to hold: after the session
    is revoked and a new one is issued for the same administrator, the printed
    Online Help pair (ch. 12 printed p. 4, ch. 14 printed p. 106-107) and the
    Industry choice (printed p. 4) come back byte-for-byte, revision included.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=0,
                online_help_url="http://intranet.example/p6help/",
                online_help_f1_enabled=True,
                industry_type="engineering_construction",
            ),
        )
        assert status == 200, body[:400]
        before = json.loads(body)
        assert before["online_help_enabled"] is True
        assert before["industry_terminology"] == "budgeted"

        # Sign out. The revoked cookie must stop working, otherwise the
        # "survives re-login" claim below proves nothing.
        runtime.sessions.revoke(admin.session_id)
        status, _ = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id
        )
        assert status == 401, (status, _[:200])

        # Sign back in under a different session id and read the row again.
        again = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert again.session_id != admin.session_id
        status, body = _request(
            runtime.app, "GET", f"{BASE}/preferences", cookie=again.session_id
        )
        assert status == 200, body[:400]
        after = json.loads(body)
        for key in (
            "online_help_url",
            "online_help_f1_enabled",
            "online_help_enabled",
            "industry_type",
            "industry_terminology",
            "industry_startup_window",
            "revision",
        ):
            assert after[key] == before[key], key
        assert after["online_help_url"] == "http://intranet.example/p6help/"
        assert after["industry_type"] == "engineering_construction"
        # p. 9 table: engineering/construction derives both columns, and both are
        # recomputed the same way in the restored session.
        assert after["industry_startup_window"] == "activities"
    finally:
        runtime.close()


def test_a_second_project_database_keeps_the_printed_help_default(
    tmp_path: Path,
) -> None:
    """Preferences stay inside their own project after a re-login.

    The row is keyed by tenant and project, so a second preview runtime (a
    different project database, and a freshly issued admin session there)
    still shows the Oracle-hosted default of ch. 14 printed p. 108 rather than
    the URL saved in the first project.
    """

    first = open_preview_runtime(tmp_path / "one.sqlite3", reset=True)
    second = open_preview_runtime(tmp_path / "two.sqlite3", reset=True)
    try:
        admin = first.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _put(
            first.app,
            admin.session_id,
            _body(
                expected_revision=0,
                online_help_url="http://intranet.example/p6help/",
            ),
        )
        assert status == 200, body[:400]
        other = second.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        status, body = _request(
            second.app, "GET", f"{BASE}/preferences", cookie=other.session_id
        )
        assert status == 200, body[:400]
        untouched = json.loads(body)
        assert untouched["online_help_url"] == ONLINE_HELP_DEFAULT_URL
        assert untouched["revision"] == 0
    finally:
        first.close()
        second.close()


def test_the_password_gate_and_the_merged_options_fields_do_not_erase_each_other(
    tmp_path: Path,
) -> None:
    """Two writes from the same dialog must not hand back each other's defaults.

    The password policy flag is carried on every preferences body, and both
    merged commits rewrite the whole row. If either rewrite dropped a field it
    did not come to change, the row would silently regain the printed defaults:
    the Oracle-hosted URL of ch. 14 printed p. 108, or an unset industry choice
    (printed p. 9). This is the Password Gate half of the merge witness.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        options = _put(
            runtime.app,
            admin.session_id,
            _body(
                expected_revision=0,
                online_help_url="http://intranet.example/p6help/",
                online_help_f1_enabled=True,
                industry_type="utilities_oil_gas",
            ),
        )
        assert options[0] == 200, options[1][:400]
        # An Options-tab body says nothing about the gate, so the row keeps the
        # shipped starting value instead of inventing one.
        assert json.loads(options[1])["password_policy_enabled"] is True

        gate = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=1, password_policy_enabled=False),
        )
        assert gate[0] == 200, gate[1][:400]
        saved = json.loads(gate[1])
        assert saved["password_policy_enabled"] is False
        # Neither step-41 field nor the step-42 choice moved.
        assert saved["online_help_url"] == "http://intranet.example/p6help/"
        assert saved["online_help_f1_enabled"] is True
        assert saved["industry_type"] == "utilities_oil_gas"
        assert saved["industry_terminology"] == "budgeted"
        assert saved["industry_startup_window"] == "projects"
        assert saved["revision"] == 2

        # And the reverse direction: an Options-tab write leaves the gate set.
        back = _put(
            runtime.app,
            admin.session_id,
            _body(expected_revision=2, industry_type="engineering_construction"),
        )
        assert back[0] == 200, back[1][:400]
        again = json.loads(back[1])
        assert again["password_policy_enabled"] is False
        assert again["online_help_url"] == "http://intranet.example/p6help/"
        assert _preferences(runtime, admin.session_id)["password_policy_enabled"] is False
    finally:
        runtime.close()
