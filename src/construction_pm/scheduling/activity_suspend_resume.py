from __future__ import annotations

"""Canonical P6 suspend/resume date semantics (Oracle Primavera P6 Professional Help v26).

Two Help pages state the entry rules, and this module is the only place they are written down:

* Activity field dictionary, printed p.4 of 68 — "The activity must have an actual start date before
  you can enter a suspend date. … You can only enter a suspend date on Task Dependent and Resource
  Dependent activities. When you enter a suspend date, the activity is suspended at the beginning of the
  specified day." and "When you enter a resume date, the activity is resumed at the beginning of the
  specified day."
* *Suspend or resume an activity's progress*, printed p.16 of 61 — the same preconditions as the
  procedure's Note.

``validate_activity_suspend_resume`` keeps its historical prose messages so existing callers and tests
are unaffected; ``suspend_resume_violation`` is the code-shaped entry point the persistence and HTTP
layers use, and ``normalise_suspend_resume_day`` is Help's "beginning of the specified day".
"""

from datetime import date, datetime

# Stable, client-safe codes. The prose messages stay what they were so an existing caller that matched
# on them keeps working; these are the codes an HTTP response is allowed to carry.
#
# The six strings below are the vocabulary the deployed API already serves: the five ordering codes are
# the ones PR #2415 released through ``_SUSPEND_RESUME_CODES`` in the repository, and
# ``SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT`` is the one its route raises for a disallowed
# activity type. This module does not invent a second vocabulary; it takes the released one and is the
# single place the rules are computed, so the persistence path, the route path and the client all read
# the same code for the same broken rule.
#
# Help states the type rule, the actual-start precondition and the beginning-of-day placement in the
# two pages quoted above. ``RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH`` is not a Help sentence: it is an
# integrity guard this project derives from a recorded finish date, and the ledger records it as
# derived rather than as documented behaviour.
RESUME_DATE_WITHOUT_SUSPEND_DATE = "RESUME_DATE_WITHOUT_SUSPEND_DATE"
SUSPEND_DATE_REQUIRES_ACTUAL_START = "SUSPEND_DATE_REQUIRES_ACTUAL_START"
SUSPEND_DATE_NOT_AFTER_ACTUAL_START = "SUSPEND_DATE_NOT_AFTER_ACTUAL_START"
RESUME_DATE_NOT_AFTER_SUSPEND_DATE = "RESUME_DATE_NOT_AFTER_SUSPEND_DATE"
RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH = "RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH"
SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT = "SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT"

_MESSAGE_BY_CODE: dict[str, str] = {
    RESUME_DATE_WITHOUT_SUSPEND_DATE: "resume_date requires suspend_date",
    SUSPEND_DATE_REQUIRES_ACTUAL_START: "suspend_date requires actual_start",
    SUSPEND_DATE_NOT_AFTER_ACTUAL_START: "suspend_date must be later than actual_start",
    RESUME_DATE_NOT_AFTER_SUSPEND_DATE: "resume_date must be later than suspend_date",
    RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH: "resume_date must be earlier than actual_finish",
    SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT: (
        "suspend/resume dates require a Task Dependent or Resource Dependent activity"
    ),
}

# Help's own words for the two allowed activity types. Compared on the P6 value string, never on an
# imported enum, because the scheduling model imports this module and must not be imported by it.
SUSPEND_RESUME_ACTIVITY_TYPES: frozenset[str] = frozenset(
    {"Task Dependent", "Resource Dependent"}
)


class ActivitySuspendResumeError(ValueError):
    """Raised when P6 suspend/resume date semantics are invalid."""


def _day(value: date | datetime | None) -> date | None:
    """Compare suspend/resume rules on whole days, which is what Help counts in."""
    if value is None:
        return None
    return value.date() if isinstance(value, datetime) else value


def normalise_suspend_resume_day(value: date | datetime | None) -> date | None:
    """Help: the activity is suspended/resumed at the beginning of the specified day.

    A caller may send a timestamp; the rule makes the day, not the clock time, authoritative, so the
    stored value is the day at its start. ``date`` values pass through unchanged.
    """
    return _day(value)


def suspend_resume_violation(
    *,
    actual_start: date | datetime | None,
    actual_finish: date | datetime | None,
    suspend_date: date | datetime | None,
    resume_date: date | datetime | None,
    activity_type: object | None = None,
) -> str | None:
    """Return the stable code of the first Help rule the dates break, or ``None`` when they hold.

    ``activity_type`` is optional so a caller that has not typed the activity yet (a historical
    record, or a unit that only checks ordering) keeps the previous behaviour; when it is present the
    Task Dependent / Resource Dependent rule is checked first, because that is the window Help's
    dictionary names before the dates are even comparable.
    """

    if activity_type is not None:
        typed = getattr(activity_type, "value", activity_type)
        if not isinstance(typed, str) or typed not in SUSPEND_RESUME_ACTIVITY_TYPES:
            return SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT
    if suspend_date is None and resume_date is not None:
        return RESUME_DATE_WITHOUT_SUSPEND_DATE
    if suspend_date is not None:
        if actual_start is None:
            return SUSPEND_DATE_REQUIRES_ACTUAL_START
        if _day(suspend_date) <= _day(actual_start):
            return SUSPEND_DATE_NOT_AFTER_ACTUAL_START
    if resume_date is not None:
        if _day(resume_date) <= _day(suspend_date):
            return RESUME_DATE_NOT_AFTER_SUSPEND_DATE
        if actual_finish is not None and _day(resume_date) >= _day(actual_finish):
            return RESUME_DATE_NOT_BEFORE_ACTUAL_FINISH
    return None


def validate_activity_suspend_resume(*, actual_start: datetime | None, actual_finish: datetime | None, suspend_date: datetime | None, resume_date: datetime | None) -> None:
    """Validate P6 suspend/resume ordering without adding a second CPM model."""
    code = suspend_resume_violation(
        actual_start=actual_start,
        actual_finish=actual_finish,
        suspend_date=suspend_date,
        resume_date=resume_date,
    )
    if code is not None:
        raise ActivitySuspendResumeError(_MESSAGE_BY_CODE[code])
