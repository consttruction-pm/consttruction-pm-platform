"""Tools ▸ Approvals ▸ Status Updates in the composed application: mounted, DDL-free, written once (PCT-001).

``test_status_update.py`` measures the state machine, ``test_status_update_persistence.py`` the three
registers and ``test_status_update_routes.py`` the boundary — each against a hand-built service, which
is the only way to reach every refusal. None of them can prove the two things this unit is actually
about. First, that the application the runtime builds reaches this router at all. Second, that the
card and the activity it approves are written by one runtime: Help's Approve

    "Applies the data from the selected status updates to the associated activities."
    (G57535-02 Ch.11, printed "Page 28 of 31")

is a progress write, and a register on a second connection would still answer every GET here while
Approve wrote progress that the Activity Master never sees.

So this file pins the composition decisions and then drives the real application:

* the family mounts on whichever engine the authoritative Activity Master uses, on *its* connection
  (:func:`_register_backend`), as the Global Change, tracking-layout, leveling-log and top-down
  registers do;
* a runtime without a progress write leaves the namespace unmounted — the deployed
  ``ROUTE_NOT_FOUND`` — rather than a window that prints Approve and answers
  ``PROGRESS_WRITE_UNAVAILABLE`` on every click;
* boot creates no table on PostgreSQL, because migration step 66 owns
  ``status_update_record``/``status_update_review``/``status_update_discussion``, while the SQLite
  branch still builds its own schema;
* the More… dialog's two registers are reached through the platform's own APIs, in the shapes those
  APIs answer with (:func:`_StatusUpdateCodeReader`, :func:`_StatusUpdateUdfReader`), and the
  superuser sentence of Ch.11's Note is read from :mod:`construction_pm.security_profiles`
  (:func:`_status_update_profiles`) rather than re-derived here;
* the clock arrives in the two shapes the two halves ask for, and the query string survives
  :class:`~construction_pm.http.wsgi.ProjectLifecycleWsgiApp` so ``?state=`` filters.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import nullcontext
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from construction_pm.activity_master_repository import (
    ActivityMaster,
    PostgresActivityMasterRepository,
    SQLiteActivityMasterRepository,
)
from construction_pm.activity_progress_history import (
    SQLiteActivityProgressHistoryRepository,
)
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
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.production_composition import (
    _StatusUpdateCodeReader,
    _StatusUpdateUdfReader,
    _build_status_update_routes,
    _register_backend,
    _status_update_profiles,
    build_project_lifecycle_wsgi_app,
)
from construction_pm.http.status_update_routes import StatusUpdateHttpRoutes
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_progress_api import P6ActivityProgressAPI
from construction_pm.p6_code_api import P6CodeAPI, P6CodeAssignmentAPI
from construction_pm.p6_code_assignment_repository import (
    P6CodeAssignment,
    P6CodeAssignmentApplicationService,
    SQLiteP6CodeAssignmentRepository,
)
from construction_pm.p6_code_repository import (
    P6CodeApplicationService,
    P6CodeDefinition,
    P6CodeValue,
    SQLiteP6CodeRepository,
)
from construction_pm.p6_field_registry import P6FieldType
from construction_pm.p6_udf_value_api import (
    P6_UDF_VALUE_OBJECT_TYPE,
    P6_UDF_VALUE_REGISTRY_VERSION,
    P6UserDefinedFieldValueAPI,
)
from construction_pm.p6_user_defined_field_values_repository import (
    P6UserDefinedFieldValueApplicationService,
    P6UserDefinedFieldValue,
    SQLiteP6UserDefinedFieldValueRepository,
)
from construction_pm.p6_user_defined_fields_repository import (
    P6UserDefinedFieldApplicationService,
    P6UserDefinedFieldDefinition,
    SQLiteP6UserDefinedFieldRepository,
)
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
    build_persisted_context,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
    build_snapshot,
)
from construction_pm.scheduling.activity import Activity, ActivityStatus
from construction_pm.scheduling.authoritative_schedule import (
    AuthoritativeScheduleInput,
    AuthoritativeScheduleMode,
)
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.calendar_context import CalendarReference, CalendarResolverRegistry
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.security_profiles import (
    PROJECT_SCOPE,
    SUPERUSER_PROJECT_PROFILE_ID,
    SecurityProfileService,
    SecurityProfileStore,
    TargetUser,
)
from construction_pm.status_update import (
    STATUS_UPDATE_CONTRACT_VERSION,
    STATUS_UPDATE_PRIVILEGE,
    SUPERUSER_PROFILES,
    StatusUpdateService,
)
from construction_pm.status_update_persistence import (
    STATUS_UPDATE_TABLES,
    PostgresStatusUpdateRegister,
    SQLiteStatusUpdateRegister,
)
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
TENANT = "T-1"
PROJECT = "P-1"
SCOPE = BackendScope(TENANT, PROJECT, 9)
BASE = f"/api/projects/{PROJECT}/p6/status-update"
#: The submitted record: the two columns the Status Card prints.
PROPOSED = {"percent_complete": "55", "actual_start": "2026-12-05"}


# ------------------------------------------------------- the mount decision


class _Stub:
    """A repository of the right shape and no behaviour: the mount never calls into these."""


class _OtherRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection


class _FakeResult:
    def __init__(self, rows=(), rowcount: int = 0) -> None:
        self.rows = list(rows)
        self.rowcount = rowcount

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _FakeRequestConnection:
    """``deployment.production_runtime.RequestConnection``: statements work, nothing else is bound.

    The real proxy has no ``in_transaction`` and raises when a write is attempted before a request
    binds a pooled connection, which is why the PostgreSQL register holds its connection and says
    nothing until a route asks.
    """

    def __init__(self) -> None:
        self.statements: list[str] = []
        self.transactions_opened = 0
        self.commits = 0
        self.rollbacks = 0

    def execute(self, sql: str, params=()) -> _FakeResult:
        self.statements.append(sql)
        return _FakeResult()

    def transaction(self):
        self.transactions_opened += 1
        return nullcontext()

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def ddl(self) -> list[str]:
        return [s for s in self.statements if "CREATE TABLE" in s.upper()]


def _routes(**overrides: Any):
    kwargs: dict[str, Any] = {
        "activities": _Stub(),
        "progress_api": _Stub(),
        "lifecycle_api": _Stub(),
        "administration_api": None,
        "authorization_policy": None,
        "audit_recorder": None,
        "clock": None,
    }
    kwargs.update(overrides)
    return _build_status_update_routes(**kwargs)  # type: ignore[arg-type]


def test_the_sqlite_activity_store_carries_the_family_on_its_own_connection() -> None:
    """The card and the activity have to be one store's business, or Approve writes progress the
    register it just marked approved cannot be read back against."""

    conn = sqlite3.connect(":memory:")
    try:
        activities = SQLiteActivityMasterRepository(conn)
        assert _register_backend(activities) == ("sqlite", conn)
        routes = _routes(activities=activities)
        assert isinstance(routes, StatusUpdateHttpRoutes)
        service = routes._service  # noqa: SLF001 - the composition's own wiring
        assert isinstance(service, StatusUpdateService)
        assert isinstance(service.register, SQLiteStatusUpdateRegister)
        # One connection for the card, the review rows and the thread, and it is the connection the
        # activities live on.
        assert service.register.connection is conn
        assert service.activities is activities
        assert service.progress is not None
    finally:
        conn.close()


def test_the_sqlite_branch_creates_its_three_relations_at_composition() -> None:
    """The preview runtime has no migration runner, so its register builds its own schema --
    the same three names step 66 creates on the deployment, which is what keeps the dialects from
    drifting apart."""

    conn = sqlite3.connect(":memory:")
    try:
        assert _routes(activities=SQLiteActivityMasterRepository(conn)) is not None
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert set(STATUS_UPDATE_TABLES) <= tables, sorted(tables)
    finally:
        conn.close()


def test_the_deployment_repository_mounts_the_family_without_touching_the_database() -> None:
    """Boot runs before a request binds the pooled connection: one statement here and every route
    in the application raises ``REQUEST_CONNECTION_MISSING`` (the deployed symptom UTIL-001 closed).
    Step 66 owns the three relations, so this branch must stay silent.
    """

    connection = _FakeRequestConnection()
    activities = PostgresActivityMasterRepository(connection)
    assert _register_backend(activities) == ("postgres", connection)
    routes = _routes(activities=activities)
    assert isinstance(routes, StatusUpdateHttpRoutes)
    assert isinstance(routes._service.register, PostgresStatusUpdateRegister)  # noqa: SLF001
    assert routes._service.register.connection is connection  # noqa: SLF001
    assert connection.statements == [], connection.statements
    assert connection.ddl() == []
    assert (connection.commits, connection.rollbacks) == (0, 0)


@pytest.mark.parametrize("missing", ["activities", "progress_api"])
def test_a_window_that_cannot_write_progress_stays_unmounted(missing: str) -> None:
    """Approve applies the card to the activity, so no progress write means no button. Mounting
    anyway would print a dialog whose every action answers
    ``PROGRESS_WRITE_UNAVAILABLE``/``ACTIVITY_NOT_FOUND``."""

    assert _routes(**{missing: None}) is None


def test_an_unrecognised_repository_leaves_the_namespace_as_route_not_found() -> None:
    """``_register_backend`` knows two engines. A third gets nothing mounted, which is the honest
    deployed answer, instead of a window that can store cards it can never apply."""

    assert _register_backend(None) is None
    assert _register_backend(_OtherRepository(object())) is None
    assert _register_backend(_OtherRepository(None)) is None
    assert _routes(activities=_OtherRepository(_FakeRequestConnection())) is None


def test_the_optional_registers_leave_the_fallbacks_in_place() -> None:
    """The lease, the code register and the UDF register only decide which fact a printed control
    answers with: a checkout refusal, or the activity master's own columns. Absent, the window
    mounts and says which source it used."""

    conn = sqlite3.connect(":memory:")
    try:
        routes = _routes(activities=SQLiteActivityMasterRepository(conn))
        assert routes is not None
        service = routes._service  # noqa: SLF001
        assert service.codes is None and service.udf is None
        assert service.readiness.lease is None  # type: ignore[attr-defined]
        # Ch.11's superuser sentence is a read, not a write: with no profile store the window still
        # mounts and answers "no profiles", which only removes the extra reviewers, never an assigned
        # one.
        assert service.profiles(None) == ()
    finally:
        conn.close()


def test_the_clock_reaches_the_router_whole_and_the_service_as_a_callable() -> None:
    """The router asks the clock itself for ``.now()`` on every request (session expiry, audit
    stamps); the service wants one callable it may call once per action. Handing either side the
    wrong shape is a ``TypeError`` at the first click, so the split is pinned."""

    class Clock:
        def now(self) -> datetime:
            return NOW

    conn = sqlite3.connect(":memory:")
    try:
        clock = Clock()
        routes = _routes(activities=SQLiteActivityMasterRepository(conn), clock=clock)
        assert routes is not None
        assert routes._clock is clock  # noqa: SLF001
        service_clock = routes._service.clock  # noqa: SLF001
        # A bound method is a fresh object per attribute access, so identity is proved through
        # ``__self__``: the service reads the same clock the router was handed, not a copy.
        assert service_clock == clock.now and service_clock.__self__ is clock
        assert service_clock() == NOW
    finally:
        conn.close()


def test_a_composition_with_no_clock_still_mounts_the_family() -> None:
    """``clock=None`` is how the callers that manage their own timestamps compose the app; the
    service then derives its own stamp rather than being handed a dead callable."""

    conn = sqlite3.connect(":memory:")
    try:
        routes = _routes(activities=SQLiteActivityMasterRepository(conn), clock=None)
        assert routes is not None
        assert routes._service.clock is None  # noqa: SLF001
    finally:
        conn.close()


# ------------------------------------------------------- the two dialog registers


class Codes:
    """``P6CodeAPI.list``'s real envelope, from ``p6_code_api._code_dto``."""

    def __init__(self, definitions: list[dict[str, Any]]) -> None:
        self.definitions = definitions
        self.calls: list[dict[str, Any]] = []

    def list(self, scope, *, subject_area=None, auth_context=None):
        self.calls.append({"scope": scope, "subject_area": subject_area})
        return tuple(self.definitions)


class Assignments:
    """``P6CodeAssignmentAPI.list``'s real envelope, from ``p6_code_api._assignment_dto``."""

    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.calls: list[dict[str, Any]] = []

    def list(self, scope, *, owner_type=None, owner_id=None, auth_context=None):
        self.calls.append({"owner_type": owner_type, "owner_id": owner_id})
        return tuple(self.rows)


def _reader(**overrides: Any) -> _StatusUpdateCodeReader:
    codes = Codes([
        {
            "kind": "p6_code",
            "code": {
                "code_id": "DISC",
                "name": "Discipline",
                "values": [
                    {"value_id": "STR", "value": "Structural", "description": ""},
                    {"value_id": "CIV", "value": "Civil", "description": ""},
                ],
            },
        }
    ])
    assignments = Assignments([
        {"kind": "p6_code_assignment", "assignment": {
            "code_id": "DISC", "value_id": "CIV", "owner_type": "ACTIVITY", "owner_id": "A-1"}},
        # A value with no matching definition row still prints: the assignment is the fact, the
        # label is decoration.
        {"kind": "p6_code_assignment", "assignment": {
            "code_id": "SPR", "value_id": "P", "owner_type": "ACTIVITY", "owner_id": "A-1"}},
    ])
    kwargs: dict[str, Any] = {"assignments": assignments, "codes": codes}
    kwargs.update(overrides)
    return _StatusUpdateCodeReader(kwargs["assignments"], kwargs["codes"])  # type: ignore[arg-type]


def test_the_code_reader_prints_the_dialog_keys_from_the_assignment_registers() -> None:
    """Ch.14's More… lists "Activity codes and their values". The value label comes from the code
    definition, the row from the assignment, and the keys are the ones the activity-master fallback
    already uses -- one shape for the client whichever register answered."""

    rows = _reader().activity_codes(SCOPE, "A-1", auth_context=object())
    assert rows == [
        {"code_type": "Discipline", "code_id": "DISC", "value": "Civil"},
        {"code_type": "SPR", "code_id": "SPR", "value": "P"},
    ]


def test_the_code_reader_asks_for_activity_owners_only() -> None:
    """The dialog is an activity's codes, so the assignment read is narrowed by owner. The platform
    spells the owner type the way its code registers store it (``preview.runtime`` seeds
    ``"ACTIVITY"``), and a lower-case guess here would silently answer an empty column."""

    assignments = Assignments([])
    _reader(assignments=assignments).activity_codes(SCOPE, "A-9", auth_context=object())
    assert assignments.calls == [{"owner_type": "ACTIVITY", "owner_id": "A-9"}]


def test_a_code_read_without_a_request_identity_is_the_stated_unavailable_answer() -> None:
    """Both code APIs refuse a call that cannot answer for a tenant, so the adapter raises rather
    than inventing an empty list: the dialog then says ``code-assignments:unavailable`` instead of
    claiming the activity has no codes."""

    with pytest.raises(LookupError):
        _reader().activity_codes(SCOPE, "A-1", auth_context=None)


class UdfApi:
    """``P6UserDefinedFieldValueAPI.read_values``' real envelope: one entry per defined field, with
    ``value`` null when nothing was ever typed into it."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []

    def read_values(
        self, scope, registry_version, object_type, object_id, *, auth_context=None
    ):
        self.calls.append((scope, registry_version, object_type, object_id))
        return (
            {
                "kind": "user_defined_field_value",
                "udf_id": "UDF_STR_1",
                "display_name": "Pour Sequence",
                "data_type": "string",
                "value": "Layer 3",
            },
            {
                "kind": "user_defined_field_value",
                "udf_id": "UDF_NUM_1",
                "display_name": "Cubes Ordered",
                "data_type": "float",
                "value": 128.5,
            },
            {
                "kind": "user_defined_field_value",
                "udf_id": "UDF_DATE_1",
                "display_name": "Strike-off",
                "data_type": "date",
                "value": None,
            },
        )


def test_the_udf_reader_keeps_an_unset_field_as_an_empty_cell() -> None:
    """Ch.14's dialog shows the field whether or not it carries a value, and the fallback shape is
    ``{"field", "value"}``. A null stays an empty string rather than the text ``None``, and the
    registry version and object type the API validates against are the platform's own."""

    api = UdfApi()
    rows = _StatusUpdateUdfReader(api).activity_udf_values(SCOPE, "A-1", auth_context=object())
    assert rows == [
        {"field": "Pour Sequence", "value": "Layer 3"},
        {"field": "Cubes Ordered", "value": "128.5"},
        {"field": "Strike-off", "value": ""},
    ]
    assert api.calls == [(SCOPE, P6_UDF_VALUE_REGISTRY_VERSION, P6_UDF_VALUE_OBJECT_TYPE, "A-1")]


def test_the_udf_reader_without_a_request_identity_is_the_stated_unavailable_answer() -> None:
    with pytest.raises(LookupError):
        _StatusUpdateUdfReader(UdfApi()).activity_udf_values(
            SCOPE, "A-1", auth_context=None
        )


def _profiles_adapter():
    connection = sqlite3.connect(":memory:")
    store = SecurityProfileStore(connection, dialect="sqlite")
    store.initialize(TENANT)
    store.assign_profile(
        tenant_id=TENANT,
        user_id="u1",
        scope=PROJECT_SCOPE,
        project_id=PROJECT,
        profile_id=SUPERUSER_PROJECT_PROFILE_ID,
        actor_id="u1",
        when=NOW.isoformat(),
    )
    store.commit()
    api = SimpleNamespace(
        security_profiles=SecurityProfileService(store)
    )
    return connection, _status_update_profiles(api)


def test_the_profiles_adapter_answers_the_names_help_prints() -> None:
    """Ch.11's Note makes a superuser a reviewer without an assignment. The names are what
    G57530-01 §8 prints and what :data:`SUPERUSER_PROFILES` matches, and the per-project row is
    found through ``assigned_profile_ids`` -- the same read the Administration window uses, so this
    window cannot disagree with it about who holds a profile."""

    connection, profiles = _profiles_adapter()
    try:
        auth = AuthorizationContext(
            tenant_id=TENANT, project_id=PROJECT, user_id="u1",
            roles=frozenset({"project_admin"}),
        )
        names = list(profiles(auth))
        assert "Project Superuser" in names, names
        assert {str(name).lower() for name in names} & {
            name.lower() for name in SUPERUSER_PROFILES
        }, names
        # An account with no assignment row is not a superuser, and the window must not widen itself.
        other = AuthorizationContext(
            tenant_id=TENANT, project_id=PROJECT, user_id="someone-else",
            roles=frozenset({"viewer"}),
        )
        assert list(profiles(other)) == []
    finally:
        connection.close()


def test_the_profiles_adapter_is_empty_when_nothing_holds_profiles() -> None:
    """The service field is a callable the window must never have to null-check: a composition with
    no administration surface answers "no profiles", which only removes the extra reviewers Ch.11's
    Note allows, never an assigned one."""

    assert list(_status_update_profiles(None)(None)) == []
    assert list(_status_update_profiles(SimpleNamespace())(None)) == []
    assert list(_status_update_profiles(SimpleNamespace(security_profiles=None))(None)) == []


def test_the_profiles_adapter_refuses_an_identity_it_cannot_read() -> None:
    connection, profiles = _profiles_adapter()
    try:
        assert list(profiles(None)) == []
        assert list(profiles(AuthorizationContext(tenant_id="", project_id="", user_id=""))) == []
    finally:
        connection.close()


# --------------------------------------------- the composed application


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None

    def get_session(self, session_id: str, *, now: datetime):
        return self.get(session_id)


class Projects:
    def list_for_user(self, tenant_id: str, user_id: str) -> tuple[ProjectSummary, ...]:
        return (ProjectSummary(PROJECT, tenant_id, "Foundation Package", 9),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != PROJECT:
            return None
        return ProjectSummary(PROJECT, tenant_id, "Foundation Package", 9)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


def _lifecycle_api() -> ProjectLifecycleAPI:
    session = AuthenticatedSession(
        "s1", "u1", TENANT, frozenset({"project_admin"}), NOW + timedelta(hours=1)
    )
    service = ProjectLifecycleService(Sessions(session), Projects(), default_project_policy())
    return ProjectLifecycleAPI(service)


def _seed(conn: sqlite3.Connection) -> None:
    """One activity with 10% recorded, one discipline code on it, and two UDFs of which only one
    carries a value -- the exact shape the Status Card's Old column and the More… dialog print."""

    snapshot = SQLiteScheduleInputSnapshotRepository(conn)
    context_repo = SQLiteCalculationContextRepository(conn)
    source = AuthoritativeScheduleInput(
        snapshot_id="S-PCT",
        tenant_id=TENANT,
        project_id=PROJECT,
        project_revision=9,
        mode=AuthoritativeScheduleMode.DATE_BASED,
        project_calendar=CalendarReference("CAL-1", "1"),
        activities=(Activity("A-1", 2),),
        relationships=(),
        activity_calendar_assignments=(),
        project_start=date(2026, 9, 21),
    )
    context = CalculationContext(
        project_id=PROJECT,
        project_version=9,
        calendar_id="CAL-1",
        calendar_version="1",
        rules_version="rules-1",
        engine_version="engine-1",
        timezone="UTC",
        calculation_timestamp=NOW.isoformat(),
        input_snapshot_id="S-PCT",
        tenant_id=TENANT,
        actor_id="u1",
    )
    snapshot.save(build_snapshot(source, context, NOW))
    context_repo.save(build_persisted_context(SCOPE, context))
    SQLiteWBSMasterRepository(conn).save(
        WBSMaster(SCOPE, "W-1", WBSParentKind.PROJECT, None, "1", "Foundation", 1)
    )
    SQLiteActivityMasterRepository(conn).save(
        replace(
            ActivityMaster(
                scope=SCOPE,
                activity_id="A-1",
                duration_value=Decimal("5"),
                duration_unit=DurationUnit.WORKING_DAY,
                name="Pour footings",
                wbs_id="W-1",
            ),
            status=ActivityStatus.IN_PROGRESS,
            percent_complete=10.0,
        )
    )
    manager = SQLiteTransactionManager(conn)
    SQLiteP6CodeRepository(conn).upsert(
        P6CodeDefinition(
            scope=SCOPE,
            code_id="DISC",
            name="Discipline",
            subject_area="ACTIVITY",
            scope_kind="PROJECT",
            scope_key=PROJECT,
            values=(
                P6CodeValue(value_id="STR", value="Structural", description=None),
                P6CodeValue(value_id="CIV", value="Civil", description=None),
            ),
        )
    )
    SQLiteP6CodeAssignmentRepository(conn).upsert(
        P6CodeAssignment(
            scope=SCOPE,
            code_id="DISC",
            value_id="CIV",
            owner_type="ACTIVITY",
            owner_id="A-1",
        )
    )
    fields = SQLiteP6UserDefinedFieldRepository(conn)
    fields.upsert_definition(
        P6UserDefinedFieldDefinition(
            scope=SCOPE,
            registry_version=P6_UDF_VALUE_REGISTRY_VERSION,
            udf_id="UDF_STR_1",
            subject_area="activity",
            display_name="Pour Sequence",
            data_type=P6FieldType.STRING,
        )
    )
    P6UserDefinedFieldValueApplicationService(
        SQLiteP6UserDefinedFieldValueRepository(conn), fields, manager
    ).save_value(
        P6UserDefinedFieldValue(
            scope=SCOPE,
            udf_id="UDF_STR_1",
            object_type=P6_UDF_VALUE_OBJECT_TYPE,
            object_id="A-1",
            value="Layer 3",
        )
    )
    conn.commit()


def _code_apis(conn: sqlite3.Connection) -> dict[str, Any]:
    manager = SQLiteTransactionManager(conn)
    policy = default_project_policy()
    return {
        "p6_code_api": P6CodeAPI(P6CodeApplicationService(SQLiteP6CodeRepository(conn), manager), policy),
        "p6_code_assignment_api": P6CodeAssignmentAPI(
            P6CodeAssignmentApplicationService(
                SQLiteP6CodeAssignmentRepository(conn), manager
            ),
            policy,
        ),
        "p6_udf_value_api": P6UserDefinedFieldValueAPI(
            P6UserDefinedFieldValueApplicationService(
                SQLiteP6UserDefinedFieldValueRepository(conn),
                SQLiteP6UserDefinedFieldRepository(conn),
                manager,
            ),
            policy,
        ),
    }


def _app(conn: sqlite3.Connection, *, with_progress: bool = True, with_codes: bool = True):
    _seed(conn)
    registry = CalendarResolverRegistry(
        day_resolvers={"CAL-1@1": WorkingTimeResolver(WorkingCalendar())}
    )
    kwargs: dict[str, Any] = {}
    if with_progress:
        kwargs["activity_progress_history_repository"] = (
            SQLiteActivityProgressHistoryRepository(conn)
        )
        kwargs["activity_progress_transaction_manager"] = SQLiteTransactionManager(conn)
    if with_codes:
        kwargs.update(_code_apis(conn))
    return build_project_lifecycle_wsgi_app(
        lifecycle_api=_lifecycle_api(),
        snapshot_repository=SQLiteScheduleInputSnapshotRepository(conn),
        calendar_registry_factory=lambda: registry,
        calculation_context_repository=SQLiteCalculationContextRepository(conn),
        authorization_policy=default_project_policy(),
        activity_master_repository=SQLiteActivityMasterRepository(conn),
        wbs_master_repository=SQLiteWBSMasterRepository(conn),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        **kwargs,
    )


def _call(app, method: str, path: str, body: Any = None, query: str = ""):
    status: list[str] = []
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "HTTP_COOKIE": "cp_session=s1",
        "QUERY_STRING": query,
    }
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ["CONTENT_LENGTH"] = str(len(payload))
    environ["wsgi.input"] = __import__("io").BytesIO(payload)
    chunks = list(app(environ, lambda line, headers: status.append(line)))
    text = b"".join(chunks).decode("utf-8")
    return status[0], (json.loads(text) if text else None)


def test_the_composed_application_answers_the_window_read() -> None:
    """Not a hand-built router: the namespace as the runtime mounts it, with the dialog's own
    vocabulary and the single privilege box Ch.11 names."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        status, body = _call(app, "GET", BASE)
        assert status.startswith("200"), body
        assert body["contract_version"] == STATUS_UPDATE_CONTRACT_VERSION
        assert body["privilege"] == STATUS_UPDATE_PRIVILEGE
        assert body["states"] == ["pending", "held", "rejected", "approved"]
        assert body["review_possible"] is True
        cards = _call(app, "GET", BASE + "/cards")
        assert cards[0].startswith("200"), cards[1]
        assert cards[1]["total"] == 0
        assert cards[1]["counts"] == {"pending": 0, "held": 0, "rejected": 0}
    finally:
        conn.close()


def test_the_query_string_survives_to_the_status_update_boundary() -> None:
    """``ProjectLifecycleWsgiApp`` rebuilds the routed path and only carries the query for the
    families that asked for it. Drop the line and ``?state=`` silently answers the unfiltered
    default -- a green response with the wrong cards in it."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        activities = SQLiteActivityMasterRepository(conn)
        revision = activities.get(SCOPE, "A-1").record_revision
        status, body = _call(
            app,
            "POST",
            BASE + "/submit",
            body={
                "activity_id": "A-1",
                "expected_revision": revision,
                "proposed": PROPOSED,
                "reviewer_ids": ["u1", "rev-2"],
                "approval_rule": "any",
                "submitted_user": "team-1",
            },
        )
        assert status.startswith("201"), body
        update_id = body["update"]["update_id"]
        pending = _call(app, "GET", BASE + "/cards", query="state=pending")
        assert pending[0].startswith("200"), pending[1]
        assert [row["update_id"] for row in pending[1]["groups"][0]["cards"]] == [update_id]
        held = _call(app, "GET", BASE + "/cards", query="state=held")
        assert held[0].startswith("200"), held[1]
        assert held[1]["total"] == 0 and held[1]["state"] == "held"
        grouped = _call(app, "GET", BASE + "/cards", query="group_by=review&state=pending")
        assert grouped[0].startswith("200"), grouped[1]
        # Group By Review separates "what still needs this reviewer" from "what merely waits"
        # (Ch.14), so a pending card lands in review_required.
        assert [row["key"] for row in grouped[1]["groups"]] == ["review_required"]
        assert [row["count"] for row in grouped[1]["groups"]] == [1]
        # An invalid filter is the window's own refusal, still reached through the query.
        bad = _call(app, "GET", BASE + "/cards", query="state=nope")
        assert bad[0].startswith("400"), bad[1]
        assert bad[1]["code"] == "INVALID_STATE"
    finally:
        conn.close()


def test_an_approve_through_the_composed_application_writes_the_activity() -> None:
    """The unit's real claim: 55% and the actual start submitted on the card land in the Activity
    Master through the platform's own progress API, the card leaves the pending view because that
    write happened, and one history row records it."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        activities = SQLiteActivityMasterRepository(conn)
        before = activities.get(SCOPE, "A-1")
        status, body = _call(
            app,
            "POST",
            BASE + "/submit",
            body={
                "activity_id": "A-1",
                "expected_revision": before.record_revision,
                "proposed": PROPOSED,
                "reviewer_ids": ["u1"],
                "approval_rule": "any",
                "submitted_user": "team-1",
            },
        )
        assert status.startswith("201"), body
        update_id = body["update"]["update_id"]
        assert body["update"]["state"] == "pending"
        assert before.percent_complete == 10.0 and before.actual_start is None

        status, applied = _call(app, "POST", BASE + "/approve", body={"update_ids": [update_id]})
        assert status.startswith("200"), applied
        assert applied["applied"] == 1 and applied["refused"] == 0, applied
        assert applied["receipts"][0]["applied"] is True
        after = SQLiteActivityMasterRepository(conn).get(SCOPE, "A-1")
        assert after.percent_complete == 55.0
        assert after.actual_start == date(2026, 12, 5)
        assert after.record_revision == before.record_revision + 1
        # The write is the platform's own, so the progress history saw it.
        events = SQLiteActivityProgressHistoryRepository(conn).list(SCOPE, "A-1")
        assert [change.field for event in events for change in event.changes] == [
            "actual_start",
            "percent_complete",
        ]
        # And the card moved out of the Pending view because the activity changed, not because a
        # second register was told about it.
        pending = _call(app, "GET", BASE + "/cards", query="state=pending")[1]
        assert pending["total"] == 0, pending
        assert pending["counts"]["pending"] == 0
        opened = _call(app, "GET", f"{BASE}/{update_id}")[1]
        assert opened["update_id"] == update_id
        assert opened["applied_date"]
        # The card's changes now match the activity, so the "outdated" flag the dialog prints
        # beside an unapplied card is cleared by the write rather than by a second register.
        assert opened["outdated"] is False
    finally:
        conn.close()


def test_the_composed_more_dialog_names_the_register_each_column_came_from() -> None:
    """Ch.14's More… prints the activity's codes and UDFs. Both registers are real here, so the
    dialog answers from them -- and says so, because a reader has to be able to tell an empty column
    from a source this session cannot reach."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        activities = SQLiteActivityMasterRepository(conn)
        status, body = _call(
            app,
            "POST",
            BASE + "/submit",
            body={
                "activity_id": "A-1",
                "expected_revision": activities.get(SCOPE, "A-1").record_revision,
                "proposed": PROPOSED,
                "reviewer_ids": ["u1"],
            },
        )
        assert status.startswith("201"), body
        opened = _call(app, "GET", f"{BASE}/{body['update']['update_id']}")
        assert opened[0].startswith("200"), opened[1]
        assert opened[1]["codes_from"] == "code-assignments"
        assert opened[1]["activity_codes"] == [
            {"code_type": "Discipline", "code_id": "DISC", "value": "Civil"}
        ]
        assert opened[1]["udfs_from"] == "udf-values"
        assert {"field": "Pour Sequence", "value": "Layer 3"} in opened[1]["udf_values"]
        # The project row still falls back to the id: no session-free name source exists in this
        # composition, and the client prints the label it already has.
        projects = _call(app, "GET", BASE + "/projects")[1]
        assert projects["projects"][0]["project_id"] == PROJECT
        assert projects["projects"][0]["project_name"] == PROJECT
    finally:
        conn.close()


def test_a_composition_without_the_progress_write_leaves_the_namespace_unanswered() -> None:
    """No history repository means no progress API, and Ch.11 gates the window on applying, so the
    family is absent and the path belongs to the lifecycle router's 404 again."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, with_progress=False)
        status, body = _call(app, "GET", BASE)
        assert status.startswith("404"), body
        assert body["code"] == "ROUTE_NOT_FOUND"
        assert SQLiteActivityMasterRepository(conn).get(SCOPE, "A-1") is not None
    finally:
        conn.close()


def test_a_composition_without_the_code_registers_still_answers_from_the_master() -> None:
    """The dialog is not conditional on those two registers: without them the mount happens, the
    read works, and the payload states that the columns came from the activity master."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn, with_codes=False)
        activities = SQLiteActivityMasterRepository(conn)
        status, body = _call(
            app,
            "POST",
            BASE + "/submit",
            body={
                "activity_id": "A-1",
                "expected_revision": activities.get(SCOPE, "A-1").record_revision,
                "proposed": PROPOSED,
                "reviewer_ids": ["u1"],
            },
        )
        assert status.startswith("201"), body
        opened = _call(app, "GET", f"{BASE}/{body['update']['update_id']}")[1]
        assert opened["codes_from"] == "activity-master"
        assert opened["udfs_from"] == "activity-master"
        assert opened["activity_codes"] == []
    finally:
        conn.close()


def test_the_namespace_does_not_shadow_the_lifecycle_routes_it_sits_next_to() -> None:
    """The mount is additive: ``.../p6/status-update`` answers here and every other ``.../p6/...``
    path still reaches the unchanged lifecycle router."""

    conn = sqlite3.connect(":memory:")
    try:
        app = _app(conn)
        other = _call(app, "GET", f"/api/projects/{PROJECT}/tracking/read")
        assert other[0].startswith("200"), other[1]
        assert other[1]["contract_version"] == "tracking-read-model.v1"
        assert _call(app, "GET", BASE + "/nope/nope")[0].startswith("405")
    finally:
        conn.close()
