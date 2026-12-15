"""SC-32: the records a merge leaves behind have to survive the trip from the plan to the operator.

G57535-02 printed page 113 of 187 ends its *Not in Reflection* entry with the instruction: "If major
elements of a project have been deleted from the reflection, you will have to manually delete them
from the source project if you do not want to keep the elements in the source project." The previous
unit put that sentence, with all six kinds it names, on the refused row and under the grid. The
sentence is still only half of what the operator has to act on: "them" is a set of records, and the
plan already knows which ones, in `manual_deletions`, which it ships as `manual_deletion_required`.

What was broken here is one level below the display defect SC-31 closed. The client's merge model had
no such field at all, so the list was dropped at the parser; the dialog's own localized next action
says "Delete the listed records from the source project by hand", and nothing on the screen or on the
paper had ever listed a record. These tests pin the contract that makes that sentence true:

* the wire name is the name the plan writes, so renaming it on either side is a red test rather than
  a silently empty list;
* the record's shape is the shape `_skip` produces, so a renamed field cannot degrade into a blank;
* the four protected domains are exactly the kinds the client knows how to name;
* the grid is not a substitute for the list, because the grid builds lines out of *shown* details
  while the list never looks at them;
* the instruction is only given when there is a list to point at, and the client has a translation for
  the id that instruction travels under.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from construction_pm import scenario_merge
from construction_pm.scenario_merge import (
    DELETE_LISTED_RECORDS_ACTION,
    MANUAL_DELETION_REASON,
    NON_DELETABLE_DOMAINS,
    OPEN_AND_SCHEDULE_SOURCE_ACTION,
    MergePlan,
    ScenarioMergeService,
)

CHECKOUT_ROOT = Path(__file__).resolve().parents[1]
_where = Path(scenario_merge.__file__).resolve()
assert _where.is_relative_to(CHECKOUT_ROOT / "src"), f"scenario_merge resolved outside this checkout: {_where}"

API_TS = CHECKOUT_ROOT / "apps" / "web" / "src" / "scenario-api.ts"
REASONS_TS = CHECKOUT_ROOT / "apps" / "web" / "src" / "scenario-reasons.ts"
DIALOG_TS = CHECKOUT_ROOT / "apps" / "web" / "src" / "scenario-merge-dialog.ts"
REPORT_TS = CHECKOUT_ROOT / "apps" / "web" / "src" / "scenario-difference-report.ts"

WIRE_FIELD = "manual_deletion_required"

# One difference row of the kind the plan refuses: a record the reflection no longer has, in a
# protected domain, with its band marked.
def reflection_gone_row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "domain": "wbs",
        "entity_id": "20014",
        "activity_id": "",
        "status": "not_in_reflection",
        "help_status": "Not in Reflection",
        "title": "1.2 Substructure",
        "subject_area": "WBS",
        "classification": "structure",
        "merge_selectable": True,
        "fields": [{"field": "name", "label": "Name", "value_before_merging": "1.2 Substructure",
                    "value_after_merging": "", "shown": True}],
    }
    row.update(overrides)
    return row


def plan_with(*rows: dict[str, Any]) -> MergePlan:
    return MergePlan(
        mode="default",
        marked=("A-1",),
        manual_deletions=[ScenarioMergeService._skip(row, MANUAL_DELETION_REASON) for row in rows],
    )


def source(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_the_wire_name_the_client_parses_is_the_name_the_plan_writes() -> None:
    """A field renamed on one side of the boundary is invisible to a substring search. The client's
    parser tolerates an absent list as an older payload, so a server-side rename would silently empty
    the work order instead of failing; this pin is what turns that into a red test."""

    plan = plan_with(reflection_gone_row())
    assert WIRE_FIELD in plan.as_dict(), sorted(plan.as_dict())
    assert plan.as_dict()[WIRE_FIELD] == plan.manual_deletions, "the payload must carry the plan's records"
    assert plan.as_dict()[WIRE_FIELD] is not plan.manual_deletions, "and it must carry a copy of them"

    api = source(API_TS)
    assert f"manual_deletion_required: readonly ScenarioManualDeletionRecord[]" in api, (
        "the client model no longer types the field the server sends"
    )
    assert re.search(r"value\.manual_deletion_required", api), "the client parser no longer reads the field"
    assert "manual_deletions" not in api, (
        "the client reads the plan's attribute name rather than the payload's key, which is the rename "
        "this test exists to catch"
    )


def test_the_record_shape_the_client_accepts_is_the_shape_the_plan_writes() -> None:
    """`_skip` is the only producer of these records. Every key it writes has to be a key the client
    keeps, and every key the client calls required has to be one `_skip` writes; either drift turns a
    named record into a blank line on the screen."""

    written = set(ScenarioMergeService._skip(reflection_gone_row(), MANUAL_DELETION_REASON))
    api = source(API_TS)
    required_block = re.search(r"const required = \[([^\]]*)\]", api)
    optional_block = re.search(r"const optional = \[([^\]]*)\]", api)
    assert required_block is not None and optional_block is not None, (
        "the client's record parser no longer declares which keys it needs"
    )
    assert len(re.findall(r"const optional = \[", api)) == 1, (
        "more than one parser declares an optional list; this pin must read the record parser's own"
    )
    required = {key.strip().strip('"') for key in required_block.group(1).split(",") if key.strip()}
    optional = {key.strip().strip('"') for key in optional_block.group(1).split(",") if key.strip()}
    assert required <= written, f"the client requires keys _skip does not write: {sorted(required - written)}"
    assert written <= required | optional, (
        f"_skip writes records the client would throw away: {sorted(written - required - optional)}"
    )


def test_the_kinds_the_client_names_are_the_domains_the_engine_protects() -> None:
    """Only a protected domain can appear in the list, and every one of them has to have a name in the
    interface language. A fifth protected domain would otherwise be printed under its raw code name."""

    names = re.findall(r'^\s+([a-z_]+): Object\.freeze\(\{ en:', source(REASONS_TS), re.MULTILINE)
    assert len(names) == len(set(names)), f"duplicate kind entries: {names}"
    assert set(names) == set(NON_DELETABLE_DOMAINS), (
        f"the client's kind table and the engine's protected domains differ: client {sorted(names)}, "
        f"engine {sorted(NON_DELETABLE_DOMAINS)}"
    )


def test_the_grid_cannot_carry_an_accounting_the_list_can() -> None:
    """The grid builds one line per *shown* detail and keys its reasons by (domain, entity_id). A record
    whose details are all hidden therefore produces no line at all, while the plan still refuses it.
    This is why the printout reads the list rather than the rows it is printed beside."""

    hidden = reflection_gone_row(fields=[
        {"field": "project.start_date", "label": "Start", "value_before_merging": "2026-01-01",
         "value_after_merging": "", "shown": False},
    ])
    plan = plan_with(hidden)
    grid = ScenarioMergeService._grid([hidden], plan)
    assert grid == [], "the fixture no longer exercises the case: the grid emitted a line for hidden details"
    assert len(plan.manual_deletions) == 1, "and the plan still knows the record was refused"

    # The other half of the same fact: a grid line is keyed by the record, so two refusals of one
    # entity under two bands share one reason slot, while the list keeps both records.
    twin = [
        reflection_gone_row(activity_id="A-1"),
        reflection_gone_row(activity_id="A-2"),
    ]
    twin_plan = plan_with(*twin)
    twin_grid = ScenarioMergeService._grid(twin, twin_plan)
    assert len(twin_plan.manual_deletions) == 2
    assert len({(item["domain"], item["entity_id"]) for item in twin_grid}) == 1, (
        f"the grid now distinguishes the bands, so the reason map no longer collapses: {twin_grid}"
    )


def test_the_instruction_is_only_given_when_there_is_a_list_to_point_at() -> None:
    """The service appends "Delete the listed records…" when, and only when, the plan refused records.
    The sentence promises a list; this is the half that keeps the promise from being made about
    nothing."""

    empty = MergePlan(mode="default", marked=("A-1",))
    scheduling = "Open and schedule the source project after merging changes"
    actions = ScenarioMergeService._next_actions(empty)
    # The sentence's own sheet cite is pinned where the client reads it, in the dialog's tests; what
    # this pin is about is the length of the list, so it matches the part the operator acts on.
    assert len(actions) == 1 and actions[0].startswith(scheduling), (
        f"the scheduling instruction is the only next action when nothing is refused: {actions}"
    )
    assert ScenarioMergeService._next_action_keys(empty) == [OPEN_AND_SCHEDULE_SOURCE_ACTION]
    assert empty.as_dict()[WIRE_FIELD] == [], "nothing refused, nothing listed"

    plan = plan_with(reflection_gone_row())
    keys = ScenarioMergeService._next_action_keys(plan)
    assert keys == [OPEN_AND_SCHEDULE_SOURCE_ACTION, DELETE_LISTED_RECORDS_ACTION], keys
    assert len(keys) == len(ScenarioMergeService._next_actions(plan)), "ids and sentences travel together"
    assert any("listed records" in line for line in ScenarioMergeService._next_actions(plan)), (
        "the sentence has to keep the word the list answers for"
    )


def test_the_client_has_a_translation_for_the_action_id_the_service_emits() -> None:
    """DEC-008 sends the id next to the English sentence so a Persian screen can answer in Persian.
    An id with no entry falls back to the server's English, which is survivable and still a gap; this
    pin keeps the one id this clause depends on covered."""

    ids = re.findall(r'^  ([a-z_]+): \(locale\) =>$', source(DIALOG_TS), re.MULTILINE)
    assert sorted(ids) == sorted([OPEN_AND_SCHEDULE_SOURCE_ACTION, DELETE_LISTED_RECORDS_ACTION]), ids
    english, persian = re.findall(
        r'delete_listed_records_manually: \(locale\) =>\s*\n\s*t\(\s*\n\s*locale,\s*\n\s*"([^"]+)",\s*\n\s*"([^"]+)",',
        source(DIALOG_TS),
    )[0]
    assert "listed records" in english, english
    assert persian and "حذف" in persian, f"the Persian action line loses the instruction: {persian}"


def test_both_surfaces_read_the_list_rather_than_only_storing_it() -> None:
    """The defect class is a parsed field nobody displays. Pin the read on each surface, so a later
    refactor has to break a test to drop the list back into the model."""

    dialog = source(DIALOG_TS)
    assert "response.manual_deletion_required" in dialog, "the dialog does not read the list it is given"
    assert "data-scenario-manual-deletion-list" in dialog, "and has no element to show it in"
    report = source(REPORT_TS)
    assert "report.manualDeletions" in report, "the printout does not read the list"
    assert "data-report-manual-deletion-record" in report, "and prints no line for a record"
    assert "manualDeletions: new Set(" in report, "the model counts the records it prints"


def test_a_response_without_the_list_is_still_a_response() -> None:
    """`manual_deletion_required` is additive to the v1 contract, exactly as `next_action_keys` was:
    the client tolerates its absence and refuses a value that is present and not a list. Pinned here
    because the tolerance is what makes an empty list on screen mean two different things."""

    api = source(API_TS)
    tolerant = re.search(r"if \(value\.manual_deletion_required !== undefined && !Array\.isArray", api)
    assert tolerant, "the client no longer distinguishes an absent list from a malformed one"
    absent_is_empty = re.search(r"value\.manual_deletion_required === undefined\s*\?\s*\[\s*\]", api)
    assert absent_is_empty, "an absent list is no longer read as none"


def test_the_reason_the_records_carry_is_the_sentence_the_operator_already_read() -> None:
    """One fact, one sentence: the record list and the grid rows have to speak with the same words, or
    the printout contradicts itself a few lines apart."""

    plan = plan_with(reflection_gone_row(), reflection_gone_row(entity_id="20015", domain="activities",
                                                                activity_id="A-7"))
    assert len(plan.manual_deletions) == 2
    for item in plan.manual_deletions:
        assert item["reason"] == MANUAL_DELETION_REASON, item
        assert item["domain"] in NON_DELETABLE_DOMAINS, item
        assert item["status"] == "not_in_reflection", item
    with pytest.raises(KeyError):
        ScenarioMergeService._skip({"domain": "wbs"}, MANUAL_DELETION_REASON)
