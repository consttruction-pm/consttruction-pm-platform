"""Top-Down Estimation (TOOLS-006): the rules behind Tools > Top Down Estimation.

Pure arithmetic for a top-down estimate: no repository, no clock, no HTTP.

Help G57535-02 Ch.11 "Performing Top-down Estimation (P6 Professional Only)" and the
Ch.14 dialog references give every rule this module needs. The sentences, in the order
they bind here:

* "Top-Down Estimation enables you to apply labor, nonlabor, and/or material resource
  units to activities in a top-down manner using assigned weights. To perform top-down
  estimations, you must first assign estimation weights to WBS elements and activities."
  (Ch.11, printed "Page 27 of 31") — weights are a precondition, not an option, so a
  scope whose weights were never entered is refused by name instead of being averaged.
* "You can limit the scope of your estimate according to WBS element and resource."
  (same page) — two scope fields, both browsed from the dialog.
* "If you apply an estimate, remaining labor/nonlabor units are updated for activities
  that are not started or are in progress and activity resource assignments within the
  estimation scope. Completed activities, that is activities with remaining units equal
  to zero, are not affected by top-down estimation. Top-down estimations do not affect
  project expenses." (same page) — the write moves remaining units on assignments only,
  never a cost column, and two exclusions apply: the activity's status and the
  zero-remaining rule.
* "You should first determine the total number of labor or nonlabor resource units to
  apply. You can determine this number using prior experience on similar projects. You
  can also use the Function Point option … You must select material resources
  individually because their units of measure may differ." (same page, and repeated at
  the top of the prior-experience steps on printed "Page 28 of 31") — for a material
  estimate the resource field stops being optional.
* "For example, if the estimated units are 400.00h and you apply an adjustment of 50%,
  P6 Professional will add 200.00h (50% of 400) to the estimated units. The Adjusted
  Units field will display 600.00h." (printed "Page 28 of 31", restated on "Page 29 of
  31") — the worked example is the arithmetic: ``adjusted = units * (1 + percent/100)``.
* "P6 Professional distributes the total units to the selected activities, using the
  estimated weights assigned to the project's WBS elements and activities. P6
  Professional uses these weights to calculate the proportion of resource units that
  each WBS element and activity should receive in relation to other WBS elements."
  (printed "Page 29 of 31") — a two-level proportional split: element shares first,
  then activity shares inside each element.
* "P6 Professional also maintains a history of saved top-down estimations." / "In the
  Estimation History dialog box, select the estimate you want to apply, then click
  Apply." (printed "Page 29 of 31") — saved estimates are durable records that can be
  re-applied, which is why :mod:`construction_pm.top_down_estimation_persistence`
  exists.
* "To apply top-down estimations to a project, you must have the 'Add/Edit Activities
  Except Relationships' privilege, which is set in the Security Profiles dialog box."
  (printed "Page 29 of 31") — enforced in
  :mod:`construction_pm.privilege_gates` on the two POSTs.

The Ch.14 references fill in the fields the steps name:

* "Internal Logical File (ILF) - Low/Average/High Complexity … External Interface File
  (EIF) … External Input (EI) … External Output (EO) … External Inquiry (EQ)" with
  "Clear: Clears all displayed values." (printed "Page 69 of 187") — the five element
  types and three complexity columns of the UFP calculation.
* "System Characteristic table: Lists the 14 General System Characteristics (GSC) …
  Value 0-5 … 0 indicates no influence. 5 indicates a strong influence." and "Total
  Degree of Influence (TDI): This field displays the sum of the degree of influence (DI)
  values" (printed "Page 70 of 187") — fourteen characteristics, each scored 0-5, TDI is
  their sum.
* "The Final FP Count is the product of the Unadjusted Function Point Count (UFP) and
  the Value Adjustment Factor (VAF), where VAF = 0.65 + (0.01 * Total Degree of
  Influence (TDI))." and "Estimated Units is the product of the Final Adjusted Function
  Point Count and the Average Productivity value." (printed "Page 70 of 187") — both
  formulas verbatim, including the fact that the productive value is a *multiplier*.
* "Units: The remaining number of units required to complete the WBS element, prior to
  estimation. Adjustment: The adjustment percent … Adjusted Units … Details: If the
  Function Point method was used to calculate the estimate, this section displays the
  unadjusted function point (UFP) count, final adjusted function point count, adjustment
  factor (TDI), and average productivity values used for the selected estimate. This
  section is blank for estimates that use the Prior Experience method." (printed "Page 54
  of 187") and "Estimate Name … Method … WBS … Resource … Total Activities … Date"
  (printed "Page 73 of 187") and "Assumptions & Notes: Displays assumptions and other
  comments recorded for the selected estimate." (printed "Page 23 of 187") — exactly the
  columns a history record has to carry, which is :func:`EstimateRecord.as_row`.
* "WBS: The name of the WBS element on which to perform the estimate. To estimate the
  entire project, select the root WBS element. Total Activities: The number of activities
  included under the specified WBS element. Resource: … Current Units: The current number
  of units assigned to the specified resource. … Apply adjustment … Adjusted Units …
  Save As … History … Apply" (printed "Page 177 of 187") — the dialog's own field list,
  which :mod:`construction_pm.http.top_down_estimation_routes` answers.

Deviations from the reference product, stated rather than hidden:

* Help names the five function-point element types and their three complexity columns but
  prints no weighting numbers, and it names "the 14 General System Characteristics"
  without listing them. ``FUNCTION_POINT_WEIGHTS`` carries the published function-point
  counting weights (Albrecht/Applied Data Research, the table the method is defined by)
  and ``SYSTEM_CHARACTERISTICS`` the canonical fourteen names; both are reported by the
  catalogue route under ``weights_basis`` / ``characteristics_basis`` so an operator can
  see where the numbers came from, and the parity register keeps the row as WIRED_WRITE
  rather than VERIFIED until Oracle's table is confirmed.
* Ch.14's parenthetical "(Adjusted Units = Units * Adjustment %)" contradicts Ch.11's own
  worked example (400.00h at 50% adjusting to 600.00h, not 200.00h). CUBI follows the
  worked example, which is the only arithmetic in the corpus that produces a number the
  Help text then reuses, and the contradiction is recorded in the acceptance matrix.
* The reference product splits an activity's units across its qualifying assignments by a
  rule the corpus does not print. CUBI splits them in proportion to each assignment's
  current remaining units and says so per row (``assignment_split_basis``); an activity
  whose qualifying assignments all read zero remaining units splits equally, also stated.
* A level with exactly one member needs no relative weight, so a single WBS element or a
  single activity in scope takes the whole share even when its weight cell is empty.
  Everywhere a level has more than one member, a missing weight is refused by name.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Mapping, Sequence

P6_TOP_DOWN_ESTIMATION_CONTRACT = "p6-top-down-estimation.v1"

# Help's two resource-unit choices plus the material case, which Ch.11 handles by naming
# a material resource in the same Resource field ("… or select a material resource in the
# Resource field", printed "Page 28 of 31").
RESOURCE_CLASS_LABOR = "labor"
RESOURCE_CLASS_NONLABOR = "nonlabor"
RESOURCE_CLASS_MATERIAL = "material"
RESOURCE_CLASSES: tuple[str, ...] = (
    RESOURCE_CLASS_LABOR,
    RESOURCE_CLASS_NONLABOR,
    RESOURCE_CLASS_MATERIAL,
)

METHOD_PRIOR_EXPERIENCE = "prior_experience"
METHOD_FUNCTION_POINT = "function_point"
ESTIMATION_METHODS: tuple[str, ...] = (METHOD_PRIOR_EXPERIENCE, METHOD_FUNCTION_POINT)

# Labels for the dialog, from Ch.14's own words (printed "Page 176 of 187": "Estimate
# Labor", "Estimate Nonlabor") and Help's "Material" resource class.
RESOURCE_CLASS_LABELS: dict[str, tuple[str, str]] = {
    RESOURCE_CLASS_LABOR: ("Estimate Labor", "تخمین سربار نیروی انسانی"),
    RESOURCE_CLASS_NONLABOR: ("Estimate Nonlabor", "تخمین منابع غیرنیروی انسانی"),
    RESOURCE_CLASS_MATERIAL: ("Material Resource", "منبع مصالحه‌ای"),
}
METHOD_LABELS: dict[str, tuple[str, str]] = {
    METHOD_PRIOR_EXPERIENCE: ("Prior Experience", "سابقه/تجربه پیشین"),
    METHOD_FUNCTION_POINT: ("Function Point", "نقطه عملکرد"),
}

# Ch.14, printed "Page 69 of 187": the five element types, each with a Low/Average/High
# column. The weights are the published function-point counting weights; Help prints the
# types and columns but no numbers, so the catalogue states ``weights_basis``.
FUNCTION_POINT_ELEMENT_TYPES: tuple[str, ...] = ("ILF", "EIF", "EI", "EO", "EQ")
FUNCTION_POINT_ELEMENT_LABELS: dict[str, str] = {
    "ILF": "Internal Logical File (ILF)",
    "EIF": "External Interface File (EIF)",
    "EI": "External Input (EI)",
    "EO": "External Output (EO)",
    "EQ": "External Inquiry (EQ)",
}
COMPLEXITY_LEVELS: tuple[str, ...] = ("low", "average", "high")
FUNCTION_POINT_WEIGHTS: dict[str, dict[str, Decimal]] = {
    "ILF": {"low": Decimal(7), "average": Decimal(10), "high": Decimal(15)},
    "EIF": {"low": Decimal(5), "average": Decimal(7), "high": Decimal(10)},
    "EI": {"low": Decimal(3), "average": Decimal(4), "high": Decimal(6)},
    "EO": {"low": Decimal(4), "average": Decimal(7), "high": Decimal(15)},
    "EQ": {"low": Decimal(3), "average": Decimal(4), "high": Decimal(6)},
}
FUNCTION_POINT_WEIGHTS_BASIS = (
    "Help v26 prints the five element types and the Low/Average/High columns "
    "(printed \"Page 69 of 187\") but no weights; CUBI uses the published function-point "
    "counting weights (Albrecht, as published by the Applied Data Research table) so the "
    "UFP total is computable, and says so here instead of leaving the numbers unexplained."
)

# Ch.14, printed "Page 70 of 187": "the 14 General System Characteristics (GSC)" scored
# "Value 0-5 … 0 indicates no influence. 5 indicates a strong influence". The canonical
# fourteen names again are not printed in the corpus, hence ``characteristics_basis``.
SYSTEM_CHARACTERISTICS: tuple[str, ...] = (
    "Data communications",
    "Distributed data processing",
    "Performance",
    "Heavy load configuration",
    "Transaction rate",
    "Expected volume of data",
    "Online data entry",
    "End-user efficiency",
    "Online update",
    "Complex processing",
    "Installation ease",
    "Operational ease",
    "Multiple sites",
    "Ease of maintenance",
)
SYSTEM_CHARACTERISTICS_BASIS = (
    "Help v26 states the count (\"the 14 General System Characteristics (GSC) used in "
    "function point counting\", printed \"Page 70 of 187\") and the 0-5 scale, but not the "
    "fourteen names; CUBI lists the canonical general system characteristics and the "
    "catalogue reports that basis."
)
# "To determine the appropriate value selection, click each value to view its description
# in the Value Description section." Help prints the two ends of the scale, so the ladder
# in between is stated as CUBI's reading of that sentence rather than invented text.
CHARACTERISTIC_VALUE_DESCRIPTIONS: dict[int, str] = {
    0: "No influence.",
    1: "Slight influence.",
    2: "Moderate influence.",
    3: "Average influence.",
    4: "Considerable influence.",
    5: "Strong influence.",
}

ZERO = Decimal(0)
_ONE = Decimal(1)
_HUNDRED = Decimal(100)
# Help's own examples carry two decimals ("400.00h", "600.00h"), and the distribution has
# to land on whole numbers of that quantum so the shares add back to the total exactly.
UNIT_QUANTUM = Decimal("0.01")


class TopDownEstimationError(ValueError):
    """A refusal this capability states, with the rows or fields that caused it."""

    def __init__(self, code: str, detail: Mapping[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail: dict[str, Any] = dict(detail or {})

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, **self.detail}


def _decimal(field: str, value: Any, *, minimum: Decimal | None = None) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise TopDownEstimationError(f"INVALID_{field}")
    if isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, Decimal):
        result = value
    elif isinstance(value, str):
        try:
            result = Decimal(value.strip())
        except Exception as exc:  # noqa: BLE001 - a non-numeric field is a bad request
            raise TopDownEstimationError(f"INVALID_{field}") from exc
    else:
        raise TopDownEstimationError(f"INVALID_{field}")
    if not result.is_finite():
        raise TopDownEstimationError(f"INVALID_{field}")
    if minimum is not None and result < minimum:
        raise TopDownEstimationError(f"INVALID_{field}")
    return result


def _count(field: str, value: Any) -> int:
    if isinstance(value, bool) or value is None:
        raise TopDownEstimationError(f"INVALID_{field}")
    if isinstance(value, str):
        text = value.strip()
        if not text or any(mark in text for mark in (".", "e", "E")):
            raise TopDownEstimationError(f"INVALID_{field}")
        value = int(text)
    if not isinstance(value, int) or value < 0:
        raise TopDownEstimationError(f"INVALID_{field}")
    return value


def quantize_units(value: Decimal) -> Decimal:
    """Two-decimal units, the precision every Help example is written in."""

    return value.quantize(UNIT_QUANTUM, rounding=ROUND_HALF_UP)


# -- function points ----------------------------------------------------------


@dataclass(frozen=True)
class DataAndTransactions:
    """The Function Point Estimation - Data and Transactions dialog box (p.69 of 187).

    ``counts[element_type][complexity]`` is the number of that element to be developed
    under the WBS element being estimated. "Clear: Clears all displayed values" is
    :meth:`empty`.
    """

    counts: Mapping[str, Mapping[str, int]]

    @classmethod
    def empty(cls) -> "DataAndTransactions":
        return cls(
            counts={
                element: {level: 0 for level in COMPLEXITY_LEVELS}
                for element in FUNCTION_POINT_ELEMENT_TYPES
            }
        )

    def validate(self) -> None:
        if not isinstance(self.counts, Mapping):
            raise TopDownEstimationError("INVALID_DATA_AND_TRANSACTIONS")
        for element, by_level in self.counts.items():
            if element not in FUNCTION_POINT_ELEMENT_TYPES:
                raise TopDownEstimationError("INVALID_FUNCTION_POINT_ELEMENT_TYPE")
            if not isinstance(by_level, Mapping):
                raise TopDownEstimationError("INVALID_DATA_AND_TRANSACTIONS")
            for level, value in by_level.items():
                if level not in COMPLEXITY_LEVELS:
                    raise TopDownEstimationError("INVALID_COMPLEXITY_LEVEL")
                _count(f"DATA_AND_TRANSACTIONS.{element}.{level}", value)

    def normalized(self) -> dict[str, dict[str, int]]:
        self.validate()
        return {
            element: {
                level: _count(
                    f"DATA_AND_TRANSACTIONS.{element}.{level}",
                    self.counts.get(element, {}).get(level, 0),
                )
                for level in COMPLEXITY_LEVELS
            }
            for element in FUNCTION_POINT_ELEMENT_TYPES
        }

    def unadjusted_function_points(self) -> Decimal:
        """UFP = the weighted sum of the entered counts (the dialog's only arithmetic)."""

        normalized = self.normalized()
        total = ZERO
        for element, by_level in normalized.items():
            for level, value in by_level.items():
                total += Decimal(value) * FUNCTION_POINT_WEIGHTS[element][level]
        return total

    def rows(self) -> tuple[dict[str, Any], ...]:
        """The dialog's own table: counts, weights, and the weighted subtotal per type."""

        normalized = self.normalized()
        return tuple(
            {
                "element_type": element,
                "label": FUNCTION_POINT_ELEMENT_LABELS[element],
                "counts": dict(by_level),
                "weights": {
                    level: str(FUNCTION_POINT_WEIGHTS[element][level])
                    for level in COMPLEXITY_LEVELS
                },
                "points": str(
                    sum(
                        (
                            Decimal(by_level[level]) * FUNCTION_POINT_WEIGHTS[element][level]
                            for level in COMPLEXITY_LEVELS
                        ),
                        start=ZERO,
                    )
                ),
            }
            for element, by_level in normalized.items()
        )


@dataclass(frozen=True)
class SystemCharacteristics:
    """The Function Point Estimation - System Characteristics dialog box (p.70 of 187)."""

    values: Mapping[str, int]

    def validate(self) -> None:
        if not isinstance(self.values, Mapping):
            raise TopDownEstimationError("INVALID_SYSTEM_CHARACTERISTICS")
        for name, value in self.values.items():
            if name not in SYSTEM_CHARACTERISTICS:
                raise TopDownEstimationError("INVALID_SYSTEM_CHARACTERISTIC")
            score = _count(f"SYSTEM_CHARACTERISTIC.{name}", value)
            if score > 5:
                raise TopDownEstimationError("INVALID_SYSTEM_CHARACTERISTIC_VALUE")

    def normalized(self) -> dict[str, int]:
        self.validate()
        return {name: self.values[name] for name in SYSTEM_CHARACTERISTICS if name in self.values}

    def total_degree_of_influence(self) -> int:
        """TDI = the sum of the degree-of-influence values (Help's own sentence)."""

        normalized = self.normalized()
        if len(normalized) != len(SYSTEM_CHARACTERISTICS):
            missing = [
                name for name in SYSTEM_CHARACTERISTICS if name not in normalized
            ]
            raise TopDownEstimationError(
                "SYSTEM_CHARACTERISTICS_INCOMPLETE", {"missing": missing}
            )
        return sum(normalized.values())

    def rows(self) -> tuple[dict[str, Any], ...]:
        normalized = self.normalized()
        return tuple(
            {
                "characteristic": name,
                "value": normalized.get(name),
                "value_description": (
                    None
                    if name not in normalized
                    else CHARACTERISTIC_VALUE_DESCRIPTIONS[normalized[name]]
                ),
            }
            for name in SYSTEM_CHARACTERISTICS
        )


@dataclass(frozen=True)
class FunctionPointEstimation:
    """The Function Point Estimation dialog box (p.70 of 187).

    ``ufp`` and ``tdi`` are what the fields hold after a direct entry or a Calculate;
    ``average_productivity`` is Help's "average productive value (function points/person
    month)" (Ch.11 step 11, printed "Page 29 of 31"), called "Average Productivity" in the
    dialog reference. It is a multiplier, not a divisor: "Estimated Units is the product of
    the Final Adjusted Function Point Count and the Average Productivity value."

    Ch.11's procedure fills UFP in steps 5-7 and TDI in steps 8-10, and only step 11 types the
    productivity, so the field is legitimately empty while the two Calculate buttons are
    already answering: an absent productivity means "not entered yet" and Estimated Units is
    then None, while a productivity that IS entered keeps Help's floor of 1.
    """

    ufp: Decimal
    tdi: int
    average_productivity: Decimal | None = None

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        object.__setattr__(self, "ufp", _decimal("UFP", self.ufp, minimum=ZERO))
        tdi = _count("TDI", self.tdi)
        if tdi > 70:
            # Fourteen characteristics at a maximum of 5 each is the whole scale.
            raise TopDownEstimationError("INVALID_TDI")
        object.__setattr__(self, "tdi", tdi)
        if self.average_productivity is not None:
            object.__setattr__(
                self,
                "average_productivity",
                _decimal("AVERAGE_PRODUCTIVITY", self.average_productivity, minimum=_ONE),
            )

    @property
    def value_adjustment_factor(self) -> Decimal:
        """VAF = 0.65 + (0.01 * TDI), quoted verbatim at printed "Page 70 of 187"."""

        return Decimal("0.65") + Decimal("0.01") * Decimal(self.tdi)

    def final_adjusted_function_points(self) -> Decimal:
        self.validate()
        return quantize_units(self.ufp * self.value_adjustment_factor)

    def estimated_units(self) -> Decimal | None:
        """Help's product — None while the productivity field is still empty."""

        self.validate()
        if self.average_productivity is None:
            return None
        return quantize_units(self.final_adjusted_function_points() * self.average_productivity)

    def as_row(self) -> dict[str, Any]:
        self.validate()
        units = self.estimated_units()
        return {
            "ufp": str(self.ufp),
            "tdi": self.tdi,
            "value_adjustment_factor": str(quantize_units(self.value_adjustment_factor)),
            "final_adjusted_function_points": str(self.final_adjusted_function_points()),
            "average_productivity": None
            if self.average_productivity is None
            else str(self.average_productivity),
            "estimated_units": None if units is None else str(units),
        }


# -- the estimate -------------------------------------------------------------


@dataclass(frozen=True)
class TopDownEstimate:
    """What the dialog holds before it is saved or applied.

    ``units`` is the estimate in the Estimated Units field; ``adjusted_units`` is the
    Adjusted Units field, which is ``units`` when "Apply adjustment" is not marked.
    """

    resource_class: str
    method: str
    wbs_id: str
    units: Decimal
    resource_id: str | None = None
    adjustment_percent: Decimal | None = None
    function_points: FunctionPointEstimation | None = None

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if self.resource_class not in RESOURCE_CLASSES:
            raise TopDownEstimationError("INVALID_RESOURCE_CLASS")
        if self.method not in ESTIMATION_METHODS:
            raise TopDownEstimationError("INVALID_METHOD")
        if not isinstance(self.wbs_id, str) or not self.wbs_id.strip():
            raise TopDownEstimationError("INVALID_WBS_ID")
        if self.resource_id is not None and (
            not isinstance(self.resource_id, str) or not self.resource_id.strip()
        ):
            raise TopDownEstimationError("INVALID_RESOURCE_ID")
        if self.resource_class == RESOURCE_CLASS_MATERIAL and self.resource_id is None:
            # "You must select material resources individually because their units of
            # measure may differ" (printed "Page 27 of 31").
            raise TopDownEstimationError("MATERIAL_RESOURCE_REQUIRED")
        if self.method == METHOD_FUNCTION_POINT and self.function_points is None:
            raise TopDownEstimationError("FUNCTION_POINT_VALUES_REQUIRED")
        if self.method == METHOD_PRIOR_EXPERIENCE and self.function_points is not None:
            # "This section is blank for estimates that use the Prior Experience method"
            # (printed "Page 54 of 187").
            raise TopDownEstimationError("FUNCTION_POINT_NOT_USED_BY_METHOD")
        object.__setattr__(
            self, "units", _decimal("ESTIMATED_UNITS", self.units, minimum=ZERO)
        )
        if self.adjustment_percent is not None:
            object.__setattr__(
                self,
                "adjustment_percent",
                _decimal("ADJUSTMENT_PERCENT", self.adjustment_percent),
            )
        if self.function_points is not None:
            self.function_points.validate()

    @property
    def declared_units(self) -> Decimal:
        """The Estimated Units field, which is the function-point result when used."""

        self.validate()
        if self.method == METHOD_FUNCTION_POINT:
            assert self.function_points is not None
            units = self.function_points.estimated_units()
            if units is None:
                # Ch.11 step 11 is what turns the function points into units; without the
                # productivity there is nothing to distribute, so the refusal is named rather
                # than guessed at with a default multiplier.
                raise TopDownEstimationError("AVERAGE_PRODUCTIVITY_REQUIRED")
            return units
        return self.units

    @property
    def adjusted_units(self) -> Decimal:
        """Adjusted Units: the estimate plus the adjustment percentage (p.28 of 31)."""

        self.validate()
        units = self.declared_units
        if self.adjustment_percent is None:
            return quantize_units(units)
        factor = _ONE + self.adjustment_percent / _HUNDRED
        return quantize_units(units * factor)


@dataclass(frozen=True)
class EstimationTarget:
    """One assignment the estimate can move, as the repositories describe it.

    Built by :mod:`construction_pm.top_down_estimation_application` from the activity
    master, the WBS master and the assignment rows, so the arithmetic here stays pure.
    """

    activity_id: str
    wbs_id: str
    assignment_id: str
    resource_id: str
    resource_class: str
    status: str
    unit: str | None
    remaining_units: Decimal
    activity_weight: Decimal | None
    wbs_weight: Decimal | None
    planned_cost: Decimal | None
    remaining_cost: Decimal | None
    # How the application layer obtained ``remaining_units``: "stored" is the assignment's own
    # Remaining Units column, and the other values are its documented inferences. Stated on
    # the written row so a reader can see which figure Help's zero-remaining rule was decided
    # against.
    remaining_units_source: str = "stored"

    def as_row(self, allocated: Decimal, split_basis: str) -> dict[str, Any]:
        return {
            "activity_id": self.activity_id,
            "wbs_id": self.wbs_id,
            "assignment_id": self.assignment_id,
            "resource_id": self.resource_id,
            "resource_class": self.resource_class,
            "status": self.status,
            "unit": self.unit,
            "remaining_units_before": str(self.remaining_units),
            "remaining_units_after": str(allocated),
            "remaining_units_source": self.remaining_units_source,
            "estimated_weight": None if self.activity_weight is None else str(self.activity_weight),
            "wbs_estimated_weight": None if self.wbs_weight is None else str(self.wbs_weight),
            "assignment_split_basis": split_basis,
            # Stated so a reader can see Help's "do not affect project expenses" holding:
            # the write leaves both cost columns exactly where they were.
            "planned_cost": None if self.planned_cost is None else str(self.planned_cost),
            "remaining_cost": (
                None if self.remaining_cost is None else str(self.remaining_cost)
            ),
            "cost_written": False,
        }


@dataclass(frozen=True)
class Allocation:
    """A plan: the total units, who receives them, and why anyone was left out."""

    total_units: Decimal
    rows: tuple[EstimationTarget, ...]
    allocations: tuple[Decimal, ...]
    split_basis: tuple[str, ...]
    excluded: tuple[dict[str, Any], ...]
    activity_totals: tuple[dict[str, Any], ...]

    @property
    def activity_count(self) -> int:
        return len({row.activity_id for row in self.rows})

    def as_rows(self) -> tuple[dict[str, Any], ...]:
        return tuple(
            row.as_row(allocated, basis)
            for row, allocated, basis in zip(self.rows, self.allocations, self.split_basis)
        )

    def as_payload(self) -> dict[str, Any]:
        return {
            "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
            "total_units": str(self.total_units),
            "activities": self.activity_count,
            "rows": list(self.as_rows()),
            "activity_totals": list(self.activity_totals),
            "excluded": list(self.excluded),
            "cost_written": False,
        }


def _share(value: Decimal, total: Decimal, amount: Decimal) -> Decimal:
    return amount * value / total


def _largest_remainder(
    amount: Decimal, weights: Sequence[Decimal], quantum: Decimal
) -> tuple[Decimal, ...]:
    """Split ``amount`` across ``weights`` so the parts add back exactly.

    Rounding each share on its own loses or invents units; the reference product's total
    has to land on the Adjusted Units figure the dialog displays, so the residue goes to
    the largest fractional parts.
    """

    total = sum(weights, start=ZERO)
    if total <= ZERO:
        raise TopDownEstimationError("WEIGHT_TOTAL_ZERO")
    raw = [_share(weight, total, amount) for weight in weights]
    floored = [value.quantize(quantum, rounding=ROUND_HALF_UP) for value in raw]
    residue = quantize_units(amount) - sum(floored, start=ZERO)
    steps = int((residue / quantum).to_integral_value(rounding=ROUND_HALF_UP))
    order = sorted(
        range(len(raw)),
        key=lambda index: (raw[index] - floored[index], -index),
        reverse=True,
    )
    index = 0
    while steps > 0 and order:
        slot = order[index % len(order)]
        floored[slot] = floored[slot] + quantum
        steps -= 1
        index += 1
    while steps < 0 and order:
        slot = order[index % len(order)]
        floored[slot] = floored[slot] - quantum
        steps += 1
        index += 1
    for value in floored:
        if value < ZERO:
            raise TopDownEstimationError("WEIGHT_TOTAL_ZERO")
    return tuple(floored)


def _weights_for_level(
    members: Sequence[tuple[str, Decimal | None]],
    *,
    level: str,
) -> tuple[Decimal, ...]:
    """Each member's relative weight, refusing a scope whose weights were never entered."""

    if len(members) == 1:
        # A single member takes the whole share; no relative weight is needed to order it.
        return (Decimal(1),)
    missing = [key for key, weight in members if weight is None or weight <= ZERO]
    if missing:
        raise TopDownEstimationError(
            "ESTIMATION_WEIGHT_MISSING",
            {
                "level": level,
                "ids": missing,
                "help": (
                    "Ch.11: \"you must first assign estimation weights to WBS elements "
                    "and activities\" (printed \"Page 27 of 31\")"
                ),
            },
        )
    return tuple(weight for _, weight in members)


def distribute(
    estimate: TopDownEstimate,
    targets: Sequence[EstimationTarget],
    excluded: Sequence[Mapping[str, Any]] = (),
) -> Allocation:
    """Apply Help's two-level proportional split to the estimate's Adjusted Units.

    Element shares come first ("in relation to other WBS elements"), then the activity
    shares inside each element; an activity's own share is spread over its qualifying
    assignments in proportion to their current remaining units.

    ``excluded`` is the caller's record of what the scope filtered out — Help's "Completed
    activities, that is activities with remaining units equal to zero, are not affected"
    (printed "Page 27 of 31") is decided against live data, so the application layer owns
    that list and the engine only carries it into the plan.
    """

    total = estimate.adjusted_units
    if not targets:
        raise TopDownEstimationError("NO_ACTIVITIES_IN_SCOPE")
    by_element: dict[str, list[EstimationTarget]] = {}
    for target in targets:
        by_element.setdefault(target.wbs_id, []).append(target)
    element_order = sorted(by_element)
    element_weights = _weights_for_level(
        [
            (
                wbs_id,
                by_element[wbs_id][0].wbs_weight,
            )
            for wbs_id in element_order
        ],
        level="wbs",
    )
    element_shares = _largest_remainder(total, element_weights, UNIT_QUANTUM)
    rows: list[EstimationTarget] = []
    allocations: list[Decimal] = []
    bases: list[str] = []
    carried_exclusions: list[dict[str, Any]] = [dict(row) for row in excluded]
    for wbs_id, element_share in zip(element_order, element_shares):
        members = by_element[wbs_id]
        activity_groups: dict[str, list[EstimationTarget]] = {}
        for member in members:
            activity_groups.setdefault(member.activity_id, []).append(member)
        activity_order = sorted(activity_groups)
        activity_weights = _weights_for_level(
            [
                (activity_id, activity_groups[activity_id][0].activity_weight)
                for activity_id in activity_order
            ],
            level="activity",
        )
        activity_shares = _largest_remainder(
            element_share, activity_weights, UNIT_QUANTUM
        )
        for activity_id, activity_share in zip(activity_order, activity_shares):
            group = sorted(activity_groups[activity_id], key=lambda row: row.assignment_id)
            basis = "remaining_units"
            assignment_weights = [max(row.remaining_units, ZERO) for row in group]
            if sum(assignment_weights, start=ZERO) <= ZERO:
                basis = "equal"
                assignment_weights = [Decimal(1) for _ in group]
            parts = _largest_remainder(activity_share, assignment_weights, UNIT_QUANTUM)
            rows.extend(group)
            allocations.extend(parts)
            bases.extend([basis] * len(group))
    if sum(allocations, start=ZERO) != quantize_units(total):
        raise TopDownEstimationError("ALLOCATION_TOTAL_MISMATCH")
    activity_totals = tuple(
        {
            "activity_id": activity_id,
            "wbs_id": next(
                row.wbs_id for row in rows if row.activity_id == activity_id
            ),
            "estimated_weight": next(
                (
                    None
                    if row.activity_weight is None
                    else str(row.activity_weight)
                )
                for row in rows
                if row.activity_id == activity_id
            ),
            "remaining_units_before": str(
                sum(
                    (row.remaining_units for row in rows if row.activity_id == activity_id),
                    start=ZERO,
                )
            ),
            "remaining_units_after": str(
                sum(
                    (
                        allocated
                        for row, allocated in zip(rows, allocations)
                        if row.activity_id == activity_id
                    ),
                    start=ZERO,
                )
            ),
        }
        for activity_id in sorted({row.activity_id for row in rows})
    )
    return Allocation(
        total_units=quantize_units(total),
        rows=tuple(rows),
        allocations=tuple(allocations),
        split_basis=tuple(bases),
        excluded=tuple(carried_exclusions),
        activity_totals=activity_totals,
    )


# -- history records ----------------------------------------------------------


@dataclass(frozen=True)
class EstimateRecord:
    """One saved top-down estimate, as the Estimation History dialog box reads it back.

    General tab (printed "Page 73 of 187"): Estimate Name, Method, WBS, Resource, Total
    Activities, Date. Detail tab (printed "Page 54 of 187"): Units, Adjustment, Adjusted
    Units, and the function-point Details section, blank for Prior Experience. Assumptions
    and Notes tab (printed "Page 23 of 187"): the recorded text.
    """

    estimation_id: str
    scope: Any
    name: str
    estimate: TopDownEstimate
    adjusted_units: Decimal
    total_activities: int
    created_at: str
    assumptions: str = ""
    notes: str = ""
    applied_at: str | None = None
    apply_count: int = 0
    plan: Mapping[str, Any] | None = None

    def validate(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise TopDownEstimationError("ESTIMATE_NAME_REQUIRED")
        if len(self.name.strip()) > 120:
            raise TopDownEstimationError("ESTIMATE_NAME_TOO_LONG")
        self.estimate.validate()
        _decimal("ADJUSTED_UNITS", self.adjusted_units, minimum=ZERO)
        _count("TOTAL_ACTIVITIES", self.total_activities)
        _count("APPLY_COUNT", self.apply_count)

    @property
    def wbs_id(self) -> str:
        return self.estimate.wbs_id

    @property
    def method(self) -> str:
        return self.estimate.method

    @property
    def resource_class(self) -> str:
        return self.estimate.resource_class

    @property
    def resource_id(self) -> str | None:
        return self.estimate.resource_id

    def details(self) -> dict[str, Any]:
        """The Detail tab's Details section — empty for Prior Experience, per Help."""

        if self.estimate.method != METHOD_FUNCTION_POINT:
            return {}
        points = self.estimate.function_points
        assert points is not None
        return {
            "ufp": str(points.ufp),
            "final_adjusted_function_points": str(points.final_adjusted_function_points()),
            "tdi": points.tdi,
            "value_adjustment_factor": str(quantize_units(points.value_adjustment_factor)),
            "average_productivity": None
            if points.average_productivity is None
            else str(points.average_productivity),
        }

    def as_row(self) -> dict[str, Any]:
        self.validate()
        return {
            "estimation_id": self.estimation_id,
            "name": self.name.strip(),
            "method": self.method,
            "method_label": METHOD_LABELS[self.method][0],
            "wbs_id": self.wbs_id,
            "resource_id": self.resource_id,
            "resource_class": self.resource_class,
            "total_activities": self.total_activities,
            "date": self.created_at,
            "units": str(self.estimate.declared_units),
            "adjustment": None if self.estimate.adjustment_percent is None else str(
                self.estimate.adjustment_percent
            ),
            "adjusted_units": str(self.adjusted_units),
            "details": self.details(),
            "assumptions": self.assumptions,
            "notes": self.notes,
            "applied_at": self.applied_at,
            "apply_count": self.apply_count,
        }

    def as_receipt(self) -> dict[str, Any]:
        payload = self.as_row()
        payload["plan"] = dict(self.plan or {})
        payload["cost_written"] = False
        return payload


# The fields the dialog sends for one estimate. A name outside this set is refused rather than
# dropped: Ch.11's worked example is arithmetic ("Type the adjustment percentage", printed "Page 28
# of 31"), so a body that says "adjustment" instead of "adjustment_percent" must not silently plan
# the unadjusted figure — the caller has to hear that the field it named does not exist here.
ESTIMATE_PAYLOAD_FIELDS = frozenset(
    {
        "method",
        "resource_class",
        "wbs_id",
        "resource_id",
        "adjustment_percent",
        "function_points",
        "units",
    }
)
FUNCTION_POINT_PAYLOAD_FIELDS = frozenset({"ufp", "tdi", "average_productivity"})


def _unknown_fields(payload: Mapping[Any, Any], accepted: frozenset[str], *, code: str) -> None:
    unknown = sorted(key for key in payload if not isinstance(key, str) or key not in accepted)
    if unknown:
        raise TopDownEstimationError(
            code, {"fields": unknown, "accepted": sorted(accepted)}
        )


def estimate_from_payload(payload: Mapping[str, Any]) -> TopDownEstimate:
    """Read the dialog's own envelope, with Help's defaults for what it omits."""

    if not isinstance(payload, Mapping):
        raise TopDownEstimationError("INVALID_PAYLOAD")
    _unknown_fields(payload, ESTIMATE_PAYLOAD_FIELDS, code="INVALID_ESTIMATE_FIELD")
    method = str(payload.get("method") or METHOD_PRIOR_EXPERIENCE)
    if method not in ESTIMATION_METHODS:
        raise TopDownEstimationError("INVALID_METHOD")
    resource_class = str(payload.get("resource_class") or "")
    if resource_class not in RESOURCE_CLASSES:
        raise TopDownEstimationError("INVALID_RESOURCE_CLASS")
    wbs_id = payload.get("wbs_id")
    if not isinstance(wbs_id, str) or not wbs_id.strip():
        raise TopDownEstimationError("INVALID_WBS_ID")
    resource = payload.get("resource_id")
    resource_id = resource.strip() if isinstance(resource, str) and resource.strip() else None
    raw_adjustment = payload.get("adjustment_percent")
    adjustment = (
        None
        if raw_adjustment is None or raw_adjustment == ""
        else _decimal("ADJUSTMENT_PERCENT", raw_adjustment)
    )
    points = None
    raw_points = payload.get("function_points")
    if isinstance(raw_points, Mapping):
        _unknown_fields(
            raw_points, FUNCTION_POINT_PAYLOAD_FIELDS, code="INVALID_FUNCTION_POINT_FIELD"
        )
        points = FunctionPointEstimation(
            ufp=raw_points.get("ufp"),  # type: ignore[arg-type]
            tdi=raw_points.get("tdi"),  # type: ignore[arg-type]
            average_productivity=raw_points.get("average_productivity"),  # type: ignore[arg-type]
        )
    units = payload.get("units")
    if method == METHOD_FUNCTION_POINT:
        # The Estimated Units field is the function-point result; a caller may still carry
        # the number the dialog displayed so the refusal names a mismatch rather than a
        # missing field.
        units = ZERO if units is None else units
    return TopDownEstimate(
        resource_class=resource_class,
        method=method,
        wbs_id=wbs_id.strip(),
        units=units,  # type: ignore[arg-type]
        resource_id=resource_id,
        adjustment_percent=adjustment,
        function_points=points,
    )


def catalogue(locale: str = "en") -> dict[str, Any]:
    """The vocabularies the dialog is built from, with the basis for anything Help omits."""

    return {
        "contract_version": P6_TOP_DOWN_ESTIMATION_CONTRACT,
        "resource_classes": [
            {
                "key": key,
                "label_en": RESOURCE_CLASS_LABELS[key][0],
                "label_fa": RESOURCE_CLASS_LABELS[key][1],
                "resource_required": key == RESOURCE_CLASS_MATERIAL,
            }
            for key in RESOURCE_CLASSES
        ],
        "methods": [
            {
                "key": key,
                "label_en": METHOD_LABELS[key][0],
                "label_fa": METHOD_LABELS[key][1],
                "carries_details": key == METHOD_FUNCTION_POINT,
            }
            for key in ESTIMATION_METHODS
        ],
        "function_point_element_types": [
            {
                "key": key,
                "label": FUNCTION_POINT_ELEMENT_LABELS[key],
                "weights": {
                    level: str(FUNCTION_POINT_WEIGHTS[key][level])
                    for level in COMPLEXITY_LEVELS
                },
            }
            for key in FUNCTION_POINT_ELEMENT_TYPES
        ],
        "complexity_levels": list(COMPLEXITY_LEVELS),
        "system_characteristics": [
            {
                "characteristic": name,
                "values": [
                    {"value": value, "description": CHARACTERISTIC_VALUE_DESCRIPTIONS[value]}
                    for value in range(6)
                ],
            }
            for name in SYSTEM_CHARACTERISTICS
        ],
        "weights_basis": FUNCTION_POINT_WEIGHTS_BASIS,
        "characteristics_basis": SYSTEM_CHARACTERISTICS_BASIS,
        "rules": {
            "adjustment": "adjusted_units = estimated_units * (1 + adjustment_percent / 100)",
            "adjustment_help": (
                "Ch.11 worked example: 400.00h adjusted at 50% displays 600.00h (printed "
                "\"Page 28 of 31\"); Ch.14's parenthetical \"Adjusted Units = Units * Adjustment "
                "%\" contradicts it and is recorded as a documented divergence."
            ),
            "value_adjustment_factor": "VAF = 0.65 + 0.01 * TDI (printed \"Page 70 of 187\")",
            "estimated_units": (
                "product of the final adjusted function point count and the average "
                "productivity (printed \"Page 70 of 187\")"
            ),
            "distribution": (
                "two-level proportional split by the estimated weights of the WBS elements and "
                "the activities inside each element (printed \"Page 29 of 31\")"
            ),
            "exclusions": (
                "activities that are not started or in progress, and assignments whose remaining "
                "units are zero, are the only rows an apply moves (printed \"Page 27 of 31\")"
            ),
            "expenses": "a top-down estimation writes no cost column (printed \"Page 27 of 31\")",
            "privilege": (
                "project.add_edit_activities_except_relationships (printed \"Page 29 of 31\")"
            ),
        },
        "locale": locale,
    }
