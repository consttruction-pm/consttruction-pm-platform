"""The exception overlays resolve each date once and keep the same answers.

``WorkingTimeResolver`` steps day by day whenever the calendar has no working-day
index, and an exception overlay deliberately has none (see
``test_working_day_index_equivalence.test_exception_overlay_keeps_the_legacy_loop_path``).
Every step used to rebuild ``CalendarExceptionResolver`` and both of its by-date maps
from the whole exception list, so a control-room read over one project spent the bulk
of its time re-deriving rules for dates it had already answered.

The overlays now memoize per date. These tests pin both halves of that change: the
wrapped calendar is asked about a given date exactly once, and the memoized answer is
byte-for-byte the answer an uncached overlay gives.
"""

from __future__ import annotations

from datetime import date, time, timedelta
from decimal import Decimal

import pytest

from construction_pm.scheduling.calendar import WorkingCalendar
from construction_pm.scheduling.calendar_exception_overlay import (
    CalendarExceptionLayers,
    ExceptionAwareWorkingCalendar,
    ExceptionAwareWorkingTimeCalendar,
)
from construction_pm.scheduling.calendar_exceptions import (
    CalendarException,
    CalendarExceptionType,
)
from construction_pm.scheduling.calendar_system import CalendarSystem, JalaliDate
from construction_pm.scheduling.time_calendar import WorkingTimeCalendar

WINDOW_START = date(2026, 1, 1)
WINDOW_DAYS = 120


def _window() -> list[date]:
    return [WINDOW_START + timedelta(days=offset) for offset in range(WINDOW_DAYS)]


def _layers(*, with_inherited: bool = False) -> CalendarExceptionLayers:
    local = (
        CalendarException(date(2026, 1, 7), CalendarExceptionType.NONWORK),
        CalendarException(date(2026, 1, 14), CalendarExceptionType.TOTAL_WORK_HOURS, total_work_hours=Decimal("4")),
        CalendarException(
            date(2026, 1, 21),
            CalendarExceptionType.DETAILED_WORK_HOURS,
            intervals=((time(9, 0), time(12, 30)),),
        ),
        CalendarException(date(2026, 1, 28), CalendarExceptionType.RESET_TO_STANDARD),
    )
    inherited = (
        CalendarException(date(2026, 2, 4), CalendarExceptionType.NONWORK),
        CalendarException(date(2026, 1, 7), CalendarExceptionType.TOTAL_WORK_HOURS, total_work_hours=Decimal("2")),
    ) if with_inherited else ()
    return CalendarExceptionLayers(local, inherited)


class _CountingDayCalendar:
    """Wraps a WorkingCalendar and counts the questions the overlay asks it."""

    def __init__(self, inner: WorkingCalendar) -> None:
        self.inner = inner
        self.is_working_day_calls: list[date] = []
        self.to_gregorian_calls = 0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def is_working_day(self, value):
        self.is_working_day_calls.append(value)
        return self.inner.is_working_day(value)

    def to_gregorian(self, value):
        self.to_gregorian_calls += 1
        return self.inner.to_gregorian(value)


class _CountingTimeCalendar:
    """Wraps a WorkingTimeCalendar and counts interval questions."""

    def __init__(self, inner: WorkingTimeCalendar) -> None:
        self.inner = inner
        self.intervals_for_calls: list[date] = []

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def intervals_for(self, value):
        self.intervals_for_calls.append(value)
        return self.inner.intervals_for(value)


@pytest.mark.parametrize("calendar_name", ["gregorian", "jalali"])
def test_day_overlay_asks_the_calendar_about_each_date_once(calendar_name):
    base = (
        WorkingCalendar()
        if calendar_name == "gregorian"
        else WorkingCalendar.from_calendar_dates(
            system=CalendarSystem.JALALI,
            working_weekdays=frozenset({5, 6, 0, 1, 2}),
            holidays=frozenset({JalaliDate(1405, 1, 1), JalaliDate(1405, 1, 2)}),
        )
    )
    counter = _CountingDayCalendar(base)
    overlay = ExceptionAwareWorkingCalendar(counter, _layers(with_inherited=True))

    dates = _window()
    first = [overlay.effective_rule(value) for value in dates]
    probes_between = len(counter.is_working_day_calls)
    second = [overlay.effective_rule(value) for value in dates]
    third = [overlay.is_working_day(value) for value in dates]

    assert third == [rule.is_working for rule in first]
    assert len(counter.is_working_day_calls) == probes_between, (
        "a repeated date window must not reach the wrapped calendar again"
    )
    assert [rule.canonical_snapshot() for rule in first] == [rule.canonical_snapshot() for rule in second]
    assert all(a is b for a, b in zip(first, second)), "the cached rule object is reused verbatim"


@pytest.mark.parametrize("with_inherited", [False, True])
def test_day_overlay_cache_matches_an_uncached_overlay(with_inherited):
    layers = _layers(with_inherited=with_inherited)
    cached = ExceptionAwareWorkingCalendar(WorkingCalendar(), layers)
    for value in _window():
        # Two passes through the same dates so every assertion below is made against a
        # warm cache, and one fresh overlay per date as the oracle.
        for _ in range(3):
            fresh = ExceptionAwareWorkingCalendar(WorkingCalendar(), layers)
            assert cached.effective_rule(value).canonical_snapshot() == fresh.effective_rule(
                value
            ).canonical_snapshot()


def test_time_overlay_asks_the_calendar_for_intervals_once_per_date():
    counter = _CountingTimeCalendar(WorkingTimeCalendar())
    overlay = ExceptionAwareWorkingTimeCalendar(counter, _layers(with_inherited=True))
    dates = _window()

    rules = [overlay.effective_rule(value) for value in dates]
    after_rules = len(counter.intervals_for_calls)
    repeated = [overlay.effective_rule(value) for value in dates]
    assert len(counter.intervals_for_calls) == after_rules, (
        "a repeated rule window must not reach the wrapped calendar again"
    )
    assert [rule.canonical_snapshot() for rule in rules] == [rule.canonical_snapshot() for rule in repeated]

    intervals = [overlay.intervals_for(value) for value in dates]
    after_intervals = len(counter.intervals_for_calls)
    assert after_intervals > after_rules, "intervals_for reads the standard intervals on a cold cache"
    repeated_intervals = [overlay.intervals_for(value) for value in dates]
    assert len(counter.intervals_for_calls) == after_intervals
    assert intervals == repeated_intervals


def test_time_overlay_cache_matches_an_uncached_overlay():
    layers = _layers(with_inherited=True)
    cached = ExceptionAwareWorkingTimeCalendar(WorkingTimeCalendar(), layers)
    for value in _window():
        for _ in range(2):
            fresh = ExceptionAwareWorkingTimeCalendar(WorkingTimeCalendar(), layers)
            assert cached.effective_rule(value).canonical_snapshot() == fresh.effective_rule(
                value
            ).canonical_snapshot()
            assert cached.intervals_for(value) == fresh.intervals_for(value)


def test_duplicate_exception_dates_are_still_rejected_through_the_cache():
    duplicate = CalendarExceptionLayers(
        (
            CalendarException(date(2026, 1, 7), CalendarExceptionType.NONWORK),
            CalendarException(date(2026, 1, 7), CalendarExceptionType.RESET_TO_STANDARD),
        ),
        (),
    )
    overlay = ExceptionAwareWorkingCalendar(WorkingCalendar(), duplicate)
    with pytest.raises(ValueError, match="duplicate calendar exception"):
        overlay.effective_rule(date(2026, 1, 7))

    time_overlay = ExceptionAwareWorkingTimeCalendar(WorkingTimeCalendar(), duplicate)
    with pytest.raises(ValueError, match="duplicate calendar exception"):
        time_overlay.effective_rule(date(2026, 1, 7))
