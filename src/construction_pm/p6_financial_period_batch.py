from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

from .backend_p0.models import BackendScope
from .p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodPersistenceError,
)


# Help G57535-02 printed p.23, "Create a batch of financial periods":
# "When creating a batch of financial periods, the financial periods must be at
#  least one week in duration", the batch is bounded by a Batch Start Date and a
#  Batch End Date, each period is "Every n Weeks", "Every n Months" or "Every
#  Year" long, and "In the Period Ends On field, choose the weekday or the month
#  you want each financial period to end on. [...] If you selected months as the
#  duration for the batch, this field is disabled because each financial period
#  will end on the last day of the month."
# The same page repeats the p.22 storage rules: no overlapping dates, and the
# default name is the period's start date as YYYY-MM-DD.
#
# This module turns those dialog fields into the rows the window would store. It
# plans only; nothing here opens a transaction. That keeps the boundary rule
# ("the periods must be at least one week in duration", "Period Ends On") in one
# place both stores can share, and lets the application service write the whole
# batch atomically.

BATCH_UNITS = ("WEEK", "MONTH", "YEAR")
MIN_BATCH_PERIOD_DAYS = 7
MAX_BATCH_PERIODS = 500

_WEEKDAYS = {
    "monday": 0, "mon": 0,
    "tuesday": 1, "tue": 1, "tues": 1,
    "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3,
    "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5,
    "sunday": 6, "sun": 6,
}
_MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3,
    "april": 4, "apr": 4, "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
    "august": 8, "aug": 8, "september": 9, "sep": 9, "october": 10, "oct": 10,
    "november": 11, "nov": 11, "december": 12, "dec": 12,
}


def _last_day_of_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def _month_end(day: date) -> date:
    return date(day.year, day.month, _last_day_of_month(day.year, day.month))


def _shift_months(day: date, months: int) -> date:
    """Same day of month months later, clamped to that month's last day."""

    total = (day.year * 12 + day.month - 1) + months
    year, month = divmod(total, 12)
    return date(year, month + 1, min(day.day, _last_day_of_month(year, month + 1)))


def _iso(day: date, code: str) -> str:
    try:
        parsed = date.fromisoformat(day)
    except (TypeError, ValueError) as exc:
        raise P6FinancialPeriodPersistenceError(code) from exc
    if parsed.isoformat() != day:
        raise P6FinancialPeriodPersistenceError(code)
    return day


def _parse_ends_on(value: object, *, weeks: bool) -> int:
    """A weekday (0-6, Monday first) for a weekly batch, a month (1-12) yearly."""

    if isinstance(value, str):
        key = value.strip().lower()
        number = key.isdigit()
        if number and 0 <= int(key) <= (6 if weeks else 12):
            return int(key)
        table = _WEEKDAYS if weeks else _MONTHS
        if key in table:
            return table[key]
        raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ENDS_ON")
    if isinstance(value, int) and not isinstance(value, bool):
        if 0 <= value <= (6 if weeks else 12) and (weeks or value >= 1):
            return value
    raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ENDS_ON")


@dataclass(frozen=True)
class P6FinancialPeriodBatchRequest:
    """The Batch Create Financial Periods section, exactly as p.23 lays it out."""

    start_date: str
    end_date: str
    unit: str
    interval: int = 1
    ends_on: object = None

    def validate(self) -> None:
        _iso(self.start_date, "INVALID_BATCH_START_DATE")
        _iso(self.end_date, "INVALID_BATCH_END_DATE")
        if self.end_date < self.start_date:
            raise P6FinancialPeriodPersistenceError("BATCH_END_BEFORE_START")
        if (date.fromisoformat(self.end_date) - date.fromisoformat(self.start_date)).days + 1 < (
            MIN_BATCH_PERIOD_DAYS
        ):
            # No period of at least one week can fit inside such a window.
            raise P6FinancialPeriodPersistenceError("BATCH_WINDOW_SHORTER_THAN_WEEK")
        if not isinstance(self.unit, str) or self.unit.strip().upper() not in BATCH_UNITS:
            raise P6FinancialPeriodPersistenceError("INVALID_BATCH_UNIT")
        if isinstance(self.interval, bool) or not isinstance(self.interval, int) or self.interval < 1:
            raise P6FinancialPeriodPersistenceError("INVALID_BATCH_INTERVAL")
        unit = self.unit.strip().upper()
        if unit == "YEAR" and self.interval != 1:
            # p.23 offers "Every Year", not "Every n Years".
            raise P6FinancialPeriodPersistenceError("INVALID_BATCH_INTERVAL")
        blank = self.ends_on is None or (
            isinstance(self.ends_on, str) and not self.ends_on.strip()
        )
        if unit == "MONTH":
            # "If you selected Every n Months, this field is disabled."
            if not blank:
                raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ENDS_ON")
        elif blank:
            raise P6FinancialPeriodPersistenceError("INVALID_PERIOD_ENDS_ON")

    @property
    def normalized_unit(self) -> str:
        return self.unit.strip().upper()


def plan_financial_period_batch(
    scope: BackendScope, request: P6FinancialPeriodBatchRequest
) -> tuple[P6FinancialPeriod, ...]:
    """Expand the batch fields into the periods the window would add.

    Periods are whole, non-overlapping, and lie completely inside the batch
    window: a window that cannot hold another full period stops the batch, and
    the leftover days belong to the next batch instead of a short period.
    """

    request.validate()
    scope.validate()
    start = date.fromisoformat(request.start_date)
    end = date.fromisoformat(request.end_date)
    unit = request.normalized_unit
    interval = request.interval
    windows: list[tuple[date, date]] = []

    if unit == "WEEK":
        target = _parse_ends_on(request.ends_on, weeks=True)
        length = timedelta(days=MIN_BATCH_PERIOD_DAYS * interval)
        # The first period ends on the chosen weekday, so its last day is the
        # first such day that still leaves the whole period inside the window.
        cursor = start + length - timedelta(days=1)
        while cursor.weekday() != target:
            cursor += timedelta(days=1)
        while cursor <= end:
            windows.append((cursor - length + timedelta(days=1), cursor))
            cursor += length
    elif unit == "MONTH":
        cursor = start if start.day == 1 else _shift_months(start, 1).replace(day=1)
        while True:
            period_end = _month_end(_shift_months(cursor, interval - 1))
            if period_end > end:
                break
            windows.append((cursor, period_end))
            cursor = _shift_months(cursor, interval)
    else:
        target = _parse_ends_on(request.ends_on, weeks=False)
        year = start.year
        while True:
            period_end = date(year, target, _last_day_of_month(year, target))
            period_start = date(
                year - 1, target, _last_day_of_month(year - 1, target)
            ) + timedelta(days=1)
            if period_end > end:
                break
            if period_start >= start:
                windows.append((period_start, period_end))
            year += 1

    if not windows:
        raise P6FinancialPeriodPersistenceError("BATCH_PERIODS_EMPTY")
    if len(windows) > MAX_BATCH_PERIODS:
        raise P6FinancialPeriodPersistenceError("BATCH_PERIOD_COUNT_LIMIT")

    periods = tuple(
        P6FinancialPeriod(
            scope=scope,
            # p.22: "the default name is YYYY-MM-DD", which also keeps the list
            # ordered by period_id the way the stored rows already are.
            period_id=period_start.isoformat(),
            name=period_start.isoformat(),
            start_date=period_start.isoformat(),
            end_date=period_end.isoformat(),
        )
        for period_start, period_end in windows
    )
    for period in periods:
        if (date.fromisoformat(period.end_date) - date.fromisoformat(period.start_date)).days + 1 < (
            MIN_BATCH_PERIOD_DAYS
        ):
            raise P6FinancialPeriodPersistenceError("BATCH_PERIOD_SHORTER_THAN_WEEK")
    return periods


__all__ = [
    "BATCH_UNITS",
    "MAX_BATCH_PERIODS",
    "MIN_BATCH_PERIOD_DAYS",
    "P6FinancialPeriodBatchRequest",
    "plan_financial_period_batch",
]
