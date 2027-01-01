"""The Admin Preferences ceilings govern the composed /p6 routes, not only the preview.

G57530-01 §4 p. 39 (ID Lengths) and p. 38 (Data Limits) are live objects: "your change only
applies when you add new codes or edit existing codes", so a saved ceiling refuses the next
write and never rewrites what is already stored. ``build_project_lifecycle_wsgi_app`` builds
the activity and WBS master APIs itself, from its own ``id_lengths_policy`` and
``data_limits_policy`` keywords -- and a master API built without a policy falls back to
``limits_or_defaults``, which is documented as following "the tab's widest length". The
preview runtime hands both policies over; the deployed composition call handed neither, so
on the deployment an administrator's saved maximum bound nothing while the same dialog bound
the preview.

Every leg here runs the real route over a composed application, once in each shape, so the
difference the keywords make is measured rather than asserted: the unpassed shape accepts
what the tab refuses, and the passed shape answers the tab's own error code and stores
nothing.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import sqlite3

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.p6_data_limits import DataLimits, P6DataLimitPolicy
from construction_pm.p6_id_lengths import IdLengths, P6IdLengthPolicy
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)


NOW = datetime(2026, 11, 18, 9, 0, tzinfo=timezone.utc)
SCOPE = BackendScope("T-1", "P-1", 9)

# A ceiling well under the tab's widest value, so a write that passes one shape fails the
# other for the reason the tab states rather than by accident.
NARROW = IdLengths(activity_id=4, wbs_code=4)


class _Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class _Projects:
    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary("P-1", tenant_id, "Project One", 9),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != "P-1":
            return None
        return ProjectSummary("P-1", tenant_id, "Project One", 9)

    def record_defaults_application_for_user(self, tenant_id, user_id, project_id, **changes):
        # The accepted-write legs only need the route's defaults note to land somewhere;
        # what is under test is whether the tab's ceiling let the write through at all.
        return None


def _lifecycle_api() -> ProjectLifecycleAPI:
    session = AuthenticatedSession(
        "s1", "u1", "T-1", frozenset({"project_admin"}), NOW + timedelta(hours=1)
    )
    return ProjectLifecycleAPI(
        ProjectLifecycleService(_Sessions(session), _Projects(), default_project_policy())
    )


def _app(
    connection: sqlite3.Connection,
    *,
    id_lengths: P6IdLengthPolicy | None = None,
    data_limits: P6DataLimitPolicy | None = None,
):
    """The composed application, in the shape the deployment hands it.

    ``id_lengths``/``data_limits`` stay out of the call when they are ``None`` because that
    is the deployed shape this unit removes: the composition's default is the widest length,
    not the saved one.
    """

    options: dict[str, object] = {}
    if id_lengths is not None:
        options["id_lengths_policy"] = id_lengths
    if data_limits is not None:
        options["data_limits_policy"] = data_limits
    return build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(connection),
        calendar_registry_factory=lambda: CalendarResolverRegistry(day_resolvers={}),
        calculation_context_repository=SQLiteCalculationContextRepository(connection),
        authorization_policy=default_project_policy(),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        activity_master_repository=SQLiteActivityMasterRepository(connection),
        wbs_master_repository=SQLiteWBSMasterRepository(connection),
        **options,
    )


def _saved_lengths() -> P6IdLengthPolicy:
    return P6IdLengthPolicy(lambda tenant_id, project_id: NARROW)


def _levels(ceiling: int) -> P6DataLimitPolicy:
    return P6DataLimitPolicy(lambda tenant_id, project_id: DataLimits(eps_wbs_levels=ceiling))


def _request(app, method: str, path: str, payload: dict | None = None):
    body = json.dumps(payload or {}).encode("utf-8")
    status: list[str] = []
    chunks: list[bytes] = []
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "HTTP_COOKIE": "cp_session=s1",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    chunks.extend(app(environ, lambda value, headers: status.append(value)))
    return status[0], json.loads(b"".join(chunks))


def _activity_body(activity_id: str) -> dict:
    return {
        "activity_id": activity_id,
        "name": "Long identifier witness",
        "duration_value": "5",
        "duration_unit": "working-day",
    }


def _seed_wbs_root(connection: sqlite3.Connection, wbs_id: str) -> None:
    """A stored first-level node, written the way an already-saved tree was written.

    The ceiling applies to the next add, so the tree the administrator inherited stays
    untouched and reachable; only the child added after the change is at stake.
    """

    SQLiteWBSMasterRepository(connection).save(
        WBSMaster(
            scope=SCOPE,
            wbs_id=wbs_id,
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Foundation",
            sequence_number=1,
        ),
        expected_revision=0,
    )


# ----------------------------------------------------------------------- activity id


def test_an_unpassed_policy_leaves_the_activity_ceiling_at_the_tabs_widest_length() -> None:
    """The gap, measured: 12 characters are under 40, so the write goes through."""

    connection = sqlite3.connect(":memory:")
    app = _app(connection)
    status, body = _request(
        app, "POST", "/api/projects/P-1/p6/activities", _activity_body("CONCRETE-POUR-04")
    )
    assert status.startswith("201"), (status, body)
    connection.close()


def test_the_passed_policy_refuses_the_next_activity_id_over_the_saved_maximum() -> None:
    connection = sqlite3.connect(":memory:")
    app = _app(connection, id_lengths=_saved_lengths())
    status, body = _request(
        app, "POST", "/api/projects/P-1/p6/activities", _activity_body("CONCRETE-POUR-04")
    )
    assert status.startswith("400"), (status, body)
    assert body["code"] == "ACTIVITY_ID_TOO_LONG", body
    assert SQLiteActivityMasterRepository(connection).list(SCOPE) == ()
    connection.close()


def test_the_saved_maximum_still_admits_an_activity_id_that_fits() -> None:
    """The ceiling is a length, not a shape: the same route keeps writing short ids."""

    connection = sqlite3.connect(":memory:")
    app = _app(connection, id_lengths=_saved_lengths())
    status, body = _request(
        app, "POST", "/api/projects/P-1/p6/activities", _activity_body("A-9")
    )
    assert status.startswith("201"), (status, body)
    connection.close()


# ---------------------------------------------------------------------------- wbs


def test_the_passed_policy_refuses_a_wbs_identifier_over_the_saved_maximum() -> None:
    connection = sqlite3.connect(":memory:")
    app = _app(connection, id_lengths=_saved_lengths())
    status, body = _request(
        app,
        "POST",
        "/api/projects/P-1/p6/wbs",
        {"wbs_id": "SUBSTRUCTURE-3", "parent_kind": "project", "code": "1.3", "name": "Slabs"},
    )
    assert status.startswith("400"), (status, body)
    assert body["code"] == "WBS_CODE_TOO_LONG", body
    assert SQLiteWBSMasterRepository(connection).list(SCOPE) == ()
    connection.close()


def test_an_unpassed_data_limit_leaves_the_wbs_tree_unbounded_for_the_next_add() -> None:
    connection = sqlite3.connect(":memory:")
    _seed_wbs_root(connection, "W-1")
    app = _app(connection)
    status, body = _request(
        app,
        "POST",
        "/api/projects/P-1/p6/wbs",
        {
            "wbs_id": "W-2",
            "parent_kind": "wbs",
            "parent_wbs_id": "W-1",
            "code": "1.1",
            "name": "Piles",
        },
    )
    assert status.startswith("201"), (status, body)
    connection.close()


def test_the_passed_data_limit_refuses_the_level_the_stored_tree_would_reach() -> None:
    """Roots only: the inherited tree stays readable and the second level is refused."""

    connection = sqlite3.connect(":memory:")
    _seed_wbs_root(connection, "W-1")
    app = _app(connection, data_limits=_levels(1))
    status, body = _request(
        app,
        "POST",
        "/api/projects/P-1/p6/wbs",
        {
            "wbs_id": "W-2",
            "parent_kind": "wbs",
            "parent_wbs_id": "W-1",
            "code": "1.1",
            "name": "Piles",
        },
    )
    assert status.startswith("400"), (status, body)
    assert body["code"] == "WBS_LEVEL_LIMIT_REACHED", body
    stored = SQLiteWBSMasterRepository(connection).list(SCOPE)
    assert [node.wbs_id for node in stored] == ["W-1"], stored
    connection.close()


# ------------------------------------------------------------------ the deployed call


def test_the_deployed_composition_call_hands_both_tab_policies() -> None:
    """Read off the deployed call itself, because a missing keyword is a silent default.

    ``_build`` needs a live Postgres, so this is the cheapest place the omission can be
    caught: the keywords must be the policy objects the request builds from the stored
    preferences row, not literals and not a second default.
    """

    import ast
    from pathlib import Path

    source = Path("src/construction_pm/deployment/production_runtime.py")
    text = source.read_text(encoding="utf-8")
    tree = ast.parse(text)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "build_project_lifecycle_wsgi_app"
    ]
    assert len(calls) == 1, [call.lineno for call in calls]
    handed = {
        keyword.arg: ast.get_source_segment(text, keyword.value)
        for keyword in calls[0].keywords
        if keyword.arg
    }
    assert handed.get("id_lengths_policy") == "id_lengths_policy", handed
    assert handed.get("data_limits_policy") == "data_limits_policy", handed
