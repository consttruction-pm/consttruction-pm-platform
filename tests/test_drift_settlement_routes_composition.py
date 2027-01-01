"""Rows 68 and 70 over the *composed* application: the mount decision, the transport, and no shadow of a neighbour.

The route family's own refusals are pinned in ``test_drift_settlement_routes.py`` against the real writer. What
this file proves is the part a family suite cannot see:

* the family mounts on a Postgres deployment and does not mount on the SQLite preview slice, so the namespace
  answers the lifecycle router's own 404 rather than a half-working register;
* row 70's catalog door rides that same decision: one mount governs both paths, so a preview slice cannot expose
  a relation inventory it has no ledger for, and the composed application answers the catalog through the same
  transport, gates and audit register as the register;
* the WSGI transport carries the session cookie and the JSON body to the family and the answer back out with the
  headers the transport adds;
* the mount shadows no neighbour: ``/api/audit`` and the Apply Actuals namespace still answer as they did;
* the settlement write goes through the same request connection the deployment hands its repositories, which is
  what lets the request wrapper commit or roll it back instead of opening a second connection.

Run:  PYTHONPATH=src pytest -q tests/test_drift_settlement_routes_composition.py
"""

from __future__ import annotations

import json
from typing import Any

from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    SETTLEMENT_TABLE,
    _step_checksum_at,
)
from construction_pm.http.drift_settlement_routes import (
    CATALOG_PATH,
    SETTLEMENT_PATH,
    DriftSettlementHttpRoutes,
)
from construction_pm.http.production_composition import (
    _build_drift_settlement_routes,
    build_project_lifecycle_wsgi_app,
)
from construction_pm.activity_master_repository import (
    PostgresActivityMasterRepository,
)
from test_apply_actuals_production_composition import (
    PROJECT,
    _app,
    _call,
    _fixture,
)

_STEP5 = next(step for step in PRODUCTION_STEPS if step.version == 5)


class _Stub:
    """A psycopg-shaped connection that answers exactly the statements this family needs.

    Anything else is a red: a family that decided to run DDL on the request path, or to read a column the
    register does not define, would otherwise pass quietly. The two catalog reads are answered with a schema
    that disagrees with its own newest manifest, so the composition test has a real join to report rather than
    an empty one.
    """

    def __init__(self, *, statements: list[str]) -> None:
        self.statements = statements
        self.commits = 0

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.statements.append(statement)
        if statement.startswith("SELECT version, name, checksum, structure_hash, step_revision"):
            return _Rows([(5, _STEP5.name, _step_checksum_at(_STEP5, 1), None, 1)])
        if statement.startswith("INSERT INTO " + SETTLEMENT_TABLE):
            return _Rows([])
        if statement.startswith("SELECT version, kind, recorded_revision, registry_revision"):
            return _Rows([(5, "revision", 1, 2, _STEP5.checksum, "witness", None)])
        if statement.startswith("SELECT table_name, column_name, data_type, is_nullable"):
            return _Rows(
                [
                    ("cubi_project", "project_id", "text", "NO", ""),
                    ("cubi_leave", "leave_id", "text", "NO", ""),
                ]
            )
        if statement.startswith("SELECT portfolio_key FROM portfolio_selection"):
            # The session's own portfolio read rides every request on this connection
            # (the selection store is mounted app-wide); it is not this family's SQL.
            return _Rows([])
        if statement.startswith("SELECT version, structure_manifest FROM cubi_schema_migration"):
            return _Rows([(5, json.dumps({"cubi_project": "a" * 16}))])
        if statement == "SELECT portfolio_key FROM portfolio_selection WHERE session_id=%s":
            # The portfolio preference read the project register makes on every
            # ``GET /api/projects`` since its store mounted on the deployment
            # engine. It belongs to a neighbour family and answers "no row" here,
            # which is that family's documented default (Help's unfiltered
            # portfolio). Named exactly, so a write or a DDL statement on this
            # connection still raises below.
            return _Rows([])
        raise AssertionError("unexpected statement on the request connection: %s" % statement[:80])

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        raise AssertionError("the family must not manage the transaction itself")


class _Rows:
    def __init__(self, rows) -> None:
        self.rows = list(rows)

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None


def test_the_family_does_not_mount_on_a_sqlite_preview_slice() -> None:
    assert _build_drift_settlement_routes(
        activities=None, lifecycle_api=None, audit_recorder=None, clock=None
    ) is None
    fixture = _fixture()
    sqlite_routes, _audits = _app(fixture)
    # The unmounted namespace answers with the lifecycle router's own 404, not an empty register.
    status, payload = _call(sqlite_routes, "GET", SETTLEMENT_PATH)
    assert status == "404 Not Found", payload
    assert payload["code"] == "ROUTE_NOT_FOUND"
    assert _call(sqlite_routes, "POST", SETTLEMENT_PATH, body={"version": 5})[0] == "404 Not Found"


def test_the_family_mounts_on_a_postgres_deployment_and_keeps_the_request_proxy() -> None:
    connection = _Stub(statements=[])
    family = _build_drift_settlement_routes(
        activities=PostgresActivityMasterRepository(connection),
        lifecycle_api=None,
        audit_recorder=None,
        clock=None,
    )
    assert family is not None
    # One connection, the request-scoped one: the family writes through the object the repository holds, so the
    # request wrapper's commit or rollback covers the settlement along with the rest of the request.
    assert family._connection is connection
    assert isinstance(family._connection, _Stub)


def test_a_settlement_written_through_the_composed_application_binds_the_session() -> None:
    statements: list[str] = []
    app, audit, _clock = _composed(statements)
    status, payload = _call(app, "POST", SETTLEMENT_PATH, body={"version": 5, "note": "witnessed here"})
    assert status == "200 OK", payload
    assert payload["settlement"]["settled_by"] == "witness"
    assert payload["settlement"]["registry_revision"] == 2
    assert any(statement.startswith("SELECT version, name, checksum") for statement in statements)
    inserts = [s for s in statements if s.startswith("INSERT INTO " + SETTLEMENT_TABLE)]
    assert len(inserts) == 1
    # The register read beside the write rides the same connection, not a second one.
    status, listed = _call(app, "GET", SETTLEMENT_PATH)
    assert status == "200 OK", listed
    assert listed["register_readable"] is True
    assert listed["settlements"][0]["version"] == 5
    assert [event["action"] for event in audit.audits if "drift.settlement" in event["action"]] == [
        "drift.settlement.record"
    ]
    assert audit.audits[0]["actor_user_id"] == "witness"


def test_the_catalog_answers_through_the_same_mount_and_writes_nothing() -> None:
    """Row 70's door reached through the deployment's own transport, not a router called directly.

    This is the composition claim: the catalog needed no second mount, no second gate and no second audit
    register, and a GET through the built application answers it with the join of the live fingerprint and the
    newest recorded manifest while issuing no write on the request connection.
    """

    statements: list[str] = []
    from test_apply_actuals_production_composition import TENANT

    app, audit, _clock = _composed(statements)
    status, payload = _call(app, "GET", CATALOG_PATH)
    assert status == "200 OK", payload
    assert payload["contract_version"] == "cubi-schema-catalog.v1"
    assert payload["tenant_id"] == TENANT
    assert payload["catalog_readable"] is True
    assert payload["relations_live"] == 2
    assert payload["relations_recorded"] == 1
    assert payload["manifest_rows"] == 1
    assert payload["manifest_first"] == payload["manifest_last"] == 5
    project = next(e for e in payload["relations"] if e["name"] == "cubi_project")
    leave = next(e for e in payload["relations"] if e["name"] == "cubi_leave")
    assert project["digest_moved"] is True and project["last_version"] == 5
    assert leave["present"] is True and leave["first_version"] is None
    assert payload["unmanifested"] == ["cubi_leave"]
    assert payload["absent_now"] == []
    assert [s.split()[0].upper() for s in statements] == ["SELECT", "SELECT"], statements
    assert audit.audits == [], "a read behind the owner gate is not audited, on either door"


def test_a_write_on_the_catalog_is_refused_through_the_transport() -> None:
    statements: list[str] = []
    app, audit, _clock = _composed(statements)
    status, payload = _call(app, "POST", CATALOG_PATH, body={"version": 5})
    assert status == "405 Method Not Allowed", payload
    assert payload["code"] == "METHOD_NOT_ALLOWED"
    assert payload["contract_version"] == "cubi-schema-catalog.v1"
    assert statements == []
    assert audit.audits == []


def test_a_non_owner_cannot_read_the_catalog_through_the_composed_application() -> None:
    statements: list[str] = []
    app, audit, _clock = _composed(statements, roles=frozenset({"planner"}))
    status, payload = _call(app, "GET", CATALOG_PATH)
    assert status == "403 Forbidden", payload
    assert payload["code"] == "AUTHORIZATION_DENIED"
    assert statements == [], "the gate must decide before the fingerprint is taken"
    assert [event["action"] for event in audit.audits] == ["schema.catalog.denied"]
    assert audit.audits[0]["entity_kind"] == "security"


def test_a_refused_identity_never_reaches_the_database_through_the_transport() -> None:
    statements: list[str] = []
    app, audit, _clock = _composed(statements, roles=frozenset({"planner"}))
    status, payload = _call(app, "POST", SETTLEMENT_PATH, body={"version": 5})
    assert status == "403 Forbidden", payload
    assert payload["code"] == "AUTHORIZATION_DENIED"
    assert statements == []
    assert [event["action"] for event in audit.audits] == ["drift.settlement.denied"]


def test_the_mount_changes_no_answer_outside_its_own_namespace() -> None:
    """Build the same deployment twice, with and without the family, and compare every neighbour path.

    "Shadows no neighbour" is only worth stating if the comparison is mechanical: the lifecycle router and each
    other family must answer byte-identically whether or not this one is mounted. The Apply Actuals path is
    mounted on the deployment engine now (the register arrives with migration step 78), so it answers the same
    way in both builds -- which is exactly the point of comparing two builds rather than asserting one answer.
    """

    from construction_pm.http import production_composition as comp

    paths = [
        "/api/session",
        "/api/audit",
        "/api/projects",
        f"/api/projects/{PROJECT}/p6/apply-actuals",
        f"/api/projects/{PROJECT}/p6/project-checker",
        SETTLEMENT_PATH,
        CATALOG_PATH,
    ]
    with_family, _audit_a, _clock_a = _composed([])
    original = comp._build_drift_settlement_routes
    comp._build_drift_settlement_routes = lambda **_kw: None
    try:
        without, _audit_b, _clock_b = _composed([])
    finally:
        comp._build_drift_settlement_routes = original

    for path in paths:
        mounted = _call(with_family, "GET", path)
        unmounted = _call(without, "GET", path)
        if path in (SETTLEMENT_PATH, CATALOG_PATH):
            # The two paths this family owns are the only ones allowed to differ: each answers through the
            # family when it is mounted, and with the lifecycle router's 404 when the family is absent. One
            # mount decision governing both doors is the whole reason row 70 has no module of its own.
            assert mounted[0] == "200 OK", mounted
            assert mounted[1]["contract_version"] == (
                "cubi-drift-settlement.v1"
                if path == SETTLEMENT_PATH
                else "cubi-schema-catalog.v1"
            )
            assert unmounted[1]["code"] == "ROUTE_NOT_FOUND", unmounted
            continue
        assert mounted == unmounted, path

    # And the family is genuinely in the mount list the deployment builds: walk the wrappers until the WSGI
    # adapter's tuple appears, so a composition that stopped mounting cannot pass by leaving this empty.
    target: Any = with_family
    extra = None
    for _hop in range(4):
        found = getattr(target, "_extra_routes", None)
        if found is not None:
            extra = tuple(found)
            break
        target = getattr(target, "app", None) or getattr(target, "_app", None)
        if target is None:
            break
    assert extra is not None, "no WSGI adapter found to inspect"
    owners = [family for family in extra if getattr(family, "owns", None) is not None
              and family.owns(SETTLEMENT_PATH)]
    assert [type(family) for family in owners] == [DriftSettlementHttpRoutes], (
        "the settlement namespace must be owned by exactly this family: %s" % [type(f) for f in owners]
    )
    # Row 70's door is answered by that same mounted object. A second family on the mount list would be a second
    # cookie resolution, owner gate and audit sink to review, which is the duplication the row's design decision
    # exists to avoid; comparing to `owners` rather than to a type name is what makes that a measurement.
    catalog_owners = [
        family
        for family in extra
        if getattr(family, "owns", None) is not None and family.owns(CATALOG_PATH)
    ]
    assert catalog_owners == owners, (
        "the catalog door must ride the settlement family, not a neighbour of it: %s"
        % [type(f) for f in catalog_owners]
    )


def _composed(statements: list[str], *, roles=frozenset({"global_admin"}), fixture=None):
    """The deployment's own application, with a Postgres Activity Master over a request proxy."""

    from datetime import timedelta

    from construction_pm.application.authorization import default_project_policy
    from construction_pm.application.project_lifecycle import (
        AuthenticatedSession,
        ProjectLifecycleService,
    )
    from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
    from test_apply_actuals_production_composition import (
        NOW,
        Projects,
        Sessions,
        TENANT,
        Clock,
    )

    fixture = fixture or _fixture()
    clock = Clock()
    audit = _Audit()
    lifecycle = ProjectLifecycleAPI(
        ProjectLifecycleService(
            Sessions(AuthenticatedSession("s1", "witness", TENANT, frozenset(roles),
                                          NOW + timedelta(hours=1))),
            Projects(),
            default_project_policy(),
        )
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle,
        snapshot_repository=fixture["snapshots"],
        calendar_registry_factory=lambda: fixture["registry"],
        calculation_context_repository=fixture["contexts"],
        authorization_policy=default_project_policy(),
        activity_master_repository=PostgresActivityMasterRepository(_Stub(statements=statements)),
        tracking_resource_assignment_repository=fixture["assignments"],
        central_audit_recorder=audit,
        clock=clock,
    )
    return app, audit, clock


class _Audit:
    def __init__(self) -> None:
        self.audits: list[dict[str, Any]] = []

    def record(self, **kwargs):
        self.audits.append(kwargs)
