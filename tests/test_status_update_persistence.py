"""PCT-001: the register that keeps a status update alive after its request (persistence).

Three relations, because Ch.11 and Ch.14 print three kinds of durable fact: the submitted card,
the per-reviewer history the Reviewers card reads, and the Discussion thread that is "saved with
the status update" (G57535-02 "Page 170 of 187"). The tests below pin the three registers to one
another — the in-memory register the preview uses, the SQLite register the same preview can put on
disk, and the Postgres register migration step 66 creates — so a card cannot survive one reload and
die in the next deployment.

Nothing here is a schema snapshot for its own sake. Each assertion answers a question the window
would otherwise get wrong after a restart: does the change set come back with its override and
rejection reason intact, does a twice-clicked Hold produce one review row, and can tenant B read
tenant A's queue.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.status_update import (
    STATUS_UPDATE_CONTRACT_VERSION,
    DiscussionEntry,
    StatusFieldChange,
    StatusReview,
    StatusUpdate,
)
from construction_pm.status_update_persistence import (
    DISCUSSION_COLUMNS,
    RECORD_COLUMNS,
    REVIEW_COLUMNS,
    STATUS_UPDATE_TABLES,
    InMemoryStatusUpdateRegister,
    PostgresStatusUpdateRegister,
    SQLiteStatusUpdateRegister,
    StatusUpdatePersistenceError,
)
from construction_pm.deployment.migrations import PRODUCTION_STEPS, _harden_tables

SCOPE = BackendScope("T1", "P1", 3)
OTHER_PROJECT = BackendScope("T1", "P2", 3)
OTHER_TENANT = BackendScope("T2", "P1", 3)

_CLOCK = iter(
    datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc) + timedelta(hours=step) for step in range(64)
)


def _stamp() -> str:
    return next(_CLOCK).isoformat()


def card(scope: BackendScope = SCOPE, update_id: str = "TDSU-A-1", **overrides) -> StatusUpdate:
    """A fully-populated card: every column the register stores carries a non-default value."""

    options = dict(
        scope=scope,
        update_id=update_id,
        activity_id="A-1",
        activity_name="Pour footing",
        wbs_id="WBS-1.2",
        resource_id="R-1",
        submitted_user="team-1",
        submitted_at=_stamp(),
        state="pending",
        changes=(
            StatusFieldChange(
                field="percent_complete",
                old="10.0",
                new="55",
                override="60",
                rejection_reason="",
            ),
            StatusFieldChange(
                field="actual_start",
                old=None,
                new="2026-12-05",
                override=None,
                rejection_reason="date not verified",
            ),
        ),
        reviewer_ids=("rev-1", "rev-2"),
        required_reviewer_ids=("rev-1",),
        approval_rule="all",
        hold_reason="waiting on survey",
        rejection_comments="",
        notify_submitter=True,
        held_at="",
        rejected_at="",
        applied_at="",
        overridden_at=_stamp(),
        applied_revision=None,
    )
    options.update(overrides)
    return StatusUpdate(**options)


def review(update_id: str = "TDSU-A-1", reviewer: str = "rev-1", action: str = "hold", **kw) -> StatusReview:
    options = dict(
        scope=SCOPE,
        update_id=update_id,
        reviewer_id=reviewer,
        action=action,
        acted_at=_stamp(),
        detail={"reason": "waiting on survey"},
    )
    options.update(kw)
    return StatusReview(**options)


def thread(update_id: str = "TDSU-A-1", entry_id: str = "D-1", author: str = "rev-1") -> DiscussionEntry:
    return DiscussionEntry(
        scope=SCOPE,
        update_id=update_id,
        entry_id=entry_id,
        author=author,
        body="please confirm the date",
        posted_at=_stamp(),
    )


@pytest.fixture()
def sqlite_register():
    connection = sqlite3.connect(":memory:")
    yield SQLiteStatusUpdateRegister(connection)
    connection.close()


# ------------------------------------------------------------------ the two definitions agree


def test_the_columns_the_codecs_read_are_the_columns_the_ddl_declares():
    """One list of names, used by both dialects and by the row reader.

    The reader indexes rows by position, so a column added to ``RECORD_COLUMNS`` without its DDL
    line (or the reverse) has to fail here rather than shift every later field by one.
    """

    from construction_pm import status_update_persistence as store

    for table, columns, ddl in (
        ("status_update_record", RECORD_COLUMNS, store._RECORD_DDL),
        ("status_update_review", REVIEW_COLUMNS, store._REVIEW_DDL),
        ("status_update_discussion", DISCUSSION_COLUMNS, store._DISCUSSION_DDL),
    ):
        declared = re.findall(r"^\s{4}([a-z_]+)\s", ddl, re.M)
        assert declared == list(columns), table
        assert f"CREATE TABLE IF NOT EXISTS {table} (" in ddl
    assert STATUS_UPDATE_TABLES == (
        "status_update_record",
        "status_update_review",
        "status_update_discussion",
    )


def test_the_selects_ask_for_no_more_than_the_tables_hold():
    from construction_pm import status_update_persistence as store

    for select, columns in (
        (store._RECORD_SELECT, RECORD_COLUMNS),
        (store._REVIEW_SELECT, REVIEW_COLUMNS),
        (store._DISCUSSION_SELECT, DISCUSSION_COLUMNS),
    ):
        assert select.startswith("SELECT " + ", ".join(columns) + " FROM ")


# ------------------------------------------------------------------ the SQLite register


def test_sqlite_round_trips_the_whole_card(sqlite_register):
    """The reviewer's Overrides and per-field Rejection Reason survive the reload."""

    original = card()
    sqlite_register.save_update(original)
    loaded = sqlite_register.get_update("T1", "P1", "TDSU-A-1")
    assert loaded is not None
    assert loaded.as_row() == original.as_row()
    assert loaded.notify_submitter is True
    assert loaded.hold_reason == "waiting on survey"
    assert [(c.field, c.override, c.rejection_reason) for c in loaded.changes] == [
        ("percent_complete", "60", ""),
        ("actual_start", None, "date not verified"),
    ]
    assert loaded.scope == BackendScope("T1", "P1", 0)


def test_sqlite_lists_a_project_s_cards_in_submission_order(sqlite_register):
    late = card(update_id="TDSU-A-2")
    early = card(update_id="TDSU-A-0", submitted_at="2020-01-01T00:00:00+00:00")
    sqlite_register.save_update(late)
    sqlite_register.save_update(early)
    assert [row.update_id for row in sqlite_register.updates("T1", "P1")] == [
        "TDSU-A-0",
        "TDSU-A-2",
    ]


def test_sqlite_saves_the_card_once_per_key(sqlite_register):
    """A retried submit replaces the row; it does not add a second card to the queue."""

    first = card(state="pending")
    sqlite_register.save_update(first)
    again = card(state="held", held_at=first.submitted_at)
    sqlite_register.save_update(again)
    rows = sqlite_register.connection.execute(
        "SELECT update_id, state FROM status_update_record"
    ).fetchall()
    assert rows == [("TDSU-A-1", "held")]
    assert len(sqlite_register.updates("T1", "P1")) == 1


def test_sqlite_keeps_reviews_and_the_thread(sqlite_register):
    sqlite_register.save_update(card())
    sqlite_register.save_review(review(action="hold"))
    sqlite_register.save_review(review(action="override"))
    sqlite_register.save_discussion(thread(entry_id="D-1", author="rev-1"))
    sqlite_register.save_discussion(thread(entry_id="D-2", author="team-1"))
    assert [row.action for row in sqlite_register.reviews("T1", "P1", "TDSU-A-1")] == [
        "hold",
        "override",
    ]
    assert sqlite_register.reviews("T1", "P1", "TDSU-A-1")[0].detail == {
        "reason": "waiting on survey"
    }
    assert [row.author for row in sqlite_register.discussions("T1", "P1", "TDSU-A-1")] == [
        "rev-1",
        "team-1",
    ]


def test_a_replayed_review_is_one_row_and_a_later_one_is_another(sqlite_register):
    """Twice-clicked Approve must not double-count on the Reviewers card, but two Holds a day
    apart are two facts."""

    sqlite_register.save_update(card())
    ident = review(action="approve")
    sqlite_register.save_review(ident)
    sqlite_register.save_review(ident)
    assert len(sqlite_register.reviews("T1", "P1", "TDSU-A-1")) == 1
    sqlite_register.save_review(review(action="approve", reviewer="rev-2"))
    assert len(sqlite_register.reviews("T1", "P1", "TDSU-A-1")) == 2


def test_a_replayed_discussion_post_edits_itself(sqlite_register):
    sqlite_register.save_update(card())
    sqlite_register.save_discussion(thread(entry_id="D-1"))
    edited = DiscussionEntry(
        scope=SCOPE,
        update_id="TDSU-A-1",
        entry_id="D-1",
        author="rev-1",
        body="please confirm the date, then the percent",
        posted_at=_stamp(),
    )
    sqlite_register.save_discussion(edited)
    rows = sqlite_register.discussions("T1", "P1", "TDSU-A-1")
    assert len(rows) == 1 and rows[0].body.endswith("the percent")


def test_scope_isolates_tenants_and_projects_in_sqlite(sqlite_register):
    sqlite_register.save_update(card())
    sqlite_register.save_update(card(scope=OTHER_PROJECT, update_id="TDSU-A-1"))
    sqlite_register.save_update(card(scope=OTHER_TENANT, update_id="TDSU-A-9"))
    assert [row.update_id for row in sqlite_register.updates("T1", "P2")] == ["TDSU-A-1"]
    assert [row.update_id for row in sqlite_register.updates("T2", "P1")] == ["TDSU-A-9"]
    assert sqlite_register.get_update("T2", "P1", "TDSU-A-1") is None
    assert sqlite_register.get_update("T1", "P1", "TDSU-A-9") is None


def test_a_corrupt_change_set_is_reported_not_invented(sqlite_register):
    sqlite_register.save_update(card())
    sqlite_register.connection.execute(
        "UPDATE status_update_record SET changes_json='not json' WHERE update_id='TDSU-A-1'"
    )
    with pytest.raises(StatusUpdatePersistenceError) as raised:
        sqlite_register.get_update("T1", "P1", "TDSU-A-1")
    assert raised.value.code == "INVALID_CHANGE_SET"
    sqlite_register.connection.execute(
        "UPDATE status_update_record SET changes_json='[]' WHERE update_id='TDSU-A-1'"
    )
    with pytest.raises(StatusUpdatePersistenceError) as empty:
        sqlite_register.get_update("T1", "P1", "TDSU-A-1")
    assert empty.value.code == "INVALID_CHANGE_SET"


def test_sqlite_survives_a_reconnect():
    """The register is rebuilt from the same file; the card must still be there."""

    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "register.sqlite"
        connection = sqlite3.connect(path)
        first = SQLiteStatusUpdateRegister(connection)
        first.save_update(card())
        first.save_review(review())
        first.save_discussion(thread())
        connection.commit()
        connection.close()

        reopened = sqlite3.connect(path)
        again = SQLiteStatusUpdateRegister(reopened)
        assert [row.update_id for row in again.updates("T1", "P1")] == ["TDSU-A-1"]
        assert [row.action for row in again.reviews("T1", "P1", "TDSU-A-1")] == ["hold"]
        assert [row.entry_id for row in again.discussions("T1", "P1", "TDSU-A-1")] == ["D-1"]
        # Windows will not delete the folder while a handle is open, so the register's own
        # connection is closed here rather than left to the garbage collector.
        reopened.close()


# ------------------------------------------------------------------ all three registers agree


def test_the_in_memory_register_holds_what_sqlite_holds():
    """Same row object into both registers: two codecs, one answer."""

    original = card()
    held = review()
    post = thread()
    memory = InMemoryStatusUpdateRegister()
    connection = sqlite3.connect(":memory:")
    disk = SQLiteStatusUpdateRegister(connection)
    for register in (memory, disk):
        register.save_update(original)
        register.save_review(held)
        register.save_discussion(post)
    assert [row.as_row() for row in memory.updates("T1", "P1")] == [
        row.as_row() for row in disk.updates("T1", "P1")
    ]
    assert [row.as_row() for row in memory.reviews("T1", "P1", "TDSU-A-1")] == [
        row.as_row() for row in disk.reviews("T1", "P1", "TDSU-A-1")
    ]
    assert [row.as_row() for row in memory.discussions("T1", "P1", "TDSU-A-1")] == [
        row.as_row() for row in disk.discussions("T1", "P1", "TDSU-A-1")
    ]
    assert memory.get_update("T1", "P1", "TDSU-A-1").as_row() == original.as_row()
    connection.close()


def test_the_in_memory_register_refuses_an_invalid_card():
    memory = InMemoryStatusUpdateRegister()
    with pytest.raises(Exception) as raised:
        memory.save_update(card(changes=()))
    assert "change" in str(raised.value).lower() or getattr(raised.value, "code", "") == (
        "EMPTY_PROGRESS_CHANGE"
    )


# ------------------------------------------------------------------ the Postgres register


class _Result:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None


class _Recording:
    """Stands in for the request-scoped connection: records, answers, never executes."""

    def __init__(self, answers=None):
        self.calls: list[tuple[str, tuple]] = []
        self.answers = answers or {}

    def execute(self, statement, params=()):
        self.calls.append((statement, tuple(params)))
        for needle, rows in self.answers.items():
            if needle in statement:
                return _Result(rows)
        return _Result()

    @property
    def statements(self):
        return [statement for statement, _ in self.calls]

    def text(self):
        return "\n".join(self.statements)


def test_the_postgres_register_issues_no_ddl_before_it_is_asked():
    """On the production runtime the connection is a request proxy: DDL in ``__init__`` would fail
    every route at composition time, so only :meth:`initialize` may create tables."""

    connection = _Recording()
    register = PostgresStatusUpdateRegister(connection)
    assert connection.calls == []
    register.initialize()
    created = [s for s in connection.statements if s.startswith("CREATE TABLE")]
    assert [s.split(" ")[5] for s in created] == list(STATUS_UPDATE_TABLES)
    assert "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))" in connection.statements
    assert connection.calls[0][1] == ("cubi-status-update-schema-v1",)


def test_the_postgres_and_sqlite_registers_create_the_same_relations():
    from construction_pm import status_update_persistence as store

    memory = _Recording()
    PostgresStatusUpdateRegister(memory).initialize()
    created = [s for s in memory.statements if s.startswith("CREATE TABLE")]
    assert created == [store._RECORD_DDL, store._REVIEW_DDL, store._DISCUSSION_DDL]


def test_the_postgres_register_writes_with_percent_placeholders_and_one_conflict_key():
    connection = _Recording()
    register = PostgresStatusUpdateRegister(connection)
    register.save_update(card())
    statement, params = connection.calls[-1]
    assert statement.startswith("INSERT INTO status_update_record")
    assert "ON CONFLICT(tenant_id, project_id, update_id) DO UPDATE SET" in statement
    assert statement.count("%s") == len(RECORD_COLUMNS)
    assert "?" not in statement
    assert params[0] == "T1" and params[1] == "P1" and params[2] == "TDSU-A-1"
    assert json.loads(params[13])[0]["field"] == "percent_complete"
    assert params[16] == "true"


def test_the_postgres_registers_key_the_review_and_the_thread_on_their_own_columns():
    connection = _Recording()
    register = PostgresStatusUpdateRegister(connection)
    register.save_review(review())
    review_statement = connection.calls[-1][0]
    assert "ON CONFLICT(tenant_id, project_id, review_id) DO UPDATE SET detail_json=excluded.detail_json" in review_statement
    register.save_discussion(thread())
    thread_statement = connection.calls[-1][0]
    assert "ON CONFLICT(tenant_id, project_id, update_id, entry_id) DO UPDATE SET" in thread_statement
    assert connection.calls[-1][1][0] == "T1"


def test_the_review_id_is_a_digest_so_a_replay_collides():
    connection = _Recording()
    register = PostgresStatusUpdateRegister(connection)
    first = review(action="approve")
    register.save_review(first)
    register.save_review(first)
    register.save_review(review(action="approve", reviewer="rev-2"))
    ids = [params[2] for _, params in connection.calls]
    assert ids[0] == ids[1] != ids[2]
    assert ids[0].startswith("SUR-") and len(ids[0]) == 24


def test_the_postgres_register_reads_through_the_same_selects():
    stored = card()
    connection = _Recording(answers={"SELECT " + ", ".join(RECORD_COLUMNS): [_row_for(stored)]})
    register = PostgresStatusUpdateRegister(connection)
    loaded = register.get_update("T1", "P1", "TDSU-A-1")
    assert loaded is not None
    assert loaded.update_id == "TDSU-A-1" and loaded.approval_rule == "all"
    assert connection.calls[-1][0].endswith("tenant_id=%s AND project_id=%s AND update_id=%s")


def test_a_bad_json_list_column_is_reported_as_a_persistence_failure():
    row = list(_row_for(card()))
    row[11] = "{"
    connection = _Recording(answers={"FROM status_update_record": [row]})
    with pytest.raises(StatusUpdatePersistenceError) as raised:
        PostgresStatusUpdateRegister(connection).updates("T1", "P1")
    assert raised.value.code == "INVALID_JSON_LIST"


def _row_for(update: StatusUpdate) -> tuple:
    """The tuple a real driver would hand back, built through the module's own codec."""

    from construction_pm import status_update_persistence as store

    return store._record_values(update)


# ------------------------------------------------------------------ migration step 66


def test_step_66_is_the_status_update_register_behind_the_job_service_head():
    matches = [entry for entry in PRODUCTION_STEPS if entry.name == "status-update-register"]
    assert len(matches) == 1
    step = matches[0]
    assert step.version == 66
    assert step.revision == 1
    assert PRODUCTION_STEPS[-1].version == 85
    assert PRODUCTION_STEPS[-1].name == "resource-assignment-progress-columns"
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert len({entry.name for entry in PRODUCTION_STEPS}) == len(PRODUCTION_STEPS)


def test_the_step_creates_the_three_relations_and_locks_them_to_the_client_roles():
    from construction_pm.deployment.migrations import _initialize_status_update_register

    connection = _Recording(
        answers={"SELECT rolname FROM pg_roles": [("anon",), ("authenticated",)]}
    )
    _initialize_status_update_register(connection)
    text = connection.text()
    for table in STATUS_UPDATE_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table} (" in text
    assert "REVOKE ALL PRIVILEGES ON TABLE status_update_record, status_update_review, status_update_discussion FROM anon" in text
    assert "REVOKE ALL PRIVILEGES ON TABLE status_update_record, status_update_review, status_update_discussion FROM authenticated" in text
    assert text.count("pg_advisory_xact_lock") == 1


def test_the_hardening_skips_roles_the_database_does_not_have():
    """A plain Postgres deployment has no Supabase roles; the step must not revoke from nothing and
    must still emit nothing that would fail."""

    from construction_pm.deployment.migrations import _initialize_status_update_register

    connection = _Recording(answers={"SELECT rolname FROM pg_roles": []})
    _initialize_status_update_register(connection)
    assert "REVOKE" not in connection.text()
    assert len([s for s in connection.statements if s.startswith("CREATE TABLE")]) == 3
    # No client roles to shut out, so no policy is created — but the tables are still sealed with
    # row-level security, which is the half of the lock that does not depend on Supabase.
    assert "CREATE POLICY cubi_block_direct_api_clients" not in connection.text()
    assert "ALTER TABLE %s ENABLE ROW LEVEL SECURITY" in connection.text()


def test_harden_tables_names_every_relation_the_step_created():
    """_harden_tables revokes a comma list; the register passes all three tables in one call so no
    new relation can be left readable by anon."""

    connection = _Recording(
        answers={"SELECT rolname FROM pg_roles": [("anon",), ("authenticated",)]}
    )
    _harden_tables(connection, STATUS_UPDATE_TABLES)
    revoke = [s for s in connection.statements if s.startswith("REVOKE")]
    assert len(revoke) == 2
    assert all(", ".join(STATUS_UPDATE_TABLES) in statement for statement in revoke)


def test_the_contract_version_travels_with_every_row():
    connection = _Recording()
    register = PostgresStatusUpdateRegister(connection)
    register.save_update(card())
    register.save_review(review())
    register.save_discussion(thread())
    versions = [params[-1] for _, params in connection.calls]
    assert versions == [STATUS_UPDATE_CONTRACT_VERSION] * 3
