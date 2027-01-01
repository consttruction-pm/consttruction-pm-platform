"""Steps 78 and 79 on a live PostgreSQL server: the credit lifecycle and the shared wallet.

``tests/test_ai_credit_settlement.py`` and ``tests/test_ai_credit_sharing.py`` pin every decision of
both stores twice — once on the in-memory twin, once on ``PostgresCreditSettlement`` and
``PostgresCreditSharing`` driving a row-set SQL emulator. That duplication is what proves the *choice*
(hold before spend, one charge per turn, a cap that counts an open hold, a revocation that ends an
arrangement) and it proves it on both engines. What an emulator cannot judge is the server: it keeps
rows in a list, so it neither parses the DDL nor enforces a predicate index, never blocks a row on
behalf of another session, and never unwrites a committed statement when a transaction is rolled back.
Every one of those is a claim the mission makes — ``SELECT … FOR UPDATE`` on the reservation and the
wallet, ``held_credits <= balance_credits``, the append-only triggers, the partial unique index that
keeps one live allocation per owner/member pair — and a claim of that shape is only worth what its
strongest witness is worth.

This file is that witness, and it runs where an authorized DSN exists: the ``PostgreSQL Integration``
job, which selects ``tests/integration/test_postgres_*.py`` against a real ``postgres:16``. Locally
there is no DSN and none is being created for this mission, so the whole file skips — the honest
statement of that limitation lives in ``MISSION_84721_REPORT.md`` and in the PR, not here.

In one schema created for the run and dropped whatever follows, on a server booted from scratch: the
registry creates the five credit relations with the columns, keys, indexes and triggers the modules
declare (mandatory §4 case: migration on a real test database); a rolled-back hold leaves no
reservation, no journal row and no wallet; a session holding the reservation row with ``FOR UPDATE``
genuinely blocks a second writer, and releasing it lets exactly one charge land; a replayed turn costs
once while a reused idempotency key conflicts; an allocation written on one connection reads back on
another with its caps intact; the server itself refuses a second *live* allocation for the same pair
and accepts a revoked one, which is the partial index doing its job rather than a Python check; and a
real hold consumes a cap that a revocation then closes. The tariffs here are test data. The direct-API
lock is asserted conditionally, exactly as the change-claim and project-selection legs assert it: a
fresh server has neither ``anon`` nor ``authenticated``, and the unconditional claim that the step
asks for that lock belongs to the offline legs.
"""

from __future__ import annotations

import os
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.ai_credit_pricing import (
    CreditValuation,
    InMemoryPricingCatalog,
    ModelTariff,
    PricingPolicy,
    UnitRate,
    price_usage,
)
from construction_pm.ai_credit_settlement import (
    EFFECT_REPLAYED,
    EFFECT_SETTLED,
    JOURNAL_CHARGE,
    JOURNAL_RESERVE,
    STATE_RESERVED,
    STATE_SETTLED,
    PostgresCreditSettlement,
)
from construction_pm.ai_credit_sharing import (
    DENY_DAILY_CAP,
    DENY_REVOKED,
    STATE_ACTIVE,
    STATE_REVOKED,
    PostgresCreditSharing,
)
from construction_pm.deployment.migrations import PRODUCTION_STEPS, apply_migrations

pytestmark = pytest.mark.skipif(
    not os.getenv("CONSTRUCTION_PM_POSTGRES_DSN"),
    reason="CONSTRUCTION_PM_POSTGRES_DSN is not configured",
)

SETTLEMENT_STEP = 78
SHARING_STEP = 79

TENANT = "tenant-live-credits"
OWNER = "owner-live"
MEMBER = "member-live"
SUBJECT = "xiaomi-mimo/mimo-v2.6-pro"
ESTIMATE = {"prompt_tokens": 1000, "completion_tokens": 500}
REAL_USAGE = {"prompt_tokens": 1200, "completion_tokens": 300}

# Test tariffs, the same numbers the offline suites pin: prompt 0.5 USD and completion 1.5 USD per
# million tokens, one Credit worth 100 Toman. ``valid_from`` sits in the past on purpose — unlike the
# offline suites, this file cannot fix the clock, because the server stamps ``reserved_at`` with its
# own ``now()`` and the cap windows are calendar windows around that stamp.
VALID_FROM = datetime(2020, 1, 1, tzinfo=timezone.utc)

_WALLET = "ai_credit_wallet"
_RESERVATION = "ai_credit_reservation"
_JOURNAL = "ai_credit_transaction"
_ALLOCATION = "ai_credit_allocation"
_AUDIT = "ai_credit_allocation_audit"
_TABLES = (_WALLET, _RESERVATION, _JOURNAL, _ALLOCATION, _AUDIT)


def _catalog() -> InMemoryPricingCatalog:
    return InMemoryPricingCatalog(
        (
            ModelTariff(
                tariff_version="t-live",
                provider_id="xiaomi-mimo",
                model_id="mimo-v2.6-pro",
                rates=(
                    UnitRate("prompt_tokens", Decimal("0.5"), 1_000_000),
                    UnitRate("completion_tokens", Decimal("1.5"), 1_000_000),
                ),
                valid_from=VALID_FROM,
            ),
        ),
        policy=PricingPolicy(),
        valuation=CreditValuation(
            credits_per_toman=Decimal("0.01"), valuation_version="v-live"
        ),
    )


@pytest.fixture()
def deployed():
    """One fresh schema, migrated from scratch, dropped whatever the test concludes.

    Yields the boot connection, a second connection that shares nothing but the database, and the
    coordinates a leg needs to open a third or fourth session against the same search path — the
    blocked-writer leg cannot be run with two connections.
    """

    psycopg = pytest.importorskip("psycopg")
    dsn = os.environ["CONSTRUCTION_PM_POSTGRES_DSN"]
    schema = f"cubi_step{SHARING_STEP}_{uuid.uuid4().hex[:12]}"
    admin = psycopg.connect(dsn, autocommit=True)
    admin.execute(f'CREATE SCHEMA "{schema}"')
    connection = _open(dsn, schema)
    other = _open(dsn, schema)
    try:
        yield connection, other, dsn, schema
    finally:
        other.close()
        connection.close()
        admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        admin.close()


def _open(dsn: str, schema: str, autocommit: bool = True):
    """A session in this run's schema. ``autocommit=False`` is the shape of a caller-owned transaction.

    The stores never commit — the migration runner and the request path own the transaction — so a
    non-autocommit session is how a leg shows the server, rather than the store, deciding what a
    rollback undoes.
    """

    import psycopg

    return psycopg.connect(
        dsn, autocommit=autocommit, options=f"-c search_path={schema}"
    )


def _booted(connection) -> None:
    report = apply_migrations(connection)
    assert not report.failed, [entry["signature"] for entry in report.failed]


def _reserve(store, turn, *, key=None, credits=None, reference="test-package"):
    if credits is not None:
        store.open_wallet(TENANT, OWNER)
        store.top_up(TENANT, OWNER, credits=credits, reference=reference)
    quote = price_usage(_catalog(), SUBJECT, ESTIMATE)
    return store.reserve(
        turn_id=turn,
        tenant_id=TENANT,
        subject=SUBJECT,
        quote=quote,
        idempotency_key=key or f"req-{turn}",
        payer_subject_id=OWNER,
        consumer_subject_id=MEMBER,
        estimate_basis="tokens:1000+500",
    )


def _exists(connection, table: str) -> bool:
    return (
        connection.execute("SELECT to_regclass(%s)::text", (table,)).fetchone()[0] == table
    )


def _columns(connection, table: str) -> dict[str, str]:
    return {
        str(row[0]): str(row[1])
        for row in connection.execute(
            "SELECT column_name, data_type FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND table_name = %s",
            (table,),
        ).fetchall()
    }


def _primary_key(connection, table: str) -> list[str]:
    return [
        str(row[0])
        for row in connection.execute(
            "SELECT a.attname FROM pg_index i"
            " JOIN pg_class c ON c.oid = i.indrelid"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " JOIN LATERAL unnest(i.indkey) WITH ORDINALITY AS k(attnum, ord) ON true"
            " JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = k.attnum"
            " WHERE n.nspname = current_schema() AND c.relname = %s AND i.indisprimary"
            " ORDER BY k.ord",
            (table,),
        ).fetchall()
    ]


def _index_definition(connection, index: str) -> str:
    rows = connection.execute(
        "SELECT indexdef FROM pg_indexes"
        " WHERE schemaname = current_schema() AND indexname = %s",
        (index,),
    ).fetchall()
    return str(rows[0][0]) if rows else ""


def _trigger_names(connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            "SELECT tg.tgname FROM pg_trigger tg"
            " JOIN pg_class c ON c.oid = tg.tgrelid"
            " JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = current_schema() AND NOT tg.tgisinternal"
            " AND c.relname = ANY(%s)",
            (list(_TABLES),),
        ).fetchall()
    }


def _count(connection, table: str, **terms) -> int:
    clauses = " AND ".join(f"{name} = %s" for name in terms)
    sql = f"SELECT count(*) FROM {table}"
    if clauses:
        sql += f" WHERE {clauses}"
    return int(connection.execute(sql, tuple(terms.values())).fetchone()[0])


def _client_roles(connection) -> set[str]:
    return {
        str(row[0])
        for row in connection.execute(
            "SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated')"
        ).fetchall()
    }


# -- the boot on a real server --------------------------------------------------------

def test_the_boot_creates_the_five_credit_relations_with_their_locks(deployed) -> None:
    connection, _other, _dsn, _schema = deployed
    report = apply_migrations(connection)
    applied = [step["version"] for step in report.applied]

    assert not report.failed, [entry["signature"] for entry in report.failed]
    assert report.drift is None, report.drift
    assert {SETTLEMENT_STEP, SHARING_STEP} <= set(applied)
    # Later steps append behind this one under rule 2, so what is pinned here is the
    # slot and its name rather than the tail of the registry.
    assert PRODUCTION_STEPS[SHARING_STEP - 1].version == SHARING_STEP
    assert PRODUCTION_STEPS[SHARING_STEP - 1].name == "ai-credit-sharing"
    for table in _TABLES:
        assert _exists(connection, table), table

    # The types the modules declare, read back as the server understands them. NUMERIC rather than
    # DOUBLE PRECISION is the accounting claim: a credit is never a rounding artefact.
    wallet = _columns(connection, _WALLET)
    assert wallet["balance_credits"] == wallet["held_credits"] == "numeric"
    assert _primary_key(connection, _WALLET) == ["tenant_id", "subject_id"]
    reservation = _columns(connection, _RESERVATION)
    assert reservation["reserved_credits"] == "numeric"
    assert reservation["customer_price_toman"] == "numeric"
    assert _primary_key(connection, _RESERVATION) == ["tenant_id", "turn_id"]
    allocation = _columns(connection, _ALLOCATION)
    assert allocation["daily_credits"] == "numeric"
    assert allocation["version"] == "integer"
    assert _primary_key(connection, _ALLOCATION) == ["allocation_id"]

    # The key that makes a replayed request harmless, and the predicate index that keeps one live
    # arrangement per pair. The definition is checked because a plain index would be a silent
    # weakening: it would refuse a second allocation even after the first was revoked.
    key_index = _index_definition(connection, "ai_credit_reservation_key_idx")
    assert "ai_credit_reservation_key_idx" in key_index, key_index
    assert "idempotency_key" in key_index, key_index
    live = _index_definition(connection, "ai_credit_allocation_live_idx")
    assert "ai_credit_allocation_live_idx" in live, live
    assert "state" in live and "active" in live, live

    # The two append-only guards exist as server objects, not as Python discipline.
    triggers = _trigger_names(connection)
    assert "ai_credit_transaction_immutable" in triggers, triggers
    assert "ai_credit_allocation_audit_immutable" in triggers, triggers

    if _client_roles(connection):
        # A deployment that has the client roles gets the step-16 lock on the new tables too.
        for table in _TABLES:
            assert connection.execute(
                "SELECT relrowsecurity FROM pg_class"
                " WHERE oid = (%s)::regclass",
                (table,),
            ).fetchone()[0] is True
    else:
        assert _client_roles(connection) == set(), (
            "a fresh server has neither anon nor authenticated; the unconditional claim that the"
            " step asks for the direct-API lock belongs to the offline legs"
        )


def test_the_journal_and_the_history_refuse_edits_on_the_server(deployed) -> None:
    """The evidence layer cannot be edited, and that is a server rule rather than a code habit."""

    connection, _other, _dsn, _schema = deployed
    _booted(connection)
    settlement = PostgresCreditSettlement(connection)
    _reserve(settlement, "turn-tamper", credits="100")
    sharing = PostgresCreditSharing(connection)
    allocation = sharing.grant(
        TENANT,
        owner_subject_id=OWNER,
        member_subject_id=MEMBER,
        created_by=OWNER,
        daily_credits="10",
    )

    import psycopg

    for statement, params, code in (
        (
            f"UPDATE {_JOURNAL} SET credits_delta = 0 WHERE tenant_id = %s",
            (TENANT,),
            "AI_CREDIT_JOURNAL_APPEND_ONLY",
        ),
        (
            f"DELETE FROM {_JOURNAL} WHERE tenant_id = %s",
            (TENANT,),
            "AI_CREDIT_JOURNAL_APPEND_ONLY",
        ),
        (
            f"UPDATE {_AUDIT} SET reason = 'nothing happened' WHERE allocation_id = %s",
            (allocation.allocation_id,),
            "AI_CREDIT_ALLOCATION_APPEND_ONLY",
        ),
        (
            f"DELETE FROM {_AUDIT} WHERE allocation_id = %s",
            (allocation.allocation_id,),
            "AI_CREDIT_ALLOCATION_APPEND_ONLY",
        ),
    ):
        with pytest.raises(psycopg.Error) as caught:
            connection.execute(statement, params)
        assert code in str(caught.value), str(caught.value)

    # Refused, and nothing moved: the rows are still the ones the stores wrote.
    assert _count(connection, _JOURNAL, tenant_id=TENANT) >= 1
    assert _count(connection, _AUDIT, allocation_id=allocation.allocation_id) == 1


# -- what the server does with a transaction ------------------------------------------

def test_a_rolled_back_hold_leaves_no_reservation_no_journal_and_no_wallet(
    deployed,
) -> None:
    """The caller owns the transaction, so an aborted request is undone by the server.

    The emulator cannot show this: it applies each statement as it arrives. On a real server the
    hold, its journal row and the wallet that was topped up inside the same transaction are one
    unit of work, and a second session must see none of them.
    """

    connection, other, dsn, schema = deployed
    _booted(connection)

    session = _open(dsn, schema, autocommit=False)
    try:
        settlement = PostgresCreditSettlement(session)
        _reserve(settlement, "turn-rollback", credits="100")
        # Inside its own transaction the write is visible; that is what makes the guard usable.
        assert settlement.get(TENANT, "turn-rollback") is not None
        session.rollback()
    finally:
        session.close()

    reader = PostgresCreditSettlement(other)
    assert reader.get(TENANT, "turn-rollback") is None
    assert _count(other, _RESERVATION, turn_id="turn-rollback") == 0
    assert _count(other, _JOURNAL, tenant_id=TENANT) == 0
    assert _count(other, _WALLET, tenant_id=TENANT) == 0

    # And the same verbs on a committed transaction do land, so the leg above proves rollback
    # rather than a store that never writes.
    session = _open(dsn, schema, autocommit=False)
    try:
        _reserve(PostgresCreditSettlement(session), "turn-committed", credits="100")
        session.commit()
    finally:
        session.close()
    assert reader.get(TENANT, "turn-committed") is not None
    assert _count(other, _RESERVATION, turn_id="turn-committed") == 1
    assert _count(other, _JOURNAL, turn_id="turn-committed") == 1


def test_a_held_row_lock_blocks_a_second_writer_until_it_is_released(
    deployed,
) -> None:
    """``SELECT … FOR UPDATE`` is the concurrency mechanism, and a real server is its only witness.

    One session takes the reservation row lock exactly the way ``PostgresCreditSettlement`` does and
    sits on it. The writer on another session must wait rather than double-charge; when the lock is
    released, exactly one charge lands. The margins are seconds, not assertions about timing: the
    leg fails only if the writer finishes while the lock is admittedly still held.
    """

    connection, _other, dsn, schema = deployed
    _booted(connection)
    _reserve(PostgresCreditSettlement(connection), "turn-race", credits="100")

    locker = _open(dsn, schema, autocommit=False)
    try:
        locker.execute(
            "SELECT turn_id FROM ai_credit_reservation"
            " WHERE tenant_id = %s AND turn_id = %s FOR UPDATE",
            (TENANT, "turn-race"),
        )

        finished = threading.Event()
        errors: list[str] = []

        def write() -> None:
            writer = _open(dsn, schema)
            try:
                result = PostgresCreditSettlement(writer).settle(
                    TENANT, "turn-race", catalog=_catalog(), usage=REAL_USAGE
                )
                assert result.effect == EFFECT_SETTLED, result.effect
                finished.set()
            except BaseException as error:  # recorded, then judged on the main thread
                errors.append(f"{type(error).__name__}: {error}")
            finally:
                writer.close()

        thread = threading.Thread(target=write)
        thread.start()
        try:
            thread.join(4.0)
            assert errors == [], errors
            assert not finished.is_set(), (
                "the writer settled while another session held the reservation row FOR UPDATE"
            )
        finally:
            locker.rollback()  # releases the row; the writer proceeds
            thread.join(60)

        assert finished.is_set(), errors
        assert errors == [], errors
    finally:
        locker.close()

    reader = PostgresCreditSettlement(connection)
    reservation = reader.get(TENANT, "turn-race")
    assert reservation.state == STATE_SETTLED, reservation.state
    assert [row.kind for row in reader.journal(TENANT, "turn-race")] == [
        JOURNAL_RESERVE,
        JOURNAL_CHARGE,
    ]
    wallet = reader.wallet(TENANT, OWNER)
    assert wallet.held_credits == Decimal("0.000000"), wallet.held_credits
    assert reader.reconcile_wallet(TENANT, OWNER)["matches"] is True


# -- idempotency across sessions -------------------------------------------------------

def test_a_replayed_turn_costs_once_and_a_reused_key_conflicts(deployed) -> None:
    connection, other, _dsn, _schema = deployed
    _booted(connection)
    writer = PostgresCreditSettlement(connection)

    first = _reserve(writer, "turn-once", credits="100")
    assert first.reservation.state == STATE_RESERVED
    replay = _reserve(PostgresCreditSettlement(other), "turn-once")
    assert replay.effect == EFFECT_REPLAYED
    assert replay.reservation.reserved_credits == first.reservation.reserved_credits
    assert _count(other, _RESERVATION, tenant_id=TENANT) == 1
    # Turn-scoped, and the CI run is what said why: funding the wallet writes its own ``top_up``
    # journal row, so a tenant-wide count is two rows here even when the replay wrote nothing. One
    # row carries this turn — that is the replay promise; the count would have passed on a store
    # that journalled the replay too.
    assert _count(other, _JOURNAL, turn_id="turn-once") == 1
    held = PostgresCreditSettlement(other).wallet(TENANT, OWNER).held_credits
    assert held == first.reservation.reserved_credits

    # The unique key is the whole idempotency promise at the schema level, and a collision is named
    # rather than absorbed: two turns cannot silently share one request identity.
    import psycopg

    with pytest.raises((ValueError, psycopg.Error)) as caught:
        _reserve(PostgresCreditSettlement(other), "turn-two", key="req-turn-once")
    assert "IDEMPOTENCY" in str(caught.value).upper(), str(caught.value)
    assert _count(other, _RESERVATION, tenant_id=TENANT) == 1
    held_after = PostgresCreditSettlement(other).wallet(TENANT, OWNER).held_credits
    assert held_after == held, "a refused request moved nothing"


# -- the shared wallet on the server ---------------------------------------------------

def test_an_allocation_written_here_reads_back_with_the_same_caps(deployed) -> None:
    """NUMERIC caps and a JSON service list survive the engine, and so does the history."""

    connection, other, _dsn, _schema = deployed
    _booted(connection)
    sharing = PostgresCreditSharing(connection)

    allocation = sharing.grant(
        TENANT,
        owner_subject_id=OWNER,
        member_subject_id=MEMBER,
        created_by=OWNER,
        daily_credits="10",
        weekly_credits="30",
        monthly_credits="100",
        allowed_service_ids=("ai.read",),
        restrict_services=True,
        note="design desk",
    )
    assert allocation.state == STATE_ACTIVE and allocation.version == 1

    reader = PostgresCreditSharing(other)
    stored = reader.allocation(TENANT, allocation.allocation_id)
    assert stored is not None
    assert stored.caps == allocation.caps
    assert stored.cap_view() == {
        "daily": "10.000000",
        "weekly": "30.000000",
        "monthly": "100.000000",
    }
    assert stored.allowed_service_ids == ("ai.read",)
    assert stored.restrict_services is True
    assert [row.action for row in reader.history(TENANT, allocation.allocation_id)] == [
        "grant"
    ]

    amended = reader.amend(
        TENANT,
        allocation.allocation_id,
        actor_subject_id=OWNER,
        reason="quarterly review",
        daily_credits="30",
    )
    assert amended.version == 2
    history = reader.history(TENANT, allocation.allocation_id)
    assert [row.action for row in history] == ["grant", "amend"]
    assert any(
        "10.000000 -> 30.000000" in change for change in history[-1].changes
    ), history[-1].changes


def test_the_server_refuses_a_second_live_allocation_for_the_same_pair(
    deployed,
) -> None:
    """The partial unique index, judged by the server rather than by ``grant()``.

    A caller that bypasses the store — a migration backfill, a hand-written row — is still refused
    while the first arrangement is live, and is still allowed once it is not. That asymmetry is the
    predicate, and only a real planner can be asked to honour it.
    """

    connection, _other, _dsn, _schema = deployed
    _booted(connection)
    sharing = PostgresCreditSharing(connection)
    sharing.grant(
        TENANT,
        owner_subject_id=OWNER,
        member_subject_id=MEMBER,
        created_by=OWNER,
        daily_credits="5",
    )

    import psycopg

    def insert(allocation_id: str, state: str) -> None:
        connection.execute(
            "INSERT INTO ai_credit_allocation (allocation_id, tenant_id, owner_subject_id,"
            " member_subject_id, state, daily_credits, created_at, updated_at)"
            " VALUES (%s, %s, %s, %s, %s, 1, now(), now())",
            (allocation_id, TENANT, OWNER, MEMBER, state),
        )

    with pytest.raises(psycopg.Error) as caught:
        insert("alloc-second", STATE_ACTIVE)
    assert "ai_credit_allocation_live_idx" in str(caught.value), str(caught.value)

    insert("alloc-revoked", STATE_REVOKED)
    assert _count(connection, _ALLOCATION, tenant_id=TENANT) == 2


def test_a_real_hold_consumes_the_cap_and_a_revocation_closes_it(deployed) -> None:
    """§6's central claim on the deployment engine: the cap reads the same turns as the wallet.

    Sharing keeps no usage table of its own, so the number under a cap comes from
    ``ai_credit_reservation`` — written here by the settlement store, in its own tables, on a real
    server. Nothing in this leg is a stub: the hold is priced, held, and counted.
    """

    connection, other, _dsn, _schema = deployed
    _booted(connection)
    settlement = PostgresCreditSettlement(connection)
    held = _reserve(settlement, "turn-cap-1", credits="100").reservation.reserved_credits
    assert held > Decimal("0")

    sharing = PostgresCreditSharing(other)
    allocation = sharing.grant(
        TENANT,
        owner_subject_id=OWNER,
        member_subject_id=MEMBER,
        created_by=OWNER,
        daily_credits=str(held + Decimal("0.500000")),
    )

    first = sharing.authorize(
        TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, credits="0.4"
    )
    assert first.allowed is True, first.reason_code
    assert first.usage["daily"].counted_credits == held

    # A second hold against the same wallet is a second charge against the same window.
    _reserve(PostgresCreditSettlement(connection), "turn-cap-2")
    second = PostgresCreditSharing(other).authorize(
        TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, credits="0.4"
    )
    assert second.allowed is False
    assert second.reason_code == DENY_DAILY_CAP, second.reason_code
    assert second.usage["daily"].counted_credits == held * 2
    assert second.turns_counted == 2

    revoked = sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="member left"
    )
    assert revoked.state == STATE_REVOKED
    final = PostgresCreditSharing(other).authorize(
        TENANT,
        owner_subject_id=OWNER,
        member_subject_id=MEMBER,
        credits="0.4",
        allocation_id=allocation.allocation_id,
    )
    assert final.allowed is False
    assert final.reason_code == DENY_REVOKED, final.reason_code
    assert [
        row.action
        for row in PostgresCreditSharing(other).history(TENANT, allocation.allocation_id)
    ] == ["grant", "revoke"]
