"""The General tab of Admin Preferences: separator, week start, default duration.

Three procedures of G57530-01 §4 land on one tab of one dialog, and each of them is
stated as an application-wide setting:

* "Change the global code separator (P6 Professional Only)" (printed p. 459 of the
  Help, guide pp. 37-38): "The global code separator is the character that separates
  cost account and activity codes to indicate hierarchy levels. The global code
  separator is used to indicate work breakdown structure (WBS) hierarchy levels if you
  do not specify a code separator for a project." The procedure is one field: "Click the
  General tab, then type a new code separator character in the Code Separator section."
* "Set the week start day (P6 Professional Only)" (p. 459, guide p. 38): "You can
  specify the day on which the calendar week begins. ... In the Starting Day of Week
  section, select the day on which you want the workweek to begin." with the Note "This
  setting applies to all global, project, and resource calendars." P6 Visualizer Help
  G57536-01 p. 19 repeats the same location from the other product: "The weekday on
  which the calendar week begins is specified on the General tab in the Starting Day of
  Week section."
* "Set a default activity duration (P6 Professional Only)" (p. 459, guide p. 38): "You
  can specify the default activity duration for new activities added in all projects.
  ... In the Activity Duration section, type a default activity duration in minutes,
  hours, days, weeks, months, or years." with the Note "If you change the default
  activity duration setting, the new default applies only to activities added after the
  change; existing activities are not affected."

G57535-02 p. 593 ("General tab - Admin Preference dialog box (P6 Professional Only)") is
the dialog's own field list and confirms all three plus a fourth control: "Code
Separator: The character that separates cost account and activity codes to indicate
hierarchy levels. You can type a new character", "Starting Day of Week: The first day of
the week for global, project, and resource calendars. You can select a new weekday",
"Activity Duration: The default duration for activities in all projects. You can type a
new duration", and "Finish date filters use start of Current Date, Week, and Month:
Determines how to define the timeframe of Current Day, Week, or Month filters that use
finish dates. Select this option to define the timeframe based on the beginning of the
day, week, or month. Clear this option to define the timeframe based on the end of the
day, week, or month." The same page opens the tab with "The General tab enables you to
specify general default options, such as the weekday on which the calendar week begins.
You can also specify the character that separates cost account codes to indicate
hierarchy levels and the default duration for new activities."

What the Help does not state, and this module therefore does not invent:

* No shipped separator character, no allowed charset and no length. p. 459 says only
  "type a new code separator character", so `code_separator` defaults to blank - meaning
  no separator is defined and no code value is measured as a hierarchy. That is the state
  an untouched tab leaves the write path in: `p6_code_repository.py:15-27` stores a flat
  value with no parent column, so the levels of a code tree come from the separator and
  from nowhere else, and an unset separator keeps every value at level 1. Once an
  administrator types a character, `p6_code_api.py` measures it (ADM-004d). The one-character bound is CUBI's
  own reading of "a code separator character", and refusing whitespace and control
  characters is CUBI's storage guard, both recorded as choices.
* No shipped starting day. p. 593 says what the field means, not what it holds out of
  the box. `week_start_day` therefore defaults to Monday, which is the week boundary
  CUBI already buckets on (tracking_read_model.py:109-114 rounds a date down with
  `value.weekday()`, i.e. Monday-first. An unset tab moves no bucket.
* No shipped default duration. `default_activity_duration` defaults to None, and an unset
  default keeps today's behaviour: the activity form still has to supply a duration
  (http/project_lifecycle_routes.py `build_activity` refuses `INVALID_DURATION_VALUE`).
* No documented state for the finish-date-filter checkbox, and CUBI has no
  Current Day/Week/Month filter timeframe to apply it to yet. The flag is stored,
  range-free and validated, and it is listed as an open item rather than claimed as a
  behaviour.

Two of these four fields are gates in the same sense as the Data Limits tab, and the
difference is deliberate. The separator gives the five *Code tree maximum levels* fields
something to measure (see `CODE_CEILING_KIND_FOR_SUBJECT_AREA`), which is how D-47 in the
decision log defines a code's hierarchy level: "the character that separates cost account
and activity codes to indicate hierarchy levels". That check runs through
`DataLimits.check`, so it inherits the tab's owner exemption (D-44) instead of
re-implementing it. The week start and the default duration convert or fill in a value;
they gate nobody, so the platform owner sees the same buckets and gets the same default
duration as every other account.

The default duration is expressed in the six units p. 459 lists, while CUBI stores an
activity duration in two (`scheduling/time_duration.py:11-12`: working-day,
working-hour). The bridge is the Time Periods tab, which states its own purpose in the
Help (G57535-02 p. 694): the Hours per Time Period factors "are used to convert hours to
other time increments for display, and to convert all non-hourly time increments to hours
for storage in the database". `resolve_default_activity_duration` therefore converts the
administrator's value to hours through those factors and back to the unit CUBI can store.
A brand-new activity has no calendar assignment at the moment the default is applied
(`activity_master_repository.py` `ActivityMaster` carries no calendar field), so the tab
is the only documented source available and no D-45 calendar override can apply.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from .administration_scope import resolve_preferences

# G57530-01 p. 38 / G57535-02 p. 593. The seven names are the vocabulary
# p6_financial_period_repository.py:76 already uses for the batch period picker, so the
# dialog and the Financial Periods window spell a weekday the same way. The slot is the
# offset into date.weekday(), which is what every calendar in this repository buckets on.
WEEK_START_DAYS: tuple[str, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

WEEK_START_SLOTS: dict[str, int] = {
    name: slot for slot, name in enumerate(WEEK_START_DAYS)
}

# The bucket CUBI already produces (tracking_read_model.py:109-114). See the docstring:
# the Help states no shipped starting day, so an unset tab must not move a bucket.
DEFAULT_WEEK_START_DAY = "monday"

# "type a new code separator character" - one character. Blank means no separator is
# defined, which is CUBI's behaviour today.
DEFAULT_CODE_SEPARATOR = ""
CODE_SEPARATOR_LENGTH = 1

# "type a default activity duration in minutes, hours, days, weeks, months, or years"
# (G57530-01 p. 38). Minute is the one unit the Time Periods tab carries no factor for,
# because P6 stores in hourly increments (G57535-02 p. 694), so 60 minutes per hour is
# arithmetic rather than a preference.
ACTIVITY_DURATION_UNITS: tuple[str, ...] = (
    "minute",
    "hour",
    "day",
    "week",
    "month",
    "year",
)

ACTIVITY_DURATION_MINUTES_PER_HOUR = Decimal(60)

# CUBI's activity duration vocabulary (scheduling/time_duration.py:11-12). The Help's six
# units fold into these two through the Time Periods factors; see the docstring.
DURATION_UNIT_HOUR = "working-hour"
DURATION_UNIT_DAY = "working-day"

DEFAULT_ACTIVITY_DURATION_UNIT = "day"

# The fourth control of p. 593. No procedure in the guide reaches it and CUBI has no
# finish-date filter timeframe to honour it, so it ships as a stored flag with no
# consumer; recorded as an open item instead of being dropped silently.
DEFAULT_FINISH_DATE_FILTERS_USE_START = False

GENERAL_SETTING_KINDS: tuple[str, ...] = (
    "code_separator",
    "week_start_day",
    "finish_date_filters_use_start",
    "default_activity_duration",
    "default_activity_duration_unit",
)

GENERAL_SETTING_LABELS: dict[str, str] = {
    "code_separator": "Code Separator",
    "week_start_day": "Starting Day of Week",
    "finish_date_filters_use_start": "Finish date filters use start of Current Date, Week, and Month",
    "default_activity_duration": "Activity Duration",
    "default_activity_duration_unit": "Activity Duration unit",
}

# The five *Code tree maximum levels* fields of G57535-02 pp. 565-566, keyed by the code
# subject area as the store spells it. Subject areas are stored with inconsistent
# capitalisation ("Activity", "activity", "ACTIVITY"), so every lookup case-folds the
# same way p6_code_api.py already does for the per-project count ceiling. The cost
# account tree is deliberately absent: its levels are already measured by parent links
# against cost_account_levels, and a second measurement of one tree would refuse a write
# twice for one reason.
CODE_CEILING_KIND_FOR_SUBJECT_AREA: dict[str, str] = {
    "activity": "activity_code_levels",
    "resource": "resource_code_levels",
    "project": "project_code_levels",
    "assignment": "assignment_code_levels",
    "role": "role_code_levels",
}


class P6GeneralSettingError(ValueError):
    """A field the General tab does not accept: a bad separator, day, unit or duration."""

    def __init__(
        self,
        code: str,
        *,
        kind: str = "",
        limit: object = None,
        value: object = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.kind = kind
        self.limit = limit
        self.value = value


def _separator_value(value: object) -> str:
    """One character, or blank for "no separator defined"."""

    if value is None:
        return DEFAULT_CODE_SEPARATOR
    if not isinstance(value, str):
        raise P6GeneralSettingError("INVALID_ADMIN_CODE_SEPARATOR", kind="code_separator")
    if value == "":
        return ""
    if len(value) > CODE_SEPARATOR_LENGTH:
        raise P6GeneralSettingError(
            "ADMIN_CODE_SEPARATOR_TOO_LONG",
            kind="code_separator",
            limit=CODE_SEPARATOR_LENGTH,
            value=value,
        )
    # CUBI's storage guard: a separator has to be typeable and printable, and it cannot
    # be whitespace, because a code value is trimmed on the way in. The Help states no
    # charset, so this is recorded as a choice rather than a documented rule.
    if value.isspace() or ord(value) < 33 or ord(value) == 127:
        raise P6GeneralSettingError("INVALID_ADMIN_CODE_SEPARATOR", kind="code_separator")
    return value


def _week_start_value(value: object) -> str:
    if value is None:
        return DEFAULT_WEEK_START_DAY
    if not isinstance(value, str):
        raise P6GeneralSettingError("INVALID_ADMIN_WEEK_START_DAY", kind="week_start_day")
    name = value.strip().lower()
    if name not in WEEK_START_SLOTS:
        raise P6GeneralSettingError(
            "ADMIN_WEEK_START_DAY_UNKNOWN",
            kind="week_start_day",
            limit=WEEK_START_DAYS,
            value=value,
        )
    return name


def _flag_value(value: object) -> bool:
    if not isinstance(value, bool):
        raise P6GeneralSettingError(
            "INVALID_ADMIN_FINISH_DATE_FILTER_OPTION",
            kind="finish_date_filters_use_start",
            value=value,
        )
    return value


def _duration_value(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise P6GeneralSettingError(
            "INVALID_ADMIN_DEFAULT_ACTIVITY_DURATION", kind="default_activity_duration"
        )
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise P6GeneralSettingError(
            "INVALID_ADMIN_DEFAULT_ACTIVITY_DURATION", kind="default_activity_duration"
        ) from exc
    # The same rule the stored activity already applies to its duration
    # (activity_master_repository.py:76-79): finite and never negative. The Help names no
    # maximum, so none is invented here.
    if not result.is_finite() or result < 0:
        raise P6GeneralSettingError(
            "ADMIN_DEFAULT_ACTIVITY_DURATION_OUT_OF_RANGE",
            kind="default_activity_duration",
            value=value,
        )
    return result


def _duration_unit_value(value: object) -> str:
    if value is None:
        return DEFAULT_ACTIVITY_DURATION_UNIT
    if not isinstance(value, str):
        raise P6GeneralSettingError(
            "INVALID_ADMIN_DEFAULT_ACTIVITY_DURATION_UNIT",
            kind="default_activity_duration_unit",
        )
    name = value.strip().lower()
    if name not in ACTIVITY_DURATION_UNITS:
        raise P6GeneralSettingError(
            "ADMIN_DEFAULT_ACTIVITY_DURATION_UNIT_UNKNOWN",
            kind="default_activity_duration_unit",
            limit=ACTIVITY_DURATION_UNITS,
            value=value,
        )
    return name


@dataclass(frozen=True)
class GeneralSettings:
    """The General tab: separator, starting day, finish-date filter flag, default duration."""

    code_separator: str = DEFAULT_CODE_SEPARATOR
    week_start_day: str = DEFAULT_WEEK_START_DAY
    finish_date_filters_use_start: bool = DEFAULT_FINISH_DATE_FILTERS_USE_START
    default_activity_duration: Decimal | None = None
    default_activity_duration_unit: str = DEFAULT_ACTIVITY_DURATION_UNIT

    @classmethod
    def defaults(cls) -> "GeneralSettings":
        """An unset tab, which is CUBI's behaviour today written down."""

        return cls()

    @classmethod
    def merged(cls, current: "GeneralSettings", payload: object) -> "GeneralSettings":
        """Apply a payload over the stored tab, field by field.

        A payload that omits a field leaves it alone - the rule the ID Lengths, Data
        Limits and Time Periods tabs already follow on this record - and a field the tab
        does not have is refused rather than dropped.
        """

        if payload is None:
            return current
        if not isinstance(payload, Mapping):
            raise P6GeneralSettingError("INVALID_ADMIN_GENERAL_SETTINGS")
        values: dict[str, Any] = current.as_dict()
        for key, raw in payload.items():
            kind = str(key)
            if kind == "code_separator":
                values[kind] = _separator_value(raw)
            elif kind == "week_start_day":
                values[kind] = _week_start_value(raw)
            elif kind == "finish_date_filters_use_start":
                values[kind] = _flag_value(raw)
            elif kind == "default_activity_duration":
                values[kind] = _duration_value(raw)
            elif kind == "default_activity_duration_unit":
                values[kind] = _duration_unit_value(raw)
            else:
                raise P6GeneralSettingError("UNKNOWN_ADMIN_GENERAL_SETTING_FIELD", kind=kind)
        return cls(**values)

    @classmethod
    def from_payload(cls, payload: object) -> "GeneralSettings":
        return cls.merged(cls.defaults(), payload)

    @classmethod
    def from_json(cls, raw: object) -> "GeneralSettings":
        """Read the stored blob. A blank or damaged row means an unset tab.

        Damaged cells are skipped rather than raised so one bad value cannot make the
        whole preferences record unreadable; everything that survives is still validated,
        and the write path validates the tab again.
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
                if kind == "code_separator":
                    values[kind] = _separator_value(raw_value)
                elif kind == "week_start_day":
                    values[kind] = _week_start_value(raw_value)
                elif kind == "finish_date_filters_use_start":
                    values[kind] = _flag_value(raw_value)
                elif kind == "default_activity_duration":
                    values[kind] = _duration_value(raw_value)
                elif kind == "default_activity_duration_unit":
                    values[kind] = _duration_unit_value(raw_value)
            except P6GeneralSettingError:
                continue
        return cls(**values)

    def validate(self) -> None:
        _separator_value(self.code_separator)
        _week_start_value(self.week_start_day)
        _flag_value(self.finish_date_filters_use_start)
        _duration_value(self.default_activity_duration)
        _duration_unit_value(self.default_activity_duration_unit)

    def as_dict(self) -> dict[str, Any]:
        return {
            "code_separator": self.code_separator,
            "week_start_day": self.week_start_day,
            "finish_date_filters_use_start": self.finish_date_filters_use_start,
            "default_activity_duration": (
                None
                if self.default_activity_duration is None
                else str(self.default_activity_duration)
            ),
            "default_activity_duration_unit": self.default_activity_duration_unit,
        }

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), sort_keys=True)

    @property
    def week_start_slot(self) -> int:
        """The stored day as a `date.weekday()` offset."""

        return WEEK_START_SLOTS[self.week_start_day]

    def week_bucket_start(self, value: date) -> date:
        """The first day of the week `value` falls in, per the tab.

        Monday leaves `value - timedelta(days=value.weekday())`, which is the expression
        at tracking_read_model.py:113; Sunday moves the boundary two days earlier for
        a mid-week date and one day earlier for a Monday.
        """

        if not isinstance(value, date):
            raise P6GeneralSettingError("INVALID_ADMIN_WEEK_BUCKET_DATE")
        return value - timedelta(days=(value.weekday() - self.week_start_slot) % 7)

    def code_segments(self, value: object) -> tuple[str, ...]:
        """The hierarchy segments of one code value.

        With no separator defined a value is one segment, so the tab being unset keeps
        every code at level 1 and no ceiling can bite. A stored empty segment is counted
        as a level: the Help defines the levels by the separator, not by what is written
        between two of them.
        """

        text = "" if value is None else str(value)
        if not self.code_separator:
            return (text,)
        return tuple(text.split(self.code_separator))

    def code_depth(self, value: object) -> int:
        """The level a code value reaches: its segment count, from 1."""

        return max(1, len(self.code_segments(value)))

    def ceiling_kind_for_subject_area(self, subject_area: object) -> str | None:
        """Which *Code tree maximum levels* field governs this subject area."""

        name = "" if subject_area is None else str(subject_area).strip().lower()
        return CODE_CEILING_KIND_FOR_SUBJECT_AREA.get(name)

    def default_duration_hours(self, time_periods: Any) -> Decimal | None:
        """The stored default, in hours, converted through the Time Periods tab.

        None means the tab holds no default, which is not the same as a default of zero.
        Hours per time period come from the tab itself; a brand-new activity has no
        calendar assignment yet, so the D-45 calendar override has nothing to read.
        """

        if self.default_activity_duration is None:
            return None
        unit = self.default_activity_duration_unit
        if unit == "minute":
            return self.default_activity_duration / ACTIVITY_DURATION_MINUTES_PER_HOUR
        return self.default_activity_duration * time_periods.factor_for(unit)

    def resolve_default_activity_duration(self, time_periods: Any) -> tuple[Decimal, str] | None:
        """The (value, unit) an activity form omits, in CUBI's two-unit vocabulary.

        A minute or hour default is stored as working-hour; a day, week, month or year
        default is stored as working-day, and both go through the same hours figure so the
        round trip is exact (30h at 8h/d is 3.75 working days whichever way it is asked).
        """

        hours = self.default_duration_hours(time_periods)
        if hours is None:
            return None
        if self.default_activity_duration_unit in ("minute", "hour"):
            return hours, DURATION_UNIT_HOUR
        per_day = time_periods.factor_for("day")
        if per_day <= 0:
            raise P6GeneralSettingError("INVALID_ADMIN_TIME_PERIOD_HOURS", kind="hours_per_day")
        return hours / per_day, DURATION_UNIT_DAY


@dataclass(frozen=True)
class P6GeneralSettingsPolicy:
    """Live view of the tab, so a saved separator applies to the next write."""

    read_settings: Callable[[str, str], GeneralSettings]

    def settings(self, tenant_id: str, project_id: str) -> GeneralSettings:
        value = self.read_settings(tenant_id, project_id)
        if not isinstance(value, GeneralSettings):
            raise P6GeneralSettingError("INVALID_ADMIN_GENERAL_SETTINGS")
        return value

    def week_bucket_start(self, tenant_id: str, project_id: str, value: date) -> date:
        return self.settings(tenant_id, project_id).week_bucket_start(value)

    def code_depth(self, tenant_id: str, project_id: str, value: object) -> int:
        return self.settings(tenant_id, project_id).code_depth(value)


def settings_from_preferences_row(row: Any) -> GeneralSettings:
    """The stored preferences record as the tab's own object.

    ADM-004d gives the separator its first consumer, and the record keeps the General
    tab as three flat text columns (`administration_persistence.py:493-495`) while this
    module models the tab as one object. Two columns map straight across. The default
    duration does not: the record holds the typed text ("8h"), which the activity path
    already splits with `split_activity_duration`, and a unit guessed here would be a
    second parser of one field. Leaving it unset is the state `GeneralSettings.defaults`
    already documents for a tab nobody has filled in, and neither the separator nor the
    week boundary reads it.
    """

    if row is None:
        return GeneralSettings.defaults()
    stored_day = str(getattr(row, "week_start_day", "") or "").strip().lower()
    return GeneralSettings(
        code_separator=_separator_value(getattr(row, "code_separator", "")),
        week_start_day=(
            stored_day if stored_day in WEEK_START_SLOTS else DEFAULT_WEEK_START_DAY
        ),
    )


def policy_from_administration_store(store: Any) -> P6GeneralSettingsPolicy:
    """Bind the policy to the preferences row the Administration window writes.

    Read through ``resolve_preferences`` so a project with no row of its own answers with the tenant's
    application-wide row, exactly as the General tab of the dialog shows it.
    """

    return P6GeneralSettingsPolicy(
        lambda tenant_id, project_id: settings_from_preferences_row(
            resolve_preferences(store, tenant_id, project_id)[0]
        )
    )


def settings_or_defaults(
    policy: P6GeneralSettingsPolicy | None, tenant_id: str, project_id: str
) -> GeneralSettings:
    """A surface wired without the policy keeps today's behaviour."""

    if policy is None:
        return GeneralSettings.defaults()
    return policy.settings(tenant_id, project_id)


__all__ = [
    "ACTIVITY_DURATION_MINUTES_PER_HOUR",
    "ACTIVITY_DURATION_UNITS",
    "CODE_CEILING_KIND_FOR_SUBJECT_AREA",
    "CODE_SEPARATOR_LENGTH",
    "DEFAULT_ACTIVITY_DURATION_UNIT",
    "DEFAULT_CODE_SEPARATOR",
    "DEFAULT_FINISH_DATE_FILTERS_USE_START",
    "DEFAULT_WEEK_START_DAY",
    "DURATION_UNIT_DAY",
    "DURATION_UNIT_HOUR",
    "GENERAL_SETTING_KINDS",
    "GENERAL_SETTING_LABELS",
    "P6GeneralSettingError",
    "P6GeneralSettingsPolicy",
    "GeneralSettings",
    "WEEK_START_DAYS",
    "WEEK_START_SLOTS",
    "policy_from_administration_store",
    "settings_from_preferences_row",
    "settings_or_defaults",
]
