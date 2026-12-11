"""SC-20: Help p.21's identity-field clause, taken field by field.

G57535-02 printed p.21 of 61 (corpus 15471-15478, whose sheet closes with "Page 21 of 61" at corpus 15501)
lists six fields and makes one prediction about all of them: "Changes you make to the following fields in a
reflection project will result in new entries being added to the source project when you merge a reflection
into the source project: Project ID, Activity ID, Resource ID, Role ID, Cost Account, and Price/Unit." The
clause then works the Activity ID case out in full (A1000 becomes A1005 and the source "now contains two
activities, A1000 and A1005, which are identical except for the Activity ID"), and that behavior is already
witnessed by ``test_a_renamed_activity_id_becomes_a_new_source_record`` in ``tests/test_scenario_merge.py``.

The other five fields are what this file is for, and they split by *where the value is stored*, which is what
decides whether "a new entry" is even a thing the Scenario Service can add:

* ``Cost Account`` is a column of the activity row itself (``ActivityMaster.cost_account_id``), and a column
  change travels the ``activity.update`` path, which rewrites the existing source row
  (``scenario_merge.py`` builds ``replace(source, scope=source_scope, **values)``). No second activity
  appears. Help's "new entries" is about keyed rows on other tables.
* ``Resource ID``, ``Role ID`` and ``Price/Unit`` key assignment and expense rows. The difference model never
  reads those tables at all: ``NOT_COMPARED_DOMAINS`` hands resources to the resource surface and costs to
  the cost surface (CMP-01 6.5-6.8), so there is no reflection-side edit that could merge into a new entry.
* ``Project ID`` is the reflection's own identity. It sits in ``_PROJECT_VOLUME_FIELDS`` precisely so that a
  difference in it reads as "two different projects" rather than "a change to merge", and the merge cannot
  rewrite the source project's id.

Each test below therefore witnesses the CUBI behavior and the reason it differs, without relaxing anything
Help does say: Activity ID keeps producing a second source record, and the merge still refuses to touch rows
the grid cannot mark.
"""

from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from pathlib import Path

import pytest

from construction_pm import activity_master_repository, scenario_diff, scenario_merge
from construction_pm.activity_master_repository import ActivityMaster
from construction_pm.backend_p0.models import BackendScope
from construction_pm.scenario_diff import (
    DOMAIN_ACTIVITIES,
    DOMAIN_PROJECT,
    FIELD_LABELS,
    NOT_COMPARED_DOMAINS,
    _PROJECT_VOLUME_FIELDS,
)
from construction_pm.scenario_merge import _ACTIVITY_FIELDS
from test_scenario_diff import _service as _difference_service
from test_scenario_merge import (
    Harness,
    _activity,
    _edited,
    _merge_service,
)
from test_scenario_service import PREVIEW_TENANT_ID, SOURCE

# This host keeps `construction_pm` editable-installed from another clone, and the package is a namespace
# package whose `__path__` merges both checkouts. A test that silently ran against the other tree would
# witness nothing about this branch, so the modules these tests read are pinned to this checkout.
CHECKOUT_ROOT = Path(__file__).resolve().parents[1]
for _label, _mod in (("scenario_diff", scenario_diff), ("scenario_merge", scenario_merge),
                     ("activity_master_repository", activity_master_repository)):
    _where = Path(_mod.__file__).resolve()
    assert _where.is_relative_to(CHECKOUT_ROOT / "src"), (
        f"{_label} resolved outside this checkout: {_where}"
    )


@pytest.fixture
def stack() -> Harness:
    harness = Harness()
    try:
        yield harness
    finally:
        harness.close()


def test_a_changed_cost_account_updates_the_source_activity_itself(stack: Harness) -> None:
    """p.21 names Cost Account among the fields whose edit "will result in new entries being added to the
    source project". In CUBI the value is a column of the activity row, so the merge applies it to the row the
    user edited and adds nothing: the source keeps one activity with the new account."""

    session_id, reflection_id = _edited(stack, ("A100", {"cost_account_id": "CA-SC20-QUANTITY"}))
    differences = _difference_service(stack).compare(
        session_id, reflection_id, now=stack.clock()
    )["result"]["differences"]
    row = next(item for item in differences if item["entity_id"] == "A100")
    detail = next(item for item in row["fields"] if item["field"] == "cost_account_id")
    assert detail["label"] == "Cost Account"
    assert detail["after"] == "CA-SC20-QUANTITY"

    result = _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    assert result["outcome"] == "applied"
    assert result["selection"]["operations"] == ["activity.update"]
    assert result["selection"]["not_applied"] == []
    assert result["not_applied"] == []

    merged = _activity(stack, SOURCE, "A100")
    assert merged is not None
    assert merged.cost_account_id == "CA-SC20-QUANTITY"
    # The divergence in one measurement: a column edit never reaches ``activity.create``, so the source ends
    # up with the same activity rows it started with, only re-accounted.
    source_ids = sorted(
        item.activity_id
        for item in stack.activities.list(BackendScope(PREVIEW_TENANT_ID, SOURCE, 0))
    )
    assert source_ids == ["A100", "A110"]
    assert "activity.create" not in result["selection"]["operations"]
    assert not [item for item in result["manual_deletion_required"] if item["entity_id"] == "A100"]


def test_the_activity_id_is_not_a_mergeable_field_at_all() -> None:
    """Why the rename case *has* to add a row: ``activity_id`` is stripped from the mergeable field set, so an
    id change can never be written as an update and only a reflection-only row (``STATUS_ADDED``) can carry a
    new id into the source. This is the mechanism behind p.21's A1000/A1005 example."""

    assert "activity_id" not in _ACTIVITY_FIELDS
    assert "cost_account_id" in _ACTIVITY_FIELDS
    assert FIELD_LABELS["cost_account_id"] == "Cost Account"
    # Every other p.21 field is absent from the mergeable column set of an activity row.
    for name in ("resource_id", "role_id", "price_unit"):
        assert name not in _ACTIVITY_FIELDS


def test_resource_and_cost_rows_are_outside_the_difference_model(stack: Harness) -> None:
    """p.21's Resource ID, Role ID and Price/Unit key assignment and expense rows. The Scenario Service never
    reads those tables: resources belong to the resource surface and costs to the cost surface, so the grid
    cannot offer the edit and the merge cannot add the entry. Listing the domains is what keeps that an
    explicit "not compared" instead of a silently empty band."""

    assert "resources" in NOT_COMPARED_DOMAINS
    assert "costs" in NOT_COMPARED_DOMAINS
    assert "resource surface" in NOT_COMPARED_DOMAINS["resources"]
    assert "cost surface" in NOT_COMPARED_DOMAINS["costs"]

    session_id, reflection_id = _edited(stack, ("A100", {"duration_value": Decimal("9")}))
    dsvc = _difference_service(stack)
    result = dsvc.compare(session_id, reflection_id, now=stack.clock())["result"]
    # The stored run replays the same difference set. Values are compared by their reported shape because the
    # payload stores typed values (`{"type": "decimal", "value": "9"}`) while the live result carries the
    # Python object, which is the documented difference between the two envelopes, not a changed comparison.
    replay = dsvc.latest_difference(session_id, reflection_id, now=stack.clock())

    def signature(rows):
        return sorted(
            (row["domain"], row["entity_id"], row["status"],
             tuple(sorted(detail["field"] for detail in row["fields"])))
            for row in rows
        )

    assert signature(replay["result"]["differences"]) == signature(result["differences"])
    assert signature(result["differences"]) == [
        ("activities", "A100", "updated", ("duration_value",))
    ]
    compared = {
        detail["field"]
        for row in result["differences"]
        if row["domain"] == DOMAIN_ACTIVITIES
        for detail in row["fields"]
    }
    # Non-vacuous: the edit above must be what the grid reports.
    assert "duration_value" in compared
    assert compared.isdisjoint({"resource_id", "role_id", "price_unit"})
    # And the served contract says so out loud rather than leaving an empty band.
    not_compared = result["coverage"]["not_compared"]
    assert "resource surface" in not_compared["resources"]
    assert "cost surface" in not_compared["costs"]


def test_the_source_project_keeps_its_own_identity_after_a_merge(stack: Harness) -> None:
    """p.21 also names Project ID. ``project_id`` is a volume field of the reflection's own identity, so a
    difference in it is the two projects being different and never a change to merge: after a merge the source
    still carries its own id, and the project band never reports ``project_id`` as a field."""

    assert "project_id" in _PROJECT_VOLUME_FIELDS

    session_id, reflection_id = _edited(stack, ("A100", {"name": "Pre-stress bed"}))
    summary = stack.store.get_for_tenant(PREVIEW_TENANT_ID, reflection_id)
    assert summary is not None
    stack.lifecycle.update_project(
        session_id,
        reflection_id,
        name=summary.name,
        description="Reflection-only note",
        expected_revision=summary.settings_revision,
        now=stack.clock(),
    )

    result = _difference_service(stack).compare(session_id, reflection_id, now=stack.clock())["result"]
    project_fields = {
        detail["field"]
        for row in result["differences"]
        if row["domain"] == DOMAIN_PROJECT
        for detail in row["fields"]
    }
    # Non-vacuous: the project band exists and reports the edit that was made...
    assert "description" in project_fields
    # ...while the identity field p.21 names is never offered as a change.
    assert "project_id" not in project_fields

    _merge_service(stack).merge(session_id, reflection_id, now=stack.clock())

    source = stack.store.get_for_tenant(PREVIEW_TENANT_ID, SOURCE)
    assert source is not None and source.project_id == SOURCE
    assert _activity(stack, SOURCE, "A100").name == "Pre-stress bed"


def test_activity_master_has_no_column_for_the_p21_assignment_fields() -> None:
    """The stored activity record carries no resource, role or price-unit column, which is the structural
    reason those three clauses of p.21 have no reflection-side surface in CUBI."""

    names = {meta.name for meta in fields(ActivityMaster)}
    assert "cost_account_id" in names
    assert names.isdisjoint({"resource_id", "role_id", "price_unit"})
