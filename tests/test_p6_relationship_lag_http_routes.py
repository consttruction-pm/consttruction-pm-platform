"""SCH-003 — the lag-calendar editor's HTTP face, driven through the real WSGI app.

Help's Schedule Options dialog offers one project-wide "Calendar for scheduling
Relationship Lag" selector with four policies (engineering v26 pages.txt:32641-32646,
printed p. 78 of 187, with the same field's procedure and note at
:16474-16483, printed p. 34 of 61). The workspace reaches the
per-relationship override
through the relationship sub-route, so this file pins what that route answers: the
round trip, the status each refusal earns, who may call it, and what the audit row
names. The calculation itself is the composer's witness in
``test_authoritative_schedule_snapshot_composer.py``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO
import json
import sqlite3

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectSummary,
    ProjectLifecycleService,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.p6_relationship_lag_api import (
    P6_RELATIONSHIP_LAG_API_VERSION,
    P6RelationshipLagAPI,
)
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.authoritative_schedule import AuthoritativeScheduleMode
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit

SCOPE = BackendScope("t1", "p1", 2)
PATH = "/api/projects/p1/p6/relationships/REL-1/lag-calendar"


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def __init__(self) -> None:
        self.items = {"p1": ("p1", "Project One", 2)}

    def list_for_user(self, tenant_id: str, user_id: str):
        return tuple(
            ProjectSummary(pid, tenant_id, name, revision)
            for pid, (_, name, revision) in self.items.items()
        )

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        item = self.items.get(project_id)
        if item is None:
            return None
        return ProjectSummary(item[0], tenant_id, item[1], item[2])

    def create_for_user(self, tenant_id, user_id, project_id, name, **_):
        self.items[project_id] = (project_id, name, 0)
        return ProjectSummary(project_id, tenant_id, name, 0)

    def update_for_user(self, **_):
        return None

    def record_defaults_application_for_user(self, **_):
        return None

    def defaults_history_for_user(self, *_a, **_k):
        return ()


class _Settings:
    def __init__(self, mode: AuthoritativeScheduleMode) -> None:
        self.mode = mode


class _SettingsRepository:
    def __init__(self, mode: AuthoritativeScheduleMode) -> None:
        self.mode = mode

    def get(self, _scope: BackendScope) -> _Settings:
        return _Settings(self.mode)


class _Snapshots:
    def __init__(self, published: bool = True) -> None:
        self.published = published

    def get(self, calendar: CalendarMaster):
        return object() if self.published else None


def build(
    *,
    role: str = "planner",
    with_lag_api: bool = True,
    mode: AuthoritativeScheduleMode = AuthoritativeScheduleMode.DATE_BASED,
    published: bool = True,
    calendar_kind: str = "working-day",
    seed_relationship: bool = True,
) -> tuple[ProjectLifecycleWsgiApp, ProjectLifecycleHttpRoutes, sqlite3.Connection]:
    now = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
    session = AuthenticatedSession(
        "s1", "u1", "t1", frozenset({role}), now + timedelta(hours=1)
    )
    policy = default_project_policy()
    lifecycle = ProjectLifecycleAPI(
        ProjectLifecycleService(Sessions(session), Projects(), policy)
    )
    connection = sqlite3.connect(":memory:")
    relationships = SQLiteRelationshipMasterRepository(connection)
    calendars = SQLiteCalendarMasterRepository(connection)
    assignments = SQLiteCalendarAssignmentRepository(connection)
    calendars.save(CalendarMaster(SCOPE, "CAL-2", "v9", calendar_kind, "Night shift"))
    if seed_relationship:
        relationships.save(
            RelationshipMaster(
                scope=SCOPE,
                relationship_id="REL-1",
                predecessor_id="A-1",
                successor_id="B-1",
                relationship_type=RelationshipType.FS,
                lag_value=Decimal("4"),
                lag_unit=DurationUnit.WORKING_DAY,
            )
        )
    lag_api = (
        None
        if not with_lag_api
        else P6RelationshipLagAPI(
            assignment_repository=assignments,
            authorization_policy=policy,
            relationship_repository=relationships,
            calendar_repository=calendars,
            calendar_snapshot_repository=_Snapshots(published),
            settings_repository=_SettingsRepository(mode),
        )
    )
    routes = ProjectLifecycleHttpRoutes(
        lifecycle,
        clock=type("Clock", (), {"now": lambda self: now})(),
        p6_relationship_api=P6RelationshipAPI(relationships, policy),
        p6_relationship_lag_api=lag_api,
    )
    return ProjectLifecycleWsgiApp(routes), routes, connection


def request(
    app, method: str, payload: dict | None = None, *, path: str = PATH
) -> tuple[str, dict]:
    body = json.dumps(payload or {}).encode("utf-8")
    status: list[str] = []
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "HTTP_COOKIE": "cp_session=s1",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    }
    chunks: list[bytes] = []

    def start_response(value, headers):
        status.append(value)

    chunks.extend(app(environ, start_response))
    return status[0], json.loads(b"".join(chunks))


def test_the_sub_route_is_absent_when_the_editor_is_not_composed():
    app, _routes, _ = build(with_lag_api=False)
    for method, payload in (
        ("GET", None),
        ("POST", {"option": "24_HOUR_CALENDAR"}),
        ("DELETE", {"expected_revision": 1}),
    ):
        status, body = request(app, method, payload=payload)
        assert status == "404 Not Found", (method, body)
        assert body["code"] == "ROUTE_NOT_FOUND"


def test_write_read_and_clear_round_trip_over_http():
    app, _routes, _ = build()
    status, stored = request(
        app,
        "POST",
        {
            "contract_version": P6_RELATIONSHIP_LAG_API_VERSION,
            "option": "predecessor_activity_calendar",
        },
    )
    assert status == "200 OK", stored
    assert stored["kind"] == "p6_relationship_lag_calendar"
    assert stored["assignment"] == {
        "relationship_id": "REL-1",
        "option": "PREDECESSOR_ACTIVITY_CALENDAR",
        "calendar_id": None,
        "calendar_version": None,
        "record_revision": 1,
    }
    status, read = request(app, "GET")
    assert status == "200 OK", read
    assert read["contract_version"] == P6_RELATIONSHIP_LAG_API_VERSION
    assert read["relationship_id"] == "REL-1"
    assert read["assignment"]["assignment"]["option"] == "PREDECESSOR_ACTIVITY_CALENDAR"
    # Once the row exists it is an ordinary revision-guarded write: the editor has
    # to name the revision it read, so a bare POST cannot overwrite it silently.
    status, conflict = request(app, "POST", {"option": "PROJECT_DEFAULT_CALENDAR"})
    assert status == "409 Conflict", conflict
    assert conflict["code"] == "RELATIONSHIP_LAG_STALE_REVISION"
    status, updated = request(
        app, "POST", {"option": "PROJECT_DEFAULT_CALENDAR", "expected_revision": 1}
    )
    assert status == "200 OK", updated
    assert updated["assignment"]["record_revision"] == 2
    status, receipt = request(app, "DELETE", {"expected_revision": 2})
    assert status == "200 OK", receipt
    assert receipt["kind"] == "p6_relationship_lag_calendar_clear"
    assert receipt["deleted"] is True
    status, read = request(app, "GET")
    assert read["assignment"] is None


def test_a_policy_help_never_offers_is_a_bad_request_and_stores_nothing():
    app, _routes, _ = build()
    status, body = request(app, "POST", {"option": "CALENDAR_OF_THE_WEEK"})
    assert status == "400 Bad Request", body
    assert body["code"] == "RELATIONSHIP_LAG_UNKNOWN_OPTION:CALENDAR_OF_THE_WEEK"
    assert request(app, "GET")[1]["assignment"] is None


def test_an_option_free_fixed_policy_cannot_carry_a_calendar_reference():
    app, _routes, _ = build()
    status, body = request(
        app,
        "POST",
        {"option": "24_HOUR_CALENDAR", "calendar_id": "CAL-2", "calendar_version": "v9"},
    )
    assert status == "400 Bad Request", body
    assert body["code"] == "RELATIONSHIP_LAG_FIXED_CALENDAR_OPTION:24_HOUR_CALENDAR"
    assert request(app, "GET")[1]["assignment"] is None


def test_a_reference_the_calendar_register_does_not_hold_is_a_four_not_found():
    app, _routes, _ = build()
    status, body = request(
        app,
        "POST",
        {"option": "SUCCESSOR_ACTIVITY_CALENDAR", "calendar_id": "CAL-9", "calendar_version": "v9"},
    )
    assert status == "404 Not Found", body
    assert body["code"] == "RELATIONSHIP_LAG_CALENDAR_NOT_FOUND:CAL-9@v9"


def test_an_unpublished_calendar_version_is_a_four_not_found():
    app, _routes, _ = build(published=False)
    status, body = request(
        app,
        "POST",
        {"option": "SUCCESSOR_ACTIVITY_CALENDAR", "calendar_id": "CAL-2", "calendar_version": "v9"},
    )
    assert status == "404 Not Found", body
    assert body["code"] == "RELATIONSHIP_LAG_CALENDAR_SNAPSHOT_NOT_FOUND:CAL-2@v9"


def test_a_calendar_the_schedule_mode_cannot_consume_is_a_bad_request():
    app, _routes, _ = build(calendar_kind="working-time")
    status, body = request(
        app,
        "POST",
        {"option": "SUCCESSOR_ACTIVITY_CALENDAR", "calendar_id": "CAL-2", "calendar_version": "v9"},
    )
    assert status == "400 Bad Request", body
    assert body["code"] == "RELATIONSHIP_LAG_CALENDAR_KIND_MISMATCH:CAL-2@v9"


def test_a_time_aware_project_refuses_the_override_the_core_cannot_read():
    app, _routes, _ = build(mode=AuthoritativeScheduleMode.TIME_AWARE)
    status, body = request(app, "POST", {"option": "24_HOUR_CALENDAR"})
    assert status == "400 Bad Request", body
    assert body["code"] == "RELATIONSHIP_LAG_MODE_UNSUPPORTED"
    assert request(app, "GET")[1]["assignment"] is None


def test_an_override_for_a_relationship_that_is_not_there_is_a_four_not_found():
    app, _routes, _ = build(seed_relationship=False)
    status, body = request(app, "POST", {"option": "24_HOUR_CALENDAR"})
    assert status == "404 Not Found", body
    assert body["code"] == "RELATIONSHIP_LAG_RELATIONSHIP_NOT_FOUND"


def test_a_write_under_a_stale_revision_conflicts_and_leaves_the_choice_alone():
    app, _routes, _ = build()
    request(app, "POST", {"option": "PREDECESSOR_ACTIVITY_CALENDAR"})
    status, body = request(
        app,
        "POST",
        {"option": "24_HOUR_CALENDAR", "expected_revision": 9},
    )
    assert status == "409 Conflict", body
    assert body["code"] == "RELATIONSHIP_LAG_STALE_REVISION"
    assert (
        request(app, "GET")[1]["assignment"]["assignment"]["option"]
        == "PREDECESSOR_ACTIVITY_CALENDAR"
    )
    status, body = request(app, "DELETE", {"expected_revision": 9})
    assert status == "409 Conflict", body
    assert body["code"] == "RELATIONSHIP_LAG_STALE_REVISION"


def test_a_viewer_reads_the_override_and_cannot_change_it():
    app, _routes, _ = build(role="viewer")
    status, body = request(app, "POST", {"option": "24_HOUR_CALENDAR"})
    assert status == "403 Forbidden", body
    assert body["code"].startswith("AUTHORIZATION")
    status, body = request(app, "DELETE", {"expected_revision": 1})
    assert status == "403 Forbidden", body
    # Reading is a planner-and-viewer permission, so the same session still sees
    # the register; nothing was written by the refused calls.
    status, read = request(app, "GET")
    assert status == "200 OK", read
    assert read["assignment"] is None


def test_malformed_editor_requests_are_bad_requests_rather_than_crashes():
    app, _routes, _ = build()
    for payload in (
        {},
        {"option": "   "},
        {"option": "PREDECESSOR_ACTIVITY_CALENDAR", "calendar_id": "CAL-2"},
        {"option": "PREDECESSOR_ACTIVITY_CALENDAR", "surprise": "x"},
    ):
        status, body = request(app, "POST", payload)
        assert status == "400 Bad Request", (payload, body)
    for payload in ({}, {"expected_revision": 0}, {"expected_revision": "1"}):
        status, body = request(app, "DELETE", payload)
        assert status == "400 Bad Request", (payload, body)
    assert request(app, "GET")[1]["assignment"] is None


def test_an_verb_the_sub_route_does_not_take_is_refused_after_a_stored_row():
    app, _routes, _ = build()
    request(app, "POST", {"option": "PREDECESSOR_ACTIVITY_CALENDAR"})
    status, body = request(app, "PATCH", {"option": "24_HOUR_CALENDAR"})
    assert status == "405 Method Not Allowed", body
    assert body["code"] == "P6_RELATIONSHIP_LAG_METHOD_UNSUPPORTED"
    assert (
        request(app, "GET")[1]["assignment"]["assignment"]["option"]
        == "PREDECESSOR_ACTIVITY_CALENDAR"
    )


REGISTER_PATH = "/api/projects/p1/p6/relationships/lag-calendar"


def test_the_register_answers_for_the_whole_project_in_one_read():
    app, _routes, _ = build()
    status, body = request(app, "GET", path=REGISTER_PATH)
    assert status == "200 OK", body
    assert body == {"contract_version": P6_RELATIONSHIP_LAG_API_VERSION, "assignments": []}
    request(app, "POST", {"option": "PREDECESSOR_ACTIVITY_CALENDAR"})
    status, body = request(app, "GET", path=REGISTER_PATH)
    assert status == "200 OK", body
    assert [entry["assignment"] for entry in body["assignments"]] == [
        {
            "relationship_id": "REL-1",
            "option": "PREDECESSOR_ACTIVITY_CALENDAR",
            "calendar_id": None,
            "calendar_version": None,
            "record_revision": 1,
        }
    ]
    request(app, "DELETE", {"expected_revision": 1})
    assert request(app, "GET", path=REGISTER_PATH)[1]["assignments"] == []


def test_a_relationship_named_like_the_register_segment_stays_readable():
    """Without the editor mounted the segment is just a relationship id again."""

    app, _routes, _ = build(with_lag_api=False)
    status, body = request(app, "GET", path=REGISTER_PATH)
    assert status == "404 Not Found", body
    assert body["code"] == "P6_RELATIONSHIP_NOT_FOUND"


def test_the_editor_records_one_audit_row_per_change():
    app, routes, _ = build()
    audits: list[dict] = []

    class Recorder:
        def record(self, **kwargs):
            audits.append(kwargs)

    routes._central_audit_recorder = Recorder()  # noqa: SLF001 - the recorder is optional
    request(app, "POST", {"option": "SUCCESSOR_ACTIVITY_CALENDAR"})
    request(app, "DELETE", {"expected_revision": 1})
    assert [entry["action"] for entry in audits] == [
        "relationship.lag_calendar",
        "relationship.lag_calendar.clear",
    ]
    stored, cleared = audits
    assert stored["entity_kind"] == "relationship"
    assert stored["entity_id"] == "REL-1"
    assert stored["detail"] == {
        "relationship_id": "REL-1",
        "option": "SUCCESSOR_ACTIVITY_CALENDAR",
        "calendar_id": "",
        "calendar_version": "",
        "record_revision": 1,
    }
    assert cleared["detail"] == {"relationship_id": "REL-1", "deleted": True}
