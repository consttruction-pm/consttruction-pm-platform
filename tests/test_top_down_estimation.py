"""Top-Down Estimation engine rules, measured against Help v26's own numbers (TOOLS-006).

Everything here is the pure arithmetic in :mod:`construction_pm.top_down_estimation`: no
repository, no clock, no HTTP. Each assertion names the sentence or the worked example in
G57535-02 it comes from, because that corpus is the only authority for what "correct" means
for this window:

* the adjustment example — 400.00h at 50% showing 600.00h — is printed on "Page 28 of 31";
* VAF = 0.65 + (0.01 * TDI) and "Estimated Units is the product of the Final Adjusted Function
  Point Count and the Average Productivity value" are printed on "Page 70 of 187";
* "you must first assign estimation weights to WBS elements and activities" and the two-level
  proportional split are printed on "Page 27 of 31" and "Page 29 of 31";
* the history record's columns are the Estimation History dialog's own fields, printed on
  "Page 73 of 187", "Page 54 of 187" and "Page 23 of 187".

Where the corpus is silent — the published function-point weights, the fourteen general system
characteristic names, the split of one activity's units across its assignments — the engine
declares the basis, and the tests below pin that declaration rather than pretending the number
came from Help.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from construction_pm.top_down_estimation import (
    CHARACTERISTIC_VALUE_DESCRIPTIONS,
    COMPLEXITY_LEVELS,
    FUNCTION_POINT_ELEMENT_TYPES,
    FUNCTION_POINT_WEIGHTS,
    P6_TOP_DOWN_ESTIMATION_CONTRACT,
    SYSTEM_CHARACTERISTICS,
    DataAndTransactions,
    EstimateRecord,
    EstimationTarget,
    FunctionPointEstimation,
    SystemCharacteristics,
    TopDownEstimate,
    TopDownEstimationError,
    catalogue,
    distribute,
    estimate_from_payload,
    quantize_units,
)

HELP_COUNTS = {
    # The Data and Transactions entry the live witness types in: four counts per the printed
    # complexity columns, none of them arbitrary.
    "ILF": {"low": 4, "average": 3, "high": 0},
    "EIF": {"low": 1, "average": 2, "high": 0},
    "EI": {"low": 4, "average": 6, "high": 2},
    "EO": {"low": 1, "average": 3, "high": 1},
    "EQ": {"low": 3, "average": 4, "high": 2},
}
HELP_SCORES = {
    name: score
    for name, score in zip(
        SYSTEM_CHARACTERISTICS,
        (3, 3, 2, 2, 3, 4, 3, 3, 3, 4, 2, 3, 2, 3),
    )
}


def target(
    activity_id: str,
    wbs_id: str,
    assignment_id: str,
    *,
    remaining: str = "10",
    activity_weight: Decimal | None = None,
    wbs_weight: Decimal | None = None,
    resource_id: str = "crew",
    status: str = "Not Started",
    unit: str | None = "h",
    remaining_source: str = "stored",
) -> EstimationTarget:
    return EstimationTarget(
        activity_id=activity_id,
        wbs_id=wbs_id,
        assignment_id=assignment_id,
        resource_id=resource_id,
        resource_class="labor",
        status=status,
        unit=unit,
        remaining_units=Decimal(remaining),
        activity_weight=activity_weight,
        wbs_weight=wbs_weight,
        planned_cost=Decimal("100"),
        remaining_cost=Decimal("100"),
        remaining_units_source=remaining_source,
    )


def estimate(
    *,
    units: str = "400",
    adjustment: str | None = None,
    method: str = "prior_experience",
    resource_class: str = "labor",
    wbs_id: str = "W1",
    resource_id: str | None = None,
    points: FunctionPointEstimation | None = None,
) -> TopDownEstimate:
    return TopDownEstimate(
        resource_class=resource_class,
        method=method,
        wbs_id=wbs_id,
        units=Decimal(units),
        resource_id=resource_id,
        adjustment_percent=None if adjustment is None else Decimal(adjustment),
        function_points=points,
    )


# -- units quantum -----------------------------------------------------------


def test_units_land_on_the_precision_help_writes_them_in() -> None:
    # Every printed example is two decimals ("400.00h", "600.00h", printed "Page 28 of 31").
    assert quantize_units(Decimal("1.005")) == Decimal("1.01")
    assert quantize_units(Decimal("1.004")) == Decimal("1.00")
    assert str(quantize_units(Decimal("400"))) == "400.00"


# -- Data and Transactions (printed "Page 69 of 187") -----------------------


def test_clear_leaves_the_box_at_zero() -> None:
    # "Clear: Clears all displayed values." (printed "Page 69 of 187")
    empty = DataAndTransactions.empty()
    empty.validate()
    assert empty.unadjusted_function_points() == Decimal(0)
    assert [row["points"] for row in empty.rows()] == ["0"] * len(FUNCTION_POINT_ELEMENT_TYPES)


def test_unadjusted_function_points_use_the_published_weight_table() -> None:
    # The five types and three columns are Help's; the weights are the published counting
    # weights the catalogue reports under ``weights_basis``.
    points = DataAndTransactions(counts=HELP_COUNTS)
    expected = Decimal(0)
    for element in FUNCTION_POINT_ELEMENT_TYPES:
        for level in COMPLEXITY_LEVELS:
            expected += Decimal(HELP_COUNTS[element][level]) * FUNCTION_POINT_WEIGHTS[element][level]
    assert points.unadjusted_function_points() == expected == Decimal("202")
    # The dialog's table repeats the arithmetic per type so a reader can check it by hand.
    rows = {row["element_type"]: row for row in points.rows()}
    assert rows["ILF"]["points"] == "58"
    assert rows["EIF"]["points"] == "19"
    assert rows["EI"]["points"] == "48"
    assert rows["EO"]["points"] == "40"
    assert rows["EQ"]["points"] == "37"
    assert sum(int(row["points"]) for row in rows.values()) == 202


def test_a_missing_cell_reads_as_zero_not_as_an_error() -> None:
    partial = DataAndTransactions(counts={"ILF": {"low": 2}})
    assert partial.normalized()["ILF"] == {"low": 2, "average": 0, "high": 0}
    assert partial.normalized()["EQ"] == {"low": 0, "average": 0, "high": 0}
    assert partial.unadjusted_function_points() == Decimal("14")


@pytest.mark.parametrize(
    ("counts", "code"),
    [
        ({"XXX": {"low": 1}}, "INVALID_FUNCTION_POINT_ELEMENT_TYPE"),
        ({"ILF": {"brutal": 1}}, "INVALID_COMPLEXITY_LEVEL"),
        ({"ILF": {"low": -1}}, "INVALID_DATA_AND_TRANSACTIONS.ILF.low"),
        ({"ILF": {"low": "1.5"}}, "INVALID_DATA_AND_TRANSACTIONS.ILF.low"),
        ("ILF", "INVALID_DATA_AND_TRANSACTIONS"),
        ({"ILF": "3"}, "INVALID_DATA_AND_TRANSACTIONS"),
    ],
)
def test_the_box_refuses_a_cell_it_cannot_place(counts: object, code: str) -> None:
    with pytest.raises(TopDownEstimationError) as caught:
        DataAndTransactions(counts=counts).validate()  # type: ignore[arg-type]
    assert caught.value.code == code


# -- System Characteristics (printed "Page 70 of 187") ----------------------


def test_fourteen_characteristics_scored_zero_to_five() -> None:
    assert len(SYSTEM_CHARACTERISTICS) == 14  # "the 14 General System Characteristics (GSC)"
    scored = SystemCharacteristics(values=HELP_SCORES)
    assert scored.total_degree_of_influence() == 40
    rows = scored.rows()
    assert len(rows) == 14
    assert rows[0]["value_description"] == CHARACTERISTIC_VALUE_DESCRIPTIONS[3]
    # The scale's two ends are printed; the ladder between them is the engine's reading.
    assert CHARACTERISTIC_VALUE_DESCRIPTIONS[0] == "No influence."
    assert CHARACTERISTIC_VALUE_DESCRIPTIONS[5] == "Strong influence."


def test_an_unscored_characteristic_is_refused_by_name() -> None:
    # Ch.11: "Select a value for all system characteristics, then click Close."
    partial = {name: HELP_SCORES[name] for name in SYSTEM_CHARACTERISTICS[:13]}
    with pytest.raises(TopDownEstimationError) as caught:
        SystemCharacteristics(values=partial).total_degree_of_influence()
    assert caught.value.code == "SYSTEM_CHARACTERISTICS_INCOMPLETE"
    assert caught.value.detail["missing"] == [SYSTEM_CHARACTERISTICS[-1]]


@pytest.mark.parametrize(
    ("values", "code"),
    [
        ({"Not a GSC": 3}, "INVALID_SYSTEM_CHARACTERISTIC"),
        ({SYSTEM_CHARACTERISTICS[0]: 6}, "INVALID_SYSTEM_CHARACTERISTIC_VALUE"),
        ({SYSTEM_CHARACTERISTICS[0]: -1}, "INVALID_SYSTEM_CHARACTERISTIC." + SYSTEM_CHARACTERISTICS[0]),
        ("Performance", "INVALID_SYSTEM_CHARACTERISTICS"),
    ],
)
def test_the_box_refuses_a_value_it_cannot_display(values: object, code: str) -> None:
    with pytest.raises(TopDownEstimationError) as caught:
        SystemCharacteristics(values=values).validate()  # type: ignore[arg-type]
    assert caught.value.code == code


# -- the Function Point Estimation box (printed "Page 70 of 187") -----------


def test_vaf_and_estimated_units_follow_the_printed_formulas() -> None:
    points = FunctionPointEstimation(
        ufp=Decimal("202"), tdi=40, average_productivity=Decimal("69")
    )
    # "VAF = 0.65 + (0.01 * Total Degree of Influence (TDI))"
    assert points.value_adjustment_factor == Decimal("1.05")
    assert points.final_adjusted_function_points() == Decimal("212.10")
    # "Estimated Units is the product of the Final Adjusted Function Point Count and the
    # Average Productivity value."
    assert points.estimated_units() == Decimal("14634.90")
    row = points.as_row()
    assert row == {
        "ufp": "202",
        "tdi": 40,
        "value_adjustment_factor": "1.05",
        "final_adjusted_function_points": "212.10",
        "average_productivity": "69",
        "estimated_units": "14634.90",
    }


def test_a_zero_tdi_still_produces_units() -> None:
    points = FunctionPointEstimation(ufp=Decimal("100"), tdi=0, average_productivity=Decimal("80"))
    assert points.value_adjustment_factor == Decimal("0.65")
    assert points.estimated_units() == Decimal("5200.00")


def test_the_calculate_buttons_answer_before_the_productivity_is_typed() -> None:
    """Ch.11 fills UFP in steps 5-7 and TDI in steps 8-10; step 11 types the productivity.

    So Calculate has to answer while the field is still empty, and the two figures that need the
    multiplier are stated as null rather than invented from a default.
    """

    points = FunctionPointEstimation(ufp=Decimal("202"), tdi=40)
    assert points.value_adjustment_factor == Decimal("1.05")
    assert points.final_adjusted_function_points() == Decimal("212.10")
    assert points.estimated_units() is None
    assert points.as_row() == {
        "ufp": "202",
        "tdi": 40,
        "value_adjustment_factor": "1.05",
        "final_adjusted_function_points": "212.10",
        "average_productivity": None,
        "estimated_units": None,
    }


def test_an_estimate_without_a_productivity_refuses_instead_of_guessing_one() -> None:
    # The saved estimate and the distribution both read Estimated Units, so the refusal is named:
    # Ch.11's multiplier is what turns function points into the units the window distributes.
    with pytest.raises(TopDownEstimationError) as declared:
        _ = estimate(
            method="function_point",
            points=FunctionPointEstimation(ufp=Decimal("202"), tdi=40),
        ).declared_units
    assert declared.value.code == "AVERAGE_PRODUCTIVITY_REQUIRED"


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"ufp": Decimal("-1")}, "INVALID_UFP"),
        ({"ufp": "x"}, "INVALID_UFP"),
        ({"tdi": 71}, "INVALID_TDI"),
        ({"tdi": -1}, "INVALID_TDI"),
        ({"average_productivity": Decimal("0.5")}, "INVALID_AVERAGE_PRODUCTIVITY"),
        ({"average_productivity": Decimal("0")}, "INVALID_AVERAGE_PRODUCTIVITY"),
    ],
)
def test_the_box_refuses_fields_it_cannot_use(kwargs: dict, code: str) -> None:
    payload = {"ufp": Decimal("10"), "tdi": 10, "average_productivity": Decimal("60")}
    payload.update(kwargs)
    with pytest.raises(TopDownEstimationError) as caught:
        FunctionPointEstimation(**payload)
    assert caught.value.code == code


# -- the estimate and its adjustment (printed "Page 28 of 31") --------------


def test_helps_worked_example_is_the_arithmetic() -> None:
    # "if the estimated units are 400.00h and you apply an adjustment of 50%, P6 Professional
    # will add 200.00h (50% of 400) to the estimated units. The Adjusted Units field will
    # display 600.00h."
    assert estimate(units="400", adjustment="50").adjusted_units == Decimal("600.00")
    # Without the checkbox marked, Adjusted Units is the estimate unchanged.
    assert estimate(units="400").adjusted_units == Decimal("400.00")
    assert estimate(units="400").declared_units == Decimal("400")
    # A negative adjustment is still an adjustment percentage.
    assert estimate(units="400", adjustment="-25").adjusted_units == Decimal("300.00")


def test_the_function_point_method_drives_the_estimate() -> None:
    points = FunctionPointEstimation(
        ufp=Decimal("202"), tdi=40, average_productivity=Decimal("69")
    )
    made = estimate(units="0", method="function_point", points=points)
    assert made.declared_units == Decimal("14634.90")
    assert made.adjusted_units == Decimal("14634.90")
    assert estimate(units="0", adjustment="50", method="function_point", points=points) \
        .adjusted_units == Decimal("21952.35")


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"resource_class": "equipment"}, "INVALID_RESOURCE_CLASS"),
        ({"method": "parametric"}, "INVALID_METHOD"),
        ({"wbs_id": "   "}, "INVALID_WBS_ID"),
        ({"resource_id": "  "}, "INVALID_RESOURCE_ID"),
        ({"resource_class": "material"}, "MATERIAL_RESOURCE_REQUIRED"),
        ({"method": "function_point"}, "FUNCTION_POINT_VALUES_REQUIRED"),
        ({"adjustment_percent": "x"}, "INVALID_ADJUSTMENT_PERCENT"),
        ({"units": None}, "INVALID_ESTIMATED_UNITS"),
    ],
)
def test_the_dialog_refuses_an_incomplete_estimate(kwargs: dict, code: str) -> None:
    payload = {
        "units": Decimal("100"),
        "method": "prior_experience",
        "resource_class": "labor",
        "wbs_id": "W1",
        "adjustment_percent": None,
        "resource_id": None,
        "function_points": None,
    }
    payload.update(kwargs)
    with pytest.raises(TopDownEstimationError) as caught:
        TopDownEstimate(**payload)
    assert caught.value.code == code


def test_material_needs_its_own_resource_but_labor_does_not() -> None:
    # "You must select material resources individually because their units of measure may
    # differ." (printed "Page 27 of 31")
    with pytest.raises(TopDownEstimationError) as caught:
        estimate(resource_class="material")
    assert caught.value.code == "MATERIAL_RESOURCE_REQUIRED"
    named = estimate(resource_class="material", resource_id="conc")
    named.validate()
    assert named.resource_id == "conc"


def test_prior_experience_leaves_the_details_section_blank() -> None:
    # "This section is blank for estimates that use the Prior Experience method."
    # (printed "Page 54 of 187")
    with pytest.raises(TopDownEstimationError) as caught:
        estimate(method="prior_experience", points=FunctionPointEstimation(
            ufp=Decimal("10"), tdi=10, average_productivity=Decimal("60")
        ))
    assert caught.value.code == "FUNCTION_POINT_NOT_USED_BY_METHOD"


# -- the dialog's own envelope ---------------------------------------------


def test_payload_reads_the_way_the_window_posts_it() -> None:
    made = estimate_from_payload(
        {
            "method": "prior_experience",
            "resource_class": "nonlabor",
            "wbs_id": "  W2 ",
            "resource_id": "   ",
            "units": "120.5",
            "adjustment_percent": "",
        }
    )
    assert made.wbs_id == "W2"
    assert made.resource_id is None
    assert made.adjustment_percent is None
    assert made.declared_units == Decimal("120.5")


def test_payload_takes_the_function_point_result_as_the_estimate() -> None:
    made = estimate_from_payload(
        {
            "method": "function_point",
            "resource_class": "labor",
            "wbs_id": "W1",
            "function_points": {"ufp": "202", "tdi": 40, "average_productivity": "69"},
        }
    )
    assert made.declared_units == Decimal("14634.90")
    assert made.adjusted_units == Decimal("14634.90")


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({}, "INVALID_RESOURCE_CLASS"),
        ({"resource_class": "labor"}, "INVALID_WBS_ID"),
        ({"resource_class": "labor", "wbs_id": "W1", "method": "vibe"}, "INVALID_METHOD"),
        ({"resource_class": "labor", "wbs_id": "W1", "units": "abc"}, "INVALID_ESTIMATED_UNITS"),
    ],
)
def test_payload_refuses_what_the_dialog_carry(payload: dict, code: str) -> None:
    with pytest.raises(TopDownEstimationError) as caught:
        estimate_from_payload(payload)
    assert caught.value.code == code


# -- the distribution (printed "Page 27 of 31" and "Page 29 of 31") ---------


def test_weights_split_elements_then_activities() -> None:
    # "P6 Professional uses these weights to calculate the proportion of resource units that
    # each WBS element and activity should receive in relation to other WBS elements."
    rows = [
        target("A1", "W1", "RA1", remaining="10", activity_weight=Decimal("60"), wbs_weight=Decimal("60")),
        target("A2", "W1", "RA2", remaining="10", activity_weight=Decimal("40"), wbs_weight=Decimal("60")),
        target("A3", "W2", "RA3", remaining="10", activity_weight=Decimal("30"), wbs_weight=Decimal("40")),
        target("A4", "W2", "RA4", remaining="10", activity_weight=Decimal("70"), wbs_weight=Decimal("40")),
    ]
    plan = distribute(estimate(units="100"), rows)
    by_assignment = {row["assignment_id"]: row for row in plan.as_rows()}
    # 100 units split 60/40 between the elements, then by activity weight inside each element:
    # W1 takes 60.00 and shares it 60/40, W2 takes 40.00 and shares it 30/70.
    assert by_assignment["RA1"]["remaining_units_after"] == "36.00"
    assert by_assignment["RA2"]["remaining_units_after"] == "24.00"
    assert by_assignment["RA3"]["remaining_units_after"] == "12.00"
    assert by_assignment["RA4"]["remaining_units_after"] == "28.00"
    assert plan.total_units == Decimal("100.00")
    assert sum(plan.allocations, start=Decimal(0)) == Decimal("100.00")
    assert plan.activity_count == 4
    assert [row["remaining_units_before"] for row in plan.as_rows()] == ["10", "10", "10", "10"]
    assert all(row["cost_written"] is False for row in plan.as_rows())
    totals = {row["activity_id"]: row for row in plan.activity_totals}
    assert totals["A1"]["remaining_units_after"] == "36.00"
    assert totals["A3"]["wbs_id"] == "W2"


def test_the_split_is_exact_even_when_it_does_not_divide() -> None:
    rows = [
        target("A1", "W1", "RA1", remaining="1", activity_weight=Decimal("1")),
        target("A2", "W1", "RA2", remaining="1", activity_weight=Decimal("1")),
        target("A3", "W1", "RA3", remaining="1", activity_weight=Decimal("1")),
    ]
    plan = distribute(estimate(units="100"), rows)
    parts = sorted((str(value) for value in plan.allocations), reverse=True)
    assert parts == ["33.34", "33.33", "33.33"]
    assert sum(plan.allocations, start=Decimal(0)) == Decimal("100.00")


def test_an_activity_splits_across_assignments_by_remaining_units() -> None:
    # The corpus does not print this rule, so the engine states it per row.
    rows = [
        target("A1", "W1", "RA1", remaining="30"),
        target("A1", "W1", "RA2", remaining="10"),
    ]
    plan = distribute(estimate(units="100"), rows)
    by_id = {row["assignment_id"]: row for row in plan.as_rows()}
    assert by_id["RA1"]["remaining_units_after"] == "75.00"
    assert by_id["RA2"]["remaining_units_after"] == "25.00"
    assert by_id["RA1"]["assignment_split_basis"] == "remaining_units"
    assert plan.activity_totals[0]["activity_id"] == "A1"
    assert plan.activity_totals[0]["remaining_units_after"] == "100.00"


def test_an_activity_with_nothing_left_splits_equally() -> None:
    rows = [
        target("A1", "W1", "RA1", remaining="0"),
        target("A1", "W1", "RA2", remaining="0"),
    ]
    plan = distribute(estimate(units="10"), rows)
    assert [str(value) for value in plan.allocations] == ["5.00", "5.00"]
    assert {row["assignment_split_basis"] for row in plan.as_rows()} == {"equal"}
    assert {row["remaining_units_before"] for row in plan.as_rows()} == {"0"}


def test_a_lone_member_needs_no_weight() -> None:
    plan = distribute(estimate(units="50"), [target("A1", "W1", "RA1")])
    assert [str(value) for value in plan.allocations] == ["50.00"]


def test_weights_are_a_precondition_not_an_option() -> None:
    # "To perform top-down estimations, you must first assign estimation weights to WBS
    # elements and activities." (printed "Page 27 of 31")
    rows = [
        target("A1", "W1", "RA1", activity_weight=Decimal("50"), wbs_weight=Decimal("50")),
        target("A2", "W1", "RA2", activity_weight=None, wbs_weight=Decimal("50")),
    ]
    with pytest.raises(TopDownEstimationError) as caught:
        distribute(estimate(units="100"), rows)
    assert caught.value.code == "ESTIMATION_WEIGHT_MISSING"
    assert caught.value.detail["level"] == "activity"
    assert caught.value.detail["ids"] == ["A2"]
    assert "Page 27 of 31" in caught.value.detail["help"]

    elements = [
        target("A1", "W1", "RA1", wbs_weight=Decimal("50")),
        target("A2", "W2", "RA2", wbs_weight=None),
    ]
    with pytest.raises(TopDownEstimationError) as caught:
        distribute(estimate(units="100"), elements)
    assert caught.value.code == "ESTIMATION_WEIGHT_MISSING"
    assert caught.value.detail["level"] == "wbs"
    assert caught.value.detail["ids"] == ["W2"]


def test_an_empty_scope_is_refused_instead_of_answering_zero() -> None:
    with pytest.raises(TopDownEstimationError) as caught:
        distribute(estimate(units="100"), [])
    assert caught.value.code == "NO_ACTIVITIES_IN_SCOPE"


def test_exclusions_travel_with_the_plan() -> None:
    excluded = [{"activity_id": "A9", "reason": "completed", "remaining_units": "0"}]
    plan = distribute(estimate(units="10"), [target("A1", "W1", "RA1")], excluded)
    assert plan.as_payload()["excluded"] == excluded
    payload = plan.as_payload()
    assert payload["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
    assert payload["cost_written"] is False
    assert payload["activities"] == 1


# -- history records (printed "Page 73 of 187", "Page 54 of 187") -----------


def test_a_record_carries_the_general_and_detail_tabs() -> None:
    made = estimate(units="400", adjustment="50")
    record = EstimateRecord(
        estimation_id="TDE-1",
        scope=None,
        name="Foundation estimate",
        estimate=made,
        adjusted_units=made.adjusted_units,
        total_activities=4,
        created_at="2026-12-18T09:00:00+00:00",
        assumptions="based on the last plant",
        notes="reviewed",
    )
    row = record.as_row()
    assert row["name"] == "Foundation estimate"
    assert row["method_label"] == "Prior Experience"
    assert row["units"] == "400"
    assert row["adjustment"] == "50"
    assert row["adjusted_units"] == "600.00"
    assert row["total_activities"] == 4
    assert row["date"] == "2026-12-18T09:00:00+00:00"
    assert row["assumptions"] == "based on the last plant"
    assert row["notes"] == "reviewed"
    assert row["applied_at"] is None
    assert row["apply_count"] == 0
    # Ch.14: the Details section "is blank for estimates that use the Prior Experience method".
    assert record.details() == {}
    assert row["details"] == {}


def test_a_function_point_record_keeps_its_details() -> None:
    points = FunctionPointEstimation(
        ufp=Decimal("202"), tdi=40, average_productivity=Decimal("69")
    )
    made = estimate(units="0", method="function_point", points=points)
    record = EstimateRecord(
        estimation_id="TDE-2",
        scope=None,
        name="Plant B",
        estimate=made,
        adjusted_units=made.adjusted_units,
        total_activities=2,
        created_at="2026-12-18T09:00:00+00:00",
    )
    assert record.details() == {
        "ufp": "202",
        "final_adjusted_function_points": "212.10",
        "tdi": 40,
        "value_adjustment_factor": "1.05",
        "average_productivity": "69",
    }
    assert record.as_receipt()["plan"] == {}
    assert record.as_receipt()["cost_written"] is False


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"name": "   "}, "ESTIMATE_NAME_REQUIRED"),
        ({"name": "x" * 121}, "ESTIMATE_NAME_TOO_LONG"),
        ({"total_activities": -1}, "INVALID_TOTAL_ACTIVITIES"),
        ({"apply_count": -1}, "INVALID_APPLY_COUNT"),
        ({"adjusted_units": Decimal("-1")}, "INVALID_ADJUSTED_UNITS"),
    ],
)
def test_a_record_refuses_a_field_the_history_dialog_would_show_wrong(
    kwargs: dict, code: str
) -> None:
    payload = {
        "estimation_id": "TDE-3",
        "scope": None,
        "name": "fine",
        "estimate": estimate(),
        "adjusted_units": Decimal("400.00"),
        "total_activities": 1,
        "created_at": "2026-12-18T09:00:00+00:00",
    }
    payload.update(kwargs)
    with pytest.raises(TopDownEstimationError) as caught:
        EstimateRecord(**payload).validate()
    assert caught.value.code == code


# -- the catalogue ---------------------------------------------------------


def test_the_catalogue_reports_its_own_basis_for_every_unprinted_number() -> None:
    book = catalogue("fa")
    assert book["contract_version"] == P6_TOP_DOWN_ESTIMATION_CONTRACT
    assert [item["key"] for item in book["resource_classes"]] == ["labor", "nonlabor", "material"]
    assert [item["key"] for item in book["methods"]] == ["prior_experience", "function_point"]
    assert {item["key"] for item in book["methods"] if item["carries_details"]} == {
        "function_point"
    }
    assert [item["key"] for item in book["resource_classes"] if item["resource_required"]] == [
        "material"
    ]
    assert len(book["function_point_element_types"]) == 5
    assert len(book["system_characteristics"]) == 14
    assert all(len(item["values"]) == 6 for item in book["system_characteristics"])
    assert "Albrecht" in book["weights_basis"]
    assert "14 General System Characteristics" in book["characteristics_basis"]
    assert "VAF = 0.65 + 0.01 * TDI" in book["rules"]["value_adjustment_factor"]
    assert "add_edit_activities_except_relationships" in book["rules"]["privilege"]
    assert book["locale"] == "fa"
    # Bilingual labels come from the server so the window does not translate a table itself.
    assert book["resource_classes"][0]["label_fa"]
    assert book["methods"][0]["label_en"] == "Prior Experience"
