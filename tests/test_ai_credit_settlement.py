"""Mission 84721 G2 — reserve / settle / release / reconcile over a wallet.

Each test runs against BOTH stores (the in-memory twin and the Postgres store
through a row-set emulator), because a lifecycle whose durable variant behaves
slightly differently is exactly the failure this mission exists to prevent: a
customer charged twice, or a hold that quietly disappears on restart.

What is pinned here maps to 84721 §4 and §9 one-for-one:

* the hold happens BEFORE the provider call and reduces *spendable*, not owned
  balance, and a duplicate ``turn_id`` can never hold twice;
* settlement prices the *reported* usage, releases the surplus, and repeats
  cannot re-price or re-charge;
* a definite pre-consumption failure releases the hold with a real transaction
  state, while an unclear cost leaves the turn ``reconciling`` with the money
  still held — never wrongly released, never double-charged;
* the wallet's spendable credit cannot be overspent, and every movement is in an
  append-only journal that re-derives the wallet row (``reconcile_wallet``).

The emulator applies the store's own predicates (its WHERE clauses, its
conditional UPDATEs, the CHECK constraints of the tables it creates) so a guard
that exists only in the SQL still has to reject. It proves the store's logic; it
does not prove the DDL parses on a real Postgres server, and nothing here claims
that. There is no live DSN and no provider call in this file.

The tariff and the credit value below are TEST DATA, installed the way an
operator would install them. No price or credit value ships in the product.
"""

from __future__ import annotations

import re
import threading
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.ai_credit_pricing import (
    CreditValuation,
    InMemoryPricingCatalog,
    ModelTariff,
    PricingPolicy,
    UnitRate,
    UNSET_VALUATION,
    price_usage,
)
from construction_pm.ai_credit_settlement import (
    EFFECT_REPLAYED,
    JOURNAL_CHARGE,
    JOURNAL_KINDS,
    JOURNAL_RECONCILE,
    JOURNAL_RELEASE,
    JOURNAL_RESERVE,
    JOURNAL_TOP_UP,
    OPEN_STATES,
    RESERVATION_OUTCOMES,
    RESERVATION_STATES,
    STATE_RELEASED,
    STATE_RECONCILING,
    STATE_RESERVED,
    STATE_SETTLED,
    InMemoryCreditSettlement,
    PostgresCreditSettlement,
    Reservation,
    Wallet,
    summarise,
)
from construction_pm.ai_usage_ledger import _TURN_OUTCOMES

NOW = datetime(2026, 12, 31, 9, 0, tzinfo=timezone.utc)
AI_SUBJECT = "xiaomi-mimo/mimo-v2.6-pro"
TENANT = "tenant-a"

# Test tariffs: prompt 0.5 USD and completion 1.5 USD per million tokens, with a
# credit worth 100 Toman. From those:
#   estimate 1000/500  -> cost 0.001250 -> 624.90 Toman -> 6.249000 credits
#   real     1200/300  -> cost 0.001050 -> 525.00 Toman -> 5.250000 credits
#   heavy    2000/2000 -> cost 0.004000 -> 2000.10 Toman -> 20.001000 credits
ESTIMATE = {"prompt_tokens": 1000, "completion_tokens": 500}
REAL = {"prompt_tokens": 1200, "completion_tokens": 300}
HEAVY = {"prompt_tokens": 2000, "completion_tokens": 2000}
RESERVED = Decimal("6.249000")
CHARGED = Decimal("5.250000")
HEAVY_CHARGE = Decimal("20.001000")


def _tariff(**over) -> ModelTariff:
    base = dict(
        tariff_version="t1",
        provider_id="xiaomi-mimo",
        model_id="mimo-v2.6-pro",
        rates=(
            UnitRate("prompt_tokens", Decimal("0.5"), 1_000_000),
            UnitRate("completion_tokens", Decimal("1.5"), 1_000_000),
        ),
        valid_from=NOW,
    )
    base.update(over)
    return ModelTariff(**base)


def _catalog(*tariffs, valuation=None) -> InMemoryPricingCatalog:
    return InMemoryPricingCatalog(
        tariffs or (_tariff(),),
        policy=PricingPolicy(),
        valuation=CreditValuation(
            credits_per_toman=Decimal("0.01"), valuation_version="v-test"
        )
        if valuation is None
        else valuation,
    )


# --------------------------------------------------------------------------- #
# The row-set emulator behind the durable store.
# --------------------------------------------------------------------------- #
_CANONIC = re.compile(r"\s+")
_INSERT = re.compile(r"^INSERT INTO (\w+) \((.*?)\) VALUES \((.*?)\)( ON CONFLICT.*)?$")
_ASSIGN = re.compile(r"^(\w+)\s*=\s*(.+)$")
_ARITH = re.compile(r"^(\w+) - (\w+) (>=|<=|=) %s$")
_SIMPLE = re.compile(r"^(\w+) (>=|<=|=) %s$")
_MEMBER = re.compile(r"^(\w+) IN \((.*)\)$")
_AGGREGATE = re.compile(r"^COALESCE\(SUM\((\w+)\), 0\)$")


def _num(value) -> Decimal:
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _canon(term: str) -> str:
    term = re.sub(r"(>=|<=|=)", r" \1 ", term)
    return " ".join(term.split())


def _compare(left, operator: str, right) -> bool:
    if operator == "=":
        return str(left) == str(right)
    if operator == ">=":
        return _num(left) >= _num(right)
    return _num(left) <= _num(right)


class _Rows:
    def __init__(self, rows=()):
        self._rows = [row if isinstance(row, tuple) else (row,) for row in rows]

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _FakePostgres:
    """Applies the store's own SQL predicates over plain row dicts.

    Understands the shapes ``PostgresCreditSettlement`` emits: DDL text, a full or
    aggregate SELECT with WHERE/ORDER BY/LIMIT and an optional FOR UPDATE, an
    INSERT ... ON CONFLICT DO NOTHING, and an UPDATE whose SET terms are
    ``col = %s`` / ``col = col +/- %s`` with an optional RETURNING. The wallet and
    journal CHECK constraints are enforced, because a store bug must surface here
    the way it would on a server. There is no transaction and no rollback: tests
    that expect a raise assert the raise.
    """

    _DDL = ("CREATE ", "REVOKE ", "ALTER TABLE", "DO ", "DROP ")
    _PRIMARY = {
        "ai_credit_wallet": ("tenant_id", "subject_id"),
        "ai_credit_reservation": ("tenant_id", "turn_id"),
        "ai_credit_transaction": ("transaction_id",),
    }

    def __init__(self) -> None:
        self.ddl: list[str] = []
        self.statements: list[str] = []
        self.rows = {
            "ai_credit_wallet": [],
            "ai_credit_reservation": [],
            "ai_credit_transaction": [],
        }
        self.drop_reservation_insert = False
        self.drop_journal_insert = False

    # -- test knobs -----------------------------------------------------------
    def wallet_row(self, subject_id: str) -> dict:
        for row in self.rows["ai_credit_wallet"]:
            if row["subject_id"] == subject_id:
                return row
        raise AssertionError(f"no wallet for {subject_id}")

    def sql(self) -> str:
        return "\n".join(self.ddl)

    # -- dispatch -------------------------------------------------------------
    def execute(self, sql, params=()):
        norm = _CANONIC.sub(" ", sql).strip()
        self.statements.append(norm)
        for prefix in self._DDL:
            if norm.startswith(prefix):
                self.ddl.append(norm)
                return _Rows()
        if norm.startswith("INSERT "):
            return self._insert(norm, tuple(params))
        if norm.startswith("UPDATE "):
            return self._update(norm, tuple(params))
        if norm.startswith("SELECT "):
            return self._select(norm, tuple(params))
        raise AssertionError(f"unhandled SQL: {norm}")

    def _insert(self, norm: str, params) -> _Rows:
        match = _INSERT.match(norm)
        assert match, norm
        table, columns, holders = match.group(1), match.group(2).split(", "), match.group(3).split(", ")
        values = []
        cursor = 0
        for holder in holders:
            if holder.strip() == "%s":
                values.append(params[cursor])
                cursor += 1
            else:
                values.append(int(holder) if holder.lstrip("-").isdigit() else holder)
        row = dict(zip(columns, values))
        if table == "ai_credit_reservation" and self.drop_reservation_insert:
            return _Rows()
        if table == "ai_credit_transaction" and self.drop_journal_insert:
            return _Rows()
        key = tuple(row[name] for name in self._PRIMARY[table])
        clash = any(
            tuple(existing[name] for name in self._PRIMARY[table]) == key
            for existing in self.rows[table]
        )
        if clash:
            return _Rows()  # ON CONFLICT DO NOTHING
        self._check(table, row)
        self.rows[table].append(row)
        return _Rows()

    def _check(self, table: str, row: dict) -> None:
        if table == "ai_credit_wallet":
            balance, held = _num(row["balance_credits"]), _num(row["held_credits"])
            if balance < 0 or held < 0 or held > balance:
                raise AssertionError("ai_credit_wallet CHECK (held_credits <= balance_credits)")
        if table == "ai_credit_transaction":
            if _num(row["balance_after"]) < 0 or _num(row["held_after"]) < 0:
                raise AssertionError("ai_credit_transaction CHECK (balance_after >= 0)")

    def _where(self, terms, params, cursor, row) -> bool:
        for term in (_canon(item) for item in terms):
            member = _MEMBER.match(term)
            if member:
                # The store inlines the open-state names, so membership is a
                # literal set: a terminal row must never match it.
                allowed = set(re.findall(r"'([^']*)'", member.group(2)))
                if str(row.get(member.group(1))) not in allowed:
                    return False
                continue
            arith = _ARITH.match(term)
            if arith:
                left = _num(row.get(arith.group(1))) - _num(row.get(arith.group(2)))
                ok = _compare(left, arith.group(3), params[cursor])
                cursor += 1
                if not ok:
                    return False
                continue
            simple = _SIMPLE.match(term)
            assert simple, term
            if not _compare(row.get(simple.group(1)), simple.group(2), params[cursor]):
                return False
            cursor += 1
        return True

    def _update(self, norm: str, params) -> _Rows:
        returning = None
        if " RETURNING " in norm:
            norm, ret = norm.split(" RETURNING ", 1)
            returning = ret.split(", ")
        table, rest = norm[len("UPDATE "):].split(" SET ", 1)
        set_part, where_part = rest.split(" WHERE ", 1)
        assignments = []
        cursor = 0
        for term in set_part.split(", "):
            assign = _ASSIGN.match(term.strip())
            assert assign, term
            column, expr = assign.group(1), assign.group(2).strip()
            if expr == "%s":
                assignments.append((column, "=", cursor))
            elif expr.startswith(f"{column} + "):
                assignments.append((column, "+", cursor))
            elif expr.startswith(f"{column} - "):
                assignments.append((column, "-", cursor))
            else:
                raise AssertionError(f"unsupported SET term: {term}")
            cursor += 1
        terms = where_part.split(" AND ")
        updated = []
        for row in self.rows[table]:
            if not self._where(terms, params, cursor, row):
                continue
            for column, kind, index in assignments:
                value = params[index]
                if kind == "=":
                    row[column] = value
                elif kind == "+":
                    row[column] = _num(row[column]) + _num(value)
                else:
                    row[column] = _num(row[column]) - _num(value)
            self._check(table, row)
            updated.append(tuple(row[name] for name in (returning or ())))
        return _Rows(updated)

    def _select(self, norm: str, params) -> _Rows:
        select_part, from_part = norm[len("SELECT "):].split(" FROM ", 1)
        if from_part.startswith("pg_roles"):
            # A Supabase-shaped deployment has both client roles, so the hardening
            # step must revoke from them rather than silently skipping the lock.
            return _Rows([("anon",), ("authenticated",)])
        table, where_part = from_part.split(" WHERE ", 1)
        where_part = where_part.replace(" FOR UPDATE", "")
        order_by = ""
        if " ORDER BY " in where_part:
            where_part, order_by = where_part.split(" ORDER BY ", 1)
        limit = None
        if " LIMIT " in order_by:
            order_by, limit_at = order_by.split(" LIMIT ", 1)
            limit = params[-1] if limit_at.strip() == "%s" else int(limit_at)
        terms = where_part.split(" AND ")
        matched = [row for row in self.rows[table] if self._where(terms, params, 0, row)]
        aggregate = _AGGREGATE.match(select_part.strip())
        if aggregate:
            column = aggregate.group(1)
            return _Rows([(sum((_num(row.get(column)) for row in matched), Decimal("0")),)])
        if select_part.strip() == "1":
            rows = [(1,) for row in matched]
        else:
            columns = [name.strip() for name in select_part.split(", ")]
            rows = [tuple(row.get(name) for name in columns) for row in matched]
        if order_by:
            for column in reversed([name.strip() for name in order_by.split(",")]):
                rows.sort(key=lambda row: row[columns.index(column)] if column in columns else 0)
        if limit is not None:
            rows = rows[: int(limit)]  # the store asks for the oldest N, never the newest
        return _Rows(rows)


# --------------------------------------------------------------------------- #
# Fixtures and the small verbs every test uses.
# --------------------------------------------------------------------------- #
@pytest.fixture(params=("memory", "postgres"))
def store(request):
    if request.param == "memory":
        return InMemoryCreditSettlement()
    connection = _FakePostgres()
    durable = PostgresCreditSettlement(connection)
    durable.initialize()
    return durable


def _fund(store, subject_id="owner", credits="100"):
    store.open_wallet(TENANT, subject_id)
    return store.top_up(TENANT, subject_id, credits=credits, reference="test-package")


def _reserve(store, catalog=None, *, turn="turn-1", subject=AI_SUBJECT, usage=None,
             payer="owner", consumer="member", key=None):
    quote = price_usage((catalog or _catalog()), subject, usage or ESTIMATE, as_of=NOW)
    return store.reserve(
        turn_id=turn,
        tenant_id=TENANT,
        subject=subject,
        quote=quote,
        idempotency_key=key or f"req-{turn}",
        payer_subject_id=payer,
        consumer_subject_id=consumer,
        estimate_basis="tokens:1000+500",
    )


def _balance(store, subject_id="owner"):
    wallet = store.wallet(TENANT, subject_id)
    return wallet.balance_credits, wallet.held_credits


def _kinds(store, turn):
    return [row.kind for row in store.journal(TENANT, turn)]


# -- the hold comes first ----------------------------------------------------------

def test_reserving_holds_spendable_and_leaves_owned_balance_alone(store):
    _fund(store, credits="100")
    result = _reserve(store)

    assert result.effect == "reserved" and not result.replayed
    balance, held = _balance(store)
    assert balance == Decimal("100.000000")
    assert held == RESERVED
    assert store.wallet(TENANT, "owner").spendable_credits == Decimal("93.751000")
    assert result.reservation.state == STATE_RESERVED
    assert store.reconcile_wallet(TENANT, "owner")["matches"] is True


def test_the_reservation_records_payer_and_consumer_separately(store):
    _fund(store, credits="100")
    result = _reserve(store, payer="owner", consumer="member")

    row = result.reservation
    assert row.payer_subject_id == "owner" and row.consumer_subject_id == "member"
    assert (row.provider_id, row.model_id) == ("xiaomi-mimo", "mimo-v2.6-pro")
    assert store.wallet(TENANT, "member") is None  # the member spends nothing of their own
    assert _balance(store, "owner")[1] == RESERVED  # the owner's wallet carries the hold


def test_the_hold_cites_its_estimate_without_claiming_a_final_price(store):
    _fund(store, credits="100")
    row = _reserve(store).reservation

    assert row.estimate_customer_price_toman == Decimal("624.90")
    assert row.estimate_tariff_version == "t1" and row.estimate_valuation_version == "v-test"
    assert row.customer_price_toman is None and row.tariff_version == ""
    assert row.settled_credits is None and row.outcome == ""
    assert row.estimate_provider_cost_usd == Decimal("0.001250")


# -- duplicate requests ------------------------------------------------------------

def test_a_repeated_turn_id_replays_without_a_second_hold(store):
    _fund(store, credits="100")
    first = _reserve(store)
    again = _reserve(store)

    assert again.effect == EFFECT_REPLAYED
    assert again.reservation.reserved_credits == first.reservation.reserved_credits
    assert _balance(store)[1] == RESERVED
    assert _kinds(store, "turn-1") == [JOURNAL_RESERVE]


def test_the_same_idempotency_key_on_another_turn_is_a_conflict(store):
    _fund(store, credits="100")
    _reserve(store, turn="turn-1", key="shared-key")

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_IDEMPOTENCY_CONFLICT:shared-key"):
        _reserve(store, turn="turn-2", key="shared-key")
    assert _balance(store)[1] == RESERVED


def test_a_request_without_an_idempotency_key_is_refused(store):
    _fund(store, credits="100")
    quote = price_usage(_catalog(), AI_SUBJECT, ESTIMATE, as_of=NOW)

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_IDEMPOTENCY_KEY_REQUIRED"):
        store.reserve(
            turn_id="turn-x", tenant_id=TENANT, subject=AI_SUBJECT, quote=quote,
            idempotency_key="", payer_subject_id="owner", consumer_subject_id="member",
        )
    assert _balance(store)[1] == Decimal("0")


# -- the valuation seam ------------------------------------------------------------

def test_an_unvalued_quote_cannot_reserve_anything():
    store = InMemoryCreditSettlement()
    _fund(store, credits="100")
    quote = price_usage(_catalog(valuation=UNSET_VALUATION), AI_SUBJECT, ESTIMATE, as_of=NOW)
    assert quote.credits is None and quote.purchase_enabled is False

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_VALUATION_NOT_CONFIGURED"):
        store.reserve(
            turn_id="turn-1", tenant_id=TENANT, subject=AI_SUBJECT, quote=quote,
            idempotency_key="req-1", payer_subject_id="owner", consumer_subject_id="member",
        )
    assert _balance(store)[1] == Decimal("0")
    assert store.wallet(TENANT, "owner").balance_credits == Decimal("100.000000")


# -- balance discipline ------------------------------------------------------------

def test_an_empty_wallet_is_reported_as_absent_not_insufficient(store):
    store.open_wallet(TENANT, "broke")

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_INSUFFICIENT_BALANCE:broke"):
        _reserve(store, payer="broke", consumer="broke")
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_WALLET_NOT_FOUND:nobody"):
        _reserve(store, payer="nobody", consumer="nobody")


def test_a_second_hold_that_does_not_fit_is_refused_and_moves_nothing(store):
    _fund(store, credits="10")
    assert _reserve(store).reservation.state == STATE_RESERVED

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_INSUFFICIENT_BALANCE:owner"):
        _reserve(store, turn="turn-2")
    assert _balance(store) == (Decimal("10.000000"), RESERVED)
    assert store.get(TENANT, "turn-2") is None
    assert store.reconcile_wallet(TENANT, "owner")["matches"] is True


def test_concurrent_holds_cannot_overspend_the_wallet(store):
    """Eight simultaneous requests against a wallet that covers four of them.

    The in-memory store serialises on one lock; the durable path's guard is the
    conditional UPDATE, which the emulator evaluates exactly as a server would.
    """
    _fund(store, credits="25")  # four holds of 6.249 fit, a fifth does not
    results = []
    errors = []

    def attempt(index):
        try:
            results.append(_reserve(store, turn=f"turn-{index}", key=f"req-{index}"))
        except BaseException as error:  # a CHECK violation must reach the test, not stderr
            errors.append(f"{type(error).__name__}: {error}")

    threads = [threading.Thread(target=attempt, args=(index,)) for index in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(results) == 4, [result.reservation.turn_id for result in results]
    assert len(errors) == 4 and all("INSUFFICIENT_BALANCE" in text for text in errors)
    balance, held = _balance(store)
    assert balance == Decimal("25.000000")
    assert held == RESERVED * 4
    assert held <= balance
    assert store.reconcile_wallet(TENANT, "owner")["matches"] is True


# -- settlement --------------------------------------------------------------------

def test_settlement_prices_the_reported_usage_and_returns_the_surplus(store):
    _fund(store, credits="100")
    _reserve(store)
    result = store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW)
    row = result.reservation

    assert result.effect == "settled"
    assert row.settled_credits == CHARGED
    assert row.surplus_credits == Decimal("0.999000")
    assert row.over_run_credits == Decimal("0.000000")
    assert row.outcome == "answer"
    assert _balance(store) == (Decimal("94.750000"), Decimal("0.000000"))
    assert row.provider_cost_usd == Decimal("0.001050")
    assert row.customer_price_toman == Decimal("525.00")
    assert row.line_costs_usd["prompt_tokens"] == Decimal("0.000600")
    assert _kinds(store, "turn-1") == [JOURNAL_RESERVE, JOURNAL_CHARGE]
    assert store.reconcile_wallet(TENANT, "owner")["matches"] is True


def test_settlement_charges_zero_for_reported_zero_usage_and_frees_the_hold(store):
    _fund(store, credits="100")
    _reserve(store)
    row = store.settle(
        TENANT, "turn-1", catalog=_catalog(),
        usage={"prompt_tokens": 0, "completion_tokens": 0}, as_of=NOW,
    ).reservation

    assert row.settled_credits == Decimal("0.000000")
    assert row.surplus_credits == RESERVED  # the whole estimate goes back
    assert _balance(store) == (Decimal("100.000000"), Decimal("0.000000"))


def test_a_turn_with_no_usage_reported_at_all_waits_instead_of_being_free(store):
    _fund(store, credits="100")
    _reserve(store)
    result = store.settle(TENANT, "turn-1", catalog=_catalog(), usage={})

    assert result.effect == "reconciled"
    assert result.reservation.state == STATE_RECONCILING
    assert result.reservation.state_reason == "usage_unreported"
    assert _balance(store) == (Decimal("100.000000"), RESERVED)  # still held, not charged
    assert _kinds(store, "turn-1") == [JOURNAL_RESERVE, JOURNAL_RECONCILE]


def test_a_vanished_tariff_keeps_the_money_held_and_records_why(store):
    _fund(store, credits="100")
    _reserve(store)
    result = store.settle(
        TENANT, "turn-1", catalog=_catalog(_tariff(active=False)), usage=REAL, as_of=NOW
    )

    assert result.reservation.state == STATE_RECONCILING
    assert "AI_PRICING_TARIFF_NOT_CONFIGURED" in result.reservation.state_reason
    assert _balance(store)[1] == RESERVED
    assert store.get(TENANT, "turn-1").settled_credits is None


def test_an_over_run_is_charged_at_the_real_cost_and_flagged(store):
    _fund(store, credits="100")
    _reserve(store)
    row = store.settle(TENANT, "turn-1", catalog=_catalog(), usage=HEAVY, as_of=NOW).reservation

    assert row.settled_credits == HEAVY_CHARGE
    assert row.over_run_credits == Decimal("13.752000")
    assert _balance(store) == (Decimal("79.999000"), Decimal("0.000000"))


def test_a_cost_the_wallet_cannot_pay_never_partially_charges(store):
    _fund(store, credits="8")  # fits the 6.249 hold, not the 20.001 real cost
    _reserve(store)
    result = store.settle(TENANT, "turn-1", catalog=_catalog(), usage=HEAVY, as_of=NOW)

    assert result.effect == "reconciled"
    assert result.reservation.state == STATE_RECONCILING
    assert result.reservation.state_reason == "cost_exceeds_balance"
    assert _balance(store) == (Decimal("8.000000"), RESERVED)
    assert _kinds(store, "turn-1") == [JOURNAL_RESERVE, JOURNAL_RECONCILE]


def test_a_repeated_settlement_never_re_prices_or_re_charges(store):
    _fund(store, credits="100")
    _reserve(store)
    catalog = _catalog()
    first = store.settle(TENANT, "turn-1", catalog=catalog, usage=REAL, as_of=NOW)
    # A pricier successor tariff appears; the settled turn must not follow it.
    catalog._tariffs[AI_SUBJECT] = (_tariff(
        tariff_version="t2",
        rates=(
            UnitRate("prompt_tokens", Decimal("9"), 1_000_000),
            UnitRate("completion_tokens", Decimal("9"), 1_000_000),
        ),
    ),)
    again = store.settle(TENANT, "turn-1", catalog=catalog, usage=HEAVY, as_of=NOW)

    assert again.effect == EFFECT_REPLAYED
    assert again.reservation.settled_credits == first.reservation.settled_credits == CHARGED
    assert _balance(store) == (Decimal("94.750000"), Decimal("0.000000"))
    assert _kinds(store, "turn-1").count(JOURNAL_CHARGE) == 1


def test_settlement_after_reconciliation_resolves_the_turn(store):
    _fund(store, credits="100")
    _reserve(store)
    store.settle(TENANT, "turn-1", catalog=_catalog(), usage={})
    assert store.get(TENANT, "turn-1").state == STATE_RECONCILING

    result = store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW)
    assert result.effect == "settled"
    assert result.reservation.state == STATE_SETTLED
    assert _balance(store) == (Decimal("94.750000"), Decimal("0.000000"))


def test_settlement_cites_the_versions_that_settled_not_only_the_estimated_ones(store):
    _fund(store, credits="100")
    _reserve(store)
    successor = _tariff(
        tariff_version="t2",
        rates=(
            UnitRate("prompt_tokens", Decimal("0.25"), 1_000_000),
            UnitRate("completion_tokens", Decimal("0.75"), 1_000_000),
        ),
        valid_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    row = store.settle(TENANT, "turn-1", catalog=_catalog(successor), usage=REAL, as_of=NOW).reservation

    assert row.tariff_version == "t2" and row.estimate_tariff_version == "t1"
    # t2 halves the rate: cost 0.000525 -> 0.000875 USD -> 262.50 Toman -> 2.625 credits
    assert row.settled_credits == Decimal("2.625000")
    assert row.reserved_credits == RESERVED  # the hold itself stays at the t1 estimate


def test_an_unknown_outcome_is_refused_before_anything_moves(store):
    _fund(store, credits="100")
    _reserve(store)

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_OUTCOME_UNKNOWN:squeaked"):
        store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, outcome="squeaked", as_of=NOW)
    assert store.get(TENANT, "turn-1").state == STATE_RESERVED


def test_the_outcome_vocabulary_is_the_ledger_vocabulary():
    assert RESERVATION_OUTCOMES == _TURN_OUTCOMES


# -- refund and holds under failure --------------------------------------------------

def test_a_pre_consumption_failure_releases_the_hold_with_a_reason(store):
    _fund(store, credits="100")
    _reserve(store)
    result = store.release(TENANT, "turn-1", reason="provider refused the request")

    assert result.effect == "released"
    assert result.reservation.state == STATE_RELEASED
    assert result.reservation.released_credits == RESERVED
    assert _balance(store) == (Decimal("100.000000"), Decimal("0.000000"))
    assert _kinds(store, "turn-1") == [JOURNAL_RESERVE, JOURNAL_RELEASE]
    assert store.reconcile_wallet(TENANT, "owner")["matches"] is True


def test_a_release_without_a_reason_is_refused(store):
    _fund(store, credits="100")
    _reserve(store)

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_RELEASE_REASON_REQUIRED"):
        store.release(TENANT, "turn-1", reason="")
    assert _balance(store)[1] == RESERVED


def test_a_release_replays_and_never_releases_twice(store):
    _fund(store, credits="100")
    _reserve(store)
    store.release(TENANT, "turn-1", reason="gateway timeout")
    again = store.release(TENANT, "turn-1", reason="gateway timeout")

    assert again.effect == EFFECT_REPLAYED
    assert _kinds(store, "turn-1") == [JOURNAL_RESERVE, JOURNAL_RELEASE]


def test_a_settled_turn_cannot_be_refunded_and_a_released_turn_cannot_be_settled(store):
    _fund(store, credits="100")
    _reserve(store, turn="turn-1")
    store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW)
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_ALREADY_SETTLED:turn-1"):
        store.release(TENANT, "turn-1", reason="changed my mind")

    _reserve(store, turn="turn-2")
    store.release(TENANT, "turn-2", reason="aborted before the provider")
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_ALREADY_RELEASED:turn-2"):
        store.settle(TENANT, "turn-2", catalog=_catalog(), usage=REAL, as_of=NOW)
    assert _balance(store) == (Decimal("94.750000"), Decimal("0.000000"))


def test_marking_reconciling_preserves_the_hold_and_replays(store):
    _fund(store, credits="100")
    _reserve(store)
    first = store.mark_reconciling(TENANT, "turn-1", reason="cost report ambiguous")
    second = store.mark_reconciling(TENANT, "turn-1", reason="still ambiguous")

    assert first.effect == "reconciled" and second.effect == EFFECT_REPLAYED
    assert first.reservation.state_reason == "cost report ambiguous"
    assert _balance(store) == (Decimal("100.000000"), RESERVED)
    assert _kinds(store, "turn-1") == [JOURNAL_RESERVE, JOURNAL_RECONCILE]


def test_a_reconciling_turn_can_be_released_by_an_explicit_operator_act(store):
    _fund(store, credits="100")
    _reserve(store)
    store.mark_reconciling(TENANT, "turn-1", reason="provider acknowledged, cost unclear")
    result = store.release(TENANT, "turn-1", reason="provider confirmed no consumption")

    assert result.effect == "released"
    assert result.reservation.state == STATE_RELEASED
    assert _balance(store) == (Decimal("100.000000"), Decimal("0.000000"))


# -- reads, projections, reconciliation ---------------------------------------------

def test_two_threads_settling_one_turn_produce_exactly_one_charge():
    """The gateway retrying its own settle, or two replicas both reporting.

    Run against the in-memory store, whose lock genuinely serialises the four
    threads. The durable store serialises with ``SELECT … FOR UPDATE``, which a
    row-set emulator cannot model as blocking — what is pinned for it instead is
    the mechanism itself in ``test_the_durable_store_locks_before_it_writes``.
    """
    store = InMemoryCreditSettlement()
    _fund(store, credits="100")
    _reserve(store)
    effects = []

    def finish():
        effects.append(
            store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW).effect
        )

    threads = [threading.Thread(target=finish) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert effects.count("settled") == 1, effects
    assert set(effects) == {"settled", EFFECT_REPLAYED}
    assert _kinds(store, "turn-1") == [JOURNAL_RESERVE, JOURNAL_CHARGE]
    assert _balance(store) == (Decimal("94.750000"), Decimal("0.000000"))


def test_a_racing_refund_and_settle_leave_one_terminal_state():
    store = InMemoryCreditSettlement()  # see the note above on durable locking
    _fund(store, credits="100")
    _reserve(store)
    outcomes = []

    def settle():
        outcomes.append(
            store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW).effect
        )

    def refund():
        try:
            outcomes.append(store.release(TENANT, "turn-1", reason="user aborted").effect)
        except ValueError as error:
            outcomes.append(str(error))

    threads = [threading.Thread(target=settle), threading.Thread(target=refund)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    row = store.get(TENANT, "turn-1")
    assert row.terminal is True
    assert len(store.journal(TENANT, "turn-1")) == 2  # the reserve plus one movement
    balance, held = _balance(store)
    assert held == Decimal("0.000000")
    assert (balance == Decimal("94.750000")) is (row.state == STATE_SETTLED)


def test_the_customer_projection_never_carries_a_provider_cost(store):
    _fund(store, credits="100")
    _reserve(store)
    row = store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW).reservation

    view = row.customer_view()
    assert "provider_cost_usd" not in view
    assert "estimate_provider_cost_usd" not in view
    assert view["credits_charged"] == "5.250000"
    assert "provider_cost_usd" in row.as_dict()  # the audit projection keeps it
    for entry in store.journal(TENANT, "turn-1"):
        assert "provider_cost_usd" not in entry.customer_view()
        assert entry.customer_view()["kind"] in JOURNAL_KINDS


def test_a_turns_journal_tells_the_whole_story_in_order(store):
    _fund(store, credits="100")
    _reserve(store)
    store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW)
    entries = store.journal(TENANT, "turn-1")

    assert [entry.kind for entry in entries] == [JOURNAL_RESERVE, JOURNAL_CHARGE]
    assert [entry.created_at for entry in entries] == sorted(entry.created_at for entry in entries)
    reserve_row, charge_row = entries
    assert reserve_row.credits_delta == Decimal("0.000000")
    assert reserve_row.held_after == RESERVED
    assert charge_row.credits_delta == -CHARGED
    assert charge_row.balance_after == Decimal("94.750000")
    assert charge_row.held_after == Decimal("0.000000")
    assert charge_row.tariff_version == "t1"
    assert len({entry.transaction_id for entry in entries}) == 2


def test_reservations_filter_by_payer_consumer_and_state(store):
    _fund(store, credits="100")
    _reserve(store, turn="turn-1", payer="owner", consumer="member")
    _reserve(store, turn="turn-2", payer="owner", consumer="other")
    store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW)

    assert [row.turn_id for row in store.reservations(TENANT)] == ["turn-1", "turn-2"]
    assert [row.turn_id for row in store.reservations(TENANT, consumer_subject_id="other")] == ["turn-2"]
    settled = store.reservations(TENANT, state=STATE_SETTLED)
    assert [row.turn_id for row in settled] == ["turn-1"]
    open_rows = [row for row in store.reservations(TENANT) if row.state in OPEN_STATES]
    assert [row.turn_id for row in open_rows] == ["turn-2"]


def test_the_summary_totals_credits_cost_and_price_without_double_counting(store):
    _fund(store, credits="100")
    _reserve(store, turn="turn-1")
    _reserve(store, turn="turn-2")
    store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW)
    store.release(TENANT, "turn-2", reason="provider down")

    summary = store.summary(TENANT) if hasattr(store, "summary") else summarise(store.reservations(TENANT))
    assert summary["turns"] == 2
    assert summary["charged_credits"] == "5.250000"
    assert summary["released_credits"] == "6.249000"
    assert summary["reserved_credits"] == "12.498000"
    assert summary["by_state"][STATE_SETTLED] == 1
    assert summary["by_state"][STATE_RELEASED] == 1
    assert summary["provider_cost_usd"] == "0.002300"  # 0.001050 real + 0.001250 estimate
    assert summary["customer_price_toman"] == "1149.90"  # 525.00 real + 624.90 estimate


def test_the_wallet_always_equals_its_journal_and_a_tamper_shows(store):
    _fund(store, credits="50")
    _reserve(store, turn="turn-1")
    store.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW)
    _reserve(store, turn="turn-2")
    check = store.reconcile_wallet(TENANT, "owner")

    assert check["matches"] is True
    assert check["journal_balance"] == "44.750000"  # 50 top-up minus 5.25 charge
    assert check["wallet_balance"] == "44.750000"
    assert check["open_held"] == "6.249000"

    # Drift the schema allows: a balance edited behind the ledger's back. Held
    # stays inside the CHECK (held <= balance) so only the journal can catch it.
    if isinstance(store, InMemoryCreditSettlement):
        live = store._wallets[(TENANT, "owner")]
        store._wallets[(TENANT, "owner")] = Wallet(
            tenant_id=TENANT, subject_id="owner",
            balance_credits="40", held_credits=live.held_credits,
        )
    else:
        store.connection.wallet_row("owner")["balance_credits"] = Decimal("40")
    drift = store.reconcile_wallet(TENANT, "owner")
    assert drift["matches"] is False
    assert drift["journal_balance"] == "44.750000" and drift["wallet_balance"] == "40.000000"


def test_a_top_up_records_a_movement_without_inventing_a_price(store):
    store.open_wallet(TENANT, "owner")
    wallet = store.top_up(TENANT, "owner", credits="12.5", reference="order-77")

    assert wallet.balance_credits == Decimal("12.500000")
    assert _kinds(store, "") == [JOURNAL_TOP_UP]
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_TOP_UP_AMOUNT_INVALID"):
        store.top_up(TENANT, "owner", credits="0", reference="order-78")
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_TOP_UP_REFERENCE_REQUIRED"):
        store.top_up(TENANT, "owner", credits="1", reference="")


def test_reopening_a_funded_wallet_never_resets_it(store):
    _fund(store, credits="20")
    _reserve(store, turn="turn-1")
    again = store.open_wallet(TENANT, "owner")

    assert again.balance_credits == Decimal("20.000000")
    assert again.held_credits == RESERVED
    assert len(store.journal(TENANT, "")) == 1  # only the original top-up movement


def test_an_unknown_turn_is_named_not_invented(store):
    _fund(store, credits="10")

    for call in (
        lambda: store.settle(TENANT, "ghost", catalog=_catalog(), usage=REAL, as_of=NOW),
        lambda: store.release(TENANT, "ghost", reason="nothing here"),
        lambda: store.mark_reconciling(TENANT, "ghost", reason="nothing here"),
    ):
        with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_RESERVATION_UNKNOWN:ghost"):
            call()


def test_row_validation_refuses_the_shapes_that_cannot_be_accounted_for():
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_TURN_ID_REQUIRED"):
        Reservation(turn_id="", tenant_id=TENANT, payer_subject_id="p", consumer_subject_id="c",
                    subject=AI_SUBJECT)
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_IDENTITY_REQUIRED"):
        Reservation(turn_id="t", tenant_id=TENANT, payer_subject_id="", consumer_subject_id="c",
                    subject=AI_SUBJECT)
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_STATE_UNKNOWN"):
        Reservation(turn_id="t", tenant_id=TENANT, payer_subject_id="p", consumer_subject_id="c",
                    subject=AI_SUBJECT, state="pending")
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_HELD_EXCEEDS_BALANCE"):
        Wallet(tenant_id=TENANT, subject_id="p", balance_credits="1", held_credits="2")
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_AMOUNT_INVALID"):
        Wallet(tenant_id=TENANT, subject_id="p", balance_credits=True)
    assert set(RESERVATION_STATES) == {STATE_RESERVED, STATE_SETTLED, STATE_RELEASED, STATE_RECONCILING}


# -- the durable store's own promises ------------------------------------------------

def test_a_silently_lost_reservation_insert_is_reported_not_assumed():
    connection = _FakePostgres()
    durable = PostgresCreditSettlement(connection)
    durable.initialize()
    _fund(durable, credits="100")
    connection.drop_reservation_insert = True

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_RESERVATION_INSTALL_READBACK_FAILED"):
        _reserve(durable)


def test_a_balance_movement_the_journal_cannot_prove_is_an_error():
    connection = _FakePostgres()
    durable = PostgresCreditSettlement(connection)
    durable.initialize()
    _fund(durable, credits="100")
    connection.drop_journal_insert = True

    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_JOURNAL_WRITE_UNVERIFIED"):
        _reserve(durable)
    with pytest.raises(ValueError, match="AI_CREDIT_SETTLE_JOURNAL_WRITE_UNVERIFIED"):
        durable.top_up(TENANT, "owner", credits="5", reference="order-99")


def test_the_durable_store_locks_before_it_writes():
    connection = _FakePostgres()
    durable = PostgresCreditSettlement(connection)
    durable.initialize()
    _fund(durable, credits="100")
    _reserve(durable)
    durable.settle(TENANT, "turn-1", catalog=_catalog(), usage=REAL, as_of=NOW)

    statements = connection.statements
    assert any("FROM ai_credit_reservation WHERE tenant_id=%s AND turn_id=%s FOR UPDATE" in text
               for text in statements)
    assert any("FROM ai_credit_wallet WHERE tenant_id=%s AND subject_id=%s FOR UPDATE" in text
               for text in statements)
    assert any(text.startswith("UPDATE ai_credit_wallet SET held_credits = held_credits + %s")
               for text in statements), "the hold is one conditional UPDATE"
    # Every state flip is a guarded write: a terminal row cannot be rewritten, so
    # a caller that somehow skips the row lock fails instead of double-charging.
    flips = [text for text in statements if text.startswith("UPDATE ai_credit_reservation SET")]
    assert flips, "settle must flip the reservation state"
    for text in flips:
        assert "AND state IN ('reserved','reconciling') RETURNING turn_id" in text, text
    assert any("balance_credits >= %s AND held_credits >= %s" in text for text in statements)
    assert all(" COMMIT" not in text and not text.startswith("BEGIN") for text in statements)


def test_step_78_creates_and_hardens_its_three_tables_and_touches_nothing_else():
    from construction_pm.deployment.migrations import (
        PRODUCTION_STEPS,
        _initialize_ai_credit_settlement,
    )

    step = next(entry for entry in PRODUCTION_STEPS if entry.name == "ai-credit-settlement")
    # main took 75 for "identity-self-registered-account", so settlement sits at 78
    # with 79 "ai-credit-sharing" behind it: this asserts the slot rather than a tail
    # claim, and settlement keeps version 78 at that index.
    assert step.version == 78 and step.revision == 1
    assert PRODUCTION_STEPS[77] is step
    assert [entry.name for entry in PRODUCTION_STEPS].count("ai-credit-settlement") == 1
    assert step.run is _initialize_ai_credit_settlement

    connection = _FakePostgres()
    _initialize_ai_credit_settlement(connection)
    ddl = connection.sql()
    relations = ("ai_credit_wallet", "ai_credit_reservation", "ai_credit_transaction")
    for relation in relations:
        assert f"CREATE TABLE IF NOT EXISTS {relation}" in ddl
        # Step 16's lock runs as a DO block over the names it is handed, so the
        # table appears in the relname list and the policy is the restrictive one.
        assert f"'{relation}'" in ddl
        assert "ENABLE ROW LEVEL SECURITY" in ddl
        assert "cubi_block_direct_api_clients" in ddl
        assert "USING (false) WITH CHECK (false)" in ddl
    # One REVOKE names all three, once per Supabase client role.
    revoked = "\n".join(text for text in connection.statements if text.startswith("REVOKE "))
    for role in ("anon", "authenticated"):
        assert f"REVOKE ALL PRIVILEGES ON TABLE {', '.join(relations)} FROM {role}" in revoked, role
    # The evidence layer is append-only; the wallet and the reservation are not.
    assert "AI_CREDIT_JOURNAL_APPEND_ONLY" in ddl
    assert "CREATE TRIGGER ai_credit_transaction_immutable" in ddl
    assert "BEFORE UPDATE OR DELETE ON ai_credit_transaction" in ddl
    assert "CREATE TRIGGER ai_credit_reservation" not in ddl
    # The money rules live in the schema, not only in Python.
    assert "CHECK (held_credits <= balance_credits)" in ddl
    assert "CHECK (balance_credits >= 0)" in ddl
    assert "CHECK (state IN ('reserved','settled','released','reconciling'))" in ddl
    assert "CHECK (kind IN ('reserve','charge','release','reconcile','top_up'))" in ddl
    assert "CHECK (balance_after >= 0)" in ddl
    assert "CREATE UNIQUE INDEX IF NOT EXISTS ai_credit_reservation_key_idx" in ddl
    # Nothing here reaches into a sibling family's tables.
    for foreign in ("ai_usage_ledger", "ai_credit_tariff", "ai_credit_pricing_policy",
                    "ai_credit_valuation"):
        assert foreign not in ddl
    assert ddl.count("CREATE TABLE IF NOT EXISTS") == 3
    assert "COMMIT" not in ddl
