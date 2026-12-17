"""TRK-003 end-to-end: the Resource Explorer read over the *composed* production application.

Help G57535-02 Ch. 8 prints the window as part of the tracking workspace: "Resource Explorer
window" (printed p. 12 of 31), "Specify how resources are listed in the Resource Explorer
window" (p. 13/14), "Group and sort resources in the Resource Explorer window" (p. 16) and
"Filter resources in the Resource Explorer window" (p. 17). Every one of those surfaces is a
read of stored facts: the resource dictionary, the role dictionary, the assignments and their
time-phased periods.

Why this file exists. The browser witness (``apps/web/e2e/resource-explorer-v26.mjs``) drives
the preview runtime, and the preview passes its tracking repositories to the composition
(``src/construction_pm/preview/runtime.py:2566-2573``), so the pane reads correctly there. The
deployment builds a narrower graph in ``deployment/production_runtime.py`` and until this unit
passed none of those repositories, so ``production_composition.py:970-989`` never built
``ResourceExplorerAPI``, the router branch at ``project_lifecycle_routes.py:4400`` stayed
unmounted, and the deployed app answered ``404 ROUTE_NOT_FOUND`` for
``/api/projects/<id>/tracking/resource-explorer`` while the same build served the tracking
page. The architecture gate ``test_every_guarded_router_surface_is_mounted_or_declared``
reported it; the tests below pin both halves of the answer -- the stores reach the read, and
without them the namespace really is unmounted.

No stub stands in for the part that matters. The five stores the explorer reads are the real
SQLite repositories over one shared connection, and the HTTP target is the application
:func:`construction_pm.http.production_composition.build_project_lifecycle_wsgi_app` returns,
mounted additively the way ``production_runtime`` mounts it. Decimal rollups are compared to
the rows written, not to values this file recomputes.

Limits this file does not claim away: the security grant is not composed here
(``tracking_resource_security`` stays unset), so the read reports ``security: null``. The
deployed grant object is pinned by name in
``tests/architecture/test_production_runtime_route_wiring.py``, and that a restricted grant
narrows rows needs a configured deployment -- recorded as a limit in
``docs/workspace/evidence/resource-explorer-v26-2026-12-13/summary.md``, not proven below.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
from urllib.parse import quote

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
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
from construction_pm.resource_explorer import RESOURCE_EXPLORER_VERSION
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry

PROJECT = "P-1"
TENANT = "T-1"
REVISION = 7
NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
SCOPE = BackendScope(TENANT, PROJECT, REVISION)
EXPLORER = f"/api/projects/{PROJECT}/tracking/resource-explorer"


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary(PROJECT, tenant_id, "Resource Explorer Witness", REVISION),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "Resource Explorer Witness", REVISION)


def _stores() -> dict:
    """The explorer's inputs as the deployed app has them: real repositories, one connection.

    Two resources are written on purpose. ``R-CREW`` carries an assignment, so it rolls up
    units, cost, an activity and a period strip. ``R-IDLE`` exists only in the resource
    dictionary, so the read has to separate a resource with work from one with none -- the
    distinction the pane's In Master column states.

    The primary role is written through the role dictionary's own grant
    (``is_primary=True``) rather than inferred: the read refuses to guess a primary role from
    an assignment alone (``resource_explorer.py:892-915``), and Help lists the role as the
    resource's own attribute.
    """

    connection = sqlite3.connect(":memory:")
    resources = SQLiteP6ResourceRepository(connection)
    roles = SQLiteP6RoleRepository(connection)
    role_dictionary = SQLiteP6RoleDictionaryRepository(connection)
    assignments = SQLiteP6ResourceAssignmentRepository(connection)
    periods = SQLiteP6ResourceAssignmentPeriodRepository(connection)

    for resource_id, name in (("R-CREW", "Civil Crew"), ("R-IDLE", "Idle Crew")):
        resources.save(
            P6Resource(
                tenant_id=TENANT,
                project_id=PROJECT,
                project_revision=REVISION,
                resource_id=resource_id,
                name=name,
                resource_type="labor",
                unit_of_measure="h",
            )
        )
    roles.save(
        P6Role(
            tenant_id=TENANT,
            project_id=PROJECT,
            project_revision=REVISION,
            role_id="R-ENGINEER",
            name="Engineer",
        )
    )
    role_dictionary.save_role_resource(
        P6RoleResource(
            tenant_id=TENANT,
            project_id=PROJECT,
            project_revision=REVISION,
            role_id="R-ENGINEER",
            resource_id="R-CREW",
            proficiency="expert",
            is_primary=True,
        )
    )
    assignments.upsert(
        P6ResourceAssignment(
            scope=SCOPE,
            assignment_id="AS-CREW",
            activity_id="A-1",
            resource_id="R-CREW",
            role_id="R-ENGINEER",
            units=Decimal("40"),
            actual_units=Decimal("16"),
            remaining_units=Decimal("24"),
            planned_cost=Decimal("4000.50"),
            actual_cost=Decimal("1600.25"),
            remaining_cost=Decimal("2400.25"),
            unit="h",
            currency="USD",
        )
    )
    # Two stored months on one assignment. Under the month scale the bucket count is the row
    # count, so the strip can be compared with the rows instead of with a label.
    for period_start, units, cost in (
        ("2026-11-01", "24", "2400.00"),
        ("2026-12-01", "16", "1600.50"),
    ):
        periods.upsert(
            P6ResourceAssignmentPeriodValue(
                scope=SCOPE,
                assignment_id="AS-CREW",
                activity_id="A-1",
                resource_id="R-CREW",
                period_start=period_start,
                units=Decimal(units),
                cost=Decimal(cost),
            )
        )
    connection.commit()
    return {
        "connection": connection,
        "resources": resources,
        "roles": roles,
        "role_dictionary": role_dictionary,
        "assignments": assignments,
        "periods": periods,
    }


def _app(*, with_tracking: bool = True):
    session = AuthenticatedSession(
        "s1", "witness", TENANT, frozenset({"project_admin"}), NOW + timedelta(hours=1)
    )
    lifecycle = ProjectLifecycleAPI(
        ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    )
    stores = _stores()
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    tracking = (
        {
            # Exactly the keyword set production_runtime now passes. The composition builds
            # ResourceExplorerAPI from these (production_composition.py:970-989); the
            # deployment deliberately does not build or pass the API itself.
            "tracking_resource_repository": stores["resources"],
            "tracking_resource_assignment_repository": stores["assignments"],
            "tracking_resource_period_repository": stores["periods"],
            "tracking_role_repository": stores["roles"],
            "tracking_role_dictionary_repository": stores["role_dictionary"],
        }
        if with_tracking
        else {}
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle,
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(stores["connection"]),
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=SQLiteCalculationContextRepository(
            stores["connection"]
        ),
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        **tracking,
    )
    return app, stores


def _call(app, method: str, query: str = ""):
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": EXPLORER,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": "0",
        "HTTP_COOKIE": "cp_session=s1",
        "wsgi.input": BytesIO(b""),
    }
    captured: list[str] = []
    chunks = list(app(environ, lambda status, headers: captured.append(status)))
    return captured[0], json.loads(b"".join(chunks) or b"{}")


def test_the_explorer_route_is_mounted_by_the_tracking_stores():
    """The deployed read answers 200 from the same stores the windows write."""

    app, _ = _app()
    status, payload = _call(app, "GET", "view=resource&filter=current_project")
    assert status.startswith("200"), (status, payload)
    assert payload["contract_version"] == RESOURCE_EXPLORER_VERSION
    assert payload["basis"]["scope"] == "project"
    # Help's filter list offers All Resources as the enterprise scope; CUBI's tracking read is
    # project-scoped, and the contract states that as a divergence instead of pretending.
    assert [entry["code"] for entry in payload["divergence"]] == [
        "ENTERPRISE_FILTER_SCOPE_PROJECT"
    ]
    ids = sorted(element["resource_id"] for element in payload["elements"])
    assert ids == ["R-CREW", "R-IDLE"], payload["elements"]


def test_without_the_tracking_stores_the_route_is_not_mounted():
    """The negative control: the state the deployment was in before this wiring.

    Dropping the five keywords does not degrade the answer, it removes the route. Pinned so the
    mount can never again rest on a keyword nobody passes.
    """

    app, _ = _app(with_tracking=False)
    status, payload = _call(app, "GET", "view=resource")
    assert status.startswith("404"), (status, payload)
    assert payload["code"] == "ROUTE_NOT_FOUND", payload


def test_the_rollups_are_the_written_assignment_facts_and_the_idle_resource_is_marked():
    """Decimal fields come back as stored; a dictionary-only resource rolls up nothing."""

    app, stores = _app()
    _, payload = _call(app, "GET", "view=resource&group=list")
    by_id = {element["resource_id"]: element for element in payload["elements"]}
    crew = by_id["R-CREW"]
    stored = stores["assignments"].get(SCOPE, "AS-CREW")
    assert crew["planned_units"] == str(stored.units)
    assert crew["actual_units"] == str(stored.actual_units)
    assert crew["remaining_units"] == str(stored.remaining_units)
    assert crew["planned_cost"] == str(stored.planned_cost)
    assert crew["currency"] == "USD"
    assert crew["assignment_count"] == 1
    assert crew["activity_ids"] == ["A-1"]
    # The dictionary's primary grant, not the assignment's role: the read says which basis it used.
    assert crew["primary_role"] == "R-ENGINEER", crew
    idle = by_id["R-IDLE"]
    assert idle["assignment_count"] == 0
    assert idle["in_master"] is True
    assert Decimal(str(idle["planned_units"])) == Decimal("0")


def test_the_deployed_read_carries_the_persisted_assignment_periods():
    """The period repository is part of the mount: the strip is the stored rows.

    ``basis.periods`` is a source label, not a count -- the confusion witness run 6 recorded --
    so the count is taken from the rows and compared with the buckets the read returns.
    """

    app, stores = _app()
    _, payload = _call(app, "GET", "view=resource&filter=all_active&scale=month")
    crew = next(
        element for element in payload["elements"] if element["resource_id"] == "R-CREW"
    )
    stored_rows = stores["periods"].list(SCOPE, "AS-CREW")
    assert payload["basis"]["periods"] == "persisted_assignment_periods"
    assert [bucket["bucket"] for bucket in crew["periods"]] == sorted(
        row.period_start for row in stored_rows
    ), (crew["periods"], [row.period_start for row in stored_rows])
    assert {bucket["bucket"]: bucket["units"] for bucket in crew["periods"]} == {
        "2026-11-01": "24",
        "2026-12-01": "16",
    }, crew["periods"]


def test_the_role_view_groups_the_assignment_by_role():
    """Help's "By Role" listing, and the group total its Tip on printed p. 16 asks for.

    Measured shapes, not assumed ones: a role element is keyed ``role:<id>``, Customize names
    its field through ``group_field`` (ROLE_GROUP_FIELDS, resource_explorer.py:87), and the
    group bucket carries its own rollup rather than making the caller add the rows up.
    """

    app, _ = _app()
    status, payload = _call(app, "GET", "view=role&group=list")
    assert status.startswith("200"), (status, payload)
    assert payload["request"]["view"] == "role"
    engineer = next(
        element for element in payload["elements"] if element["key"] == "role:R-ENGINEER"
    )
    assert engineer["resource_ids"] == ["R-CREW"], engineer
    assert engineer["planned_units"] == "40", engineer

    _, grouped = _call(app, "GET", "view=role&group=customize&group_field=parent_role_id")
    assert [(group["key"], group["label"], group["element_count"]) for group in grouped["groups"]] == [
        ("parent_role_id:Unassigned", "Unassigned", 1)
    ], grouped["groups"]
    assert grouped["groups"][0]["planned_units"] == "40", grouped["groups"][0]
    assert all(element["group_key"] for element in grouped["elements"]), grouped["elements"]

    _, by_type = _call(
        app, "GET", "view=resource&group=customize&group_field=resource_type"
    )
    assert [
        (group["label"], group["element_count"], group["planned_units"])
        for group in by_type["groups"]
    ] == [("labor", 2, "40")], by_type["groups"]


def test_grouping_a_role_list_by_primary_role_is_refused_not_ignored():
    """A role list is already keyed by role, so the read refuses rather than silently switching.

    This is the refusal the browser witness probes in S6; the contract code is pinned here so
    the deployed route and the pane cannot drift apart.
    """

    app, _ = _app()
    status, payload = _call(app, "GET", "view=role&group=primary_role")
    assert status.startswith("400"), (status, payload)
    assert payload["code"] == "RESOURCE_EXPLORER_GROUP_NOT_APPLICABLE", payload


def test_an_impossible_filter_answers_empty_rather_than_with_everything():
    """A Customize condition the data cannot meet returns no rows and no totals."""

    app, _ = _app()
    rows = json.dumps(
        [{"field": "resource_type", "is": "is one of", "value": "nonexistent-kind"}]
    )
    status, payload = _call(
        app, "GET", f"view=resource&filter=customize&filter_rows={quote(rows)}"
    )
    assert status.startswith("200"), (status, payload)
    assert payload["elements"] == []
    assert payload["totals"]["assignment_count"] == 0
