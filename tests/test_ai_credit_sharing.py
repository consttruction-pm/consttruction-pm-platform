"""Mission 84721 §6 — a wallet owner sharing credit under caps they set.

Every policy test runs against BOTH stores (the in-memory twin and the Postgres
store through a row-set emulator), for the same reason the lifecycle suite does: a
shared-wallet rule that holds in memory and leaks on the server is a member spending
an owner's credit that the owner believed was capped.

What is pinned here maps to 84721 §6 and §9 one-for-one:

* an allocation belongs to an owner and names a member, with a per-person cap and
  daily / weekly / monthly windows, and a restriction on which services may run;
* consumption is read from the lifecycle's own reservation rows — a hold counts, a
  charge counts, a release does not — so there is no second usage ledger to drift;
* revocation is immediate, needs a reason, moves no credits, and cannot be undone by
  editing history;
* every grant, amendment and revocation leaves an append-only trail;
* a member's spend is recorded against the owner's wallet, per member and per owner,
  and no verdict implies a project permission or crosses a tenant.

The emulator applies the store's own SQL (its WHERE clauses, its CHECKs, the partial
unique index that allows one live arrangement per pair), so a guard that exists only
in the schema still has to reject. It proves the store's logic; it does not prove the
DDL parses on a real Postgres server, and nothing here claims that. There is no live
DSN in this file and no provider call.

The caps below are TEST DATA — a number an owner typed, not a price the product
ships. No credit value or tariff is installed anywhere here.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from construction_pm import ai_credit_sharing as sharing_module
from construction_pm.ai_credit_pricing import (
    CreditValuation,
    InMemoryPricingCatalog,
    ModelTariff,
    PricingPolicy,
    UnitRate,
    price_usage,
)
from construction_pm.ai_credit_settlement import (
    STATE_RELEASED,
    STATE_RECONCILING,
    STATE_RESERVED,
    STATE_SETTLED,
    InMemoryCreditSettlement,
    PostgresCreditSettlement,
)
from construction_pm.ai_credit_sharing import (
    ALLOW_ALLOCATION,
    ALLOW_OWNER_SELF,
    CHANGE_AMEND,
    CHANGE_GRANT,
    CHANGE_REVOKE,
    DENY_ALLOCATION_NOT_FOUND,
    DENY_CODES,
    DENY_DAILY_CAP,
    DENY_MONTHLY_CAP,
    DENY_REVOKED,
    DENY_SERVICE_NOT_ALLOWED,
    DENY_USAGE_UNAVAILABLE,
    DENY_WEEKLY_CAP,
    PERIODS,
    STATE_ACTIVE,
    STATE_REVOKED,
    Allocation,
    InMemoryCreditSharing,
    PostgresCreditSharing,
)

NOW = datetime(2026, 12, 31, 9, 0, tzinfo=timezone.utc)  # a Thursday
MONDAY = datetime(2026, 12, 28, 8, 0, tzinfo=timezone.utc)
PREVIOUS_MONTH = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)
TENANT = "tenant-a"
OWNER = "owner"
MEMBER = "member"
OTHER = "other-member"
SUBJECT = "xiaomi-mimo/mimo-v2.6-pro"


# --------------------------------------------------------------------------- #
# The lifecycle facts a cap is measured against.
#
# Sharing reads consumption, it does not create it. These carry exactly the
# attributes the projection (``_facts_from_reservation``) reads, so a seeded turn is
# the same fact the lifecycle would have written — and both stores see it identically.
# --------------------------------------------------------------------------- #
class _Turn:
    def __init__(
        self,
        turn_id,
        *,
        payer=OWNER,
        consumer=MEMBER,
        state=STATE_SETTLED,
        reserved="6",
        settled="6",
        released="0",
        reserved_at=NOW,
        settled_at=None,
    ):
        self.turn_id = turn_id
        self.tenant_id = TENANT
        self.payer_subject_id = payer
        self.consumer_subject_id = consumer
        self.subject = "xiaomi-mimo/mimo-v2.6-pro"
        self.state = state
        self.reserved_credits = Decimal(reserved)
        self.settled_credits = None if settled is None else Decimal(settled)
        self.released_credits = Decimal(released)
        self.reserved_at = reserved_at
        self.settled_at = settled_at


class _StubSettlement:
    """The read half of ``CreditSettlement`` — what a cap is allowed to look at.

    It offers ``reservations`` and nothing else, so the in-memory store physically
    cannot move money through it: any attempt to settle, refund or open a wallet is an
    ``AttributeError`` in the test rather than a silent pass.
    """

    def __init__(self, turns=()):
        self.turns = list(turns)
        self.calls: list = []

    def reservations(
        self, tenant_id, *, payer_subject_id="", consumer_subject_id="", state="", limit=100
    ):
        self.calls.append("reservations")
        rows = [
            turn for turn in self.turns
            if (not payer_subject_id or turn.payer_subject_id == payer_subject_id)
            and (not consumer_subject_id or turn.consumer_subject_id == consumer_subject_id)
            and (not state or turn.state == state)
        ]
        return rows[: max(1, int(limit))]


# --------------------------------------------------------------------------- #
# The row-set emulator behind the durable store.
# --------------------------------------------------------------------------- #
_CANONIC = re.compile(r"\s+")
_INSERT = re.compile(r"^INSERT INTO (\w+) \((.*?)\) VALUES \((.*?)\)( ON CONFLICT.*)?$")
_ASSIGN = re.compile(r"^(\w+) = %s$")
_SIMPLE = re.compile(r"^(\w+) = %s$")
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _canon(term):
    term = re.sub(r"(>=|<=|=)", r" \1 ", term)
    return " ".join(term.split())


def _num(value):
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _sort_key(value):
    if value is None:
        return _EPOCH
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    return value


class _Rows:
    def __init__(self, rows=(), rowcount=0):
        self._rows = [row if isinstance(row, tuple) else (row,) for row in rows]
        self.rowcount = rowcount

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class _FakeSQL:
    """Applies the sharing store's own SQL over plain row dicts.

    Understands the shapes it emits: DDL text, ``INSERT ... ON CONFLICT DO NOTHING``,
    an all-assignment ``UPDATE`` with ``rowcount``, and a ``SELECT`` with WHERE /
    ORDER BY / LIMIT. The schema rules it creates are enforced too — the caps'
    ``CHECK``s, the state vocabulary, and the partial unique index that allows one
    *active* arrangement per owner/member pair — because a store bug must surface
    here the way it would on a server.
    """

    _DDL = ("CREATE ", "REVOKE ", "ALTER TABLE", "DO ", "DROP ", "COMMENT ")
    _PRIMARY = {
        "ai_credit_allocation": ("allocation_id",),
        "ai_credit_allocation_audit": ("change_id",),
        "ai_credit_reservation": ("tenant_id", "turn_id"),
        "ai_credit_wallet": ("tenant_id", "subject_id"),
    }

    def __init__(self):
        self.ddl = []
        self.statements = []
        self.rows = {
            "ai_credit_allocation": [],
            "ai_credit_allocation_audit": [],
            "ai_credit_reservation": [],
            "ai_credit_wallet": [],
        }

    # -- test verbs -----------------------------------------------------------
    def seed_reservation(self, turn):
        self.rows["ai_credit_reservation"].append(
            {
                "turn_id": turn.turn_id,
                "tenant_id": turn.tenant_id,
                "payer_subject_id": turn.payer_subject_id,
                "consumer_subject_id": turn.consumer_subject_id,
                "state": turn.state,
                "reserved_credits": turn.reserved_credits,
                "settled_credits": turn.settled_credits,
                "released_credits": turn.released_credits,
                "reserved_at": turn.reserved_at,
                "settled_at": turn.settled_at,
            }
        )

    def sql(self):
        return "\n".join(self.ddl)

    def writes(self):
        return [text for text in self.statements if text.startswith(("INSERT ", "UPDATE "))]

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

    def _insert(self, norm, params):
        match = _INSERT.match(norm)
        assert match, norm
        table, columns, holders = match.group(1), match.group(2).split(", "), match.group(3).split(", ")
        assert len(columns) == len(holders), (table, len(columns), len(holders))
        row = {}
        cursor = 0
        for column, holder in zip(columns, holders):
            if holder == "%s":
                row[column] = params[cursor]
                cursor += 1
            else:
                row[column] = int(holder) if holder.lstrip("-").isdigit() else holder
        self._check(table, row)
        clash = any(
            tuple(existing[name] for name in self._PRIMARY[table])
            == tuple(row[name] for name in self._PRIMARY[table])
            for existing in self.rows[table]
        )
        if clash:
            if match.group(4):
                return _Rows()  # ON CONFLICT DO NOTHING
            raise AssertionError(f"duplicate key value on {table}")
        if table == "ai_credit_allocation":
            self._check_live_unique(row)
        self.rows[table].append(row)
        return _Rows(rowcount=1)

    def _check(self, table, row):
        if table != "ai_credit_allocation":
            return
        if row["state"] not in ("active", "revoked"):
            raise AssertionError("ai_credit_allocation CHECK (state IN (...))")
        for column in ("daily_credits", "weekly_credits", "monthly_credits"):
            value = row.get(column)
            if value is not None and _num(value) < 0:
                raise AssertionError(f"ai_credit_allocation CHECK ({column} >= 0)")
        if int(row.get("version", 1)) < 1:
            raise AssertionError("ai_credit_allocation CHECK (version >= 1)")

    def _check_live_unique(self, row, exclude=None):
        if row["state"] != "active":
            return
        for existing in self.rows["ai_credit_allocation"]:
            if existing is exclude or existing["state"] != "active":
                continue
            if (
                existing["tenant_id"] == row["tenant_id"]
                and existing["owner_subject_id"] == row["owner_subject_id"]
                and existing["member_subject_id"] == row["member_subject_id"]
            ):
                raise AssertionError("duplicate key value on ai_credit_allocation_live_idx")

    def _where(self, terms, params, row):
        cursor = 0
        for term in (_canon(item) for item in terms):
            simple = _SIMPLE.match(term)
            assert simple, term
            column = simple.group(1)
            wanted = params[cursor]
            cursor += 1
            if str(row.get(column)) != str(wanted):
                return False
        return True

    def _update(self, norm, params):
        table, rest = norm[len("UPDATE "):].split(" SET ", 1)
        set_part, where_part = rest.split(" WHERE ", 1)
        columns = [_ASSIGN.match(_canon(item)).group(1) for item in set_part.split(", ")]
        assert all(columns), set_part
        values = list(params[: len(columns)])
        terms = where_part.split(" AND ")
        updated = 0
        for row in self.rows[table]:
            if not self._where(terms, params[len(columns):], row):
                continue
            candidate = dict(row)
            candidate.update(zip(columns, values))
            self._check(table, candidate)
            if table == "ai_credit_allocation":
                # The live index is deferrable-free: two active rows for one pair is
                # an error at the statement, not a later surprise. The row being
                # updated does not collide with itself.
                self._check_live_unique(candidate, exclude=row)
            row.update(candidate)
            updated += 1
        return _Rows(rowcount=updated)

    def _select(self, norm, params):
        select_part, rest = norm[len("SELECT "):].split(" FROM ", 1)
        if rest.startswith("pg_roles"):
            # A Supabase-shaped deployment has both client roles, so the hardening
            # must revoke from them rather than silently skipping the lock.
            return _Rows([("anon",), ("authenticated",)])
        assert " WHERE " in rest, norm
        table, tail = rest.split(" WHERE ", 1)
        order_by = ""
        limit = None
        if " ORDER BY " in tail:
            tail, order_by = tail.split(" ORDER BY ", 1)
        for holder in (order_by, tail):
            if " LIMIT " in holder:
                head, limit_at = holder.split(" LIMIT ", 1)
                limit = params[-1] if limit_at.strip() == "%s" else int(limit_at)
                if holder is order_by:
                    order_by = head
                else:
                    tail = head
        columns = [name.strip() for name in select_part.split(", ")]
        matched = [row for row in self.rows[table] if self._where(tail.split(" AND "), params, row)]
        for column in reversed([name.strip() for name in order_by.split(",") if name.strip()]):
            matched.sort(key=lambda row: _sort_key(row.get(column)))
        if limit is not None:
            matched = matched[: int(limit)]
        return _Rows([tuple(row.get(name) for name in columns) for row in matched])


# --------------------------------------------------------------------------- #
# Both stores behind one harness, so a policy answer cannot depend on which one is
# mounted.
# --------------------------------------------------------------------------- #
class _Memory:
    kind = "memory"

    def __init__(self):
        self.settlement = _StubSettlement()
        self.sharing = InMemoryCreditSharing(self.settlement)

    def seed(self, *turns):
        self.settlement.turns.extend(turns)

    def money_statements(self):
        # The stub only offers the read, so anything the store asked it for beyond
        # "which turns are there" would already have raised. The log is the proof.
        return [call for call in self.settlement.calls if call != "reservations"]

    def statements(self):
        return []


class _Durable:
    kind = "postgres"

    def __init__(self):
        self.connection = _FakeSQL()
        self.sharing = PostgresCreditSharing(self.connection)
        self.sharing.initialize()

    def seed(self, *turns):
        for turn in turns:
            self.connection.seed_reservation(turn)

    def money_statements(self):
        return [
            text for text in self.connection.writes()
            if "ai_credit_wallet" in text
            or "ai_credit_reservation" in text
            or "ai_credit_transaction" in text
        ]

    def statements(self):
        return list(self.connection.statements)


@pytest.fixture(params=("memory", "postgres"))
def store(request):
    return _Memory() if request.param == "memory" else _Durable()


def _grant(store, *, owner=OWNER, member=MEMBER, daily=None, weekly=None, monthly=None,
           services=(), restrict=False, note="", actor="owner", tenant=TENANT):
    return store.sharing.grant(
        tenant,
        owner_subject_id=owner,
        member_subject_id=member,
        created_by=actor,
        daily_credits=daily,
        weekly_credits=weekly,
        monthly_credits=monthly,
        allowed_service_ids=services,
        restrict_services=restrict,
        note=note,
        as_of=NOW,
    )


def _ask(store, *, credits="1", owner=OWNER, member=MEMBER, service="", allocation_id="",
         tenant=TENANT, at=NOW):
    return store.sharing.authorize(
        tenant,
        owner_subject_id=owner,
        member_subject_id=member,
        credits=credits,
        service_id=service,
        allocation_id=allocation_id,
        as_of=at,
    )


def _counted(decision, period="daily"):
    return decision.usage[period].counted_credits


# -- the allocation is the owner's decision, recorded --------------------------------

def test_a_grant_names_the_owner_the_member_and_every_cap(store):
    allocation = _grant(store, daily="10", weekly="30", monthly="100", note="design desk")
    assert allocation.state == STATE_ACTIVE and allocation.version == 1
    assert allocation.owner_subject_id == OWNER and allocation.member_subject_id == MEMBER
    assert allocation.cap_view() == {
        "daily": "10.000000", "weekly": "30.000000", "monthly": "100.000000"
    }
    assert allocation.note == "design desk"
    stored = store.sharing.allocation(TENANT, allocation.allocation_id)
    assert stored is not None and stored.caps == allocation.caps
    assert [row.action for row in store.sharing.history(TENANT, allocation.allocation_id)] == [
        CHANGE_GRANT
    ]


def test_an_owner_cannot_allocate_their_own_wallet_to_themselves(store):
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_SELF_ALLOCATION"):
        _grant(store, member=OWNER)


def test_a_missing_identity_is_refused_rather_than_stored(store):
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_IDENTITY_REQUIRED"):
        _grant(store, member="")
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_IDENTITY_REQUIRED"):
        _ask(store, member="")


def test_a_negative_cap_is_refused_before_anything_is_written(store):
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_CAP_NEGATIVE"):
        _grant(store, daily="-1")
    assert store.sharing.allocations(TENANT) == ()


def test_an_allocation_never_carries_a_cost_or_a_project_fact(store):
    # 84721 §6: shared credit implies no project access, and §2 keeps a supplier
    # price out of anything a customer reads.
    allocation = _grant(store, daily="10")
    view = allocation.customer_view()
    assert set(view) == {
        "contract_version", "allocation_id", "owner_subject_id", "member_subject_id",
        "state", "caps", "service_restriction", "service_attribution", "note",
        "created_by", "created_at", "updated_at", "revoked_at", "revoke_reason", "version",
    }
    flat = str(view).lower()
    for banned in ("project", "role", "entitlement", "provider_cost", "usd", "margin", "tarriff"):
        assert banned not in flat, banned


def test_restricting_services_without_naming_one_is_refused_but_a_zero_cap_is_not(store):
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_SERVICE_RESTRICTION_EMPTY"):
        _grant(store, services=(), restrict=True)
    frozen = _grant(store, daily="0")
    assert _ask(store, credits="0.000001").reason_code == DENY_DAILY_CAP


# -- one live arrangement per pair ---------------------------------------------------

def test_a_second_grant_for_the_same_pair_moves_the_caps_instead_of_stacking(store):
    first = _grant(store, daily="10")
    second = _grant(store, daily="25")
    assert second.allocation_id == first.allocation_id
    assert second.version == 2 and second.cap_for("daily") == Decimal("25.000000")
    assert len(store.sharing.allocations(TENANT)) == 1
    actions = [row.action for row in store.sharing.history(TENANT, first.allocation_id)]
    assert actions == [CHANGE_GRANT, CHANGE_AMEND]


def test_an_identical_re_grant_is_a_replay_that_writes_no_history(store):
    allocation = _grant(store, daily="10", weekly="30")
    before = list(store.sharing.history(TENANT, allocation.allocation_id))
    again = _grant(store, daily="10", weekly="30")
    assert again.version == allocation.version
    assert list(store.sharing.history(TENANT, allocation.allocation_id)) == before


def test_two_owners_sharing_with_one_member_are_separate_policies(store):
    mine = _grant(store, owner=OWNER, member=MEMBER, daily="10")
    theirs = _grant(store, owner="second-owner", member=MEMBER, daily="10")
    assert mine.allocation_id != theirs.allocation_id
    store.seed(_Turn("t-1", payer=OWNER, settled="9", reserved="9"))
    assert _ask(store, owner=OWNER, credits="2").reason_code == DENY_DAILY_CAP
    assert _ask(store, owner="second-owner", credits="2").reason_code == ALLOW_ALLOCATION


# -- the caps, measured against real turns -------------------------------------------

def test_a_member_with_no_allocation_cannot_charge_the_wallet(store):
    assert _ask(store, credits="1").reason_code == DENY_ALLOCATION_NOT_FOUND


def test_an_owner_paying_for_themselves_needs_no_allocation(store):
    store.seed(_Turn("t-1", payer=OWNER, consumer=OWNER, settled="40", reserved="40"))
    decision = _ask(store, owner=OWNER, member=OWNER, credits="500")
    assert decision.allowed and decision.reason_code == ALLOW_OWNER_SELF
    assert _counted(decision) == Decimal("40.000000")


def test_a_daily_cap_blocks_only_once_the_window_is_full(store):
    _grant(store, daily="10")
    assert _ask(store, credits="10").reason_code == ALLOW_ALLOCATION  # exactly the cap
    store.seed(_Turn("t-1", settled="4", reserved="4"))
    assert _ask(store, credits="6").reason_code == ALLOW_ALLOCATION
    assert _ask(store, credits="6.000001").reason_code == DENY_DAILY_CAP


def test_a_hold_still_open_uses_the_cap_before_any_answer_arrives(store):
    # §9 "concurrent consumption cannot exceed the balance": a turn in flight has to
    # consume headroom, or two members each start a turn the cap cannot pay for.
    _grant(store, daily="10")
    store.seed(_Turn("t-1", state=STATE_RESERVED, settled=None, reserved="7"))
    decision = _ask(store, credits="4")
    assert decision.reason_code == DENY_DAILY_CAP
    assert _counted(decision) == Decimal("7.000000")
    assert decision.usage["daily"].held_credits == Decimal("7.000000")
    assert _ask(store, credits="3").reason_code == ALLOW_ALLOCATION


def test_a_reconciling_turn_keeps_consuming_the_cap_until_it_is_resolved(store):
    _grant(store, daily="10")
    store.seed(_Turn("t-1", state=STATE_RECONCILING, settled=None, reserved="10"))
    assert _ask(store, credits="0.000001").reason_code == DENY_DAILY_CAP


def test_a_released_turn_counts_as_activity_but_charges_nothing(store):
    _grant(store, daily="10")
    store.seed(
        _Turn("t-1", state=STATE_RELEASED, settled=None, reserved="9", released="9")
    )
    decision = _ask(store, credits="10")
    assert decision.allowed and decision.turns_counted == 1
    assert _counted(decision) == Decimal("0.000000")


def test_the_daily_window_is_the_utc_calendar_day(store):
    # A turn belongs to the calendar day its own moment falls in, so a statement about
    # Wednesday is not changed by Thursday's spend and a cap is a day an owner can
    # point at rather than the last 24 hours.
    _grant(store, daily="10")
    store.seed(_Turn("t-1", settled="8", reserved="8", reserved_at=NOW))
    assert _ask(store, credits="3").reason_code == DENY_DAILY_CAP
    assert _ask(store, credits="3", at=NOW + timedelta(hours=16)).reason_code == (
        ALLOW_ALLOCATION  # 2027-01-01 01:00 UTC: a different calendar day
    )
    assert _ask(store, credits="3", at=NOW - timedelta(hours=10)).reason_code == (
        ALLOW_ALLOCATION  # 2026-12-30 23:00 UTC: the day before
    )
    assert _counted(_ask(store, credits="3", at=NOW - timedelta(hours=10))) == (
        Decimal("0.000000")
    )


def test_the_weekly_window_is_the_iso_week_from_monday(store):
    _grant(store, weekly="10")
    store.seed(_Turn("t-1", settled="9", reserved="9", reserved_at=MONDAY))
    assert _ask(store, credits="2").reason_code == DENY_WEEKLY_CAP  # same week, Thursday
    assert _ask(store, credits="2", at=NOW + timedelta(days=4)).reason_code == ALLOW_ALLOCATION


def test_the_monthly_window_is_the_calendar_month(store):
    _grant(store, monthly="10")
    store.seed(_Turn("t-1", settled="9", reserved="9", reserved_at=PREVIOUS_MONTH))
    assert _ask(store, credits="2").reason_code == ALLOW_ALLOCATION  # December is clean
    assert _ask(store, credits="2", at=PREVIOUS_MONTH + timedelta(minutes=30)).reason_code == (
        DENY_MONTHLY_CAP  # still inside November
    )


def test_an_uncapped_window_never_blocks_however_big_the_spread(store):
    _grant(store, daily=None, weekly=None, monthly=None)
    store.seed(_Turn("t-1", settled="9999", reserved="9999"))
    decision = _ask(store, credits="5000")
    assert decision.allowed
    assert decision.usage["daily"].remaining_credits is None


def test_the_tightest_window_names_the_period_that_denied(store):
    _grant(store, daily="50", weekly="10", monthly="100")
    store.seed(_Turn("t-1", settled="9", reserved="9", reserved_at=MONDAY))
    decision = _ask(store, credits="2")
    assert decision.reason_code == DENY_WEEKLY_CAP
    # Monday's turn is not today's spend, so today has its full headroom left, while
    # the week it falls in has one credit of it left. Each period reports its own
    # window rather than a copy of whichever one denied.
    assert decision.usage["daily"].counted_credits == Decimal("0.000000")
    assert decision.usage["daily"].remaining_credits == Decimal("50.000000")
    assert decision.usage["weekly"].counted_credits == Decimal("9.000000")
    assert decision.usage["weekly"].remaining_credits == Decimal("1.000000")
    assert decision.usage["monthly"].remaining_credits == Decimal("91.000000")


def test_a_denial_carries_the_cap_the_charge_and_the_hold_that_caused_it(store):
    _grant(store, daily="10")
    store.seed(
        _Turn("t-1", settled="4", reserved="4"),
        _Turn("t-2", state=STATE_RESERVED, settled=None, reserved="3"),
    )
    decision = _ask(store, credits="5")
    assert decision.reason_code == DENY_DAILY_CAP
    assert decision.usage["daily"].cap_credits == Decimal("10.000000")
    assert decision.usage["daily"].settled_credits == Decimal("4.000000")
    assert decision.usage["daily"].held_credits == Decimal("3.000000")
    assert decision.usage["daily"].remaining_credits == Decimal("3.000000")


def test_another_owner_paying_for_the_same_member_does_not_fill_this_cap(store):
    _grant(store, owner=OWNER, member=MEMBER, daily="10")
    store.seed(_Turn("t-1", payer="second-owner", settled="50", reserved="50"))
    assert _ask(store, credits="10").reason_code == ALLOW_ALLOCATION


def test_the_same_member_under_two_names_is_two_policies(store):
    # Caps are per (owner, member), never global per member: a second subject id is a
    # different consumer, and reading it as the same person would over-count.
    _grant(store, member=MEMBER, daily="10")
    store.seed(_Turn("t-1", consumer=OTHER, settled="50", reserved="50"))
    assert _ask(store, member=MEMBER, credits="10").reason_code == ALLOW_ALLOCATION
    assert _ask(store, member=OTHER, credits="1").reason_code == DENY_ALLOCATION_NOT_FOUND


# -- which services the leave covers -------------------------------------------------

def test_a_service_restriction_denies_other_services_by_name(store):
    _grant(store, daily="10", services=("site-report",), restrict=True)
    assert _ask(store, service="site-report").reason_code == ALLOW_ALLOCATION
    decision = _ask(store, service="engineering-export")
    assert decision.reason_code == DENY_SERVICE_NOT_ALLOWED
    assert decision.reason_code in DENY_CODES


def test_an_unrestricted_allocation_covers_every_service(store):
    _grant(store, daily="10")
    assert _ask(store, service="anything-at-all").reason_code == ALLOW_ALLOCATION


def test_the_restriction_is_renamed_by_an_amendment_and_the_history_says_so(store):
    allocation = _grant(store, daily="10", services=("site-report",), restrict=True)
    store.sharing.amend(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="widened",
        allowed_service_ids=["site-report", "engineering-export"], as_of=NOW,
    )
    assert _ask(store, service="engineering-export").reason_code == ALLOW_ALLOCATION
    last = store.sharing.history(TENANT, allocation.allocation_id)[-1]
    assert last.action == CHANGE_AMEND and "engineering-export" in str(last.changes)


def test_history_admits_that_a_turn_records_no_service_id(store):
    # Stated gap: the lifecycle row has no service column, so per-service history is
    # not derivable and the projections say so instead of inventing numbers.
    allocation = _grant(store, daily="10")
    assert allocation.customer_view()["service_attribution"] == "not-recorded-on-the-turn"
    assert _ask(store).as_dict()["service_attribution"] == "not-recorded-on-the-turn"
    assert store.sharing.member_usage(TENANT)["service_attribution"] == "not-recorded-on-the-turn"


# -- cutting the leave off ----------------------------------------------------------

def test_revocation_stops_the_next_request_immediately(store):
    allocation = _grant(store, daily="100")
    assert _ask(store, credits="5").allowed
    revoked = store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="off the team",
        as_of=NOW,
    )
    assert revoked.state == STATE_REVOKED and revoked.revoke_reason == "off the team"
    decision = _ask(store, credits="5")
    assert decision.allowed is False and decision.reason_code == DENY_REVOKED


def test_a_revocation_without_a_reason_is_refused(store):
    allocation = _grant(store, daily="10")
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_REASON_REQUIRED"):
        store.sharing.revoke(
            TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="   "
        )
    assert store.sharing.allocation(TENANT, allocation.allocation_id).state == STATE_ACTIVE


def test_an_anonymous_policy_write_is_refused(store):
    # §6's history is the whole point of the trail, so none of the three writers will
    # record a change that cannot say who made it.
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_ACTOR_REQUIRED"):
        _grant(store, actor="  ")
    allocation = _grant(store, daily="10")
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_ACTOR_REQUIRED"):
        store.sharing.amend(TENANT, allocation.allocation_id, daily_credits="20")
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_ACTOR_REQUIRED"):
        store.sharing.revoke(TENANT, allocation.allocation_id, reason="paused")
    assert store.sharing.allocation(TENANT, allocation.allocation_id).version == 1
    assert [row.action for row in store.sharing.history(TENANT, allocation.allocation_id)] == [
        CHANGE_GRANT
    ]


def test_a_second_revocation_replays_and_keeps_the_first_record(store):
    allocation = _grant(store, daily="10")
    first = store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="paused", as_of=NOW
    )
    again = store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id="someone-else", reason="again",
        as_of=NOW + timedelta(hours=1),
    )
    assert again.version == first.version and again.revoke_reason == "paused"
    actions = [row.action for row in store.sharing.history(TENANT, allocation.allocation_id)]
    assert actions == [CHANGE_GRANT, CHANGE_REVOKE]


def test_a_revoked_allocation_is_history_and_cannot_be_amended(store):
    allocation = _grant(store, daily="10")
    store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="paused", as_of=NOW
    )
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_REVOKED_IMMUTABLE"):
        store.sharing.amend(
            TENANT, allocation.allocation_id, actor_subject_id=OWNER, daily_credits="99"
        )


def test_an_explicitly_named_revoked_allocation_names_revoked_not_missing(store):
    allocation = _grant(store, daily="10")
    store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="paused", as_of=NOW
    )
    assert _ask(store, allocation_id=allocation.allocation_id).reason_code == DENY_REVOKED


def test_a_borrowed_allocation_id_is_not_this_members_permission(store):
    allocation = _grant(store, member=MEMBER, daily="100")
    decision = _ask(store, member=OTHER, allocation_id=allocation.allocation_id, credits="1")
    assert decision.allowed is False
    assert decision.reason_code == DENY_ALLOCATION_NOT_FOUND


def test_a_revoked_member_asks_are_answered_as_revoked_not_absent(store):
    allocation = _grant(store, daily="10")
    store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="paused", as_of=NOW
    )
    assert _ask(store, credits="1").reason_code == DENY_REVOKED


# -- the trail ----------------------------------------------------------------------

def test_the_trail_tells_the_whole_story_in_order(store):
    allocation = _grant(store, daily="10", weekly="30")
    store.sharing.amend(
        TENANT, allocation.allocation_id, actor_subject_id="admin", reason="incident",
        daily_credits="20", as_of=NOW + timedelta(hours=1),
    )
    store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id="admin", reason="off the team",
        as_of=NOW + timedelta(hours=2),
    )
    rows = store.sharing.history(TENANT, allocation.allocation_id)
    assert [row.action for row in rows] == [CHANGE_GRANT, CHANGE_AMEND, CHANGE_REVOKE]
    assert [row.version_after for row in rows] == [1, 2, 3]
    assert [row.actor_subject_id for row in rows] == ["owner", "admin", "admin"]
    assert rows[2].reason == "off the team"
    assert "daily_credits: 10.000000 -> 20.000000" in rows[1].changes
    assert "state: active -> revoked" in rows[2].changes


def test_removing_a_cap_is_recorded_as_removal_not_as_zero(store):
    allocation = _grant(store, daily="10", weekly="30")
    amended = store.sharing.amend(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="trust",
        daily_credits=None, as_of=NOW,
    )
    assert amended.cap_for("daily") is None
    assert amended.cap_for("weekly") == Decimal("30.000000")
    row = store.sharing.history(TENANT, allocation.allocation_id)[-1]
    assert "daily_credits: 10.000000 -> none" in row.changes
    assert "weekly" not in str(row.changes)


def test_asking_about_a_cap_writes_nothing_anywhere(store):
    allocation = _grant(store, daily="10")
    before = list(store.sharing.history(TENANT, allocation.allocation_id))
    _ask(store, credits="99")
    _ask(store, credits="1")
    assert list(store.sharing.history(TENANT, allocation.allocation_id)) == before
    assert store.sharing.allocation(TENANT, allocation.allocation_id).version == 1


def test_a_write_that_the_readback_cannot_confirm_is_an_error_not_a_hope(store):
    # The durable store verifies its own write landed. Silently losing a revocation
    # would leave a member charging a wallet the owner believed was closed.
    durable = _Durable()
    allocation = _grant(durable, daily="10")
    durable.connection.rows["ai_credit_allocation"] = []
    with pytest.raises(ValueError, match="AI_CREDIT_SHARE_ALLOCATION_NOT_FOUND"):
        durable.sharing.revoke(
            TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="gone", as_of=NOW
        )


# -- who consumed what ---------------------------------------------------------------

def test_member_usage_reports_each_member_independently_and_credits_the_owner(store):
    _grant(store, member=MEMBER, daily="10")
    _grant(store, member=OTHER, daily="10")
    store.seed(
        _Turn("t-1", consumer=MEMBER, settled="4", reserved="4"),
        _Turn("t-2", consumer=MEMBER, state=STATE_RESERVED, settled=None, reserved="3"),
        _Turn("t-3", consumer=OTHER, settled="7", reserved="7"),
    )
    report = store.sharing.member_usage(TENANT, owner_subject_id=OWNER, as_of=NOW)
    rows = {row["member_subject_id"]: row for row in report["rows"]}
    assert rows[MEMBER]["settled_credits"] == "4.000000"
    assert rows[MEMBER]["held_credits"] == "3.000000"
    assert rows[MEMBER]["owner_subject_id"] == OWNER and rows[MEMBER]["owner_paid"] is True
    assert rows[OTHER]["settled_credits"] == "7.000000"
    assert report["total_settled_credits"] == "11.000000"
    assert report["members"] == 2


def test_member_usage_excludes_turns_outside_the_window(store):
    _grant(store, daily="10")
    store.seed(
        _Turn("t-1", settled="4", reserved="4"),
        _Turn("t-2", settled="5", reserved="5", reserved_at=PREVIOUS_MONTH),
    )
    report = store.sharing.member_usage(
        TENANT, owner_subject_id=OWNER, since=NOW - timedelta(days=1), until=NOW, as_of=NOW
    )
    assert report["total_settled_credits"] == "4.000000"
    assert report["rows"][0]["turns"] == 1


def test_member_usage_shows_the_cap_that_was_in_force_then_renamed(store):
    allocation = _grant(store, daily="10")
    store.seed(_Turn("t-1", settled="4", reserved="4"))
    store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="paused", as_of=NOW
    )
    row = store.sharing.member_usage(TENANT, as_of=NOW)["rows"][0]
    assert row["allocation_id"] == allocation.allocation_id
    assert row["allocation_state"] == STATE_REVOKED
    assert row["caps"]["daily"] == "10.000000"


def test_an_unknown_member_shows_no_rows_rather_than_a_zero_confabulation(store):
    _grant(store, member=MEMBER, daily="10")
    report = store.sharing.member_usage(TENANT, member_subject_id="nobody", as_of=NOW)
    assert report["rows"] == [] and report["members"] == 0


# -- isolation, and the absence of a second ledger -----------------------------------

def test_another_tenant_sees_neither_the_allocation_nor_its_history(store):
    allocation = _grant(store, daily="10")
    assert store.sharing.allocation("tenant-b", allocation.allocation_id) is None
    assert store.sharing.allocations("tenant-b") == ()
    assert store.sharing.history("tenant-b", allocation.allocation_id) == ()
    assert _ask(store, credits="1", tenant="tenant-b").reason_code == (
        DENY_ALLOCATION_NOT_FOUND
    )


def test_reading_another_tenant_s_rows_cannot_happen_by_omission(store):
    _grant(store, member=MEMBER, daily="10")
    other = _grant_for_other_tenant(store)
    listed = store.sharing.allocations("tenant-b")
    assert [row.allocation_id for row in listed] == [other.allocation_id]


def _grant_for_other_tenant(store):
    return _grant(store, tenant="tenant-b", member=MEMBER, daily="5", actor="b-owner")


def test_the_policy_store_never_writes_money_or_usage(store):
    # Sharing may only touch its own two relations. Consumption is read from the
    # lifecycle's table and never written, which is how §1's one-unit rule survives a
    # second feature wanting a second balance.
    allocation = _grant(store, daily="10")
    store.seed(_Turn("t-1", settled="4", reserved="4"))
    store.sharing.amend(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, daily_credits="20",
        as_of=NOW,
    )
    store.sharing.revoke(
        TENANT, allocation.allocation_id, actor_subject_id=OWNER, reason="paused", as_of=NOW
    )
    _ask(store, credits="1")
    assert store.money_statements() == []
    assert not any("ai_credit_usage" in text for text in store.statements())
    assert store.sharing.allocation(TENANT, allocation.allocation_id).state == (
        STATE_REVOKED
    )


def test_a_usage_read_that_hits_its_limit_denies_instead_of_counting_a_prefix(monkeypatch):
    # A cap measured over a truncated read is a guess: if the pair has more turns than
    # the read returned, the numbers reported would be a prefix of the truth and would
    # understate the spend. Both stores have to say "cannot measure" instead.
    monkeypatch.setattr(sharing_module, "USAGE_ROW_LIMIT", 2)
    for harness in (_Memory(), _Durable()):
        harness.sharing.grant(
            TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER,
            monthly_credits="100", created_by=OWNER, as_of=NOW,
        )
        harness.seed(
            _Turn("t-1", settled="1", reserved="1"),
            _Turn("t-2", settled="1", reserved="1"),
        )
        decision = _ask(harness, credits="1")
        assert decision.reason_code == DENY_USAGE_UNAVAILABLE, harness.kind


def test_a_cap_without_any_lifecycle_attached_denies_rather_than_assuming_zero():
    # A memory fallback is not accounting: without a lifecycle there is no window to
    # measure, and "unknown" must never read as "free".
    sharing = InMemoryCreditSharing(None)
    sharing.grant(
        TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, daily_credits="10",
        created_by=OWNER, as_of=NOW,
    )
    decision = sharing.authorize(
        TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, credits="1", as_of=NOW
    )
    assert decision.allowed is False and decision.reason_code == DENY_USAGE_UNAVAILABLE
    # The statement says the same thing the gate does: the window was not measurable,
    # which is not the same as nobody having spent anything.
    assert sharing.member_usage(TENANT)["usage_truncated"] is True


# -- the two stores, one answer ------------------------------------------------------

def test_both_stores_answer_the_same_policy_question():
    memory, durable = _Memory(), _Durable()
    for harness in (memory, durable):
        harness.seed(
            _Turn("t-1", settled="4", reserved="4"),
            _Turn("t-2", state=STATE_RESERVED, settled=None, reserved="3"),
        )
        allocation = _grant(harness, daily="10", weekly="12", monthly=None)
        decision = _ask(harness, credits="4")
        assert decision.reason_code == DENY_DAILY_CAP, harness.kind
        assert _counted(decision) == Decimal("7.000000"), harness.kind
        assert decision.usage["weekly"].counted_credits == Decimal("7.000000")
        assert decision.usage["monthly"].remaining_credits is None
        assert decision.allocation_id == "" and decision.turns_counted == 2
        amended = harness.sharing.amend(
            TENANT, allocation.allocation_id, actor_subject_id=OWNER, daily_credits="11",
            as_of=NOW,
        )
        assert amended.cap_for("daily") == Decimal("11.000000"), harness.kind
        assert _ask(harness, credits="4").reason_code == ALLOW_ALLOCATION, harness.kind


def test_the_decision_projection_stays_a_credit_verdict_not_an_access_grant(store):
    _grant(store, daily="10")
    view = _ask(store, credits="1").customer_view()
    assert set(view) == {
        "contract_version", "allowed", "reason_code", "member_subject_id",
        "owner_subject_id", "service_id", "requested_credits", "caps",
    }
    assert not any(key in str(view).lower() for key in ("project", "role", "entitlement"))


# -- against the real lifecycle ------------------------------------------------------

def _catalog():
    """A tariff and a valuation, both TEST DATA — the product ships neither.

    They exist so a turn can be priced and settled through the real lifecycle, which is
    the only way to show a cap counts the lifecycle's own numbers rather than a copy.
    """
    return InMemoryPricingCatalog(
        (ModelTariff(
            tariff_version="test-tariff",
            provider_id="xiaomi-mimo",
            model_id="mimo-v2.6-pro",
            rates=(UnitRate("prompt_tokens", Decimal("0.5"), 1_000_000),
                   UnitRate("completion_tokens", Decimal("1.5"), 1_000_000)),
            valid_from=NOW,
        ),),
        policy=PricingPolicy(),
        valuation=CreditValuation(
            credits_per_toman=Decimal("0.01"), valuation_version="test-valuation"
        ),
    )


def test_a_reserve_then_settle_consumes_the_cap_exactly_once():
    # The lifecycle stamps a turn with the moment it actually happened, so this test
    # asks the cap at the real current time too: mixing a fixed ``as_of`` with a
    # wall-clock turn would compare a window against a moment outside it.
    settlement = InMemoryCreditSettlement()
    settlement.open_wallet(TENANT, OWNER)
    settlement.top_up(TENANT, OWNER, credits="100", reference="package")
    sharing = InMemoryCreditSharing(settlement)
    sharing.grant(
        TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, daily_credits="10",
        created_by=OWNER,
    )
    catalog = _catalog()
    quote = price_usage(
        catalog, SUBJECT, {"prompt_tokens": 1000, "completion_tokens": 500}, as_of=NOW
    )
    hold = settlement.reserve(
        turn_id="turn-1", tenant_id=TENANT, subject=SUBJECT, quote=quote,
        idempotency_key="req-1", payer_subject_id=OWNER, consumer_subject_id=MEMBER,
    )
    assert hold.replayed is False
    holding = settlement.wallet(TENANT, OWNER)
    assert holding.balance_credits == Decimal("100.000000")  # a hold spends nothing
    assert holding.held_credits == hold.reservation.reserved_credits

    during = sharing.authorize(
        TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, credits="1"
    )
    # The hold is the consumption until the answer exists: counting nothing would let a
    # second member start a turn the owner's day cannot pay for.
    assert during.usage["daily"].held_credits == hold.reservation.reserved_credits
    assert during.usage["daily"].settled_credits == Decimal("0.000000")

    settlement.settle(
        TENANT, "turn-1", catalog=catalog,
        usage={"prompt_tokens": 1200, "completion_tokens": 300},
    )
    done = settlement.get(TENANT, "turn-1")
    after = sharing.authorize(
        TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, credits="1"
    )
    # After settlement the charge replaces the hold — never both, which would bill the
    # member's cap twice for one answer.
    assert done.state == STATE_SETTLED
    assert after.usage["daily"].held_credits == Decimal("0.000000")
    assert after.usage["daily"].settled_credits == done.settled_credits
    assert after.turns_counted == 1

    wallet = settlement.wallet(TENANT, OWNER)
    assert wallet.held_credits == Decimal("0.000000")
    assert wallet.balance_credits == Decimal("100.000000") - done.settled_credits
    assert settlement.reconcile_wallet(TENANT, OWNER)["matches"] is True
    row = sharing.member_usage(TENANT, owner_subject_id=OWNER)["rows"][0]
    assert row["member_subject_id"] == MEMBER
    assert row["owner_paid"] is True
    assert row["settled_credits"] == str(done.settled_credits)


def test_reading_a_cap_leaves_a_funded_wallet_exactly_as_it_was():
    settlement = InMemoryCreditSettlement()
    settlement.open_wallet(TENANT, OWNER)
    settlement.top_up(TENANT, OWNER, credits="50", reference="package")
    sharing = InMemoryCreditSharing(settlement)
    sharing.grant(
        TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, monthly_credits="20",
        created_by=OWNER, as_of=NOW,
    )
    before = settlement.wallet(TENANT, OWNER)
    for credits in ("1", "20", "500"):
        sharing.authorize(
            TENANT, owner_subject_id=OWNER, member_subject_id=MEMBER, credits=credits,
            as_of=NOW,
        )
    sharing.member_usage(TENANT, owner_subject_id=OWNER, as_of=NOW)
    report = settlement.reconcile_wallet(TENANT, OWNER)
    assert report["matches"] is True
    wallet = settlement.wallet(TENANT, OWNER)
    assert wallet.balance_credits == before.balance_credits
    assert wallet.held_credits == before.held_credits
    assert wallet.spendable_credits == before.spendable_credits
    # Nothing about a shared wallet implies the member has a wallet of their own.
    assert settlement.wallet(TENANT, MEMBER) is None


# -- migration step 79 ----------------------------------------------------------------

def test_step_79_creates_and_hardens_its_two_tables_and_touches_nothing_else():
    from construction_pm.deployment.migrations import (
        PRODUCTION_STEPS,
        _initialize_ai_credit_sharing,
    )

    step = next(entry for entry in PRODUCTION_STEPS if entry.name == "ai-credit-sharing")
    # Later steps append behind this one under rule 2, so the claim is the slot, not
    # the tail of the registry.
    assert step is PRODUCTION_STEPS[78] and step.version == 79 and step.revision == 1
    # main took 75 for "identity-self-registered-account" while this branch was open,
    # so the four AI steps land at 76..79 and sharing keeps the tail claim by being last.
    assert step.run is _initialize_ai_credit_sharing
    assert [entry.version for entry in PRODUCTION_STEPS] == list(
        range(1, len(PRODUCTION_STEPS) + 1)
    )
    assert len({entry.name for entry in PRODUCTION_STEPS}) == len(PRODUCTION_STEPS)

    connection = _FakeSQL()
    _initialize_ai_credit_sharing(connection)
    ddl = connection.sql()
    relations = ("ai_credit_allocation", "ai_credit_allocation_audit")
    for relation in relations:
        assert f"CREATE TABLE IF NOT EXISTS {relation}" in ddl
        assert f"'{relation}'" in ddl  # step 16's lock runs over the names it is handed
        assert "ENABLE ROW LEVEL SECURITY" in ddl
        assert "cubi_block_direct_api_clients" in ddl
        assert "USING (false) WITH CHECK (false)" in ddl
    revoked = "\n".join(text for text in connection.statements if text.startswith("REVOKE "))
    for role in ("anon", "authenticated"):
        assert f"REVOKE ALL PRIVILEGES ON TABLE {', '.join(relations)} FROM {role}" in revoked, role
    # One live arrangement per owner/member pair, and the history cannot be edited.
    assert "CREATE UNIQUE INDEX IF NOT EXISTS ai_credit_allocation_live_idx" in ddl
    assert "WHERE state = 'active'" in ddl
    assert "AI_CREDIT_ALLOCATION_APPEND_ONLY" in ddl
    assert "CREATE TRIGGER ai_credit_allocation_audit_immutable" in ddl
    assert "BEFORE UPDATE OR DELETE ON ai_credit_allocation_audit" in ddl
    for clause in (
        "CHECK (state IN ('active','revoked'))",
        "CHECK (daily_credits IS NULL OR daily_credits >= 0)",
        "CHECK (weekly_credits IS NULL OR weekly_credits >= 0)",
        "CHECK (monthly_credits IS NULL OR monthly_credits >= 0)",
        "CHECK (action IN ('grant','amend','revoke'))",
        "CHECK (version >= 1)",
    ):
        assert clause in ddl, clause
    # No usage table: caps are measured on step 78's reservations, so §1's ban on a
    # parallel balance holds at the schema level.
    assert ddl.count("CREATE TABLE IF NOT EXISTS") == 2
    assert "ai_credit_usage" not in ddl
    assert "CREATE TABLE IF NOT EXISTS ai_credit_reservation" not in ddl
    for foreign in ("ai_usage_ledger", "ai_credit_tariff", "ai_credit_wallet",
                    "ai_credit_transaction"):
        assert foreign not in ddl
    # The audit relation's name starts with the policy relation's, so the count that
    # proves neither is created twice has to include the opening parenthesis.
    assert ddl.count("CREATE TABLE IF NOT EXISTS ai_credit_allocation (") == 1
    assert ddl.count("CREATE TABLE IF NOT EXISTS ai_credit_allocation_audit (") == 1
    assert "COMMIT" not in ddl


def test_the_partial_unique_index_rejects_a_second_live_arrangement():
    # The store's own guard is the schema's, so a caller that bypassed ``grant`` still
    # cannot create two overlapping caps for one pair.
    connection = _FakeSQL()
    PostgresCreditSharing(connection).initialize()
    connection.execute(
        "INSERT INTO ai_credit_allocation (allocation_id, tenant_id, owner_subject_id,"
        " member_subject_id, state, daily_credits, weekly_credits, monthly_credits,"
        " allowed_services_json, restrict_services, note, created_by, created_at,"
        " updated_at, revoked_at, revoke_reason, version)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        ("a-1", TENANT, OWNER, MEMBER, STATE_ACTIVE, Decimal("1"), None, None, "[]", False,
         "", OWNER, NOW, NOW, None, "", 1),
    )
    with pytest.raises(AssertionError, match="ai_credit_allocation_live_idx"):
        connection.execute(
            "INSERT INTO ai_credit_allocation (allocation_id, tenant_id, owner_subject_id,"
            " member_subject_id, state, daily_credits, weekly_credits, monthly_credits,"
            " allowed_services_json, restrict_services, note, created_by, created_at,"
            " updated_at, revoked_at, revoke_reason, version)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            ("a-2", TENANT, OWNER, MEMBER, STATE_ACTIVE, Decimal("2"), None, None, "[]",
             False, "", OWNER, NOW, NOW, None, "", 1),
        )
    # A revoked row for the same pair is history and is allowed alongside.
    connection.execute(
        "INSERT INTO ai_credit_allocation (allocation_id, tenant_id, owner_subject_id,"
        " member_subject_id, state, daily_credits, weekly_credits, monthly_credits,"
        " allowed_services_json, restrict_services, note, created_by, created_at,"
        " updated_at, revoked_at, revoke_reason, version)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        ("a-3", TENANT, OWNER, MEMBER, STATE_REVOKED, Decimal("3"), None, None, "[]",
         False, "", OWNER, NOW, NOW, NOW, "paused", 1),
    )
    assert len(connection.rows["ai_credit_allocation"]) == 2


def test_the_durable_store_reads_the_lifecycle_and_locks_nothing_it_does_not_own():
    durable = _Durable()
    allocation = _grant(durable, daily="10")
    _ask(durable, credits="1")  # the read that a cap is measured against
    statements = durable.statements()
    # One table is read and it is the lifecycle's own — there is no sharing-side usage.
    assert any("FROM ai_credit_reservation" in text for text in statements)
    assert not any(text.startswith("COMMIT") for text in statements)
    assert not any("FOR UPDATE" in text for text in statements)
    assert not any(text.startswith("DELETE ") for text in statements)
    assert allocation.tenant_id == TENANT
