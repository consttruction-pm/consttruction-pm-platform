"""Transport evidence for Edit > Dissolve (Help v26 K023).

Three halves, in the shape the Apply-Actuals suite established. The unit half drives
:class:`DissolveHttpRoutes` against stub collaborators so the *transport* decisions are proven
without a database: which path this family claims, which gate answers a write attempt and in
what precedence, which body is refused before an activity is touched, and what the audit
trail looks like either way. The engine half runs the real
:class:`construction_pm.activity_dissolve_api.ActivityDissolveAPI` over SQLite so the response
describes rows that actually changed. The WSGI half mounts the family through
:class:`ProjectLifecycleWsgiApp`, because the defect this file exists for was a path shape:
the dispatcher hands every mounted family ``/api/projects/<id>/p6/…`` while the family used to
own only ``/p6/activities/…``, so a served request never reached it and the control stayed
inert.

Help basis (engineering-v26 pages.txt, committed text): Dissolve "Deletes the selected
activity … and joins its predecessor … and successor activities with a finish to start
… relationship" (2920-2926, printed wrapped across those column lines); "You cannot dissolve an activity unless it has a predecessor and
successor" (11287-11288); the rejoin takes the predecessor's first half and the successor's
second (11283-11306); the lag is dropped, or the two halves added when Retain lag is set
(11328-11331, 29500-29503).

Permission basis: Admin > Project > "Delete Activities option" (G57530-01 p.72) — Dissolve
deletes a row, so the same box that decides ``DELETE /api/projects/<id>/p6/activities/<activity>``
decides it. That is asserted here against the real gate table, not a stub.
"""

from __future__ import annotations

import json
import sqlite3
from decimal import Decimal

import pytest

from construction_pm.activity_dissolve_api import (
    ActivityDissolveAPI,
    ActivityDissolveRequiresLinksError,
    ActivityDissolveResult,
    ActivityNotFoundError,
)
from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
)
from construction_pm.application.authorization import AuthorizationContext
from construction_pm.application.project_lifecycle import ProjectLifecycleError, SessionError
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.dissolve_routes import (
    DISSOLVE_CONTRACT_VERSION,
    DissolveHttpRoutes,
    _parse_dissolve_path,
    build_dissolve_routes,
)
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import (
    ActivityOperationError,
    ActivityOperationStore,
    P6ActivityOperationAPI,
)
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.privilege_gates import (
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    GateDecision,
    route_privilege,
)
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
    WBSStatus,
)

TENANT = "t1"
PROJECT = "P-1"
PATH = f"/api/projects/{PROJECT}/p6/activities/B/dissolve"


def _body(**overrides) -> bytes:
    payload = {
        "contract_version": DISSOLVE_CONTRACT_VERSION,
        "expected_revision": 1,
        "idempotency_key": "dissolve-B-1",
        "retain_lag": False,
    }
    payload.update(overrides)
    for key, value in list(payload.items()):
        if value is _OMIT:
            del payload[key]
    return json.dumps(payload).encode("utf-8")


class _Omit:
    def __repr__(self) -> str:  # pragma: no cover - diagnostics only
        return "<omit>"


_OMIT = _Omit()


# ------------------------------------------------------------- the stub half
class _StubAudit:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def record(self, **kwargs) -> None:
        self.events.append(kwargs)

    def actions(self) -> list[str]:
        return [event["action"] for event in self.events]


class _StubContext:
    def __init__(
        self,
        *,
        tenant_id: str = TENANT,
        project_id: str = PROJECT,
        revision: int = 7,
        cross_scope: bool = False,
    ) -> None:
        self.tenant_id = tenant_id
        self.project_id = project_id
        self.revision = revision
        self.cross_scope = cross_scope

    def authorization_context(self, roles: object) -> AuthorizationContext:
        return AuthorizationContext(
            # A context minted for another tenant or project is the case the router's own
            # scope check has to catch before it trusts either id.
            tenant_id="other" if self.cross_scope else self.tenant_id,
            project_id=PROJECT,
            user_id="u1",
            roles=frozenset({"planner"}),
        )


class _StubOpened:
    def __init__(self, context: _StubContext) -> None:
        self.context = context


class _StubSession:
    user_id = "u1"
    tenant_id = TENANT
    roles = frozenset({"planner"})


class _StubSessions:
    def __init__(self, *, openable: bool = True, context: _StubContext | None = None) -> None:
        self.openable = openable
        self.context = context or _StubContext()
        self.opened: list[tuple[str, str]] = []

    def get_session(self, session_id: str, *, now: object) -> _StubSession:
        if session_id != "good":
            raise SessionError("SESSION_NOT_FOUND")
        return _StubSession()

    def open_project(self, session_id: str, project_id: str, *, now: object) -> _StubOpened:
        self.opened.append((session_id, project_id))
        if not self.openable:
            raise ProjectLifecycleError("PROJECT_NOT_FOUND")
        return _StubOpened(self.context)


class _StubAdministration:
    def __init__(
        self,
        *,
        module_allowed: bool = True,
        mutation_allowed: bool = True,
        reason: str = "profile-granted",
    ) -> None:
        self.module_allowed = module_allowed
        self.mutation_allowed = mutation_allowed
        self.reason = reason
        self.routes: list[object] = []
        self.modules: list[dict] = []

    def module_gate(self, **kwargs):
        self.modules.append(kwargs)
        return GateDecision(
            self.module_allowed,
            "profile-granted" if self.module_allowed else "profile-denied",
        )

    def mutation_gate(self, auth, *, route):
        self.routes.append(route)
        return GateDecision(
            self.mutation_allowed,
            "profile-granted" if self.mutation_allowed else self.reason,
            route,
        )


class _StubPolicy:
    def __init__(self, *, write: bool = True) -> None:
        self.write = write
        self.checked: list[object] = []

    def is_allowed(self, auth: object, permission: object) -> bool:
        self.checked.append(permission)
        name = getattr(permission, "name", str(permission))
        return self.write if name == "PROJECT_WRITE" else True


class _StubDissolve:
    """Records what the router asked the engine for, so "refused before any write" is proven."""

    def __init__(self, *, raises: BaseException | None = None, result: object | None = None) -> None:
        self.raises = raises
        self.result = result or ActivityDissolveResult(
            activity_id="B",
            created_relationships=("REL-A-C",),
            removed_relationships=("REL-A-B", "REL-B-C"),
            project_revision=8,
        )
        self.calls: list[dict] = []

    def dissolve(self, scope, activity_id, **kwargs):
        self.calls.append({"scope": scope, "activity_id": activity_id, **kwargs})
        if self.raises is not None:
            raise self.raises
        return self.result


def _unit(
    engine: _StubDissolve | None = None,
    *,
    write_allowed: bool = True,
    sessions: _StubSessions | None = None,
    administration_api: _StubAdministration | None = None,
    audit: _StubAudit | None = None,
) -> tuple[DissolveHttpRoutes, _StubDissolve, _StubAudit, _StubSessions]:
    stub_engine = engine or _StubDissolve()
    stub_audit = audit or _StubAudit()
    stub_sessions = sessions or _StubSessions()
    return (
        DissolveHttpRoutes(
            dissolve_api=stub_engine,
            sessions=stub_sessions,
            administration_api=administration_api,
            authorization_policy=_StubPolicy(write=write_allowed),
            audit_recorder=stub_audit,
        ),
        stub_engine,
        stub_audit,
        stub_sessions,
    )


def _call(routes, method="POST", path=PATH, *, body=None, cookies=None):
    return routes.handle(
        method,
        path,
        cookies={"cp_session": "good"} if cookies is None else cookies,
        body=_body() if body is None else body,
    )


def _payload(response) -> dict:
    assert response is not None
    _status, _headers, body = response
    return json.loads(body)


# --------------------------------------------------------------- ownership
def test_the_family_owns_the_path_the_dispatcher_actually_passes():
    """The exact defect: the old family matched /p6/activities/…, which nothing ever sent."""
    routes, engine, _audit, _sessions = _unit()
    assert routes.owns(PATH) is True
    assert routes.owns("/api/projects/P-1/p6/activities/A%20130%2F1/dissolve") is True
    assert _call(routes)[0] == 200
    assert engine.calls[0]["activity_id"] == "B"

    # And nothing beside it, so the lifecycle router keeps every path it answered before.
    for path in (
        "/p6/activities/B/dissolve",  # the shape the stub matched and no client ever sent
        f"/api/projects/{PROJECT}/p6/activities/B",
        f"/api/projects/{PROJECT}/p6/activities",
        f"/api/projects/{PROJECT}/p6/relationships",
        f"/api/projects/{PROJECT}/p6/activities/B/dissolve/extra",
        f"/api/projects/{PROJECT}/p6/activities/B/undissolve",
        f"/api/projects/{PROJECT}/p6/activities/dissolve",
    ):
        assert routes.owns(path) is False, path
        assert routes.handle("POST", path, cookies={"cp_session": "good"}, body=_body()) is None


def test_the_ids_come_back_as_the_store_knows_them():
    assert _parse_dissolve_path(
        "/api/projects/PRJ%20RPS%2F01/p6/activities/A%20130%2F1/dissolve"
    ) == ("PRJ RPS/01", "A 130/1")


def test_a_builder_without_the_engine_or_the_session_mounts_nothing():
    """Fail closed: an unmounted namespace 404s through the lifecycle router."""
    assert build_dissolve_routes(dissolve_api=_StubDissolve(), sessions=None) is None
    assert build_dissolve_routes(dissolve_api=None, sessions=_StubSessions()) is None
    assert build_dissolve_routes(
        dissolve_api=_StubDissolve(), sessions=_StubSessions()
    ) is not None


# ------------------------------------------------------------------ access
def test_an_anonymous_post_is_refused_before_anything_is_read():
    """The stub used to invent an anonymous planner; a request with no session is refused."""
    routes, engine, audit, sessions = _unit()
    status, _headers, body = _call(routes, cookies={})
    assert status == 401
    assert json.loads(body)["code"] == "SESSION_REQUIRED"
    assert engine.calls == []
    assert sessions.opened == []
    assert audit.events == []


def test_a_session_the_store_does_not_know_is_refused():
    routes, engine, _audit, _sessions = _unit()
    status, _headers, body = _call(routes, cookies={"cp_session": "gone"})
    assert status == 401
    assert json.loads(body)["code"] == "SESSION_REQUIRED"
    assert engine.calls == []


def test_a_project_the_caller_cannot_open_is_answered_without_detail():
    routes, engine, _audit, sessions = _unit(sessions=_StubSessions(openable=False))
    status, _headers, body = _call(routes)
    assert status == 403
    assert json.loads(body)["code"] == "AUTHORIZATION_DENIED"
    assert sessions.opened == [("good", PROJECT)]
    assert engine.calls == []


def test_a_context_from_another_tenant_is_refused_before_the_engine_runs():
    routes, engine, _audit, _sessions = _unit(
        sessions=_StubSessions(context=_StubContext(cross_scope=True))
    )
    status, _headers, body = _call(routes)
    assert status == 403
    assert json.loads(body)["code"] == "CROSS_SCOPE_ACCESS"
    assert engine.calls == []


def test_the_write_reaches_the_engine_in_the_sessions_own_scope():
    """No fabricated scope: tenant, project and actor are the session's, not "default"."""
    routes, engine, _audit, _sessions = _unit()
    status = _call(routes)[0]
    assert status == 200
    call = engine.calls[0]
    assert call["scope"] == BackendScope(TENANT, PROJECT, 7)
    auth = call["auth_context"]
    assert (auth.tenant_id, auth.project_id, auth.user_id) == (TENANT, PROJECT, "u1")
    assert "planner" in auth.roles
    assert call["idempotency_key"] == "dissolve-B-1"
    assert call["expected_revision"] == 1
    assert call["retain_lag"] is False


def test_a_get_is_not_a_dissolve():
    routes, engine, _audit, _sessions = _unit()
    status, _headers, body = _call(routes, method="GET", body=b"")
    assert status == 405
    assert json.loads(body)["code"] == "METHOD_NOT_ALLOWED"
    assert engine.calls == []


# ------------------------------------------------------------------ gates
def test_the_engineering_module_box_answers_before_anything_else():
    audit = _StubAudit()
    administration = _StubAdministration(module_allowed=False)
    routes, engine, _audit, sessions = _unit(audit=audit, administration_api=administration)
    status, _headers, body = _call(routes)
    assert status == 403
    assert json.loads(body)["code"] == MODULE_DENIED
    assert engine.calls == []
    assert sessions.opened == []
    assert "module.denied" in audit.actions()


def test_dissolve_is_gated_by_the_delete_activities_box():
    """Real gate table, not a stub: Dissolve deletes an activity, so p.72's box decides it."""
    privilege = route_privilege("POST", PATH, _body(), project_id=PROJECT)
    assert privilege is not None
    assert privilege.key == "project.delete_activities"
    # The sibling the box already stood on is unchanged, and a plain activity write is not
    # swept into the delete box by the new rule.
    plain = route_privilege(
        "POST", f"/api/projects/{PROJECT}/p6/activities", b"{}", project_id=PROJECT
    )
    assert plain is not None
    assert plain.key == "project.add_edit_activities_except_relationships"


def test_a_profile_without_delete_activities_is_privilege_denied_before_the_engine():
    audit = _StubAudit()
    administration = _StubAdministration(mutation_allowed=False, reason="profile-denied")
    routes, engine, _audit, _sessions = _unit(audit=audit, administration_api=administration)
    status, _headers, body = _call(routes)
    assert status == 403
    payload = json.loads(body)
    assert payload["code"] == PRIVILEGE_DENIED
    assert engine.calls == []
    assert administration.routes[0].key == "project.delete_activities"
    assert "privilege.denied" in audit.actions()


def test_a_role_without_project_write_is_refused_when_no_profile_is_assigned():
    routes, engine, audit, _sessions = _unit(write_allowed=False)
    status, _headers, body = _call(routes)
    assert status == 403
    assert json.loads(body)["code"] == "P6_WRITE_FORBIDDEN"
    assert engine.calls == []
    assert "activity.dissolve.denied" in audit.actions()


# ------------------------------------------------------------------ bodies
@pytest.mark.parametrize(
    ("body", "code"),
    (
        (b"{not json", "REQUEST_BODY_INVALID"),
        (b"[1,2]", "REQUEST_BODY_INVALID"),
        (b'{"expected_revision": "soon", "idempotency_key": "k"}',
         "P6_DISSOLVE_EXPECTED_REVISION_INVALID"),
        (b'{"idempotency_key": "k"}', "P6_DISSOLVE_EXPECTED_REVISION_INVALID"),
        (b'{"expected_revision": 1, "idempotency_key": "k", "retain_lag": "yes"}',
         "P6_DISSOLVE_RETAIN_LAG_INVALID"),
        (_body(idempotency_key=_OMIT), "IDEMPOTENCY_KEY_REQUIRED"),
        (_body(idempotency_key="   "), "IDEMPOTENCY_KEY_REQUIRED"),
    ),
)
def test_a_body_that_does_not_name_its_write_is_refused_before_the_engine(body, code):
    routes, engine, _audit, _sessions = _unit()
    status, _headers, payload = _call(routes, body=body)
    assert status == 400, payload
    assert json.loads(payload)["code"] == code
    assert engine.calls == []


def test_a_revision_sent_as_digits_by_a_hand_written_body_is_accepted():
    routes, engine, _audit, _sessions = _unit()
    status = _call(routes, body=b'{"expected_revision": "3", "idempotency_key": "k"}')[0]
    assert status == 200
    assert engine.calls[0]["expected_revision"] == 3


# ----------------------------------------------------------- responses
def test_a_dissolved_activity_answers_the_contract_the_shell_is_written_against():
    audit = _StubAudit()
    routes, engine, _audit, _sessions = _unit(audit=audit)
    status, headers, body = _call(routes)
    assert status == 200
    assert headers["Content-Type"].startswith("application/json")
    payload = json.loads(body)
    assert payload == {
        "kind": "activity_dissolve",
        "activity_id": "B",
        "created_relationships": ["REL-A-C"],
        "removed_relationships": ["REL-A-B", "REL-B-C"],
        "project_revision": 8,
        "contract_version": DISSOLVE_CONTRACT_VERSION,
    }
    dissolve_rows = [event for event in audit.events if event["action"] == "activity.dissolve"]
    assert len(dissolve_rows) == 1
    assert dissolve_rows[0]["entity_id"] == "B"
    assert dissolve_rows[0]["tenant_id"] == TENANT
    assert dissolve_rows[0]["detail"]["created_relationships"] == 1


def test_an_activity_without_both_sides_is_a_conflict_named_by_code():
    """Help 11287-11288, said as the reason rather than as a blanket "unavailable"."""
    engine = _StubDissolve(
        raises=ActivityDissolveRequiresLinksError("B", "no predecessor found")
    )
    audit = _StubAudit()
    routes, _engine, _audit, _sessions = _unit(engine, audit=audit)
    status, _headers, payload = _call(routes)
    assert status == 409
    body = json.loads(payload)
    assert body["code"] == "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS"
    assert body["message_key"] == "error.dissolve.requires_links"
    assert body["retryable"] is False
    assert body["details"]["reason"] == "Cannot dissolve B: no predecessor found"
    assert "activity.dissolve.refused" in audit.actions()


@pytest.mark.parametrize(
    ("raised", "status", "code"),
    (
        (ActivityNotFoundError("B"), 404, "P6_ACTIVITY_NOT_FOUND"),
        (ActivityOperationError("P6_ACTIVITY_NOT_FOUND:B 7"), 404, "P6_ACTIVITY_NOT_FOUND"),
        (ActivityOperationError("REVISION_CONFLICT"), 409, "P6_REVISION_CONFLICT"),
        (ActivityOperationError("IDEMPOTENCY_KEY_REUSED"), 409, "IDEMPOTENCY_KEY_REUSED"),
        (
            ActivityOperationError("P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES:{\"A\":1}"),
            409,
            "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES",
        ),
    ),
)
def test_the_engines_refusals_keep_their_names_and_get_a_real_status(raised, status, code):
    routes, _engine, _audit, _sessions = _unit(_StubDissolve(raises=raised))
    got, _headers, payload = _call(routes)
    assert got == status, payload
    assert json.loads(payload)["code"] == code


def test_a_crash_is_a_500_and_never_a_quiet_success():
    routes, _engine, _audit, _sessions = _unit(_StubDissolve(raises=RuntimeError("boom")))
    status, _headers, payload = _call(routes)
    assert status == 500
    body = json.loads(payload)
    assert body["code"] == "INTERNAL_ERROR"
    assert body["retryable"] is True


# ------------------------------------------------------------- the engine half
@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA foreign_keys = ON")
    yield conn
    conn.close()


@pytest.fixture
def scope():
    return BackendScope(TENANT, PROJECT, 7)


@pytest.fixture
def relationship_repo(connection):
    return SQLiteRelationshipMasterRepository(connection)


@pytest.fixture
def activity_repo(connection):
    return SQLiteActivityMasterRepository(connection)


@pytest.fixture
def wbs_repo(connection):
    repo = SQLiteWBSMasterRepository(connection)
    repo.save(
        WBSMaster(
            scope=BackendScope(TENANT, PROJECT, 7),
            wbs_id="W-ROOT",
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name="Root WBS",
            sequence_number=0,
            status=WBSStatus.ACTIVE,
        )
    )
    return repo


@pytest.fixture
def engine(connection, relationship_repo, activity_repo, wbs_repo):
    """The real service, composed the way production_composition composes it."""
    policy = _RealPolicy()
    store = ActivityOperationStore(connection, placeholder="?")
    store.initialize()
    return ActivityDissolveAPI(
        relationship_api=P6RelationshipAPI(
            relationship_repo, policy, activity_repo
        ),
        activity_operation_api=P6ActivityOperationAPI(
            activity_repository=activity_repo,
            wbs_repository=wbs_repo,
            store=store,
            authorization_policy=policy,
            transaction_manager=SQLiteTransactionManager(connection),
        ),
        relationship_repository=relationship_repo,
        activity_repository=activity_repo,
    )


class _RealPolicy:
    """Everything the session's own roles are allowed; this half is about rows, not roles."""

    def is_allowed(self, auth: object, permission: object) -> bool:
        return True


def _activity(scope, activity_id):
    return ActivityMaster(
        scope=scope,
        activity_id=activity_id,
        name=f"Activity {activity_id}",
        duration_value=Decimal("1"),
        duration_unit=DurationUnit.WORKING_DAY,
        wbs_id="W-ROOT",
    )


def _relationship(scope, relationship_id, predecessor, successor, lag="0"):
    return RelationshipMaster(
        scope=scope,
        relationship_id=relationship_id,
        predecessor_id=predecessor,
        successor_id=successor,
        relationship_type=RelationshipType.FS,
        lag_value=Decimal(lag),
        lag_unit=DurationUnit.WORKING_DAY,
    )


def _engine_routes(engine, *, audit=None):
    stub_audit = audit or _StubAudit()
    return (
        DissolveHttpRoutes(
            dissolve_api=engine,
            sessions=_StubSessions(),
            authorization_policy=_StubPolicy(),
            audit_recorder=stub_audit,
        ),
        stub_audit,
    )


def _seed(scope, activity_repo, relationship_repo):
    auth = AuthorizationContext(
        tenant_id=TENANT,
        project_id=PROJECT,
        user_id="u1",
        roles=frozenset({"planner"}),
    )
    api = P6ActivityMasterAPI(activity_repo, _RealPolicy())
    for activity_id in ("A", "B", "C"):
        api.create(_activity(scope, activity_id), auth_context=auth)
    rel_api = P6RelationshipAPI(relationship_repo, _RealPolicy(), activity_repo)
    rel_api.create(
        _relationship(scope, "REL-A-B", "A", "B"), auth_context=auth, expected_revision=0
    )
    rel_api.create(
        _relationship(scope, "REL-B-C", "B", "C"), auth_context=auth, expected_revision=0
    )
    return auth


def test_a_served_dissolve_rejoins_a_to_c_and_deletes_b(engine, scope, activity_repo, relationship_repo):
    auth = _seed(scope, activity_repo, relationship_repo)
    routes, audit = _engine_routes(engine)
    response = routes.handle(
        "POST",
        PATH,
        cookies={"cp_session": "good"},
        body=_body(expected_revision=activity_repo.get(scope, "B").record_revision),
    )
    status, _headers, body = response
    assert status == 200, body
    payload = json.loads(body)
    assert payload["activity_id"] == "B"
    assert payload["created_relationships"] == ["REL-DISSOLVE-REL-A-B-REL-B-C"]
    assert sorted(payload["removed_relationships"]) == ["REL-A-B", "REL-B-C"]

    remaining = relationship_repo.list(scope)
    assert [(rel.predecessor_id, rel.successor_id) for rel in remaining] == [("A", "C")]
    # Help 11328-11331: the rejoin drops the lag unless Retain lag is set.
    assert remaining[0].lag_value == Decimal("0")
    assert activity_repo.get(scope, "B") is None
    assert activity_repo.get(scope, "A") is not None
    assert audit.actions().count("activity.dissolve") == 1
    assert auth.user_id == "u1"


def test_retain_lag_adds_the_predecessors_lag_to_the_successors(engine, scope, activity_repo, relationship_repo):
    """pages.txt:11328-11331 with the Retain lag preference on (pages.txt:29500-29503)."""
    _seed(scope, activity_repo, relationship_repo)
    relationship_repo.save(
        _relationship(scope, "REL-A-B", "A", "B", lag="2"), expected_revision=1
    )
    relationship_repo.save(
        _relationship(scope, "REL-B-C", "B", "C", lag="3"), expected_revision=1
    )
    routes, _audit = _engine_routes(engine)
    status, _headers, body = routes.handle(
        "POST",
        PATH,
        cookies={"cp_session": "good"},
        body=_body(
            retain_lag=True,
            expected_revision=activity_repo.get(scope, "B").record_revision,
        ),
    )
    assert status == 200, body
    rejoined = relationship_repo.list(scope)
    assert [(rel.predecessor_id, rel.successor_id, str(rel.lag_value)) for rel in rejoined] == [
        ("A", "C", "5")
    ]


def test_an_activity_id_from_another_tenant_is_not_dissolved_and_says_not_found(
    engine, scope, activity_repo, relationship_repo
):
    """Tenant isolation at the door: a foreign id is not "missing links", it is not here.

    ``X`` exists only in another tenant's project. Read through this session's scope it has
    no relationships either, so without the existence check the caller would be told "no
    predecessor found" — a sentence about a row this project never had.
    """
    _seed(scope, activity_repo, relationship_repo)
    other = BackendScope("t2", "P-9", 1)
    activity_repo.save(
        ActivityMaster(
            scope=other,
            activity_id="X",
            name="Foreign X",
            duration_value=Decimal("1"),
            duration_unit=DurationUnit.WORKING_DAY,
            # The other tenant's own project has no WBS rows, which is how a legacy foreign
            # row is stored; the point is that it is not this scope's row.
            wbs_id=None,
        ),
        expected_revision=0,
    )

    routes, _audit = _engine_routes(engine)
    status, _headers, body = routes.handle(
        "POST",
        f"/api/projects/{PROJECT}/p6/activities/X/dissolve",
        cookies={"cp_session": "good"},
        body=_body(expected_revision=1),
    )
    assert status == 404, body
    assert json.loads(body)["code"] == "P6_ACTIVITY_NOT_FOUND"
    # Nothing was rewired in this project either: the check runs before the first create.
    assert sorted(rel.relationship_id for rel in relationship_repo.list(scope)) == [
        "REL-A-B",
        "REL-B-C",
    ]
    assert relationship_repo.list(other) == ()


def test_an_activity_without_both_sides_is_refused_by_the_engine_itself(
    engine, scope, activity_repo, relationship_repo
):
    auth = AuthorizationContext(
        tenant_id=TENANT, project_id=PROJECT, user_id="u1", roles=frozenset({"planner"})
    )
    P6ActivityMasterAPI(activity_repo, _RealPolicy()).create(
        _activity(scope, "LONE"), auth_context=auth
    )
    routes, _audit = _engine_routes(engine)
    status, _headers, body = routes.handle(
        "POST",
        f"/api/projects/{PROJECT}/p6/activities/LONE/dissolve",
        cookies={"cp_session": "good"},
        body=_body(expected_revision=activity_repo.get(scope, "LONE").record_revision),
    )
    assert status == 409, body
    assert json.loads(body)["code"] == "P6_ACTIVITY_DISSOLVE_REQUIRES_LINKS"
    assert activity_repo.get(scope, "LONE") is not None


# ---------------------------------------------------------------- the WSGI half
class _LifecycleStub:
    """Proves what the lifecycle router still answers, so "no shadowing" is measurable."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, str]] = []

    def handle(self, method, path, *, cookies, body, headers):
        self.seen.append((method, path))
        return (404, {"Content-Type": "application/json"}, b'{"code":"LIFECYCLE_FALLBACK"}')


def _request(app, method, path, *, body=None, cookies="cp_session=good"):
    from io import BytesIO

    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": str(len(payload)),
        "HTTP_COOKIE": cookies,
        "wsgi.input": BytesIO(payload),
    }
    statuses: list[str] = []
    chunks = list(app(environ, lambda status, headers: statuses.append(status)))
    return statuses[0], json.loads(b"".join(chunks))


def test_the_dispatcher_reaches_the_family_and_keeps_every_lifecycle_path():
    lifecycle = _LifecycleStub()
    routes, _engine, _audit, _sessions = _unit()
    app = ProjectLifecycleWsgiApp(lifecycle, extra_routes=(routes,))

    status, payload = _request(
        app,
        "POST",
        PATH,
        body={
            "contract_version": DISSOLVE_CONTRACT_VERSION,
            "expected_revision": 1,
            "idempotency_key": "dissolve-B-1",
        },
    )
    assert status == "200 OK", payload
    assert payload["kind"] == "activity_dissolve"

    # The paths the family does not own still fall through, so mounting it shadowed nothing.
    status, payload = _request(app, "GET", f"/api/projects/{PROJECT}/p6/activities")
    assert status == "404 Not Found"
    assert payload["code"] == "LIFECYCLE_FALLBACK"
    assert ("GET", f"/api/projects/{PROJECT}/p6/activities") in lifecycle.seen

    status, payload = _request(app, "POST", f"/api/projects/{PROJECT}/p6/activities/B")
    assert payload["code"] == "LIFECYCLE_FALLBACK"
    assert ("POST", f"/api/projects/{PROJECT}/p6/activities/B") in lifecycle.seen


def test_a_dissolve_without_a_session_cookie_is_refused_through_the_adapter():
    routes, engine, _audit, _sessions = _unit()
    app = ProjectLifecycleWsgiApp(_LifecycleStub(), extra_routes=(routes,))
    status, payload = _request(app, "POST", PATH, cookies="", body={})
    assert status == "401 Unauthorized", payload
    assert payload["code"] == "SESSION_REQUIRED"
    assert engine.calls == []
