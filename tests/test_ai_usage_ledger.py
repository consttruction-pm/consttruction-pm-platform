"""Mission 83419 WP-A — the server-side AI usage ledger (closes 63844 gap G1).

Three layers, mirroring the repo's persistence discipline:

* the ``UsageLedgerRow`` contract itself — validation, the policy-locked
  ``internal_credit_units`` seam, and the privacy census (a row can only ever
  carry ids, routing provenance and raw token counts);
* both stores — ``InMemoryUsageLedger`` for dev/preview and
  ``PostgresUsageLedger`` against a recording connection wrapper (the durable
  DDL text, the replay guard, the append-only trigger, the aware-timestamp
  rule);
* the turn-service integration — every provider turn records exactly one row
  under its own ``turn_id``, refusals record nothing, and a dead sink never
  breaks the user's chat.

The billing policy itself (tariffs, reserve/settle/refund) is deliberately
absent: the CHECK that forces ``internal_credit_units`` NULL is the pin that
keeps it an owner decision (63844 G6). Nothing here was run against a live
provider; every witness is offline.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from construction_pm.ai_providers.contracts import (
    ErrorKind,
    ProviderError,
    ToolCall,
    Usage,
)
from construction_pm.ai_providers.turn import ProviderTurnResult
from construction_pm.ai_usage_ledger import (
    LEDGER_CONTRACT_VERSION,
    TOKEN_FIELDS,
    InMemoryUsageLedger,
    PostgresUsageLedger,
    UsageLedgerRow,
)
from tests.test_ai_providers_turn import (
    PROVIDERS,
    PROVIDER_IDS,
    admin_context,
    build_service,
    outcome,
)

FIXED_NOW = datetime(2026, 12, 30, 9, 0, tzinfo=timezone.utc)


def _row(**over) -> UsageLedgerRow:
    base = dict(
        turn_id="turn-1", tenant_id="t1", subject_id="u1",
        provider_id="xiaomi-mimo", model_id="mimo-v2.6-pro", outcome="answer",
        project_id="p1", happened_at=FIXED_NOW,
    )
    base.update(over)
    return UsageLedgerRow(**base)


# -- the row contract --------------------------------------------------------------

def test_row_rejects_missing_anchor_and_identity():
    with pytest.raises(ValueError, match="AI_USAGE_LEDGER_TURN_ID_REQUIRED"):
        _row(turn_id="")
    with pytest.raises(ValueError, match="AI_USAGE_LEDGER_IDENTITY_REQUIRED"):
        _row(tenant_id="")
    with pytest.raises(ValueError, match="AI_USAGE_LEDGER_IDENTITY_REQUIRED"):
        _row(subject_id="")


def test_row_rejects_unknown_outcome_and_dirty_counts():
    with pytest.raises(ValueError, match="AI_USAGE_LEDGER_OUTCOME_UNKNOWN"):
        _row(outcome="probably_answered")
    with pytest.raises(ValueError, match="prompt_tokens"):
        _row(prompt_tokens=-1)
    with pytest.raises(ValueError, match="total_tokens"):
        _row(total_tokens="25")  # strings would corrupt SUM()
    with pytest.raises(ValueError, match="completion_tokens"):
        _row(completion_tokens=True)  # bool is not a count here
    for kind in ("answer", "truncated", "failed", "unavailable", "cancelled"):
        _row(outcome=kind)  # every turn-result kind the gateway can return


def test_row_projection_carries_only_facts_and_locks_the_credit_seam():
    row = _row(prompt_tokens=20, completion_tokens=5, total_tokens=25,
               reasoning_tokens=4, cached_tokens=2, steps=3, switched_from="minimax")
    projection = row.as_dict()
    assert projection["contract_version"] == LEDGER_CONTRACT_VERSION
    assert projection["internal_credit_units"] is None  # policy-locked, 63844 G6
    assert row.token_dict() == {"prompt_tokens": 20, "completion_tokens": 5,
                                "total_tokens": 25, "reasoning_tokens": 4, "cached_tokens": 2}
    assert projection["happened_at"] == FIXED_NOW.isoformat()
    # Privacy census on the row itself: there is no field a prompt, an answer,
    # a tool payload or a credential could ever be placed in.
    assert set(projection) == {
        "contract_version", "turn_id", "tenant_id", "project_id", "subject_id",
        "provider_id", "model_id", "switched_from", "outcome", "steps",
        *TOKEN_FIELDS, "internal_credit_units", "happened_at",
    }


# -- InMemoryUsageLedger -------------------------------------------------------------

def test_memory_ledger_replays_by_turn_id_and_stamps_once():
    ledger = InMemoryUsageLedger()
    assert ledger.record(_row()) == "inserted"
    assert ledger.record(_row(outcome="failed")) == "replayed"  # same turn_id wins once
    rows = ledger.rows_for("t1")
    assert len(rows) == 1 and rows[0].outcome == "answer"  # the replay mutated nothing
    assert rows[0].happened_at is not None  # stamped on first insert


def test_memory_ledger_isolates_tenants_and_sums_only_its_own():
    ledger = InMemoryUsageLedger()
    ledger.record(_row(turn_id="a", prompt_tokens=10, completion_tokens=1,
                       total_tokens=11, reasoning_tokens=0, cached_tokens=0))
    ledger.record(_row(turn_id="b", tenant_id="t2", prompt_tokens=99, completion_tokens=9,
                       total_tokens=108, reasoning_tokens=0, cached_tokens=0))
    ledger.record(_row(turn_id="c", subject_id="u2", prompt_tokens=5, completion_tokens=2,
                       total_tokens=7, reasoning_tokens=1, cached_tokens=0))
    assert [r.turn_id for r in ledger.rows_for("t1")] == ["a", "c"]
    assert [r.turn_id for r in ledger.rows_for("t1", subject_id="u2")] == ["c"]
    assert ledger.totals("t1")["prompt_tokens"] == 15
    assert ledger.totals("t2")["prompt_tokens"] == 99
    assert ledger.totals("ghost") == {name: 0 for name in TOKEN_FIELDS}


def test_memory_ledger_reads_the_recent_tail_within_the_limit():
    ledger = InMemoryUsageLedger()
    for i in range(5):
        ledger.record(_row(turn_id=f"t-{i}"))
    tail = ledger.rows_for("t1", limit=2)
    assert [r.turn_id for r in tail] == ["t-3", "t-4"]
    assert [r.turn_id for r in ledger.rows_for("t1", limit=0)] == ["t-4"]  # clamp keeps 1


# -- PostgresUsageLedger (recording connection, no server) ----------------------------

class _Result:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows


class _RecordingConnection:
    """Answers SELECTs from a queue of canned rows; remembers everything sent."""

    def __init__(self, select_rows=()):
        self.statements: list[str] = []
        self.params: list[tuple] = []
        self._select_rows = list(select_rows)

    def execute(self, sql, params=()):
        self.statements.append(sql)
        self.params.append(tuple(params))
        if "SELECT rolname FROM pg_roles" in sql:
            # A Supabase-shaped deployment has both client roles, so the step
            # must revoke from them rather than silently skipping the lock.
            return _Result([("anon",), ("authenticated",)])
        if "SELECT 1 FROM ai_usage_ledger" in sql or sql.strip().startswith("SELECT"):
            return _Result(self._select_rows.pop(0) if self._select_rows else ())
        return _Result()

    def commit(self):  # a store that commits would be a bug the step test catches
        self.statements.append("COMMIT")

    def sql(self) -> str:
        return "\n".join(self.statements)


def test_postgres_ddl_is_the_durable_contract():
    connection = _RecordingConnection()
    PostgresUsageLedger(connection).initialize()
    sql = connection.sql()
    for clause in (
        "CREATE TABLE IF NOT EXISTS ai_usage_ledger",
        "turn_id TEXT PRIMARY KEY",                       # the replay anchor
        "CHECK (outcome IN ('answer','truncated','failed','unavailable','cancelled'))",
        "internal_credit_units NUMERIC(18,6) CHECK (internal_credit_units IS NULL)",
        "prompt_tokens BIGINT NOT NULL DEFAULT 0",
        "CREATE INDEX IF NOT EXISTS ai_usage_ledger_tenant_idx",
        "BEFORE UPDATE OR DELETE ON ai_usage_ledger",
        "RAISE EXCEPTION 'AI_USAGE_LEDGER_APPEND_ONLY'",
    ):
        assert clause in sql, clause
    # One statement per contract unit, psycopg placeholders only, and the
    # transaction belongs to the caller — the migration step runs this inside
    # the boot's own scope.
    assert not any("?" in statement for statement in connection.statements)
    assert "COMMIT" not in connection.statements
    # Privacy census on the relation itself: content-shaped columns must never
    # appear, only ids, provenance and counts.
    lowered = sql.lower()
    for banned in ("prompt_text", "completion_text", "user_text", "messages",
                   "payload", "request_json", "response_json", "api_key",
                   "authorization", "credential", "secret"):
        assert banned not in lowered, banned


def test_postgres_record_inserts_once_and_readback_proves_the_row():
    connection = _RecordingConnection(select_rows=[(), [(1,)]])  # unseen, then read back
    ledger = PostgresUsageLedger(connection)
    assert ledger.record(_row(prompt_tokens=20, completion_tokens=5, total_tokens=25)) == "inserted"
    statements = connection.statements
    assert "ON CONFLICT (turn_id) DO NOTHING" in "\n".join(statements)
    insert = next(p for statement, p in zip(statements, connection.params)
                  if statement.strip().startswith("INSERT"))
    assert insert[0] == "turn-1" and insert[1] == FIXED_NOW  # caller's timestamp is honoured
    assert insert[10:15] == (20, 5, 25, 0, 0)


def test_postgres_record_replays_without_touching_the_table():
    connection = _RecordingConnection(select_rows=[[(1,)]])
    assert PostgresUsageLedger(connection).record(_row()) == "replayed"
    assert not any(statement.strip().startswith("INSERT") for statement in connection.statements)


def test_postgres_record_refuses_to_claim_success_it_cannot_verify():
    connection = _RecordingConnection(select_rows=[(), ()])  # insert vanished, readback empty
    with pytest.raises(ValueError, match="AI_USAGE_LEDGER_RECORD_READBACK_FAILED"):
        PostgresUsageLedger(connection).record(_row())


def test_postgres_record_requires_an_aware_timestamp():
    connection = _RecordingConnection(select_rows=[()])
    with pytest.raises(ValueError, match="AI_USAGE_LEDGER_TIMESTAMP_MUST_BE_AWARE"):
        PostgresUsageLedger(connection).record(_row(happened_at=datetime(2026, 12, 30)))


def test_postgres_reads_and_totals_stay_scoped_and_parameterized():
    raw = ("turn-9", FIXED_NOW, "t1", "p1", "u1", "xiaomi-mimo", "mimo-v2.6-pro",
           "minimax", "failed", 2, 10, 3, 13, 1, 0)
    connection = _RecordingConnection(select_rows=[[raw], [(40, 12, 52, 8, 4)]])
    ledger = PostgresUsageLedger(connection)
    rows = ledger.rows_for("t1", subject_id="u1", limit=5)
    assert rows[0] == _row(turn_id="turn-9", switched_from="minimax", outcome="failed",
                           steps=2, prompt_tokens=10, completion_tokens=3, total_tokens=13,
                           reasoning_tokens=1, cached_tokens=0)
    totals = ledger.totals("t1")
    assert totals == {"prompt_tokens": 40, "completion_tokens": 12, "total_tokens": 52,
                      "reasoning_tokens": 8, "cached_tokens": 4}
    scope_sql = connection.statements[0]
    assert "WHERE tenant_id=%s" in scope_sql and "AND subject_id=%s" in scope_sql
    assert connection.params[0][:2] == ("t1", "u1")  # values bind, never interpolate
    assert "LIMIT %s" in scope_sql


# -- turn-service integration (offline scripted adapters) ----------------------------

class _RecordingLedger:
    def __init__(self):
        self.rows: list[UsageLedgerRow] = []

    def record(self, row):
        self.rows.append(row)
        return "inserted"


class _ExplodingLedger:
    def record(self, row):
        raise RuntimeError("sink down")


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_answer_turn_records_exactly_one_row_under_its_own_turn_id(profile):
    ledger = _RecordingLedger()
    service, *_ = build_service(profile, [outcome(text="Float -4h, critical.")],
                                usage_ledger=ledger)
    result = service.run(admin_context(), user_text="how is a-1?")
    assert result.kind == "answer"
    assert len(ledger.rows) == 1
    row = ledger.rows[0]
    assert (row.turn_id, row.outcome) == (result.turn_id, "answer")
    assert row.turn_id  # the anchor the future settle/refund table will key on
    assert (row.tenant_id, row.subject_id, row.project_id) == ("t1", "u1", "p1")
    assert (row.provider_id, row.model_id) == (result.provider_id, result.model_id)
    assert row.steps == result.steps == 1
    assert row.token_dict() == {"prompt_tokens": 20, "completion_tokens": 5,
                                "total_tokens": 25, "reasoning_tokens": 0, "cached_tokens": 0}
    # The row never carries the conversation.
    rendered = repr(row.as_dict())
    assert "how is a-1" not in rendered and "Float -4h" not in rendered


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_multi_step_turn_records_the_whole_loop_once(profile):
    ledger = _RecordingLedger()
    script = [
        outcome([ToolCall("t1", "activity-read", '{"activity_id": "a-1"}')]),
        outcome(text="Float is -4h and critical."),
    ]
    service, *_ = build_service(profile, script, usage_ledger=ledger)
    result = service.run(admin_context(), user_text="check a-1")
    assert result.kind == "answer" and result.steps == 2
    assert len(ledger.rows) == 1  # one turn, one row — usage accumulated across steps
    assert ledger.rows[0].steps == 2
    assert ledger.rows[0].total_tokens == result.usage.total_tokens == 50  # 25 + 25


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_two_turns_land_on_distinct_ids_and_totable_sums(profile):
    ledger = InMemoryUsageLedger()
    service, *_ = build_service(profile, [outcome(text="one"), outcome(text="two")],
                                usage_ledger=ledger)
    r1 = service.run(admin_context(), user_text="first")
    r2 = service.run(admin_context(), user_text="second")
    assert r1.turn_id != r2.turn_id
    assert ledger.totals("t1")["total_tokens"] == r1.usage.total_tokens + r2.usage.total_tokens


@pytest.mark.parametrize("profile", PROVIDERS, ids=PROVIDER_IDS)
def test_failure_and_cancellation_are_still_facts(profile):
    ledger = _RecordingLedger()
    service, *_ = build_service(
        profile,
        [ProviderError(ErrorKind.AUTH, 401, "credential rejected", False)],
        usage_ledger=ledger,
    )
    failed = service.run(admin_context(), user_text="hi")
    assert failed.kind == "failed"
    assert len(ledger.rows) == 1
    assert ledger.rows[0].outcome == "failed"
    assert ledger.rows[0].token_dict() == {name: 0 for name in TOKEN_FIELDS}

    from construction_pm.ai_providers.transport import AbortFlag

    ledger2 = _RecordingLedger()
    service2, *_ = build_service(profile, [outcome(text="never read")], usage_ledger=ledger2)
    flag = AbortFlag()
    flag.cancel()
    cancelled = service2.run(admin_context(), user_text="hi", abort=flag)
    assert cancelled.kind == "cancelled"
    assert [r.outcome for r in ledger2.rows] == ["cancelled"]  # zero-spend cancel, still counted once


def test_routing_refusal_records_nothing():
    ledger = _RecordingLedger()
    service, *_ = build_service(PROVIDERS[0], [outcome(text="x")], usage_ledger=ledger)
    result = service.run(admin_context(), user_text="hi", mode="manual", requested_model="")
    assert result.kind == "unavailable" and not result.provider_id
    assert ledger.rows == []


def test_dead_ledger_never_breaks_the_users_turn():
    events: list = []
    service, *_ = build_service(
        PROVIDERS[0], [outcome(text="still answers")],
        usage_ledger=_ExplodingLedger(),
        audit=lambda event, meta: events.append((event, dict(meta))),
    )
    result = service.run(admin_context(), user_text="hi")
    assert result.kind == "answer" and result.text == "still answers"
    assert [event for event, _ in events] == ["provider_turn_completed", "usage_ledger_failed"]
    assert events[-1][1] == {"provider_id": result.provider_id, "outcome": "answer"}


def test_turn_id_does_not_leak_into_the_v1_wire_envelope():
    result = ProviderTurnResult(kind="answer", turn_id="t-42", provider_id="xiaomi-mimo")
    assert result.turn_id == "t-42"
    assert "turn_id" not in result.as_dict()  # ai-provider-chat.v1 shape unchanged
    assert result.usage == Usage()


# -- migration step 76 (the boot owns the transaction) ---------------------------------

def test_the_step_body_creates_locks_and_never_commits():
    from construction_pm.deployment.migrations import (
        PRODUCTION_STEPS,
        _initialize_ai_usage_ledger,
    )

    step = next(entry for entry in PRODUCTION_STEPS if entry.name == "ai-usage-ledger")
    assert step.version == 76
    assert step.revision == 1
    # main took 75 for "identity-self-registered-account" while this branch was open,
    # so the ledger lands at 76 with 77 "ai-credit-pricing", 78 "ai-credit-settlement"
    # and 79 "ai-credit-sharing" behind it. That makes this a slot claim rather than a
    # tail claim: the ledger keeps version 76 and appears once.
    assert PRODUCTION_STEPS[75] is step
    assert [entry.name for entry in PRODUCTION_STEPS].count("ai-usage-ledger") == 1
    assert step.run is _initialize_ai_usage_ledger

    connection = _RecordingConnection()
    _initialize_ai_usage_ledger(connection)
    sql = connection.sql()
    assert "CREATE TABLE IF NOT EXISTS ai_usage_ledger" in sql
    for role in ("anon", "authenticated"):
        assert f"REVOKE ALL PRIVILEGES ON TABLE ai_usage_ledger FROM {role}" in sql, role
    assert "ENABLE ROW LEVEL SECURITY" in sql
    assert "cubi_block_direct_api_clients" in sql
    # The CB-15 discipline: ``_step_scope`` owns the transaction, so a commit
    # here is the ProgrammingError that took step 72 down on a real server.
    assert "COMMIT" not in connection.statements
    for statement in connection.statements:
        head = statement.strip().upper()
        assert not head.startswith(("INSERT INTO ai_usage_ledger", "UPDATE ", "DELETE",
                                    "TRUNCATE", "DROP TABLE"))
