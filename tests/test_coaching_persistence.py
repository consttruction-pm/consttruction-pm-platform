"""The coaching-session journal: one append-only version per step of a learner's progress.

The Roadmap permits exactly one kind of state for ``start_training_session`` -- "session progress
may be persisted separately" while the reference projects stay read-only
(docs/ai-workbench/AI_ASSISTANT_V1_CAPABILITY_ROADMAP.md:44). So the properties worth testing are
the ones that claim depends on:

* a retried tool call is a replay, not a second "lesson completed" entry, and the same key cannot
  quietly become a different entry either;
* two surfaces writing one session cannot lose an entry: a writer that believes the session is at
  an older version is refused rather than merged;
* the plan is frozen at version 1, so a lesson completed later has to be a lesson that was planned;
* nothing rewrites or erases a stored version, and nothing commits without the caller;
* a record that cannot be trusted is refused before it reaches the relation, not after.
"""

from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.coaching_playbook import DEFAULT_PLAYBOOK, PLAYBOOK_VERSION
from construction_pm.coaching_persistence import (
    CARRIED_READINESS,
    DEFAULT_LIST_LIMIT,
    ENTRY_KINDS,
    LIST_LIMIT_MAX,
    MAX_HISTORY_ENTRIES,
    MAX_PLAN_LESSONS,
    SESSION_CONTRACT,
    SESSION_STATUSES,
    CoachingSessionError,
    CoachingSessionRecord,
    PostgresCoachingSessionStore,
    SQLiteCoachingSessionStore,
    session_readiness_digest,
)
from construction_pm.coaching_preflight import READINESS_STATUSES

TENANT = "T-1"
ACTOR = "U-1"
SESSION = "S-1"
PROJECT = "CUBI-REF-001"
BASE_TIME = datetime(2026, 12, 16, 9, 30, tzinfo=timezone.utc)
PLAN = DEFAULT_PLAYBOOK.lesson_ids_for("foundation")
DIGEST = session_readiness_digest({"status": "READY", "project_code": PROJECT})


class _Result:
    def __init__(self, rows=()) -> None:
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    """Enough of a psycopg connection to read the statements a store would send."""

    def __init__(self, rows=None) -> None:
        self.calls: list[tuple[str, tuple]] = []
        self.rows = list(rows or ())

    def execute(self, sql: str, params=()):
        self.calls.append((sql, tuple(params)))
        return _Result(self.rows)

    def statements(self) -> str:
        return "\n".join(sql for sql, _ in self.calls)


@pytest.fixture
def store():
    connection = sqlite3.connect(":memory:")
    subject = SQLiteCoachingSessionStore(connection)
    yield subject
    connection.close()


def _record(
    version: int = 1,
    *,
    completed: tuple[str, ...] | None = None,
    status: str = "active",
    kind: str | None = None,
    key: str | None = None,
    actor: str = ACTOR,
    tenant: str = TENANT,
    session: str = SESSION,
    at: datetime = BASE_TIME,
    **overrides,
) -> CoachingSessionRecord:
    """One whole version of one session, as the tool layer would build it."""

    entry_kind = kind or ("started" if version == 1 else "lesson_completed")
    payload: dict[str, object] = {
        "session_id": session,
        "session_version": version,
        "tenant_id": tenant,
        "actor_user_id": actor,
        "project_code": PROJECT,
        "playbook_version": PLAYBOOK_VERSION,
        "skill_level": "foundation",
        "status": status,
        "readiness": "READY",
        "readiness_digest": DIGEST,
        "plan": PLAN,
        "completed": PLAN[: version - 1] if completed is None else completed,
        "entry": {
            "kind": entry_kind,
            "lesson_id": PLAN[version - 2] if version > 1 else None,
        },
        "idempotency_key": key or f"{session}-v{version}",
        "recorded_at": at,
    }
    payload.update(overrides)
    return CoachingSessionRecord(**payload)


# ------------------------------------------------------------------ the journal


def test_a_started_session_lands_as_version_one_with_its_scope(store):
    written = store.append(_record(1))

    assert written.session_version == 1
    current = store.get_current(tenant_id=TENANT, session_id=SESSION)
    assert current is not None
    assert (current.tenant_id, current.actor_user_id, current.project_code) == (
        TENANT,
        ACTOR,
        PROJECT,
    )
    assert current.plan == PLAN
    assert current.status == "active"
    assert current.readiness == "READY"
    assert current.readiness_digest == DIGEST
    assert current.contract_version == SESSION_CONTRACT
    # "Where did I get to" reads the newest version, so that is what the journal answers.
    assert store.current_version(tenant_id=TENANT, session_id=SESSION) == 1


def test_the_journal_reads_in_version_order_and_the_newest_wins(store):
    for version in (1, 2, 3):
        store.append(_record(version))

    history = store.history(tenant_id=TENANT, session_id=SESSION)
    assert [item.session_version for item in history] == [1, 2, 3]
    assert [item.entry["kind"] for item in history] == [
        "started",
        "lesson_completed",
        "lesson_completed",
    ]
    newest = store.get_current(tenant_id=TENANT, session_id=SESSION)
    assert newest.session_version == 3
    assert newest.completed == PLAN[:2]
    # The earlier versions are still there: the journal is the evidence, not a overwritten row.
    assert history[0].completed == ()


def test_a_completed_session_still_answers_with_every_lesson_it_reached(store):
    for version in (1, 2):
        store.append(_record(version))
    store.append(_record(3, status="completed", kind="status_changed"))

    current = store.get_current(tenant_id=TENANT, session_id=SESSION)
    assert current.status == "completed"
    assert current.completed == PLAN[:2]
    assert store.list_sessions(
        tenant_id=TENANT, actor_user_id=ACTOR, status="completed"
    )[0].session_version == 3
    assert store.list_sessions(tenant_id=TENANT, actor_user_id=ACTOR, status="active") == ()


def test_an_abandoned_session_stays_readable_rather_than_disappearing(store):
    store.append(_record(1))
    store.append(_record(2, status="stopped", kind="status_changed", completed=()))

    assert store.get_current(tenant_id=TENANT, session_id=SESSION).status == "stopped"
    sessions = store.list_sessions(tenant_id=TENANT, actor_user_id=ACTOR)
    assert [item.session_id for item in sessions] == [SESSION]
    assert sessions[0].session_version == 2


def test_a_note_is_an_entry_and_not_a_change_of_plan(store):
    store.append(_record(1))
    store.append(
        _record(
            2,
            kind="note",
            completed=(),
            entry={"kind": "note", "text": "Learner asked for more practice on calendars."},
        )
    )

    current = store.get_current(tenant_id=TENANT, session_id=SESSION)
    assert current.completed == ()
    assert current.entry["text"].startswith("Learner asked")
    # The plan stays frozen at version 1, so a note cannot silently re-scope the course.
    assert current.plan == store.history(tenant_id=TENANT, session_id=SESSION)[0].plan


def test_initialising_the_register_twice_is_what_a_restart_does(store):
    connection = store.connection
    store.append(_record(1))
    store.initialize()  # the DDL is idempotent, so re-composing the store cannot lose a row

    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    assert "ai_coaching_session_records" in tables
    assert store.get_current(tenant_id=TENANT, session_id=SESSION).session_version == 1


def test_the_register_carries_the_journal_columns_and_no_mutable_ones(store):
    store.append(_record(1))
    columns = {
        row[1]
        for row in store.connection.execute(
            "PRAGMA table_info(ai_coaching_session_records)"
        ).fetchall()
    }
    assert {
        "tenant_id",
        "session_id",
        "session_version",
        "actor_user_id",
        "project_code",
        "readiness",
        "readiness_digest",
        "idempotency_key",
        "request_digest",
        "recorded_at",
        "payload_json",
    } <= columns
    # A column that invites an in-place edit would contradict the append-only claim.
    assert not {"updated_at", "updated_by", "deleted_at", "row_version"} & columns


# ------------------------------------------------------------ replay / revision


def test_replaying_the_same_key_returns_the_stored_version(store):
    first = store.append(_record(1))
    retry = store.append(_record(1, at=BASE_TIME + timedelta(seconds=30)))

    assert retry.session_version == first.session_version
    assert retry.recorded_at == first.recorded_at, "a replay must not redate the entry"
    assert len(store.history(tenant_id=TENANT, session_id=SESSION)) == 1
    assert store.current_version(tenant_id=TENANT, session_id=SESSION) == 1


def test_the_same_key_with_different_content_is_a_conflict(store):
    store.append(_record(1))

    with pytest.raises(CoachingSessionError) as refused:
        store.append(_record(1, status="stopped", key="S-1-v1"))
    assert refused.value.code == "AI_COACHING_SESSION_REQUEST_CONFLICT"
    # The refusal is not a partial write: the session is still exactly what it was.
    assert store.get_current(tenant_id=TENANT, session_id=SESSION).status == "active"


def test_a_stale_writer_is_refused_rather_than_merged(store):
    store.append(_record(1))
    store.append(_record(2, key="client-a-v2"))

    # A second surface that still believes the session is at version 1 tries the same version.
    with pytest.raises(CoachingSessionError) as refused:
        store.append(_record(2, key="client-b-v2"))
    assert refused.value.code == "AI_COACHING_SESSION_STALE_REVISION"
    assert [
        item.idempotency_key for item in store.history(tenant_id=TENANT, session_id=SESSION)
    ] == ["S-1-v1", "client-a-v2"]
    # The writer recovers by reading the current version and appending the next one.
    assert store.append(_record(3, key="client-b-v3")).session_version == 3


def test_an_out_of_order_version_is_stale_too(store):
    for version in (1, 2, 3):
        store.append(_record(version))

    with pytest.raises(CoachingSessionError) as refused:
        store.append(_record(5, key="S-1-v5"))
    assert refused.value.code == "AI_COACHING_SESSION_STALE_REVISION"


@pytest.mark.parametrize(
    ("version", "expected", "code"),
    [
        (1, 0, None),
        (2, 1, None),
        (2, 0, "AI_COACHING_SESSION_EXPECTED_VERSION_MISMATCH"),
        (2, 5, "AI_COACHING_SESSION_EXPECTED_VERSION_MISMATCH"),
    ],
)
def test_expected_version_says_what_the_writer_believed(store, version, expected, code):
    if version > 1:
        store.append(_record(1))

    if code is None:
        assert store.append(_record(version), expected_version=expected).session_version == version
    else:
        with pytest.raises(CoachingSessionError) as refused:
            store.append(_record(version, key=f"claim-{expected}"), expected_version=expected)
        assert refused.value.code == code


# ------------------------------------------------------- the frozen plan


def test_a_second_start_of_one_session_is_refused(store):
    store.append(_record(1))

    with pytest.raises(CoachingSessionError) as refused:
        store.append(_record(2, kind="started", key="S-1-restart"))
    assert refused.value.code == "AI_COACHING_SESSION_ALREADY_STARTED"


def test_a_completed_lesson_must_have_been_in_the_frozen_plan(store):
    store.append(_record(1))

    outside = DEFAULT_PLAYBOOK.lesson_ids_for("advanced", cumulative=False)[0]
    assert outside not in PLAN, "the tiers stopped being distinct; this control proves nothing"
    with pytest.raises(CoachingSessionError) as refused:
        store.append(_record(2, completed=(outside,), key="S-1-teleport"))
    assert refused.value.code == "AI_COACHING_SESSION_COMPLETED_OUTSIDE_PLAN"
    assert refused.value.args[0] == f"Completed lesson(s) not in the frozen plan: {outside}."
    assert store.current_version(tenant_id=TENANT, session_id=SESSION) == 1


# ----------------------------------------------------------- reading back


def test_an_unknown_session_reads_as_none_not_an_empty_record(store):
    store.append(_record(1))

    assert store.get_current(tenant_id=TENANT, session_id="nope") is None
    assert store.history(tenant_id=TENANT, session_id="nope") == ()
    assert store.current_version(tenant_id=TENANT, session_id="nope") == 0


def test_two_actors_and_two_tenants_keep_their_own_sessions(store):
    store.append(_record(1))
    store.append(_record(1, session="S-2", actor="U-2", tenant="T-2", key="S-2-v1"))

    assert store.get_current(tenant_id=TENANT, session_id="S-2") is None
    assert store.get_current(tenant_id="T-2", session_id=SESSION) is None
    # An actor-scoped read of another learner's session is empty, not a permission error leaking a
    # session id: the caller cannot tell "not yours" from "not there".
    assert store.get_current(tenant_id=TENANT, session_id=SESSION, actor_user_id="U-9") is None
    assert store.history(tenant_id=TENANT, session_id=SESSION, actor_user_id="U-9") == ()
    assert [
        item.session_id for item in store.list_sessions(tenant_id=TENANT, actor_user_id=ACTOR)
    ] == [SESSION]
    assert [
        item.session_id for item in store.list_sessions(tenant_id="T-2", actor_user_id="U-2")
    ] == ["S-2"]


def test_list_sessions_returns_the_newest_version_of_each_session(store):
    store.append(_record(1))
    store.append(_record(2))
    store.append(_record(1, session="S-2", key="S-2-v1"))
    store.append(_record(1, session="S-3", key="S-3-v1", project_code="CUBI-REF-003"))

    sessions = store.list_sessions(tenant_id=TENANT, actor_user_id=ACTOR)
    assert sorted((item.session_id, item.session_version) for item in sessions) == [
        ("S-1", 2),
        ("S-2", 1),
        ("S-3", 1),
    ]
    # The filter the resume window asks for, answered by the stored columns rather than the payload.
    assert sorted(item.session_id for item in store.list_sessions(
        tenant_id=TENANT, actor_user_id=ACTOR, project_code=PROJECT
    )) == ["S-1", "S-2"]
    assert sorted(item.session_id for item in store.list_sessions(
        tenant_id=TENANT, actor_user_id=ACTOR, status="active"
    )) == ["S-1", "S-2", "S-3"]


def test_a_page_size_that_cannot_be_a_page_is_refused_before_the_query(store):
    store.append(_record(1))

    for limit in (0, -1, LIST_LIMIT_MAX + 1, MAX_HISTORY_ENTRIES, True, "10", None):
        with pytest.raises(CoachingSessionError) as refused:
            store.list_sessions(tenant_id=TENANT, actor_user_id=ACTOR, limit=limit)
        assert refused.value.code == "AI_COACHING_SESSION_LIMIT_INVALID", limit
    assert len(store.list_sessions(tenant_id=TENANT, actor_user_id=ACTOR, limit=1)) == 1
    assert DEFAULT_LIST_LIMIT < LIST_LIMIT_MAX


def test_an_unknown_status_filter_is_refused_rather_than_answering_empty(store):
    store.append(_record(1))

    with pytest.raises(CoachingSessionError) as refused:
        store.list_sessions(tenant_id=TENANT, actor_user_id=ACTOR, status="paused")
    assert refused.value.code == "AI_COACHING_SESSION_STATUS_UNSUPPORTED"


@pytest.mark.parametrize(
    "call",
    [
        lambda store: store.get_current(tenant_id="", session_id=SESSION),
        lambda store: store.get_current(tenant_id=TENANT, session_id=""),
        lambda store: store.history(tenant_id="", session_id=SESSION),
        lambda store: store.current_version(tenant_id=TENANT, session_id=""),
        lambda store: store.list_sessions(tenant_id="", actor_user_id=ACTOR),
        lambda store: store.list_sessions(tenant_id=TENANT, actor_user_id=""),
    ],
)
def test_no_read_happens_without_a_tenant_and_session(store, call):
    with pytest.raises(CoachingSessionError) as refused:
        call(store)
    assert refused.value.code == "AI_COACHING_SESSION_SCOPE_REQUIRED"


# --------------------------------------------------------- immutability


def test_the_register_offers_no_way_to_rewrite_or_erase_a_session(store):
    store.append(_record(1))
    for forbidden in ("update", "upsert", "delete", "remove", "truncate", "save", "clear"):
        assert not hasattr(store, forbidden), forbidden
        assert not hasattr(SQLiteCoachingSessionStore, forbidden), forbidden


def test_the_store_never_commits_a_write_the_caller_did_not_finish(store):
    connection = store.connection
    store.append(_record(1))
    # The store issues no COMMIT, so an aborted unit of work leaves nothing behind. SQLite commits
    # DDL outside the transaction, which is why the relation itself survives here.
    connection.rollback()

    assert store.get_current(tenant_id=TENANT, session_id=SESSION) is None
    assert store.current_version(tenant_id=TENANT, session_id=SESSION) == 0


# ------------------------------------------------------------- validation


@pytest.mark.parametrize(
    ("overrides", "code"),
    [
        ({"session_id": " "}, "AI_COACHING_SESSION_SESSION_ID_REQUIRED"),
        ({"tenant_id": ""}, "AI_COACHING_SESSION_TENANT_ID_REQUIRED"),
        ({"actor_user_id": None}, "AI_COACHING_SESSION_ACTOR_USER_ID_REQUIRED"),
        ({"project_code": ""}, "AI_COACHING_SESSION_PROJECT_CODE_REQUIRED"),
        ({"playbook_version": ""}, "AI_COACHING_SESSION_PLAYBOOK_VERSION_REQUIRED"),
        ({"skill_level": ""}, "AI_COACHING_SESSION_SKILL_LEVEL_REQUIRED"),
        ({"idempotency_key": ""}, "AI_COACHING_SESSION_IDEMPOTENCY_KEY_REQUIRED"),
        ({"session_version": 0}, "AI_COACHING_SESSION_VERSION_INVALID"),
        ({"session_version": True}, "AI_COACHING_SESSION_VERSION_INVALID"),
        ({"session_version": "1"}, "AI_COACHING_SESSION_VERSION_INVALID"),
        ({"session_version": MAX_HISTORY_ENTRIES + 1}, "AI_COACHING_SESSION_HISTORY_LIMIT"),
        ({"contract_version": "cubi-coaching-session.v2"}, "AI_COACHING_SESSION_CONTRACT_UNSUPPORTED"),
        ({"status": "paused"}, "AI_COACHING_SESSION_STATUS_UNSUPPORTED"),
        ({"readiness": "PARTIAL"}, "AI_COACHING_SESSION_READINESS_UNSUPPORTED"),
        ({"readiness_digest": "abc"}, "AI_COACHING_SESSION_READINESS_DIGEST_REQUIRED"),
        ({"readiness_digest": ""}, "AI_COACHING_SESSION_READINESS_DIGEST_REQUIRED"),
        ({"plan": ()}, "AI_COACHING_SESSION_PLAN_REQUIRED"),
        ({"plan": ("a", "a")}, "AI_COACHING_SESSION_PLAN_DUPLICATED"),
        ({"plan": tuple(f"lesson-{index}" for index in range(MAX_PLAN_LESSONS + 1))},
         "AI_COACHING_SESSION_PLAN_TOO_LARGE"),
        ({"completed": ["not-a-tuple"]}, "AI_COACHING_SESSION_COMPLETED_INVALID"),
        ({"entry": {}}, "AI_COACHING_SESSION_ENTRY_REQUIRED"),
        ({"entry": {"kind": "lesson_skipped"}}, "AI_COACHING_SESSION_ENTRY_KIND_UNSUPPORTED"),
        ({"recorded_at": "2026-12-16"}, "AI_COACHING_SESSION_RECORDED_AT_INVALID"),
        ({"version_1_note": True}, "AI_COACHING_SESSION_FIRST_ENTRY_NOT_START"),
    ],
)
def test_a_record_that_cannot_be_trusted_never_reaches_the_register(store, overrides, code):
    record = _record(1)
    if overrides.pop("version_1_note", False):
        record = replace(record, entry={"kind": "note"})
    record = replace(record, **overrides)
    with pytest.raises(CoachingSessionError) as refused:
        store.append(record)
    assert refused.value.code == code
    assert store.current_version(tenant_id=TENANT, session_id=SESSION) == 0


def test_only_a_session_record_can_be_appended(store):
    with pytest.raises(CoachingSessionError) as refused:
        store.append({"session_id": SESSION})
    assert refused.value.code == "AI_COACHING_SESSION_RECORD_REQUIRED"


def test_the_status_and_readiness_vocabularies_are_the_ones_the_tools_write():
    assert SESSION_STATUSES == ("active", "completed", "stopped")
    assert set(ENTRY_KINDS) == {"started", "lesson_completed", "status_changed", "note"}
    # The session carries the pre-flight's answer verbatim; a drifted vocabulary would let a
    # journal claim a readiness the service never reported.
    assert tuple(READINESS_STATUSES) == CARRIED_READINESS


# ------------------------------------------------------- readiness digest


def test_the_readiness_digest_identifies_the_report_it_came_from():
    first = session_readiness_digest({"status": "READY", "findings": [{"a": 1}]})
    same_order = session_readiness_digest({"findings": [{"a": 1}], "status": "READY"})
    different = session_readiness_digest({"status": "BLOCKED", "findings": [{"a": 1}]})

    assert len(first) == 64
    assert first == same_order, "key order is not content"
    assert first != different
    assert len(DIGEST) == 64


@pytest.mark.parametrize("payload", [{}, None, "READY", [], 0])
def test_a_session_cannot_be_started_without_a_readiness_report(payload):
    with pytest.raises(CoachingSessionError) as refused:
        session_readiness_digest(payload)
    assert refused.value.code == "AI_COACHING_SESSION_READINESS_REPORT_REQUIRED"


# ----------------------------------------------------------- the dialects


def test_the_postgres_store_does_not_create_its_own_relation():
    connection = _RecordingConnection()

    PostgresCoachingSessionStore(connection)

    # A deployed schema arrives through migrations step 54; DDL at composition time would make
    # the health check unable to tell a migrated database from an un-migrated one.
    assert connection.calls == []


def test_the_postgres_store_sends_portable_ddl_and_binds():
    connection = _RecordingConnection()
    subject = PostgresCoachingSessionStore(connection)

    subject.initialize()
    with pytest.raises(CoachingSessionError):
        # The fake answers every read with no row, which is the append-not-persisted case below.
        subject.append(_record(1))

    sql = connection.statements()
    assert "CREATE TABLE IF NOT EXISTS ai_coaching_session_records" in sql
    assert "CREATE UNIQUE INDEX IF NOT EXISTS ix_ai_coaching_session_idempotency" in sql
    assert "ON CONFLICT (tenant_id, session_id, session_version) DO NOTHING" in sql
    assert "?" not in sql, "psycopg binds %s, not ?"
    assert "PRAGMA" not in sql.upper()
    assert "EXECUTESCRIPT" not in sql.upper()


def test_an_append_the_database_did_not_keep_is_reported():
    # The read-back after INSERT is the difference between "the driver accepted the statement" and
    # "this version exists for the next reader", so a store that silently returned the record
    # would be lying about a write that never landed.
    connection = _RecordingConnection(rows=None)
    subject = PostgresCoachingSessionStore(connection)
    subject.initialize()

    with pytest.raises(CoachingSessionError) as refused:
        subject.append(_record(1))
    assert refused.value.code == "AI_COACHING_SESSION_APPEND_NOT_PERSISTED"
    assert any("INSERT INTO ai_coaching_session_records" in sql for sql, _ in connection.calls)


def test_a_stored_payload_that_is_not_a_session_is_refused(store):
    store.connection.execute(
        "INSERT INTO ai_coaching_session_records (tenant_id, session_id, session_version,"
        " actor_user_id, project_code, playbook_version, skill_level, status, readiness,"
        " readiness_digest, idempotency_key, request_digest, recorded_at, payload_json)"
        " VALUES ('T-1','S-9',1,'U-1','CUBI-REF-001','p','foundation','active','READY','d','k','r',"
        " '2026-12-16T09:30:00+00:00','not json')"
    )

    with pytest.raises(CoachingSessionError) as refused:
        store.get_current(tenant_id=TENANT, session_id="S-9")
    assert refused.value.code == "INVALID_STORED_AI_COACHING_SESSION"
