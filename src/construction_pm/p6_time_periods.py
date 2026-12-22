"""Administrative workhours from the Admin Preferences Time Periods tab.

G57530-01 §4 p. 39 ("Set default workhours (P6 Professional Only)") puts the control
on Admin, Admin Preferences, Time Periods tab and states what the numbers are for:
"P6 Professional calculates and stores time unit values in hourly increments, but
users can set preferences to display time units in other increments, such as days or
weeks. The values specified for Hours per Time Period are used to convert hours to
other time increments for display, and to convert all non-hourly time increments to
hours for storage in the database. As an administrator, you can globally specify the
conversion factors, or you can enable the Hours per Time Period settings defined for
each calendar to control how units and durations are converted and stored."

The same procedure leaves the administrator one choice and two ways to take it: "3. If
you want to globally specify conversion factors, in the Hours per Time Period section,
type the default number of work hours you want to use for each time period. If you want
to use the Hours per Time Period settings defined in each calendar as conversion
factors, mark the 'Use assigned calendar to specify the number of work hours for each
time period' checkbox." So the tab has exactly two modes, and `use_assigned_calendar_hours`
is the switch between them.

The tab's own field list - G57535-02 p. 694, "Time Periods tab - Admin Preferences
dialog box (P6 Professional Only)" - gives each mode's behaviour without ambiguity.
Cleared: "Clear this checkbox if you want to always use the Hours per Time Period
settings you specify on this tab to convert and store units and durations in the
database." Marked: "Mark this checkbox to ignore the Hours per Time Period settings on
this tab. When you mark this checkbox, P6 Professional converts and stores units and
durations using the Hours per Time Period settings defined in each activity's or
resource's assigned calendar." Both sentences are written as absolutes - "always use
the settings you specify on this tab", "ignore the Hours per Time Period settings on
this tab" - so one source of truth is read per mode, never the deeper of the two, and
`resolve_hours_per_day` implements exactly that.

Each field carries its own range in the same document, at G57535-02 p. 607 ("Hours per
Time Period dialog box"): "Hours/Day: ... Valid range is 1-24", "Hours/Week: ... Valid
range is 1-168", "Hours/Month: ... Valid range is 1-744", "Hours/Year: ... Valid range
is 1-8784." Those four ranges are transcribed, not chosen. The dialog is the calendar
side of the same section; the tab holds the same four factors for the whole
application, which is why the field names match `CalendarTimePeriodFactors`
(src/construction_pm/scheduling/calendar_periods.py:35-38) cell for cell.

The default state of the checkbox is stated too, as advice with a worked example.
G57535-02 p. 161: "To avoid unexpected display results, an administrator should mark
the 'Use assigned calendar to specify the number of work hours for each time period'
checkbox on the Admin Preferences, Time Periods tab." `use_assigned_calendar_hours`
therefore defaults to True, which is also CUBI's behaviour today: every non-daily
assignment rate is converted through the hours-per-day of the calendar snapshot the
assignment was made against. An unset tab changes nothing.

The same page pair gives the arithmetic, which is what the tests below measure rather
than restate (G57535-02 pp. 160-161): "Admin Preferences, Hours per Time Period = 8h/d
/ Activity calendar, Work hours per day = 10h/d / User-entered activity duration = 30h
/ Actual duration display = 3d6h (30h duration/8h per day, based on the conversion
factor set in Admin Preferences) / Expected duration display = 3d (30h duration/10h per
day, based on the conversion factor set in the activity calendar)". A global tab of
8h/d over a 10h/d calendar is expected to display 3d6h, not 3d; the "unexpected"
result is the documented consequence of leaving the checkbox cleared, so the two modes
must disagree on that input.

The tab's second section - "Time Period Abbreviations: For each time period increment,
specify the abbreviation you want to use when displaying time unit values" (p. 694),
reached by "In the Time Period Abbreviations section, type the abbreviations you want
to use when displaying each time period" (G57530-01 p. 40) - is stored and validated
here. The Help names no length and no shipped spelling for these fields, so two of the
five defaults are the only spellings the Help itself writes ("3d6h", "8h/d" on
p. 161: hour "h", day "d") and the other three default to blank. A blank abbreviation
means no label, which is the behaviour G57535-02 p. 203 describes for the label
checkbox: "A time period does not display if the Show Duration Label checkbox is not
marked". The 12-character guard on an abbreviation is CUBI's own storage limit, not a
Help range, and it is written down as such in the closure record rather than presented
as a documented rule.

One point of this tab is not a gate, and that distinction is deliberate. The ceilings
on the Data Limits tab and the maximums on the ID Lengths tab refuse a write; the
factors here convert a value. There is therefore no owner_exempt flag on this record:
the platform-owner exemption recorded as D-44 in the decision log exists so no
privilege, ceiling or restriction can block that account, and a conversion factor
blocks nobody - giving the owner a different hours-per-day than every other account
would change the owner's numbers, not the owner's access. `test_owner_hours_convert_like_everyone`
measures that equality instead of assuming it.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from .administration_scope import resolve_preferences

# G57535-02 p. 607: field name, the label the dialog uses, the range the Help states
# in that field's own sentence, and CUBI's shipped value. The shipped values are the
# ones CalendarTimePeriodFactors already carries (scheduling/calendar_periods.py:35-38)
# so that an unset tab is today's behaviour written down, not a new number.
TIME_PERIOD_FIELDS: tuple[tuple[str, str, int, int, int], ...] = (
    ("hours_per_day", "Hours/Day", 1, 24, 8),
    ("hours_per_week", "Hours/Week", 1, 168, 40),
    ("hours_per_month", "Hours/Month", 1, 744, 160),
    ("hours_per_year", "Hours/Year", 1, 8784, 2080),
)

TIME_PERIOD_KINDS: tuple[str, ...] = tuple(key for key, _, _, _, _ in TIME_PERIOD_FIELDS)

TIME_PERIOD_LABELS: dict[str, str] = {key: label for key, label, _, _, _ in TIME_PERIOD_FIELDS}

TIME_PERIOD_RANGES: dict[str, tuple[int, int]] = {
    key: (minimum, maximum) for key, _, minimum, maximum, _ in TIME_PERIOD_FIELDS
}

DEFAULT_TIME_PERIODS: dict[str, int] = {
    key: default for key, _, _, _, default in TIME_PERIOD_FIELDS
}

# The five increments p. 694 displays units and durations in ("as hours, days, weeks,
# months, or years") and the vocabulary CUBI already accepts for an assignment rate
# (p6_resource_assignment_repository.py:60). "hour" is not a tab field - P6 stores in
# hourly increments, so its factor is 1 by definition.
TIME_PERIOD_INCREMENTS: tuple[str, ...] = ("hour",) + TIME_PERIOD_KINDS

TIME_PERIOD_HOUR_FACTOR = 1

# p. 694 "Time Period Abbreviations" names one abbreviation per increment. Only the two
# the Help spells out itself (p. 161: "3d6h", "8h/d") ship a value; see the docstring.
TIME_PERIOD_ABBREVIATION_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("abbreviation_hour", "hour", "h"),
    ("abbreviation_day", "day", "d"),
    ("abbreviation_week", "week", ""),
    ("abbreviation_month", "month", ""),
    ("abbreviation_year", "year", ""),
)

TIME_PERIOD_ABBREVIATION_KINDS: tuple[str, ...] = tuple(
    key for key, _, _ in TIME_PERIOD_ABBREVIATION_FIELDS
)

TIME_PERIOD_ABBREVIATION_FOR_INCREMENT: dict[str, str] = {
    increment: key for key, increment, _ in TIME_PERIOD_ABBREVIATION_FIELDS
}

DEFAULT_TIME_PERIOD_ABBREVIATIONS: dict[str, str] = {
    key: default for key, _, default in TIME_PERIOD_ABBREVIATION_FIELDS
}

# CUBI's own storage guard. The Help says "type the abbreviations you want to use"
# (G57530-01 p. 40) and states no length, so this bound is documented as a choice.
TIME_PERIOD_ABBREVIATION_MAX = 12

# G57535-02 p. 694 / G57530-01 p. 39, in the dialog's own words.
USE_ASSIGNED_CALENDAR_LABEL = (
    "Use assigned calendar to specify the number of work hours for each time period"
)

# Marked is the state the Help recommends (p. 161) and the state CUBI behaves as today.
DEFAULT_USE_ASSIGNED_CALENDAR_HOURS = True


class P6TimePeriodError(ValueError):
    """A factor outside the tab's range, or a damaged abbreviation."""

    def __init__(
        self,
        code: str,
        *,
        kind: str = "",
        limit: int | None = None,
        value: object = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.kind = kind
        self.limit = limit
        self.value = value


def _factor_value(value: object, kind: str) -> int:
    """One field of the Hours per Time Period section: an integer in its range.

    The refusal carries the bound that was broken and the value that broke it, so the
    dialog can mark its own box instead of reporting a form-level failure.
    """

    minimum, maximum = TIME_PERIOD_RANGES[kind]
    if isinstance(value, bool) or not isinstance(value, int):
        raise P6TimePeriodError(
            "INVALID_ADMIN_TIME_PERIOD_HOURS", kind=kind, limit=maximum, value=value
        )
    if value < minimum:
        raise P6TimePeriodError(
            "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE", kind=kind, limit=minimum, value=value
        )
    if value > maximum:
        raise P6TimePeriodError(
            "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE", kind=kind, limit=maximum, value=value
        )
    return value


def _abbreviation_value(value: object, kind: str) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise P6TimePeriodError("INVALID_ADMIN_TIME_PERIOD_ABBREVIATION", kind=kind)
    text = value.strip()
    if len(text) > TIME_PERIOD_ABBREVIATION_MAX:
        raise P6TimePeriodError(
            "ADMIN_TIME_PERIOD_ABBREVIATION_TOO_LONG",
            kind=kind,
            limit=TIME_PERIOD_ABBREVIATION_MAX,
            value=text,
        )
    if any(ord(character) < 32 for character in text):
        raise P6TimePeriodError("INVALID_ADMIN_TIME_PERIOD_ABBREVIATION", kind=kind)
    return text


def _hours(value: object, kind: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise P6TimePeriodError("INVALID_TIME_PERIOD_HOURS", kind=kind) from exc
    if not result.is_finite() or result < 0:
        raise P6TimePeriodError("INVALID_TIME_PERIOD_HOURS", kind=kind)
    return result


@dataclass(frozen=True)
class TimePeriods:
    """The Time Periods tab: four conversion factors, a mode, five abbreviations."""

    hours_per_day: int = DEFAULT_TIME_PERIODS["hours_per_day"]
    hours_per_week: int = DEFAULT_TIME_PERIODS["hours_per_week"]
    hours_per_month: int = DEFAULT_TIME_PERIODS["hours_per_month"]
    hours_per_year: int = DEFAULT_TIME_PERIODS["hours_per_year"]
    # The checkbox. True = marked = the calendar of each activity or resource decides
    # and this tab is ignored; False = cleared = this tab always decides.
    use_assigned_calendar_hours: bool = DEFAULT_USE_ASSIGNED_CALENDAR_HOURS
    abbreviation_hour: str = DEFAULT_TIME_PERIOD_ABBREVIATIONS["abbreviation_hour"]
    abbreviation_day: str = DEFAULT_TIME_PERIOD_ABBREVIATIONS["abbreviation_day"]
    abbreviation_week: str = DEFAULT_TIME_PERIOD_ABBREVIATIONS["abbreviation_week"]
    abbreviation_month: str = DEFAULT_TIME_PERIOD_ABBREVIATIONS["abbreviation_month"]
    abbreviation_year: str = DEFAULT_TIME_PERIOD_ABBREVIATIONS["abbreviation_year"]

    @classmethod
    def defaults(cls) -> "TimePeriods":
        """An unset tab: CUBI's current factors and the checkbox the Help recommends."""

        return cls()

    @classmethod
    def merged(cls, current: "TimePeriods", payload: object) -> "TimePeriods":
        """Apply a payload over the stored tab, field by field.

        A payload that omits a field leaves it alone - the rule the ID Lengths and
        Data Limits tabs already follow on this record - and a field the tab does not
        have is refused rather than dropped, so a typo cannot silently widen a factor.
        """

        if payload is None:
            return current
        if not isinstance(payload, Mapping):
            raise P6TimePeriodError("INVALID_ADMIN_TIME_PERIODS")
        values: dict[str, Any] = current.as_dict()
        for key, raw in payload.items():
            kind = str(key)
            if kind in TIME_PERIOD_KINDS:
                values[kind] = _factor_value(raw, kind)
            elif kind in TIME_PERIOD_ABBREVIATION_KINDS:
                values[kind] = _abbreviation_value(raw, kind)
            elif kind == "use_assigned_calendar_hours":
                if not isinstance(raw, bool):
                    raise P6TimePeriodError(
                        "INVALID_ADMIN_USE_ASSIGNED_CALENDAR_HOURS", value=raw
                    )
                values[kind] = raw
            else:
                raise P6TimePeriodError("UNKNOWN_ADMIN_TIME_PERIOD_FIELD", kind=kind)
        return cls(**values)

    @classmethod
    def from_payload(cls, payload: object) -> "TimePeriods":
        return cls.merged(cls.defaults(), payload)

    @classmethod
    def from_json(cls, raw: object) -> "TimePeriods":
        """Read the stored blob. A blank or damaged row means an unset tab.

        Damaged values are skipped rather than raised so one bad cell cannot make the
        preferences record unreadable; every field that survives is still range-checked,
        and the write path validates the whole tab again.
        """

        if not isinstance(raw, str) or not raw.strip():
            return cls.defaults()
        try:
            parsed = json.loads(raw)
        except ValueError:
            return cls.defaults()
        if not isinstance(parsed, Mapping):
            return cls.defaults()
        values: dict[str, Any] = cls.defaults().as_dict()
        for key, raw_value in parsed.items():
            kind = str(key)
            try:
                if kind in TIME_PERIOD_KINDS:
                    values[kind] = _factor_value(raw_value, kind)
                elif kind in TIME_PERIOD_ABBREVIATION_KINDS:
                    values[kind] = _abbreviation_value(raw_value, kind)
                elif kind == "use_assigned_calendar_hours" and isinstance(
                    raw_value, bool
                ):
                    values[kind] = raw_value
            except P6TimePeriodError:
                continue
        return cls(**values)

    def validate(self) -> None:
        for kind in TIME_PERIOD_KINDS:
            _factor_value(getattr(self, kind), kind)
        for kind in TIME_PERIOD_ABBREVIATION_KINDS:
            _abbreviation_value(getattr(self, kind), kind)
        if not isinstance(self.use_assigned_calendar_hours, bool):
            raise P6TimePeriodError("INVALID_ADMIN_USE_ASSIGNED_CALENDAR_HOURS")

    def as_dict(self) -> dict[str, Any]:
        return {
            **{kind: getattr(self, kind) for kind in TIME_PERIOD_KINDS},
            "use_assigned_calendar_hours": self.use_assigned_calendar_hours,
            **{kind: getattr(self, kind) for kind in TIME_PERIOD_ABBREVIATION_KINDS},
        }

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), sort_keys=True)

    def factor_for(self, increment: object) -> Decimal:
        """Hours in one time period, per this tab.

        "hour" returns 1 because P6 stores in hourly increments (p. 694); an increment
        the tab does not know is refused rather than guessed at, since guessing would
        put an undocumented factor into a schedule.
        """

        if not isinstance(increment, str):
            raise P6TimePeriodError("INVALID_TIME_PERIOD_INCREMENT")
        period = increment.strip().lower()
        if period == "hour":
            return Decimal(TIME_PERIOD_HOUR_FACTOR)
        kind = f"hours_per_{period}"
        if kind not in TIME_PERIOD_KINDS:
            raise P6TimePeriodError("UNSUPPORTED_TIME_PERIOD_INCREMENT", kind=period)
        return Decimal(getattr(self, kind))

    def abbreviation_for(self, increment: object) -> str:
        if not isinstance(increment, str):
            raise P6TimePeriodError("INVALID_TIME_PERIOD_INCREMENT")
        period = increment.strip().lower()
        kind = TIME_PERIOD_ABBREVIATION_FOR_INCREMENT.get(period)
        if kind is None:
            raise P6TimePeriodError("UNSUPPORTED_TIME_PERIOD_INCREMENT", kind=period)
        return str(getattr(self, kind))

    def resolve_hours_per_day(self, calendar_hours_per_day: Decimal | None) -> Decimal | None:
        """The hours-per-day a conversion must use, given the checkbox.

        Marked: the assigned calendar decides, and this tab's Hours/Day is ignored -
        including when the calendar cannot be read, which stays the caller's unresolved
        value instead of being papered over with the tab's number. Cleared: this tab
        decides, and the calendar is not consulted at all.
        """

        if self.use_assigned_calendar_hours:
            if calendar_hours_per_day is None:
                return None
            return _hours(calendar_hours_per_day, "calendar_hours_per_day")
        return Decimal(self.hours_per_day)

    def split_for_display(
        self, total_hours: object, increment: str
    ) -> tuple[Decimal, Decimal]:
        """Whole periods and the leftover hours, the arithmetic p. 161 shows.

        30h at 8h per day is (3, 6); the same 30h at 10h per day is (3, 0). The
        remainder is always stated in hours, because the module stores in hours.
        """

        hours = _hours(total_hours, "total_hours")
        period = self.factor_for(increment)
        whole = (hours / period).to_integral_value(rounding="ROUND_DOWN")
        if whole < 0:
            whole = Decimal(0)
        remainder = hours - whole * period
        return whole, remainder

    def format_duration(self, total_hours: object, increment: str) -> str:
        """Render an hour total the way the Help's example renders it ("3d6h").

        An increment whose abbreviation is blank contributes no label, which follows
        G57535-02 p. 203: a time period does not display when its label is not shown.
        """

        whole, remainder = self.split_for_display(total_hours, increment)
        label = self.abbreviation_for(increment)
        parts = ""
        if whole or remainder == 0:
            parts += f"{_trim(whole)}{label}"
        if remainder:
            parts += f"{_trim(remainder)}{self.abbreviation_hour}"
        return parts


def _trim(value: Decimal) -> str:
    normalized = value.normalize()
    if normalized == normalized.to_integral_value():
        return str(normalized.to_integral_value())
    return str(normalized)


@dataclass(frozen=True)
class P6TimePeriodPolicy:
    """Live view of the tab, so a saved factor applies to the next conversion."""

    read_time_periods: Callable[[str, str], TimePeriods]

    def settings(self, tenant_id: str, project_id: str) -> TimePeriods:
        value = self.read_time_periods(tenant_id, project_id)
        if not isinstance(value, TimePeriods):
            raise P6TimePeriodError("INVALID_ADMIN_TIME_PERIODS")
        return value

    def resolve_hours_per_day(
        self, tenant_id: str, project_id: str, calendar_hours_per_day: Decimal | None
    ) -> Decimal | None:
        return self.settings(tenant_id, project_id).resolve_hours_per_day(
            calendar_hours_per_day
        )


def policy_from_administration_store(store: Any) -> P6TimePeriodPolicy:
    """Bind the policy to the preferences store the administration screen writes.

    ``resolve_preferences`` is the one resolution rule the dialog and the enforcing surfaces share, so the
    conversion factors a project inherits are the ones its Time Periods tab displays.
    """

    return P6TimePeriodPolicy(
        lambda tenant_id, project_id: resolve_preferences(
            store, tenant_id, project_id
        )[0].time_periods
    )


def settings_or_defaults(
    policy: P6TimePeriodPolicy | None, tenant_id: str, project_id: str
) -> TimePeriods:
    """A surface wired without the policy keeps the calendar's own factors."""

    if policy is None:
        return TimePeriods.defaults()
    return policy.settings(tenant_id, project_id)


__all__ = [
    "DEFAULT_TIME_PERIODS",
    "DEFAULT_USE_ASSIGNED_CALENDAR_HOURS",
    "TIME_PERIOD_ABBREVIATION_FIELDS",
    "TIME_PERIOD_ABBREVIATION_FOR_INCREMENT",
    "TIME_PERIOD_ABBREVIATION_KINDS",
    "TIME_PERIOD_ABBREVIATION_MAX",
    "TIME_PERIOD_FIELDS",
    "TIME_PERIOD_HOUR_FACTOR",
    "TIME_PERIOD_INCREMENTS",
    "TIME_PERIOD_KINDS",
    "TIME_PERIOD_LABELS",
    "TIME_PERIOD_RANGES",
    "P6TimePeriodError",
    "P6TimePeriodPolicy",
    "TimePeriods",
    "USE_ASSIGNED_CALENDAR_LABEL",
    "policy_from_administration_store",
    "settings_or_defaults",
]
