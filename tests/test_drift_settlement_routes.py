"""The drift-settlement register gets a caller: an authenticated POST, and nothing about it comes from the body.

Row 67 shipped :func:`record_drift_settlement` with no caller at all, which left ``settled_by`` writable only by
somebody holding a DSN session. Row 68 mounts ``/api/deployment/drift/settlements`` and its acceptance conditions
are exactly two: the actor is the session, and the refusals are the writer's. Both are tested against the real
writer rather than a double of it -- the fake below answers the same five-column ledger read and the same
``INSERT ... ON CONFLICT`` that :mod:`construction_pm.deployment.migrations` emits, and raises on any other
statement, so a route that bypassed the benign-drift rule would have to fake a sixth statement to pass.

Run:  PYTHONPATH=src pytest -q tests/test_drift_settlement_routes.py
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from construction_pm.application.project_lifecycle import SessionError
from construction_pm.deployment.migrations import (
    PRODUCTION_STEPS,
    SETTLEMENT_TABLE,
    MigrationError,
    _step_checksum_at,
)
from construction_pm.http import drift_settlement_routes as mod
from construction_pm.http.drift_settlement_routes import (
    SETTLEMENT_PATH,
    DriftSettlementHttpRoutes,
)

OWNER = "hasan@cubi.example"


class _Result:
    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _Db:
    """Answers the ledger read, the settlement read and the settlement write the way Postgres would.

    ``ledger`` maps a version to ``(name, checksum, recorded_revision)``. ``settlements`` is register content in
    column order. ``raise_on`` selects which statement throws, so the missing-relation case is a database fact
    rather than a mocked exception class, and an unrecognised statement is a red rather than an empty result.
    """

    def __init__(self, ledger=None, settlements=None, raise_on="") -> None:
        self.ledger = dict(ledger or {})
        self.settlements = list(settlements or [])
        self.raise_on = raise_on
        self.statements: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params=()):
        statement = " ".join(sql.split())
        self.statements.append((statement, tuple(params)))
        if statement.startswith("SELECT version, name, checksum, structure_hash, step_revision"):
            if self.raise_on == "ledger":
                raise RuntimeError('relation "cubi_schema_migrations" does not exist')
            return _Result(
                [(v, row[0], row[1], None, row[2]) for v, row in sorted(self.ledger.items())]
            )
        if statement.startswith("SELECT version, kind, recorded_revision, registry_revision"):
            if self.raise_on == "register":
                raise RuntimeError('relation "%s" does not exist' % SETTLEMENT_TABLE)
            return _Result(self.settlements)
        if statement.startswith("INSERT INTO " + SETTLEMENT_TABLE):
            if self.raise_on == "insert":
                raise RuntimeError('relation "%s" does not exist' % SETTLEMENT_TABLE)
            return _Result()
        raise AssertionError("unexpected statement: %s" % statement[:90])

    def insert(self):
        rows = [s for s in self.statements if s[0].startswith("INSERT INTO " + SETTLEMENT_TABLE)]
        return rows[0] if len(rows) == 1 else None

    def writes(self):
        return [s for s in self.statements if s[0].startswith("INSERT") or s[0].startswith("UPDATE")]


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


# The production shape row 66 witnessed: step 5 `project-lifecycle` at registry revision 2, recorded by the
# database at revision 1 with the checksum revision 1 carried. That pair is the only settleable case here.
_REGISTRY = tuple(
    type(step)(step.version, step.name, 2 if step.version == 5 else step.revision, step.run)
    for step in PRODUCTION_STEPS
)
_STEP5 = next(step for step in _REGISTRY if step.version == 5)
_LEDGER = {5: (_STEP5.name, _step_checksum_at(_STEP5, 1), 1)}


def _routes(session=None, raises=False, raise_on="", ledger=None, settlements=None, recorder=None):
    db = _Db(ledger=_LEDGER if ledger is None else ledger, settlements=settlements, raise_on=raise_on)
    sessions = _Sessions(session=session, raises=raises)
    audit = _Recorder() if recorder is None else recorder
    routes = DriftSettlementHttpRoutes(
        connection=db, sessions=sessions, audit_recorder=audit, steps=_REGISTRY
    )
    return routes, db, sessions, audit


def _payload(response) -> dict:
    return json.loads(response[2].decode("utf-8"))


def _post(routes, payload, cookie="sess-1"):
    if isinstance(payload, (bytes, str)):
        body = payload.encode("utf-8") if isinstance(payload, str) else payload
    else:
        body = json.dumps(payload).encode("utf-8")
    response = routes.handle(
        "POST", SETTLEMENT_PATH, cookies={"cp_session": cookie} if cookie else {}, body=body
    )
    return (response[0], response[1], response[2]) if response else (None, {}, b"")


def _get(routes, cookie="sess-1"):
    return routes.handle("GET", SETTLEMENT_PATH, cookies={"cp_session": cookie} if cookie else {})


def test_namespace_is_mine_and_nobody_elses():
    routes, *_ = _routes()
    assert routes.owns(SETTLEMENT_PATH) is True
    assert routes.owns(SETTLEMENT_PATH + "/") is True
    # Zero-intersection mount: anything else falls through to the unchanged lifecycle router.
    for path in ("/api/audit", "/api/session", "/api/deployment/health", "/api/projects/p-1/audit"):
        assert routes.owns(path) is False
        assert routes.handle("GET", path, cookies={"cp_session": "s"}) is None


def test_anonymous_caller_gets_no_settlement_and_writes_nothing():
    routes, db, sessions, audit = _routes()
    response = _post(routes, {"version": 5}, cookie=None)
    assert response[0] == 401
    assert _payload(response)["code"] == "SESSION_REQUIRED"
    assert sessions.calls == 0
    assert db.writes() == []
    assert audit.events == []


def test_expired_session_is_401_not_500():
    routes, db, sessions, _ = _routes(raises=True)
    response = _post(routes, {"version": 5})
    assert response[0] == 401 and sessions.calls == 1
    assert _payload(response)["retryable"] is False
    assert db.writes() == []


def test_ordinary_account_is_refused_and_the_refusal_is_audited():
    routes, db, _, audit = _routes(session=_Session(roles=("planner", "viewer")))
    response = _post(routes, {"version": 5})
    assert response[0] == 403
    assert _payload(response)["code"] == "AUTHORIZATION_DENIED"
    assert db.writes() == []
    assert [event["action"] for event in audit.events] == ["drift.settlement.denied"]
    assert audit.events[0]["entity_kind"] == "security"
    assert audit.events[0]["project_id"] is None
    assert audit.events[0]["actor_user_id"] == OWNER


def test_a_benign_revision_drift_settles_with_the_sessions_identity():
    routes, db, _, audit = _routes()
    response = _post(routes, {"version": 5, "note": "additive column, checked against the vendor schema"})
    assert response[0] == 200
    payload = _payload(response)
    assert payload["contract_version"] == "cubi-drift-settlement.v1"
    assert payload["settlement"] == {
        "version": 5,
        "kind": "revision",
        "recorded_revision": 1,
        "registry_revision": 2,
        "registry_checksum": _STEP5.checksum[:12],
        "settled_by": OWNER,
    }
    statement, params = db.insert()
    assert params[0:4] == (5, "revision", 1, 2)
    assert len(params[4]) == 64 and params[4] == _STEP5.checksum
    assert params[5] == OWNER
    assert params[6] == "additive column, checked against the vendor schema"
    assert "ON CONFLICT (version, kind) DO UPDATE" in statement
    assert "settled_at=now()" in statement
    assert [event["action"] for event in audit.events] == ["drift.settlement.record"]
    assert audit.events[0]["entity_id"] == "5:revision"
    assert audit.events[0]["entity_kind"] == "schema_drift_settlement"
    assert audit.events[0]["detail"]["recorded_revision"] == 1
    assert audit.events[0]["detail"]["registry_checksum"] == _STEP5.checksum[:12]
    assert audit.events[0]["detail"]["note_present"] is True


def test_the_body_cannot_choose_who_signed_off():
    # Negative control for the actor rule: plant a colleague's name and prove neither the statement nor the
    # response nor the audit event carries it. A route that trusted the body fails this and nothing else catches.
    routes, db, _, audit = _routes()
    response = _post(
        routes, {"version": 5, "settled_by": "someone.else@cubi.example", "actor": "root"}
    )
    assert response[0] == 200
    assert b"someone.else" not in response[2]
    assert b"root" not in json.dumps(db.insert()[1]).encode("utf-8")
    assert db.insert()[1][5] == OWNER
    assert audit.events[0]["actor_user_id"] == OWNER
    assert audit.events[0]["detail"].get("settled_by") is None


def test_note_is_truncated_by_the_writer_not_stored_verbatim():
    routes, db, *_ = _routes()
    assert _post(routes, {"version": 5, "note": "x" * 400})[0] == 200
    assert len(db.insert()[1][6]) == 140


def test_absent_note_stays_absent():
    routes, db, *_ = _routes()
    assert _post(routes, {"version": 5})[0] == 200
    assert db.insert()[1][6] is None


@pytest.mark.parametrize("kind", ["checksum", "body", "structural", "revisions", ""])
def test_a_kind_the_rule_refuses_is_refused_before_anything_is_read(kind):
    routes, db, sessions, audit = _routes()
    response = _post(routes, {"version": 5, "kind": kind})
    payload = _payload(response)
    assert response[0] == 400
    assert payload["code"] in {"DRIFT_KIND_NOT_SETTLEABLE", "REQUEST_BODY_INVALID"}
    assert db.writes() == []
    # An empty kind is a body fault; anything else reaches the writer, which refuses by name and reads nothing.
    if kind:
        assert sessions.calls == 1
        assert [event["action"] for event in audit.events] == ["drift.settlement.denied"]
        assert payload["code"] == "DRIFT_KIND_NOT_SETTLEABLE"


def test_a_refused_kind_is_not_echoed_back():
    routes, *_ = _routes()
    response = _post(routes, {"version": 5, "kind": "secret-ish-value"})
    assert response[0] == 400
    assert b"secret-ish" not in response[2]


@pytest.mark.parametrize("version", [None, True, 0, -5, "abc", 5.0, [5], "5x", ""])
def test_a_version_that_is_not_a_step_number_is_refused(version):
    routes, db, *_ = _routes()
    response = _post(routes, {"version": version})
    assert response[0] == 400
    assert _payload(response)["code"] == "SETTLEMENT_VERSION_INVALID"
    assert db.writes() == []


def test_a_digit_string_is_a_version_because_json_clients_send_both():
    routes, db, *_ = _routes()
    assert _post(routes, {"version": "5"})[0] == 200
    assert db.insert()[1][0] == 5


def test_padding_around_a_valid_kind_does_not_change_the_verdict():
    routes, db, *_ = _routes()
    assert _post(routes, {"version": 5, "kind": "  revision  "})[0] == 200
    assert db.insert()[1][1] == "revision"


def test_a_body_that_is_not_json_is_refused_not_crashed():
    routes, db, *_ = _routes()
    response = _post(routes, b"\xffnot json")
    assert response[0] == 400
    assert _payload(response)["code"] == "REQUEST_BODY_INVALID"
    assert db.writes() == []


def test_a_step_the_registry_does_not_have_is_404():
    routes, db, *_ = _routes()
    response = _post(routes, {"version": 999})
    payload = _payload(response)
    assert response[0] == 404
    assert payload["code"] == "DRIFT_NOT_SETTLEABLE"
    assert payload["details"]["reason"] == "step-unknown"
    assert payload["details"]["version"] == 999
    assert db.writes() == []


def test_a_step_the_database_never_recorded_is_409_row_unrecorded():
    routes, db, *_ = _routes()
    step3 = next(step for step in _REGISTRY if step.version == 3)
    response = _post(routes, {"version": 3})
    payload = _payload(response)
    assert response[0] == 409
    assert payload["details"]["reason"] == "row-unrecorded"
    assert step3.revision == 1
    assert db.writes() == []


def test_a_renamed_step_cannot_be_settled():
    routes, db, *_ = _routes(ledger={5: ("project-lifecycle-renamed", _STEP5.checksum, 1)})
    response = _post(routes, {"version": 5})
    assert response[0] == 409
    assert _payload(response)["details"]["reason"] == "step-renamed"
    assert db.writes() == []


def test_a_step_whose_body_moved_cannot_be_settled():
    routes, db, *_ = _routes(ledger={5: (_STEP5.name, "f" * 64, 1)})
    response = _post(routes, {"version": 5})
    assert response[0] == 409
    assert _payload(response)["details"]["reason"] == "identity-changed"
    assert db.writes() == []


def test_a_record_at_a_later_revision_than_the_code_cannot_be_settled():
    routes, db, *_ = _routes(ledger={5: (_STEP5.name, _step_checksum_at(_STEP5, 2), 2)})
    response = _post(routes, {"version": 5})
    assert response[0] == 409
    assert _payload(response)["details"]["reason"] == "revision-not-older"
    assert db.writes() == []


def test_a_settled_finding_can_be_re_settled_by_the_next_operator():
    routes, db, *_ = _routes(
        settlements=[(5, "revision", 1, 2, _STEP5.checksum, "previous@cubi.example", None)]
    )
    assert _post(routes, {"version": 5, "note": "re-examined"})[0] == 200
    statement, params = db.insert()
    assert params[5] == OWNER
    assert "DO UPDATE" in statement and "settled_by=EXCLUDED.settled_by" in statement


def test_a_session_id_the_actor_gate_refuses_is_403_not_a_silent_rewrite():
    routes, db, _, audit = _routes(session=_Session(user_id="hasan the third"))
    response = _post(routes, {"version": 5})
    assert response[0] == 403
    assert _payload(response)["code"] == "SETTLEMENT_ACTOR_INVALID"
    assert db.writes() == []
    assert [event["action"] for event in audit.events] == ["drift.settlement.denied"]


def test_a_build_without_the_register_reports_a_named_refusal_and_no_secrets():
    for raise_on in ("ledger", "insert"):
        routes, db, *_ = _routes(raise_on=raise_on)
        response = _post(routes, {"version": 5})
        payload = _payload(response)
        assert response[0] == 503, raise_on
        assert payload["code"] == "SETTLEMENT_STORE_UNAVAILABLE"
        assert payload["retryable"] is True
        assert payload["available_actions"] == ["retry"]
        assert b"does not exist" not in response[2]
        assert b"relation" not in response[2]
        assert db.insert() is None or raise_on == "insert"


def test_an_auditor_reading_the_register_gets_rows_and_the_readable_flag():
    settled = [(5, "revision", 1, 2, _STEP5.checksum, OWNER, "2026-12-19 00:15:00+00")]
    routes, db, *_ = _routes(settlements=settled)
    response = _get(routes)
    payload = _payload(response)
    assert response[0] == 200
    assert payload["register_readable"] is True
    assert payload["tenant_id"] == "t-1"
    assert payload["settlements"] == [
        {
            "version": 5,
            "kind": "revision",
            "recorded_revision": 1,
            "registry_revision": 2,
            "registry_checksum": _STEP5.checksum[:12],
            "settled_by": OWNER,
            "settled_at": "2026-12-19T00:15:00Z",
        }
    ]
    assert db.writes() == []


def test_an_empty_register_says_so_rather_than_looking_unreadable():
    routes, *_ = _routes()
    response = _get(routes)
    assert _payload(response) == {
        "contract_version": "cubi-drift-settlement.v1",
        "tenant_id": "t-1",
        "settlements": [],
        "register_readable": True,
    }


def test_a_missing_register_is_reported_as_unreadable_on_the_read():
    routes, *_ = _routes(raise_on="register")
    response = _get(routes)
    payload = _payload(response)
    assert response[0] == 200
    assert payload["register_readable"] is False
    assert payload["settlements"] == []
    assert b"does not exist" not in response[2]


def test_the_read_needs_the_same_identity_as_the_write():
    routes, *_ = _routes(session=_Session(roles=("viewer",)))
    response = _get(routes)
    assert response[0] == 403
    assert _payload(response)["code"] == "AUTHORIZATION_DENIED"


@pytest.mark.parametrize("verb", ["PUT", "PATCH", "DELETE", "HEAD"])
def test_only_two_verbs_answer(verb):
    routes, db, *_ = _routes()
    response = routes.handle(verb, SETTLEMENT_PATH, cookies={"cp_session": "s"}, body=b"{}")
    assert response[0] == 405
    assert _payload(response)["code"] == "METHOD_NOT_ALLOWED"
    assert db.writes() == []


def test_an_audit_failure_does_not_change_the_answer():
    routes, db, _, _ = _routes(recorder=_Recorder(raises=True))
    response = _post(routes, {"version": 5})
    assert response[0] == 200
    assert _payload(response)["settlement"]["settled_by"] == OWNER
    assert db.insert() is not None


def test_the_status_map_agrees_with_the_writer_vocabulary():
    # If migrations.py gains another DRIFT_NOT_SETTLEABLE reason, this is where the mapping is noticed: an
    # unmapped reason answers 409 rather than falling through to a status that hides it.
    assert mod._status_for(MigrationError("DRIFT_KIND_NOT_SETTLEABLE", detail="body")) == 400
    assert mod._status_for(MigrationError("SETTLEMENT_ACTOR_INVALID")) == 403
    assert mod._status_for(MigrationError("DRIFT_NOT_SETTLEABLE", detail="step-unknown")) == 404
    for reason in ("row-unrecorded", "step-renamed", "revision-not-older", "identity-changed", "brand-new"):
        assert mod._status_for(MigrationError("DRIFT_NOT_SETTLEABLE", detail=reason)) == 409
    assert mod._message_key(MigrationError("DRIFT_NOT_SETTLEABLE", detail="identity-changed")) == (
        "error.drift_settlement.identity_changed"
    )
    assert mod._message_key(MigrationError("DRIFT_KIND_NOT_SETTLEABLE", detail="body")) == (
        "error.drift_settlement.kind_not_settleable"
    )
    assert mod._message_key(MigrationError("SETTLEMENT_ACTOR_INVALID")) == (
        "error.drift_settlement.actor_invalid"
    )


def test_the_route_calls_the_writer_it_claims_to_call():
    # A mutation control: point the route at a stub that accepts anything and the settleable-case assertions
    # above must go red. This proves the tests exercise record_drift_settlement rather than their own fake.
    seen = {}

    def _any_connection(connection, **kw):
        seen.update(kw)
        return {"version": kw["version"], "kind": kw["kind"], "recorded_revision": 0,
                "registry_revision": 0, "registry_checksum": "0" * 12, "settled_by": kw["settled_by"]}

    original = mod.record_drift_settlement
    mod.record_drift_settlement = _any_connection
    try:
        routes, db, *_ = _routes()
        response = _post(routes, {"version": 5, "kind": "checksum"})
        assert response[0] == 200 and seen["kind"] == "checksum"
        assert db.insert() is None
    finally:
        mod.record_drift_settlement = original
    routes, db, *_ = _routes()
    assert _post(routes, {"version": 5, "kind": "checksum"})[0] == 400
    assert db.insert() is None
