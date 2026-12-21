"""CB-17 Tools > Summarize: the rollup math, the register it writes, and the route the dialog calls.

Help G57535-02 documents the command three times over, and this file pins each of those sentences
against real code rather than a description of it:

* ``pages.txt:2179-2181`` — Alt-T, Z with the O / A fly-outs, so ``scope`` selects Open Projects or
  All Projects and a run covers exactly the projects that choice names;
* ``pages.txt:23396-23420`` — "roll up and save resource quantity, cost, and/or custom user field
  information starting at an EPS node or from a specific WBS level", so the numbers are the roll of a
  node's whole subtree, ``summarize_to_wbs_level`` is a ceiling, and ``starting_wbs_id`` narrows the
  run to one branch;
* the same passage's "saves the new summary values to the project database, overwriting any previously
  calculated summary values", plus Project Details > Settings' "Summarize to WBS Level" and "Last
  Summarized On", so the register is replaced (not appended), is CAS-guarded, and stamps the instant;
* ch. 11 printed p. 10 of 31's notes on the Admin, Preferences section the same command reads —
  "the previously existing summary activity and resource spreads are not removed; you must remove
  them manually", and "If no financial period calendars are defined, you can select the 'By
  financial period' option but data will not be summarized by financial period" — so a mode that
  lands nothing neither writes nor deletes, and the marks an administrator saved over the
  Administration route decide what the summarize route stores.

The route tests run over the production composition with every boundary the rollup reads persisted in
one SQLite connection, the same shape ``tests/test_level_resources.py`` uses, so the values asserted
below are what a real dialog would read back after a real run. The section is saved through Admin,
Preferences' own route in ``test_the_marks_the_administration_dialog_saves_change_what_the_run_stores``,
so the two dialogs are proved to share one row rather than one behaviour each.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO

import pytest

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.administration_api import AdministrationAPI
from construction_pm.administration_application import AdministrationApplicationService
from construction_pm.administration_persistence import SQLiteAdministrationStore
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.calendar_exception_repository import SQLiteCalendarExceptionRepository
from construction_pm.calendar_snapshot_repository import SQLiteCalendarSnapshotRepository
from construction_pm.calendar_work_hours_repository import SQLiteCalendarWorkHourRepository
from construction_pm.calendar_master_repository import SQLiteCalendarMasterRepository
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    P6ResourceAssignmentPeriodValue,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_financial_period_api import P6FinancialPeriodAPI
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodApplicationService,
    SQLiteP6FinancialPeriodRepository,
)
from construction_pm.p6_resource_read_api import P6ResourceReadAPI
from construction_pm.p6_resource_spread_repository import (
    P6ResourceSpreadApplicationService,
    SQLiteP6ResourceSpreadRepository,
)
from construction_pm.p6_summarize_periods import SummarizePeriods
from construction_pm.privilege_gates import route_privilege
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.summarize import (
    SUMMARIZE_CONTRACT,
    SUMMARIZE_CATALOGUE_KIND,
    SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS,
    SUMMARIZE_NOTE_PROJECT_BASELINE_UNASSIGNED,
    SUMMARIZE_NOTE_BOTH_MODES_CLEARED,
    SUMMARIZE_NOTE_FINANCIAL_PERIODS_EMPTY,
    SUMMARIZE_RESULT_KIND,
    SUMMARIZE_SCOPES,
    build_summarize_catalogue,
    rollup_project,
    summarize_request_from_payload,
)
from construction_pm.summarize_persistence import (
    ProjectSummaryError,
    SQLiteProjectSummaryStore,
)
from construction_pm.wbs_master_repository import SQLiteWBSMasterRepository, WBSParentKind, WBSMaster
from construction_pm.p6_baseline_activity_api import P6BaselineActivityAPI
from construction_pm.p6_baseline_activity_repository import (
    P6BaselineActivity,
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_assignment import (
    BASELINE_ROLE_PROJECT,
    BASELINE_SOURCE_BASELINE,
    BASELINE_SOURCE_CURRENT_PROJECT,
    P6BaselineAssignmentService,
    SQLiteP6BaselineRoleAssignmentRepository,
)
from construction_pm.p6_baseline_assignment_api import P6BaselineAssignmentAPI
from construction_pm.p6_baseline_repository import P6Baseline, SQLiteP6BaselineRepository
from construction_pm.p6_current_activity_value_repository import (
    P6CurrentActivityApplicationService,
    P6CurrentActivityValue,
    SQLiteP6CurrentActivityRepository,
)

PROJECT = "p1"
OTHER = "p2"
TENANT = "t1"
REVISION = 2
NOW = datetime(2026, 10, 22, 12, 0, tzinfo=timezone.utc)
SUMMARIZE = f"/api/projects/{PROJECT}/p6/summarize"
STAMP = NOW.isoformat().replace("+00:00", "Z")


def _wbs_rows(triples):
    """``(wbs_id, parent, kind)`` as the DTO rows ``P6WBSMasterAPI.list`` publishes."""
    return [
        {
            "contract_version": "p6-wbs-master-api.v1",
            "kind": "p6_wbs_master",
            "wbs": {
                "wbs_id": node,
                "parent_kind": kind.value,
                "parent_wbs_id": parent,
                "code": node,
                "name": f"Node {node}",
                "record_revision": 0,
            },
        }
        for node, parent, kind in triples
    ]


def _activity_rows(pairs):
    return [
        {"kind": "p6_activity_master", "activity": {"activity_id": activity, "wbs_id": node}}
        for activity, node in pairs
    ]


def _assignment_rows(rows):
    return [
        {"kind": "resource_assignment", "assignment": {"activity_id": activity, **values}}
        for activity, values in rows
    ]


# --- the rollup math (pages.txt:23396-23420) -------------------------------------------------------


def test_branch_node_is_the_roll_of_its_whole_subtree():
    wbs = _wbs_rows(
        [
            ("1", None, WBSParentKind.PROJECT),
            ("1.1", "1", WBSParentKind.WBS),
            ("1.1.1", "1.1", WBSParentKind.WBS),
        ]
    )
    activities = _activity_rows([("A-LEAF", "1.1.1")])
    assignments = _assignment_rows([("A-LEAF", {"units": "15", "planned_cost": "150.5"})])
    rows = {row["wbs_id"]: row for row in rollup_project(wbs_rows=wbs, activity_rows=activities, assignment_rows=assignments)}
    assert rows["1"]["units"] == Decimal("15")
    assert rows["1"]["planned_cost"] == Decimal("150.5")
    assert rows["1"]["descendant_activity_count"] == 1
    assert rows["1.1"]["units"] == Decimal("15")
    assert rows["1.1.1"]["units"] == Decimal("15")
    assert rows["1"]["level"] == 1
    assert rows["1.1.1"]["level"] == 3


def test_missing_value_stays_missing_instead_of_becoming_zero():
    wbs = _wbs_rows([("1", None, WBSParentKind.PROJECT), ("1.1", "1", WBSParentKind.WBS)])
    rows = {
        row["wbs_id"]: row
        for row in rollup_project(
            wbs_rows=wbs,
            activity_rows=_activity_rows([("A-1", "1.1")]),
            assignment_rows=_assignment_rows([("A-1", {"units": "4", "actual_cost": "junk"})]),
        )
    }
    assert rows["1.1"]["units"] == Decimal("4")
    # An unparseable stored value is treated as absent, never as a fabricated 0.
    assert rows["1.1"]["actual_cost"] is None
    assert rows["1"]["actual_cost"] is None


def test_a_node_with_no_costed_assignment_reports_no_currency_and_no_total():
    wbs = _wbs_rows([("1", None, WBSParentKind.PROJECT)])
    rows = rollup_project(wbs_rows=wbs, activity_rows=_activity_rows([("A-1", "1")]), assignment_rows=())
    assert rows[0]["planned_cost"] is None
    assert rows[0]["currency"] is None
    assert rows[0]["currency_mixed"] is False


def test_mixed_currencies_are_flagged_instead_of_added_together():
    wbs = _wbs_rows([("1", None, WBSParentKind.PROJECT)])
    rows = rollup_project(
        wbs_rows=wbs,
        activity_rows=_activity_rows([("A-1", "1"), ("A-2", "1")]),
        assignment_rows=_assignment_rows(
            [("A-1", {"planned_cost": "10", "currency": "USD"}), ("A-2", {"planned_cost": "5", "currency": "EUR"})]
        ),
    )
    assert rows[0]["currency"] is None
    assert rows[0]["currency_mixed"] is True
    assert rows[0]["planned_cost"] == Decimal("15")


def test_summarize_to_wbs_level_is_a_ceiling_and_drops_deeper_rows():
    wbs = _wbs_rows(
        [
            ("1", None, WBSParentKind.PROJECT),
            ("1.1", "1", WBSParentKind.WBS),
            ("1.1.1", "1.1", WBSParentKind.WBS),
        ]
    )
    rows = rollup_project(
        wbs_rows=wbs,
        activity_rows=_activity_rows([("A-1", "1.1.1")]),
        assignment_rows=_assignment_rows([("A-1", {"units": "8"})]),
        summarize_to_wbs_level=2,
    )
    assert [row["wbs_id"] for row in rows] == ["1", "1.1"]
    # The roll is of the subtree, so the ceiling still carries the leaf's work.
    assert rows[1]["units"] == Decimal("8")


def test_starting_wbs_id_narrows_the_run_to_one_branch():
    wbs = _wbs_rows(
        [
            ("1", None, WBSParentKind.PROJECT),
            ("1.1", "1", WBSParentKind.WBS),
            ("1.2", "1", WBSParentKind.WBS),
        ]
    )
    rows = rollup_project(
        wbs_rows=wbs,
        activity_rows=_activity_rows([("A-1", "1.1"), ("A-2", "1.2")]),
        assignment_rows=_assignment_rows([("A-1", {"units": "3"}), ("A-2", {"units": "9"})]),
        starting_wbs_id="1.1",
    )
    assert [row["wbs_id"] for row in rows] == ["1.1"]
    assert rows[0]["units"] == Decimal("3")


def test_an_unknown_starting_node_is_refused_not_ignored():
    wbs = _wbs_rows([("1", None, WBSParentKind.PROJECT)])
    with pytest.raises(ValueError) as exc:
        rollup_project(wbs_rows=wbs, activity_rows=(), assignment_rows=(), starting_wbs_id="1.9")
    assert str(exc.value) == "SUMMARIZE_STARTING_WBS_NOT_FOUND"


def test_a_self_parented_tree_is_refused_instead_of_looping():
    wbs = _wbs_rows([("1", "1", WBSParentKind.WBS)])
    with pytest.raises(ValueError) as exc:
        rollup_project(wbs_rows=wbs, activity_rows=(), assignment_rows=())
    assert str(exc.value) == "SUMMARIZE_WBS_CYCLE"


def test_an_empty_tree_rolls_to_nothing():
    assert rollup_project(wbs_rows=[], activity_rows=[], assignment_rows=[]) == []


# --- the register (Help's "overwriting any previously calculated summary values") ------------------


def _store_fixture():
    connection = sqlite3.connect(":memory:")
    store = SQLiteProjectSummaryStore(connection)
    store.initialize()
    return connection, store


def _row(node, level, **values):
    row = {
        "wbs_id": node,
        "level": level,
        "units": None,
        "actual_units": None,
        "remaining_units": None,
        "planned_cost": None,
        "actual_cost": None,
        "remaining_cost": None,
        "currency": None,
        "currency_mixed": False,
        "descendant_activity_count": 0,
    }
    row.update(values)
    return row


def test_register_replaces_the_previous_roll_and_moves_last_summarized_on():
    connection, store = _store_fixture()
    moment = NOW
    saved = store.replace_rows(
        tenant_id=TENANT,
        project_id=PROJECT,
        rows=[_row("1", 1, units=Decimal("10")), _row("1.1", 2, units=Decimal("10"))],
        summarized_at=moment,
    )
    assert saved["rows_written"] == 2
    assert saved["record_revision"] == 1
    assert saved["summarized_at"] == "2026-10-22T12:00:00Z"
    later = moment + timedelta(hours=1)
    store.replace_rows(
        tenant_id=TENANT,
        project_id=PROJECT,
        rows=[_row("1", 1, units=Decimal("7"))],
        summarized_at=later,
        summarize_to_wbs_level=1,
    )
    rows = store.list_rows(tenant_id=TENANT, project_id=PROJECT)
    # Overwriting, not appending: the node the second run left out is gone.
    assert [row["wbs_id"] for row in rows] == ["1"]
    assert rows[0]["units"] == "7"
    assert rows[0]["summarized_at"] == "2026-10-22T13:00:00Z"
    state = store.get_state(tenant_id=TENANT, project_id=PROJECT)
    assert state["last_summarized_on"] == "2026-10-22T13:00:00Z"
    assert state["summarize_to_wbs_level"] == 1
    assert state["record_revision"] == 2
    connection.close()


def test_a_stale_expected_revision_leaves_the_register_untouched():
    connection, store = _store_fixture()
    store.replace_rows(
        tenant_id=TENANT, project_id=PROJECT, rows=[_row("1", 1, units=Decimal("5"))], summarized_at=NOW
    )
    with pytest.raises(ProjectSummaryError) as exc:
        store.replace_rows(
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=[_row("1", 1, units=Decimal("999"))],
            summarized_at=NOW + timedelta(hours=2),
            expected_revision=7,
        )
    assert exc.value.code == "SUMMARIZE_REVISION_CONFLICT"
    assert store.list_rows(tenant_id=TENANT, project_id=PROJECT)[0]["units"] == "5"
    assert store.get_state(tenant_id=TENANT, project_id=PROJECT)["last_summarized_on"] == "2026-10-22T12:00:00Z"
    connection.close()


def test_a_duplicated_wbs_row_in_one_run_is_refused():
    connection, store = _store_fixture()
    with pytest.raises(ProjectSummaryError) as exc:
        store.replace_rows(
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=[_row("1", 1), _row("1", 1)],
            summarized_at=NOW,
        )
    assert exc.value.code == "DUPLICATE_WBS_ROW"
    assert store.list_rows(tenant_id=TENANT, project_id=PROJECT) == ()
    connection.close()


def test_save_state_carries_its_own_compare_and_set():
    connection, store = _store_fixture()
    saved = store.save_state(tenant_id=TENANT, project_id=PROJECT, summarize_to_wbs_level=3)
    assert saved["record_revision"] == 1
    with pytest.raises(ProjectSummaryError) as exc:
        store.save_state(
            tenant_id=TENANT, project_id=PROJECT, summarize_to_wbs_level=4, expected_revision=9
        )
    assert exc.value.code == "SUMMARIZE_REVISION_CONFLICT"
    assert store.get_state(tenant_id=TENANT, project_id=PROJECT)["summarize_to_wbs_level"] == 3
    connection.close()


def test_a_ceiling_below_one_is_refused_before_anything_is_stored():
    connection, store = _store_fixture()
    with pytest.raises(ProjectSummaryError) as exc:
        store.replace_rows(
            tenant_id=TENANT,
            project_id=PROJECT,
            rows=[_row("1", 0)],
            summarized_at=NOW,
        )
    assert exc.value.code == "INVALID_WBS_LEVEL"
    connection.close()


def test_the_store_never_touchs_another_projects_rows():
    connection, store = _store_fixture()
    store.replace_rows(tenant_id=TENANT, project_id=PROJECT, rows=[_row("1", 1, units=Decimal("3"))], summarized_at=NOW)
    store.replace_rows(tenant_id=TENANT, project_id=OTHER, rows=[_row("9", 1, units=Decimal("4"))], summarized_at=NOW)
    assert [row["wbs_id"] for row in store.list_rows(tenant_id=TENANT, project_id=PROJECT)] == ["1"]
    assert [row["wbs_id"] for row in store.list_rows(tenant_id=TENANT, project_id=OTHER)] == ["9"]
    connection.close()


# --- the dialog's request body ---------------------------------------------------------------------


def test_request_defaults_to_helps_open_projects_choice():
    assert summarize_request_from_payload({})["scope"] == "open_projects"
    assert summarize_request_from_payload({"scope": "all_projects"})["scope"] == "all_projects"


def test_a_typo_in_the_body_refuses_instead_of_widening_the_run():
    with pytest.raises(ValueError) as exc:
        summarize_request_from_payload({"scpe": "all_projects"})
    assert str(exc.value) == "SUMMARIZE_REQUEST_UNKNOWN_FIELDS"


def test_an_unknown_scope_or_ceiling_is_refused():
    with pytest.raises(ValueError) as scope_exc:
        summarize_request_from_payload({"scope": "summary_only_projects"})
    assert str(scope_exc.value) == "SUMMARIZE_SCOPE_INVALID"
    with pytest.raises(ValueError) as level_exc:
        summarize_request_from_payload({"summarize_to_wbs_level": 0})
    assert str(level_exc.value) == "SUMMARIZE_WBS_LEVEL_INVALID"


def test_a_foreign_contract_version_is_refused():
    with pytest.raises(ValueError) as exc:
        summarize_request_from_payload({"contract_version": "p6-summarize.v2"})
    assert str(exc.value) == "SUMMARIZE_CONTRACT_VERSION_UNSUPPORTED"


def test_catalogue_publishes_the_unavailable_help_behaviours():
    catalogue = build_summarize_catalogue(
        scope={"tenant_id": TENANT, "project_id": PROJECT, "revision": REVISION},
        project_state={"summarize_to_wbs_level": 2, "last_summarized_on": None, "record_revision": 0},
        wbs_nodes=_wbs_rows([("1", None, WBSParentKind.PROJECT), ("1.1", "1", WBSParentKind.WBS)]),
        stored_rows=(),
        projects=[{"project_id": PROJECT, "name": "One"}, {"project_id": OTHER, "name": "Two"}],
    )
    assert catalogue["contract_version"] == SUMMARIZE_CONTRACT
    assert catalogue["kind"] == SUMMARIZE_CATALOGUE_KIND
    assert catalogue["scopes"] == list(SUMMARIZE_SCOPES)
    assert [node["wbs_id"] for node in catalogue["wbs"]] == ["1", "1.1"]
    assert catalogue["wbs"][1]["level"] == 2
    assert catalogue["project"]["summarize_to_wbs_level"] == 2
    assert [project["project_id"] for project in catalogue["projects"]] == [PROJECT, OTHER]
    # Two Help behaviours stay out of reach and are stated, not hidden. Financial periods left this
    # list when the run started honouring the stored section; see the pin below.
    names = {item["help_name"] for item in catalogue["unsupported"]}
    assert names == {"Custom User Field", "Summary-only projects"}
    # Ch. 14 printed p. 108's four controls are published with the page's own labels, so the dialog
    # renders the Help's words, and an untouched section reads as By calendar marked at month.
    periods = catalogue["summarize_periods"]
    assert periods["labels"] == {
        "by_calendar": "By calendar",
        "wbs_interval": "WBS Level",
        "resource_interval": "Resource/Role Assignment Level",
        "by_financial_period": "By financial period",
    }
    assert (
        periods["by_calendar"],
        periods["by_financial_period"],
        periods["wbs_interval"],
        periods["resource_interval"],
        periods["modes"],
    ) == (True, False, "month", "month", ["calendar"])
    assert periods["intervals"] == ["day", "week", "month", "year"]
    assert catalogue["spreads"] == []
    assert catalogue["spreads_truncated"] is False


def test_catalogue_carries_the_stored_section_and_the_stored_spreads():
    catalogue = build_summarize_catalogue(
        scope={"tenant_id": TENANT, "project_id": PROJECT, "revision": REVISION},
        project_state={"summarize_to_wbs_level": 2, "last_summarized_on": None, "record_revision": 3},
        wbs_nodes=_wbs_rows([("1", None, WBSParentKind.PROJECT)]),
        stored_rows=(),
        projects=[{"project_id": PROJECT, "name": "One"}],
        summarize_periods=SummarizePeriods(
            by_calendar=False, wbs_interval="week", resource_interval="month", by_financial_period=True
        ),
        spreads=[{"mode": "financial", "subject_kind": "wbs", "subject_id": "1", "period_key": "FP-1"}],
        spreads_truncated=True,
    )
    periods = catalogue["summarize_periods"]
    assert (periods["by_calendar"], periods["modes"]) == (False, ["financial"])
    assert (periods["wbs_interval"], periods["resource_interval"]) == ("week", "month")
    assert [row["period_key"] for row in catalogue["spreads"]] == ["FP-1"]
    assert catalogue["spreads_truncated"] is True
    # The financial option is applied now, so it may not stay on the unavailable list.
    assert "Summarize by financial period" not in {item["help_name"] for item in catalogue["unsupported"]}
    assert [
        item["field"] for item in catalogue["fields"] if item["field"] == "financial_periods"
    ] == ["financial_periods"]
    assert next(
        item for item in catalogue["fields"] if item["field"] == "financial_periods"
    )["engine_applied"] is True


# --- the route over the composed production app ----------------------------------------------------


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    """Two open projects, the shape the Open Projects / All Projects fly-out needs."""

    def __init__(self) -> None:
        self.by_id = {
            PROJECT: ProjectSummary(PROJECT, TENANT, "CB-17 Summarize One", REVISION),
            OTHER: ProjectSummary(OTHER, TENANT, "CB-17 Summarize Two", REVISION),
        }

    def list_for_user(self, tenant_id: str, user_id: str):
        return tuple(self.by_id.values())

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        return self.by_id.get(project_id)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        self.by_id[project_id] = ProjectSummary(project_id, tenant_id, name, REVISION)
        return self.by_id[project_id]

    def record_defaults_application_for_user(self, *args, **kwargs):
        return None


def _fixture(
    *,
    administration: bool = False,
    financial: bool = False,
    baseline: bool = False,
    assignment_read: bool = True,
    connection: sqlite3.Connection | None = None,
    administration_api: object | None = None,
    audit_recorder: object | None = None,
):
    owns_connection = connection is None
    if owns_connection:
        # A second app has to be able to sit on one database: the claim that an unread Project
        # Baseline slot leaves the stored roll standing is only testable against a register that an
        # earlier run filled.
        connection = sqlite3.connect(":memory:")
    policy = default_project_policy()
    session = AuthenticatedSession(
        "s1", "u1", TENANT, frozenset({"project_admin"}), NOW + timedelta(hours=1)
    )
    lifecycle = ProjectLifecycleAPI(
        ProjectLifecycleService(Sessions(session), Projects(), policy)
    )
    activity_repo = SQLiteActivityMasterRepository(connection)
    wbs_repo = SQLiteWBSMasterRepository(connection)
    if owns_connection:
        # An app handed a live database reads the tree that is already there; re-saving it would
        # collide with the stored record revision, which is the repository refusing correctly.
        for project_id in (PROJECT, OTHER):
            scope = BackendScope(TENANT, project_id, REVISION)
            wbs_repo.save(WBSMaster(scope, "1", WBSParentKind.PROJECT, None, "1", "Project Root", 0))
            wbs_repo.save(WBSMaster(scope, "1.1", WBSParentKind.WBS, "1", "1.1", "Design", 1))
            wbs_repo.save(WBSMaster(scope, "1.1.1", WBSParentKind.WBS, "1.1", "1.1.1", "Build", 2))
    assignments = SQLiteP6ResourceAssignmentRepository(connection)
    periods = SQLiteP6ResourceAssignmentPeriodRepository(connection)
    spreads = SQLiteP6ResourceSpreadRepository(connection)
    resource_read_api = P6ResourceReadAPI(
        P6ResourceAssignmentApplicationService(assignments, SQLiteTransactionManager(connection)),
        P6ResourceAssignmentPeriodApplicationService(periods, SQLiteTransactionManager(connection)),
        P6ResourceSpreadApplicationService(spreads, SQLiteTransactionManager(connection)),
        policy,
    )
    extra: dict[str, object] = {}
    admin_store = None
    if administration:
        # Ch. 11 printed p. 9 puts the section in Admin, Preferences, and the summarize run reads
        # it through that dialog's own API — the same object the composed deployment mounts.
        admin_store = SQLiteAdministrationStore(connection)
        admin_store.initialize()
        extra["administration_api"] = AdministrationAPI(
            AdministrationApplicationService(
                admin_store, policy, SQLiteTransactionManager(connection)
            )
        )
    if administration_api is not None:
        # A witness that needs the matrix's answer, not the real one: the deployment's own
        # ``mutation_gate`` is what refuses a profile that lacks the box, so replacing it is how the
        # refusal is exercised over the route rather than asserted about a rule. The caller's object is
        # normally a thin holder over the API built just above, so the reads stay the deployment's own.
        extra["administration_api"] = administration_api
    if audit_recorder is not None:
        extra["central_audit_recorder"] = audit_recorder
    if financial:
        # Ch. 11 printed p. 9's financial mode is bounded to "the range of financial periods defined
        # in the Financial Periods dictionary", so the dictionary arrives through its own API.
        financial_repo = SQLiteP6FinancialPeriodRepository(connection)
        extra["p6_financial_period_api"] = P6FinancialPeriodAPI(
            P6FinancialPeriodApplicationService(
                financial_repo, SQLiteTransactionManager(connection)
            ),
            policy,
        )
    assignment_service = None
    baseline_store = None
    baseline_activity_store = None
    current_store = None
    if baseline:
        # Ch. 11 printed p. 11 of 31 (register p. 434) makes the Project Baseline field an input to this
        # same command, so the route test mounts the three reads the deployed composition gives it — the
        # role-assignment register, the snapshot activity read, and the current-project source — each over
        # the same SQLite connection that already holds the WBS. Nothing below is a stand-in that only
        # answers what the test pre-ordains: the roll's numbers come out of these repositories.
        baseline_store = SQLiteP6BaselineRepository(connection)
        baseline_activity_store = SQLiteP6BaselineActivityRepository(connection)
        current_store = SQLiteP6CurrentActivityRepository(connection)
        assignment_service = P6BaselineAssignmentService(
            repository=SQLiteP6BaselineRoleAssignmentRepository(connection),
            baseline_repository=baseline_store,
            baseline_activity_repository=baseline_activity_store,
            transaction_manager=SQLiteTransactionManager(connection),
            clock=lambda: STAMP,
        )
        extra["p6_baseline_activity_api"] = P6BaselineActivityAPI(
            baseline_activity_store, baseline_store, policy
        )
        if not assignment_read:
            # The refusal has to come from the API's own guard, not from a stubbed method, so that the
            # route's unread branch is exercised by the exception a real denial raises.
            policy_for_assignment = type(
                "DenyAll", (), {"is_allowed": lambda self, context, permission: False}
            )()
        else:
            policy_for_assignment = policy
        extra["p6_baseline_assignment_api"] = P6BaselineAssignmentAPI(
            assignment_service, policy_for_assignment
        )
        extra["p6_baseline_current_source"] = P6CurrentActivityApplicationService(
            current_store, SQLiteTransactionManager(connection)
        )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle,
        # The summarize slice reads no schedule snapshot, but the production composition requires
        # the schedule boundaries it always mounts, so they are here empty rather than invented.
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(connection),
        calculation_context_repository=SQLiteCalculationContextRepository(connection),
        calendar_registry_factory=lambda: CalendarResolverRegistry(),
        authorization_policy=policy,
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        activity_master_repository=activity_repo,
        wbs_master_repository=wbs_repo,
        resource_read_api=resource_read_api,
        # The composition refuses a resource read without the calendar boundaries its persisted
        # leveling resolver needs, so they are mounted empty: this slice reads assignments only.
        resource_calendar_master_repository=SQLiteCalendarMasterRepository(connection),
        resource_calendar_snapshot_repository=SQLiteCalendarSnapshotRepository(connection),
        resource_calendar_exception_repository=SQLiteCalendarExceptionRepository(connection),
        resource_calendar_work_hours_repository=SQLiteCalendarWorkHourRepository(connection),
        **extra,
    )
    connection.commit()
    return {
        "app": app,
        "connection": connection,
        "activity_repo": activity_repo,
        "wbs_repo": wbs_repo,
        "assignments": assignments,
        "periods": periods,
        "administration": admin_store,
        "financial": extra.get("p6_financial_period_api"),
        "baselines": baseline_store,
        "baseline_activities": baseline_activity_store,
        "current_activities": current_store,
        "assignment": assignment_service,
    }


def _store_section(fixture, project_id: str, periods: SummarizePeriods, **others) -> None:
    """Write the Admin, Preferences section the way the dialog's own store does."""

    store = fixture["administration"]
    assert store is not None, "the fixture needs administration=True"
    current = store.read_preferences(TENANT, project_id)
    store.write_preferences(
        replace(current, summarize_periods=periods, **others),
        expected_revision=current.revision,
        actor_id="u1",
        occurred_at=NOW,
    )
    fixture["connection"].commit()


def _add_period_row(
    fixture,
    scope: BackendScope,
    assignment_id: str,
    activity_id: str,
    resource_id: str,
    period_start: str,
    *,
    units: Decimal = Decimal("8"),
    cost: Decimal = Decimal("100"),
) -> None:
    fixture["periods"].upsert(
        P6ResourceAssignmentPeriodValue(
            scope=scope,
            assignment_id=assignment_id,
            activity_id=activity_id,
            resource_id=resource_id,
            period_start=period_start,
            units=units,
            cost=cost,
            remaining_units=units,
            remaining_cost=cost,
        )
    )
    fixture["connection"].commit()


def _add_financial_period(fixture, scope: BackendScope, period_id: str, start: str, end: str) -> None:
    fixture["financial"].service.save(
        P6FinancialPeriod(
            scope=scope, period_id=period_id, name=period_id, start_date=start, end_date=end
        )
    )
    fixture["connection"].commit()


def _call(app, method: str, path: str, *, body: dict | None = None):
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(payload)),
        "HTTP_COOKIE": "cp_session=s1",
        "wsgi.input": BytesIO(payload),
    }
    if payload:
        environ["CONTENT_TYPE"] = "application/json"
    status: list[str] = []
    chunks = list(app(environ, lambda value, _headers: status.append(value)))
    return status[0], json.loads(b"".join(chunks))


def _create_activity(fixture, project_id, activity_id, wbs_node):
    body = {
        "contract_version": "p6-activity-master-api.v1",
        "activity_id": activity_id,
        "name": activity_id,
        "duration_value": "1",
        "duration_unit": DurationUnit.WORKING_DAY.value,
        "percent_complete_type": "DURATION",
        "activity_type": "Task Dependent",
        "status": "Not Started",
        "status_code": "Planned",
    }
    if wbs_node is not None:
        body["wbs_id"] = wbs_node
    status, result = _call(
        fixture["app"], "POST", f"/api/projects/{project_id}/p6/activities", body=body
    )
    assert status == "201 Created", result
    return BackendScope(TENANT, project_id, REVISION)


def _assign(fixture, scope, assignment_id, activity_id, **values):
    fixture["assignments"].upsert(
        P6ResourceAssignment(
            scope=scope,
            assignment_id=assignment_id,
            activity_id=activity_id,
            resource_id="R-1",
            **values,
        )
    )
    fixture["connection"].commit()


def test_the_summarize_route_is_governed_by_helps_privilege_box():
    route = route_privilege("POST", SUMMARIZE)
    assert route is not None
    assert route.key == "project.summarize_projects"
    assert route.v26_page == 488


def test_get_publishes_the_dialogs_opening_state():
    fixture = _fixture()
    status, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert status == "200 OK"
    assert catalogue["contract_version"] == SUMMARIZE_CONTRACT
    assert catalogue["kind"] == SUMMARIZE_CATALOGUE_KIND
    assert catalogue["store_available"] is True
    assert [node["wbs_id"] for node in catalogue["wbs"]] == ["1", "1.1", "1.1.1"]
    assert catalogue["wbs"][2]["level"] == 3
    assert catalogue["rollup"] == []
    # "never summarized" is distinguishable from "summarized".
    assert catalogue["project"]["last_summarized_on"] is None
    assert catalogue["scopes"] == ["open_projects", "all_projects"]


def test_post_rolls_persists_and_reads_back_the_same_numbers():
    fixture = _fixture()
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("15"), planned_cost=Decimal("150.5"), currency="USD")
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={"contract_version": SUMMARIZE_CONTRACT})
    assert status == "200 OK", result
    assert result["kind"] == SUMMARIZE_RESULT_KIND
    assert result["projects_run"] == 1 and result["projects_failed"] == 0
    project = result["projects"][0]
    assert project["error"] is None
    assert project["rows_written"] == 3
    assert project["summarized_at"] == "2026-10-22T12:00:00Z"
    rollup = {row["wbs_id"]: row for row in project["rollup"]}
    assert rollup["1"]["units"] == "15"
    assert rollup["1"]["planned_cost"] == "150.5"
    assert rollup["1"]["currency"] == "USD"
    assert rollup["1.1"]["descendant_activity_count"] == 1

    # The register is the source of the dialog's next opening state, not the response body.
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert catalogue["project"]["last_summarized_on"] == "2026-10-22T12:00:00Z"
    stored = {row["wbs_id"]: row for row in catalogue["rollup"]}
    assert stored["1"]["planned_cost"] == "150.5"
    assert stored["1.1.1"]["units"] == "15"


def test_post_honours_the_ceiling_it_is_given_and_stores_it():
    fixture = _fixture()
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("8"))
    status, result = _call(
        fixture["app"], "POST", SUMMARIZE, body={"summarize_to_wbs_level": 2}
    )
    assert status == "200 OK", result
    assert result["summarize_to_wbs_level"] == 2
    written = [row["wbs_id"] for row in result["projects"][0]["rollup"]]
    assert written == ["1", "1.1"]
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert catalogue["project"]["summarize_to_wbs_level"] == 2
    # The leaf's work still rolled into the nodes the ceiling allows.
    assert {row["wbs_id"]: row["units"] for row in catalogue["rollup"]}["1"] == "8"


def test_post_starting_wbs_id_rolls_one_branch_only():
    fixture = _fixture()
    left = _create_activity(fixture, PROJECT, "A-1", "1.1")
    right = _create_activity(fixture, PROJECT, "A-2", "1.1.1")
    _assign(fixture, left, "AS-1", "A-1", units=Decimal("3"))
    _assign(fixture, right, "AS-2", "A-2", units=Decimal("9"))
    _, result = _call(fixture["app"], "POST", SUMMARIZE, body={"starting_wbs_id": "1.1"})
    assert [row["wbs_id"] for row in result["projects"][0]["rollup"]] == ["1.1", "1.1.1"]
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    # The project root keeps the values of the run that covered it, or none at all.
    assert {row["wbs_id"] for row in catalogue["rollup"]} == {"1.1", "1.1.1"}


def test_all_projects_scope_runs_every_visible_project():
    fixture = _fixture()
    first = _create_activity(fixture, PROJECT, "A-1", "1.1")
    second = _create_activity(fixture, OTHER, "A-2", "1.1.1")
    _assign(fixture, first, "AS-1", "A-1", units=Decimal("2"))
    _assign(fixture, second, "AS-2", "A-2", planned_cost=Decimal("40"))
    _, result = _call(fixture["app"], "POST", SUMMARIZE, body={"scope": "all_projects"})
    assert result["scope"]["choice"] == "all_projects"
    assert {item["project_id"] for item in result["projects"]} == {PROJECT, OTHER}
    assert result["projects_run"] == 2
    for item in result["projects"]:
        assert item["error"] is None
        assert item["rows_written"] == 3
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert {row["wbs_id"]: row["units"] for row in catalogue["rollup"]}["1"] == "2"
    other_rows = _call(fixture["app"], "GET", f"/api/projects/{OTHER}/p6/summarize")[1]["rollup"]
    assert {row["wbs_id"]: row["planned_cost"] for row in other_rows}["1"] == "40"


def test_open_projects_scope_covers_the_declared_tabs_plus_the_path_project():
    fixture = _fixture()
    first = _create_activity(fixture, PROJECT, "A-1", "1.1")
    second = _create_activity(fixture, OTHER, "A-2", "1.1")
    _assign(fixture, first, "AS-1", "A-1", units=Decimal("1"))
    _assign(fixture, second, "AS-2", "A-2", units=Decimal("2"))
    _, result = _call(
        fixture["app"],
        "POST",
        SUMMARIZE,
        body={"scope": "open_projects", "open_project_ids": [OTHER]},
    )
    assert {item["project_id"] for item in result["projects"]} == {PROJECT, OTHER}
    _, other_result = _call(fixture["app"], "POST", SUMMARIZE, body={"scope": "open_projects"})
    assert [item["project_id"] for item in other_result["projects"]] == [PROJECT]


def test_a_stale_expected_revision_answers_409_and_keeps_the_old_roll():
    fixture = _fixture()
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("6"))
    _, first = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert first["projects"][0]["record_revision"] == 1
    status, stale = _call(
        fixture["app"], "POST", SUMMARIZE, body={"expected_revisions": {PROJECT: 9}}
    )
    assert status == "409 Conflict", stale
    assert stale["errors"] == [{"project_id": PROJECT, "code": "SUMMARIZE_REVISION_CONFLICT"}]
    assert stale["projects"][0]["error"] == "SUMMARIZE_REVISION_CONFLICT"
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert {row["wbs_id"]: row["units"] for row in catalogue["rollup"]}["1"] == "6"
    assert catalogue["project"]["last_summarized_on"] == "2026-10-22T12:00:00Z"


def test_a_project_the_session_cannot_open_fails_on_its_own_row():
    fixture = _fixture()
    status, result = _call(
        fixture["app"], "POST", SUMMARIZE, body={"scope": "open_projects", "open_project_ids": ["ghost"]}
    )
    assert status == "200 OK"
    assert result["projects_run"] == 1 and result["projects_failed"] == 1
    ghost = [item for item in result["projects"] if item["project_id"] == "ghost"][0]
    assert ghost["error"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"


def test_a_malformed_body_is_a_400_and_writes_nothing():
    fixture = _fixture()
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("6"))
    for body in ({"scope": "eps"}, {"summarize_to_wbs_level": "two"}, {"unexpected": 1}):
        status, result = _call(fixture["app"], "POST", SUMMARIZE, body=body)
        assert status == "400 Bad Request", (body, result)
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert catalogue["rollup"] == []
    assert catalogue["project"]["last_summarized_on"] is None


def test_an_unknown_subresource_and_a_write_only_verb_answer_without_running():
    fixture = _fixture()
    status, _ = _call(fixture["app"], "GET", f"{SUMMARIZE}/rollup")
    assert status == "405 Method Not Allowed"
    status, _ = _call(fixture["app"], "DELETE", SUMMARIZE)
    assert status == "405 Method Not Allowed"
    status, _ = _call(fixture["app"], "GET", "/api/projects//p6/summarize")
    assert status == "400 Bad Request"


def test_an_activity_row_without_a_wbs_node_is_not_given_a_phantom_place():
    wbs = _wbs_rows([("1", None, WBSParentKind.PROJECT)])
    rows = rollup_project(
        wbs_rows=wbs,
        activity_rows=[{"kind": "p6_activity_master", "activity": {"activity_id": "A-1"}}],
        assignment_rows=_assignment_rows([("A-1", {"units": "100"})]),
    )
    assert rows[0]["units"] is None
    assert rows[0]["descendant_activity_count"] == 0


def test_an_assignment_that_costs_nothing_rolls_to_no_value_not_to_zero():
    fixture = _fixture()
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1")
    _assign(fixture, scope, "AS-1", "A-1")
    _, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    rollup = {row["wbs_id"]: row for row in result["projects"][0]["rollup"]}
    assert rollup["1"]["units"] is None
    assert rollup["1"]["descendant_activity_count"] == 1
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert [row["units"] for row in catalogue["rollup"]] == [None, None, None]


# --- the stored 'Select summarization periods' section, over the route the dialog calls -----------
#
# Ch. 11 printed p. 9 of 31 makes the section part of the command: the run "calculates the summary
# values for activities and resources, and then saves the new summary values to the project
# database". Printed p. 10 bounds when the save happens: "If you summarize projects with the 'By
# calendar' option selected, then clear the checkbox and summarize projects again, the previously
# existing summary activity and resource spreads are not removed; you must remove them manually",
# and "If no financial period calendars are defined, you can select the 'By financial period' option
# but data will not be summarized by financial period". Ch. 14 printed p. 108 gives the field names
# and "This option is selected by default" for By calendar. The tests below drive the section through
# Admin, Preferences' own store and API, and the spreads through the register the route writes, so
# what is pinned is the deployed path rather than the engine's arithmetic.


def _spreads(catalogue, **wanted):
    rows = list(catalogue["spreads"])
    for column, value in wanted.items():
        rows = [row for row in rows if row[column] == value]
    return rows


def test_get_publishes_the_administrators_section_rather_than_the_defaults():
    fixture = _fixture(administration=True)
    _store_section(
        fixture,
        PROJECT,
        SummarizePeriods(
            by_calendar=False,
            by_financial_period=True,
            wbs_interval="day",
            resource_interval="year",
        ),
    )
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    section = catalogue["summarize_periods"]
    assert section["read"] is True
    # An unchecked 'By calendar' is only evidence of a choice while the row can be read: ch. 14
    # printed p. 108 ships the box checked.
    assert section["by_calendar"] is False
    assert section["by_financial_period"] is True
    assert section["modes"] == ["financial"]
    assert section["wbs_interval"] == "day"
    assert section["resource_interval"] == "year"
    # The dialog renders the server's copy of the printed field names, so the label cannot drift
    # from the page it documents.
    assert section["labels"] == {
        "by_calendar": "By calendar",
        "by_financial_period": "By financial period",
        "wbs_interval": "WBS Level",
        "resource_interval": "Resource/Role Assignment Level",
    }
    assert section["intervals"] == ["day", "week", "month", "year"]
    assert catalogue["spreads"] == []
    assert catalogue["spreads_truncated"] is False


def test_a_section_the_deployment_cannot_read_is_reported_as_a_default_and_stores_no_spreads():
    """No Admin, Preferences row means no administrator's choice, so the run writes no spreads."""

    fixture = _fixture()  # the composition was built without the preferences API
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert catalogue["summarize_periods"]["read"] is False
    assert catalogue["summarize_periods"]["by_calendar"] is True
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    assert result["summarize_periods_read"] is False
    assert result["spreads_written"] == 0
    assert result["period_modes_selected"] == []
    # The unreadable section bounds the spreads only; ch. 11's own command still rolls and saves.
    assert result["rows_written"] == 3
    assert result["projects"][0]["period_modes_replaced"] == []
    _, after = _call(fixture["app"], "GET", SUMMARIZE)
    assert after["spreads"] == []
    assert [row["wbs_id"] for row in after["rollup"]] == ["1", "1.1", "1.1.1"]


def test_post_writes_the_spreads_the_stored_section_asks_for():
    fixture = _fixture(administration=True)
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(
        fixture,
        scope,
        "AS-1",
        "A-1",
        units=Decimal("15"),
        planned_cost=Decimal("150.5"),
        currency="USD",
    )
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-02-02")
    _store_section(
        fixture,
        PROJECT,
        SummarizePeriods(wbs_interval="week", resource_interval="month"),
    )
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    project = result["projects"][0]
    assert result["summarize_periods_read"] is True
    assert result["period_modes_selected"] == ["calendar"]
    assert project["period_modes_applied"] == ["calendar"]
    assert project["period_modes_replaced"] == ["calendar"]
    assert result["period_notes"] == []
    # 3 rolled nodes x 2 weeks x 4 metrics, plus the one resource x 2 months x 4 metrics.
    assert result["spreads_written"] == 32
    assert result["rows_written"] == 3
    assert project["record_revision"] == 1, "one click, one revision, two registers"

    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert len(catalogue["spreads"]) == 32
    assert catalogue["spreads_truncated"] is False
    wbs = _spreads(catalogue, subject_kind="wbs")
    resource = _spreads(catalogue, subject_kind="resource")
    # Page 9's two fields give the same two days two different widths.
    assert len(wbs) == 24 and len(resource) == 8
    assert {row["interval"] for row in wbs} == {"week"}
    assert {row["interval"] for row in resource} == {"month"}
    assert {(row["period_start"], row["period_end"]) for row in wbs} == {
        ("2026-01-05", "2026-01-11"),
        ("2026-02-02", "2026-02-08"),
    }
    assert {(row["period_start"], row["period_end"]) for row in resource} == {
        ("2026-01-01", "2026-01-31"),
        ("2026-02-01", "2026-02-28"),
    }
    leaf = [row for row in wbs if row["subject_id"] == "1.1.1" and row["metric"] == "units"]
    assert [(row["period_start"], row["value"], row["currency"]) for row in leaf] == [
        ("2026-01-05", "8", "USD"),
        ("2026-02-02", "8", "USD"),
    ]


def test_a_cleared_box_leaves_the_stored_spreads_standing():
    fixture = _fixture(administration=True)
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("6"), currency="USD")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")
    _store_section(
        fixture,
        PROJECT,
        SummarizePeriods(wbs_interval="week", resource_interval="month"),
    )
    _, first = _call(fixture["app"], "POST", SUMMARIZE, body={})
    before = _call(fixture["app"], "GET", SUMMARIZE)[1]["spreads"]
    # 2 rolled nodes x 1 week x 4 metrics + 1 resource x 1 month x 4 metrics.
    assert first["spreads_written"] == len(before) == 12

    # The administrator clears the box in Admin, Preferences and summarizes again.
    _store_section(
        fixture,
        PROJECT,
        SummarizePeriods(by_calendar=False, by_financial_period=False),
    )
    status, again = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", again
    assert again["spreads_written"] == 0
    assert again["period_notes"] == ["both-summarization-period-options-cleared"]
    assert again["projects"][0]["period_modes_replaced"] == []
    # Page 9's command still ran: the rollup is saved even while no mode is marked.
    assert again["rows_written"] == 3
    after = _call(fixture["app"], "GET", SUMMARIZE)[1]["spreads"]
    # "the previously existing summary activity and resource spreads are not removed".
    assert after == before


def test_the_financial_mode_buckets_to_the_stored_dictionary():
    fixture = _fixture(administration=True, financial=True)
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("15"), currency="USD")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-02-02")
    _add_financial_period(fixture, scope, "FP-1", "2026-01-01", "2026-01-31")
    _add_financial_period(fixture, scope, "FP-2", "2026-02-01", "2026-02-28")
    _store_section(
        fixture,
        PROJECT,
        SummarizePeriods(by_calendar=False, by_financial_period=True),
    )
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    assert result["period_modes_selected"] == ["financial"]
    assert result["projects"][0]["period_modes_replaced"] == ["financial"]
    assert result["period_notes"] == []
    assert result["spreads_written"] == 32

    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    rows = catalogue["spreads"]
    assert {row["mode"] for row in rows} == {"financial"}
    assert {row["period_key"] for row in rows} == {"FP-1", "FP-2"}
    # Ch. 14 printed p. 108 bounds the intervals to the dictionary, so the bucket's own dates are
    # the period's, and the section's increment means nothing here.
    assert {(row["period_key"], row["period_start"], row["period_end"]) for row in rows} == {
        ("FP-1", "2026-01-01", "2026-01-31"),
        ("FP-2", "2026-02-01", "2026-02-28"),
    }
    assert {row["interval"] for row in rows} == {None}
    assert {row["subject_kind"] for row in rows} == {"wbs", "resource"}


def test_the_marks_the_administration_dialog_saves_change_what_the_run_stores():
    """One composition, two dialogs: Admin, Preferences writes the section, Tools, Summarize obeys it.

    Ch. 11 printed p. 9 calls the section "global summarization options for storing resource
    spreads", and Tools, Summarize is the consumer. Pinning each surface alone would leave the
    interesting claim untested — that they are the same row — so this saves through the
    Administration route and reads the effect back off the summarize route.
    """

    fixture = _fixture(administration=True)
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("6"), currency="USD")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")

    admin = f"/api/projects/{PROJECT}/administration/preferences"
    status, current = _call(fixture["app"], "GET", admin)
    assert status == "200 OK", current
    # The untouched row is the printed starting state, and the summarize catalogue agrees.
    assert current["summarize_periods"] == {
        "by_calendar": True,
        "by_financial_period": False,
        "wbs_interval": "month",
        "resource_interval": "month",
    }
    assert _call(fixture["app"], "GET", SUMMARIZE)[1]["summarize_periods"][
        "wbs_interval"
    ] == "month"

    status, saved = _call(
        fixture["app"],
        "PUT",
        admin,
        body={
            "currency": current["currency"],
            "unit_of_measure": current["unit_of_measure"],
            "date_display": current["date_display"],
            "decimal_places": current["decimal_places"],
            "fiscal_year_start_month": current["fiscal_year_start_month"],
            "wbs_category_name": current["wbs_category_name"],
            "expected_revision": current["revision"],
            "summarize_periods": {
                "by_calendar": True,
                "by_financial_period": False,
                "wbs_interval": "week",
                "resource_interval": "month",
            },
        },
    )
    assert status == "200 OK", saved
    assert saved["summarize_periods"]["wbs_interval"] == "week"

    _, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert result["summarize_periods_read"] is True
    assert result["spreads_written"] == 12
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    # 2026-01-05 was one Monday; the administrator's change made it two stored weeks' worth of
    # buckets, so the widths below are the Administration row's, not a shipped default.
    assert {
        (row["subject_kind"], row["interval"], row["period_start"], row["period_end"])
        for row in catalogue["spreads"]
        if row["metric"] == "units"
    } == {
        ("wbs", "week", "2026-01-05", "2026-01-11"),
        ("resource", "month", "2026-01-01", "2026-01-31"),
    }

    # Clearing the box in the same dialog takes the mode out of the run without removing the row.
    status, cleared = _call(
        fixture["app"],
        "PUT",
        admin,
        body={
            "currency": saved["currency"],
            "unit_of_measure": saved["unit_of_measure"],
            "date_display": saved["date_display"],
            "decimal_places": saved["decimal_places"],
            "fiscal_year_start_month": saved["fiscal_year_start_month"],
            "wbs_category_name": saved["wbs_category_name"],
            "expected_revision": saved["revision"],
            "summarize_periods": {"by_calendar": False},
        },
    )
    assert status == "200 OK", cleared
    assert cleared["summarize_periods_modes"] == []
    _, again = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert again["spreads_written"] == 0
    assert again["period_notes"] == ["both-summarization-period-options-cleared"]
    assert _call(fixture["app"], "GET", SUMMARIZE)[1]["spreads"] == catalogue["spreads"]


def test_an_emptied_dictionary_stores_nothing_and_removes_nothing():
    """A marked mode with nothing to bucket says so; it does not quietly delete the old spreads.

    The dictionary is the Administrator's, not the run's: Admin, Financial Periods can drop every
    period after a summarize stored rows through it. Page 10 gives the operator the removal
    ("you must remove them manually"), so the run reports ``financial-periods-not-defined`` and
    leaves the register alone.
    """

    fixture = _fixture(administration=True, financial=True)
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("15"), currency="USD")
    _add_period_row(fixture, scope, "AS-1", "A-1", "R-1", "2026-01-05")
    _add_financial_period(fixture, scope, "FP-1", "2026-01-01", "2026-01-31")
    _store_section(
        fixture,
        PROJECT,
        SummarizePeriods(by_calendar=False, by_financial_period=True),
    )
    _, first = _call(fixture["app"], "POST", SUMMARIZE, body={})
    stored = _spreads(_call(fixture["app"], "GET", SUMMARIZE)[1], mode="financial")
    assert first["spreads_written"] == len(stored) == 16

    fixture["financial"].service.repository.delete(scope, "FP-1")
    fixture["connection"].commit()
    status, again = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", again
    assert again["spreads_written"] == 0
    assert again["period_notes"] == ["financial-periods-not-defined"]
    assert again["projects"][0]["period_modes_selected"] == ["financial"]
    assert again["projects"][0]["period_modes_applied"] == []
    assert again["projects"][0]["period_modes_replaced"] == []
    surviving = _spreads(_call(fixture["app"], "GET", SUMMARIZE)[1], mode="financial")
    assert surviving == stored
    assert again["rows_written"] == 3


# --- the route's Project Baseline field (ch. 11 printed p. 11 of 31, register p. 434) ----------------
#
# The two sentences this section pins are the field's own: "select the baseline you want to use to
# summarize baseline project data" and "If you want to use the current project to summarize baseline
# project data, select the current project". Both are inputs to the same command that already rolls the
# spread half, so each claim below runs the route over a real SQLite composition and reads the number
# back off the register rather than out of the response body.


def _scope(project_id: str = PROJECT) -> BackendScope:
    return BackendScope(TENANT, project_id, REVISION)


def _seed_snapshot(fixture, baseline_id: str, rows, project_id: str = PROJECT) -> None:
    """Store a baseline and its activity windows the way Maintain Baselines ▸ Capture does."""

    scope = _scope(project_id)
    fixture["baselines"].upsert(
        P6Baseline(
            scope=scope,
            baseline_id=baseline_id,
            name=baseline_id,
            baseline_type="SECONDARY",
            source_revision=scope.project_revision,
            created_at=STAMP,
        )
    )
    if rows:
        fixture["baseline_activities"].save_many(
            [
                P6BaselineActivity(
                    scope=scope,
                    baseline_id=baseline_id,
                    activity_id=activity_id,
                    wbs_id=wbs_id,
                    planned_start=date.fromisoformat(start),
                    planned_finish=date.fromisoformat(finish),
                    budgeted_cost=Decimal(cost),
                    currency=currency,
                )
                for activity_id, wbs_id, start, finish, cost, currency in rows
            ]
        )
    fixture["connection"].commit()


def _seed_current(fixture, rows, project_id: str = PROJECT) -> None:
    """Store today's activity values, which is what the field's second choice reads."""

    scope = _scope(project_id)
    fixture["current_activities"].save_many(
        [
            P6CurrentActivityValue(
                scope=scope,
                activity_id=activity_id,
                wbs_id=wbs_id,
                planned_start=date.fromisoformat(start),
                planned_finish=date.fromisoformat(finish),
                budgeted_cost=Decimal(cost),
                currency=currency,
            )
            for activity_id, wbs_id, start, finish, cost, currency in rows
        ]
    )
    fixture["connection"].commit()


def _assign_slot(fixture, kind: str, baseline_id=None, project_id: str = PROJECT):
    assignment, _ = fixture["assignment"].assign(
        _scope(project_id),
        BASELINE_ROLE_PROJECT,
        baseline_id,
        assigned_by="u1",
        replace=True,
        source_kind=kind,
    )
    fixture["connection"].commit()
    return assignment


def _roll_of(catalogue) -> dict:
    return {row["wbs_id"]: row for row in catalogue["baseline_rollup"]}


def test_the_dialog_reports_the_field_unread_when_nothing_is_mounted():
    # A deployment with no assignment register must not show an empty baseline as an operator choice;
    # "not read" and "empty" are different answers, and only the second may carry a note.
    fixture = _fixture()
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert catalogue["project_baseline"]["read"] is False
    assert catalogue["project_baseline"]["kind"] is None
    assert catalogue["project_baseline"]["sources"] == [
        BASELINE_SOURCE_BASELINE,
        BASELINE_SOURCE_CURRENT_PROJECT,
    ]
    assert catalogue["baseline_rollup"] == []
    _, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert result["baseline_read"] is False
    assert result["baseline_notes"] == []


def test_an_unassigned_field_still_runs_the_roll_and_names_the_missing_choice():
    fixture = _fixture(baseline=True)
    scope = _create_activity(fixture, PROJECT, "A-1", "1.1.1")
    _assign(fixture, scope, "AS-1", "A-1", units=Decimal("15"), planned_cost=Decimal("150.5"))
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    item = result["projects"][0]
    # The command is not refused: Help documents the field as an input, not a precondition.
    assert item["error"] is None
    assert result["rows_written"] == 3
    assert result["baseline_read"] is True
    assert item["baseline_source_kind"] is None
    assert result["baseline_notes"] == [SUMMARIZE_NOTE_PROJECT_BASELINE_UNASSIGNED]
    assert result["baseline_rows_written"] == 0


def test_an_assigned_snapshot_is_rolled_and_stored_under_its_name():
    fixture = _fixture(baseline=True)
    _seed_snapshot(
        fixture,
        "B-1",
        [("A-1", "1.1.1", "2026-09-01", "2026-09-20", "120.00", "USD"),
         ("A-2", "1.1.1", "2026-09-05", "2026-09-25", "80.00", "USD")],
    )
    snapshot_assignment = _assign_slot(fixture, BASELINE_SOURCE_BASELINE, "B-1")
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    item = result["projects"][0]
    assert item["baseline_source_id"] == "B-1"
    assert result["baseline_source_kinds"] == [BASELINE_SOURCE_BASELINE]
    assert result["baseline_notes"] == []
    assert result["baseline_rows_written"] == 3
    assert item["baseline_rollup"]

    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    # The stamp is read from the assignment register, not restated from the response: an assertion
    # that compares the field to itself would pass whatever the block carried, including None.
    assert catalogue["project_baseline"] == {
        "read": True,
        "kind": BASELINE_SOURCE_BASELINE,
        "baseline_id": "B-1",
        "assigned_at": snapshot_assignment.assigned_at,
        "sources": [BASELINE_SOURCE_BASELINE, BASELINE_SOURCE_CURRENT_PROJECT],
    }
    roll = _roll_of(catalogue)
    assert sorted(roll) == ["1", "1.1", "1.1.1"]
    # The stored half names the source it came from, so a later run can tell a snapshot roll from a
    # live-project roll without re-reading the assignment.
    assert {row["source_kind"] for row in roll.values()} == {BASELINE_SOURCE_BASELINE}
    assert {row["source_id"] for row in roll.values()} == {"B-1"}
    assert Decimal(roll["1"]["baseline_budgeted_cost"]) == Decimal("200.00")
    assert roll["1"]["baseline_activity_count"] == 2
    assert roll["1"]["baseline_planned_start"] == "2026-09-01"
    assert roll["1"]["baseline_planned_finish"] == "2026-09-25"


def test_the_current_project_choice_rolls_todays_values_and_stores_no_snapshot_id():
    fixture = _fixture(baseline=True)
    _seed_current(fixture, [("A-9", "1.1.1", "2026-10-02", "2026-10-15", "90.00", "EUR")])
    live_assignment = _assign_slot(fixture, BASELINE_SOURCE_CURRENT_PROJECT)
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    item = result["projects"][0]
    assert item["baseline_source_kind"] == BASELINE_SOURCE_CURRENT_PROJECT
    # The live project is not a snapshot, so it has no id to name; the field still reads as assigned.
    assert item["baseline_source_id"] is None
    assert result["baseline_source_kinds"] == [BASELINE_SOURCE_CURRENT_PROJECT]
    assert result["baseline_rows_written"] == 3

    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    roll = _roll_of(catalogue)
    assert Decimal(roll["1"]["baseline_budgeted_cost"]) == Decimal("90.00")
    assert roll["1"]["currency"] == "EUR"
    assert {row["source_kind"] for row in roll.values()} == {BASELINE_SOURCE_CURRENT_PROJECT}
    assert {row["source_id"] for row in roll.values()} == {None}
    assert catalogue["project_baseline"]["kind"] == BASELINE_SOURCE_CURRENT_PROJECT
    assert catalogue["project_baseline"]["baseline_id"] is None
    # The live choice is a dated register row too. Before this assertion the report hard-coded
    # assigned_at: None for this kind only, so Tools > Summarize named the source but never said when
    # the operator chose it, while the same dialog printed a stamp for a snapshot.
    assert catalogue["project_baseline"]["assigned_at"] == live_assignment.assigned_at
    assert isinstance(catalogue["project_baseline"]["assigned_at"], str)


def test_a_snapshot_and_the_live_project_roll_the_same_tree_the_spread_half_uses():
    # Both choices walk the same WBS with the same ceiling, so the two halves of one dialog cannot
    # disagree about which nodes exist; only the numbers under them differ.
    fixture = _fixture(baseline=True)
    _seed_snapshot(fixture, "B-1", [("A-1", "1.1.1", "2026-09-01", "2026-09-10", "40.00", "USD")])
    _seed_current(fixture, [("A-1", "1.1.1", "2026-10-01", "2026-10-10", "55.00", "USD")])
    _assign_slot(fixture, BASELINE_SOURCE_BASELINE, "B-1")
    _, snapshot_run = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert snapshot_run["baseline_rows_written"] == 3

    _assign_slot(fixture, BASELINE_SOURCE_CURRENT_PROJECT)
    _, live_run = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert live_run["baseline_rows_written"] == 3
    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    roll = _roll_of(catalogue)
    assert Decimal(roll["1"]["baseline_budgeted_cost"]) == Decimal("55.00")
    # The switch overwrote the previous roll rather than appending a second one beside it.
    assert {row["source_kind"] for row in roll.values()} == {BASELINE_SOURCE_CURRENT_PROJECT}


def test_an_assigned_snapshot_with_no_activity_rows_notes_it_and_keeps_the_stored_roll():
    fixture = _fixture(baseline=True)
    _seed_snapshot(fixture, "B-1", [("A-1", "1.1.1", "2026-09-01", "2026-09-10", "40.00", "USD")])
    _assign_slot(fixture, BASELINE_SOURCE_BASELINE, "B-1")
    _, first = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert first["baseline_rows_written"] == 3
    stored = _roll_of(_call(fixture["app"], "GET", SUMMARIZE)[1])

    # A snapshot that exists but holds nothing is the assigned-but-empty case, not the unread one.
    _seed_snapshot(fixture, "B-2", [])
    _assign_slot(fixture, BASELINE_SOURCE_BASELINE, "B-2")
    status, second = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", second
    assert second["projects"][0]["baseline_source_id"] == "B-2"
    assert second["baseline_notes"] == [SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS]
    assert second["baseline_rows_written"] == 0
    assert second["rows_written"] == 3
    # Ch. 11 printed p. 10: a run that produced nothing deletes nothing, so the provenance of the
    # stored rows stays B-1 even though the field now names B-2.
    after = _roll_of(_call(fixture["app"], "GET", SUMMARIZE)[1])
    assert after == stored
    assert {row["source_id"] for row in after.values()} == {"B-1"}


def test_a_field_the_account_cannot_read_is_unread_and_leaves_the_stored_roll_alone():
    fixture = _fixture(baseline=True)
    _seed_snapshot(fixture, "B-1", [("A-1", "1.1.1", "2026-09-01", "2026-09-10", "40.00", "USD")])
    _assign_slot(fixture, BASELINE_SOURCE_BASELINE, "B-1")
    _, run = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert run["baseline_rows_written"] == 3
    stored = _roll_of(_call(fixture["app"], "GET", SUMMARIZE)[1])

    # The same database behind an app whose assignment read is refused: the denial comes from the API's
    # own PROJECT_READ guard, so this is the route's unread branch under a real refusal.
    blind = _fixture(
        baseline=True, assignment_read=False, connection=fixture["connection"]
    )
    status, result = _call(blind["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    assert result["baseline_read"] is False
    assert result["baseline_notes"] == []
    assert result["baseline_rows_written"] == 0
    assert result["rows_written"] == 3
    blind_catalogue = _call(blind["app"], "GET", SUMMARIZE)[1]
    assert blind_catalogue["project_baseline"]["read"] is False
    assert _roll_of(blind_catalogue) == stored


def test_each_project_in_a_run_rolls_against_the_slot_that_project_selected():
    fixture = _fixture(baseline=True)
    _seed_snapshot(fixture, "B-1", [("A-1", "1.1.1", "2026-09-01", "2026-09-10", "40.00", "USD")])
    _seed_current(fixture, [("A-5", "1.1.1", "2026-10-01", "2026-10-10", "70.00", "USD")], project_id=OTHER)
    _assign_slot(fixture, BASELINE_SOURCE_BASELINE, "B-1")
    _assign_slot(fixture, BASELINE_SOURCE_CURRENT_PROJECT, project_id=OTHER)
    status, result = _call(
        fixture["app"], "POST", SUMMARIZE, body={"scope": "all_projects"}
    )
    assert status == "200 OK", result
    assert result["projects_run"] == 2, result
    by_project = {item["project_id"]: item for item in result["projects"]}
    assert by_project[PROJECT]["baseline_source_kind"] == BASELINE_SOURCE_BASELINE
    assert by_project[OTHER]["baseline_source_kind"] == BASELINE_SOURCE_CURRENT_PROJECT
    # Two different choices in one run, and neither one borrows the other's slot.
    assert result["baseline_source_kinds"] == [
        BASELINE_SOURCE_BASELINE,
        BASELINE_SOURCE_CURRENT_PROJECT,
    ]
    assert result["baseline_rows_written"] == 6
