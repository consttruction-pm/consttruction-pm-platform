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
# Help states the type rule, the actual-start precondition and the beginning-of-day placement in the
# two pages quoted above. ``SUSPEND_RESUME_NOT_BEFORE_ACTUAL_FINISH`` is not a Help sentence: it is an
# integrity guard this project derives from a recorded finish date, and the ledger records it as
# derived rather than as documented behaviour.
SUSPEND_RESUME_RESUME_WITHOUT_SUSPEND = "SUSPEND_RESUME_RESUME_WITHOUT_SUSPEND"
SUSPEND_RESUME_ACTUAL_START_REQUIRED = "SUSPEND_RESUME_ACTUAL_START_REQUIRED"
SUSPEND_RESUME_NOT_AFTER_ACTUAL_START = "SUSPEND_RESUME_NOT_AFTER_ACTUAL_START"
SUSPEND_RESUME_NOT_AFTER_SUSPEND = "SUSPEND_RESUME_NOT_AFTER_SUSPEND"
SUSPEND_RESUME_NOT_BEFORE_ACTUAL_FINISH = "SUSPEND_RESUME_NOT_BEFORE_ACTUAL_FINISH"
SUSPEND_RESUME_ACTIVITY_TYPE_NOT_ALLOWED = "SUSPEND_RESUME_ACTIVITY_TYPE_NOT_ALLOWED"

_MESSAGE_BY_CODE: dict[str, str] = {
    SUSPEND_RESUME_RESUME_WITHOUT_SUSPEND: "resume_date requires suspend_date",
    SUSPEND_RESUME_ACTUAL_START_REQUIRED: "suspend_date requires actual_start",
    SUSPEND_RESUME_NOT_AFTER_ACTUAL_START: "suspend_date must be later than actual_start",
    SUSPEND_RESUME_NOT_AFTER_SUSPEND: "resume_date must be later than suspend_date",
    SUSPEND_RESUME_NOT_BEFORE_ACTUAL_FINISH: "resume_date must be earlier than actual_finish",
    SUSPEND_RESUME_ACTIVITY_TYPE_NOT_ALLOWED: (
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
            return SUSPEND_RESUME_ACTIVITY_TYPE_NOT_ALLOWED
    if suspend_date is None and resume_date is not None:
        return SUSPEND_RESUME_RESUME_WITHOUT_SUSPEND
    if suspend_date is not None:
        if actual_start is None:
            return SUSPEND_RESUME_ACTUAL_START_REQUIRED
        if _day(suspend_date) <= _day(actual_start):
            return SUSPEND_RESUME_NOT_AFTER_ACTUAL_START
    if resume_date is not None:
        if _day(resume_date) <= _day(suspend_date):
            return SUSPEND_RESUME_NOT_AFTER_SUSPEND
        if actual_finish is not None and _day(resume_date) >= _day(actual_finish):
            return SUSPEND_RESUME_NOT_BEFORE_ACTUAL_FINISH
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
