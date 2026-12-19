"""The schema catalog rides the settlement door, and nothing about that door widens.

Row 68 mounted ``/api/deployment/drift/settlements``; row 70 adds ``/api/deployment/catalog`` to the same family
rather than writing a sibling module, because the second door needs the same cookie resolution, the same owner
gate, the same audit sink and the same error shape - and a second implementation of those four would be a second
gate to audit. What this file therefore pins is the boundary of that decision: the verbs differ per path, the
contract version differs per path, the audit action differs per path, and the session and owner gates are
literally the same three lines. The catalog is read-only, so a write there is refused before any identity is
looked at; the owner gate still has to hold for the read, because a relation inventory is exactly the kind of
body an unauthenticated caller would like.

Every refusal here is proven against a fake that answers the catalog's two reads happily: a 403 that arrived
because the database refused would be the fake's doing rather than the gate's. Statements are recorded, so
"this door only reads" is a measurement rather than an assertion about intent.

Run:  PYTHONPATH=src pytest -q tests/test_schema_catalog_routes.py
"""

from __future__ import annotations

import json
from typing import Any

from construction_pm.application.project_lifecycle import SessionError
from construction_pm.deployment.migrations import _manifest_text
from construction_pm.http import drift_settlement_routes as mod
from construction_pm.http.drift_settlement_routes import (
    CATALOG_CONTRACT_VERSION,
    CATALOG_PATH,
    CONTRACT_VERSION,
    DriftSettlementHttpRoutes,
    SETTLEMENT_PATH,
)

OWNER = "hasan@cubi.example"
_FINGERPRINT = "SELECT table_name, column_name, data_type, is_nullable"
_MANIFEST = "SELECT version, structure_manifest FROM cubi_schema_migration"


class _Result:
    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Db:
    """Answers the catalog's fingerprint and ledger reads; anything else is recorded and refused.

    The settlement register read is deliberately *not* answered: it arrives from the other namespace, and here it
    proves that an unreadable register degrades to ``register_readable: false`` without dragging the catalog down
    with it. ``raise_on`` chooses which catalog read the database refuses.
    """

    def __init__(self, columns=None, manifests=None, raise_on="") -> None:
        self.columns = list(
            columns
            if columns is not None
            else [
                ("cubi_project", "project_id", "text", "NO", ""),
                ("cubi_activity", "activity_id", "text", "NO", ""),
            ]
        )
        self.manifests = dict(manifests if manifests is not None else {20: {"cubi_project": "a" * 16}})
        self.raise_on = raise_on
        self.statements: list[str] = []

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.statements.append(statement)
        if statement.startswith(_FINGERPRINT):
            if self.raise_on == "columns":
                raise RuntimeError("catalog read refused")
            return _Result(self.columns)
        if statement.startswith(_MANIFEST):
            if self.raise_on == "manifest":
                raise RuntimeError("ledger read refused")
            return _Result(
                [(v, _manifest_text(m)) for v, m in sorted(self.manifests.items())]
            )
        raise AssertionError("not a catalog statement: %s" % statement[:90])

    def writes(self) -> list[str]:
        return [
            s
            for s in self.statements
            if s.split()[0].upper() in {"INSERT", "UPDATE", "DELETE", "CREATE", "ALTER", "DROP"}
        ]


class _Session:
    def __init__(self, roles=("global_admin",), user_id=OWNER, tenant_id="t-1") -> None:
        self.user_id = user_id
        self.tenant_id = tenant_id
        self.roles = frozenset(roles)


class _Sessions:
    def __init__(self, session=None, raises=False) -> None:
        self.session = session if session is not None else _Session()
        self.raises = raises
        self.calls = 0

    def get_session(self, session_id, *, now):
        self.calls += 1
        if self.raises:
            raise SessionError("SESSION_NOT_FOUND")
        return self.session


class _Recorder:
    def __init__(self, raises=False) -> None:
        self.events: list[dict[str, Any]] = []
        self.raises = raises

    def record(self, **kw):
        if self.raises:
            raise RuntimeError("audit store unavailable")
        self.events.append(kw)


def _routes(session=None, raises=False, raise_on="", recorder=None, **db_kw):
    db = _Db(raise_on=raise_on, **db_kw)
    sessions = _Sessions(session=session, raises=raises)
    audit = _Recorder() if recorder is None else recorder
    return (
        DriftSettlementHttpRoutes(connection=db, sessions=sessions, audit_recorder=audit),
        db,
        sessions,
        audit,
    )


def _call(routes, verb, path=CATALOG_PATH, cookie="sess-1", body=b"{}"):
    raw = body.encode("utf-8") if isinstance(body, str) else body
    return routes.handle(
        verb, path, cookies={"cp_session": cookie} if cookie else {}, body=raw
    )


def _payload(response) -> dict:
    return json.loads(response[2].decode("utf-8"))


# ---------------------------------------------------------------------------------------- the namespace
def test_the_family_owns_both_doors_and_nobody_elses():
    routes, *_ = _routes()
    for path in (SETTLEMENT_PATH, CATALOG_PATH):
        assert routes.owns(path) is True
        assert routes.owns(path + "/") is True
    for path in ("/api/audit", "/api/session", "/api/deployment/health", "/api/deployment",
                 "/api/deployment/catalog/extra", "/api/deployment/drift/settlement"):
        assert routes.owns(path) is False, path
        assert routes.handle("GET", path, cookies={"cp_session": "s"}) is None, path


def test_the_module_exposes_the_catalog_path_as_a_constant_of_its_own():
    # A mount that hardcodes the string elsewhere would drift from the gate silently.
    assert mod.CATALOG_PATH == "/api/deployment/catalog"
    assert mod.CATALOG_NAMESPACE == "catalog"
    assert mod.OWNED_PATHS == frozenset({mod.SETTLEMENT_PATH, mod.CATALOG_PATH})


# ------------------------------------------------------------------------------------ read-only verbs
def test_every_write_on_the_catalog_is_refused_before_any_identity_is_read():
    for verb in ("POST", "PUT", "PATCH", "DELETE", ""):
        routes, db, sessions, audit = _routes()
        response = _call(routes, verb)
        assert response[0] == 405, verb
        payload = _payload(response)
        assert payload["code"] == "METHOD_NOT_ALLOWED", verb
        assert payload["message_key"] == "error.route.method_not_allowed", verb
        assert payload["contract_version"] == CATALOG_CONTRACT_VERSION, verb
        assert sessions.calls == 0, verb
        assert db.statements == [] and audit.events == [], verb


def test_the_settlement_door_still_refuses_a_third_verb_on_its_own_contract():
    routes, db, sessions, audit = _routes()
    response = _call(routes, "PUT", SETTLEMENT_PATH)
    assert response[0] == 405
    payload = _payload(response)
    assert payload["contract_version"] == CONTRACT_VERSION
    assert sessions.calls == 0
    assert db.statements == [] and audit.events == []


def test_the_settlement_verbs_survive_the_second_namespace():
    routes, *_ = _routes()
    # GET on the register is still answered by this family, and its own contract version, not the catalog's.
    response = _call(routes, "GET", SETTLEMENT_PATH)
    assert response[0] == 200
    payload = _payload(response)
    assert payload["contract_version"] == CONTRACT_VERSION
    assert payload["register_readable"] is False
    assert "catalog_readable" not in payload


# --------------------------------------------------------------------------------------- the same gate
def test_an_anonymous_caller_gets_the_family_refusal_not_a_route_miss():
    routes, db, sessions, audit = _routes()
    response = _call(routes, "GET", cookie=None)
    assert response[0] == 401
    payload = _payload(response)
    assert payload["code"] == "SESSION_REQUIRED"
    assert payload["message_key"] == "error.session.required"
    assert payload["contract_version"] == CATALOG_CONTRACT_VERSION
    assert db.statements == [] and sessions.calls == 0 and audit.events == []


def test_an_unknown_session_gets_the_same_refusal_as_no_session_at_all():
    routes, db, *_ = _routes(raises=True)
    response = _call(routes, "GET")
    assert response[0] == 401
    assert _payload(response)["code"] == "SESSION_REQUIRED"
    assert db.statements == []


def test_a_non_owner_cannot_read_the_schema_inventory_and_the_refusal_is_audited():
    routes, db, sessions, audit = _routes(session=_Session(roles=("project_viewer",)))
    response = _call(routes, "GET")
    assert response[0] == 403
    payload = _payload(response)
    assert payload["code"] == "AUTHORIZATION_DENIED"
    assert payload["message_key"] == "error.authorization.denied"
    assert payload["contract_version"] == CATALOG_CONTRACT_VERSION
    # The refusal happened while the database was readable, so it is the gate's doing and not a stub's silence.
    assert db.statements == []
    assert [e["action"] for e in audit.events] == ["schema.catalog.denied"]
    assert audit.events[0]["entity_kind"] == "security"
    assert audit.events[0]["entity_id"] == "AUTHORIZATION_DENIED"
    assert audit.events[0]["project_id"] is None
    assert audit.events[0]["actor_user_id"] == OWNER


def test_a_refusal_on_one_door_is_audited_under_the_other_doors_action():
    routes, db, sessions, audit = _routes(session=_Session(roles=("project_viewer",)))
    _call(routes, "GET", SETTLEMENT_PATH)
    _call(routes, "GET", CATALOG_PATH)
    assert [e["action"] for e in audit.events] == [
        "drift.settlement.denied",
        "schema.catalog.denied",
    ]


def test_an_audit_failure_never_masks_the_refusal():
    routes, *_ = _routes(session=_Session(roles=()), recorder=_Recorder(raises=True))
    assert _call(routes, "GET")[0] == 403


# ------------------------------------------------------------------------------------------ the answer
def test_the_owner_gets_the_relation_inventory_and_nothing_is_written():
    routes, db, sessions, audit = _routes()
    response = _call(routes, "GET")
    assert response[0] == 200
    payload = _payload(response)
    assert payload["contract_version"] == CATALOG_CONTRACT_VERSION
    assert payload["tenant_id"] == "t-1"
    assert payload["catalog_readable"] is True
    assert payload["manifest_rows"] == 1
    assert payload["manifest_first"] == payload["manifest_last"] == 20
    names = sorted(e["name"] for e in payload["relations"])
    assert names == ["cubi_activity", "cubi_project"]
    activity = next(e for e in payload["relations"] if e["name"] == "cubi_activity")
    project = next(e for e in payload["relations"] if e["name"] == "cubi_project")
    assert activity["present"] is True and activity["first_version"] is None
    assert activity["digest_moved"] is None
    assert project["first_version"] == 20 and project["digest_moved"] is True
    assert payload["unmanifested"] == ["cubi_activity"]
    assert payload["absent_now"] == []
    assert db.writes() == []
    assert len(db.statements) == 2, db.statements
    # A read behind the owner gate is not a decision, so it leaves no audit row - the settlement GET's rule.
    assert audit.events == []


def test_a_refused_catalog_read_answers_the_flag_rather_than_a_server_error():
    for refuse in ("columns", "manifest"):
        routes, db, *_ = _routes(raise_on=refuse)
        response = _call(routes, "GET")
        assert response[0] == 200, refuse
        payload = _payload(response)
        assert payload["catalog_readable"] is False, refuse
        assert payload["relations"] == [], refuse
        assert payload["contract_version"] == CATALOG_CONTRACT_VERSION, refuse


def test_the_response_carries_no_credential_and_no_free_text_from_the_database():
    routes, *_ = _routes(columns=[('cubi"x', "id", "text", "NO", ""), ("cubi_project", "id", "text", "NO", "")])
    payload = _payload(_call(routes, "GET"))
    assert payload["relations_withheld"] == 1
    assert [e["name"] for e in payload["relations"]] == ["cubi_project"]
    assert "sess-1" not in json.dumps(payload)
