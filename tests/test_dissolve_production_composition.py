"""Dissolve over the *composed* production application - the seam the 501 never reached.

The referral for this unit is a sentence from Help that the product could not honour, quoted with an
ellipsis over the two column headings the command table prints inside it (``Activities`` and ``Edit
Toolbar``): Edit > Dissolve "Deletes the selected activity … and joins its predecessor and successor
activities with a finish to start relationship"
(``docs/reference/help/engineering-v26/pages.txt:2920-2926``, and the rewriting rule at
11283-11321). Until now the row menu's command answered
``501 NOT_IMPLEMENTED`` from a hardcoded return, from a route family whose ``owns`` never matched the
path the dispatcher hands it, against a scope invented as ``("default", "default", 1)``.

So this file buys nothing new in arithmetic - ``tests/test_activity_dissolve_api.py`` measures the
engine over real repositories, and ``tests/test_dissolve_routes.py`` measures the transport. What is
proven here is the *composition*: ``build_project_lifecycle_wsgi_app`` mounts the family on the same
connection the relationship register, the activity master and the operation store live on, and a
request shaped exactly as the client builds it - full canonical path, session cookie, JSON body - is
answered by the engine. No stub stands in for the part that matters.

A pass means:

* a served POST dissolves the row and the rejoined link is in the store when the response is read
  (the referral's own acceptance: 200 plus the joined links);
* the write lands in the session's partition and in no other tenant's identically-named rows;
* a stale dialog, a mixed-unit ``Retain lag`` pair, a missing privilege box and a read-only role each
  leave every row exactly as they found it, including the links the command would have created;
* an account whose Engineering module is off is refused by the Module Access door - ``MODULE_DENIED``,
  asked with the session's own user, tenant and roles - before the project is opened or a single
  matrix box is consulted, so neither the rejoin nor the delete is ever attempted;
* a composition without its stores does not get a half-wired family, and the namespace answers
  404 - the lifecycle router's own - rather than the 501 this unit exists to remove.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO

from construction_pm.activity_master_repository import ActivityMaster, SQLiteActivityMasterRepository
from construction_pm.activity_progress_history import SQLiteActivityProgressHistoryRepository
from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.production_composition import build_project_lifecycle_wsgi_app
from construction_pm.p6_activity_operations import ActivityOperationStore, P6ActivityOperationAPI
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    GateDecision,
)
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
    WBSStatus,
)

PROJECT = "P-1"
TENANT = "T-1"
FOREIGN_TENANT = "T-2"
REVISION = 7
NOW = datetime(2026, 12, 31, 9, 0, tzinfo=timezone.utc)
SCOPE = BackendScope(TENANT, PROJECT, REVISION)
FOREIGN = BackendScope(FOREIGN_TENANT, PROJECT, REVISION)
BOX_RELATIONSHIPS = "project.add_edit_delete_activity_relationships"
BOX_DELETE = "project.delete_activities"


def _dissolve_path(activity_id: str = "B") -> str:
    """The path the client builds - ``activityDissolvePath`` in apps/web/src/activity-dissolve.ts."""

    return f"/api/projects/{PROJECT}/p6/activities/{activity_id}/dissolve"


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    """Two tenants hold a project of the same id; only the session's tenant is openable."""

    def list_for_user(self, tenant_id: str, user_id: str):
        return (ProjectSummary(PROJECT, tenant_id, "Dissolve Witness", REVISION),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "Dissolve Witness", REVISION)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


class Clock:
    def __init__(self) -> None:
        self.ticks = 0

    def now(self) -> datetime:
        self.ticks += 1
        return NOW + timedelta(seconds=self.ticks)


class _DenyBoxes:
    """Answers the Admin > Project matrix with a specific checkbox left off."""

    def __init__(self, *, deny: tuple[str, ...], module_allowed: bool = True) -> None:
        self.deny = deny
        self.module_allowed = module_allowed
        self.routes: list[object] = []
        self.modules: list[dict] = []

    def module_gate(self, **kwargs):
        self.modules.append(kwargs)
        return GateDecision(self.module_allowed, "profile-granted" if self.module_allowed else "profile-denied")

    def mutation_gate(self, auth, *, route):
        self.routes.append(route)
        allowed = route.key not in self.deny
        return GateDecision(allowed, "profile-granted" if allowed else "profile-denied", route)


def _activity(scope: BackendScope, activity_id: str) -> ActivityMaster:
    return ActivityMaster(
        scope=scope,
        activity_id=activity_id,
        name=f"activity {activity_id}",
        duration_value=Decimal("5"),
        duration_unit=DurationUnit.WORKING_DAY,
        wbs_id="W-ROOT",
    )


def _relationship(
    scope: BackendScope,
    relationship_id: str,
    predecessor: str,
    successor: str,
    *,
    lag: tuple[str, DurationUnit] | None = None,
) -> RelationshipMaster:
    return RelationshipMaster(
        scope=scope,
        relationship_id=relationship_id,
        predecessor_id=predecessor,
        successor_id=successor,
        relationship_type=RelationshipType.FS,
        lag_value=Decimal("0") if lag is None else Decimal(lag[0]),
        lag_unit=DurationUnit.WORKING_DAY if lag is None else lag[1],
    )


def _fixture(*, foreign_rows: bool = True, lagged: str | None = None) -> dict:
    """A→B→C on one project, with the same chain mirrored into another tenant.

    ``lagged`` picks the pair the Retain-lag legs need: ``"sum"`` is 2 + 3 working days, which has
    one representable answer, ``"mixed"`` is 2 working days over 8 working hours, which has none.
    The mirror is not decoration: a dissolve that read the session's scope wrongly would still find
    rows here, so the only way to tell "correct partition" from "some partition" is to have an
    identically-named chain that must not move.
    """

    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    activities = SQLiteActivityMasterRepository(connection)
    wbs = SQLiteWBSMasterRepository(connection)
    relationships = SQLiteRelationshipMasterRepository(connection)
    store = ActivityOperationStore(connection, placeholder="?")
    store.initialize()
    progress = SQLiteActivityProgressHistoryRepository(connection)  # creates its own table

    def _seed(scope: BackendScope) -> None:
        wbs.save(
            WBSMaster(
                scope=scope,
                wbs_id="W-ROOT",
                parent_kind=WBSParentKind.PROJECT,
                parent_wbs_id=None,
                code="1",
                name="Root WBS",
                sequence_number=0,
                status=WBSStatus.ACTIVE,
            )
        )
        for activity_id in ("A", "B", "C"):
            activities.save(_activity(scope, activity_id))
        ab = _relationship(
            scope,
            "REL-A-B",
            "A",
            "B",
            lag=None if lagged is None else ("2", DurationUnit.WORKING_DAY),
        )
        bc = _relationship(
            scope,
            "REL-B-C",
            "B",
            "C",
            lag=None
            if lagged is None
            else (
                ("3", DurationUnit.WORKING_DAY)
                if lagged == "sum"
                else ("8", DurationUnit.WORKING_HOUR)
            ),
        )
        relationships.save(ab)
        relationships.save(bc)

    _seed(SCOPE)
    if foreign_rows:
        _seed(FOREIGN)
    connection.commit()
    return {
        "connection": connection,
        "activities": activities,
        "wbs": wbs,
        "relationships": relationships,
        "store": store,
        "progress": progress,
        "transaction_manager": SQLiteTransactionManager(connection),
        "snapshots": SQLiteScheduleInputSnapshotRepository(connection),
        "contexts": SQLiteCalculationContextRepository(connection),
        "registry": CalendarResolverRegistry(
            day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
        ),
    }


def _app(
    fixture,
    *,
    roles=frozenset({"project_admin"}),
    administration_api=None,
    session: AuthenticatedSession | None = None,
    **overrides,
):
    """The deployment's own composition, given the runtimes' own single-connection stores."""

    session = session or AuthenticatedSession(
        "s1", "witness", TENANT, roles, NOW + timedelta(hours=1)
    )
    lifecycle = ProjectLifecycleAPI(
        ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    )
    audits: list[dict] = []

    class _Audit:
        def record(self, **kwargs):
            audits.append(kwargs)

    kwargs = {
        "lifecycle_api": lifecycle,
        "snapshot_repository": fixture["snapshots"],
        "calendar_registry_factory": lambda: fixture["registry"],
        "calculation_context_repository": fixture["contexts"],
        "authorization_policy": default_project_policy(),
        "clock": Clock(),
        "activity_master_repository": fixture["activities"],
        "wbs_master_repository": fixture["wbs"],
        "relationship_master_repository": fixture["relationships"],
        "activity_operation_api": P6ActivityOperationAPI(
            activity_repository=fixture["activities"],
            wbs_repository=fixture["wbs"],
            store=fixture["store"],
            authorization_policy=default_project_policy(),
            transaction_manager=fixture["transaction_manager"],
        ),
        "activity_progress_history_repository": fixture["progress"],
        "activity_progress_transaction_manager": fixture["transaction_manager"],
        "central_audit_recorder": _Audit(),
        "administration_api": administration_api,
    }
    kwargs.update(overrides)
    return build_project_lifecycle_wsgi_app(**kwargs), audits


def _call(app, method: str, path: str, *, body: dict | None = None, query: str = "", cookies="cp_session=s1"):
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(payload)),
        "HTTP_COOKIE": cookies,
        "wsgi.input": BytesIO(payload),
    }
    if payload:
        environ["CONTENT_TYPE"] = "application/json"
    captured: list[str] = []
    chunks = list(app(environ, lambda status, headers: captured.append(status)))
    return captured[0], json.loads(b"".join(chunks))


def _post(app, *, revision: int = 1, key: str = "d-1", cookies="cp_session=s1", **body):
    return _call(
        app,
        "POST",
        _dissolve_path(),
        body={"expected_revision": revision, "idempotency_key": key, **body},
        cookies=cookies,
    )


# ---------------------------------------------------------------- the command


def test_a_served_post_dissolves_the_row_and_the_store_holds_the_rejoined_link():
    """The referral's acceptance leg: POST answers 200 and the joined link exists."""

    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, receipt = _post(app)
        assert status == "200 OK", receipt
        assert receipt["kind"] == "activity_dissolve"
        assert receipt["contract_version"] == "p6-activity-dissolve.v1"
        assert receipt["activity_id"] == "B"
        assert receipt["removed_relationships"] == ["REL-A-B", "REL-B-C"]
        assert receipt["created_relationships"] == ["REL-DISSOLVE-REL-A-B-REL-B-C"]
        assert receipt["created_links"] == [
            {
                "predecessor_id": "A",
                "successor_id": "C",
                "relationship_type": "FS",
                "lag_value": "0",
                "lag_unit": "working-day",
            }
        ]
        # Help's default is the zero-lag rejoin (pages.txt:11328-11331): the two lags the dissolved
        # row carried are dropped unless Retain lag is on.
        assert receipt["retain_lag"] is False
        # The revision the receipt reports is the partition the write ran at, which is what the
        # next request can reproduce - not an increment no reader can re-derive.
        assert receipt["project_revision"] == REVISION

        stored = fixture["relationships"].get(SCOPE, "REL-DISSOLVE-REL-A-B-REL-B-C")
        assert stored is not None, "the rejoined link never reached the register"
        assert (stored.predecessor_id, stored.successor_id) == ("A", "C")
        assert stored.lag_value == Decimal("0")
        assert sorted(rel.relationship_id for rel in fixture["relationships"].list(SCOPE)) == [
            "REL-DISSOLVE-REL-A-B-REL-B-C"
        ]
        assert fixture["activities"].get(SCOPE, "B") is None, "the row survived its own dissolve"
        assert sorted(a.activity_id for a in fixture["activities"].list(SCOPE)) == ["A", "C"]

        assert [event["action"] for event in audits] == ["activity.dissolve"]
        assert audits[0]["tenant_id"] == TENANT
        assert audits[0]["project_id"] == PROJECT
        assert audits[0]["actor_user_id"] == "witness"
        assert audits[0]["entity_id"] == "B"
        assert audits[0]["detail"] == {
            "created_relationships": 1,
            "removed_relationships": 2,
            "retain_lag": False,
            "project_revision": REVISION,
        }
    finally:
        fixture["connection"].close()


def test_the_dissolve_moves_the_session_s_partition_and_no_other_tenant_s_rows():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        before_foreign = (
            sorted(rel.relationship_id for rel in fixture["relationships"].list(FOREIGN)),
            sorted(a.activity_id for a in fixture["activities"].list(FOREIGN)),
        )
        status, receipt = _post(app)
        assert status == "200 OK", receipt
        assert (
            sorted(rel.relationship_id for rel in fixture["relationships"].list(FOREIGN)),
            sorted(a.activity_id for a in fixture["activities"].list(FOREIGN)),
        ) == before_foreign, "a dissolve on one tenant rewrote another's schedule"
        # And the rows it did write carry the session's tenant, not the body's or the default's.
        stored = fixture["relationships"].get(SCOPE, "REL-DISSOLVE-REL-A-B-REL-B-C")
        assert stored is not None and stored.scope.tenant_id == TENANT
        assert fixture["relationships"].get(FOREIGN, "REL-DISSOLVE-REL-A-B-REL-B-C") is None
    finally:
        fixture["connection"].close()


def test_a_body_that_names_another_project_cannot_move_the_dissolve_off_the_session():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, receipt = _post(
            app, tenant_id=FOREIGN_TENANT, project_id="OTHER", project_revision=99, activity_id="C"
        )
        assert status == "200 OK", receipt
        # "C" was the body's suggestion; the row the menu was opened on is the one that went.
        assert receipt["activity_id"] == "B"
        assert fixture["activities"].get(SCOPE, "C") is not None
        assert fixture["activities"].get(SCOPE, "B") is None
    finally:
        fixture["connection"].close()


def test_retain_lag_carries_both_sides_of_the_dissolved_row_into_the_new_link():
    """Help 11328-11331 with the preference on: 2 days and 3 working days become one lag of 5."""

    fixture = _fixture(lagged="sum")
    app, _ = _app(fixture)
    try:
        status, receipt = _post(app, retain_lag=True)
        assert status == "200 OK", receipt
        assert receipt["retain_lag"] is True
        assert receipt["created_links"][0]["lag_value"] == "5"
        assert receipt["created_links"][0]["lag_unit"] == "working-day"
        stored = fixture["relationships"].get(SCOPE, "REL-DISSOLVE-REL-A-B-REL-B-C")
        assert stored.lag_value == Decimal("5")
        assert stored.lag_unit is DurationUnit.WORKING_DAY
    finally:
        fixture["connection"].close()


# ------------------------------------------------------- refusals write nothing


def test_a_stale_dialog_dissolves_nothing_and_leaves_both_links_in_place():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        # Somebody re-saved B while this dialog was open, so revision 1 is spent.
        row = fixture["activities"].get(SCOPE, "B")
        fixture["activities"].save(row, expected_revision=1)
        status, refusal = _post(app, revision=1, key="d-stale")
        assert status == "409 Conflict", refusal
        assert refusal["code"] == "P6_REVISION_CONFLICT"
        assert refusal["retryable"] is False
        assert sorted(rel.relationship_id for rel in fixture["relationships"].list(SCOPE)) == [
            "REL-A-B",
            "REL-B-C",
        ]
        assert sorted(a.activity_id for a in fixture["activities"].list(SCOPE)) == ["A", "B", "C"]
        assert [event["action"] for event in audits] == ["activity.dissolve.refused"]
    finally:
        fixture["connection"].close()


def test_a_mixed_unit_retain_lag_is_refused_by_the_transport_that_asked_for_it():
    """One lag in days, one in working days: no representable sum, so no write (Help 11331-11333).

    This leg also pins the defect the client's note used to paper over: the old
    ``activity-dissolve.ts`` said the engine copies the successor's lag, which is what a
    no-implementation stub would do, and it is not what Help says happens.
    """

    fixture = _fixture(lagged="mixed")
    app, audits = _app(fixture)
    try:
        status, refusal = _post(app, retain_lag=True)
        assert status == "422 Unprocessable Entity", refusal
        assert refusal["code"] == "P6_ACTIVITY_DISSOLVE_LAG_UNIT_MISMATCH"
        assert refusal["details"]["detail"] == {
            "predecessor_lag_unit": "working-day",
            "successor_lag_unit": "working-hour",
        }
        assert sorted(rel.relationship_id for rel in fixture["relationships"].list(SCOPE)) == [
            "REL-A-B",
            "REL-B-C",
        ]
        assert fixture["activities"].get(SCOPE, "B") is not None
        # A request-shape refusal is not an attempt on the schedule, so it earns no security row.
        assert audits == []
    finally:
        fixture["connection"].close()


def test_a_row_without_both_sides_is_refused_as_conflict_not_reported_as_success():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, refusal = _call(
            app,
            "POST",
            _dissolve_path("A"),
            body={"expected_revision": 1, "idempotency_key": "d-leaf"},
        )
        assert status == "409 Conflict", refusal
        assert refusal["code"] == "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS"
        assert fixture["activities"].get(SCOPE, "A") is not None
    finally:
        fixture["connection"].close()


def test_an_unknown_activity_is_a_404_and_says_nothing_about_the_project():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, refusal = _call(
            app,
            "POST",
            _dissolve_path("NOPE"),
            body={"expected_revision": 1, "idempotency_key": "d-ghost"},
        )
        assert status == "404 Not Found", refusal
        assert refusal["code"] == "P6_ACTIVITY_NOT_FOUND"
        assert PROJECT not in json.dumps(refusal)
        assert sorted(a.activity_id for a in fixture["activities"].list(SCOPE)) == ["A", "B", "C"]
    finally:
        fixture["connection"].close()


# ------------------------------------------------------------------- the gates


def test_the_delete_box_decides_inside_the_composed_application():
    """Holding "Add/Edit/Delete Activity Relationships" is not enough to dissolve a row."""

    fixture = _fixture()
    administration = _DenyBoxes(deny=(BOX_DELETE,))
    app, audits = _app(fixture, administration_api=administration)
    try:
        status, refusal = _post(app)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == PRIVILEGE_DENIED
        assert refusal["details"]["privilege"] == BOX_DELETE
        assert refusal["details"]["privilege_label"] == "Delete Activities"
        assert [route.key for route in administration.routes] == [BOX_RELATIONSHIPS, BOX_DELETE]
        assert sorted(rel.relationship_id for rel in fixture["relationships"].list(SCOPE)) == [
            "REL-A-B",
            "REL-B-C",
        ]
        assert fixture["activities"].get(SCOPE, "B") is not None
        assert [event["action"] for event in audits] == ["privilege.denied"]
    finally:
        fixture["connection"].close()


def test_the_relationships_box_alone_stops_the_command_before_the_delete_is_asked():
    fixture = _fixture()
    administration = _DenyBoxes(deny=(BOX_RELATIONSHIPS, BOX_DELETE))
    app, _ = _app(fixture, administration_api=administration)
    try:
        status, refusal = _post(app)
        assert status == "403 Forbidden", refusal
        assert refusal["details"]["privilege"] == BOX_RELATIONSHIPS
        assert [route.key for route in administration.routes] == [BOX_RELATIONSHIPS]
        assert fixture["activities"].get(SCOPE, "B") is not None
    finally:
        fixture["connection"].close()


def test_a_reader_cannot_dissolve_and_nothing_is_written():
    """The deployment's own role policy answers here: no administration matrix involved."""

    fixture = _fixture()
    app, audits = _app(fixture, roles=frozenset({"viewer"}))
    try:
        status, refusal = _post(app)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == "DISSOLVE_NOT_AUTHORIZED"
        assert refusal["message_key"] == "error.dissolve.not_authorized"
        assert sorted(rel.relationship_id for rel in fixture["relationships"].list(SCOPE)) == [
            "REL-A-B",
            "REL-B-C",
        ]
        assert fixture["activities"].get(SCOPE, "B") is not None
        assert [event["action"] for event in audits] == ["activity.dissolve.denied"]
    finally:
        fixture["connection"].close()


def test_a_module_denial_refuses_the_command_before_the_project_is_opened():
    """The second door line 6 named: Module Access decides before any project or box is touched.

    A profile that holds both matrix boxes still cannot dissolve when the Engineering module is off,
    and the refusal is this family's own - the envelope carries ``contract_version``, which the
    lifecycle router's answer never does. The audit row is the Module Access denial, not a privilege
    denial, because the privilege matrices were never consulted: ``administration.modules`` has one
    entry and ``administration.routes`` none.
    """

    fixture = _fixture()
    administration = _DenyBoxes(deny=(), module_allowed=False)
    app, audits = _app(fixture, administration_api=administration)
    try:
        status, refusal = _post(app)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == MODULE_DENIED
        assert refusal["message_key"] == "error.module.denied"
        assert refusal["contract_version"] == "p6-activity-dissolve.v1"
        assert refusal["details"]["module"] == ENGINEERING_MODULE
        assert refusal["details"]["module_label"]
        # The identity the gate was asked about is the session's, not one written into the route.
        assert administration.modules == [
            {"user_id": "witness", "tenant_id": TENANT, "roles": frozenset({"project_admin"})}
        ]
        assert administration.routes == []
        assert fixture["activities"].get(SCOPE, "B") is not None
        assert sorted(rel.relationship_id for rel in fixture["relationships"].list(SCOPE)) == [
            "REL-A-B",
            "REL-B-C",
        ]
        assert [event["action"] for event in audits] == ["module.denied"]
        assert audits[0]["project_id"] is None
        assert audits[0]["actor_user_id"] == "witness"
    finally:
        fixture["connection"].close()


def test_a_module_denial_answers_before_the_role_policy_does():
    """Precedence, not arithmetic: the unentitled account is refused by the module, not by its role.

    A viewer would be refused twice over - no Engineering module, and no write permission in the
    deployment's role policy. The route must name the first one, because that is the checkbox the
    administrator has to turn on, and because answering with the role refusal would imply the
    project was opened and its rows read.
    """

    fixture = _fixture()
    administration = _DenyBoxes(deny=(), module_allowed=False)
    app, audits = _app(fixture, roles=frozenset({"viewer"}), administration_api=administration)
    try:
        status, refusal = _post(app)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == MODULE_DENIED
        assert administration.modules == [
            {"user_id": "witness", "tenant_id": TENANT, "roles": frozenset({"viewer"})}
        ]
        assert administration.routes == []
        assert fixture["activities"].get(SCOPE, "B") is not None
        assert sorted(rel.relationship_id for rel in fixture["relationships"].list(SCOPE)) == [
            "REL-A-B",
            "REL-B-C",
        ]
        assert [event["action"] for event in audits] == ["module.denied"]
    finally:
        fixture["connection"].close()


def test_an_anonymous_request_is_answered_before_the_schedule_is_read():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, refusal = _post(app, cookies="")
        assert status == "401 Unauthorized", refusal
        assert refusal["code"] == "SESSION_REQUIRED"
        assert audits == []
        assert fixture["activities"].get(SCOPE, "B") is not None
    finally:
        fixture["connection"].close()


def test_a_session_of_another_tenant_writes_that_tenant_s_rows_and_not_this_one_s():
    """The partition follows the session, which is the whole point of taking scope from it.

    T-2 holds a project of the same id, so a dissolve issued by a T-2 session is legitimately
    allowed - and it must land in T-2. If the route had kept the old invented scope, or read a
    tenant from the body, this is the leg that would catch it.
    """

    fixture = _fixture()
    app, _ = _app(
        fixture,
        session=AuthenticatedSession(
            "s2", "intruder", FOREIGN_TENANT, frozenset({"project_admin"}), NOW + timedelta(hours=1)
        ),
    )
    try:
        status, receipt = _call(
            app,
            "POST",
            _dissolve_path(),
            body={"expected_revision": 1, "idempotency_key": "d-cross"},
            cookies="cp_session=s2",
        )
        assert status == "200 OK", receipt
        assert fixture["activities"].get(FOREIGN, "B") is None
        assert fixture["activities"].get(SCOPE, "B") is not None
        assert fixture["relationships"].get(SCOPE, "REL-A-B") is not None
        assert fixture["relationships"].get(SCOPE, "REL-DISSOLVE-REL-A-B-REL-B-C") is None
        assert fixture["relationships"].get(FOREIGN, "REL-DISSOLVE-REL-A-B-REL-B-C") is not None
    finally:
        fixture["connection"].close()


# ------------------------------------------------------------------ the mount


def test_a_composition_without_the_relationship_register_mounts_no_family_and_says_404():
    """Not 501, and not a half-wired command: the namespace simply is not offered.

    This is the difference between the stub and a refusal. The stub answered every POST with
    NOT_IMPLEMENTED from inside a family that owned the served path; here the family is absent, so
    the lifecycle router answers with its own 404 and the schedule keeps every row.
    """

    fixture = _fixture()
    app, _ = _app(fixture, relationship_master_repository=None)
    try:
        status, payload = _post(app)
        assert status == "404 Not Found", payload
        assert payload.get("code") != "NOT_IMPLEMENTED"
        assert payload.get("contract_version") != "p6-activity-dissolve.v1"
        assert fixture["activities"].get(SCOPE, "B") is not None
    finally:
        fixture["connection"].close()


def test_a_transaction_boundary_on_a_second_connection_mounts_no_family():
    other = sqlite3.connect(":memory:")
    fixture = _fixture()
    try:
        app, _ = _app(fixture, activity_progress_transaction_manager=SQLiteTransactionManager(other))
        status, payload = _post(app)
        # Either the family is unmounted (lifecycle 404) or the composition refuses outright; what
        # it may not do is offer a dissolve whose two halves commit separately.
        assert status in {"404 Not Found", "400 Bad Request"}, payload
        assert payload.get("code") != "NOT_IMPLEMENTED"
        assert fixture["activities"].get(SCOPE, "B") is not None
    finally:
        other.close()
        fixture["connection"].close()


def test_the_command_path_is_not_a_resource_any_more():
    """A GET on a dissolve used to be the same 501; now it is the honest 405.

    Nothing was ever readable at that path - there is no plan, no shape, no register - and saying so
    is what lets the row menu decide from the schedule state instead of from a transport error.
    """

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, payload = _call(app, "GET", _dissolve_path())
        assert status == "405 Method Not Allowed", payload
        assert payload["code"] == "METHOD_NOT_ALLOWED"
        assert payload["retryable"] is False
    finally:
        fixture["connection"].close()


def test_a_query_string_on_the_command_does_not_move_it_out_of_the_family():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, receipt = _call(
            app,
            "POST",
            _dissolve_path(),
            query="confirm=1",
            body={"expected_revision": 1, "idempotency_key": "d-query"},
        )
        assert status == "200 OK", receipt
        assert fixture["activities"].get(SCOPE, "B") is None
    finally:
        fixture["connection"].close()


def test_two_dissolves_of_the_same_row_end_as_not_found_not_a_second_write():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, receipt = _post(app)
        assert status == "200 OK", receipt
        status, second = _post(app, key="d-1-again")
        assert status == "404 Not Found", second
        assert second["code"] == "P6_ACTIVITY_NOT_FOUND"
        assert sorted(rel.relationship_id for rel in fixture["relationships"].list(SCOPE)) == [
            "REL-DISSOLVE-REL-A-B-REL-B-C"
        ]
    finally:
        fixture["connection"].close()
