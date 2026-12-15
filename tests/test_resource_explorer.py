"""TRK-003: the Resource Explorer projection reads real SQLite tracking stores.

Help G57535-02 Ch. 8 documents the window, its Select View / Filter By / Group and
Sort By controls, and the sentence "To display data in the current layout for a
resource element, click the element in the Resource Explorer window" (printed
p. 13 of 31). Each test below drives one of those documented controls against
persisted ``p6_resource_master`` / ``p6_resource_assignment`` /
``p6_resource_assignment_period`` / ``p6_role`` / ``p6_role_resource`` rows, so a
regression here means the pane would show numbers that no stored fact supports.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentPeriodValue,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_master_repository import (
    P6Resource,
    SQLiteP6ResourceRepository,
)
from construction_pm.p6_role_dictionary_repository import (
    P6RoleResource,
    SQLiteP6RoleDictionaryRepository,
)
from construction_pm.p6_role_repository import P6Role, SQLiteP6RoleRepository
from construction_pm.resource_explorer import (
    NO_PRIMARY_ROLE,
    RESOURCE_EXPLORER_VERSION,
    ResourceExplorerAPI,
    ResourceExplorerError,
    ResourceExplorerRequest,
    ResourceExplorerService,
    ResourceExplorerSources,
)
from construction_pm.resource_security import MODE_NODES, ResourceAccess
from construction_pm.tracking_layout import FilterRow

NOW = datetime(2026, 11, 2, 8, 0, tzinfo=timezone.utc)
SCOPE = BackendScope("t1", "p1", 7)
AUTH = AuthorizationContext("t1", "p1", "u1", frozenset({"planner"}))

# Two resources under one parent, one material with no role, and one assignment
# that stores no role id, so every documented bucket has a row behind it.
RESOURCES = (
    ("R-CIV", "Civil Crew", None, True, "labor", "h"),
    ("R-CIV-1", "Civil Crew Alpha", "R-CIV", True, "labor", "h"),
    ("R-CIV-2", "Civil Crew Beta", "R-CIV", False, "labor", "h"),
    ("R-EOR", "Survey Team", None, True, "nonlabor", "h"),
    ("R-CON", "Concrete", None, True, "material", "m3"),
)
ASSIGNMENTS = (
    # id, activity, resource, role, units, actual, remaining, pc, ac, rc, currency
    ("A1", "ACT-1", "R-CIV-1", "ROLE-WORK", "8", "2", "6", "800", "200", "600", "USD"),
    ("A2", "ACT-2", "R-CIV-2", "ROLE-WORK", "4", "0", "4", "400", "0", "400", "USD"),
    ("A3", "ACT-1", "R-EOR", "ROLE-DES", "6", "6", "0", "300", "300", "0", "USD"),
    ("A4", "ACT-3", "R-CON", None, "10", "1", "9", "50", "5", "45", "USD"),
)
PERIODS = (
    ("A1", "R-CIV-1", "2026-10-05", "3", "300"),
    ("A1", "R-CIV-1", "2026-10-07", "5", "500"),
    ("A2", "R-CIV-2", "2026-10-06", "4", "400"),
    ("A3", "R-EOR", "2026-10-14", "6", "300"),
    ("A4", "R-CON", "2026-10-20", "10", "50"),
)
# One primary role per resource, plus a non-primary grant that must still count as
# dictionary membership in the role view without becoming the resource's primary.
ROLE_GRANTS = (
    ("ROLE-WORK", "R-CIV-1", "expert", True),
    ("ROLE-DES", "R-CIV-1", "skilled", False),
    ("ROLE-DES", "R-EOR", "master", True),
)


class Stores:
    """The five persisted stores the projection is allowed to read."""

    def __init__(self) -> None:
        self.connection = sqlite3.connect(":memory:")
        self.resources = SQLiteP6ResourceRepository(self.connection)
        self.assignments = SQLiteP6ResourceAssignmentRepository(self.connection)
        self.periods = SQLiteP6ResourceAssignmentPeriodRepository(self.connection)
        self.roles = SQLiteP6RoleRepository(self.connection)
        self.role_dictionary = SQLiteP6RoleDictionaryRepository(self.connection)

    def sources(self, **overrides) -> ResourceExplorerSources:
        fields = {
            "resource_repository": self.resources,
            "assignment_repository": self.assignments,
            "period_repository": self.periods,
            "role_repository": self.roles,
            "role_dictionary_repository": self.role_dictionary,
        }
        fields.update(overrides)
        return ResourceExplorerSources(**fields)

    def service(self, **overrides) -> ResourceExplorerService:
        return ResourceExplorerService(self.sources(**overrides))


@pytest.fixture()
def stores() -> Stores:
    holder = Stores()
    for resource_id, name, parent, active, resource_type, uom in RESOURCES:
        holder.resources.save(
            P6Resource(
                SCOPE.tenant_id, SCOPE.project_id, SCOPE.project_revision,
                resource_id, name, resource_type, parent, None, None, uom, None, active,
            )
        )
    for role_id, name in (("ROLE-WORK", "Work Crew"), ("ROLE-DES", "Design")):
        holder.roles.save(
            P6Role(
                SCOPE.tenant_id, SCOPE.project_id, SCOPE.project_revision,
                role_id, name, None, 0, None, True,
            )
        )
    for (
        assignment_id,
        activity_id,
        resource_id,
        role_id,
        units,
        actual,
        remaining,
        planned_cost,
        actual_cost,
        remaining_cost,
        currency,
    ) in ASSIGNMENTS:
        holder.assignments.upsert(
            P6ResourceAssignment(
                SCOPE,
                assignment_id,
                activity_id,
                resource_id,
                role_id,
                Decimal(units),
                Decimal(actual),
                Decimal(remaining),
                Decimal(planned_cost),
                Decimal(actual_cost),
                Decimal(remaining_cost),
                None,
                currency,
            )
        )
    for assignment_id, resource_id, period_start, units, cost in PERIODS:
        holder.periods.upsert(
            P6ResourceAssignmentPeriodValue(
                SCOPE, assignment_id, "ACT-X", resource_id, period_start,
                Decimal(units), Decimal(cost),
            )
        )
    for role_id, resource_id, proficiency, is_primary in ROLE_GRANTS:
        holder.role_dictionary.save_role_resource(
            P6RoleResource(
                SCOPE.tenant_id, SCOPE.project_id, SCOPE.project_revision,
                role_id, resource_id, proficiency, is_primary, 0,
            )
        )
    return holder


def _build(stores: Stores, request: ResourceExplorerRequest, **overrides):
    return stores.service(**overrides).build(SCOPE, request=request)


def _keys(payload) -> list[str]:
    return [str(element["key"]) for element in payload["elements"]]


def _element(payload, key: str):
    for element in payload["elements"]:
        if element["key"] == key:
            return element
    raise AssertionError(f"{key} missing from {_keys(payload)}")


def _group(payload, key: str):
    for group in payload["groups"]:
        if group["key"] == key:
            return group
    raise AssertionError(f"{key} missing from {[g['key'] for g in payload['groups']]}")


def _warning_codes(payload) -> list[str]:
    return [str(entry["code"]) for entry in payload["warnings"]]


# --- Select View ▸ By Resource (printed p. 13) -------------------------------


def test_resource_view_is_the_default_and_carries_the_project_scope(stores: Stores) -> None:
    payload = _build(stores, ResourceExplorerRequest())
    assert payload["contract_version"] == RESOURCE_EXPLORER_VERSION
    assert payload["scope"] == {
        "tenant_id": "t1",
        "project_id": "p1",
        "project_revision": 7,
    }
    assert payload["request"] == {
        "view": "resource",
        "filter": "current_project",
        "group": "level",
        "group_field": None,
        "sort": "resource_id",
        "direction": "asc",
        "scale": "week",
        "filter_combinator": "all",
        "filter_rows": [],
        "selected": [],
    }
    # Every number comes from the stored rows: five resources in the project
    # dictionary, four assignments across three activities, all in USD.
    assert payload["basis"] == {
        "assignments": "persisted_assignments",
        "periods": "persisted_assignment_periods",
        "resource_master": "persisted_resource_master",
        "primary_role": "role_dictionary_primary_flag",
        "scope": "project",
    }
    totals = payload["totals"]
    assert totals["planned_units"] == "28"
    assert totals["actual_units"] == "9"
    assert totals["remaining_units"] == "19"
    assert totals["planned_cost"] == "1550"
    assert totals["assignment_count"] == 4
    assert totals["activity_count"] == 3
    assert totals["currency"] == "USD"
    assert payload["divergence"][0]["code"] == "ENTERPRISE_FILTER_SCOPE_PROJECT"


def test_default_grouping_orders_children_under_their_parent(stores: Stores) -> None:
    payload = _build(stores, ResourceExplorerRequest())
    assert _keys(payload) == [
        "resource:R-CIV",
        "resource:R-CIV-1",
        "resource:R-CIV-2",
        "resource:R-CON",
        "resource:R-EOR",
    ]
    parent = _element(payload, "resource:R-CIV")
    child = _element(payload, "resource:R-CIV-1")
    assert (parent["level"], parent["tree_level"]) == (0, 0)
    assert (child["level"], child["tree_level"]) == (1, 1)
    assert child["parent_resource_id"] == "R-CIV"
    assert payload["groups"] == []
    # "Default to show resources by level" — the level is the stored parent chain,
    # not the row position, so a sort change cannot renumber it.
    assert child["assignment_count"] == 1
    assert child["activity_ids"] == ["ACT-1"]


def test_list_grouping_is_flat_and_keeps_the_requested_sort(stores: Stores) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(group="list", sort="planned_units", direction="desc"),
    )
    assert payload["groups"] == []
    assert _keys(payload) == [
        "resource:R-CON",
        "resource:R-CIV-1",
        "resource:R-EOR",
        "resource:R-CIV-2",
        "resource:R-CIV",
    ]
    assert all("tree_level" not in element for element in payload["elements"])
    assert all(element["group_key"] is None for element in payload["elements"])


def test_resource_rows_carry_the_time_phased_buckets(stores: Stores) -> None:
    payload = _build(stores, ResourceExplorerRequest())
    # 2026-10-05 and 2026-10-07 are in the Monday-anchored week that starts
    # 2026-10-05, so the two stored period rows collapse into one bucket.
    assert _element(payload, "resource:R-CIV-1")["periods"] == [
        {"bucket": "2026-10-05", "units": "8", "cost": "800"}
    ]
    assert _element(payload, "resource:R-CON")["periods"] == [
        {"bucket": "2026-10-19", "units": "10", "cost": "50"}
    ]
    assert _element(payload, "resource:R-CIV")["periods"] == []


@pytest.mark.parametrize(
    ("scale", "expected"),
    [
        ("day", [("2026-10-05", "3"), ("2026-10-07", "5")]),
        ("week", [("2026-10-05", "8")]),
        ("month", [("2026-10-01", "8")]),
    ],
)
def test_scale_rebuckets_the_same_stored_periods(
    stores: Stores, scale: str, expected: list
) -> None:
    payload = _build(stores, ResourceExplorerRequest(scale=scale))
    periods = _element(payload, "resource:R-CIV-1")["periods"]
    assert [(entry["bucket"], entry["units"]) for entry in periods] == expected
    assert payload["request"]["scale"] == scale


# --- Filter By (printed p. 17) -----------------------------------------------


def test_filter_all_active_drops_the_inactive_crew(stores: Stores) -> None:
    payload = _build(
        stores, ResourceExplorerRequest(resource_filter="all_active", group="list")
    )
    assert _keys(payload) == [
        "resource:R-CIV",
        "resource:R-CIV-1",
        "resource:R-CON",
        "resource:R-EOR",
    ]
    assert payload["totals"]["planned_units"] == "24"
    assert _element(payload, "resource:R-CIV-1")["is_active"] is True


def test_filter_all_and_current_project_differ_only_by_scope(stores: Stores) -> None:
    every = _build(stores, ResourceExplorerRequest(resource_filter="all", group="list"))
    current = _build(stores, ResourceExplorerRequest(group="list"))
    assert _keys(every) == _keys(current)
    # The Help's All Resources is enterprise-wide; CUBI's resource master is
    # project-scoped, so the payload names that divergence instead of pretending.
    assert every["divergence"][0]["code"] == "ENTERPRISE_FILTER_SCOPE_PROJECT"
    assert every["basis"]["scope"] == "project"


def test_filter_current_project_keeps_an_assignment_without_a_master_row(stores: Stores) -> None:
    stores.assignments.upsert(
        P6ResourceAssignment(
            SCOPE, "A5", "ACT-4", "R-GONE", "ROLE-WORK",
            Decimal("2"), Decimal("0"), Decimal("2"),
            Decimal("20"), Decimal("0"), Decimal("20"), None, "USD", None, None,
        )
    )
    payload = _build(stores, ResourceExplorerRequest(group="list"))
    row = _element(payload, "resource:R-GONE")
    assert row["in_master"] is False
    assert row["name"] == "R-GONE"
    assert row["assignment_count"] == 1


def test_filter_customize_applies_every_row_of_the_parameter_table(stores: Stores) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(
            resource_filter="customize",
            group="list",
            filter_rows=(FilterRow("resource_type", "is", "labor"), FilterRow("is_active", "is", "true")),
        ),
    )
    assert _keys(payload) == ["resource:R-CIV", "resource:R-CIV-1"]


def test_filter_customize_any_combinator_widens_the_row_set(stores: Stores) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(
            resource_filter="customize",
            group="list",
            filter_combinator="any",
            filter_rows=(
                FilterRow("resource_type", "is", "material"),
                FilterRow("primary_role", "is", "ROLE-DES"),
            ),
        ),
    )
    assert _keys(payload) == ["resource:R-CON", "resource:R-EOR"]


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (FilterRow("primary_role", "is empty", None), ["resource:R-CIV", "resource:R-CIV-2", "resource:R-CON"]),
        (FilterRow("primary_role", "is not empty", None), ["resource:R-CIV-1", "resource:R-EOR"]),
        (FilterRow("name", "contains", "Crew"), ["resource:R-CIV", "resource:R-CIV-1", "resource:R-CIV-2"]),
        (FilterRow("resource_id", "begins with", "R-CIV"), ["resource:R-CIV", "resource:R-CIV-1", "resource:R-CIV-2"]),
        (FilterRow("resource_type", "is one of", "labor,nonlabor"), ["resource:R-CIV", "resource:R-CIV-1", "resource:R-CIV-2", "resource:R-EOR"]),
        # A blank field has no number to order, so a relational row matches nothing.
        (FilterRow("unit_of_measure", "is greater than", "1"), []),
    ],
)
def test_filter_customize_grammar_is_the_tracking_layout_grammar(
    stores: Stores, row: FilterRow, expected: list
) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(
            resource_filter="customize", group="list", sort="resource_id", filter_rows=(row,)
        ),
    )
    assert _keys(payload) == expected


def test_filter_customize_without_rows_keeps_everything_and_warns(stores: Stores) -> None:
    payload = _build(stores, ResourceExplorerRequest(resource_filter="customize", group="list"))
    assert len(payload["elements"]) == 5
    assert "RESOURCE_EXPLORER_FILTER_ROWS_EMPTY" in _warning_codes(payload)


# --- Group and Sort By (printed p. 16) ---------------------------------------


def test_group_primary_role_totals_the_role_and_each_resource(stores: Stores) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(group="primary_role", resource_filter="all", sort="resource_id"),
    )
    # The Tip: "the resource profile displays a total for the code or role, as well
    # as for each resource assigned to the code or role".
    assert [(g["key"], g["element_count"], g["planned_units"]) for g in payload["groups"]] == [
        ("primary_role:ROLE-DES", 1, "6"),
        ("primary_role:ROLE-WORK", 1, "8"),
        (f"primary_role:{NO_PRIMARY_ROLE}", 3, "14"),
    ]
    assert _group(payload, "primary_role:ROLE-DES")["element_keys"] == ["resource:R-EOR"]
    assert _element(payload, "resource:R-CIV-1")["group_key"] == "primary_role:ROLE-WORK"
    assert _element(payload, "resource:R-CIV")["primary_role"] is None
    assert _element(payload, "resource:R-CIV")["primary_role_basis"] == "no_primary_role_recorded"
    assert _element(payload, "resource:R-CIV-1")["primary_role_basis"] == "role_dictionary_primary_flag"
    # A group's activity count is the union of its members' activities, and its
    # units are their sum: Unassigned holds R-CIV (no assignment), R-CIV-2 and R-CON.
    unassigned = _group(payload, f"primary_role:{NO_PRIMARY_ROLE}")
    assert unassigned["activity_count"] == 2
    assert unassigned["assignment_count"] == 2
    assert unassigned["remaining_units"] == "13"


def test_group_customize_names_the_field_and_labels_a_blank(stores: Stores) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(
            group="customize", group_field="resource_type", resource_filter="all", sort="resource_id"
        ),
    )
    assert [(g["key"], g["label"], g["element_count"]) for g in payload["groups"]] == [
        ("resource_type:labor", "labor", 3),
        ("resource_type:material", "material", 1),
        ("resource_type:nonlabor", "nonlabor", 1),
    ]
    assert _element(payload, "resource:R-CON")["group_label"] == "material"


def test_group_customize_on_is_active_labels_active_and_inactive(stores: Stores) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(
            group="customize", group_field="is_active", resource_filter="all", sort="resource_id"
        ),
    )
    assert [(g["key"], g["label"], g["element_count"]) for g in payload["groups"]] == [
        ("is_active:Active", "Active", 4),
        ("is_active:Inactive", "Inactive", 1),
    ]


def test_grouping_a_filtered_parent_places_the_child_at_the_root(stores: Stores) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(
            resource_filter="customize",
            filter_rows=(FilterRow("resource_id", "is", "R-CIV-1"),),
        ),
    )
    child = _element(payload, "resource:R-CIV-1")
    assert child["tree_level"] == 0
    # The excluded ancestor is not invented; the row is shown and named as detached.
    assert child["detached"] is True
    assert child["level"] == 1


# --- Select View ▸ By Role (printed p. 13) -----------------------------------


def test_role_view_aggregates_assignments_and_dictionary_membership(stores: Stores) -> None:
    payload = _build(stores, ResourceExplorerRequest(view="role", group="list"))
    assert _keys(payload) == ["role:ROLE-DES", "role:ROLE-WORK", f"role:{NO_PRIMARY_ROLE}"]
    work = _element(payload, "role:ROLE-WORK")
    assert work["assignment_count"] == 2
    assert work["planned_units"] == "12"
    assert work["resource_ids"] == ["R-CIV-1", "R-CIV-2"]
    assert work["synthetic"] is False
    design = _element(payload, "role:ROLE-DES")
    # R-CIV-1 is granted to Design as a non-primary skill, so Design's membership
    # includes it while the resource's primary role stays Work Crew.
    assert design["resource_ids"] == ["R-CIV-1", "R-EOR"]
    assert design["periods"] == [{"bucket": "2026-10-12", "units": "6", "cost": "300"}]
    assert payload["totals"]["planned_units"] == "28"


def test_role_view_buckets_assignments_without_a_role_and_says_so(stores: Stores) -> None:
    payload = _build(stores, ResourceExplorerRequest(view="role", group="list"))
    unassigned = _element(payload, f"role:{NO_PRIMARY_ROLE}")
    assert unassigned["synthetic"] is True
    assert unassigned["in_dictionary"] is False
    assert unassigned["resource_ids"] == ["R-CON"]
    assert unassigned["assignment_count"] == 1
    assert {"code": "RESOURCE_EXPLORER_ASSIGNMENT_WITHOUT_ROLE", "count": 1} in payload["warnings"]


def test_role_view_group_by_parent_role_and_customize_filter(stores: Stores) -> None:
    grouped = _build(
        stores,
        ResourceExplorerRequest(view="role", group="customize", group_field="parent_role_id"),
    )
    assert [(g["key"], g["element_count"]) for g in grouped["groups"]] == [
        (f"parent_role_id:{NO_PRIMARY_ROLE}", 3)
    ]
    filtered = _build(
        stores,
        ResourceExplorerRequest(
            view="role",
            role_filter="customize",
            group="list",
            filter_rows=(FilterRow("name", "contains", "Design"),),
        ),
    )
    assert _keys(filtered) == ["role:ROLE-DES"]


def test_role_view_current_project_uses_the_assigned_roles(stores: Stores) -> None:
    payload = _build(
        stores, ResourceExplorerRequest(view="role", role_filter="current_project", group="list")
    )
    assert _keys(payload) == ["role:ROLE-DES", "role:ROLE-WORK", f"role:{NO_PRIMARY_ROLE}"]
    assert payload["basis"]["role_membership"] == "role_dictionary_resources"


# --- "click the element in the Resource Explorer window" (printed p. 13) ------


def test_selection_rollups_the_clicked_element_and_names_an_unknown_key(stores: Stores) -> None:
    payload = _build(
        stores,
        ResourceExplorerRequest(selected=("resource:R-CIV-1", "resource:NOPE")),
    )
    selection = payload["selection"]
    assert selection["requested"] == ["resource:R-CIV-1", "resource:NOPE"]
    assert selection["resolved"] == ["resource:R-CIV-1"]
    assert selection["unknown"] == ["resource:NOPE"]
    assert selection["resource_ids"] == ["R-CIV-1"]
    assert selection["period_basis"] == "persisted_assignment_periods"
    assert selection["totals"]["planned_units"] == "8"
    assert selection["totals"]["periods"] == [
        {"bucket": "2026-10-05", "units": "8", "cost": "800"}
    ]


def test_selecting_a_group_header_resolves_its_members_once(stores: Stores) -> None:
    group_key = f"parent_role_id:{NO_PRIMARY_ROLE}"
    payload = _build(
        stores,
        ResourceExplorerRequest(
            view="role",
            group="customize",
            group_field="parent_role_id",
            selected=(group_key, f"role:{NO_PRIMARY_ROLE}", "role:NOPE"),
        ),
    )
    selection = payload["selection"]
    assert selection["resolved"] == [group_key]
    # The child row is inside the selected header, so it is named as superseded
    # instead of adding its assignments to the profile a second time.
    assert selection["superseded"] == [f"role:{NO_PRIMARY_ROLE}"]
    assert selection["unknown"] == ["role:NOPE"]
    assert selection["resource_ids"] == ["R-CIV-1", "R-CIV-2", "R-CON", "R-EOR"]
    assert selection["totals"]["assignment_count"] == 4
    assert selection["totals"]["planned_units"] == "28"
    assert selection["totals"]["periods"] == [
        {"bucket": "2026-10-05", "units": "12", "cost": "1200"},
        {"bucket": "2026-10-12", "units": "6", "cost": "300"},
        {"bucket": "2026-10-19", "units": "10", "cost": "50"},
    ]


def test_selection_without_any_key_reports_no_period_basis(stores: Stores) -> None:
    payload = _build(stores, ResourceExplorerRequest())
    selection = payload["selection"]
    assert selection["requested"] == []
    assert selection["resolved"] == []
    assert selection["unknown"] == []
    assert selection["superseded"] == []
    assert selection["resource_ids"] == []
    assert selection["period_basis"] == "none_selected"
    assert selection["totals"]["planned_units"] == "0"
    assert selection["totals"]["assignment_count"] == 0
    assert selection["totals"]["periods"] == []


# --- Absent stores are reported, never invented ------------------------------


def test_missing_master_and_period_stores_are_reported_as_unavailable(stores: Stores) -> None:
    payload = stores.service(resource_repository=None, period_repository=None).build(
        SCOPE, request=ResourceExplorerRequest()
    )
    assert payload["basis"]["resource_master"] == "unavailable"
    assert payload["basis"]["periods"] == "unavailable"
    assert payload["security"] is None
    assert "RESOURCE_EXPLORER_MASTER_UNAVAILABLE" in _warning_codes(payload)
    # Without the dictionary the assignment rows are still real facts, so the pane
    # shows them by id with no type, no level and no periods rather than inventing a
    # master record for them.
    assert _keys(payload) == [
        "resource:R-CIV-1",
        "resource:R-CIV-2",
        "resource:R-CON",
        "resource:R-EOR",
    ]
    row = _element(payload, "resource:R-CIV-1")
    assert row["in_master"] is False
    assert row["name"] == "R-CIV-1"
    assert row["resource_type"] is None
    assert row["level"] == 0
    assert row["unit_of_measure"] is None
    assert row["is_active"] is None
    assert row["periods"] == []
    role_view = stores.service(role_repository=None, period_repository=None).build(
        SCOPE, request=ResourceExplorerRequest(view="role", group="list")
    )
    codes = _warning_codes(role_view)
    assert "RESOURCE_EXPLORER_ROLE_MASTER_UNAVAILABLE" in codes
    assert "RESOURCE_EXPLORER_PERIOD_SOURCE_UNAVAILABLE" in codes
    assert role_view["basis"]["roles"] == "assignment_role_ids"


def test_missing_assignment_store_leaves_zeroed_rows(stores: Stores) -> None:
    payload = stores.service(assignment_repository=None).build(
        SCOPE, request=ResourceExplorerRequest()
    )
    assert "RESOURCE_EXPLORER_ASSIGNMENT_SOURCE_UNAVAILABLE" in _warning_codes(payload)
    assert payload["totals"]["planned_units"] == "0"
    assert payload["totals"]["currency"] is None
    # Current Project's Resources is the project dictionary, so rows still appear
    # with zero assignments rather than an empty pane.
    assert len(payload["elements"]) == 5


def test_assigning_a_new_primary_role_demotes_the_previous_one(stores: Stores) -> None:
    # The dictionary itself keeps "one primary role per resource", so the explorer
    # reads that fact rather than enforcing it: granting Work Crew as R-EOR's
    # primary moves Design's grant to a plain skill row.
    stores.role_dictionary.save_role_resource(
        P6RoleResource(
            SCOPE.tenant_id, SCOPE.project_id, SCOPE.project_revision,
            "ROLE-WORK", "R-EOR", "expert", True, 0,
        )
    )
    payload = _build(
        stores,
        ResourceExplorerRequest(group="primary_role", resource_filter="all", sort="resource_id"),
    )
    assert _element(payload, "resource:R-EOR")["primary_role"] == "ROLE-WORK"
    assert [(g["key"], g["element_count"]) for g in payload["groups"]] == [
        ("primary_role:ROLE-WORK", 2),
        (f"primary_role:{NO_PRIMARY_ROLE}", 3),
    ]
    design = stores.role_dictionary.list_role_resources(
        SCOPE.tenant_id, SCOPE.project_id, SCOPE.project_revision, "ROLE-DES"
    )
    by_resource = {str(item.resource_id): bool(item.is_primary) for item in design}
    assert by_resource == {"R-CIV-1": False, "R-EOR": False}


def test_conflicting_primary_rows_in_the_table_are_refused(stores: Stores) -> None:
    stores.role_dictionary.save_role_resource(
        P6RoleResource(
            SCOPE.tenant_id, SCOPE.project_id, SCOPE.project_revision,
            "ROLE-WORK", "R-EOR", "expert", True, 0,
        )
    )
    # A legacy or hand-edited database can still hold two primary rows for one
    # resource. The projection names the resource instead of picking a winner.
    stores.connection.execute(
        "UPDATE p6_role_resource SET is_primary=1 WHERE role_id='ROLE-DES' AND resource_id='R-EOR'"
    )
    with pytest.raises(ResourceExplorerError) as excinfo:
        stores.service().build(SCOPE, request=ResourceExplorerRequest())
    assert excinfo.value.code == "RESOURCE_PRIMARY_ROLE_CONFLICT"
    assert excinfo.value.detail == "R-EOR"


# --- Request validation (named codes, no silent reinterpretation) -------------


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"view": "activity"}, "RESOURCE_EXPLORER_VIEW"),
        ({"resource_filter": "all_paused"}, "RESOURCE_EXPLORER_RESOURCE_FILTER"),
        ({"view": "role", "role_filter": "all_active"}, "RESOURCE_EXPLORER_ROLE_FILTER"),
        ({"group": "wbs"}, "RESOURCE_EXPLORER_GROUP"),
        ({"group": "customize"}, "RESOURCE_EXPLORER_GROUP_FIELD"),
        ({"group": "customize", "group_field": "status"}, "RESOURCE_EXPLORER_GROUP_FIELD"),
        ({"group": "list", "group_field": "resource_type"}, "RESOURCE_EXPLORER_GROUP_FIELD_NOT_APPLICABLE"),
        ({"sort": "duration"}, "RESOURCE_EXPLORER_SORT"),
        ({"direction": "down"}, "RESOURCE_EXPLORER_DIRECTION"),
        ({"scale": "quarter"}, "RESOURCE_EXPLORER_SCALE"),
        ({"filter_combinator": "maybe"}, "RESOURCE_EXPLORER_FILTER_COMBINATOR"),
        ({"resource_filter": "customize", "filter_rows": (FilterRow("status", "is", "x"),)}, "RESOURCE_EXPLORER_FILTER_FIELD_UNAVAILABLE"),
        ({"resource_filter": "customize", "filter_rows": (FilterRow("name", "is", ""),)}, "RESOURCE_EXPLORER_FILTER_VALUE_REQUIRED"),
        ({"resource_filter": "customize", "filter_rows": (FilterRow("name", "equals", "x"),)}, "RESOURCE_EXPLORER_FILTER_OPERATOR"),
        ({"resource_filter": "customize", "filter_rows": (FilterRow("name", "is empty", "x"),)}, "RESOURCE_EXPLORER_FILTER_VALUE_FORBIDDEN"),
        ({"view": "role", "group": "primary_role"}, "RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE"),
    ],
)
def test_invalid_requests_are_refused_by_name(stores: Stores, kwargs: dict, code: str) -> None:
    with pytest.raises(ResourceExplorerError) as excinfo:
        stores.service().build(SCOPE, request=ResourceExplorerRequest(**kwargs))
    assert excinfo.value.code == code


def test_more_than_forty_filter_rows_is_refused(stores: Stores) -> None:
    rows = tuple(FilterRow("name", "contains", f"x{i}") for i in range(41))
    with pytest.raises(ResourceExplorerError) as excinfo:
        stores.service().build(
            SCOPE, request=ResourceExplorerRequest(resource_filter="customize", filter_rows=rows)
        )
    assert excinfo.value.code == "RESOURCE_EXPLORER_FILTER_ROWS_LIMIT"


def test_query_parsing_maps_the_pane_state_and_validates_it(stores: Stores) -> None:
    request = ResourceExplorerRequest.from_query(
        {
            "view": "resource",
            "filter": "all",
            "group": "primary_role",
            "sort": "planned_units",
            "direction": "desc",
            "scale": "month",
            "selected": "resource:R-EOR,resource:R-EOR",
            "filter_rows": "resource_type:is=labor",
        }
    )
    assert request.resource_filter == "all"
    assert request.group == "primary_role"
    assert request.scale == "month"
    assert request.selected == ("resource:R-EOR",)
    assert request.filter_rows == (FilterRow("resource_type", "is", "labor"),)
    payload = _build(stores, request)
    # Grouped output is header-major: groups in key order, members inside each group
    # still in the requested sort order (planned_units desc).
    assert _keys(payload) == [
        "resource:R-EOR",
        "resource:R-CIV-1",
        "resource:R-CON",
        "resource:R-CIV-2",
        "resource:R-CIV",
    ]
    assert _element(payload, "resource:R-CIV-1")["periods"] == [
        {"bucket": "2026-10-01", "units": "8", "cost": "800"}
    ]


def test_query_rejects_a_malformed_filter_row_and_a_foreign_option() -> None:
    with pytest.raises(ResourceExplorerError) as excinfo:
        ResourceExplorerRequest.from_query({"filter_rows": "name labor"})
    assert excinfo.value.code == "RESOURCE_EXPLORER_FILTER_ROW_SHAPE"
    # "all_active" is a resource filter, so the role view refuses it rather than
    # reading it as a role option.
    with pytest.raises(ResourceExplorerError) as excinfo:
        ResourceExplorerRequest.from_query({"view": "role", "filter": "all_active"})
    assert excinfo.value.code == "RESOURCE_EXPLORER_ROLE_FILTER"


def test_json_filter_rows_keep_a_comma_inside_a_value(stores: Stores) -> None:
    # The pane sends the JSON encoding because "is one of" takes a comma list, which
    # the comma-separated clause encoding could not carry.
    request = ResourceExplorerRequest.from_query(
        {
            "view": "resource",
            "filter": "customize",
            "filter_rows": '[{"field":"resource_type","is":"is one of","value":"labor,material"}]',
        }
    )
    assert request.filter_rows == (FilterRow("resource_type", "is one of", "labor,material"),)
    payload = _build(stores, request)
    assert len(payload["elements"]) == 4

    with pytest.raises(ResourceExplorerError) as excinfo:
        ResourceExplorerRequest.from_query({"filter_rows": "[1,2]"})
    assert excinfo.value.code == "RESOURCE_EXPLORER_FILTER_ROW_SHAPE"
    with pytest.raises(ResourceExplorerError) as excinfo:
        ResourceExplorerRequest.from_query({"filter_rows": "[{\"field\":\"name\"}]"})
    assert excinfo.value.code == "RESOURCE_EXPLORER_FILTER_ROW_SHAPE"
    with pytest.raises(ResourceExplorerError) as excinfo:
        ResourceExplorerRequest.from_query({"filter_rows": "[not json"})
    assert excinfo.value.code == "RESOURCE_EXPLORER_FILTER_ROW_SHAPE"


def test_as_dict_round_trips_the_active_filter(stores: Stores) -> None:
    role_view = ResourceExplorerRequest.from_query({"view": "role", "filter": "customize"})
    assert role_view.as_dict()["filter"] == "customize"
    assert role_view.role_filter == "customize"
    assert role_view.resource_filter == "current_project"


# --- Resource security (printed p. 13 bullets, admin guide p. 81) ------------


class _StubSecurity:
    def __init__(self, access: ResourceAccess) -> None:
        self.access = access
        self.calls: list[dict] = []

    def access_for(self, **kwargs) -> ResourceAccess:
        self.calls.append(kwargs)
        return self.access


def _restricted(visible: set) -> _StubSecurity:
    return _StubSecurity(
        ResourceAccess(MODE_NODES, frozenset(visible), tuple(sorted(visible)), "resource-nodes", False)
    )


def test_security_hides_resources_outside_the_granted_nodes(stores: Stores) -> None:
    security = _restricted({"R-CIV-1"})
    api = ResourceExplorerAPI(stores.service(), default_project_policy(), resource_security=security)
    payload = api.read(SCOPE, auth_context=AUTH, request=ResourceExplorerRequest(resource_filter="all", group="list"))
    assert _keys(payload) == ["resource:R-CIV-1"]
    assert payload["security"]["mode"] == MODE_NODES
    assert payload["security"]["visible_count"] == 1
    assert set(security.calls[0]["pairs"]) == {
        ("R-CIV", ""),
        ("R-CIV-1", "R-CIV"),
        ("R-CIV-2", "R-CIV"),
        ("R-EOR", ""),
        ("R-CON", ""),
    }


def test_current_project_keeps_restricted_rows_and_reports_the_carveout(stores: Stores) -> None:
    api = ResourceExplorerAPI(
        stores.service(), default_project_policy(), resource_security=_restricted({"R-CIV-1"})
    )
    payload = api.read(SCOPE, auth_context=AUTH, request=ResourceExplorerRequest(group="list"))
    assert len(payload["elements"]) == 5
    carveout = next(
        entry
        for entry in payload["warnings"]
        if entry["code"] == "RESOURCE_EXPLORER_SECURITY_CARVEOUT"
    )
    assert carveout["count"] == 4
    assert carveout["resource_ids"] == ["R-CIV", "R-CIV-2", "R-CON", "R-EOR"]


def test_unrestricted_security_resolves_without_filtering(stores: Stores) -> None:
    security = _StubSecurity(
        ResourceAccess("all", frozenset(), (), "admin-superuser", True)
    )
    api = ResourceExplorerAPI(stores.service(), default_project_policy(), resource_security=security)
    payload = api.read(SCOPE, auth_context=AUTH, request=ResourceExplorerRequest(resource_filter="all_active", group="list"))
    assert len(payload["elements"]) == 4
    assert _warning_codes(payload) == []
    assert payload["security"]["unrestricted"] is True


def test_role_view_does_not_consult_resource_security(stores: Stores) -> None:
    security = _restricted({"R-CIV-1"})
    api = ResourceExplorerAPI(stores.service(), default_project_policy(), resource_security=security)
    payload = api.read(SCOPE, auth_context=AUTH, request=ResourceExplorerRequest(view="role", group="list"))
    assert security.calls == []
    assert payload["security"] is None
    assert len(payload["elements"]) == 3


# --- API authorization -------------------------------------------------------


class _DenyPolicy:
    def is_allowed(self, auth_context, permission) -> bool:
        return False


def test_read_requires_project_read_permission(stores: Stores) -> None:
    from construction_pm.application.authorization import AuthorizationError

    api = ResourceExplorerAPI(stores.service(), _DenyPolicy())
    with pytest.raises(AuthorizationError) as excinfo:
        api.read(SCOPE, auth_context=AUTH)
    assert str(excinfo.value) == "RESOURCE_EXPLORER_READ_NOT_AUTHORIZED"


def test_read_refuses_a_cross_scope_request(stores: Stores) -> None:
    from construction_pm.application.authorization import AuthorizationError

    api = ResourceExplorerAPI(stores.service(), default_project_policy())
    other = AuthorizationContext("t2", "p1", "u1", frozenset({"planner"}))
    with pytest.raises(AuthorizationError) as excinfo:
        api.read(SCOPE, auth_context=other)
    assert str(excinfo.value) == "CROSS_SCOPE_ACCESS"


def test_read_defaults_to_the_documented_pane_state(stores: Stores) -> None:
    api = ResourceExplorerAPI(stores.service(), default_project_policy())
    payload = api.read(SCOPE, auth_context=AUTH)
    assert payload["request"]["filter"] == "current_project"
    assert payload["request"]["group"] == "level"
    assert payload["security"] is None


# --- HTTP route --------------------------------------------------------------


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary("p1", tenant_id, "Project One", 7),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != "p1":
            return None
        return ProjectSummary("p1", tenant_id, "Project One", 7)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


def _router(stores: Stores, roles=frozenset({"planner"})) -> ProjectLifecycleHttpRoutes:
    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    service = ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    return ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        resource_explorer_api=ResourceExplorerAPI(
            stores.service(), default_project_policy()
        ),
    )


def _call(router, path, session="s1", method="GET"):
    status, _, raw = router.handle(method, path, cookies={"cp_session": session})
    return status, json.loads(raw)


def test_http_explorer_read_returns_the_projection(stores: Stores) -> None:
    router = _router(stores)
    status, body = _call(
        router,
        "/api/projects/p1/tracking/resource-explorer?view=resource&filter=all"
        "&group=primary_role&scale=week&sort=planned_units&direction=desc"
        "&selected=resource:R-CIV-1",
    )
    assert status == 200, body
    assert body["contract_version"] == RESOURCE_EXPLORER_VERSION
    assert body["scope"] == {"tenant_id": "t1", "project_id": "p1", "project_revision": 7}
    assert [group["key"] for group in body["groups"]] == [
        "primary_role:ROLE-DES",
        "primary_role:ROLE-WORK",
        f"primary_role:{NO_PRIMARY_ROLE}",
    ]
    assert body["selection"]["resolved"] == ["resource:R-CIV-1"]
    assert body["request"] == {
        "view": "resource",
        "filter": "all",
        "group": "primary_role",
        "group_field": None,
        "sort": "planned_units",
        "direction": "desc",
        "scale": "week",
        "filter_combinator": "all",
        "filter_rows": [],
        "selected": ["resource:R-CIV-1"],
    }


def test_http_explorer_read_maps_named_errors_to_bad_requests(stores: Stores) -> None:
    router = _router(stores)
    status, body = _call(router, "/api/projects/p1/tracking/resource-explorer?scale=hour")
    assert status == 400
    assert body["code"] == "RESOURCE_EXPLORER_SCALE"

    status, body = _call(router, "/api/projects/p1/tracking/resource-explorer?view=role&group=primary_role")
    assert status == 400
    assert body["code"] == "RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE"


def test_http_explorer_read_accepts_the_panes_json_filter_rows(stores: Stores) -> None:
    router = _router(stores)
    query = (
        "?filter=customize&group=list"
        "&filter_rows=%5B%7B%22field%22%3A%22resource_type%22%2C%22is%22%3A%22is%20one%20of%22"
        "%2C%22value%22%3A%22labor%2Cmaterial%22%7D%5D"
    )
    status, body = _call(router, f"/api/projects/p1/tracking/resource-explorer{query}")
    assert status == 200, body
    assert body["request"]["filter_rows"] == [
        {"field": "resource_type", "is": "is one of", "value": "labor,material"}
    ]
    assert len(body["elements"]) == 4

    status, body = _call(
        router, "/api/projects/p1/tracking/resource-explorer?filter_rows=bad%3Arow"
    )
    assert status == 400
    assert body["code"] == "RESOURCE_EXPLORER_FILTER_OPERATOR"


def test_http_explorer_read_is_project_and_session_guarded(stores: Stores) -> None:
    router = _router(stores)
    status, body = _call(router, "/api/projects/other/tracking/resource-explorer")
    assert status == 403
    assert body["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"

    status, body = _call(router, "/api/projects/p1/tracking/resource-explorer", session=None)
    assert status == 401


def test_http_explorer_read_rejects_writes(stores: Stores) -> None:
    router = _router(stores)
    status, body = _call(
        router, "/api/projects/p1/tracking/resource-explorer", method="POST"
    )
    assert status == 400
    assert body["code"] == "RESOURCE_EXPLORER_METHOD_NOT_ALLOWED"


def test_http_route_is_absent_until_the_composition_provides_an_api(stores: Stores) -> None:
    session = AuthenticatedSession("s1", "u1", "t1", frozenset({"planner"}), NOW + timedelta(hours=1))
    service = ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    router = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
    )
    status, _ = _call(router, "/api/projects/p1/tracking/resource-explorer")
    assert status == 404
