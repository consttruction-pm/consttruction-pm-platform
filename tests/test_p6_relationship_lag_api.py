"""SCH-003 — the per-relationship lag-calendar editor's own refusals.

Help's Schedule Options dialog names four policies for "Calendar for scheduling
Relationship Lag" (engineering v26 pages.txt:32043-32048, printed p. 78 of
187) and states the non-hour lag conversion rule (pages.txt:16187-16188,
printed p. 34 of 61, repeated at :32049-32050).
This file pins the write boundary that stores one relationship's override: what
it accepts, what it refuses before anything is written, and who may call it.
"""

from dataclasses import dataclass
import sqlite3

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    RelationshipLagCalendarAssignmentMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.p6_relationship_lag_api import (
    LAG_CALENDAR_OPTIONS,
    P6_RELATIONSHIP_LAG_API_VERSION,
    P6RelationshipLagAPI,
    RelationshipLagApiError,
)
from construction_pm.project_checkout import ProjectCheckoutConflict
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode
from construction_pm.scheduling.calendar_context import RelationshipLagCalendar
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit

from decimal import Decimal

TENANT = "t1"
PROJECT = "p1"
REVISION = 2


def scope(revision: int = REVISION) -> BackendScope:
    return BackendScope(TENANT, PROJECT, revision)


def auth(roles=("planner",), user="u1") -> AuthorizationContext:
    return AuthorizationContext(TENANT, PROJECT, user, frozenset(roles))


@dataclass
class FakeLease:
    holder: str | None = None

    def checked_out_by(self, _scope: BackendScope) -> str | None:
        return self.holder


@dataclass
class FakeSettings:
    mode: AuthoritativeScheduleMode


class FakeSettingsRepository:
    def __init__(self, mode: AuthoritativeScheduleMode | None = None) -> None:
        self.mode = mode

    def get(self, _scope: BackendScope) -> FakeSettings | None:
        return None if self.mode is None else FakeSettings(self.mode)


class FakeSnapshotRepository:
    def __init__(self, published: bool = True) -> None:
        self.published = published
        self.calls: list[tuple[str, str]] = []

    def get(self, calendar: CalendarMaster):
        self.calls.append((calendar.calendar_id, calendar.calendar_version))
        return object() if self.published else None


class RecordingRelationshipRepository:
    """Answers for the pairs the fixture was built with."""

    def __init__(self, known: bool = True, extra_pairs: tuple[tuple[str, str], ...] = ()) -> None:
        self.known = known
        self.extra_pairs = extra_pairs

    def _rows(self) -> list[tuple[str, str, str]]:
        rows = [("rel-1", "A-1", "A-2")]
        for index, (predecessor, successor) in enumerate(self.extra_pairs, start=2):
            rows.append((f"rel-{index}", predecessor, successor))
        return rows if self.known else []

    def get(self, _scope: BackendScope, relationship_id: str) -> object | None:
        for row in self._rows():
            if row[0] == relationship_id:
                return RelationshipMaster(
                    scope=scope(),
                    relationship_id=row[0],
                    predecessor_id=row[1],
                    successor_id=row[2],
                    relationship_type=RelationshipType.FS,
                    lag_value=Decimal("1"),
                    lag_unit=DurationUnit.WORKING_DAY,
                    record_revision=1,
                )
        return None

    def list(self, _scope: BackendScope) -> tuple[object, ...]:
        return tuple(
            RelationshipMaster(
                scope=scope(),
                relationship_id=row[0],
                predecessor_id=row[1],
                successor_id=row[2],
                relationship_type=RelationshipType.FS,
                lag_value=Decimal("1"),
                lag_unit=DurationUnit.WORKING_DAY,
                record_revision=1,
            )
            for row in self._rows()
        )


def store() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    SQLiteCalendarMasterRepository(connection)
    SQLiteCalendarAssignmentRepository(connection)
    return connection


def build(
    connection: sqlite3.Connection | None = None,
    *,
    mode: AuthoritativeScheduleMode | None = AuthoritativeScheduleMode.DATE_BASED,
    known_relationship: bool = True,
    published_snapshot: bool = True,
    lease: FakeLease | None = None,
    settings_repository: object | None = "default",
    relationship_repository: object | None = "default",
) -> tuple[P6RelationshipLagAPI, sqlite3.Connection]:
    connection = store() if connection is None else connection
    settings = (
        FakeSettingsRepository(mode)
        if settings_repository == "default"
        else settings_repository
    )
    relationships = (
        RecordingRelationshipRepository(known_relationship)
        if relationship_repository == "default"
        else relationship_repository
    )
    api = P6RelationshipLagAPI(
        assignment_repository=SQLiteCalendarAssignmentRepository(connection),
        authorization_policy=default_project_policy(),
        relationship_repository=relationships,
        calendar_repository=SQLiteCalendarMasterRepository(connection),
        calendar_snapshot_repository=FakeSnapshotRepository(published_snapshot),
        settings_repository=settings,
        checkout_lease=lease,
    )
    return api, connection


def seed_calendar(
    connection: sqlite3.Connection,
    calendar_id: str = "CAL-2",
    kind: str = "working-day",
) -> None:
    SQLiteCalendarMasterRepository(connection).save(
        CalendarMaster(scope(), calendar_id, "v9", kind, "Night shift")
    )


def refusal_code(call) -> str:
    with pytest.raises(RelationshipLagApiError) as caught:
        call()
    return str(caught.value)


def test_four_help_policies_are_the_whole_option_vocabulary():
    assert {option.value for option in LAG_CALENDAR_OPTIONS} == {
        "SUCCESSOR_ACTIVITY_CALENDAR",
        "PREDECESSOR_ACTIVITY_CALENDAR",
        "24_HOUR_CALENDAR",
        "PROJECT_DEFAULT_CALENDAR",
    }


def test_save_stores_an_override_and_the_receipt_names_the_policy():
    api, connection = build()
    result = api.save(
        scope(), "rel-1", "SUCCESSOR_ACTIVITY_CALENDAR", expected_revision=None, auth_context=auth()
    )
    assert result["contract_version"] == P6_RELATIONSHIP_LAG_API_VERSION
    assert result["kind"] == "p6_relationship_lag_calendar"
    assert result["assignment"] == {
        "relationship_id": "rel-1",
        "option": "SUCCESSOR_ACTIVITY_CALENDAR",
        "calendar_id": None,
        "calendar_version": None,
        "record_revision": 1,
    }
    assert api.get(scope(), "rel-1", auth_context=auth()) == result
    listed = api.list(scope(), auth_context=auth())
    assert listed == (result,)


def test_save_then_update_bumps_the_record_revision_and_refuses_a_stale_one():
    api, _connection = build()
    created = api.save(scope(), "rel-1", "PREDECESSOR_ACTIVITY_CALENDAR", auth_context=auth())
    updated = api.save(
        scope(),
        "rel-1",
        RelationshipLagCalendar.PROJECT_DEFAULT,
        expected_revision=created["assignment"]["record_revision"],
        auth_context=auth(),
    )
    assert updated["assignment"]["record_revision"] == 2
    assert updated["assignment"]["option"] == "PROJECT_DEFAULT_CALENDAR"
    assert refusal_code(
        lambda: api.save(
            scope(), "rel-1", "24_HOUR_CALENDAR", expected_revision=1, auth_context=auth()
        )
    ) == "RELATIONSHIP_LAG_STALE_REVISION"
    # The refused write left the stored choice alone.
    assert api.get(scope(), "rel-1", auth_context=auth()) == updated


def test_save_refuses_an_option_help_never_offers():
    api, _connection = build()
    assert refusal_code(
        lambda: api.save(scope(), "rel-1", "CALENDAR_OF_THE_WEEK", auth_context=auth())
    ) == "RELATIONSHIP_LAG_UNKNOWN_OPTION:CALENDAR_OF_THE_WEEK"
    assert api.get(scope(), "rel-1", auth_context=auth()) is None


def test_save_requires_an_option():
    api, _connection = build()
    for raw in (None, "", "   "):
        assert refusal_code(
            lambda value=raw: api.save(scope(), "rel-1", value, auth_context=auth())
        ) == "RELATIONSHIP_LAG_OPTION_REQUIRED"


def test_save_accepts_the_canonical_value_in_either_case():
    api, _connection = build()
    result = api.save(scope(), "rel-1", "successor_activity_calendar", auth_context=auth())
    assert result["assignment"]["option"] == "SUCCESSOR_ACTIVITY_CALENDAR"


def test_save_requires_the_relationship_to_exist():
    api, _connection = build(known_relationship=False)
    assert refusal_code(
        lambda: api.save(scope(), "rel-1", "24_HOUR_CALENDAR", auth_context=auth())
    ) == "RELATIONSHIP_LAG_RELATIONSHIP_NOT_FOUND"


def test_save_requires_a_relationship_id():
    api, _connection = build()
    assert refusal_code(
        lambda: api.save(scope(), "  ", "24_HOUR_CALENDAR", auth_context=auth())
    ) == "RELATIONSHIP_LAG_RELATIONSHIP_ID_REQUIRED"


@pytest.mark.parametrize(
    "option", ["24_HOUR_CALENDAR", "PROJECT_DEFAULT_CALENDAR"]
)
def test_a_fixed_calendar_policy_cannot_also_carry_a_reference(option: str):
    api, connection = build()
    seed_calendar(connection)
    assert refusal_code(
        lambda: api.save(
            scope(),
            "rel-1",
            option,
            calendar_id="CAL-2",
            calendar_version="v9",
            auth_context=auth(),
        )
    ) == f"RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION:{option}"
    assert api.get(scope(), "rel-1", auth_context=auth()) is None


def test_a_half_given_reference_is_refused():
    api, connection = build()
    seed_calendar(connection)
    assert refusal_code(
        lambda: api.save(
            scope(), "rel-1", "SUCCESSOR_ACTIVITY_CALENDAR", calendar_id="CAL-2", auth_context=auth()
        )
    ) == "RELATIONSHIP_LAG_INCOMPLETE_CALENDAR_REFERENCE"
    assert refusal_code(
        lambda: api.save(
            scope(),
            "rel-1",
            "SUCCESSOR_ACTIVITY_CALENDAR",
            calendar_version="v9",
            auth_context=auth(),
        )
    ) == "RELATIONSHIP_LAG_INCOMPLETE_CALENDAR_REFERENCE"


def test_an_unknown_calendar_version_is_refused():
    api, _connection = build()
    assert refusal_code(
        lambda: api.save(
            scope(),
            "rel-1",
            "SUCCESSOR_ACTIVITY_CALENDAR",
            calendar_id="CAL-2",
            calendar_version="v9",
            auth_context=auth(),
        )
    ) == "RELATIONSHIP_LAG_CALENDAR_NOT_FOUND:CAL-2@v9"


def test_a_calendar_of_the_wrong_kind_for_the_project_mode_is_refused():
    # A date-based snapshot resolves lag against working-day calendars, which is
    # exactly what the snapshot composer demands at read time.
    api, connection = build(mode=AuthoritativeScheduleMode.DATE_BASED)
    seed_calendar(connection, kind="working-time")
    assert refusal_code(
        lambda: api.save(
            scope(),
            "rel-1",
            "SUCCESSOR_ACTIVITY_CALENDAR",
            calendar_id="CAL-2",
            calendar_version="v9",
            auth_context=auth(),
        )
    ) == "RELATIONSHIP_LAG_CALENDAR_KIND_MISMATCH:CAL-2@v9"
    # The same version is accepted once its kind matches the register.
    day_api, day_connection = build(mode=AuthoritativeScheduleMode.DATE_BASED)
    seed_calendar(day_connection, kind="working-day")
    accepted = day_api.save(
        scope(),
        "rel-1",
        "SUCCESSOR_ACTIVITY_CALENDAR",
        calendar_id="CAL-2",
        calendar_version="v9",
        auth_context=auth(),
    )
    assert accepted["assignment"]["calendar_id"] == "CAL-2"


def test_a_time_aware_project_refuses_the_override_the_core_cannot_consume():
    # ``AuthoritativeScheduleInput`` raises TIME_AWARE_RELATIONSHIP_LAG_ASSIGNMENTS_UNSUPPORTED
    # for any stored row, so the editor refuses before writing one.
    api, connection = build(mode=AuthoritativeScheduleMode.TIME_AWARE)
    seed_calendar(connection, kind="working-time")
    assert refusal_code(
        lambda: api.save(scope(), "rel-1", "24_HOUR_CALENDAR", auth_context=auth())
    ) == "RELATIONSHIP_LAG_MODE_UNSUPPORTED"
    assert refusal_code(
        lambda: api.save(
            scope(),
            "rel-1",
            "SUCCESSOR_ACTIVITY_CALENDAR",
            calendar_id="CAL-2",
            calendar_version="v9",
            auth_context=auth(),
        )
    ) == "RELATIONSHIP_LAG_MODE_UNSUPPORTED"
    assert api.get(scope(), "rel-1", auth_context=auth()) is None


def test_a_duplicated_relationship_pair_refuses_an_ambiguous_override():
    api, _connection = build(
        relationship_repository=RecordingRelationshipRepository(
            True, extra_pairs=(("A-1", "A-2"),)
        )
    )
    assert refusal_code(
        lambda: api.save(scope(), "rel-1", "PREDECESSOR_ACTIVITY_CALENDAR", auth_context=auth())
    ) == "RELATIONSHIP_LAG_AMBIGUOUS_PAIR"
    assert api.get(scope(), "rel-1", auth_context=auth()) is None


def test_an_unpublished_calendar_snapshot_is_refused():
    api, connection = build(published_snapshot=False)
    seed_calendar(connection)
    assert refusal_code(
        lambda: api.save(
            scope(),
            "rel-1",
            "SUCCESSOR_ACTIVITY_CALENDAR",
            calendar_id="CAL-2",
            calendar_version="v9",
            auth_context=auth(),
        )
    ) == "RELATIONSHIP_LAG_CALENDAR_SNAPSHOT_NOT_FOUND:CAL-2@v9"


def test_a_composition_without_settings_still_stores_a_known_calendar():
    api, connection = build(settings_repository=None)
    seed_calendar(connection)
    result = api.save(
        scope(),
        "rel-1",
        "PREDECESSOR_ACTIVITY_CALENDAR",
        calendar_id="CAL-2",
        calendar_version="v9",
        auth_context=auth(),
    )
    assert result["assignment"]["calendar_version"] == "v9"


def test_clear_removes_the_override_so_the_project_option_applies_again():
    api, _connection = build()
    created = api.save(scope(), "rel-1", "PREDECESSOR_ACTIVITY_CALENDAR", auth_context=auth())
    receipt = api.clear(
        scope(),
        "rel-1",
        expected_revision=created["assignment"]["record_revision"],
        auth_context=auth(),
    )
    assert receipt == {
        "contract_version": P6_RELATIONSHIP_LAG_API_VERSION,
        "kind": "p6_relationship_lag_calendar_clear",
        "scope": {
            "tenant_id": TENANT,
            "project_id": PROJECT,
            "project_revision": REVISION,
        },
        "relationship_id": "rel-1",
        "deleted": True,
    }
    assert api.get(scope(), "rel-1", auth_context=auth()) is None
    assert api.list(scope(), auth_context=auth()) == ()
    # A second clear reports nothing was deleted instead of inventing a refusal.
    again = api.clear(
        scope(), "rel-1", expected_revision=created["assignment"]["record_revision"], auth_context=auth()
    )
    assert again["deleted"] is False


def test_clear_and_read_enforce_the_revision_and_the_permission():
    api, _connection = build()
    api.save(scope(), "rel-1", "24_HOUR_CALENDAR", auth_context=auth())
    assert refusal_code(
        lambda: api.clear(scope(), "rel-1", expected_revision=9, auth_context=auth())
    ) == "RELATIONSHIP_LAG_STALE_REVISION"
    viewer = auth(roles=("viewer",))
    assert api.get(scope(), "rel-1", auth_context=viewer) is not None
    for call in (
        lambda: api.save(scope(), "rel-1", "24_HOUR_CALENDAR", auth_context=viewer),
        lambda: api.clear(scope(), "rel-1", expected_revision=1, auth_context=viewer),
    ):
        with pytest.raises(AuthorizationError):
            call()


def test_cross_scope_and_lease_are_refused_before_any_write():
    api, _connection = build(lease=FakeLease(holder="someone-else"))
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        api.save(
            BackendScope("t2", PROJECT, REVISION),
            "rel-1",
            "24_HOUR_CALENDAR",
            auth_context=auth(),
        )
    with pytest.raises(ProjectCheckoutConflict):
        api.save(scope(), "rel-1", "24_HOUR_CALENDAR", auth_context=auth())
    assert api.get(scope(), "rel-1", auth_context=auth()) is None
    # The same lease lets its holder write.
    holder_api, _ = build(lease=FakeLease(holder="u1"))
    assert holder_api.save(scope(), "rel-1", "24_HOUR_CALENDAR", auth_context=auth())[
        "assignment"
    ]["record_revision"] == 1


def test_repository_rejects_a_missing_lag_row_revision_and_blank_id():
    connection = store()
    repository = SQLiteCalendarAssignmentRepository(connection)
    with pytest.raises(ValueError, match="INVALID_RELATIONSHIP_LAG_ASSIGNMENT"):
        repository.delete_relationship_lag(scope(), " ", expected_revision=1)
    with pytest.raises(ValueError, match="INVALID_EXPECTED_REVISION"):
        repository.delete_relationship_lag(scope(), "rel-1", expected_revision=0)
    assert repository.delete_relationship_lag(scope(), "rel-9", expected_revision=1) is False
    repository.save_relationship_lag(
        RelationshipLagCalendarAssignmentMaster(
            scope(), "rel-1", RelationshipLagCalendar.TWENTY_FOUR_HOUR, None, None, 0
        )
    )
    with pytest.raises(ValueError, match="REVISION_CONFLICT"):
        repository.delete_relationship_lag(scope(), "rel-1", expected_revision=7)
    assert repository.delete_relationship_lag(scope(), "rel-1", expected_revision=1) is True
