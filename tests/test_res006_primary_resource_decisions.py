"""RES-006's open decisions, taken against Help v26 and pinned.

The unit's own evidence bundle (`docs/workspace/evidence/line3-res006-primary-resource-2026-12-11/
res-006-audit-and-witness.md` §6, "Open decisions, costed, owner-owned") left five items undecided and
matrix line 123 repeats them. Under the owner's standing directive that line 2 decides against Help v26
rather than wait, three of the five turn out to have a corpus answer and are taken here; the other two —
control-room read latency on a 180-activity project, and the post-save repaint race in `apps/web` — are
engineering measures the Help book has nothing to say about, so they stay owner-owned and are reported
rather than answered. One sentence the bundle's first item rests on is also wrong: §6.1 says "Help does
not say what happens when a resource referenced as a primary resource is deleted", and the corpus says it
twice. And a coverage claim the row is missing turns out to be stale in the other direction — the Project
Checker already implements Help's primary-resource business rule, against a storage premise RES-006 has
since invalidated. Both are recorded below rather than repaired here.

Corpus (`docs/reference/help/engineering-v26/pages.txt`), printed page labels taken from the footer that
closes each page:

* p.54 of 66, *Delete a resource* — the Note "In most circumstances you should not delete resources.
  Instead, clear the Active checkbox." (9666-9667) and step 3, "If the resource you want to delete has
  activity assignments or other associated data, the Delete Resource dialog box appears. To delete the
  resource and reassign, or merge, the resource's associated data to its parent resource, choose Select
  Replacement Resource. … To delete the resource without reassigning its associated data, choose Delete
  Selected Resource." (9673-9677).
* p.28 of 49, the *Delete Resources* privilege — "When a resource is deleted, all historical data for
  that resource and its assignments is also deleted. … In most circumstances users should not delete
  reresources, but clear the Active option for the resource on the Resources tab" (26044-26050).
* pp.25-26 of 68, *Associate a primary resource with an activity* — reached through an activity that
  already exists: "Select the activity to which you want to associate a primary resource" / "Display
  Activity Details, then click the General tab" (11997-11999) / "In the Primary Resource field, click" /
  "Choose a resource, then click Select" (12011-12012).
* p.49 of 66 — "An activity's primary resource is typically the resource who is responsible for
  coordinating an activity's work" (9383-9385), stated under *Primary Resources* beside the assignment
  model rather than inside it.
* p.30 of 31, the Project Checker's *Business rule checks* — "it is P6 Professional business rules that
  ensure that a baseline can only be associated with one project at a time, and that if an activity has
  resources assigned one of them must be assigned as the primary resource" (24487-24492).
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from decimal import Decimal
import inspect
from pathlib import Path
import re
import sqlite3

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    ActivityPersistenceError,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import AuthorizationContext, default_project_policy
from construction_pm.backend_p0.models import BackendScope
from construction_pm.calendar_master_repository import SQLiteCalendarMasterRepository
from construction_pm.p6_field_registry import get_field
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_api import P6ResourceAPI
from construction_pm.p6_resource_master_repository import (
    P6Resource,
    ResourceInUseError,
    SQLiteP6ResourceRepository,
)
from construction_pm.project_checker import BUSINESS_RULE_CHECKS, run_check
from construction_pm.scheduling.activity import ActivityStatus, ActivityType
from construction_pm.scheduling.time_duration import DurationUnit

REPO_ROOT = Path(__file__).resolve().parents[1]
SCOPE = BackendScope("t1", "p1", 3)
RESOURCE_SURFACE = (
    "src/construction_pm/p6_resource_master_api.py",
    "src/construction_pm/p6_resource_master_repository.py",
    "src/construction_pm/http/project_lifecycle_routes.py",
)
CREATE_FORM_ANCHOR = '<form class="cp-activity-editor" data-activity-create-form>'
# ADM-004o moved the create form's markup from twelve literals inside one template into a single control map
# that two presentations page (`activityCreateControls` in apps/web/src/workspace-view.ts), because the New
# Activity Wizard and the flat form must be the same form. The pin below reads the form where it now lives;
# what it refuses has not changed.
CREATE_FORM_MAP_ANCHOR = "const activityCreateControls: Record<string, string> = {"
CREATE_FORM_FLAT_ORDER = "const flatOrder = ["
CREATE_FORM_FIELDS = (
    "activity_id",
    "name",
    "duration_value",
    "duration_unit",
    "wbs_id",
    "activity_type",
    "status",
    "status_code",
    "percent_complete_type",
    "duration_type",
    "cost_account_id",
    "leveling_priority",
)


def _auth() -> AuthorizationContext:
    return AuthorizationContext("t1", "p1", "u1", frozenset({"planner"}))


def _resource(resource_id: str = "R-1", **overrides: object) -> P6Resource:
    fields: dict[str, object] = {
        "tenant_id": "t1",
        "project_id": "p1",
        "project_revision": 3,
        "resource_id": resource_id,
        "name": "Civil Crew",
    }
    fields.update(overrides)
    return P6Resource(**fields)  # type: ignore[arg-type]


def _activity(**overrides: object) -> ActivityMaster:
    fields: dict[str, object] = {
        "scope": SCOPE,
        "activity_id": "A-PR",
        "duration_value": Decimal("5"),
        "duration_unit": DurationUnit.WORKING_DAY,
        "actual_start": date(2026, 11, 2),
        "record_revision": 3,
        "activity_type": ActivityType.TASK_DEPENDENT,
        "status": ActivityStatus.IN_PROGRESS,
        "name": "Pour pad footing",
    }
    fields.update(overrides)
    return ActivityMaster(**fields)  # type: ignore[arg-type]


def _services(connection: sqlite3.Connection) -> P6ResourceAPI:
    return P6ResourceAPI(
        SQLiteP6ResourceRepository(connection),
        default_project_policy(),
        SQLiteCalendarMasterRepository(connection),
    )


def test_d1_a_referenced_resource_survives_its_own_delete_and_the_caller_is_told_why() -> None:
    """D1 is answered *keep the refusal*, and the bundle's premise that Help is silent is corrected.

    §6.1 rests on "Help does not say what happens when a resource referenced as a primary resource is
    deleted." It does, twice: p.54 of 66 opens *Delete a resource* with "In most circumstances you should
    not delete resources. Instead, clear the Active checkbox.", and p.28 of 49 states the cost of ignoring
    that — "When a resource is deleted, all historical data for that resource and its assignments is also
    deleted … for all projects to which that resource was assigned". A refusal that reports the per-
    reference counts and writes nothing is therefore the corpus-aligned answer, not a CUBI invention; the
    served witness step `delete-refused-while-referenced` measures the same 409 from the other side.
    """
    connection = sqlite3.connect(":memory:")
    service = _services(connection)
    created = service.create(_resource(), auth_context=_auth())
    assert created["resource"]["is_active"] is True
    SQLiteActivityMasterRepository(connection).save(_activity(primary_resource_id="R-1"))

    with pytest.raises(ResourceInUseError) as blocked:
        service.delete(
            "t1", "p1", 3, "R-1", expected_revision=created["resource"]["record_revision"], auth_context=_auth()
        )
    assert str(blocked.value) == "RESOURCE_IN_USE"
    # Only the references that actually exist are reported, so the count is the whole explanation.
    assert blocked.value.dependencies == {"activity_primary_resources": 1}
    assert service.get("t1", "p1", 3, "R-1", auth_context=_auth()) is not None
    stored = SQLiteActivityMasterRepository(connection).get(SCOPE, "A-PR")
    assert stored is not None and stored.primary_resource_id == "R-1"

    # The guard is the reference, not the delete path: an unreferenced resource goes without ceremony.
    spare = service.create(_resource(resource_id="R-2"), auth_context=_auth())
    gone = service.delete(
        "t1", "p1", 3, "R-2", expected_revision=spare["resource"]["record_revision"], auth_context=_auth()
    )
    assert gone["deleted"] is True and gone["removed_rows"]["p6_resource_master"] == 1
    assert service.get("t1", "p1", 3, "R-2", auth_context=_auth()) is None


def test_d1_the_active_checkbox_help_recommends_is_a_stored_writable_flag() -> None:
    """Help's preferred route exists without deleting: the flag behind "clear the Active checkbox"."""
    connection = sqlite3.connect(":memory:")
    service = _services(connection)
    created = service.create(_resource(), auth_context=_auth())
    revision = created["resource"]["record_revision"]
    retired = service.update(
        _resource(is_active=False, record_revision=revision),
        expected_revision=revision,
        auth_context=_auth(),
    )
    assert retired["resource"]["is_active"] is False
    assert retired["resource"]["record_revision"] == revision + 1
    # A retired resource is still there for the activities that remember it as their coordinator.
    assert service.get("t1", "p1", 3, "R-1", auth_context=_auth()) is not None


def test_d1_the_dialogs_two_dispositions_are_booked_not_built() -> None:
    """What the corpus does describe and CUBI does not do: the Delete Resource dialog's two choices.

    p.54 of 66 offers *Select Replacement Resource* (reassign, or merge, the associated data to the parent
    resource) and *Delete Selected Resource* (delete without reassigning). Neither exists on the resource
    surface, so a referenced resource cannot be deleted at all — a narrower behaviour than Help's, which
    is why the gap is booked for the resource API's owner instead of answered here. This test is the
    tripwire: the day a disposition lands, it fails and matrix line 123 has to be re-scored.
    """
    parameters = set(inspect.signature(P6ResourceAPI.delete).parameters)
    assert parameters == {
        "self",
        "tenant_id",
        "project_id",
        "project_revision",
        "resource_id",
        "expected_revision",
        "auth_context",
    }, parameters
    surface = "\n".join((REPO_ROOT / relative).read_text(encoding="utf-8") for relative in RESOURCE_SURFACE)
    assert "Replacement" not in surface
    assert "RESOURCE_IN_USE" in surface, "the refusal this decision rests on has lost its code"


def _create_form_controls(client: str) -> tuple[list[str], dict[str, str], list[str]]:
    """The New Activity form's controls, read the way the product assembles them.

    Returns the control map's keys in declaration order, each key's own markup, and the order the flat branch
    lists them in. Every anchor is refused by name: an extraction that returned an empty list would read as
    "the form lost a control", and the reader would chase the form instead of the pin.
    """
    for anchor, what in (
        (CREATE_FORM_MAP_ANCHOR, "the create-form control map"),
        (CREATE_FORM_FLAT_ORDER, "the flat form's control order"),
        (CREATE_FORM_ANCHOR, "the flat create form itself"),
    ):
        if anchor not in client:
            raise ValueError("the pin lost its reading: %s is not in apps/web/src/workspace-view.ts" % what)
    start = client.index(CREATE_FORM_MAP_ANCHOR)
    block = client[start : client.index("\n  };", start)]
    entries = [(m.group(1), m.end()) for m in re.finditer(r"^    ([a-z_]+): `", block, re.M)]
    controls: dict[str, str] = {}
    for index, (key, from_pos) in enumerate(entries):
        to_pos = entries[index + 1][1] if index + 1 < len(entries) else len(block)
        controls[key] = block[from_pos:to_pos]
    flat_start = client.index(CREATE_FORM_FLAT_ORDER)
    flat = re.findall(r'"([a-z_]+)"', client[flat_start : client.index("];", flat_start)])
    return [key for key, _ in entries], controls, flat


def test_d2_the_field_belongs_to_activity_details_and_the_create_dialog_does_not_offer_it() -> None:
    """D2 is answered *no create-form control is missing*: Help puts the field on an existing activity.

    The procedure is "Select the activity … Display Activity Details, then click the General tab … In the
    Primary Resource field, click … Choose a resource, then click Select" — pp.25-26 of 68, an activity
    that already exists. The create dialog's twelve controls are therefore not an incomplete copy of the
    Help form; they are the create form, and the field lives in the Details editor, which is the leg the
    browser witness drove. If a thirteenth control is ever added, this pin fails so the row is rewritten
    rather than left describing the old split.
    """
    client = (REPO_ROOT / "apps" / "web" / "src" / "workspace-view.ts").read_text(encoding="utf-8")
    keys, controls, flat = _create_form_controls(client)
    assert keys == list(CREATE_FORM_FIELDS), "the create form no longer offers exactly these twelve controls"
    # Both presentations draw from the one map, so the guide cannot become a second writer of the form and
    # the flat branch cannot drop a control the wizard pages.
    assert flat == list(CREATE_FORM_FIELDS), "the flat form lists a different set than the map holds"
    assert "step.fields.map((name) => activityCreateControls[name])" in client, (
        "the wizard branch stopped drawing its panels from the create-form map"
    )
    for key, markup in controls.items():
        named = re.findall(r'name="([A-Za-z_]+)"', markup)
        assert named[:1] == [key], "control %s renders an element named %r" % (key, named[:1])
    assert "primary_resource" not in keys + flat
    assert not any("primary_resource" in markup for markup in controls.values()), (
        "the create form grew the Details-tab field Help does not put there"
    )

    editor = (REPO_ROOT / "apps" / "web" / "src" / "main.ts").read_text(encoding="utf-8")
    assert 'primaryResourceSelect.name = "primary_resource_id";' in editor


def test_d2_the_pin_refuses_planted_falsifications_rather_than_reading_empty() -> None:
    """The pin's own power, kept honest after ADM-004o moved where it reads.

    Four plants against the live source, each expected to be refused: a thirteenth control named for the
    Details-tab field, a control whose element carries a different name than its key, a flat order that drops
    one control, and a source where the map has moved out from under the pin. The last is the shape that
    matters most: a pin that answers "no controls" is a pin that answers nothing.
    """
    client = (REPO_ROOT / "apps" / "web" / "src" / "workspace-view.ts").read_text(encoding="utf-8")
    keys, controls, flat = _create_form_controls(client)
    assert (keys, flat) == (list(CREATE_FORM_FIELDS), list(CREATE_FORM_FIELDS))

    thirteenth = client.replace(
        CREATE_FORM_MAP_ANCHOR,
        CREATE_FORM_MAP_ANCHOR + '\n    primary_resource: `<label>Primary <select name="primary_resource"></select>`,',
        1,
    )
    assert thirteenth != client, "the plant did not land on the control map"
    planted_keys, planted_controls, _ = _create_form_controls(thirteenth)
    assert planted_keys != list(CREATE_FORM_FIELDS) and "primary_resource" in planted_controls

    map_start = client.index(CREATE_FORM_MAP_ANCHOR)
    map_end = client.index("\n  };", map_start)
    misnamed = (
        client[:map_start]
        + client[map_start:map_end].replace('<input name="duration_value"', '<input name="duration"', 1)
        + client[map_end:]
    )
    assert misnamed != client, "the plant did not land on the duration control"
    _, misnamed_controls, _ = _create_form_controls(misnamed)
    assert re.findall(r'name="([A-Za-z_]+)"', misnamed_controls["duration_value"])[:1] != ["duration_value"]

    flat_start = client.index(CREATE_FORM_FLAT_ORDER)
    flat_end = client.index("];", flat_start)
    dropped = (
        client[:flat_start]
        + client[flat_start:flat_end].replace('"cost_account_id", ', "", 1)
        + client[flat_end:]
    )
    assert dropped != client, "the plant did not land on the flat order"
    assert _create_form_controls(dropped)[2] == [k for k in CREATE_FORM_FIELDS if k != "cost_account_id"]

    for missing in (CREATE_FORM_MAP_ANCHOR, CREATE_FORM_FLAT_ORDER, CREATE_FORM_ANCHOR):
        stripped = client.replace(missing, "<moved>", 1)
        try:
            _create_form_controls(stripped)
        except ValueError as exc:
            assert "the pin lost its reading" in str(exc), exc
        else:
            raise AssertionError("the pin read a source whose anchor it no longer has: %r" % missing)


def test_d2_a_coordinator_is_an_activity_field_and_not_an_assignment_row() -> None:
    """D2's other half: Help states the primary resource beside the assignment set, not inside it.

    p.49 of 66 introduces it under *Primary Resources* as "the resource who is responsible for
    coordinating an activity's work", and the registry mirrors that split — `activity.primary_resource` is
    the writable General-tab field, `activity.primary_resource_id` is served, not written. So an activity
    can name a coordinator while carrying no assignment row, and the id is validated as an identity rather
    than resolved as a foreign key.
    """
    field = get_field("activity.primary_resource")
    assert field.display_name == "Primary Resource"
    assert field.writable and not field.computed
    served = get_field("activity.primary_resource_id")
    assert served.computed and not served.writable

    connection = sqlite3.connect(":memory:")
    repository = SQLiteActivityMasterRepository(connection)
    stored = repository.save(_activity(primary_resource_id="R-1"))
    assert stored.primary_resource_id == "R-1"
    for table, in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'p6_resource_assignment%'"
    ).fetchall():
        assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0, table

    with pytest.raises(ActivityPersistenceError, match="INVALID_PRIMARY_RESOURCE_ID"):
        repository.save(_activity(activity_id="A-PR-2", primary_resource_id="   "))


def test_d3_every_registry_read_materialises_the_catalogue_on_both_runtimes() -> None:
    """D3 is closed as the bundle describes it: one read-side hook, set by both compositions.

    CUBI-REF-003 served zero fields because the deployed path materialised the canonical catalogue on
    first read and the preview did not. The fix is the hook, so this pins the hook firing on a plain
    `list_fields`, and pins that neither runtime composition dropped it.
    """
    calls: list[object] = []

    class Repository:
        def list_fields(self, scope, registry_version, subject_area=None):
            return ()

    class TransactionManager:
        @contextmanager
        def transaction(self):
            yield

    service = _registry_service(Repository(), TransactionManager(), calls.append)
    service.list_fields(SCOPE, "p6-field-registry.v1")
    assert calls == [SCOPE]

    for relative in (
        "src/construction_pm/preview/runtime.py",
        "src/construction_pm/deployment/production_runtime.py",
    ):
        source = (REPO_ROOT / relative).read_text(encoding="utf-8")
        assert "presentation_initializer=" in source, relative


def _registry_service(repository: object, transaction_manager: object, initializer: object) -> object:
    from construction_pm.p6_field_registry_repository import P6FieldRegistryApplicationService

    return P6FieldRegistryApplicationService(
        repository=repository,  # type: ignore[arg-type]
        transaction_manager=transaction_manager,
        presentation_initializer=initializer,
    )


def test_booked_the_checkers_primary_resource_rule_cannot_see_the_column_res006_added() -> None:
    """Help's business-rule sentence is already checked, against a premise RES-006 made false.

    The bundle's §6 list, and matrix line 123 with it, do not mention that the Project Checker already
    carries the corpus sentence: p.30 of 31 gives two examples of P6's business rules, the baseline-one-
    project rule and "if an activity has resources assigned one of them must be assigned as the primary
    resource", and `project_checker.py` implements both, as BR-01 and BR-07. What it does not do is read
    the marker. BR-07's basis still states "Nothing in this build stores a primary marker", which was true
    when it was written and is not true now: RES-006 put `primary_resource_id` on the activity record. So
    the rule fires for every assigned activity, including one that names its coordinator, and it cannot be
    repaired from this unit — rewriting a checker rule is engine work on the checker's own line, booked
    there. This test is the tripwire that fails when BR-07 starts reading the activity column, which is the
    moment line 123 and §2.1 get re-scored.
    """
    br07 = next(check for check in BUSINESS_RULE_CHECKS if check.check_id == "BR-07")
    assert [check.check_id for check in BUSINESS_RULE_CHECKS] == [
        "BR-01",
        "BR-02",
        "BR-03",
        "BR-04",
        "BR-05",
        "BR-06",
        "BR-07",
    ]
    assert br07.severity == 4
    assert "must be assigned as the primary resource" in br07.basis
    assert "Nothing in this build stores a primary marker" in br07.basis
    assert br07.requires == ("p6_resource_assignment",)
    assert "activity_master" not in br07.sql

    connection = sqlite3.connect(":memory:")
    activities = SQLiteActivityMasterRepository(connection)
    columns = {row[1] for row in connection.execute("PRAGMA table_info(activity_master)").fetchall()}
    assert "primary_resource_id" in columns, columns

    activities.save(_activity(primary_resource_id="R-1"))
    _services(connection).create(_resource(), auth_context=_auth())
    SQLiteP6ResourceAssignmentRepository(connection).upsert(
        P6ResourceAssignment(scope=SCOPE, assignment_id="RA-1", activity_id="A-PR", resource_id="R-1")
    )

    result = run_check(connection, br07, tenant_id="t1", project_ids=["p1"])
    assert result.status == "ran"
    assert [finding.activity_id for finding in result.findings] == ["A-PR"], (
        "BR-07 no longer flags an activity that does record its coordinator — the stale premise is "
        "repaired, so re-score RES-006 rather than leaving this pin red"
    )
    assert result.findings[0].detail == "1 assignment(s), none marked primary"
