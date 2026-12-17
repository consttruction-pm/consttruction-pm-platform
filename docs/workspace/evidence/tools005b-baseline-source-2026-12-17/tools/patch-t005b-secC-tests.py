# -*- coding: utf-8 -*-
r"""Append Section C's route claims to ``tests/test_summarize.py``.

The blocks are appended verbatim after converting to the file's CRLF endings, and the run refuses if the
file moved out from under the anchor at its end. ``encoding="utf-8"`` is explicit on both sides: reading
without it decodes these em dashes through the ANSI locale codepage on this host.
"""

import pathlib
import sys

PATH = pathlib.Path("tests/test_summarize.py")
text = PATH.read_text(encoding="utf-8", newline="")
if not text.endswith("\r\n"):
    print("REFUSED: file does not end with a CRLF line")
    sys.exit(1)

DATE_IMPORT_OLD = "from datetime import datetime, timedelta, timezone\r\n"
DATE_IMPORT_NEW = "from datetime import date, datetime, timedelta, timezone\r\n"
if text.count(DATE_IMPORT_OLD) != 1 or DATE_IMPORT_NEW in text:
    print("REFUSED: datetime import anchor", text.count(DATE_IMPORT_OLD))
    sys.exit(1)
text = text.replace(DATE_IMPORT_OLD, DATE_IMPORT_NEW)

BLOCK = '''

# --- the route's Project Baseline field (ch. 11 printed p. 11 of 31, register p. 433) ----------------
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
        BASELINE_ROLE_PRIMARY,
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
    _assign_slot(fixture, BASELINE_SOURCE_BASELINE, "B-1")
    status, result = _call(fixture["app"], "POST", SUMMARIZE, body={})
    assert status == "200 OK", result
    item = result["projects"][0]
    assert item["baseline_source_id"] == "B-1"
    assert result["baseline_source_kinds"] == [BASELINE_SOURCE_BASELINE]
    assert result["baseline_notes"] == []
    assert result["baseline_rows_written"] == 3
    assert item["baseline_rollup"]

    _, catalogue = _call(fixture["app"], "GET", SUMMARIZE)
    assert catalogue["project_baseline"] == {
        "read": True,
        "kind": BASELINE_SOURCE_BASELINE,
        "baseline_id": "B-1",
        "assigned_at": catalogue["project_baseline"]["assigned_at"],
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
    _assign_slot(fixture, BASELINE_SOURCE_CURRENT_PROJECT)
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
'''

text = text + BLOCK.replace("\n", "\r\n")
PATH.write_text(text, encoding="utf-8", newline="")
raw = PATH.read_bytes()
print("OK: Section C claims appended")
print("bare LF lines:", raw.count(b"\n") - raw.count(b"\r\n"))
