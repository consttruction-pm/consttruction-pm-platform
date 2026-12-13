"""Manual planning of future-period assignment buckets.

G57535-02 Chapter 5 words the capability three times, and the 'Edit Future Periods'
box (PDF p. 492, quoted at PDF p. 227) closes it: "Determines whether the profile will
enable users to enter, modify, and delete future period assignment values in the Planned
Units and Remaining (Early) Units fields of the Resource Usage Spreadsheet using P6
Professional." The two series the box names, and the arithmetic the chapter gives them,
live here as pure functions so the write path, the read model and the spreadsheet grid
all convert and refuse the same way.

Timescale vocabulary - PDF p. 226 (printed p. 32 of 68): "you can manually enter the
budgeted or planned resource/role allocation per assignment in the timescale unit you
choose (days, weeks, months, quarters, years, or financial periods)". "hour" is added
because the assignment rate vocabulary this module serves already accepts it
(:mod:`construction_pm.p6_resource_assignment_repository`, INVALID_ASSIGNMENT_UNITS_PER_TIME_PERIOD),
and the interval rule below is stated as a minimum, so the finest unit has to exist.

Conversion - PDF p. 248 (printed p. 54 of 68): "The values you enter in the Budgeted or
Planned Units and Remaining (Early) Units fields are converted to the Unit/Time specified
in the User Preferences, Time Units tab. For example, if the Unit/Time user preference is
set to Hour and you enter 1d, the value is converted to 8h." The factors are the Admin
Preferences Time Periods tab's own (:mod:`construction_pm.p6_time_periods`), and the
calendar side is :class:`construction_pm.scheduling.calendar_periods.CalendarTimePeriodFactors`,
so an entered bucket converts with the same numbers a duration displays with - never a
constant restated here.

Editability - the same page, whose last sentence runs across the PDF p. 248 / p. 249 page
break: "your user preference setting for 'Interval for
time-distributed resource calculations' (User Preferences, Resource Analysis tab)
determines the minimum timescale interval in which you can enter or edit data. For
example, if this option is set to Week, you can only enter or edit data in weekly,
monthly, quarterly, or financial period timescale buckets. ... When you display
timescale intervals smaller than the interval specified as your user preference, the
buckets are not editable." ``bucket_is_editable`` is that sentence; the server refuses
what it returns False for and the grid grays the same cell, so the rule cannot be talked
around by posting.

Curve stamp - PDF p. 245 (printed p. 51 of 68): "When you manually enter a value in a
future period bucket for an assignment, the module automatically enters a value of Manual
in the assignment's associated Curve column." ``assignment_curve`` derives that answer
from the stored buckets' origin rather than adding a column the reference product keeps
on the assignment row; the alternative is recorded as decision D5 in the unit's audit.

Even spread - PDF p. 247 (printed p. 53 of 68): "When you enter the total budgeted or
planned or remaining units for an assignment, the values are spread evenly over the
budgeted or planned duration of the activity." ``spread_total_over_periods`` follows the
rounding convention :func:`construction_pm.resources.loading.spread_units` already uses -
equal shares, the rounding remainder carried by the last period - so a spread and a
re-read cannot disagree by a fraction.

Planned/Remaining mirroring - PDF p. 247 (printed p. 53 of 68): "If the project option
'Link Budgeted or Planned and At Completion for not started activities' is selected
(Project Details, Calculations tab) and you enter a value in the Planned or Budgeted
Units field for a not started activity, the module automatically populates the Remaining
Units field with the same value; the reverse is also true." ``linked_bucket_pair`` is
that rule with the option passed in by the caller; storing the option itself is the
owner's decision D6, because the Calculations-tab record
(:class:`construction_pm.scheduling.schedule_options.ScheduleOptions`) is read by ten
modules and a field added there is a wider change than this row's write path.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Mapping

from ..p6_time_periods import TimePeriods
from ..scheduling.calendar_periods import CalendarTimePeriodFactors

# PDF p. 226 names the buckets; "hour" joins the assignment rate vocabulary.
BUCKET_TIMESCALES: tuple[str, ...] = (
    "hour",
    "day",
    "week",
    "month",
    "quarter",
    "financial_period",
    "year",
)

# PDF p. 248 states the interval in the same words the grid offers ("weekly, monthly,
# quarterly, or financial period"), so one vocabulary serves both sides of the rule.
BUCKET_INTERVALS: tuple[str, ...] = BUCKET_TIMESCALES

_TIMESCALE_RANK: dict[str, int] = {
    name: index for index, name in enumerate(BUCKET_TIMESCALES)
}

# CUBI's unset state. The reference product keeps the interval on a per-user
# preferences tab that this deployment has no store for (audit decision D4), so an
# unset interval is the finest one: the rule refuses nothing until a preference is
# persisted, which keeps today's behaviour intact instead of guessing a default.
DEFAULT_TIME_DISTRIBUTED_INTERVAL = "hour"

# The two fields the 'Edit Future Periods' box names (PDF p. 492).
FUTURE_BUCKET_FIELDS: tuple[str, ...] = ("planned", "remaining")

# Suffixes the Help itself spells. PDF p. 161 writes "3d6h" and "8h/d", so "h" and "d"
# are quoted material; w/mo/q/yr are the unambiguous initials of the increments listed
# on PDF p. 226. A bare "m" or "y" is refused rather than resolved by preference, since
# neither letter names one increment.
BUCKET_SUFFIXES: dict[str, str] = {
    "h": "hour",
    "d": "day",
    "w": "week",
    "wk": "week",
    "mo": "month",
    "q": "quarter",
    "yr": "year",
}

_BUCKET_TEXT = re.compile(
    r"^\s*(?P<quantity>-?\d+(?:\.\d+)?)\s*(?P<suffix>[A-Za-z]*)\s*$"
)

# PDF p. 247's Curve column value once a bucket is typed by hand.
MANUAL_CURVE = "Manual"


class FuturePeriodError(ValueError):
    """A bucket entry this vocabulary cannot express."""

    def __init__(self, code: str, **detail: object) -> None:
        super().__init__(code)
        self.code = code
        self.detail = dict(detail)


def timescale_rank(value: object) -> int:
    if not isinstance(value, str):
        raise FuturePeriodError("UNSUPPORTED_BUCKET_TIMESCALE", value=value)
    period = value.strip().lower().replace("-", "_").replace(" ", "_")
    if period in {"financial", "financial_periods", "fiscal_period"}:
        period = "financial_period"
    try:
        return _TIMESCALE_RANK[period]
    except KeyError as exc:
        raise FuturePeriodError("UNSUPPORTED_BUCKET_TIMESCALE", value=value) from exc


def bucket_is_editable(
    *,
    timescale: object,
    interval: object = DEFAULT_TIME_DISTRIBUTED_INTERVAL,
) -> bool:
    """False for a bucket finer than the interval, per PDF p. 248.

    Both arguments are normalised through :func:`timescale_rank`, so an unsupported
    word raises instead of silently answering editable.
    """

    return timescale_rank(timescale) >= timescale_rank(interval)


def hours_per_increment(
    increment: object,
    *,
    periods: TimePeriods,
    calendar: CalendarTimePeriodFactors | None = None,
) -> Decimal:
    """The hours one increment is worth, from one source of truth.

    The Time Periods tab is written as absolutes (p. 694: cleared means "always use"
    these settings, marked means "ignore the Hours per Time Period settings on this
    tab"), so a marked tab takes every factor from the calendar and a cleared tab
    takes every factor from itself. ``quarter`` is the one increment the tab does not
    carry, so it is three months of whichever source is in charge - derived
    arithmetic, not a number this module invents.
    """

    rank = timescale_rank(increment)
    period = BUCKET_TIMESCALES[rank]
    if period == "hour":
        return Decimal(1)
    if period == "financial_period":
        # A financial period's length is the project's financial calendar's business,
        # which this row's write path does not carry; refusing beats converting by a
        # guessed length.
        raise FuturePeriodError("UNSUPPORTED_BUCKET_CONVERSION", increment=period)
    if period == "quarter":
        return (
            hours_per_increment("month", periods=periods, calendar=calendar) * Decimal(3)
        )
    if periods.use_assigned_calendar_hours:
        if calendar is None:
            raise FuturePeriodError(
                "UNRESOLVED_BUCKET_CONVERSION", increment=period
            )
        return calendar.value_for(period)
    return periods.factor_for(period)


def parse_bucket_entry(
    raw: object,
    *,
    unit_time: object,
    periods: TimePeriods,
    calendar: CalendarTimePeriodFactors | None = None,
) -> Decimal:
    """Convert a typed cell into the assignment's own Unit/Time.

    "1d" over an hourly assignment is 8 when the tab (or the calendar it defers to)
    says eight hours per day - PDF p. 248's worked example. A number typed without a
    suffix is already in the unit the column displays in, so it is stored unchanged.
    """

    if isinstance(raw, Decimal):
        quantity: Decimal | None = raw
        suffix = ""
    elif isinstance(raw, (int, float)):
        quantity = Decimal(str(raw))
        suffix = ""
    elif isinstance(raw, str):
        match = _BUCKET_TEXT.match(raw)
        if match is None:
            raise FuturePeriodError("INVALID_BUCKET_ENTRY", value=raw)
        quantity = Decimal(match.group("quantity"))
        suffix = match.group("suffix").strip().lower()
    else:
        raise FuturePeriodError("INVALID_BUCKET_ENTRY", value=raw)
    if quantity is None or not quantity.is_finite() or quantity < 0:
        raise FuturePeriodError("INVALID_BUCKET_ENTRY", value=raw)
    unit_rank = timescale_rank(unit_time)
    target = BUCKET_TIMESCALES[unit_rank]
    if not suffix:
        # No suffix means the number is already in the unit the column displays in.
        entered = target
    else:
        entered = BUCKET_SUFFIXES.get(suffix)
        if entered is None:
            raise FuturePeriodError("UNKNOWN_BUCKET_UNIT", suffix=suffix)
    if entered == target:
        return quantity
    entered_hours = quantity * hours_per_increment(
        entered, periods=periods, calendar=calendar
    )
    target_hours = hours_per_increment(target, periods=periods, calendar=calendar)
    return _plain((entered_hours / target_hours).quantize(Decimal("0.000001")))


def _plain(value: Decimal) -> Decimal:
    """A converted bucket written without exponent notation.

    160 hours is stored and re-read as "160", not "1.6E+2": the column is text and the
    grid renders what the store holds, so a scientific spelling would reach the cell.
    """

    return Decimal(format(value.normalize(), "f"))


def spread_total_over_periods(
    total: object, period_starts: object
) -> tuple[tuple[str, Decimal], ...]:
    """Split an entered total evenly over the planned buckets (PDF p. 247).

    Equal shares to six decimal places with the remainder on the last period, which is
    how ``resources.loading.spread_units`` already absorbs rounding, so spreading the
    same total twice yields the same buckets.
    """

    if isinstance(total, str):
        amount = Decimal(total)
    elif isinstance(total, Decimal):
        amount = total
    elif isinstance(total, (int, float)):
        amount = Decimal(str(total))
    else:
        raise FuturePeriodError("INVALID_BUCKET_TOTAL", value=total)
    if not amount.is_finite() or amount < 0:
        raise FuturePeriodError("INVALID_BUCKET_TOTAL", value=total)
    starts = tuple(str(value) for value in period_starts)
    if not starts:
        raise FuturePeriodError("NO_PERIODS_TO_SPREAD")
    share = (amount / Decimal(len(starts))).quantize(Decimal("0.000001"))
    allocated = share * Decimal(len(starts) - 1)
    buckets: list[tuple[str, Decimal]] = [
        (period, share) for period in starts[:-1]
    ]
    buckets.append((starts[-1], amount - allocated))
    return tuple(buckets)


def linked_bucket_pair(
    *,
    link_planned_and_at_completion: bool,
    not_started: bool,
    planned: Decimal | None,
    remaining: Decimal | None,
) -> tuple[Decimal | None, Decimal | None]:
    """Mirror the two series when the project option is on (PDF p. 247).

    "the module automatically populates the Remaining Units field with the same value;
    the reverse is also true", and both halves of that sentence apply only to a not
    started activity, so an activity with progress keeps the two fields independent
    even with the option marked.
    """

    if not (link_planned_and_at_completion and not_started):
        return planned, remaining
    if planned is not None and remaining is None:
        return planned, planned
    if remaining is not None and planned is None:
        return remaining, remaining
    return planned, remaining


def assignment_curve(period_origins: object) -> str | None:
    """PDF p. 245: a hand-entered bucket sets the assignment's Curve to Manual.

    Derived from the stored buckets' origin, which is the fact the write path already
    keeps; an assignment nobody typed against reports no curve, which the grid leaves as
    the spread default rather than labelling it.
    """

    for origin in period_origins or ():
        if str(origin or "").strip().upper() == "MANUAL":
            return MANUAL_CURVE
    return None


def bucket_write_is_allowed(
    *,
    timescale: object,
    interval: object = DEFAULT_TIME_DISTRIBUTED_INTERVAL,
    editable_fields: Mapping[str, bool] | None = None,
) -> None:
    """Raise the refusal a gray cell represents, so client and server agree."""

    if not bucket_is_editable(timescale=timescale, interval=interval):
        raise FuturePeriodError(
            "BUCKET_INTERVAL_NOT_EDITABLE",
            timescale=timescale,
            interval=interval,
        )
    if editable_fields is None:
        return
    for field, allowed in editable_fields.items():
        if not allowed:
            raise FuturePeriodError("BUCKET_FIELD_NOT_EDITABLE", field=field)


__all__ = [
    "BUCKET_INTERVALS",
    "BUCKET_SUFFIXES",
    "BUCKET_TIMESCALES",
    "DEFAULT_TIME_DISTRIBUTED_INTERVAL",
    "FUTURE_BUCKET_FIELDS",
    "FuturePeriodError",
    "MANUAL_CURVE",
    "assignment_curve",
    "bucket_is_editable",
    "bucket_write_is_allowed",
    "hours_per_increment",
    "linked_bucket_pair",
    "parse_bucket_entry",
    "spread_total_over_periods",
    "timescale_rank",
]
