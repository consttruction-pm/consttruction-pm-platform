"""PRO-004: the Activity Master stores the suspend/resume pair the Help Status tab edits.

Help (G57535-02), Ch. 6 *Updating Projects* > *Suspend or resume an activity's progress*,
printed page 16 of 61 (PDF page 278): "In the Status tab, enter a Suspend date. When the
activity resumes, enter a Resume date." The Note on the same page gives the two refusals
tested here ("The activity must have an actual start date before you can record a suspend
date"), and Ch. 5's date-field table (printed page 4 of 68) restates both rules per field.

These tests cover the persisted half of the clause only: the ordering rule itself is
already certified in ``tests/test_activity_suspend_resume_current_main.py`` against the
shared scheduler helper, and the write path is exercised over HTTP in the evidence bundle.
"""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
import sqlite3

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    ActivityPersistenceError,
    SQLiteActivityMasterRepository,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.scheduling.time_duration import DurationUnit

SCOPE = BackendScope("T-PRO-004", "P-PRO-004", 7)


def repo() -> SQLiteActivityMasterRepository:
    return SQLiteActivityMasterRepository(sqlite3.connect(":memory:"))


def started(**overrides) -> ActivityMaster:
    """An activity that satisfies Help's precondition: an actual start and a finish."""

    activity = ActivityMaster(
        SCOPE,
        "A-SUSPEND",
        Decimal("10"),
        DurationUnit.WORKING_DAY,
        date(2026, 10, 5),
        0,
        None,
        date(2026, 10, 20),
    )
    return replace(activity, **overrides) if overrides else activity


def test_suspend_and_resume_round_trip() -> None:
    store = repo()
    store.save(started(suspend_date=date(2026, 10, 8), resume_date=date(2026, 10, 14)))

    stored = store.get(SCOPE, "A-SUSPEND")

    assert stored is not None
    assert stored.suspend_date == date(2026, 10, 8)
    assert stored.resume_date == date(2026, 10, 14)


def test_suspend_alone_round_trips_without_a_resume() -> None:
    store = repo()
    store.save(started(suspend_date=datetime(2026, 10, 8, 8)))

    stored = store.get(SCOPE, "A-SUSPEND")

    assert stored is not None
    assert stored.suspend_date == datetime(2026, 10, 8, 8)
    assert stored.resume_date is None


def test_clearing_the_pair_persists_as_absent_and_bumps_the_revision() -> None:
    store = repo()
    saved = store.save(started(suspend_date=date(2026, 10, 8), resume_date=date(2026, 10, 14)))
    assert saved.record_revision == 1

    cleared = store.save(replace(saved, suspend_date=None, resume_date=None), saved.record_revision)

    assert cleared.record_revision == 2
    reread = store.get(SCOPE, "A-SUSPEND")
    assert reread is not None
    assert reread.suspend_date is None
    assert reread.resume_date is None


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"resume_date": date(2026, 10, 9)}, "RESUME_DATE_WITHOUT_SUSPEND_DATE"),
        ({"actual_start": None, "suspend_date": date(2026, 10, 8)}, "SUSPEND_DATE_REQUIRES_ACTUAL_START"),
        ({"suspend_date": date(2026, 10, 5)}, "SUSPEND_DATE_NOT_AFTER_ACTUAL_START"),
        ({"suspend_date": date(2026, 10, 12), "resume_date": date(2026, 10, 12)}, "RESUME_DATE_NOT_AFTER_SUSPEND_DATE"),
        ({"suspend_date": date(2026, 10, 8), "resume_date": date(2026, 10, 20)}, "RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH"),
    ],
)
def test_help_ordering_rules_refuse_before_anything_is_stored(overrides: dict, code: str) -> None:
    store = repo()
    with pytest.raises(ActivityPersistenceError, match=code):
        store.save(started(**overrides))
    assert store.get(SCOPE, "A-SUSPEND") is None


def test_a_bare_date_and_an_intraday_stamp_compare_without_a_type_error() -> None:
    """Stored rows mix ``date`` and ``datetime``; the ordering rule must not crash on that."""

    store = repo()
    store.save(
        started(
            actual_start=datetime(2026, 10, 5, 9),
            suspend_date=date(2026, 10, 8),
            resume_date=date(2026, 10, 14),
            actual_finish=datetime(2026, 10, 20, 17),
        )
    )

    stored = store.get(SCOPE, "A-SUSPEND")

    assert stored is not None
    assert stored.suspend_date == date(2026, 10, 8)


def test_a_refused_write_leaves_the_stored_pair_untouched() -> None:
    store = repo()
    saved = store.save(started(suspend_date=date(2026, 10, 8), resume_date=date(2026, 10, 14)))

    with pytest.raises(ActivityPersistenceError, match="RESUME_DATE_NOT_AFTER_SUSPEND_DATE"):
        store.save(
            replace(saved, suspend_date=date(2026, 10, 16), resume_date=date(2026, 10, 15)),
            saved.record_revision,
        )

    reread = store.get(SCOPE, "A-SUSPEND")
    assert reread is not None
    assert (reread.suspend_date, reread.resume_date) == (date(2026, 10, 8), date(2026, 10, 14))
    assert reread.record_revision == 1


def test_list_carries_the_pair_for_every_activity() -> None:
    store = repo()
    store.save(started(suspend_date=date(2026, 10, 8)))
    store.save(replace(started(), activity_id="A-PLAIN"))

    listed = store.list(SCOPE)

    assert {item.activity_id: (item.suspend_date, item.resume_date) for item in listed} == {
        "A-PLAIN": (None, None),
        "A-SUSPEND": (date(2026, 10, 8), None),
    }


def test_an_unparseable_stored_suspend_date_fails_closed() -> None:
    connection = sqlite3.connect(":memory:")
    store = SQLiteActivityMasterRepository(connection)
    store.save(started(suspend_date=date(2026, 10, 8)))
    connection.execute("UPDATE activity_master SET suspend_date='not-a-date' WHERE activity_id='A-SUSPEND'")
    connection.commit()

    # ``ActivityPersistenceError`` is a ``ValueError``, so a decode failure inside
    # ``_from_row`` surfaces under that function's umbrella code with the specific
    # reason kept on the exception chain — the same shape an unreadable stored
    # ``actual_start`` already produces. Asserted as served, not as intended.
    with pytest.raises(ActivityPersistenceError, match="INVALID_STORED_ACTIVITY") as caught:
        store.get(SCOPE, "A-SUSPEND")
    assert isinstance(caught.value.__cause__, ActivityPersistenceError)
    assert "INVALID_STORED_SUSPEND_DATE" in str(caught.value.__cause__)
