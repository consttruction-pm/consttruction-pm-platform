"""The 'Select summarization periods' section of the Admin Preferences Options tab.

Help G57535-02 documents this section twice, in the two places a reader looks for it:

* ch. 11 "Summary Service", "Set global summarization options (P6 Professional Only)",
  printed page 9 of 31 (``docs/reference/help/engineering-v26/pages.txt:23424-23455``):
  "In addition to specifying summarization options per project (Project Details, Settings
  tab), if you have administrator rights, you can specify global summarization options for
  storing resource spreads at the activity and resource levels. 1. Choose Admin,
  Preferences. 2. Select the Options tab. 3. In the 'Select summarization periods' section,
  choose how you want to summarize and store resource data: By calendar, By financial
  period, or both. If you choose to summarize and store resource data by calendar intervals,
  in the WBS Level field, choose the time interval, such as week or month, for storing
  summarized activity data. Then, in the Resource/Role Assignment Level field, choose the
  time interval, such as week or month, for storing summarized resource data."
* ch. 12 "Defining Administrative Preferences (P6 Professional Only)", the same procedure at
  printed page 7 of 49 (``:24930-24979``), which is where the dialog itself is documented.

The tab's field list - ch. 14 "Options tab - Admin Preferences dialog box (P6 Professional
Only)", printed page 108 of 187 (``:33596-33620``) - states each control's meaning and the
one shipped default the section has:

* "Specify the interval to summarize and store resource spreads"
* "By calendar: Choose this option if you want to summarize and store activity and resource
  spreads according to the calendar intervals you specify in the WBS Level and Resource/Role
  Assignment Level fields. This option is selected by default."
* "WBS Level: Choose the time interval, such as week or month, for storing summarized
  activity data."
* "Resource/Role Assignment Level: Choose the time interval, such as week or month, for
  storing summarized resource data."
* "By financial period: Select this option if you want to summarize and store activity and
  resource data in financial period intervals that correspond to the range of financial
  periods defined in the Financial Periods dictionary."

Three consequences of that page pair are the behaviour this module exists to carry, and all
three are stated as rules rather than advice at ch. 11 printed page 10 of 31
(``:23466-23475``):

* "If you summarize projects with the 'By calendar' option selected, then clear the checkbox
  and summarize projects again, the previously existing summary activity and resource spreads
  are not removed; you must remove them manually." A cleared checkbox therefore narrows what
  the next run writes; it never deletes. ``modes()`` is the list the next run may overwrite,
  and everything outside that list is left alone by ``summarize_persistence.replace_periods``.
* "If no financial period calendars are defined, you can select the 'By financial period'
  option but data will not be summarized by financial period." Marking the box is allowed and
  meaningless without periods, so the mode is reported as applied-but-empty rather than
  refused. The caller supplies the period count it read; this module states the rule.
* "If you choose to summarize by both calendar and financial period intervals, the runtime of
  summarizer jobs will increase." Both modes on one run is a supported shape, not a conflict.

What the Help does not state, and this module therefore records as CUBI's own choice:

* No shipped interval for either field. Page 108 says what each field means and gives two
  examples ("such as week or month"); no page in the corpus prints a starting value, so both
  default to ``month``. The vocabulary is CUBI's existing rate-period set -
  ``p6_resource_assignment_repository.py:77`` accepts exactly "hour", "day", "week", "month",
  "year" for an assignment's Units/Time period - minus "hour", because P6 already stores in
  hourly increments (printed page 38 of 66, ``:8830-8832``: "P6 Professional calculates and
  stores time unit values in hourly increments") and an hourly summarization interval would
  therefore store a spread no coarser than the assignment-period rows the rollup reads.
* No rule for the section with both checkboxes cleared. Page 9 names three choices - "By
  calendar, By financial period, or both" - and no fourth, so the state is storable (an
  administrator may have arrived there by clearing one marked box, which page 10 describes)
  and the next run writes no spreads of either kind. It is not refused, because refusing would
  invent a rule the printed page does not have.

Week buckets are not re-derived here. Ch. 12 printed page 5 makes the starting weekday a
global preference ("This setting applies to all global, project, and resource calendars"), and
``p6_general_settings.GeneralSettings.week_bucket_start`` already implements it, so
``calendar_bucket_start`` takes that function as an argument instead of owning a second
weekday table.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

# Page 108 prints "This option is selected by default" for By calendar and prints no
# default sentence for By financial period, so the shipped section is one box marked and
# one box cleared.
DEFAULT_BY_CALENDAR = True
DEFAULT_BY_FINANCIAL_PERIOD = False

# CUBI's own shipped value for both interval fields; see the docstring.
DEFAULT_SUMMARIZE_INTERVAL = "month"

# The intervals the two fields may hold. p6_resource_assignment_repository.py:77 already
# bounds an assignment's Units/Time period to "hour", "day", "week", "month", "year"; this is
# that set without "hour", for the reason the docstring states.
SUMMARIZE_PERIOD_INCREMENTS: tuple[str, ...] = ("day", "week", "month", "year")

# The labels ch. 14 printed page 108 prints, kept beside the storage keys so a dialog cannot
# drift from the page.
SUMMARIZE_PERIOD_LABELS: dict[str, str] = {
    "by_calendar": "By calendar",
    "wbs_interval": "WBS Level",
    "resource_interval": "Resource/Role Assignment Level",
    "by_financial_period": "By financial period",
}

SUMMARIZE_PERIOD_MODE_CALENDAR = "calendar"
SUMMARIZE_PERIOD_MODE_FINANCIAL = "financial"
SUMMARIZE_PERIOD_MODES: tuple[str, ...] = (
    SUMMARIZE_PERIOD_MODE_CALENDAR,
    SUMMARIZE_PERIOD_MODE_FINANCIAL,
)


class P6SummarizePeriodError(ValueError):
    """A refusal the preferences write path can answer with a stable code."""

    def __init__(self, code: str, *, field: str | None = None, value: object = None) -> None:
        detail = code if field is None else f"{code}:{field}"
        super().__init__(detail)
        self.code = code
        self.field = field
        self.value = value


def _flag_value(value: object, field: str) -> bool:
    """A checkbox is a boolean or nothing.

    "1"/"0" and "true" are refused rather than coerced: the same dialog's password-policy
    and F1 checkboxes are read as booleans by ``AdministrationPreferences.validate``, so a
    section that accepted strings would give one record two spelling rules.
    """

    if not isinstance(value, bool):
        raise P6SummarizePeriodError("INVALID_ADMIN_SUMMARIZE_PERIOD_FLAG", field=field, value=value)
    return value


def _interval_value(value: object, field: str) -> str:
    if not isinstance(value, str):
        raise P6SummarizePeriodError("INVALID_ADMIN_SUMMARIZE_INTERVAL", field=field, value=value)
    text = value.strip().lower()
    if text not in SUMMARIZE_PERIOD_INCREMENTS:
        raise P6SummarizePeriodError("UNSUPPORTED_ADMIN_SUMMARIZE_INTERVAL", field=field, value=value)
    return text


def _last_day_of_month(value: date) -> date:
    if value.month == 12:
        return date(value.year, 12, 31)
    return date(value.year, value.month + 1, 1) - timedelta(days=1)


@dataclass(frozen=True)
class SummarizePeriods:
    """The section's two checkboxes and two interval fields, as the tab stores them."""

    by_calendar: bool = DEFAULT_BY_CALENDAR
    wbs_interval: str = DEFAULT_SUMMARIZE_INTERVAL
    resource_interval: str = DEFAULT_SUMMARIZE_INTERVAL
    by_financial_period: bool = DEFAULT_BY_FINANCIAL_PERIOD

    @classmethod
    def defaults(cls) -> "SummarizePeriods":
        """An unset section: By calendar marked, both intervals at month, financial cleared."""

        return cls()

    @classmethod
    def merged(cls, current: "SummarizePeriods", payload: object) -> "SummarizePeriods":
        """Apply a payload over the stored section, field by field.

        A payload that omits a field leaves it alone - the rule the ID Lengths, Data Limits
        and Time Periods tabs of this same dialog already follow - and a field the section
        does not have is refused rather than dropped, so a typo cannot silently mark a box.
        """

        if payload is None:
            return current
        if not isinstance(payload, Mapping):
            raise P6SummarizePeriodError("INVALID_ADMIN_SUMMARIZE_PERIODS")
        values = current.as_dict()
        for key, raw in payload.items():
            field = str(key)
            if field in ("by_calendar", "by_financial_period"):
                values[field] = _flag_value(raw, field)
            elif field in ("wbs_interval", "resource_interval"):
                values[field] = _interval_value(raw, field)
            else:
                raise P6SummarizePeriodError("UNKNOWN_ADMIN_SUMMARIZE_PERIOD_FIELD", field=field)
        return cls(**values)

    @classmethod
    def from_payload(cls, payload: object) -> "SummarizePeriods":
        return cls.merged(cls.defaults(), payload)

    @classmethod
    def from_json(cls, raw: object) -> "SummarizePeriods":
        """Read the stored blob. A blank or damaged row means an unset section.

        Damaged values are skipped rather than raised so one bad cell cannot make the whole
        preferences record unreadable; every field that survives is still checked, and the
        write path validates the section again.
        """

        if not isinstance(raw, str) or not raw.strip():
            return cls.defaults()
        try:
            parsed = json.loads(raw)
        except ValueError:
            return cls.defaults()
        if not isinstance(parsed, Mapping):
            return cls.defaults()
        values = cls.defaults().as_dict()
        for key, raw_value in parsed.items():
            field = str(key)
            try:
                if field in ("by_calendar", "by_financial_period"):
                    values[field] = _flag_value(raw_value, field)
                elif field in ("wbs_interval", "resource_interval"):
                    values[field] = _interval_value(raw_value, field)
            except P6SummarizePeriodError:
                continue
        return cls(**values)

    def validate(self) -> None:
        _flag_value(self.by_calendar, "by_calendar")
        _flag_value(self.by_financial_period, "by_financial_period")
        _interval_value(self.wbs_interval, "wbs_interval")
        _interval_value(self.resource_interval, "resource_interval")

    def as_dict(self) -> dict[str, Any]:
        return {
            "by_calendar": self.by_calendar,
            "by_financial_period": self.by_financial_period,
            "wbs_interval": self.wbs_interval,
            "resource_interval": self.resource_interval,
        }

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), sort_keys=True)

    def modes(self) -> tuple[str, ...]:
        """Which spread kinds the next run may write, in the order the tab prints them."""

        selected: list[str] = []
        if self.by_calendar:
            selected.append(SUMMARIZE_PERIOD_MODE_CALENDAR)
        if self.by_financial_period:
            selected.append(SUMMARIZE_PERIOD_MODE_FINANCIAL)
        return tuple(selected)

    def interval_for(self, mode: str, level: str) -> str | None:
        """One field of the section, addressed the way the register names its rows.

        ``level`` is "activity" for the node-level spread - the field page 108 labels "WBS
        Level", "for storing summarized activity data" - and "resource" for the assignment
        spread, which the same page labels "Resource/Role Assignment Level".

        The two fields are read only for the calendar mode, because page 108 states them
        inside that option's own sentence ("according to the calendar intervals you specify in
        the WBS Level and Resource/Role Assignment Level fields"). For the financial mode the
        interval is the dictionary's, so this answers ``None`` rather than inventing a width.
        """

        if mode == SUMMARIZE_PERIOD_MODE_FINANCIAL:
            return None
        if mode != SUMMARIZE_PERIOD_MODE_CALENDAR:
            raise P6SummarizePeriodError("UNKNOWN_ADMIN_SUMMARIZE_MODE", field=mode)
        if level == "activity":
            return _interval_value(self.wbs_interval, "wbs_interval")
        if level == "resource":
            return _interval_value(self.resource_interval, "resource_interval")
        raise P6SummarizePeriodError("UNKNOWN_ADMIN_SUMMARIZE_LEVEL", field=level)

    def calendar_bucket_start(
        self,
        moment: date,
        *,
        interval: str | None = None,
        week_bucket_start: Callable[[date], date] | None = None,
    ) -> date:
        """The first day of the calendar bucket the section would store ``moment`` in.

        The week case defers to the General tab's starting day of week
        (``p6_general_settings.GeneralSettings.week_bucket_start``) when the caller passes
        it, because page 5 of ch. 12 makes that weekday global; without it Monday is the
        boundary CUBI already buckets on (``tracking_read_model.py:113``).
        """

        period = self.wbs_interval if interval is None else _interval_value(interval, "wbs_interval")
        if not isinstance(moment, date) or isinstance(moment, datetime):
            raise P6SummarizePeriodError("INVALID_ADMIN_SUMMARIZE_BUCKET_DATE")
        if period == "day":
            return moment
        if period == "week":
            if week_bucket_start is None:
                return moment - timedelta(days=moment.weekday())
            return week_bucket_start(moment)
        if period == "month":
            return date(moment.year, moment.month, 1)
        return date(moment.year, 1, 1)

    def calendar_bucket_key(self, moment: date, **kwargs: Any) -> str:
        """The bucket's stable identity: the ISO date its first day falls on."""

        return self.calendar_bucket_start(moment, **kwargs).isoformat()

    def calendar_bucket_end(self, moment: date, **kwargs: Any) -> date:
        """The last day of the same bucket, so a stored row states its whole range.

        ``P6ResourceSpreadBucket`` carries ``period_start`` and ``period_end`` for every
        bucket, and the summary register keeps the same pair; deriving the end here keeps the
        two stores from disagreeing about what one month means.
        """

        start = self.calendar_bucket_start(moment, **kwargs)
        period = self.wbs_interval if kwargs.get("interval") is None else kwargs["interval"]
        if period == "day":
            return start
        if period == "week":
            return start + timedelta(days=6)
        if period == "month":
            return _last_day_of_month(start)
        return date(start.year, 12, 31)

    def financial_bucket(self, moment: date, periods: Any) -> tuple[str, str, str] | None:
        """The financial period of ``periods`` that contains ``moment``.

        Page 108 says the spread must land "in financial period intervals that correspond to
        the range of financial periods defined in the Financial Periods dictionary", so the
        dictionary is the only source of a bucket - no arithmetic is invented for a date no
        period covers. ``periods`` is any iterable of rows carrying ``period_id``,
        ``start_date`` and ``end_date``: a ``P6FinancialPeriod`` instance, the repository's own
        row, or the ``{"financial_period": {…}}`` envelope ``P6FinancialPeriodAPI.list``
        publishes, because the summarize run reads the dictionary through that boundary.
        The answer is ``(period_id, start, end)`` or ``None``.
        """

        if not isinstance(moment, date) or isinstance(moment, datetime):
            raise P6SummarizePeriodError("INVALID_ADMIN_SUMMARIZE_BUCKET_DATE")
        best: tuple[str, str, str] | None = None
        for row in periods or ():
            period_id = str(_period_field(row, "period_id") or "").strip()
            start = _period_date(_period_field(row, "start_date"))
            end = _period_date(_period_field(row, "end_date"))
            if not period_id or start is None or end is None or end < start:
                continue
            if start <= moment <= end:
                # Overlapping periods are possible in a hand-built dictionary; the narrowest
                # one wins so a bucket never silently covers more days than it states.
                span = (end - start).days
                if best is None or span < _bucket_span(best):
                    best = (period_id, start.isoformat(), end.isoformat())
        return best


def _period_field(row: Any, name: str) -> Any:
    """One dictionary field, from an object, a plain row, or the read API's envelope."""

    if isinstance(row, Mapping):
        nested = row.get("financial_period")
        if isinstance(nested, Mapping) and name in nested:
            return nested[name]
        return row.get(name)
    return getattr(row, name, None)


def _bucket_span(bucket: tuple[str, str, str]) -> int:
    start = date.fromisoformat(bucket[1])
    end = date.fromisoformat(bucket[2])
    return (end - start).days


def _period_date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


@dataclass(frozen=True)
class P6SummarizePeriodsPolicy:
    """Live view of the section, so a saved interval applies to the next run."""

    read_periods: Callable[[str, str], SummarizePeriods]

    def periods(self, tenant_id: str, project_id: str) -> SummarizePeriods:
        value = self.read_periods(tenant_id, project_id)
        if not isinstance(value, SummarizePeriods):
            raise P6SummarizePeriodError("INVALID_ADMIN_SUMMARIZE_PERIODS")
        return value


def policy_from_administration_store(store: Any) -> P6SummarizePeriodsPolicy:
    """Bind the policy to the preferences row the Administration window writes."""

    return P6SummarizePeriodsPolicy(
        lambda tenant_id, project_id: store.read_preferences(
            tenant_id, project_id
        ).summarize_periods
    )


def periods_or_defaults(
    policy: P6SummarizePeriodsPolicy | None, tenant_id: str, project_id: str
) -> SummarizePeriods:
    """A surface wired without the policy keeps today's behaviour."""

    if policy is None:
        return SummarizePeriods.defaults()
    return policy.periods(tenant_id, project_id)


__all__ = [
    "DEFAULT_BY_CALENDAR",
    "DEFAULT_BY_FINANCIAL_PERIOD",
    "DEFAULT_SUMMARIZE_INTERVAL",
    "P6SummarizePeriodError",
    "P6SummarizePeriodsPolicy",
    "SUMMARIZE_PERIOD_INCREMENTS",
    "SUMMARIZE_PERIOD_LABELS",
    "SUMMARIZE_PERIOD_MODES",
    "SUMMARIZE_PERIOD_MODE_CALENDAR",
    "SUMMARIZE_PERIOD_MODE_FINANCIAL",
    "SummarizePeriods",
    "periods_or_defaults",
    "policy_from_administration_store",
]
