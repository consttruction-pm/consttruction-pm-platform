"""The Earned Value tab of the Admin Preferences dialog box.

Help documents this tab three times, and the three pages agree on one thing: the tab holds
*defaults*, so every value it stores answers a question a lower level may also answer.

* G57530-01 "Administration Guide", ch. 4 "Define default earned value settings (P6
  Professional Only)", printed page 5 of 7
  (``docs/reference/help/administration-v26/pages.txt:2050-2074``): "1. Choose Admin, Admin
  Preferences. 2. Click the Earned Value tab. 3. In the Technique for Computing Performance
  Percent Complete section, select the default completion percentage method you want to use
  for computing earned-value percent complete when calculating an activity's earned value.
  4. In the Technique for Computing ETC section, select the default method for computing
  earned value estimate-to-complete you want to use when calculating an activity's Estimate
  to Complete (ETC) value. 5. In the Earned Value Calculation section, choose how you want to
  calculate earned value. Choose to use the baseline's At Completion values and current dates,
  planned values with planned dates, or planned values with current dates when calculating
  earned value from a baseline. The current dates options use the Start/Finish dates for an
  activity or resource assignment."
* G57535-02 ch. 12 "Defining Administrative Preferences (P6 Professional Only)", the same
  procedure at printed page 7 of 49 (``engineering-v26/pages.txt:24906-24925``), which is
  where the Admin Preferences chapter carries it.
* G57535-02 ch. 14 "Earned Value tab - Admin Preferences dialog box (P6 Professional Only)",
  printed page 57 of 187 (``engineering-v26/pages.txt:30970-31012``): "The Earned Value tab
  enables you to specify default settings for calculating earned value", then the five
  techniques for performance percent complete ("Activity % Complete", "Use WBS Milestones",
  "0/100 % Complete", "50/50% Complete", "Custom% Complete"), the five techniques for
  Estimate To Complete ("ETC = remaining cost for activity", "PF = 1", "PF = 1/Cost
  Performance Index", "PF = 1/ (Cost Performance Index * Schedule Performance Index)", "PF ="
  with its own sentence "If you choose this option, type a factor in the PF field"), and the
  "When calculating earned value from a baseline use" choice. Printed page 58 of 187
  (``:31023``) states the per-project half of the Tip: "A preference setting (Project
  Details, Settings tab) controls, per project, the baseline that is used to calculate earned
  value: the project baseline or each user's defined primary baseline."

Three consequences follow from those pages and are the rules this module exists to carry.

* The tab is a *default*, so it sits under two answers that outrank it. Performance percent
  complete is the bottom of the ladder ``evm_source._effective_technique`` already walks -
  "Resolve the nearest WBS override, else the activity's own technique"
  (``scheduling/evm_source.py:552-561``) - so this module supplies the rung below the
  activity row rather than a new top rung: the technique stamped on a baseline row when the
  capture did not name one. The same page pair makes ETC a default in the caller's sense too,
  so the stored method answers a measurement that names none.
* "The current dates options use the Start/Finish dates for an activity or resource
  assignment" is the one sentence that gives the calculation choice a measurable meaning: two
  of the three modes date the spread from the activity's current window instead of the
  baseline's planned window. A row's own period quantities are not re-dated (see the rule
  below), so the mode changes the linear spread and which quantity series the spread reads.
* The Tip's per-project baseline choice is *not* stored here. CUBI already keeps it as
  project-level state, and this module neither duplicates that cell nor reads it; it states
  the boundary so the tab's row cannot be scored as though it owned it.

What the Help does not state, and this module therefore records as CUBI's own choice:

* No shipped value for any of the three sections. Printed page 57 lists what each option
  means and prints no "selected by default" sentence, unlike the summarization section on
  printed page 108. The defaults are therefore the three values CUBI already measured with
  before this module existed - Activity Percent Complete, ETC = remaining cost for activity,
  and planned values with planned dates - so an untouched tab reproduces the numbers the
  shipped read model produced on the day this file was written.
* A factor is refused when the technique does not ask for one, and the technique that asks
  for a factor is refused without one. Page 57 says "If you choose this option, type a
  factor in the PF field" as an instruction to the administrator; no page prints what the
  dialog answers when the instruction is not followed, so CUBI answers with a stable code
  rather than computing a number the administrator did not ask for.
* "Planned values" keeps a row's own period quantities when it has them. Ch. 14 says a
  resource curve or future period buckets *are* the planned series
  (printed page 18 of 61: "To spread the Estimate To Complete using a curve, mark ETC =
  Remaining Cost for Activity"), and a bucket's start and end are part of the stored fact.
  A current-dates mode therefore changes the window the linear spread is measured across and
  which quantity series is read, and never slides a stored bucket to a new date.
* "Baseline At-Completion values" reads the row's Budget At Completion rather than its period
  series. CUBI prices a baseline row as one budgeted amount (``budget_at_completion`` in
  ``scheduling/evm_source.py:1090`` is that same amount), so the mode that names At Completion
  values ignores a bucket or curve series and spreads the budget over the current window;
  that is what distinguishes it from "planned values with current dates" on a row that has a
  series.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from .administration_scope import resolve_preferences

# The five methods page 57 prints, in the order it prints them, in the storage vocabulary the
# EVM core already uses (``scheduling/evm_source.py:44-49``). The literals are repeated rather
# than imported because importing the scheduling package from the administration record would
# give the preferences row a dependency on the calculation engine; the equality with the EVM
# constants is pinned by tests/test_p6_earned_value_defaults_v26.py so the two vocabularies
# cannot drift.
EV_PERFORMANCE_TECHNIQUES: tuple[str, ...] = (
    "ACTIVITY_PERCENT_COMPLETE",
    "WBS_MILESTONE",
    "ZERO_HUNDRED",
    "FIFTY_FIFTY",
    "CUSTOM_PERCENT_COMPLETE",
)

# The five ETC methods, again in page order, in ``scheduling/earned_value.py:39-43``'s
# vocabulary so a stored value reaches ``calculate_earned_value`` untranslated.
EV_ETC_TECHNIQUES: tuple[str, ...] = (
    "REMAINING_COST",
    "PF_ONE",
    "PF_CPI",
    "PF_CPI_SPI",
    "USER_PF",
)

# The three answers to "When calculating earned value from a baseline use".
EV_CALC_BASELINE_AT_COMPLETION_CURRENT = "BASELINE_AT_COMPLETION_CURRENT_DATES"
EV_CALC_PLANNED_PLANNED_DATES = "PLANNED_VALUES_PLANNED_DATES"
EV_CALC_PLANNED_CURRENT_DATES = "PLANNED_VALUES_CURRENT_DATES"
EV_CALCULATION_MODES: tuple[str, ...] = (
    EV_CALC_BASELINE_AT_COMPLETION_CURRENT,
    EV_CALC_PLANNED_PLANNED_DATES,
    EV_CALC_PLANNED_CURRENT_DATES,
)

# The shipped section: the three values CUBI measured with before this tab existed, so an
# unset tab cannot change a number. See the docstring.
DEFAULT_EV_PERFORMANCE_TECHNIQUE = "ACTIVITY_PERCENT_COMPLETE"
DEFAULT_EV_ETC_TECHNIQUE = "REMAINING_COST"
DEFAULT_EV_CALCULATION_MODE = EV_CALC_PLANNED_PLANNED_DATES

# The labels ch. 14 printed page 57 prints, kept beside the storage keys so the dialog cannot
# drift from the page. The three section headings are the guide's own wording.
EV_TAB_LABELS: dict[str, str] = {
    "performance_technique": "Technique for computing performance percent complete",
    "etc_technique": "Technique for computing Estimate To Complete (ETC)",
    "calculation_mode": "When calculating earned value from a baseline use",
    "performance_factor": "PF",
}

EV_PERFORMANCE_TECHNIQUE_LABELS: dict[str, str] = {
    "ACTIVITY_PERCENT_COMPLETE": "Activity % Complete",
    "WBS_MILESTONE": "Use WBS Milestones",
    "ZERO_HUNDRED": "0/100 % Complete",
    "FIFTY_FIFTY": "50/50% Complete",
    "CUSTOM_PERCENT_COMPLETE": "Custom% Complete",
}

EV_ETC_TECHNIQUE_LABELS: dict[str, str] = {
    "REMAINING_COST": "ETC = remaining cost for activity",
    "PF_ONE": "ETC = PF * (Budget at Completion – Earned Value Cost), where PF = 1",
    "PF_CPI": "PF = 1/Cost Performance Index",
    "PF_CPI_SPI": "PF = 1/ (Cost Performance Index * Schedule Performance Index)",
    "USER_PF": "PF =",
}

EV_CALCULATION_MODE_LABELS: dict[str, str] = {
    # The page writes the three answers inside one sentence, so the label is that
    # sentence's own phrase with only its first letter raised; the corpus leg of
    # tests/test_p6_earned_value_defaults_v26.py asserts the phrase it came from.
    EV_CALC_BASELINE_AT_COMPLETION_CURRENT: (
        "The baseline's At Completion values and current dates"
    ),
    EV_CALC_PLANNED_PLANNED_DATES: "Budgeted or planned values with planned dates",
    EV_CALC_PLANNED_CURRENT_DATES: "Budgeted or planned values with current dates",
}

class P6EarnedValueDefaultsError(ValueError):
    """A refusal the preferences write path can answer with a stable code."""

    def __init__(
        self, code: str, *, field: str | None = None, value: object = None
    ) -> None:
        detail = code if field is None else f"{code}:{field}"
        super().__init__(detail)
        self.code = code
        self.field = field
        self.value = value


def _technique_value(value: object, field: str, allowed: tuple[str, ...]) -> str:
    """Accept a technique in either the storage spelling or the dialog's own case.

    The tab is filled from a list of printed labels, and the guide capitalises each one
    differently ("0/100 % Complete", "Custom% Complete"). The stored key is always the EVM
    constant so the calculation engine reads the same string it accepts from an explicit
    caller; anything outside the printed list is refused rather than guessed at.
    """

    if not isinstance(value, str):
        raise P6EarnedValueDefaultsError(
            "INVALID_ADMIN_EARNED_VALUE_TECHNIQUE", field=field, value=value
        )
    text = value.strip()
    if not text:
        raise P6EarnedValueDefaultsError(
            "INVALID_ADMIN_EARNED_VALUE_TECHNIQUE", field=field, value=value
        )
    upper = text.upper()
    if upper in allowed:
        return upper
    raise P6EarnedValueDefaultsError(
        "UNSUPPORTED_ADMIN_EARNED_VALUE_TECHNIQUE", field=field, value=value
    )


def _mode_value(value: object) -> str:
    if not isinstance(value, str):
        raise P6EarnedValueDefaultsError(
            "INVALID_ADMIN_EARNED_VALUE_MODE", field="calculation_mode", value=value
        )
    text = value.strip().upper()
    if text in EV_CALCULATION_MODES:
        return text
    raise P6EarnedValueDefaultsError(
        "UNSUPPORTED_ADMIN_EARNED_VALUE_MODE", field="calculation_mode", value=value
    )


def _factor_value(value: object) -> Decimal | None:
    """The PF field: a positive decimal, or nothing at all.

    A blank is a cleared field, which is the state "no factor typed" rather than zero, so it
    reads back as ``None``. A number is kept at the precision it was typed with: the EVM core
    divides by a performance factor, and rounding it here would move a stored estimate.
    """

    if value is None:
        return None
    if isinstance(value, bool):
        raise P6EarnedValueDefaultsError(
            "INVALID_ADMIN_EARNED_VALUE_FACTOR", field="performance_factor", value=value
        )
    if isinstance(value, Decimal):
        text = str(value)
    elif isinstance(value, (int, float)):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
    else:
        raise P6EarnedValueDefaultsError(
            "INVALID_ADMIN_EARNED_VALUE_FACTOR", field="performance_factor", value=value
        )
    try:
        parsed = Decimal(text)
    except InvalidOperation:
        raise P6EarnedValueDefaultsError(
            "INVALID_ADMIN_EARNED_VALUE_FACTOR", field="performance_factor", value=value
        ) from None
    if not parsed.is_finite():
        raise P6EarnedValueDefaultsError(
            "INVALID_ADMIN_EARNED_VALUE_FACTOR", field="performance_factor", value=value
        )
    if parsed <= 0:
        # ``scheduling/earned_value.py`` refuses a non-positive factor the same way
        # (EARNED_VALUE_PERFORMANCE_FACTOR_INVALID), so the tab cannot store a value the
        # measurement would reject later.
        raise P6EarnedValueDefaultsError(
            "INVALID_ADMIN_EARNED_VALUE_FACTOR", field="performance_factor", value=value
        )
    return parsed


@dataclass(frozen=True)
class EarnedValueDefaults:
    """The tab's three sections as the administrator left them."""

    performance_technique: str = DEFAULT_EV_PERFORMANCE_TECHNIQUE
    etc_technique: str = DEFAULT_EV_ETC_TECHNIQUE
    performance_factor: Decimal | None = None
    calculation_mode: str = DEFAULT_EV_CALCULATION_MODE

    @classmethod
    def defaults(cls) -> "EarnedValueDefaults":
        """An unset tab, which measures exactly as CUBI measured before this section existed."""

        return cls()

    @classmethod
    def merged(
        cls, current: "EarnedValueDefaults", payload: object
    ) -> "EarnedValueDefaults":
        """Apply a payload over the stored tab, field by field.

        Omitting a field leaves it alone, the rule the ID Lengths, Data Limits, Time Periods
        and summarization sections of this same dialog already follow, and a field the tab
        does not have is refused rather than dropped, so a typo cannot silently switch a
        technique.
        """

        if payload is None:
            return current
        if not isinstance(payload, Mapping):
            raise P6EarnedValueDefaultsError("INVALID_ADMIN_EARNED_VALUE_SETTINGS")
        values: dict[str, Any] = {
            "performance_technique": current.performance_technique,
            "etc_technique": current.etc_technique,
            "performance_factor": current.performance_factor,
            "calculation_mode": current.calculation_mode,
        }
        for key, raw in payload.items():
            field = str(key)
            if field == "performance_technique":
                values[field] = _technique_value(
                    raw, field, EV_PERFORMANCE_TECHNIQUES
                )
            elif field == "etc_technique":
                values[field] = _technique_value(raw, field, EV_ETC_TECHNIQUES)
            elif field == "calculation_mode":
                values[field] = _mode_value(raw)
            elif field == "performance_factor":
                values[field] = _factor_value(raw)
            else:
                raise P6EarnedValueDefaultsError(
                    "UNKNOWN_ADMIN_EARNED_VALUE_FIELD", field=field
                )
        merged = cls(**values)
        merged.validate()
        return merged

    @classmethod
    def from_payload(cls, payload: object) -> "EarnedValueDefaults":
        return cls.merged(cls.defaults(), payload)

    @classmethod
    def from_json(cls, raw: object) -> "EarnedValueDefaults":
        """Read the stored blob. A blank or damaged cell means an unset tab.

        Damaged fields are skipped rather than raised so one bad cell cannot make the whole
        preferences record unreadable; every field that survives is still checked, and the
        write path validates the section again. A cell that stores a factor with a technique
        that does not use one keeps the technique and drops the factor, which is the same
        reading ``merged`` reaches from the front.
        """

        if not isinstance(raw, str) or not raw.strip():
            return cls.defaults()
        try:
            parsed = json.loads(raw)
        except ValueError:
            return cls.defaults()
        if not isinstance(parsed, Mapping):
            return cls.defaults()
        values: dict[str, Any] = {
            "performance_technique": DEFAULT_EV_PERFORMANCE_TECHNIQUE,
            "etc_technique": DEFAULT_EV_ETC_TECHNIQUE,
            "performance_factor": None,
            "calculation_mode": DEFAULT_EV_CALCULATION_MODE,
        }
        for key, raw_value in parsed.items():
            field = str(key)
            try:
                if field == "performance_technique":
                    values[field] = _technique_value(
                        raw_value, field, EV_PERFORMANCE_TECHNIQUES
                    )
                elif field == "etc_technique":
                    values[field] = _technique_value(raw_value, field, EV_ETC_TECHNIQUES)
                elif field == "calculation_mode":
                    values[field] = _mode_value(raw_value)
                elif field == "performance_factor":
                    values[field] = _factor_value(raw_value)
            except P6EarnedValueDefaultsError:
                continue
        stored = cls(**values)
        if stored.performance_factor is not None and stored.etc_technique != "USER_PF":
            stored = cls(
                performance_technique=stored.performance_technique,
                etc_technique=stored.etc_technique,
                performance_factor=None,
                calculation_mode=stored.calculation_mode,
            )
        return stored

    def validate(self) -> None:
        _technique_value(
            self.performance_technique, "performance_technique", EV_PERFORMANCE_TECHNIQUES
        )
        _technique_value(self.etc_technique, "etc_technique", EV_ETC_TECHNIQUES)
        _mode_value(self.calculation_mode)
        if self.etc_technique == "USER_PF":
            if self.performance_factor is None:
                # Page 57: "If you choose this option, type a factor in the PF field."
                raise P6EarnedValueDefaultsError(
                    "ADMIN_EV_PERFORMANCE_FACTOR_REQUIRED",
                    field="performance_factor",
                    value=self.performance_factor,
                )
            _factor_value(self.performance_factor)
        elif self.performance_factor is not None:
            raise P6EarnedValueDefaultsError(
                "ADMIN_EV_PERFORMANCE_FACTOR_UNUSED",
                field="performance_factor",
                value=self.performance_factor,
            )

    def as_dict(self) -> dict[str, Any]:
        return {
            "performance_technique": self.performance_technique,
            "etc_technique": self.etc_technique,
            "performance_factor": (
                None if self.performance_factor is None else str(self.performance_factor)
            ),
            "calculation_mode": self.calculation_mode,
        }

    def to_json(self) -> str:
        return json.dumps(self.as_dict(), sort_keys=True)

    def labels(self) -> dict[str, str]:
        """The three printed labels the tab currently carries, for the dialog's own summary."""

        return {
            "performance_technique": EV_PERFORMANCE_TECHNIQUE_LABELS[
                self.performance_technique
            ],
            "etc_technique": EV_ETC_TECHNIQUE_LABELS[self.etc_technique],
            "calculation_mode": EV_CALCULATION_MODE_LABELS[self.calculation_mode],
        }

    def uses_current_dates(self) -> bool:
        """Whether the stored mode dates a spread from the activity's own window.

        Guide printed page 5: "The current dates options use the Start/Finish dates for an
        activity or resource assignment." Two of the three modes do; the planned-planned mode
        keeps the baseline window CUBI already measures on.
        """

        return self.calculation_mode != EV_CALC_PLANNED_PLANNED_DATES

    def reads_at_completion(self) -> bool:
        """Whether the stored mode spreads the row's budget instead of its planned series."""

        return self.calculation_mode == EV_CALC_BASELINE_AT_COMPLETION_CURRENT


@dataclass(frozen=True)
class P6EarnedValueDefaultsPolicy:
    """Live view of the tab, so a saved default reaches the next measurement."""

    read_defaults: Any

    def defaults(self, tenant_id: str, project_id: str) -> EarnedValueDefaults:
        value = self.read_defaults(tenant_id, project_id)
        if not isinstance(value, EarnedValueDefaults):
            raise P6EarnedValueDefaultsError("INVALID_ADMIN_EARNED_VALUE_SETTINGS")
        return value


def policy_from_administration_store(store: Any) -> P6EarnedValueDefaultsPolicy:
    """Bind the policy to the preferences row the Administration window writes.

    Read through ``resolve_preferences`` so the tab follows the tenant's application-wide row when the
    project never saved one, which is the tier ch. 12 printed p. 3 of 49 describes.
    """

    return P6EarnedValueDefaultsPolicy(
        lambda tenant_id, project_id: resolve_preferences(
            store, tenant_id, project_id
        )[0].earned_value
    )


def stored_defaults(
    policy: P6EarnedValueDefaultsPolicy | None, tenant_id: str, project_id: str
) -> EarnedValueDefaults:
    """A surface wired without the policy keeps today's behaviour."""

    if policy is None:
        return EarnedValueDefaults.defaults()
    return policy.defaults(tenant_id, project_id)


__all__ = [
    "DEFAULT_EV_CALCULATION_MODE",
    "DEFAULT_EV_ETC_TECHNIQUE",
    "DEFAULT_EV_PERFORMANCE_TECHNIQUE",
    "EV_CALCULATION_MODES",
    "EV_CALCULATION_MODE_LABELS",
    "EV_CALC_BASELINE_AT_COMPLETION_CURRENT",
    "EV_CALC_PLANNED_CURRENT_DATES",
    "EV_CALC_PLANNED_PLANNED_DATES",
    "EV_ETC_TECHNIQUES",
    "EV_ETC_TECHNIQUE_LABELS",
    "EV_PERFORMANCE_TECHNIQUES",
    "EV_PERFORMANCE_TECHNIQUE_LABELS",
    "EV_TAB_LABELS",
    "EarnedValueDefaults",
    "P6EarnedValueDefaultsError",
    "P6EarnedValueDefaultsPolicy",
    "policy_from_administration_store",
    "stored_defaults",
]
