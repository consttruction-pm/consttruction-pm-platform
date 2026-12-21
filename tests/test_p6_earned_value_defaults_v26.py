"""ADM-004f - the Earned Value tab of Admin Preferences decides the next measurement.

Authority, read back from the archived corpus (the last test in this file repeats that
check, so a citation pointing at a neighbouring page fails here rather than shipping):

* G57530-01 "Administration Guide" ch. 4 "Define default earned value settings (P6
  Professional Only)", printed p. 5 of 7, and G57535-02 ch. 12 printed p. 7 of 49, which
  carry the same procedure word for word: "2. Click the Earned Value tab." then the three
  sections - "In the Technique for Computing Performance Percent Complete section, select
  the default completion percentage method ...", "In the Technique for Computing ETC
  section, select the default method for computing earned value estimate-to-complete ...",
  "In the Earned Value Calculation section, choose how you want to calculate earned value."
  - closing with the one sentence that makes the third section measurable: "The current
  dates options use the Start/Finish dates for an activity or resource assignment."
* G57535-02 ch. 14 printed p. 57 of 187, "Earned Value tab - Admin Preferences dialog box
  (P6 Professional Only)": "The Earned Value tab enables you to specify default settings
  for calculating earned value." then the five performance techniques, the five ETC
  techniques - including "PF =: ... If you choose this option, type a factor in the PF
  field." - and the "When calculating earned value from a baseline use" choice.

Two words in those pages decide this unit's shape. The tab holds *defaults*, so each section
sits under an answer that outranks it; and it holds settings *for calculating*, so a stored
value has to reach the calculation rather than sit in a cell. Before this unit CUBI stored
earned value nowhere: the capture stamped Activity Percent Complete unconditionally, the
read model asked the caller for an ETC method, and the planned-value spread ran on the
baseline window with no alternative. The ledger held ch. 12 p. 7 and ch. 14 p. 57 as PARTIAL
for that reason.

Where the pages leave the decision to CUBI, this file records the conservative reading and
proves it, rather than asking the owner:

* No page prints a starting value for any of the three sections, unlike the summarization
  section on ch. 14 printed p. 108. An unset tab therefore stores the three values CUBI
  measured with the day before this module existed, and the legs below prove an unset tab is
  byte-identical to no tab at all.
* p. 57 says to type a factor when PF = is chosen and prints nothing about the other cases,
  so the write refuses a factor under a technique that has no PF field and refuses PF = with
  no factor, with stable codes naming the control at fault; a refused write changes neither
  the row nor a read.
* "planned values" keeps a row's own buckets or curve, because a bucket's dates are part of
  the stored fact; "the baseline's At Completion values" reads the row's budget, because CUBI
  prices a baseline row as one budgeted amount. The two current-dates modes therefore move
  the linear spread and change which series is read, and never slide a stored bucket.

Every served scenario runs on its own freshly created preview database
(``open_preview_runtime(..., reset=True)``); no password or credential is involved.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from construction_pm.administration_persistence import (
    AdministrationPreferences,
    PostgresAdministrationStore,
    SQLiteAdministrationStore,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.deployment import migrations
from construction_pm.p6_baseline_capture import (
    P6BaselineCaptureRequest,
    P6BaselineCaptureService,
)
from construction_pm.p6_earned_value_defaults import (
    EV_CALCULATION_MODES,
    EV_CALCULATION_MODE_LABELS,
    EV_CALC_BASELINE_AT_COMPLETION_CURRENT,
    EV_CALC_PLANNED_CURRENT_DATES,
    EV_CALC_PLANNED_PLANNED_DATES,
    EV_ETC_TECHNIQUES,
    EV_ETC_TECHNIQUE_LABELS,
    EV_PERFORMANCE_TECHNIQUES,
    EV_PERFORMANCE_TECHNIQUE_LABELS,
    EarnedValueDefaults,
    P6EarnedValueDefaultsError,
    P6EarnedValueDefaultsPolicy,
    policy_from_administration_store,
    stored_defaults,
)
from construction_pm.p6_earned_value_read_model import (
    ETC_METHOD_BY_TAB_TECHNIQUE,
    P6EarnedValueReadModelService,
    P6EarnedValueSettings,
)
from construction_pm.p6_expense_repository import (
    P6Expense,
    SQLiteP6ExpenseRepository,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE, PREVIEW_TENANT_ID
from construction_pm.scheduling.earned_value import (
    ETC_PF_CPI,
    ETC_PF_CPI_SPI,
    ETC_PF_ONE,
    ETC_REMAINING_COST,
    ETC_USER_PF,
)
from construction_pm.scheduling.evm_source import (
    EVM_PV_METHOD_AT_COMPLETION_CURRENT,
    EVM_PV_METHOD_LINEAR_WORKING_DAYS,
    EVM_PV_METHOD_LINEAR_WORKING_DAYS_CURRENT,
    EVM_PV_METHOD_PERIOD_BUCKET,
    EVM_TECHNIQUES,
    EarnedValuePVBucket,
)
from tests import test_p6_baseline_capture as capture_fixture
from tests.p6_evm_test_support import SCOPE, Harness
from tests.test_p6_code_separator_v26 import ADMIN, P6, PROJECT, _json, _request

NOW = datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc)
ADMIN_PREFS = f"{ADMIN}/preferences"
DATA_DATE = date(2026, 11, 13)
SHIPPED = EarnedValueDefaults.defaults()

# The served preview register: one priced activity is enough to make a stored answer show up
# as a number rather than as a zero, and A130 is the activity the shipped served EVM test
# prices for the same reason (tests/test_p6_baseline_capture.py:625-686).
PRICED_ACTIVITY = "A130"
PRICED_BUDGET = Decimal("1000")


def _tab(**overrides) -> EarnedValueDefaults:
    """The unset tab with only the named sections changed."""

    values = {
        "performance_technique": SHIPPED.performance_technique,
        "etc_technique": SHIPPED.etc_technique,
        "performance_factor": None,
        "calculation_mode": SHIPPED.calculation_mode,
    }
    values.update(overrides)
    return EarnedValueDefaults(**values)


def _write_tab(
    store: SQLiteAdministrationStore, scope: BackendScope, tab: EarnedValueDefaults
) -> None:
    store.write_preferences(
        AdministrationPreferences(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            currency="USD",
            unit_of_measure="day",
            date_display="gregorian",
            decimal_places=2,
            fiscal_year_start_month=1,
            wbs_category_name="Project Phase",
            earned_value=tab,
        ),
        expected_revision=0,
        actor_id="earned-value-witness",
        occurred_at=NOW,
    )


def _store(tab: EarnedValueDefaults, scope: BackendScope = SCOPE) -> SQLiteAdministrationStore:
    """A real preferences row, written through the store the Administration window uses."""

    store = SQLiteAdministrationStore(sqlite3.connect(":memory:"))
    store.initialize()
    _write_tab(store, scope, tab)
    return store


def _policy(tab: EarnedValueDefaults, scope: BackendScope = SCOPE) -> P6EarnedValueDefaultsPolicy:
    return policy_from_administration_store(_store(tab, scope))


def _direct(tab: EarnedValueDefaults) -> P6EarnedValueDefaultsPolicy:
    """A policy answering a tab no write would store, for the guard legs alone.

    The store validates, so a value outside the printed vocabulary reaches a measurement only
    the way a row migrated from an older vocabulary would: already written.
    """

    return P6EarnedValueDefaultsPolicy(lambda tenant_id, project_id: tab)


def _evm(tab: EarnedValueDefaults | None = None, **overrides):
    """The harness's own read model, standing on its repositories, with the tab attached.

    ``dataclasses.replace`` rather than a fresh construction, so the leg measures the composed
    object the runtime builds and only the named fields differ from it.
    """

    harness = Harness()
    harness.seed()
    service = harness.earned_value_service
    if tab is not None or overrides:
        service = dataclasses.replace(
            service,
            **({"defaults_policy": _policy(tab)} if tab is not None else {}),
            **overrides,
        )
    return harness, service


def _measured(service, *, scope=SCOPE, baseline_id="B-1", **read_kwargs) -> dict:
    model = service.read(
        scope, baseline_id, data_date=DATA_DATE, currency="USD", **read_kwargs
    )
    return json.loads(json.dumps(model.result.canonical_payload(), default=str))


def _rows(payload: dict) -> dict[str, dict]:
    return {row["activity_id"]: row for row in payload["activities"]}


def _decimal(value) -> Decimal | None:
    return None if value is None else Decimal(value)


def _ev(payload: dict) -> dict[str, Decimal | None]:
    """The seven amounts one measurement reports, as numbers."""

    snapshot = payload["earned_value"]
    return {key: _decimal(snapshot.get(key)) for key in (
        "planned_value",
        "earned_value",
        "actual_cost",
        "budget_at_completion",
        "estimate_to_complete",
        "estimate_at_completion",
        "variance_at_completion",
        "cost_performance_index",
        "schedule_performance_index",
        "performance_factor",
    )}


# ------------------------------------------------------- the stored tab and its DTO


def test_the_tab_round_trips_through_the_preferences_row_the_window_writes() -> None:
    """Ch. 12 p. 7 makes three sections one row; the store keeps all three, exactly.

    The factor comes back as the decimal it was typed with rather than a rounded or
    zero-valued stand-in, because the EVM core multiplies by it and the dialog has to put
    the same text back in the box.
    """

    typed = _tab(
        performance_technique="WBS_MILESTONE",
        etc_technique="USER_PF",
        performance_factor=Decimal("1.250"),
        calculation_mode=EV_CALC_PLANNED_CURRENT_DATES,
    )
    read = _store(typed).read_preferences(SCOPE.tenant_id, SCOPE.project_id)
    assert read.earned_value == typed
    assert read.earned_value.performance_factor == Decimal("1.250")
    assert read.earned_value.validate() is None

    body = read.as_dict()
    assert body["earned_value"] == {
        "performance_technique": "WBS_MILESTONE",
        "etc_technique": "USER_PF",
        # A Decimal prints its own text, so the field round-trips without a float in between.
        "performance_factor": "1.250",
        "calculation_mode": "PLANNED_VALUES_CURRENT_DATES",
    }
    assert body["earned_value_labels"] == {
        "performance_technique": "Use WBS Milestones",
        "etc_technique": "PF =",
        "calculation_mode": "Budgeted or planned values with current dates",
    }

    # A cell nobody wrote, or one that cannot be read, is the unset tab. One damaged field
    # is skipped while the rest of the row stands, because a broken popup must not make the
    # whole preferences record unreadable.
    assert EarnedValueDefaults.from_json("") == SHIPPED
    assert EarnedValueDefaults.from_json(None) == SHIPPED
    assert EarnedValueDefaults.from_json("earned value") == SHIPPED
    assert EarnedValueDefaults.from_json('{"etc_technique": 12}') == SHIPPED
    assert EarnedValueDefaults.from_json(
        json.dumps(
            {
                "performance_technique": "not-a-technique",
                "etc_technique": "PF_ONE",
                "calculation_mode": EV_CALC_PLANNED_CURRENT_DATES,
            }
        )
    ) == _tab(etc_technique="PF_ONE", calculation_mode=EV_CALC_PLANNED_CURRENT_DATES)
    # A factor stored under a technique that has no PF field keeps the technique and loses the
    # number, which is the same reading the write path reaches.
    assert EarnedValueDefaults.from_json(
        json.dumps({"etc_technique": "PF_CPI", "performance_factor": "2"})
    ) == _tab(etc_technique="PF_CPI")
    assert EarnedValueDefaults.from_json(typed.to_json()) == typed
    assert EarnedValueDefaults.from_json(typed.to_json()).validate() is None

    # A deployment with no preferences row yet answers the unset tab, so the policy cannot
    # invent a measurement for a project nobody administered.
    empty = SQLiteAdministrationStore(sqlite3.connect(":memory:"))
    empty.initialize()
    assert empty.read_preferences("t-none", "p-none").earned_value == SHIPPED
    assert stored_defaults(policy_from_administration_store(empty), "t-none", "p-none") == SHIPPED
    assert stored_defaults(None, "t-none", "p-none") == SHIPPED


def test_the_migration_adds_the_cell_without_moving_a_number() -> None:
    """A deployed database gets the column; an empty cell reads as the shipped measurement.

    No recorded step creates a column for a tab that did not exist, and a recorded step is
    never replayed, so the additive step is what keeps ``/administration/preferences``
    answering on a deployed row. The failure path is measured too: "already exists" is the
    only error swallowed, and the SQLite and PostgreSQL schemas both carry the column.
    """

    step = next(item for item in migrations.PRODUCTION_STEPS if item.version == 69)
    assert step.name == "admin-earned-value-defaults"
    executed: list[str] = []

    class Recorder:
        def execute(self, sql, params=None):
            executed.append(" ".join(sql.split()))

    migrations._initialize_earned_value_defaults(Recorder())
    assert executed == [
        "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT EXISTS"
        " earned_value TEXT NOT NULL DEFAULT '{}'"
    ]

    class AlreadyThere:
        def execute(self, sql, params=None):
            raise RuntimeError("column earned_value already exists")

    migrations._initialize_earned_value_defaults(AlreadyThere())

    class Broken:
        def execute(self, sql, params=None):
            raise RuntimeError("permission denied for table project_administration_preferences")

    try:
        migrations._initialize_earned_value_defaults(Broken())
    except RuntimeError as error:
        assert "permission denied" in str(error)
    else:
        raise AssertionError("an unrelated migration failure was swallowed")

    for source in (
        inspect.getsource(SQLiteAdministrationStore),
        inspect.getsource(PostgresAdministrationStore),
    ):
        assert "earned_value TEXT NOT NULL DEFAULT '{}'" in source
        assert "earned_value=EarnedValueDefaults.from_json(row[23])" in source
        assert source.count("earned_value") >= 8

    # The step's own promise: a fresh row and a migrated empty cell read the same, so the
    # upgrade moves no measurement.
    fresh = _store(SHIPPED).read_preferences(SCOPE.tenant_id, SCOPE.project_id).earned_value
    assert fresh == EarnedValueDefaults.from_json("{}") == SHIPPED


def test_the_tab_and_the_engine_share_one_vocabulary() -> None:
    """The tab stores the core's own keys, so a stored value needs no translation.

    The module repeats the literals rather than importing the scheduling package - the
    preferences row must not depend on the calculation engine - and this is the pin that
    keeps the two lists from drifting apart silently.
    """

    assert EV_PERFORMANCE_TECHNIQUES == (
        "ACTIVITY_PERCENT_COMPLETE",
        "WBS_MILESTONE",
        "ZERO_HUNDRED",
        "FIFTY_FIFTY",
        "CUSTOM_PERCENT_COMPLETE",
    )
    assert set(EV_PERFORMANCE_TECHNIQUES) <= set(EVM_TECHNIQUES), (
        set(EV_PERFORMANCE_TECHNIQUES) - set(EVM_TECHNIQUES)
    )
    assert EV_ETC_TECHNIQUES == ("REMAINING_COST", "PF_ONE", "PF_CPI", "PF_CPI_SPI", "USER_PF")
    assert EV_CALCULATION_MODES == (
        EV_CALC_BASELINE_AT_COMPLETION_CURRENT,
        EV_CALC_PLANNED_PLANNED_DATES,
        EV_CALC_PLANNED_CURRENT_DATES,
    )
    assert sorted(ETC_METHOD_BY_TAB_TECHNIQUE) == sorted(EV_ETC_TECHNIQUES)
    assert sorted(ETC_METHOD_BY_TAB_TECHNIQUE.values()) == sorted(
        {ETC_REMAINING_COST, ETC_PF_ONE, ETC_PF_CPI, ETC_PF_CPI_SPI, ETC_USER_PF}
    )
    assert len(EV_PERFORMANCE_TECHNIQUE_LABELS) == 5
    assert len(EV_ETC_TECHNIQUE_LABELS) == 5
    assert len(EV_CALCULATION_MODE_LABELS) == 3
    # The three values an unset tab stores are the three CUBI measured with before this
    # module existed, so opening and saving the tab cannot change a number.
    assert SHIPPED.performance_technique == "ACTIVITY_PERCENT_COMPLETE"
    assert SHIPPED.etc_technique == "REMAINING_COST"
    assert SHIPPED.calculation_mode == EV_CALC_PLANNED_PLANNED_DATES
    assert SHIPPED.performance_factor is None
    assert SHIPPED.uses_current_dates() is False
    assert SHIPPED.reads_at_completion() is False
    assert _tab(calculation_mode=EV_CALC_PLANNED_CURRENT_DATES).uses_current_dates() is True
    assert _tab(
        calculation_mode=EV_CALC_BASELINE_AT_COMPLETION_CURRENT
    ).uses_current_dates() is True
    assert _tab(
        calculation_mode=EV_CALC_BASELINE_AT_COMPLETION_CURRENT
    ).reads_at_completion() is True
    assert _tab(calculation_mode=EV_CALC_PLANNED_CURRENT_DATES).reads_at_completion() is False


# ---------------------------------------------------- the ETC section of the dialog


def test_an_unset_tab_measures_exactly_what_cubi_measured_without_one() -> None:
    """The first consequence of p. 57 printing no starting value.

    A service wired with the tab, reading a row whose earned value cell was never written,
    produces the identical measurement to a service wired before this unit existed. The
    comparison is on the whole canonical payload, so a default that quietly chose another ETC
    method or re-dated a spread would fail here.
    """

    _, plain = _evm(None)
    _, shipped_tab = _evm(SHIPPED)
    _, never_written = _evm(defaults_policy=_policy(SHIPPED))
    unset = SQLiteAdministrationStore(sqlite3.connect(":memory:"))
    unset.initialize()
    _write_tab(unset, SCOPE, SHIPPED)
    unset.connection.execute(
        "UPDATE project_administration_preferences SET earned_value = ''"
        " WHERE tenant_id = ? AND project_id = ?",
        (SCOPE.tenant_id, SCOPE.project_id),
    )
    unset.connection.commit()
    _, blank_cell = _evm(defaults_policy=policy_from_administration_store(unset))

    measured = _measured(plain)
    assert _measured(shipped_tab) == measured
    assert _measured(never_written) == measured
    assert _measured(blank_cell) == measured
    assert measured["calculation_mode"] == EV_CALC_PLANNED_PLANNED_DATES
    values = _ev(measured)
    assert values["estimate_to_complete"] == Decimal("400")  # the stored remaining cost
    assert values["budget_at_completion"] == Decimal("1500")
    assert values["earned_value"] == Decimal("1000")
    assert values["performance_factor"] is None

    # A policy that answers the wrong type is a wiring fault, not a silent default.
    broken = P6EarnedValueDefaultsPolicy(lambda tenant_id, project_id: None)
    try:
        stored_defaults(broken, SCOPE.tenant_id, SCOPE.project_id)
    except P6EarnedValueDefaultsError as error:
        assert error.code == "INVALID_ADMIN_EARNED_VALUE_SETTINGS"
    else:
        raise AssertionError("a policy that answers nothing was accepted")


def test_the_etc_section_decides_the_method_a_call_that_names_none_measures_with() -> None:
    """p. 57's five ETC answers, reached through the stored tab rather than through a caller.

    Each expectation restates the printed formula - "ETC = PF * (Budget at Completion -
    Earned Value Cost), where PF = 1", "PF = 1/Cost Performance Index", and so on - using the
    amounts the same measurement reports, so the leg proves the method was *chosen* rather
    than that a number was copied. What the section does not own stays put: PV, EV and AC are
    identical across all five reads, and EAC/VAC keep their identities.
    """

    seen: dict[str, str] = {}
    for technique in EV_ETC_TECHNIQUES:
        method = ETC_METHOD_BY_TAB_TECHNIQUE[technique]
        _, service = _evm(
            _tab(
                etc_technique=technique,
                performance_factor=Decimal("2") if technique == "USER_PF" else None,
            )
        )
        payload = _measured(service)
        values = _ev(payload)
        assert payload["earned_value"]["etc_method"] == method, technique
        bac = values["budget_at_completion"]
        ev = values["earned_value"]
        ac = values["actual_cost"]
        cpi = values["cost_performance_index"]
        spi = values["schedule_performance_index"]
        etc = values["estimate_to_complete"]
        if method == ETC_REMAINING_COST:
            assert etc == Decimal("400"), technique
            assert values["performance_factor"] is None, technique
        elif method == ETC_PF_ONE:
            assert etc == bac - ev, technique
            assert values["performance_factor"] == Decimal("1"), technique
        elif method == ETC_PF_CPI:
            assert etc == (bac - ev) / cpi, technique
        elif method == ETC_PF_CPI_SPI:
            assert etc == (bac - ev) / (cpi * spi), technique
        else:
            assert etc == Decimal("2") * (bac - ev), technique
            assert values["performance_factor"] == Decimal("2"), technique
        assert values["estimate_at_completion"] == ac + etc, technique
        assert values["variance_at_completion"] == bac - (ac + etc), technique
        assert values["planned_value"] == Decimal("1500"), technique
        assert ev == Decimal("1000.0"), technique
        seen[method] = str(etc)
    assert len(set(seen.values())) == 5, seen

    # PF = with no factor is refused rather than answered with a factor of 1, and a factor the
    # core cannot use is refused before it is ever stored. p. 57 prints the instruction to
    # type one and no page prints the alternative.
    try:
        _tab(etc_technique="USER_PF").validate()
    except P6EarnedValueDefaultsError as error:
        assert error.code == "ADMIN_EV_PERFORMANCE_FACTOR_REQUIRED"
        assert error.field == "performance_factor"
    else:
        raise AssertionError("PF = with no factor was accepted")
    for bad in (Decimal("0"), Decimal("-1"), Decimal("NaN"), Decimal("Infinity"), "abc", True):
        try:
            EarnedValueDefaults.merged(
                SHIPPED, {"etc_technique": "USER_PF", "performance_factor": bad}
            )
        except P6EarnedValueDefaultsError as error:
            assert error.code == "INVALID_ADMIN_EARNED_VALUE_FACTOR", bad
        else:
            raise AssertionError(f"a factor of {bad!r} was accepted")
    # A technique outside the printed five is refused with its own field named; a field the
    # tab does not have is refused rather than dropped, so a typo cannot switch a method.
    for payload, code, field in (
        ({"performance_technique": "SOMETHING_ELSE"}, "UNSUPPORTED_ADMIN_EARNED_VALUE_TECHNIQUE", "performance_technique"),
        ({"etc_technique": 5}, "INVALID_ADMIN_EARNED_VALUE_TECHNIQUE", "etc_technique"),
        ({"calculation_mode": "whenever"}, "UNSUPPORTED_ADMIN_EARNED_VALUE_MODE", "calculation_mode"),
        ({"baseline_cost_of_money": "4"}, "UNKNOWN_ADMIN_EARNED_VALUE_FIELD", "baseline_cost_of_money"),
    ):
        try:
            EarnedValueDefaults.merged(SHIPPED, payload)
        except P6EarnedValueDefaultsError as error:
            assert error.code == code, (payload, error.code)
            assert error.field == field, (payload, error.field)
        else:
            raise AssertionError(f"{payload} was accepted")


def test_a_caller_that_names_a_method_keeps_its_own_answer() -> None:
    """The tab is a default, so an explicit measurement answer outranks it (p. 7, p. 57).

    A caller that names a method is not handed the tab's method, and - because the pairing of
    method and factor belongs to the dialog - not handed the tab's factor either. A caller
    that names PF = with no factor gets the core's refusal, which is what the shipped read
    model already answered.
    """

    _, service = _evm(_tab(etc_technique="PF_ONE"))
    mine = _ev(_measured(service, etc_method=ETC_PF_CPI_SPI))
    assert mine["planned_value"] is not None
    bac, ev = mine["budget_at_completion"], mine["earned_value"]
    assert mine["estimate_to_complete"] == (bac - ev) / (
        mine["cost_performance_index"] * mine["schedule_performance_index"]
    )
    theirs = _ev(_measured(service))
    assert theirs["estimate_to_complete"] == bac - ev  # the tab's own answer, same rows

    _, with_factor = _evm(_tab(etc_technique="USER_PF", performance_factor=Decimal("2")))
    explicit = _ev(
        _measured(with_factor, etc_method=ETC_USER_PF, performance_factor=Decimal("3"))
    )
    assert explicit["estimate_to_complete"] == Decimal("3") * (
        explicit["budget_at_completion"] - explicit["earned_value"]
    )
    assert explicit["performance_factor"] == Decimal("3")
    try:
        _measured(with_factor, etc_method=ETC_USER_PF)
    except Exception as error:  # the read model wraps the core's code
        assert "EARNED_VALUE_PERFORMANCE_FACTOR_REQUIRED" in str(error), error
    else:
        raise AssertionError("PF = reached the core with no factor at all")


# ------------------------------------------ the performance section, on a captured row


def test_the_performance_section_stamps_a_captured_row_that_named_none() -> None:
    """Step 3 of ch. 12 p. 7 is the default for the technique a row earns with.

    CUBI's ladder already puts the activity row under a WBS override and under an explicit
    caller (``evm_source._effective_technique``), so the tab's rung is what a captured row
    says when the capture named nothing. A technique in the request stays the caller's answer,
    and a stored value the core cannot measure falls back to the shipped stamp instead of
    writing a technique the read model would later refuse.
    """

    scope = capture_fixture.scope()
    harness = capture_fixture.Harness(sqlite3.connect(":memory:"), scope)
    harness.seed_activities("A")
    harness.assignment("A", "1000")
    plain = harness.service(capture_fixture.schedule(capture_fixture.fact("A")))
    assert isinstance(plain, P6BaselineCaptureService)
    assert plain.defaults_policy is None

    def stamped(
        tab: EarnedValueDefaults | None,
        label: str,
        *,
        policy: P6EarnedValueDefaultsPolicy | None = None,
        **request_overrides,
    ) -> list[str]:
        service = plain
        if tab is not None:
            service = dataclasses.replace(plain, defaults_policy=_policy(tab, scope))
        elif policy is not None:
            service = dataclasses.replace(plain, defaults_policy=policy)
        result = service.capture(
            scope,
            P6BaselineCaptureRequest(
                baseline_id=f"BL-{label}",
                name=f"Tab capture {label}",
                baseline_type="USER_SELECTED",
                currency="USD",
                **request_overrides,
            ),
        )
        return [row.earned_value_technique for row in result.rows]

    assert stamped(None, "PLAIN") == ["ACTIVITY_PERCENT_COMPLETE"]
    for technique in EV_PERFORMANCE_TECHNIQUES:
        assert stamped(_tab(performance_technique=technique), technique[:12]) == [technique], technique
    assert stamped(
        _tab(performance_technique="FIFTY_FIFTY"), "EXPLICIT", earned_value_technique="ZERO_HUNDRED"
    ) == ["ZERO_HUNDRED"]
    # Reachable only by construction: the write and the reader both refuse a technique the tab
    # does not print, so this is the guard for a row an older vocabulary left behind. The core
    # can measure its sixth technique, so a stored value it knows is honoured rather than
    # rewritten; a value the core cannot measure falls back to the technique the shipped capture
    # stamped, because a baseline row carrying an unknown technique cannot be measured at all.
    from_core = dataclasses.replace(EarnedValueDefaults.defaults())
    object.__setattr__(from_core, "performance_technique", "RESOURCE_CURVE")
    assert "RESOURCE_CURVE" in EVM_TECHNIQUES
    assert "RESOURCE_CURVE" not in EV_PERFORMANCE_TECHNIQUES
    assert EarnedValueDefaults.from_json('{"performance_technique":"RESOURCE_CURVE"}') == SHIPPED
    assert stamped(None, "FROMCORE", policy=_direct(from_core)) == ["RESOURCE_CURVE"]
    from_stranger = dataclasses.replace(EarnedValueDefaults.defaults())
    object.__setattr__(from_stranger, "performance_technique", "PERIOD_PROGRESS")
    assert stamped(None, "STRANGER", policy=_direct(from_stranger)) == [
        "ACTIVITY_PERCENT_COMPLETE"
    ]

    # The copy path the Update Baselines flow reads through takes the tab too, so a refreshed
    # baseline keeps the administrator's answer instead of reverting to the shipped one.
    copying = dataclasses.replace(
        plain, defaults_policy=_policy(_tab(performance_technique="WBS_MILESTONE"), scope)
    )
    rows = copying.current_baseline_rows(scope, baseline_id="BL-CURRENT")
    assert rows, "the copy path yielded no rows to check"
    assert {row.earned_value_technique for row in rows} == {"WBS_MILESTONE"}
    # And a service with no policy still copies the technique it always stamped.
    assert {
        row.earned_value_technique
        for row in plain.current_baseline_rows(scope, baseline_id="BL-CURRENT")
    } == {"ACTIVITY_PERCENT_COMPLETE"}


# -------------------------------------------------- the calculation section of the tab


def test_the_current_dates_answers_spread_on_the_activitys_own_window() -> None:
    """"The current dates options use the Start/Finish dates for an activity or resource
    assignment" (ch. 12 printed p. 7, G57530-01 printed p. 5).

    Activity A has been progressed and then slipped a fortnight past the window it was
    captured with, which is the state a status run leaves behind. Under the shipped answer the
    spread runs on the baseline window; under either current-dates answer the same row spreads
    across its own dates and says so, while the dates the payload reports stay the baseline's.
    A row whose own dates already are its baseline dates is unchanged in amount, and a row whose
    progress produced no finish is measured on its baseline window rather than dropped: the tab
    is a default, not a filter.
    """

    harness, service = _evm(None)
    current = harness.activities.get(SCOPE, "A")
    slipped = dataclasses.replace(current, expected_finish=date(2026, 11, 20))
    harness.activities.save(slipped, expected_revision=current.record_revision)
    assert harness.activities.get(SCOPE, "A").expected_finish == date(2026, 11, 20)

    planned = _measured(service)
    row = _rows(planned)["A"]
    assert (row["planned_start"], row["planned_finish"]) == ("2026-11-02", "2026-11-06")
    assert (row["spread_start"], row["spread_finish"]) == ("2026-11-02", "2026-11-06")
    assert row["planned_value_method"] == EVM_PV_METHOD_LINEAR_WORKING_DAYS
    assert row["planned_value"] == "1000"
    assert planned["calculation_mode"] == EV_CALC_PLANNED_PLANNED_DATES
    assert _ev(planned)["planned_value"] == Decimal("1500")

    on_current = _measured(
        dataclasses.replace(
            service, defaults_policy=_policy(_tab(calculation_mode=EV_CALC_PLANNED_CURRENT_DATES))
        )
    )
    moved = _rows(on_current)["A"]
    assert on_current["calculation_mode"] == EV_CALC_PLANNED_CURRENT_DATES
    assert moved["planned_value_method"] == EVM_PV_METHOD_LINEAR_WORKING_DAYS_CURRENT
    assert (moved["spread_start"], moved["spread_finish"]) == ("2026-11-02", "2026-11-20")
    # The window the row was captured with is still what the payload reports.
    assert (moved["planned_start"], moved["planned_finish"]) == ("2026-11-02", "2026-11-06")
    # A longer window means less of the budget is planned by the data date - the difference the
    # two answers exist to make, measured rather than asserted as a rule.
    assert moved["planned_value"] == "666.6666666666666666666666667"
    assert Decimal(moved["planned_value"]) < Decimal(row["planned_value"])
    assert _ev(on_current)["planned_value"] == Decimal("1166.666666666666666666666667")
    assert _ev(on_current)["schedule_performance_index"] == Decimal(
        "0.8571428571428571428571428569"
    )
    # B finished on the dates it was captured with, so its own window is its baseline window:
    # the answer renames the method and leaves the amount standing.
    same = _rows(on_current)["B"]
    assert same["planned_value_method"] == EVM_PV_METHOD_LINEAR_WORKING_DAYS_CURRENT
    assert (same["spread_start"], same["spread_finish"]) == ("2026-11-09", "2026-11-13")
    assert same["planned_value"] == "500"
    assert len(on_current["activities"]) == len(planned["activities"]) == 2
    # What the section does not own: the earning answer and the budget hold across the modes.
    assert _ev(on_current)["earned_value"] == _ev(planned)["earned_value"] == Decimal("1000.0")
    assert _ev(on_current)["budget_at_completion"] == Decimal("1500")
    assert {r["earned_value_technique"] for r in on_current["activities"]} == {
        "ACTIVITY_PERCENT_COMPLETE",
        "ZERO_HUNDRED",
    }

    at_completion = _measured(
        dataclasses.replace(
            service,
            defaults_policy=_policy(_tab(calculation_mode=EV_CALC_BASELINE_AT_COMPLETION_CURRENT)),
        )
    )
    assert at_completion["calculation_mode"] == EV_CALC_BASELINE_AT_COMPLETION_CURRENT
    assert (
        _rows(at_completion)["A"]["planned_value_method"] == EVM_PV_METHOD_AT_COMPLETION_CURRENT
    )
    assert (
        _rows(at_completion)["A"]["spread_start"],
        _rows(at_completion)["A"]["spread_finish"],
    ) == ("2026-11-02", "2026-11-20")
    assert _rows(at_completion)["B"]["planned_value_method"] == (
        EVM_PV_METHOD_AT_COMPLETION_CURRENT
    )
    # This answer names a quantity series, so the mode that separates it from "planned values
    # with current dates" is the series it reads, and the register says which one it used.


def test_a_stored_bucket_keeps_its_dates_under_every_answer() -> None:
    """The conservative reading of "planned values", recorded rather than assumed.

    Ch. 14 printed p. 18 of 61 makes a row's own period buckets the planned series, and a
    bucket's start and end are part of the stored fact, so no calculation answer slides one.
    The at-completion answer names a quantity series rather than a bucket series, and that is
    the one mode that ignores the buckets - which is what separates it from "planned values
    with current dates" on the same row.
    """

    buckets = (
        EarnedValuePVBucket(
            activity_id="A",
            period_start=date(2026, 11, 2),
            period_finish=date(2026, 11, 4),
            value=Decimal("400"),
        ),
        EarnedValuePVBucket(
            activity_id="A",
            period_start=date(2026, 11, 5),
            period_finish=date(2026, 11, 6),
            value=Decimal("600"),
        ),
    )
    settings = P6EarnedValueSettings(pv_buckets=buckets)
    _, service = _evm(None)
    planned = _rows(_measured(service, settings=settings))["A"]
    assert planned["planned_value_method"] == EVM_PV_METHOD_PERIOD_BUCKET
    assert planned["planned_value"] == "1000"

    for mode in (EV_CALC_PLANNED_PLANNED_DATES, EV_CALC_PLANNED_CURRENT_DATES):
        row = _rows(
            _measured(
                dataclasses.replace(service, defaults_policy=_policy(_tab(calculation_mode=mode))),
                settings=settings,
            )
        )["A"]
        # The stored buckets *are* the planned series, so the dates the mode names do not
        # reslice them; only the at-completion answer below reads a different quantity.
        assert row["planned_value_method"] == EVM_PV_METHOD_PERIOD_BUCKET, mode
        assert row["planned_value"] == "1000", mode

    at_completion = _rows(
        _measured(
            dataclasses.replace(
                service,
                defaults_policy=_policy(
                    _tab(calculation_mode=EV_CALC_BASELINE_AT_COMPLETION_CURRENT)
                ),
            ),
            settings=settings,
        )
    )["A"]
    assert at_completion["planned_value_method"] == EVM_PV_METHOD_AT_COMPLETION_CURRENT


# ------------------------------------------------------------- the served window


def _serve(tmp_path: Path):
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
    planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"]).session_id
    revision = next(
        int(item["revision"])
        for item in runtime.store.project_rows()
        if item["project_id"] == PROJECT
    )
    return runtime, admin, planner, revision


def _prefs(app, cookie: str) -> dict:
    status, body = _request(app, "GET", ADMIN_PREFS, cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


def _set_tab(app, cookie: str, earned_value, *, revision: int | None = None, full_row: bool = False):
    """Save the dialog with the Earned Value tab as given, and only that changed.

    The whole row is resent because the shipped client sends every section it painted; a
    partial ``earned_value`` payload measures the server's field-by-field merge instead.
    """

    current = _prefs(app, cookie)
    body = {
        "currency": current["currency"],
        "unit_of_measure": current["unit_of_measure"],
        "date_display": current["date_display"],
        "decimal_places": current["decimal_places"],
        "fiscal_year_start_month": current["fiscal_year_start_month"],
        "wbs_category_name": current["wbs_category_name"],
        "password_policy_enabled": current["password_policy_enabled"],
        "view_currency": current.get("view_currency", ""),
        "code_separator": current["code_separator"],
        "week_start_day": current["week_start_day"],
        "id_lengths": current["id_lengths"],
        "data_limits": current["data_limits"],
        "expected_revision": current["revision"] if revision is None else revision,
    }
    if full_row:
        merged = dict(current["earned_value"])
        merged.update(earned_value or {})
        body["earned_value"] = merged
    else:
        body["earned_value"] = earned_value
    status, raw = _request(app, "PUT", ADMIN_PREFS, body=body, cookie=cookie)
    return status, _json(raw)


def _capture(runtime, planner: str, revision: int, baseline_id: str) -> None:
    status, body = _request(
        runtime.app,
        "POST",
        f"{P6}/baselines/capture",
        body={
            "contract_version": "p6-baseline-capture-api.v1",
            "expected_revision": revision,
            "baseline_id": baseline_id,
            "name": f"Served tab {baseline_id}",
            "baseline_type": "PRIMARY",
            "currency": "USD",
        },
        cookie=planner,
    )
    assert status == 201, body[:600]


def _read_evm(app, cookie: str, baseline_id: str, **overrides):
    payload = {
        "contract_version": "p6-earned-value-read-model.v1",
        "baseline_id": baseline_id,
        "data_date": "2026-10-12",
        "currency": "USD",
    }
    payload.update(overrides)
    return _request(app, "POST", f"{P6}/earned-value", body=payload, cookie=cookie)


def _served_read(app, cookie: str, baseline_id: str, **overrides) -> dict:
    status, body = _read_evm(app, cookie, baseline_id, **overrides)
    assert status == 200, body[:600]
    return _json(body)


def test_the_served_dialog_changes_the_next_served_measurement(tmp_path: Path) -> None:
    """Admin, Admin Preferences, Earned Value tab, then the earned value read - served.

    One application object, no restart: the same captured baseline is measured before and
    after each save. The unset tab is the shipped measurement, which on this register cannot
    price an ETC at all (no stored remaining cost), and every section the write did not name
    is the section it left alone.
    """

    runtime, admin, planner, revision = _serve(tmp_path)
    try:
        SQLiteP6ExpenseRepository(runtime.connection).upsert(
            P6Expense(
                scope=BackendScope(PREVIEW_TENANT_ID, PROJECT, revision),
                expense_id="E-EVF-1",
                name="A130 budget",
                category="LABOR",
                activity_id=PRICED_ACTIVITY,
                planned_cost=PRICED_BUDGET,
                currency="USD",
            )
        )
        _capture(runtime, planner, revision, "BL-EVTAB")

        # The tab arrives named: the unset cell reads as the three values CUBI measured with,
        # and its labels are p. 57's own wording.
        prefs = _prefs(runtime.app, admin)
        assert prefs["earned_value"] == {
            "performance_technique": "ACTIVITY_PERCENT_COMPLETE",
            "etc_technique": "REMAINING_COST",
            "performance_factor": None,
            "calculation_mode": "PLANNED_VALUES_PLANNED_DATES",
        }
        assert prefs["earned_value_labels"] == {
            "performance_technique": "Activity % Complete",
            "etc_technique": "ETC = remaining cost for activity",
            "calculation_mode": "Budgeted or planned values with planned dates",
        }

        # The capture stamped the unset tab's technique on every row, and the shipped ETC
        # answer is still the one this register cannot price - today's behaviour, unchanged.
        refused_status, refused = _read_evm(runtime.app, planner, "BL-EVTAB")
        assert refused_status == 400, refused[:300]
        assert _json(refused)["code"] == "EARNED_VALUE_REMAINING_COST_REQUIRED", refused[:300]

        status, saved = _set_tab(runtime.app, admin, {"etc_technique": "PF_ONE"})
        assert status == 200, saved
        assert saved["earned_value"]["etc_technique"] == "PF_ONE"
        assert saved["earned_value_labels"]["etc_technique"] == (
            "ETC = PF * (Budget at Completion \u2013 Earned Value Cost), where PF = 1"
        )
        first = _served_read(runtime.app, planner, "BL-EVTAB")
        assert {row["earned_value_technique"] for row in first["activities"]} == {
            "ACTIVITY_PERCENT_COMPLETE"
        }
        values = _ev(first)
        assert values["estimate_to_complete"] == (
            values["budget_at_completion"] - values["earned_value"]
        )
        assert values["performance_factor"] == Decimal("1")
        assert first["earned_value"]["etc_method"] == ETC_PF_ONE

        status, saved = _set_tab(
            runtime.app,
            admin,
            {"etc_technique": "USER_PF", "performance_factor": "1.5"},
            full_row=True,
        )
        assert status == 200, saved
        assert saved["earned_value"]["performance_factor"] == "1.5"
        after = _served_read(runtime.app, planner, "BL-EVTAB")
        later = _ev(after)
        assert after["earned_value"]["etc_method"] == ETC_USER_PF
        assert later["estimate_to_complete"] == Decimal("1.5") * (
            later["budget_at_completion"] - later["earned_value"]
        )
        assert later["estimate_at_completion"] == later["actual_cost"] + later["estimate_to_complete"]
        assert later["variance_at_completion"] == (
            later["budget_at_completion"] - later["estimate_at_completion"]
        )
        # The sections this write did not name are the sections it kept.
        assert later["planned_value"] == values["planned_value"]
        assert later["earned_value"] == values["earned_value"]
        assert later["actual_cost"] == values["actual_cost"]
        assert json.dumps(after["wbs_rollups"], sort_keys=True) == json.dumps(
            first["wbs_rollups"], sort_keys=True
        )

        # Over HTTP too, a caller that names a method keeps its own answer and the tab's
        # factor stays in the dialog that typed it.
        named = _served_read(runtime.app, planner, "BL-EVTAB", etc_method=ETC_PF_ONE)
        assert named["earned_value"]["etc_method"] == ETC_PF_ONE
        assert named["earned_value"]["performance_factor"] == "1"
        assert _decimal(named["earned_value"]["estimate_to_complete"]) == (
            values["budget_at_completion"] - values["earned_value"]
        )

        # The refusals, served: the code names the control, the printed label comes with it,
        # and the row and the read are exactly what they were.
        stored = _prefs(runtime.app, admin)["earned_value"]
        assert stored == {
            "performance_technique": "ACTIVITY_PERCENT_COMPLETE",
            "etc_technique": "USER_PF",
            "performance_factor": "1.5",
            "calculation_mode": "PLANNED_VALUES_PLANNED_DATES",
        }
        for payload, code, label in (
            (
                {"performance_technique": "SOMETHING_ELSE"},
                "UNSUPPORTED_ADMIN_EARNED_VALUE_TECHNIQUE",
                "Technique for computing performance percent complete",
            ),
            (
                {"calculation_mode": "whenever"},
                "UNSUPPORTED_ADMIN_EARNED_VALUE_MODE",
                "When calculating earned value from a baseline use",
            ),
            (
                {"baseline_cost_of_money": "4"},
                "UNKNOWN_ADMIN_EARNED_VALUE_FIELD",
                "",
            ),
            (
                {"etc_technique": "PF_CPI"},
                "ADMIN_EV_PERFORMANCE_FACTOR_UNUSED",
                "PF",
            ),
            (
                {"etc_technique": "USER_PF", "performance_factor": None},
                "ADMIN_EV_PERFORMANCE_FACTOR_REQUIRED",
                "PF",
            ),
        ):
            status, refused = _set_tab(runtime.app, admin, payload)
            assert status == 400, (payload, status, refused)
            assert refused["code"] == code, (payload, refused)
            assert refused["details"]["label"] == label, (payload, refused["details"])
            assert _prefs(runtime.app, admin)["earned_value"] == stored, payload
            assert json.dumps(
                _served_read(runtime.app, planner, "BL-EVTAB"), sort_keys=True
            ) == json.dumps(after, sort_keys=True), payload

        # One section named, the others kept: the merge rule the other tabs follow, and the
        # reason the client sends the group whole.
        status, saved = _set_tab(runtime.app, admin, {"performance_technique": "FIFTY_FIFTY"})
        assert status == 200, saved
        assert saved["earned_value"] == {
            "performance_technique": "FIFTY_FIFTY",
            "etc_technique": "USER_PF",
            "performance_factor": "1.5",
            "calculation_mode": "PLANNED_VALUES_PLANNED_DATES",
        }
    finally:
        runtime.close()


def test_the_served_calculation_answer_moves_the_served_spread(tmp_path: Path) -> None:
    """The third section, measured on the served register rather than on a fixture.

    A130 is progressed and then slipped: its own finish moves a month past the baseline
    finish it was captured with. Under the shipped answer the planned value spreads on the
    baseline window; under "planned values with current dates" the same row spreads across
    its own dates and the amount changes; under "the baseline's At Completion values and
    current dates" the row says which quantity series it read. No row is lost, and returning
    the tab to the shipped answer reproduces the original payload byte for byte.
    """

    runtime, admin, planner, revision = _serve(tmp_path)
    try:
        SQLiteP6ExpenseRepository(runtime.connection).upsert(
            P6Expense(
                scope=BackendScope(PREVIEW_TENANT_ID, PROJECT, revision),
                expense_id="E-EVF-2",
                name="A130 budget",
                category="LABOR",
                activity_id=PRICED_ACTIVITY,
                planned_cost=PRICED_BUDGET,
                currency="USD",
            )
        )
        entries = _json(_request(runtime.app, "GET", f"{P6}/activities", cookie=planner)[1])[
            "activities"
        ]
        priced = next(
            entry["activity"]
            for entry in entries
            if entry["activity"]["activity_id"] == PRICED_ACTIVITY
        )
        # A slipped finish with no actual finish: the dates a status update leaves behind.
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{P6}/activities/{PRICED_ACTIVITY}",
            body={
                "contract_version": "p6-activity-master-api.v1",
                "expected_revision": priced["record_revision"],
                "expected_finish": "2026-11-16",
            },
            cookie=planner,
        )
        assert status == 200, body[:300]
        _capture(runtime, planner, revision, "BL-EVMODE")

        # A method this register can price, so the mode is the only thing being measured.
        assert _set_tab(runtime.app, admin, {"etc_technique": "PF_ONE"})[0] == 200
        planned = _served_read(runtime.app, planner, "BL-EVMODE")
        assert planned["calculation_mode"] == EV_CALC_PLANNED_PLANNED_DATES
        row = _rows(planned)[PRICED_ACTIVITY]
        assert row["planned_start"] == "2026-10-07"
        assert row["planned_finish"] == "2026-10-16"
        assert (row["spread_start"], row["spread_finish"]) == ("2026-10-07", "2026-10-16")
        assert row["planned_value_method"] == EVM_PV_METHOD_LINEAR_WORKING_DAYS
        assert all(
            entry["planned_value_method"] != EVM_PV_METHOD_LINEAR_WORKING_DAYS_CURRENT
            for entry in planned["activities"]
        )

        status, saved = _set_tab(runtime.app, admin, {"calculation_mode": EV_CALC_PLANNED_CURRENT_DATES})
        assert status == 200, saved
        assert saved["earned_value"]["calculation_mode"] == EV_CALC_PLANNED_CURRENT_DATES
        assert saved["earned_value"]["etc_technique"] == "PF_ONE"  # the merge, from the front
        current = _served_read(runtime.app, planner, "BL-EVMODE")
        assert current["calculation_mode"] == EV_CALC_PLANNED_CURRENT_DATES
        moved = _rows(current)[PRICED_ACTIVITY]
        assert moved["planned_value_method"] == EVM_PV_METHOD_LINEAR_WORKING_DAYS_CURRENT
        assert (moved["spread_start"], moved["spread_finish"]) == ("2026-10-07", "2026-11-16")
        # The window it was captured with is still what the payload reports, and a longer
        # window means less of the budget is planned by the data date.
        assert (moved["planned_start"], moved["planned_finish"]) == ("2026-10-07", "2026-10-16")
        assert Decimal(moved["planned_value"]) < Decimal(row["planned_value"])
        # Rows are regrouped, never gained or lost, and the amounts the mode does not own hold.
        assert len(current["activities"]) == len(planned["activities"])
        assert _ev(current)["earned_value"] == _ev(planned)["earned_value"]
        assert _ev(current)["actual_cost"] == _ev(planned)["actual_cost"]
        assert _ev(current)["budget_at_completion"] == _ev(planned)["budget_at_completion"]
        # A row the answer spread on its own dates is the slipped one, and a row the register
        # still spreads on its baseline dates says so rather than quietly moving: the whole
        # difference between the two answers, seen on a register nobody hand-seeded a window
        # for. A row whose own dates already are its baseline dates keeps its amount and only
        # records which answer ran, so the method name alone is never treated as a move.
        assert _rows(current)[PRICED_ACTIVITY]["spread_finish"] == "2026-11-16"
        assert _rows(current)[PRICED_ACTIVITY]["planned_finish"] == "2026-10-16"
        for entry in current["activities"]:
            if entry["planned_value_method"] == EVM_PV_METHOD_LINEAR_WORKING_DAYS:
                assert (entry["spread_start"], entry["spread_finish"]) == (
                    entry["planned_start"],
                    entry["planned_finish"],
                ), entry["activity_id"]

        status, saved = _set_tab(
            runtime.app, admin, {"calculation_mode": EV_CALC_BASELINE_AT_COMPLETION_CURRENT}
        )
        assert status == 200, saved
        at_completion = _served_read(runtime.app, planner, "BL-EVMODE")
        assert at_completion["calculation_mode"] == EV_CALC_BASELINE_AT_COMPLETION_CURRENT
        assert {
            entry["planned_value_method"] for entry in at_completion["activities"]
        } == {EVM_PV_METHOD_AT_COMPLETION_CURRENT}

        status, saved = _set_tab(
            runtime.app, admin, {"calculation_mode": EV_CALC_PLANNED_PLANNED_DATES}
        )
        assert status == 200, saved
        assert json.dumps(
            _served_read(runtime.app, planner, "BL-EVMODE"), sort_keys=True
        ) == json.dumps(planned, sort_keys=True)
    finally:
        runtime.close()


# ----------------------------------------------------------- the composed surfaces


def test_both_runtimes_hand_the_tab_to_both_surfaces() -> None:
    """Neither half is optional wiring: each runtime passes the policy to each service.

    The read model and the capture both read the tab live, and both runtimes name it in their
    own construction. A dropped argument would still serve today's numbers, which is exactly
    the silent failure this guard exists for - the same trap that let the Exception Site
    rebuild reset the summarization intervals behind the administrator's back.
    """

    for cls in (P6EarnedValueReadModelService, P6BaselineCaptureService):
        parameters = inspect.signature(cls.__init__).parameters
        assert "defaults_policy" in parameters, cls.__name__
        assert parameters["defaults_policy"].default is None, cls.__name__

    from construction_pm.deployment import production_runtime
    from construction_pm.preview import runtime as preview_runtime

    for module in (preview_runtime, production_runtime):
        source = inspect.getsource(module)
        assert "policy_from_administration_store as earned_value_policy_from_store" in source
        assert (
            source.count("defaults_policy=earned_value_policy_from_store(") == 2
        ), module.__name__

    from construction_pm import administration_application

    app_source = inspect.getsource(administration_application)
    assert app_source.count("earned_value=current.earned_value,") == 3, app_source.count(
        "earned_value=current.earned_value,"
    )
    # The Exception Site rebuild had to be given the summarization intervals too; three
    # carries of that field is what proves that fix stayed in.
    assert app_source.count("summarize_periods=current.summarize_periods,") == 3

    # The write path merges over the stored tab, not over the shipped defaults, and it keeps
    # its refusal above the blanket ValueError collapse.
    from construction_pm.http import project_lifecycle_routes

    route_source = inspect.getsource(project_lifecycle_routes)
    assert "earned_value=EarnedValueDefaults.merged(" in route_source
    assert "_stored_earned_value()," in route_source
    refusal = route_source.split("except P6EarnedValueDefaultsError as exc:", 1)
    assert len(refusal) == 2, "the route has no earned value refusal"
    # The tab's code reaches the client before the blanket collapse does, and it names the
    # control at fault with the printed label beside it.
    clause = "except P6EarnedValueDefaultsError as exc:" + refusal[1]
    assert "self._error(" in clause and "400," in clause
    assert "exc.code" in clause
    assert "EV_TAB_LABELS" in clause
    assert (
        clause.index("except P6EarnedValueDefaultsError as exc:")
        < clause.index("except (TypeError, ValueError, ArithmeticError):")
    )


def test_the_dialog_and_the_server_offer_the_same_choices() -> None:
    """One vocabulary on both sides, so a saved choice is always a painted choice.

    The client keeps its own lists because it renders them and the server keeps its because
    it stores them; this compares the two, label text included, so they cannot drift into two
    different dialogs.
    """

    source = (
        Path(__file__).resolve().parents[1]
        / "apps"
        / "web"
        / "src"
        / "workspace-administration.ts"
    ).read_text(encoding="utf-8")

    def listed(name: str) -> list[str]:
        marker = f"export const {name} = ["
        assert marker in source, name
        body = source.split(marker, 1)[1].split("] as const", 1)[0]
        return [
            line.strip().rstrip(",").strip('"')
            for line in body.splitlines()
            if line.strip().startswith('"')
        ]

    assert listed("EV_PERFORMANCE_TECHNIQUES") == list(EV_PERFORMANCE_TECHNIQUES)
    assert listed("EV_ETC_TECHNIQUES") == list(EV_ETC_TECHNIQUES)
    assert listed("EV_CALCULATION_MODES") == list(EV_CALCULATION_MODES)

    table = source.split("const EV_CHOICE_LABELS: Record<string, { en: string; fa: string }> = {", 1)
    assert len(table) == 2, "the client has no EV_CHOICE_LABELS table"
    body = table[1]
    for value, label in {
        **EV_PERFORMANCE_TECHNIQUE_LABELS,
        **EV_ETC_TECHNIQUE_LABELS,
        **EV_CALCULATION_MODE_LABELS,
    }.items():
        block = body.split(f"{value}: {{", 1)
        assert len(block) == 2, value
        assert block[1].split("}", 1)[0].count(f'en: "{label}"') == 1, (value, label)
        assert block[1].split("}", 1)[0].count("fa: ") == 1, value

    # The keys the route merges on, spelled the same way in the client's payload and in its
    # reader, and the three controls the tab paints.
    for key in ("performance_technique", "etc_technique", "performance_factor", "calculation_mode"):
        assert f"{key}:" in source, key
    for control in (
        "admin-ev-performance-technique",
        "admin-ev-etc-technique",
        "admin-ev-performance-factor",
        "admin-ev-calculation-mode",
    ):
        assert source.count(f'name="{control}"') == 1, control
    # The reader is called by the row reader, and the writer sends the group whole only when
    # the caller showed the tab - so a panel that paints without writing cannot pass.
    assert source.count("parseEarnedValueDefaults") >= 2
    assert source.count("earnedValue: parseEarnedValueDefaults(value.earned_value),") == 1
    assert source.count("earned_value: {") == 1
    assert source.count("input.earnedValue === undefined") == 1
    assert (
        source.count(
            "performance_factor: input.earnedValue.performanceFactor.trim() || null,"
        )
        == 1
    )


# --------------------------------------------------------------------- corpus check

REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINEERING_CORPUS = REPO_ROOT / "docs" / "reference" / "help" / "engineering-v26" / "pages.txt"
ADMINISTRATION_CORPUS = (
    REPO_ROOT / "docs" / "reference" / "help" / "administration-v26" / "pages.txt"
)


def _corpus_page(path: Path, chapter_pages: int, printed: int) -> str:
    """The chunk whose footer reads ``Page <printed> of <chapter_pages>``."""

    chunks = path.read_text(encoding="utf-8", errors="replace").split("\f")
    marker = f"Page {printed} of {chapter_pages}"
    hits = [i for i, chunk in enumerate(chunks) if marker in chunk]
    assert len(hits) == 1, f"{marker}: found in {len(hits)} chunks of {path.parent.name}"
    return " ".join(chunks[hits[0]].split())


def test_the_help_pages_this_unit_quotes_carry_its_sentences() -> None:
    """Every phrase this unit ships is on the page it cites, and nowhere near it.

    The label tables are the page's own wording, including the en dash the ETC formula
    prints and the lowercase phrases the Earned Value Calculation sentence is written in.
    Printed p. 56 (Duplicates) and p. 58 (Edit Cell Borders) are the neighbours: neither
    carries the tab, and p. 58 is where the per-project baseline Tip continues - the boundary
    this module states instead of owning.
    """

    assert ENGINEERING_CORPUS.exists(), ENGINEERING_CORPUS
    assert ADMINISTRATION_CORPUS.exists(), ADMINISTRATION_CORPUS

    procedure = "Define default earned value settings (P6 Professional Only)"
    steps = (
        "Click the Earned Value tab.",
        "In the Technique for Computing Performance Percent Complete section, select the "
        "default completion percentage method you want to use for computing earned-value "
        "percent complete when calculating an activity's earned value.",
        "In the Technique for Computing ETC section, select the default method for computing "
        "earned value estimate-to-complete you want to use when calculating an activity's "
        "Estimate to Complete (ETC) value.",
        "In the Earned Value Calculation section, choose how you want to calculate earned value.",
        "Choose to use the baseline's At Completion values and current dates, planned values "
        "with planned dates, or planned values with current dates when calculating earned "
        "value from a baseline.",
        "The current dates options use the Start/Finish dates for an activity or resource "
        "assignment.",
    )

    eng_p7 = _corpus_page(ENGINEERING_CORPUS, 49, 7)
    assert procedure in eng_p7, eng_p7[:300]
    for sentence in steps:
        assert sentence in eng_p7, sentence[:70]

    # G57530-01 carries the same procedure, word for word, on its own page 5 of 7.
    admin_p5 = _corpus_page(ADMINISTRATION_CORPUS, 7, 5)
    assert procedure in admin_p5, admin_p5[:300]
    for sentence in steps:
        assert sentence in admin_p5, sentence[:70]

    tab = _corpus_page(ENGINEERING_CORPUS, 187, 57)
    assert "Earned Value tab - Admin Preferences dialog box" in tab, tab[:200]
    assert (
        "The Earned Value tab enables you to specify default settings for calculating earned "
        "value." in tab
    ), tab[:300]
    assert "Technique for computing performance percent complete" in tab
    assert "Technique for computing Estimate To Complete (ETC)" in tab
    assert "Earned value calculation" in tab
    assert "When calculating earned value from a baseline use" in tab
    assert "If you choose this option, type a factor in the PF field." in tab

    # The five printed choices of each section, verbatim - and every label CUBI ships for a
    # stored value is one of them, so no dialog option and no stored key can go unnamed.
    for value, label in EV_PERFORMANCE_TECHNIQUE_LABELS.items():
        assert f"{label}:" in tab, (value, label)
    for value, label in EV_ETC_TECHNIQUE_LABELS.items():
        assert f"{label}:" in tab, (value, label)
    assert "ETC = PF * (Budget at Completion \u2013 Earned Value Cost), where PF = 1:" in tab
    for value, label in EV_CALCULATION_MODE_LABELS.items():
        # The page writes these three answers lowercase inside one sentence, so the match is
        # made case-insensitively, and the label set is checked against the stored keys.
        assert label.lower() in tab.lower(), (value, label)
    assert set(EV_CALCULATION_MODE_LABELS) == set(EV_CALCULATION_MODES)
    assert set(EV_PERFORMANCE_TECHNIQUE_LABELS) == set(EV_PERFORMANCE_TECHNIQUES)
    assert set(EV_ETC_TECHNIQUE_LABELS) == set(EV_ETC_TECHNIQUES)
    assert len(set(EV_PERFORMANCE_TECHNIQUE_LABELS.values())) == 5
    assert len(set(EV_ETC_TECHNIQUE_LABELS.values())) == 5
    assert len(set(EV_CALCULATION_MODE_LABELS.values())) == 3
    # Nothing else in the tab's vocabulary is offered: the core's sixth technique is reachable
    # only from a WBS setting or an explicit caller, so it is not a dialog choice.
    assert "RESOURCE_CURVE" not in set(EV_PERFORMANCE_TECHNIQUES)
    assert "Resource Curve" not in tab

    before = _corpus_page(ENGINEERING_CORPUS, 187, 56)
    assert "Duplicates dialog box" in before, before[:200]
    assert "Earned Value tab" not in before
    assert "type a factor in the PF field" not in before
    after = _corpus_page(ENGINEERING_CORPUS, 187, 58)
    assert "Edit Cell Borders dialog box" in after, after[:200]
    assert "Earned Value tab - Admin Preferences" not in after
    assert "type a factor in the PF field" not in after
    # The Tip's other half, stated here as a boundary: the baseline a project measures on is
    # per-project state, which this tab neither stores nor reads.
    assert (
        "A preference setting (Project Details, Settings tab) controls, per project, the "
        "baseline that is used to calculate earned value" in after
    ), after[:300]
