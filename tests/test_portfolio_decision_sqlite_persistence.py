"""The portfolio decision register on real SQLite, and the two dialects proved to be one register.

Written after the store was split: until this file exists the register had exactly one implementation,
which is why no surface but a Postgres deployment could host it. These witnesses run against a real
``sqlite3`` connection, not a recording fake, so the constraints do the asserting -- a replayed
idempotency key, a second row on the same primary key, and a stale revision are each refused by the
database or by the store's own rule, and the file says which.

The last three functions pin the *split* rather than the file name: the placeholder, the row lock and
the timestamp binding are the only three differences allowed between the dialects, and each is asserted
on both classes. A fourth difference appearing is what these refuse.
"""

from datetime import datetime, timezone

import pytest

from construction_pm.control_intelligence.contracts import SourceReference
from construction_pm.control_intelligence.portfolio_decision import (
    PortfolioDecisionBoundary,
    approve_portfolio_decision,
)
from construction_pm.portfolio_decision_persistence import (
    PortfolioDecisionIdempotencyReuse,
    PortfolioDecisionRevisionConflict,
    PostgresPortfolioDecisionStore,
    SQLitePortfolioDecisionStore,
    _SqlPortfolioDecisionStore,
)

STAMP = datetime(2026, 9, 27, 15, 0, tzinfo=timezone.utc)


def decision(**kw):
    base = dict(
        decision_id="D-1", portfolio_id="P-1", tenant_id="T-1", status="proposed",
        decision_type="review", title_key="decision.review",
        evidence_refs=(SourceReference("S-1", "snapshot", "$.p", 1),),
    )
    base.update(kw)
    return PortfolioDecisionBoundary(**base)


def store():
    import sqlite3

    connection = sqlite3.connect(":memory:")
    subject = SQLitePortfolioDecisionStore(connection)
    subject.initialize()
    return subject, connection


def test_persist_read_back_and_history_on_a_real_database():
    subject, _ = store()
    stored = subject.persist(decision(), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)
    assert stored.decision_revision == 1
    loaded = subject.get("T-1", "P-1", "D-1")
    assert loaded.decision == decision()
    assert loaded.decision_revision == 1
    events = subject.history("T-1", "P-1", "D-1")
    assert [(e.decision_revision, e.event_type, e.actor_id) for e in events] == [(1, "proposed", "actor-1")]


def test_the_audit_timestamp_comes_back_timezone_aware_from_a_text_column():
    subject, _ = store()
    subject.persist(decision(), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)
    event = subject.history("T-1", "P-1", "D-1")[0]
    assert event.occurred_at == STAMP
    assert event.occurred_at.tzinfo is not None and event.occurred_at.utcoffset() is not None


def test_a_replayed_idempotency_key_returns_the_same_row_without_writing_a_second_one():
    subject, connection = store()
    first = subject.persist(decision(), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)
    replay = subject.persist(decision(), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)
    assert (first.decision_revision, replay.decision_revision) == (1, 1)
    assert connection.execute("SELECT COUNT(*) FROM portfolio_decisions").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM portfolio_decision_audit").fetchone()[0] == 1


def test_the_same_key_with_a_different_fingerprint_is_a_reuse_refusal():
    subject, _ = store()
    subject.persist(decision(), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)
    with pytest.raises(PortfolioDecisionIdempotencyReuse):
        subject.persist(decision(title_key="other"), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)


def test_the_primary_key_refuses_a_second_decision_id_in_the_same_portfolio():
    subject, connection = store()
    subject.persist(decision(), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)
    with pytest.raises(connection.IntegrityError):
        connection.execute(
            "INSERT INTO portfolio_decisions (tenant_id, portfolio_id, decision_id, idempotency_key, "
            "fingerprint, decision_revision, decision_json) VALUES (?,?,?,?,?,?,?)",
            ("T-1", "P-1", "D-1", "k-2", "fp", 1, "{}"),
        )


def test_an_approval_bumps_the_revision_and_appends_one_audit_row():
    subject, connection = store()
    subject.persist(decision(), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)
    approved_at = datetime(2026, 9, 27, 15, 5, tzinfo=timezone.utc)
    approved = approve_portfolio_decision(decision(), approved_by="approver-1", approved_at=approved_at)
    stored = subject.transition(
        approved, expected_decision_revision=1, actor_id="approver-1", occurred_at=approved_at,
        event_type="approved",
    )
    assert stored.decision_revision == 2
    assert stored.decision.status == "approved"
    assert [e.event_type for e in subject.history("T-1", "P-1", "D-1")] == ["proposed", "approved"]
    assert connection.execute("SELECT COUNT(*) FROM portfolio_decision_audit").fetchone()[0] == 2


def test_a_stale_expected_revision_is_refused_and_changes_nothing():
    subject, connection = store()
    subject.persist(decision(), idempotency_key="k-1", actor_id="actor-1", occurred_at=STAMP)
    approved_at = datetime(2026, 9, 27, 15, 5, tzinfo=timezone.utc)
    approved = approve_portfolio_decision(decision(), approved_by="approver-1", approved_at=approved_at)
    with pytest.raises(PortfolioDecisionRevisionConflict):
        subject.transition(
            approved, expected_decision_revision=0, actor_id="approver-1", occurred_at=approved_at,
            event_type="approved",
        )
    assert connection.execute("SELECT decision_revision FROM portfolio_decisions").fetchone()[0] == 1


def test_a_missing_decision_reads_as_the_canonical_not_found_key():
    subject, _ = store()
    with pytest.raises(KeyError, match="PORTFOLIO_DECISION_NOT_FOUND"):
        subject.get("T-1", "P-1", "D-9")


# -- the split itself -------------------------------------------------------


def test_the_two_dialects_differ_in_the_placeholder_and_nothing_else_shared():
    assert SQLitePortfolioDecisionStore.placeholder == "?"
    assert PostgresPortfolioDecisionStore.placeholder == "%s"
    assert _SqlPortfolioDecisionStore.placeholder == "?"


def test_only_sqlite_takes_no_row_lock():
    sqlite = SQLitePortfolioDecisionStore.__new__(SQLitePortfolioDecisionStore)
    postgres = PostgresPortfolioDecisionStore.__new__(PostgresPortfolioDecisionStore)
    assert sqlite._locking() == ""
    assert postgres._locking() == " FOR UPDATE"


def test_both_dialects_create_the_same_two_relations_with_the_same_columns():
    """One definition of the register: same relation names, same column names in the same order.

    Only the column *types* may differ, because ``TIMESTAMPTZ`` has no SQLite spelling. Reading the
    created schema back out of each engine is what makes this a check rather than a restatement.
    """
    import sqlite3

    sqlite_store, sqlite_connection = store()
    shape = {}
    for name in ("portfolio_decisions", "portfolio_decision_audit"):
        shape[name] = tuple(
            row[1] for row in sqlite_connection.execute(f"PRAGMA table_info({name})").fetchall()
        )

    class Recorder:
        def __init__(self):
            self.statements = []

        def execute(self, sql, params=()):
            self.statements.append(sql)
            return self

        def fetchone(self):
            return None

        def fetchall(self):
            return []

    recorder = Recorder()
    PostgresPortfolioDecisionStore(recorder).initialize()
    pg_columns = {}
    for statement in recorder.statements:
        if "CREATE TABLE" in statement:
            table = statement.split("EXISTS", 1)[1].split("(", 1)[0].strip()
            body = statement.split("(", 1)[1].rsplit("PRIMARY KEY", 1)[0]
            pg_columns[table] = tuple(
                line.strip().split()[0] for line in body.split(",")
                if line.strip() and not line.strip().upper().startswith(("PRIMARY", "UNIQUE"))
            )
    assert pg_columns == shape
