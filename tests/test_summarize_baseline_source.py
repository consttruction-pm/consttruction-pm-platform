"""Tools > Summarize's baseline half: the roll, the source it names, and the register it writes.

Ch. 11, "Select a baseline for summarization" (printed page 11 of 31, register page 434,
``docs/reference/help/engineering-v26/pages.txt:23527-23532``): "In the Project Baseline field, select
the baseline you want to use to summarize baseline project data. If you want to use the current project
to summarize baseline project data, select the current project." That sentence makes the field an input
to the same click that rolls current data, so this file pins three things the command has to get right
at once: the baseline numbers are rolled over the same tree walk as the current ones (same ceiling, same
starting node), the source the field named travels with every stored row, and a run that did not read
the field leaves the baseline register alone.

The walk is shared by construction rather than copied: ``rollup_baseline`` calls the same
``_rollup_roots``/``_subtree`` helpers ``rollup_project`` uses, and it accepts a snapshot row, a
``p6_baseline_activity`` DTO wrapper, or the live project's ``as_baseline_row()`` output without a
second implementation — which is the only reason a "current project" choice cannot quietly disagree with
a snapshot about what a node's budget is.

The stored half follows the two overwrite rules the current-data register already obeys, both from the
same printed chapter: "saves the new summary values to the project database, overwriting any previously
calculated summary values" means the second run replaces the first, and printed p. 10's "the previously
existing summary activity and resource spreads are not removed; you must remove them manually" is the
reason a source that produced nothing deletes nothing. Register-wide tests for migration step 59 — the
relation, its order, and its replay — live in ``test_migrations_summary_baseline_register.py``.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_baseline_activity_repository import P6BaselineActivity
from construction_pm.p6_baseline_assignment import (
    BASELINE_SOURCE_BASELINE,
    BASELINE_SOURCE_CURRENT_PROJECT,
)
from construction_pm.p6_current_activity_value_repository import P6CurrentActivityValue
from construction_pm.summarize import (
    SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS,
    SUMMARIZE_NOTE_PROJECT_BASELINE_UNASSIGNED,
    rollup_baseline,
    summarize_project,
)
from construction_pm.summarize_persistence import (
    ProjectSummaryError,
    SQLiteProjectSummaryStore,
    bind_baseline_rows,
)
from construction_pm.wbs_master_repository import WBSParentKind

TENANT = "t1"
PROJECT = "p1"
NOW = datetime(2026, 12, 17, 9, 30, tzinfo=timezone.utc)
STAMP = "2026-12-17T09:30:00Z"
SCOPE = BackendScope(tenant_id=TENANT, project_id=PROJECT, project_revision=0)

# A four-node tree: a branch with a grandchild, and a leaf beside it. Deep enough to tell a subtree roll
# from a direct-children roll, which is the difference ch. 11's "summarize baseline project data" turns on.
TREE = (
    ("1", None, WBSParentKind.PROJECT),
    ("1.1", "1", WBSParentKind.WBS),
    ("1.1.1", "1.1", WBSParentKind.WBS),
    ("1.2", "1", WBSParentKind.WBS),
)


def _wbs_rows(triples=TREE):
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


def _snapshot_rows(triples):
    """``(activity_id, wbs_id, start, finish, cost, currency)`` as the baseline read publishes them."""

    return [
        {
            "contract_version": "p6-baseline-activity-api.v1",
            "kind": "p6_baseline_activity",
            "baseline_activity": {
                "activity_id": activity,
                "wbs_id": node,
                "planned_start": start,
                "planned_finish": finish,
                "budgeted_cost": cost,
                "currency": currency,
            },
        }
        for activity, node, start, finish, cost, currency in triples
    ]


def _store():
    connection = sqlite3.connect(":memory:")
    store = SQLiteProjectSummaryStore(connection)
    store.initialize()
    return connection, store


def _roll(*, rows=None, **kwargs):
    return {
        row["wbs_id"]: row
        for row in rollup_baseline(
            wbs_rows=_wbs_rows(),
            baseline_rows=() if rows is None else rows,
            **kwargs,
        )
    }


def _run(store, **overrides):
    """One click with a current-data roll small enough to read at a glance."""

    arguments = {
        "tenant_id": TENANT,
        "project_id": PROJECT,
        "project_name": "Project",
        "store": store,
        "wbs_rows": _wbs_rows(),
        "activity_rows": [
            {"kind": "p6_activity_master", "activity": {"activity_id": "A-1", "wbs_id": "1.1.1"}}
        ],
        "assignment_rows": [],
        "summarize_to_wbs_level": None,
        "starting_wbs_id": None,
        "expected_revision": None,
        "summarized_at": NOW,
    }
    arguments.update(overrides)
    return summarize_project(**arguments)


# --- the baseline roll (ch. 11 printed p. 11 of 31) ------------------------------------------------


def test_the_baseline_roll_covers_a_nodes_whole_subtree() -> None:
    rows = _roll(
        rows=_snapshot_rows(
            [
                ("A-DEEP", "1.1.1", "2026-01-05", "2026-01-09", "150.25", "USD"),
                ("A-SIB", "1.2", "2026-02-01", "2026-02-03", "49.75", "USD"),
            ]
        )
    )
    # Node 1 holds both activities: the grandchild's values roll past the child that has none of its own.
    assert rows["1"]["baseline_activity_count"] == 2
    assert rows["1"]["baseline_planned_start"] == date(2026, 1, 5)
    assert rows["1"]["baseline_planned_finish"] == date(2026, 2, 3)
    # Money is summed as Decimal, so the register stores the exact total rather than a rounded one.
    assert rows["1"]["baseline_budgeted_cost"] == Decimal("200.00")
    assert rows["1"]["level"] == 1
    # Each activity is rolled once per ancestor, and a leaf reports its own values.
    assert rows["1.1"]["baseline_activity_count"] == 1
    assert rows["1.1"]["baseline_budgeted_cost"] == Decimal("150.25")
    assert rows["1.1.1"]["baseline_planned_finish"] == date(2026, 1, 9)
    assert rows["1.2"]["baseline_activity_count"] == 1


def test_the_ceiling_and_the_starting_node_apply_to_the_baseline_half() -> None:
    rows = _snapshot_rows([("A-DEEP", "1.1.1", "2026-01-05", "2026-01-09", "150", "USD")])
    # Project Details > Settings' "Summarize to WBS Level" is one field for the whole command, so the
    # baseline half honours it exactly as the current half does: nothing below the ceiling is written.
    assert sorted(_roll(rows=rows, summarize_to_wbs_level=2)) == ["1", "1.1", "1.2"]
    # The starting node narrows the run to one branch, and a node keeps its depth in the whole tree.
    branch = _roll(rows=rows, starting_wbs_id="1.1")
    assert sorted(branch) == ["1.1", "1.1.1"]
    assert branch["1.1"]["level"] == 2
    assert branch["1.1"]["baseline_activity_count"] == 1
    # A node outside the branch is not rolled, and its budget is not deleted from the register either;
    # that second half is proved in ``test_a_second_run_overwrites_the_baseline_rows``.
    assert "1.2" not in branch


def test_a_missing_starting_node_is_refused_the_same_way_as_the_current_half() -> None:
    with pytest.raises(ValueError, match="SUMMARIZE_STARTING_WBS_NOT_FOUND"):
        rollup_baseline(wbs_rows=_wbs_rows(), baseline_rows=(), starting_wbs_id="9.9")


def test_a_node_without_baseline_activity_reports_absence_not_zero() -> None:
    rows = _roll(rows=_snapshot_rows([("A-DEEP", "1.1.1", "2026-01-05", "2026-01-09", "150", "USD")]))
    empty = rows["1.2"]
    assert empty["baseline_activity_count"] == 0
    # A branch nobody scheduled gets no date and no budget, so the dialog draws no bar for it instead
    # of a zero-length one at the epoch.
    assert empty["baseline_planned_start"] is None
    assert empty["baseline_planned_finish"] is None
    assert empty["baseline_budgeted_cost"] is None
    assert empty["currency"] is None
    assert empty["currency_mixed"] is False


def test_two_currencies_under_one_node_are_reported_as_mixed() -> None:
    rows = _roll(
        rows=_snapshot_rows(
            [
                ("A-1", "1.1", "2026-01-05", "2026-01-09", "150", "USD"),
                ("A-2", "1.2", "2026-02-01", "2026-02-03", "50", "EUR"),
            ]
        )
    )
    # A mixed node states no currency: the number is a sum of two currencies, and labelling it with
    # either one would be a value the register cannot support.
    assert rows["1"]["currency"] is None
    assert rows["1"]["currency_mixed"] is True
    assert rows["1.1"]["currency"] == "USD"
    assert rows["1.1"]["currency_mixed"] is False


def test_a_snapshot_row_and_the_live_project_row_roll_to_the_same_numbers() -> None:
    """The field's two choices are one rollup: ch. 11 lets either be selected, and neither may differ."""

    shared = ("2026-01-05", "2026-01-09", "150.25", "USD")
    snapshot = _snapshot_rows([("A-1", "1.1", *shared)])
    live = [
        P6CurrentActivityValue(
            scope=SCOPE,
            activity_id="A-1",
            planned_start=date(2026, 1, 5),
            planned_finish=date(2026, 1, 9),
            budgeted_cost=Decimal("150.25"),
            currency="USD",
            wbs_id="1.1",
        ).as_baseline_row()
    ]
    assert isinstance(live[0], P6BaselineActivity)
    assert _roll(rows=live) == _roll(rows=snapshot)
    # The live row carries the synthetic value id the repository invents for "no snapshot"; the roll
    # reads none of it, which is why selecting the current project needs no baseline to exist.
    assert live[0].baseline_id != "BL-1"


def test_a_row_of_an_unreadable_shape_is_refused() -> None:
    with pytest.raises(TypeError, match="SUMMARIZE_ROW_SHAPE_UNSUPPORTED"):
        rollup_baseline(wbs_rows=_wbs_rows(), baseline_rows=["BL-1"])


# --- the register the run writes -------------------------------------------------------------------


def test_a_run_stores_the_baseline_half_and_names_its_source() -> None:
    connection, store = _store()
    try:
        result = _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_BASELINE, "baseline_id": "BL-1"},
            baseline_rows=_snapshot_rows(
                [
                    ("A-DEEP", "1.1.1", "2026-01-05", "2026-01-09", "150.25", "USD"),
                    ("A-SIB", "1.2", "2026-02-01", "2026-02-03", "49.75", "USD"),
                ]
            ),
        )
        assert result["error"] is None
        assert result["baseline_read"] is True
        assert result["baseline_source_kind"] == BASELINE_SOURCE_BASELINE
        assert result["baseline_source_id"] == "BL-1"
        assert result["baseline_notes"] == []
        assert result["baseline_rows_written"] == 4
        assert [row["summarized_at"] for row in result["baseline_rollup"]] == [STAMP] * 4

        stored = store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT)
        assert [row["wbs_id"] for row in stored] == ["1", "1.1", "1.2", "1.1.1"]
        assert {row["source_kind"] for row in stored} == {BASELINE_SOURCE_BASELINE}
        assert {row["source_id"] for row in stored} == {"BL-1"}
        assert {row["summarized_at"] for row in stored} == {STAMP}
        # Dates and money land as the canonical text the register's columns declare.
        assert stored[0]["baseline_planned_start"] == "2026-01-05"
        assert stored[0]["baseline_planned_finish"] == "2026-02-03"
        assert stored[0]["baseline_budgeted_cost"] == "200.00"
        assert stored[0]["baseline_activity_count"] == 2
        assert stored[0]["level"] == 1
        # The two halves of one click share one stamp, so "Last Summarized On" describes both.
        assert store.get_state(tenant_id=TENANT, project_id=PROJECT)["last_summarized_on"] == STAMP
        assert [row["summarized_at"] for row in store.list_rows(tenant_id=TENANT, project_id=PROJECT)] == (
            [STAMP] * 4
        )
    finally:
        connection.close()


def test_a_current_project_run_stores_no_snapshot_identity() -> None:
    connection, store = _store()
    try:
        result = _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_CURRENT_PROJECT},
            baseline_rows=[
                P6CurrentActivityValue(
                    scope=SCOPE,
                    activity_id="A-1",
                    planned_start=date(2026, 1, 5),
                    planned_finish=date(2026, 1, 9),
                    budgeted_cost=Decimal("150"),
                    currency="USD",
                    wbs_id="1.1",
                ).as_baseline_row()
            ],
        )
        assert result["baseline_source_kind"] == BASELINE_SOURCE_CURRENT_PROJECT
        assert result["baseline_source_id"] is None
        stored = store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT)
        assert len(stored) == 4
        assert {row["source_kind"] for row in stored} == {BASELINE_SOURCE_CURRENT_PROJECT}
        # Nothing is invented for the absent snapshot: a reader can tell the live project from a
        # baseline whose id was merely blanked.
        assert {row["source_id"] for row in stored} == {None}
    finally:
        connection.close()


def test_the_published_baseline_block_carries_iso_dates_and_text_money() -> None:
    connection, store = _store()
    try:
        result = _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_CURRENT_PROJECT},
            baseline_rows=_snapshot_rows([("A-1", "1.1", "2026-01-05", "2026-01-09", "150.25", "USD")]),
        )
        root = next(row for row in result["baseline_rollup"] if row["wbs_id"] == "1")
        # The response is JSON-shaped, so the roll's ``date``/``Decimal`` values travel as the same text
        # the register stores; the two surfaces cannot report the node differently.
        assert root["baseline_planned_start"] == "2026-01-05"
        assert root["baseline_budgeted_cost"] == "150.25"
        assert root["baseline_activity_count"] == 1
        assert root["currency_mixed"] is False
        stored = {
            row["wbs_id"]: row for row in store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT)
        }["1"]
        assert stored["baseline_planned_start"] == root["baseline_planned_start"]
        assert stored["baseline_budgeted_cost"] == root["baseline_budgeted_cost"]
    finally:
        connection.close()


def test_a_run_that_never_read_the_slot_leaves_the_stored_baseline_rows_standing() -> None:
    connection, store = _store()
    try:
        _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_BASELINE, "baseline_id": "BL-1"},
            baseline_rows=_snapshot_rows([("A-1", "1.1", "2026-01-05", "2026-01-09", "150", "USD")]),
        )
        before = store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT)

        # A caller wired before this half existed, or one that only rolled current data: the register it
        # never read is not its to clear.
        result = _run(store)
        assert result["baseline_read"] is False
        assert result["baseline_rows_written"] == 0
        assert result["baseline_source_kind"] is None
        assert result["baseline_rollup"] == []
        assert store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT) == before
    finally:
        connection.close()


def test_an_unassigned_slot_reports_the_gap_and_writes_nothing() -> None:
    connection, store = _store()
    try:
        result = _run(store, baseline_source=None, baseline_rows=())
        assert result["baseline_read"] is True
        assert result["baseline_source_kind"] is None
        assert result["baseline_notes"] == [SUMMARIZE_NOTE_PROJECT_BASELINE_UNASSIGNED]
        assert result["baseline_rows_written"] == 0
        assert store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT) == ()
        # The current-data half still lands: a missing baseline choice is a note, not a failed run.
        assert result["rows_written"] == 4

        # An inherited register is likewise left standing, because the run has no source to attribute.
        _run(
            store,
            expected_revision=result["record_revision"],
            baseline_source={"kind": BASELINE_SOURCE_BASELINE, "baseline_id": "BL-1"},
            baseline_rows=_snapshot_rows([("A-1", "1.1", "2026-01-05", "2026-01-09", "150", "USD")]),
        )
        before = store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT)
        _run(store, baseline_source={"kind": ""}, baseline_rows=())
        assert store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT) == before
    finally:
        connection.close()


def test_an_assigned_baseline_without_activity_rows_reports_the_gap_and_writes_nothing() -> None:
    connection, store = _store()
    try:
        result = _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_BASELINE, "baseline_id": "BL-1"},
            baseline_rows=(),
        )
        assert result["baseline_notes"] == [SUMMARIZE_NOTE_BASELINE_HAS_NO_ACTIVITY_ROWS]
        assert result["baseline_source_kind"] == BASELINE_SOURCE_BASELINE
        assert result["baseline_source_id"] == "BL-1"
        assert result["baseline_rows_written"] == 0
        assert store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT) == ()
    finally:
        connection.close()


def test_a_second_run_overwrites_the_baseline_rows() -> None:
    connection, store = _store()
    try:
        first = _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_BASELINE, "baseline_id": "BL-1"},
            baseline_rows=_snapshot_rows([("A-1", "1.1", "2026-01-05", "2026-01-09", "150", "USD")]),
        )
        assert first["record_revision"] == 1
        second = _run(
            store,
            expected_revision=first["record_revision"],
            baseline_source={"kind": BASELINE_SOURCE_CURRENT_PROJECT},
            baseline_rows=_snapshot_rows([("A-2", "1.1.1", "2026-03-01", "2026-03-02", "60", "USD")]),
        )
        stored = store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT)
        # "Overwriting any previously calculated summary values": one revision per node, and the newer
        # source's numbers, never the two sources side by side.
        assert len(stored) == 4
        assert {row["source_kind"] for row in stored} == {BASELINE_SOURCE_CURRENT_PROJECT}
        assert {row["source_id"] for row in stored} == {None}
        assert [row["wbs_id"] for row in stored if row["baseline_activity_count"] == 1] == [
            "1",
            "1.1",
            "1.1.1",
        ]
        assert second["record_revision"] == 2
        assert store.get_state(tenant_id=TENANT, project_id=PROJECT)["record_revision"] == 2
    finally:
        connection.close()


def test_a_ceiling_that_reaches_no_node_writes_no_baseline_rows() -> None:
    connection, store = _store()
    try:
        _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_BASELINE, "baseline_id": "BL-1"},
            baseline_rows=_snapshot_rows([("A-1", "1.1", "2026-01-05", "2026-01-09", "150", "USD")]),
        )
        before = store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT)
        # The starting branch sits below the stored ceiling, so the roll is empty. An empty roll is not
        # a request to erase: printed p. 10 hands removal to the operator, not to a run.
        result = _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_CURRENT_PROJECT},
            baseline_rows=_snapshot_rows([("A-1", "1.1", "2026-01-05", "2026-01-09", "150", "USD")]),
            summarize_to_wbs_level=1,
            starting_wbs_id="1.1",
        )
        assert result["baseline_rollup"] == []
        assert result["baseline_rows_written"] == 0
        assert result["baseline_source_kind"] == BASELINE_SOURCE_CURRENT_PROJECT
        assert store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT) == before
    finally:
        connection.close()


# --- what the register refuses ---------------------------------------------------------------------


def test_a_source_that_does_not_name_one_real_slot_is_refused() -> None:
    """A half-named source is a caller that misread the slot, so nothing is rolled or stored."""

    connection, store = _store()
    try:
        for source in (
            {"kind": BASELINE_SOURCE_BASELINE},
            {"kind": BASELINE_SOURCE_CURRENT_PROJECT, "baseline_id": "BL-1"},
            {"kind": "SNAPSHOT", "baseline_id": "BL-1"},
            {"baseline_id": "BL-1"},
            "BL-1",
        ):
            with pytest.raises(ValueError, match="SUMMARIZE_BASELINE_SOURCE_INVALID"):
                _run(
                    store,
                    baseline_source=source,
                    baseline_rows=_snapshot_rows(
                        [("A-1", "1.1", "2026-01-05", "2026-01-09", "150", "USD")]
                    ),
                )
        assert store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT) == ()
        assert store.get_state(tenant_id=TENANT, project_id=PROJECT) is None
    finally:
        connection.close()


def test_a_malformed_baseline_source_cannot_erase_the_stored_register() -> None:
    connection, store = _store()
    try:
        _run(
            store,
            baseline_source={"kind": BASELINE_SOURCE_BASELINE, "baseline_id": "BL-1"},
            baseline_rows=_snapshot_rows([("A-1", "1.1", "2026-01-05", "2026-01-09", "150", "USD")]),
        )
        before = store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT)
        rolled = store.list_rows(tenant_id=TENANT, project_id=PROJECT)
        revision = store.get_state(tenant_id=TENANT, project_id=PROJECT)["record_revision"]

        with pytest.raises(ProjectSummaryError) as refused:
            store.replace_rows(
                tenant_id=TENANT,
                project_id=PROJECT,
                rows=(),
                summarized_at=NOW,
                # A source the assignment register cannot hold, and a current-project row that also
                # names a snapshot: both fail in binding, before the transaction opens.
                baseline_rows=[{"wbs_id": "1", "level": 1}],
                baseline_source_kind="SNAPSHOT",
                baseline_source_id=None,
            )
        assert refused.value.code == "INVALID_BASELINE_SOURCE"

        with pytest.raises(ProjectSummaryError) as also_refused:
            store.replace_rows(
                tenant_id=TENANT,
                project_id=PROJECT,
                rows=(),
                summarized_at=NOW,
                baseline_rows=[{"wbs_id": "1", "level": 1}],
                baseline_source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
                baseline_source_id="BL-1",
            )
        assert also_refused.value.code == "INVALID_BASELINE_SOURCE"

        assert store.list_baseline_rows(tenant_id=TENANT, project_id=PROJECT) == before
        assert store.list_rows(tenant_id=TENANT, project_id=PROJECT) == rolled
        assert store.get_state(tenant_id=TENANT, project_id=PROJECT)["record_revision"] == revision
    finally:
        connection.close()


def _binding_row(**overrides):
    row = {
        "wbs_id": "1.1",
        "level": 2,
        "baseline_activity_count": 1,
        "baseline_planned_start": "2026-01-05",
        "baseline_planned_finish": "2026-01-09",
        "baseline_budgeted_cost": "150",
        "currency": "USD",
        "currency_mixed": False,
    }
    row.update(overrides)
    return row


@pytest.mark.parametrize(
    ("row", "code"),
    [
        ({"wbs_id": None}, "INVALID_WBS_ID"),
        ({"wbs_id": ""}, "INVALID_WBS_ID"),
        ({"level": None}, "INVALID_WBS_LEVEL"),
        ({"level": "deep"}, "INVALID_WBS_LEVEL"),
        ({"baseline_planned_start": "01/05/2026"}, "INVALID_BASELINE_DATE"),
        ({"baseline_planned_start": "not-a-day"}, "INVALID_BASELINE_DATE"),
        (
            {"baseline_planned_start": "2026-01-09", "baseline_planned_finish": "2026-01-05"},
            "INVALID_BASELINE_RANGE",
        ),
    ],
)
def test_each_malformed_baseline_row_is_refused_by_name(row: dict, code: str) -> None:
    with pytest.raises(ProjectSummaryError) as refused:
        bind_baseline_rows(
            [_binding_row(**row)],
            source_kind=BASELINE_SOURCE_BASELINE,
            source_id="BL-1",
        )
    assert refused.value.code == code


def test_absence_is_bound_as_absence_while_an_unreadable_value_is_not() -> None:
    """A node with no date stores NULL; a node with a corrupt date stops the run.

    The distinction is the one ``_day_or_none`` states: absence is a fact the register can hold, a
    malformed value is a bug, and storing NULL for it would hide the difference forever.
    """

    bound = bind_baseline_rows(
        [_binding_row(baseline_planned_start=None, baseline_planned_finish=None)],
        source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
        source_id=None,
    )
    assert bound == [("1.1", 2, 1, None, None, "150", "USD", 0, BASELINE_SOURCE_CURRENT_PROJECT, None)]
    # A timestamp is a date the register can hold, canonicalised to the day it falls on.
    stamped = bind_baseline_rows(
        [_binding_row(baseline_planned_start=datetime(2026, 1, 5, 14, 30, tzinfo=timezone.utc))],
        source_kind=BASELINE_SOURCE_BASELINE,
        source_id="BL-1",
    )
    assert stamped[0][3] == "2026-01-05"
    with pytest.raises(ProjectSummaryError) as duplicated:
        bind_baseline_rows(
            [_binding_row(), _binding_row()],
            source_kind=BASELINE_SOURCE_BASELINE,
            source_id="BL-1",
        )
    assert duplicated.value.code == "DUPLICATE_BASELINE_WBS_ROW"
