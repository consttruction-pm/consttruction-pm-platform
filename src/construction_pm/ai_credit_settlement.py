"""Reserve / settle / release / reconcile lifecycle (mission 84721, G2).

The pricing catalog (``ai_credit_pricing``) turns usage into money. This module
turns money into a *state machine that runs before and after the provider call*,
which is what 84721 §4 asks for and what a plain usage ledger cannot express:
an append-only ledger records what was consumed, while a hold has to be created,
moved, and sometimes returned. Three tables, created by migration step 77
"ai-credit-settlement", all keyed by the usage ledger's ``turn_id``:

* ``ai_credit_wallet`` — one row per wallet-owning subject: ``balance_credits``
  (owned) and ``held_credits`` (currently reserved), with the schema-level rules
  ``balance_credits >= 0``, ``held_credits >= 0`` and
  ``held_credits <= balance_credits``. Spendable is never a second stored number
  a user cannot reconcile: it is ``balance_credits - held_credits``, and the
  reserve guard is a single conditional UPDATE, so two concurrent requests cannot
  both spend the same credit.
* ``ai_credit_reservation`` — one row per turn, the lifecycle itself. A repeat of
  the same ``turn_id`` replays instead of holding twice, and a repeated
  settlement keeps the numbers it first settled at.
* ``ai_credit_transaction`` — the append-only journal. Every balance or hold
  movement writes one row with the amounts and the post-state, so a wallet can be
  re-derived from its journal (``reconcile_wallet``) and "was this turn charged
  twice?" is a query rather than an argument.

Two rules shape every method. **Estimates are holds, not charges**: the reserve
amount is a ``PriceQuote`` the caller produced from its own estimate, while
``settle()`` re-prices the *reported* usage through ``price_usage`` — so a settled
row always cites the real usage and the tariff version that priced it.
**Uncertainty preserves money**: when the cost cannot be established — no usage
reported, a tariff that vanished mid-turn, a valuation that was withdrawn, a real
cost larger than the wallet can still pay — the reservation moves to
``reconciling``, the hold stays, nothing is charged and nothing is released.
Settling a reconciling turn later is allowed; releasing one requires an explicit
reason. A settled or released turn can never be moved again.

Nothing here chooses a price, a package size, or the value of a credit: with the
catalog's valuation unset a quote carries ``credits=None`` and ``reserve()``
refuses with ``AI_CREDIT_SETTLE_VALUATION_NOT_CONFIGURED``. ``top_up()`` accepts
an amount from outside this layer (a real payment, an operator grant) because
recording a movement is not the same as inventing a rate for it.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from decimal import Decimal
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple

from .ai_credit_pricing import (
    CREDIT_PLACES,
    TOMAN_PLACES,
    USD_PLACES,
    PriceQuote,
    PricingCatalog,
    price_usage,
    split_subject,
)

SETTLEMENT_CONTRACT_VERSION = "ai-credit-settlement.v1"

STATE_RESERVED = "reserved"
STATE_SETTLED = "settled"
STATE_RELEASED = "released"
STATE_RECONCILING = "reconciling"
RESERVATION_STATES = (STATE_RESERVED, STATE_SETTLED, STATE_RELEASED, STATE_RECONCILING)

#: States in which the wallet still carries a hold.
OPEN_STATES = (STATE_RESERVED, STATE_RECONCILING)

# Same five facts the usage ledger records, so a settled turn and its ledger row
# agree on what happened. test_outcome_vocabulary_matches_the_ledger pins it.
RESERVATION_OUTCOMES = ("answer", "truncated", "failed", "unavailable", "cancelled")

JOURNAL_RESERVE = "reserve"
JOURNAL_CHARGE = "charge"
JOURNAL_RELEASE = "release"
JOURNAL_RECONCILE = "reconcile"
JOURNAL_TOP_UP = "top_up"
JOURNAL_KINDS = (
    JOURNAL_RESERVE, JOURNAL_CHARGE, JOURNAL_RELEASE, JOURNAL_RECONCILE, JOURNAL_TOP_UP,
)

EFFECT_RESERVED = "reserved"
EFFECT_REPLAYED = "replayed"
EFFECT_SETTLED = "settled"
EFFECT_RELEASED = "released"
EFFECT_RECONCILED = "reconciled"

_ZERO = Decimal("0")

REASON_LIMIT = 200
BASIS_LIMIT = 120


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _quant(value: Any, places: Decimal, label: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, str, Decimal)):
        raise ValueError(f"AI_CREDIT_SETTLE_AMOUNT_INVALID:{label}")
    try:
        amount = Decimal(str(value))
    except Exception as error:  # pragma: no cover - Decimal rejects nonsense
        raise ValueError(f"AI_CREDIT_SETTLE_AMOUNT_INVALID:{label}") from error
    return amount.quantize(places)


def _cred(value: Any, label: str = "credits") -> Decimal:
    return _quant(value, CREDIT_PLACES, label)


def _usd(value: Any, label: str = "usd") -> Decimal:
    return _quant(value, USD_PLACES, label)


def _toman(value: Any, label: str = "toman") -> Decimal:
    return _quant(value, TOMAN_PLACES, label)


def _text(value: Any, limit: int = 0) -> str:
    text = str(value or "")
    return text[:limit] if limit else text


@dataclass(frozen=True)
class Wallet:
    """What a wallet owner owns and what is currently held against it."""

    tenant_id: str
    subject_id: str
    balance_credits: Decimal = _ZERO
    held_credits: Decimal = _ZERO
    updated_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "balance_credits", _cred(self.balance_credits, "balance"))
        object.__setattr__(self, "held_credits", _cred(self.held_credits, "held"))
        if self.balance_credits < _ZERO:
            raise ValueError("AI_CREDIT_SETTLE_BALANCE_NEGATIVE")
        if self.held_credits < _ZERO:
            raise ValueError("AI_CREDIT_SETTLE_HELD_NEGATIVE")
        if self.held_credits > self.balance_credits:
            raise ValueError("AI_CREDIT_SETTLE_HELD_EXCEEDS_BALANCE")

    @property
    def spendable_credits(self) -> Decimal:
        return self.balance_credits - self.held_credits

    def as_dict(self) -> Dict[str, object]:
        return {
            "contract_version": SETTLEMENT_CONTRACT_VERSION,
            "tenant_id": self.tenant_id,
            "subject_id": self.subject_id,
            "balance_credits": str(self.balance_credits),
            "held_credits": str(self.held_credits),
            "spendable_credits": str(self.spendable_credits),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


@dataclass(frozen=True)
class CreditTransaction:
    """One journal entry: a movement of balance or hold, with its post-state."""

    transaction_id: str
    turn_id: str
    tenant_id: str
    payer_subject_id: str
    consumer_subject_id: str
    kind: str
    state_after: str
    credits_delta: Decimal = _ZERO
    balance_after: Decimal = _ZERO
    held_after: Decimal = _ZERO
    credits: Optional[Decimal] = None
    provider_cost_usd: Optional[Decimal] = None
    customer_price_usd: Optional[Decimal] = None
    customer_price_toman: Optional[Decimal] = None
    tariff_version: str = ""
    reason: str = ""
    created_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if self.kind not in JOURNAL_KINDS:
            raise ValueError("AI_CREDIT_SETTLE_JOURNAL_KIND_UNKNOWN")
        object.__setattr__(self, "credits_delta", _cred(self.credits_delta, "credits_delta"))
        object.__setattr__(self, "balance_after", _cred(self.balance_after, "balance_after"))
        object.__setattr__(self, "held_after", _cred(self.held_after, "held_after"))
        if self.balance_after < _ZERO or self.held_after < _ZERO:
            raise ValueError("AI_CREDIT_SETTLE_JOURNAL_STATE_NEGATIVE")

    def customer_view(self) -> Dict[str, object]:
        """Customer-visible projection: movements and prices, never cost."""
        return {
            "transaction_id": self.transaction_id,
            "turn_id": self.turn_id,
            "kind": self.kind,
            "state": self.state_after,
            "credits_delta": str(self.credits_delta),
            "balance_after": str(self.balance_after),
            "held_after": str(self.held_after),
            "price_toman": str(self.customer_price_toman) if self.customer_price_toman is not None else None,
            "tariff_version": self.tariff_version,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def as_dict(self) -> Dict[str, object]:
        return {
            **self.customer_view(),
            "tenant_id": self.tenant_id,
            "payer_subject_id": self.payer_subject_id,
            "consumer_subject_id": self.consumer_subject_id,
            "credits": str(self.credits) if self.credits is not None else None,
            "provider_cost_usd": str(self.provider_cost_usd) if self.provider_cost_usd is not None else None,
            "customer_price_usd": (
                str(self.customer_price_usd) if self.customer_price_usd is not None else None
            ),
            "reason": self.reason,
        }


@dataclass(frozen=True)
class Reservation:
    """One turn's hold, settlement or refund — the row a whole turn keys on."""

    turn_id: str
    tenant_id: str
    payer_subject_id: str
    consumer_subject_id: str
    subject: str
    state: str = STATE_RESERVED
    reserved_credits: Decimal = _ZERO
    settled_credits: Optional[Decimal] = None
    released_credits: Decimal = _ZERO
    surplus_credits: Decimal = _ZERO
    over_run_credits: Decimal = _ZERO
    provider_id: str = ""
    model_id: str = ""
    idempotency_key: str = ""
    estimate_basis: str = ""
    outcome: str = ""
    state_reason: str = ""
    estimate_provider_cost_usd: Decimal = _ZERO
    estimate_customer_price_usd: Decimal = _ZERO
    estimate_customer_price_toman: Decimal = _ZERO
    estimate_tariff_version: str = ""
    estimate_policy_version: str = ""
    estimate_valuation_version: str = ""
    provider_cost_usd: Optional[Decimal] = None
    customer_price_usd: Optional[Decimal] = None
    customer_price_toman: Optional[Decimal] = None
    line_costs_usd: Mapping[str, Decimal] = field(default_factory=dict)
    tariff_version: str = ""
    policy_version: str = ""
    valuation_version: str = ""
    reserved_at: Optional[datetime] = None
    settled_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not self.turn_id:
            raise ValueError("AI_CREDIT_SETTLE_TURN_ID_REQUIRED")
        if not self.tenant_id or not self.payer_subject_id or not self.consumer_subject_id:
            raise ValueError("AI_CREDIT_SETTLE_IDENTITY_REQUIRED")
        if self.state not in RESERVATION_STATES:
            raise ValueError("AI_CREDIT_SETTLE_STATE_UNKNOWN")
        object.__setattr__(self, "reserved_credits", _cred(self.reserved_credits, "reserved"))
        object.__setattr__(self, "released_credits", _cred(self.released_credits, "released"))
        object.__setattr__(self, "surplus_credits", _cred(self.surplus_credits, "surplus"))
        object.__setattr__(self, "over_run_credits", _cred(self.over_run_credits, "over_run"))
        if self.settled_credits is not None:
            object.__setattr__(self, "settled_credits", _cred(self.settled_credits, "settled"))
        for name in ("estimate_provider_cost_usd",):
            object.__setattr__(self, name, _usd(getattr(self, name), name))
        for name in ("estimate_customer_price_usd",):
            object.__setattr__(self, name, _usd(getattr(self, name), name))
        for name in ("estimate_customer_price_toman",):
            object.__setattr__(self, name, _toman(getattr(self, name), name))
        object.__setattr__(self, "line_costs_usd", MappingProxyType(dict(self.line_costs_usd)))

    @property
    def terminal(self) -> bool:
        return self.state in (STATE_SETTLED, STATE_RELEASED)

    @property
    def held(self) -> Decimal:
        """What this turn still occupies in the payer's wallet."""
        return self.reserved_credits if self.state in OPEN_STATES else _ZERO

    def customer_view(self) -> Dict[str, object]:
        """What the paying member may see of their own turn.

        No provider cost, no margin, no policy or FX internals — the 84721 §2
        rule that an internal supplier price is never a customer number. The
        estimate side is included because the member's own hold is their fact.
        """
        return {
            "turn_id": self.turn_id,
            "subject": self.subject,
            "state": self.state,
            "credits_reserved": str(self.reserved_credits),
            "credits_charged": str(self.settled_credits) if self.settled_credits is not None else None,
            "credits_released": str(self.released_credits),
            "surplus_released": str(self.surplus_credits),
            "price_toman": str(self.customer_price_toman) if self.customer_price_toman is not None else None,
            "estimate_price_toman": str(self.estimate_customer_price_toman),
            "tariff_version": self.tariff_version or self.estimate_tariff_version,
            "outcome": self.outcome,
            "reserved_at": self.reserved_at.isoformat() if self.reserved_at else None,
            "settled_at": self.settled_at.isoformat() if self.settled_at else None,
        }

    def as_dict(self) -> Dict[str, object]:
        return {
            "contract_version": SETTLEMENT_CONTRACT_VERSION,
            **self.customer_view(),
            "tenant_id": self.tenant_id,
            "payer_subject_id": self.payer_subject_id,
            "consumer_subject_id": self.consumer_subject_id,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "idempotency_key": self.idempotency_key,
            "estimate_basis": self.estimate_basis,
            "over_run_credits": str(self.over_run_credits),
            "state_reason": self.state_reason,
            "estimate_provider_cost_usd": str(self.estimate_provider_cost_usd),
            "estimate_customer_price_usd": str(self.estimate_customer_price_usd),
            "estimate_tariff_version": self.estimate_tariff_version,
            "estimate_policy_version": self.estimate_policy_version,
            "estimate_valuation_version": self.estimate_valuation_version,
            "provider_cost_usd": str(self.provider_cost_usd) if self.provider_cost_usd is not None else None,
            "customer_price_usd": (
                str(self.customer_price_usd) if self.customer_price_usd is not None else None
            ),
            "line_costs_usd": {u: str(v) for u, v in self.line_costs_usd.items()},
            "tariff_version": self.tariff_version,
            "policy_version": self.policy_version,
            "valuation_version": self.valuation_version,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


@dataclass(frozen=True)
class SettlementResult:
    """The reservation after an operation, plus whether anything actually moved.

    ``effect`` is ``reserved``/``settled``/``released``/``reconciled`` when the
    call changed state, and ``replayed`` when the fact already existed — the
    caller can then prove a retry moved no money.
    """

    reservation: Reservation
    effect: str

    def __post_init__(self) -> None:
        if self.effect not in (EFFECT_RESERVED, EFFECT_REPLAYED, EFFECT_SETTLED,
                               EFFECT_RELEASED, EFFECT_RECONCILED):
            raise ValueError("AI_CREDIT_SETTLE_EFFECT_UNKNOWN")

    @property
    def replayed(self) -> bool:
        return self.effect == EFFECT_REPLAYED

    def as_dict(self) -> Dict[str, object]:
        return {"effect": self.effect, "reservation": self.reservation.as_dict()}


def _quote_facts(quote: PriceQuote) -> Dict[str, Any]:
    """The columns a quote contributes, credits required.

    Raises rather than holding a turn with no measurable amount: an unvalued
    credit means the owner has not answered 84721 §2, and silently reserving zero
    would let the turn run for free.
    """
    if quote.credits is None:
        raise ValueError("AI_CREDIT_SETTLE_VALUATION_NOT_CONFIGURED")
    return {
        "credits": _cred(quote.credits, "quote_credits"),
        "provider_cost_usd": _usd(quote.provider_cost_usd, "quote_cost"),
        "customer_price_usd": _usd(quote.customer_price_usd, "quote_price_usd"),
        "customer_price_toman": _toman(quote.customer_price_toman, "quote_price_toman"),
        "tariff_version": _text(quote.tariff_version, 64),
        "policy_version": _text(quote.policy_version, 64),
        "valuation_version": _text(quote.valuation_version, 64),
        "line_costs_usd": {u: _usd(v, "line_cost") for u, v in quote.line_costs_usd.items()},
    }


def _require_not_terminal(res: Reservation) -> None:
    if res.state == STATE_SETTLED:
        raise ValueError(f"AI_CREDIT_SETTLE_ALREADY_SETTLED:{res.turn_id}")
    if res.state == STATE_RELEASED:
        raise ValueError(f"AI_CREDIT_SETTLE_ALREADY_RELEASED:{res.turn_id}")


def summarise(reservations: Sequence[Reservation]) -> Dict[str, object]:
    """Operator census over a set of reservations — credits, cost, price, states."""
    out: Dict[str, object] = {
        "contract_version": SETTLEMENT_CONTRACT_VERSION,
        "turns": len(reservations),
        "reserved_credits": str(_ZERO),
        "charged_credits": str(_ZERO),
        "released_credits": str(_ZERO),
        "reconciling_turns": 0,
        "provider_cost_usd": str(_ZERO),
        "customer_price_toman": str(_ZERO),
        "by_state": {state: 0 for state in RESERVATION_STATES},
    }
    reserved = charged = released = cost = price = _ZERO
    for res in reservations:
        out["by_state"][res.state] = int(out["by_state"][res.state]) + 1
        reserved += res.reserved_credits
        released += res.released_credits
        charged += res.settled_credits or _ZERO
        cost += res.provider_cost_usd if res.provider_cost_usd is not None else res.estimate_provider_cost_usd
        price += (
            res.customer_price_toman
            if res.customer_price_toman is not None
            else res.estimate_customer_price_toman
        )
        if res.state == STATE_RECONCILING:
            out["reconciling_turns"] = int(out["reconciling_turns"]) + 1
    out["reserved_credits"] = str(_cred(reserved, "total_reserved"))
    out["charged_credits"] = str(_cred(charged, "total_charged"))
    out["released_credits"] = str(_cred(released, "total_released"))
    out["provider_cost_usd"] = str(_usd(cost, "total_cost"))
    out["customer_price_toman"] = str(_toman(price, "total_price"))
    return out


class CreditSettlement(Protocol):
    """The lifecycle every caller — gateway, route, later the wallet layer — uses."""

    def wallet(self, tenant_id: str, subject_id: str) -> Optional[Wallet]:
        ...

    def open_wallet(self, tenant_id: str, subject_id: str) -> Wallet:
        ...

    def top_up(self, tenant_id: str, subject_id: str, *, credits: Any, reference: str) -> Wallet:
        ...

    def reserve(
        self,
        *,
        turn_id: str,
        tenant_id: str,
        subject: str,
        quote: PriceQuote,
        idempotency_key: str,
        consumer_subject_id: str = "",
        payer_subject_id: str = "",
        estimate_basis: str = "",
    ) -> SettlementResult:
        ...

    def get(self, tenant_id: str, turn_id: str) -> Optional[Reservation]:
        ...

    def settle(
        self,
        tenant_id: str,
        turn_id: str,
        *,
        catalog: PricingCatalog,
        usage: Mapping[str, Any],
        outcome: str = "answer",
        as_of: Optional[datetime] = None,
    ) -> SettlementResult:
        ...

    def release(self, tenant_id: str, turn_id: str, *, reason: str) -> SettlementResult:
        ...

    def mark_reconciling(self, tenant_id: str, turn_id: str, *, reason: str) -> SettlementResult:
        ...

    def reservations(
        self,
        tenant_id: str,
        *,
        payer_subject_id: str = "",
        consumer_subject_id: str = "",
        state: str = "",
        limit: int = 100,
    ) -> Tuple[Reservation, ...]:
        ...

    def journal(self, tenant_id: str, turn_id: str) -> Tuple[CreditTransaction, ...]:
        ...

    def reconcile_wallet(self, tenant_id: str, subject_id: str) -> Dict[str, object]:
        ...


def _line_costs_json(costs: Mapping[str, Decimal]) -> str:
    return json.dumps({u: str(v) for u, v in sorted(costs.items())}, separators=(",", ":"))


def _transaction_id(stamp: datetime) -> str:
    """A journal id that sorts in the order movements were written."""
    return f"{stamp:%Y%m%d%H%M%S%f}-{uuid.uuid4().hex}"


def _top_up_transaction(
    tenant_id: str,
    subject_id: str,
    amount: Decimal,
    balance_after: Decimal,
    held_after: Decimal,
    reference: str,
) -> CreditTransaction:
    """The journal row for credits entering a wallet.

    The amount comes from outside this layer — a real payment or an operator grant
    — because 84721 §2 leaves the package sizes and the Rial value of a credit to
    the owner. Recording a movement is not the same as inventing a rate for it.
    """
    stamp = _now()
    return CreditTransaction(
        transaction_id=_transaction_id(stamp),
        turn_id="",
        tenant_id=tenant_id,
        payer_subject_id=subject_id,
        consumer_subject_id=subject_id,
        kind=JOURNAL_TOP_UP,
        state_after="",
        credits_delta=amount,
        balance_after=balance_after,
        held_after=held_after,
        reason=_text(reference, REASON_LIMIT),
        created_at=stamp,
    )


def _journal_row_for(
    res: Reservation,
    *,
    kind: str,
    state_after: str,
    credits_delta: Decimal,
    balance_after: Decimal,
    held_after: Decimal,
    credits: Optional[Decimal] = None,
    provider_cost_usd: Optional[Decimal] = None,
    customer_price_usd: Optional[Decimal] = None,
    customer_price_toman: Optional[Decimal] = None,
    tariff_version: str = "",
    reason: str = "",
) -> CreditTransaction:
    """Build one journal entry from the reservation it describes.

    One builder for both stores, so the in-memory twin and the SQL store can never
    disagree about what a movement records — the amounts, the post-state and the
    tariff version are written identically or not at all.

    The id is time-prefixed on purpose: a turn's journal is read back in
    ``created_at, transaction_id`` order, and two movements written in the same
    microsecond must still come back in the order they happened.
    """
    stamp = _now()
    return CreditTransaction(
        transaction_id=_transaction_id(stamp),
        turn_id=res.turn_id,
        tenant_id=res.tenant_id,
        payer_subject_id=res.payer_subject_id,
        consumer_subject_id=res.consumer_subject_id,
        kind=kind,
        state_after=state_after,
        credits_delta=credits_delta,
        balance_after=balance_after,
        held_after=held_after,
        credits=credits,
        provider_cost_usd=provider_cost_usd,
        customer_price_usd=customer_price_usd,
        customer_price_toman=customer_price_toman,
        tariff_version=tariff_version,
        reason=reason,
        created_at=stamp,
    )


# --------------------------------------------------------------------------- #
# In-memory twin: dev, preview, CI, and the offline reference for the SQL store.
# --------------------------------------------------------------------------- #
class InMemoryCreditSettlement:
    """Process-local settlement store, thread-safe on one lock."""

    def __init__(self) -> None:
        self._wallets: Dict[Tuple[str, str], Wallet] = {}
        self._reservations: Dict[Tuple[str, str], Reservation] = {}
        self._keys: Dict[Tuple[str, str], str] = {}
        self._journal: List[CreditTransaction] = []
        self._lock = threading.Lock()

    # -- wallets --------------------------------------------------------------
    def wallet(self, tenant_id: str, subject_id: str) -> Optional[Wallet]:
        with self._lock:
            return self._wallets.get((tenant_id, subject_id))

    def open_wallet(self, tenant_id: str, subject_id: str) -> Wallet:
        if not tenant_id or not subject_id:
            raise ValueError("AI_CREDIT_SETTLE_IDENTITY_REQUIRED")
        with self._lock:
            existing = self._wallets.get((tenant_id, subject_id))
            if existing is not None:
                return existing
            wallet = Wallet(tenant_id=tenant_id, subject_id=subject_id, updated_at=_now())
            self._wallets[(tenant_id, subject_id)] = wallet
            return wallet

    def top_up(self, tenant_id: str, subject_id: str, *, credits: Any, reference: str) -> Wallet:
        amount = _cred(credits, "top_up")
        if amount <= _ZERO:
            raise ValueError("AI_CREDIT_SETTLE_TOP_UP_AMOUNT_INVALID")
        if not _text(reference):
            raise ValueError("AI_CREDIT_SETTLE_TOP_UP_REFERENCE_REQUIRED")
        with self._lock:
            wallet = self._wallets.get((tenant_id, subject_id)) or Wallet(
                tenant_id=tenant_id, subject_id=subject_id
            )
            moved = Wallet(
                tenant_id=tenant_id,
                subject_id=subject_id,
                balance_credits=wallet.balance_credits + amount,
                held_credits=wallet.held_credits,
                updated_at=_now(),
            )
            self._wallets[(tenant_id, subject_id)] = moved
            self._journal.append(
                _top_up_transaction(
                    tenant_id, subject_id, amount, moved.balance_credits, moved.held_credits, reference
                )
            )
            return moved

    # -- lifecycle ------------------------------------------------------------
    def reserve(
        self,
        *,
        turn_id: str,
        tenant_id: str,
        subject: str,
        quote: PriceQuote,
        idempotency_key: str,
        consumer_subject_id: str = "",
        payer_subject_id: str = "",
        estimate_basis: str = "",
    ) -> SettlementResult:
        facts = _quote_facts(quote)
        payer = _text(payer_subject_id) or _text(consumer_subject_id)
        consumer = _text(consumer_subject_id) or payer
        if not tenant_id or not payer or not consumer:
            raise ValueError("AI_CREDIT_SETTLE_IDENTITY_REQUIRED")
        if not _text(idempotency_key):
            raise ValueError("AI_CREDIT_SETTLE_IDEMPOTENCY_KEY_REQUIRED")
        amount = facts["credits"]
        with self._lock:
            seen = self._reservations.get((tenant_id, turn_id))
            if seen is not None:
                return SettlementResult(reservation=seen, effect=EFFECT_REPLAYED)
            clash = self._keys.get((tenant_id, idempotency_key))
            if clash is not None and clash != turn_id:
                raise ValueError(f"AI_CREDIT_SETTLE_IDEMPOTENCY_CONFLICT:{idempotency_key}")
            wallet = self._wallets.get((tenant_id, payer))
            if wallet is None:
                raise ValueError(f"AI_CREDIT_SETTLE_WALLET_NOT_FOUND:{payer}")
            if wallet.spendable_credits < amount:
                raise ValueError(
                    "AI_CREDIT_SETTLE_INSUFFICIENT_BALANCE:"
                    f"{payer}:{amount}:{wallet.spendable_credits}"
                )
            held = Wallet(
                tenant_id=tenant_id,
                subject_id=payer,
                balance_credits=wallet.balance_credits,
                held_credits=wallet.held_credits + amount,
                updated_at=_now(),
            )
            self._wallets[(tenant_id, payer)] = held
            stamp = _now()
            provider_id, model_id, _service = split_subject(subject)
            res = Reservation(
                turn_id=turn_id,
                tenant_id=tenant_id,
                payer_subject_id=payer,
                consumer_subject_id=consumer,
                subject=subject,
                state=STATE_RESERVED,
                reserved_credits=amount,
                provider_id=provider_id,
                model_id=model_id,
                idempotency_key=_text(idempotency_key, 128),
                estimate_basis=_text(estimate_basis, BASIS_LIMIT),
                estimate_provider_cost_usd=facts["provider_cost_usd"],
                estimate_customer_price_usd=facts["customer_price_usd"],
                estimate_customer_price_toman=facts["customer_price_toman"],
                estimate_tariff_version=facts["tariff_version"],
                estimate_policy_version=facts["policy_version"],
                estimate_valuation_version=facts["valuation_version"],
                reserved_at=stamp,
                updated_at=stamp,
            )
            self._reservations[(tenant_id, turn_id)] = res
            self._keys[(tenant_id, idempotency_key)] = turn_id
            self._journal.append(
                self._journal_row(
                    res,
                    kind=JOURNAL_RESERVE,
                    state_after=STATE_RESERVED,
                    credits_delta=_ZERO,
                    balance_after=held.balance_credits,
                    held_after=held.held_credits,
                    credits=amount,
                )
            )
            return SettlementResult(reservation=res, effect=EFFECT_RESERVED)

    def get(self, tenant_id: str, turn_id: str) -> Optional[Reservation]:
        with self._lock:
            return self._reservations.get((tenant_id, turn_id))

    def settle(
        self,
        tenant_id: str,
        turn_id: str,
        *,
        catalog: PricingCatalog,
        usage: Mapping[str, Any],
        outcome: str = "answer",
        as_of: Optional[datetime] = None,
    ) -> SettlementResult:
        if outcome not in RESERVATION_OUTCOMES:
            raise ValueError(f"AI_CREDIT_SETTLE_OUTCOME_UNKNOWN:{outcome}")
        with self._lock:
            res = self._require(tenant_id, turn_id)
            if res.state == STATE_SETTLED:
                return SettlementResult(reservation=res, effect=EFFECT_REPLAYED)
            _require_not_terminal(res)
            if not usage:
                return self._reconcile_locked(res, reason="usage_unreported")
            try:
                quote = price_usage(catalog, res.subject, usage, as_of=as_of)
                facts = _quote_facts(quote)
            except ValueError as error:
                # The provider answered but the cost cannot be established. The
                # hold stays and the turn waits: charging an estimate or releasing
                # a real consumption would both be wrong (84721 §4).
                return self._reconcile_locked(res, reason=_text(str(error), REASON_LIMIT))
            wallet = self._wallets.get((tenant_id, res.payer_subject_id))
            if wallet is None:
                return self._reconcile_locked(res, reason="wallet_unavailable")
            charge = facts["credits"]
            if wallet.balance_credits < charge:
                return self._reconcile_locked(res, reason="cost_exceeds_balance")
            moved = Wallet(
                tenant_id=tenant_id,
                subject_id=res.payer_subject_id,
                balance_credits=wallet.balance_credits - charge,
                held_credits=wallet.held_credits - res.reserved_credits,
                updated_at=_now(),
            )
            self._wallets[(tenant_id, res.payer_subject_id)] = moved
            stamp = _now()
            settled = replace(
                res,
                state=STATE_SETTLED,
                settled_credits=charge,
                surplus_credits=max(_ZERO, res.reserved_credits - charge),
                over_run_credits=max(_ZERO, charge - res.reserved_credits),
                outcome=outcome,
                state_reason="",
                provider_cost_usd=facts["provider_cost_usd"],
                customer_price_usd=facts["customer_price_usd"],
                customer_price_toman=facts["customer_price_toman"],
                line_costs_usd=facts["line_costs_usd"],
                tariff_version=facts["tariff_version"],
                policy_version=facts["policy_version"],
                valuation_version=facts["valuation_version"],
                settled_at=stamp,
                updated_at=stamp,
            )
            self._reservations[(tenant_id, turn_id)] = settled
            self._journal.append(
                self._journal_row(
                    settled,
                    kind=JOURNAL_CHARGE,
                    state_after=STATE_SETTLED,
                    credits_delta=-charge,
                    balance_after=moved.balance_credits,
                    held_after=moved.held_credits,
                    credits=charge,
                    provider_cost_usd=facts["provider_cost_usd"],
                    customer_price_usd=facts["customer_price_usd"],
                    customer_price_toman=facts["customer_price_toman"],
                    tariff_version=facts["tariff_version"],
                )
            )
            return SettlementResult(reservation=settled, effect=EFFECT_SETTLED)

    def release(self, tenant_id: str, turn_id: str, *, reason: str) -> SettlementResult:
        if not _text(reason):
            raise ValueError("AI_CREDIT_SETTLE_RELEASE_REASON_REQUIRED")
        with self._lock:
            res = self._require(tenant_id, turn_id)
            if res.state == STATE_RELEASED:
                return SettlementResult(reservation=res, effect=EFFECT_REPLAYED)
            _require_not_terminal(res)
            wallet = self._wallets[(tenant_id, res.payer_subject_id)]
            moved = Wallet(
                tenant_id=tenant_id,
                subject_id=res.payer_subject_id,
                balance_credits=wallet.balance_credits,
                held_credits=max(_ZERO, wallet.held_credits - res.reserved_credits),
                updated_at=_now(),
            )
            self._wallets[(tenant_id, res.payer_subject_id)] = moved
            stamp = _now()
            released = replace(
                res,
                state=STATE_RELEASED,
                released_credits=res.reserved_credits,
                state_reason=_text(reason, REASON_LIMIT),
                updated_at=stamp,
            )
            self._reservations[(tenant_id, turn_id)] = released
            self._journal.append(
                self._journal_row(
                    released,
                    kind=JOURNAL_RELEASE,
                    state_after=STATE_RELEASED,
                    credits_delta=_ZERO,
                    balance_after=moved.balance_credits,
                    held_after=moved.held_credits,
                    credits=res.reserved_credits,
                    reason=_text(reason, REASON_LIMIT),
                )
            )
            return SettlementResult(reservation=released, effect=EFFECT_RELEASED)

    def mark_reconciling(self, tenant_id: str, turn_id: str, *, reason: str) -> SettlementResult:
        if not _text(reason):
            raise ValueError("AI_CREDIT_SETTLE_RECONCILE_REASON_REQUIRED")
        with self._lock:
            res = self._require(tenant_id, turn_id)
            if res.state == STATE_RECONCILING:
                return SettlementResult(reservation=res, effect=EFFECT_REPLAYED)
            _require_not_terminal(res)
            return self._reconcile_locked(res, reason=_text(reason, REASON_LIMIT))

    # -- reads ----------------------------------------------------------------
    def reservations(
        self,
        tenant_id: str,
        *,
        payer_subject_id: str = "",
        consumer_subject_id: str = "",
        state: str = "",
        limit: int = 100,
    ) -> Tuple[Reservation, ...]:
        with self._lock:
            rows = [
                res for (tenant, _turn), res in self._reservations.items()
                if tenant == tenant_id
                and (not payer_subject_id or res.payer_subject_id == payer_subject_id)
                and (not consumer_subject_id or res.consumer_subject_id == consumer_subject_id)
                and (not state or res.state == state)
            ]
        rows.sort(key=lambda r: (r.reserved_at or datetime.min.replace(tzinfo=timezone.utc), r.turn_id))
        return tuple(rows[-max(1, int(limit)):])

    def journal(self, tenant_id: str, turn_id: str) -> Tuple[CreditTransaction, ...]:
        with self._lock:
            return tuple(
                row for row in self._journal
                if row.tenant_id == tenant_id and row.turn_id == turn_id
            )

    def summary(self, tenant_id: str) -> Dict[str, object]:
        return summarise(self.reservations(tenant_id, limit=10_000))

    def reconcile_wallet(self, tenant_id: str, subject_id: str) -> Dict[str, object]:
        with self._lock:
            wallet = self._wallets.get((tenant_id, subject_id))
            journal_balance = sum(
                (row.credits_delta for row in self._journal
                 if row.tenant_id == tenant_id and row.payer_subject_id == subject_id),
                _ZERO,
            )
            held = sum(
                (res.held for res in self._reservations.values()
                 if res.tenant_id == tenant_id and res.payer_subject_id == subject_id),
                _ZERO,
            )
        balance = wallet.balance_credits if wallet else _ZERO
        actual_held = wallet.held_credits if wallet else _ZERO
        return {
            "tenant_id": tenant_id,
            "subject_id": subject_id,
            "journal_balance": str(_cred(journal_balance, "journal_balance")),
            "wallet_balance": str(balance),
            "open_held": str(_cred(held, "open_held")),
            "wallet_held": str(actual_held),
            "matches": journal_balance == balance and held == actual_held,
        }

    # -- internals ------------------------------------------------------------
    def _require(self, tenant_id: str, turn_id: str) -> Reservation:
        res = self._reservations.get((tenant_id, turn_id))
        if res is None:
            raise ValueError(f"AI_CREDIT_SETTLE_RESERVATION_UNKNOWN:{turn_id}")
        return res

    def _reconcile_locked(self, res: Reservation, *, reason: str) -> SettlementResult:
        if res.state == STATE_RECONCILING:
            # The turn is already waiting; a second unclear report must not write
            # a second movement or rewrite the reason the first one recorded.
            return SettlementResult(reservation=res, effect=EFFECT_REPLAYED)
        stamp = _now()
        reconciling = replace(res, state=STATE_RECONCILING, state_reason=reason, updated_at=stamp)
        self._reservations[(res.tenant_id, res.turn_id)] = reconciling
        wallet = self._wallets.get((res.tenant_id, res.payer_subject_id))
        self._journal.append(
            self._journal_row(
                reconciling,
                kind=JOURNAL_RECONCILE,
                state_after=STATE_RECONCILING,
                credits_delta=_ZERO,
                balance_after=wallet.balance_credits if wallet else _ZERO,
                held_after=wallet.held_credits if wallet else _ZERO,
                credits=res.reserved_credits,
                reason=reason,
            )
        )
        return SettlementResult(reservation=reconciling, effect=EFFECT_RECONCILED)

    _journal_row = staticmethod(_journal_row_for)


# --------------------------------------------------------------------------- #
# Durable store: three tables, the same rules expressed in SQL predicates.
# --------------------------------------------------------------------------- #
RESERVATION_COLUMNS = (
    "turn_id", "tenant_id", "payer_subject_id", "consumer_subject_id", "subject",
    "provider_id", "model_id", "state", "reserved_credits", "settled_credits",
    "released_credits", "surplus_credits", "over_run_credits", "idempotency_key",
    "estimate_basis", "outcome", "state_reason", "estimate_provider_cost_usd",
    "estimate_customer_price_usd", "estimate_customer_price_toman", "estimate_tariff_version",
    "estimate_policy_version", "estimate_valuation_version", "provider_cost_usd",
    "customer_price_usd", "customer_price_toman", "line_costs_json", "tariff_version",
    "policy_version", "valuation_version", "reserved_at", "settled_at", "updated_at",
)

JOURNAL_COLUMNS = (
    "transaction_id", "turn_id", "tenant_id", "payer_subject_id", "consumer_subject_id",
    "kind", "state_after", "credits_delta", "balance_after", "held_after", "credits",
    "provider_cost_usd", "customer_price_usd", "customer_price_toman", "tariff_version",
    "reason", "created_at",
)

_RESERVATION_SELECT = "SELECT " + ", ".join(RESERVATION_COLUMNS) + " FROM ai_credit_reservation WHERE"
_JOURNAL_SELECT = "SELECT " + ", ".join(JOURNAL_COLUMNS) + " FROM ai_credit_transaction WHERE"

_RESERVATION_INSERT = (
    "INSERT INTO ai_credit_reservation (" + ", ".join(RESERVATION_COLUMNS) + ") VALUES ("
    + ", ".join(["%s"] * len(RESERVATION_COLUMNS)) + ") ON CONFLICT (tenant_id, turn_id) DO NOTHING"
)

_JOURNAL_INSERT = (
    "INSERT INTO ai_credit_transaction (" + ", ".join(JOURNAL_COLUMNS) + ") VALUES ("
    + ", ".join(["%s"] * len(JOURNAL_COLUMNS)) + ") ON CONFLICT (transaction_id) DO NOTHING"
)


def _reservation_values(res: Reservation) -> Tuple[Any, ...]:
    """The reservation row in ``RESERVATION_COLUMNS`` order.

    One mapping shared by the insert and the projection, so a column added to the
    dataclass cannot silently shift the values it is stored with.
    """
    return (
        res.turn_id, res.tenant_id, res.payer_subject_id, res.consumer_subject_id, res.subject,
        res.provider_id, res.model_id, res.state, res.reserved_credits, res.settled_credits,
        res.released_credits, res.surplus_credits, res.over_run_credits, res.idempotency_key,
        res.estimate_basis, res.outcome, res.state_reason, res.estimate_provider_cost_usd,
        res.estimate_customer_price_usd, res.estimate_customer_price_toman,
        res.estimate_tariff_version, res.estimate_policy_version, res.estimate_valuation_version,
        res.provider_cost_usd, res.customer_price_usd, res.customer_price_toman,
        _line_costs_json(res.line_costs_usd), res.tariff_version, res.policy_version,
        res.valuation_version, res.reserved_at, res.settled_at, res.updated_at,
    )


def _journal_values(row: CreditTransaction) -> Tuple[Any, ...]:
    return (
        row.transaction_id, row.turn_id, row.tenant_id, row.payer_subject_id,
        row.consumer_subject_id, row.kind, row.state_after, row.credits_delta,
        row.balance_after, row.held_after, row.credits, row.provider_cost_usd,
        row.customer_price_usd, row.customer_price_toman, row.tariff_version, row.reason,
        row.created_at or _now(),
    )


def _optional(value: Any, quantizer) -> Optional[Decimal]:
    return None if value is None else quantizer(value)


def _reservation_from_row(row: Sequence[Any]) -> Reservation:
    data = dict(zip(RESERVATION_COLUMNS, row))
    costs: Dict[str, Decimal] = {}
    try:
        for unit, value in json.loads(data.get("line_costs_json") or "{}").items():
            costs[unit] = _usd(value, "line_cost")
    except ValueError:  # pragma: no cover - a corrupt column must not crash a read
        costs = {}
    return Reservation(
        turn_id=data["turn_id"],
        tenant_id=data["tenant_id"],
        payer_subject_id=data["payer_subject_id"],
        consumer_subject_id=data["consumer_subject_id"],
        subject=data["subject"],
        state=data["state"],
        reserved_credits=data["reserved_credits"],
        settled_credits=_optional(data["settled_credits"], lambda v: _cred(v, "settled")),
        released_credits=data["released_credits"],
        surplus_credits=data["surplus_credits"],
        over_run_credits=data["over_run_credits"],
        provider_id=data["provider_id"],
        model_id=data["model_id"],
        idempotency_key=data["idempotency_key"],
        estimate_basis=data["estimate_basis"],
        outcome=data["outcome"],
        state_reason=data["state_reason"],
        estimate_provider_cost_usd=data["estimate_provider_cost_usd"],
        estimate_customer_price_usd=data["estimate_customer_price_usd"],
        estimate_customer_price_toman=data["estimate_customer_price_toman"],
        estimate_tariff_version=data["estimate_tariff_version"],
        estimate_policy_version=data["estimate_policy_version"],
        estimate_valuation_version=data["estimate_valuation_version"],
        provider_cost_usd=_optional(data["provider_cost_usd"], lambda v: _usd(v, "cost")),
        customer_price_usd=_optional(data["customer_price_usd"], lambda v: _usd(v, "price")),
        customer_price_toman=_optional(data["customer_price_toman"], lambda v: _toman(v, "price")),
        line_costs_usd=costs,
        tariff_version=data["tariff_version"],
        policy_version=data["policy_version"],
        valuation_version=data["valuation_version"],
        reserved_at=data["reserved_at"],
        settled_at=data["settled_at"],
        updated_at=data["updated_at"],
    )


def _journal_from_row(row: Sequence[Any]) -> CreditTransaction:
    data = dict(zip(JOURNAL_COLUMNS, row))
    return CreditTransaction(
        transaction_id=data["transaction_id"],
        turn_id=data["turn_id"],
        tenant_id=data["tenant_id"],
        payer_subject_id=data["payer_subject_id"],
        consumer_subject_id=data["consumer_subject_id"],
        kind=data["kind"],
        state_after=data["state_after"],
        credits_delta=data["credits_delta"],
        balance_after=data["balance_after"],
        held_after=data["held_after"],
        credits=_optional(data["credits"], lambda v: _cred(v, "credits")),
        provider_cost_usd=_optional(data["provider_cost_usd"], lambda v: _usd(v, "cost")),
        customer_price_usd=_optional(data["customer_price_usd"], lambda v: _usd(v, "price")),
        customer_price_toman=_optional(data["customer_price_toman"], lambda v: _toman(v, "price")),
        tariff_version=data["tariff_version"],
        reason=data["reason"],
        created_at=data["created_at"],
    )


class PostgresCreditSettlement:
    """Durable lifecycle on the canonical connection wrapper
    (``connection.execute(sql, params)`` — the ledger's and catalog's contract).

    The store never commits: the migration runner and the request path own the
    transaction, so a reservation, its wallet movement and its journal row either
    all stand or none do. Wallet reads that precede a write take ``FOR UPDATE``,
    which is what makes the conditional UPDATE a real serialisation point rather
    than an optimistic guess.
    """

    placeholder = "%s"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    # -- schema ---------------------------------------------------------------
    def initialize(self) -> None:
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_credit_wallet (
                tenant_id TEXT NOT NULL,
                subject_id TEXT NOT NULL,
                balance_credits NUMERIC(18,6) NOT NULL DEFAULT 0 CHECK (balance_credits >= 0),
                held_credits NUMERIC(18,6) NOT NULL DEFAULT 0 CHECK (held_credits >= 0),
                updated_at TIMESTAMPTZ NOT NULL,
                PRIMARY KEY (tenant_id, subject_id),
                CHECK (held_credits <= balance_credits)
            )
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_credit_reservation (
                turn_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                payer_subject_id TEXT NOT NULL,
                consumer_subject_id TEXT NOT NULL,
                subject TEXT NOT NULL,
                provider_id TEXT NOT NULL DEFAULT '',
                model_id TEXT NOT NULL DEFAULT '',
                state TEXT NOT NULL
                    CHECK (state IN ('reserved','settled','released','reconciling')),
                reserved_credits NUMERIC(18,6) NOT NULL CHECK (reserved_credits >= 0),
                settled_credits NUMERIC(18,6) CHECK (settled_credits IS NULL OR settled_credits >= 0),
                released_credits NUMERIC(18,6) NOT NULL DEFAULT 0 CHECK (released_credits >= 0),
                surplus_credits NUMERIC(18,6) NOT NULL DEFAULT 0 CHECK (surplus_credits >= 0),
                over_run_credits NUMERIC(18,6) NOT NULL DEFAULT 0 CHECK (over_run_credits >= 0),
                idempotency_key TEXT NOT NULL,
                estimate_basis TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL DEFAULT '',
                state_reason TEXT NOT NULL DEFAULT '',
                estimate_provider_cost_usd NUMERIC(18,6) NOT NULL DEFAULT 0,
                estimate_customer_price_usd NUMERIC(18,6) NOT NULL DEFAULT 0,
                estimate_customer_price_toman NUMERIC(18,2) NOT NULL DEFAULT 0,
                estimate_tariff_version TEXT NOT NULL DEFAULT '',
                estimate_policy_version TEXT NOT NULL DEFAULT '',
                estimate_valuation_version TEXT NOT NULL DEFAULT '',
                provider_cost_usd NUMERIC(18,6),
                customer_price_usd NUMERIC(18,6),
                customer_price_toman NUMERIC(18,2),
                line_costs_json TEXT NOT NULL DEFAULT '{}',
                tariff_version TEXT NOT NULL DEFAULT '',
                policy_version TEXT NOT NULL DEFAULT '',
                valuation_version TEXT NOT NULL DEFAULT '',
                reserved_at TIMESTAMPTZ NOT NULL,
                settled_at TIMESTAMPTZ,
                updated_at TIMESTAMPTZ NOT NULL,
                PRIMARY KEY (tenant_id, turn_id)
            )
            """
        )
        self.connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS ai_credit_reservation_key_idx
            ON ai_credit_reservation (tenant_id, idempotency_key)
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS ai_credit_reservation_payer_idx
            ON ai_credit_reservation (tenant_id, payer_subject_id, reserved_at)
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_credit_transaction (
                transaction_id TEXT PRIMARY KEY,
                turn_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                payer_subject_id TEXT NOT NULL,
                consumer_subject_id TEXT NOT NULL,
                kind TEXT NOT NULL
                    CHECK (kind IN ('reserve','charge','release','reconcile','top_up')),
                state_after TEXT NOT NULL DEFAULT '',
                credits_delta NUMERIC(18,6) NOT NULL,
                balance_after NUMERIC(18,6) NOT NULL CHECK (balance_after >= 0),
                held_after NUMERIC(18,6) NOT NULL CHECK (held_after >= 0),
                credits NUMERIC(18,6),
                provider_cost_usd NUMERIC(18,6),
                customer_price_usd NUMERIC(18,6),
                customer_price_toman NUMERIC(18,2),
                tariff_version TEXT NOT NULL DEFAULT '',
                reason TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL
            )
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS ai_credit_transaction_turn_idx
            ON ai_credit_transaction (tenant_id, turn_id, created_at)
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS ai_credit_transaction_payer_idx
            ON ai_credit_transaction (tenant_id, payer_subject_id, created_at)
            """
        )
        # The journal is the evidence layer: it may be summed and audited, never
        # edited. The wallet and the reservation move by design; this does not.
        self.connection.execute(
            """
            CREATE OR REPLACE FUNCTION cubi_ai_credit_journal_immutable()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'AI_CREDIT_JOURNAL_APPEND_ONLY';
            END;
            $$
            """
        )
        self.connection.execute(
            "DROP TRIGGER IF EXISTS ai_credit_transaction_immutable ON ai_credit_transaction"
        )
        self.connection.execute(
            """
            CREATE TRIGGER ai_credit_transaction_immutable
            BEFORE UPDATE OR DELETE ON ai_credit_transaction
            FOR EACH ROW EXECUTE FUNCTION cubi_ai_credit_journal_immutable()
            """
        )

    # -- wallets --------------------------------------------------------------
    def wallet(self, tenant_id: str, subject_id: str) -> Optional[Wallet]:
        row = self.connection.execute(
            "SELECT balance_credits, held_credits, updated_at FROM ai_credit_wallet"
            " WHERE tenant_id=%s AND subject_id=%s",
            (tenant_id, subject_id),
        ).fetchone()
        if row is None:
            return None
        return Wallet(
            tenant_id=tenant_id, subject_id=subject_id,
            balance_credits=row[0], held_credits=row[1], updated_at=row[2],
        )

    def open_wallet(self, tenant_id: str, subject_id: str) -> Wallet:
        if not tenant_id or not subject_id:
            raise ValueError("AI_CREDIT_SETTLE_IDENTITY_REQUIRED")
        self.connection.execute(
            """
            INSERT INTO ai_credit_wallet (tenant_id, subject_id, balance_credits, held_credits, updated_at)
            VALUES (%s, %s, 0, 0, %s)
            ON CONFLICT (tenant_id, subject_id) DO NOTHING
            """,
            (tenant_id, subject_id, _now()),
        )
        wallet = self.wallet(tenant_id, subject_id)
        if wallet is None:
            raise ValueError("AI_CREDIT_SETTLE_WALLET_READBACK_FAILED")
        return wallet

    def top_up(self, tenant_id: str, subject_id: str, *, credits: Any, reference: str) -> Wallet:
        amount = _cred(credits, "top_up")
        if amount <= _ZERO:
            raise ValueError("AI_CREDIT_SETTLE_TOP_UP_AMOUNT_INVALID")
        if not _text(reference):
            raise ValueError("AI_CREDIT_SETTLE_TOP_UP_REFERENCE_REQUIRED")
        self.open_wallet(tenant_id, subject_id)
        row = self.connection.execute(
            """
            UPDATE ai_credit_wallet
               SET balance_credits = balance_credits + %s, updated_at = %s
             WHERE tenant_id=%s AND subject_id=%s
            RETURNING balance_credits, held_credits
            """,
            (amount, _now(), tenant_id, subject_id),
        ).fetchone()
        if row is None:
            raise ValueError(f"AI_CREDIT_SETTLE_WALLET_NOT_FOUND:{subject_id}")
        wallet = Wallet(
            tenant_id=tenant_id, subject_id=subject_id,
            balance_credits=row[0], held_credits=row[1], updated_at=_now(),
        )
        self._journal_write(
            _top_up_transaction(
                tenant_id, subject_id, amount, wallet.balance_credits, wallet.held_credits, reference
            )
        )
        return wallet

    # -- lifecycle ------------------------------------------------------------
    def reserve(
        self,
        *,
        turn_id: str,
        tenant_id: str,
        subject: str,
        quote: PriceQuote,
        idempotency_key: str,
        consumer_subject_id: str = "",
        payer_subject_id: str = "",
        estimate_basis: str = "",
    ) -> SettlementResult:
        facts = _quote_facts(quote)
        payer = _text(payer_subject_id) or _text(consumer_subject_id)
        consumer = _text(consumer_subject_id) or payer
        if not tenant_id or not payer or not consumer:
            raise ValueError("AI_CREDIT_SETTLE_IDENTITY_REQUIRED")
        if not _text(idempotency_key):
            raise ValueError("AI_CREDIT_SETTLE_IDEMPOTENCY_KEY_REQUIRED")
        amount = facts["credits"]
        seen = self._read_reservation(tenant_id, turn_id)
        if seen is not None:
            return SettlementResult(reservation=seen, effect=EFFECT_REPLAYED)
        clash = self.connection.execute(
            "SELECT turn_id FROM ai_credit_reservation WHERE tenant_id=%s AND idempotency_key=%s",
            (tenant_id, idempotency_key),
        ).fetchone()
        if clash is not None and clash[0] != turn_id:
            raise ValueError(f"AI_CREDIT_SETTLE_IDEMPOTENCY_CONFLICT:{idempotency_key}")
        wallet = self._lock_wallet(tenant_id, payer)
        if wallet is None:
            raise ValueError(f"AI_CREDIT_SETTLE_WALLET_NOT_FOUND:{payer}")
        shortfall = f"AI_CREDIT_SETTLE_INSUFFICIENT_BALANCE:{payer}:{amount}:{wallet.spendable_credits}"
        if wallet.spendable_credits < amount:
            raise ValueError(shortfall)
        # One conditional UPDATE is the whole concurrency guard: it either moves
        # the hold or returns nothing, so two simultaneous requests cannot both
        # spend the same spendable credit.
        moved = self.connection.execute(
            """
            UPDATE ai_credit_wallet
               SET held_credits = held_credits + %s, updated_at = %s
             WHERE tenant_id=%s AND subject_id=%s AND balance_credits - held_credits >= %s
            RETURNING balance_credits, held_credits
            """,
            (amount, _now(), tenant_id, payer, amount),
        ).fetchone()
        if moved is None:
            raise ValueError(shortfall)
        stamp = _now()
        provider_id, model_id, _service = split_subject(subject)
        res = Reservation(
            turn_id=turn_id,
            tenant_id=tenant_id,
            payer_subject_id=payer,
            consumer_subject_id=consumer,
            subject=subject,
            state=STATE_RESERVED,
            reserved_credits=amount,
            provider_id=provider_id,
            model_id=model_id,
            idempotency_key=_text(idempotency_key, 128),
            estimate_basis=_text(estimate_basis, BASIS_LIMIT),
            estimate_provider_cost_usd=facts["provider_cost_usd"],
            estimate_customer_price_usd=facts["customer_price_usd"],
            estimate_customer_price_toman=facts["customer_price_toman"],
            estimate_tariff_version=facts["tariff_version"],
            estimate_policy_version=facts["policy_version"],
            estimate_valuation_version=facts["valuation_version"],
            reserved_at=stamp,
            updated_at=stamp,
        )
        self.connection.execute(_RESERVATION_INSERT, _reservation_values(res))
        stored = self._read_reservation(tenant_id, turn_id)
        if stored is None:
            raise ValueError("AI_CREDIT_SETTLE_RESERVATION_INSTALL_READBACK_FAILED")
        if (
            stored.payer_subject_id != payer
            or stored.reserved_credits != amount
            or stored.consumer_subject_id != consumer
        ):
            # A concurrent twin holds this turn_id with different facts. Charging
            # the caller's estimate against someone else's hold is not an option.
            raise ValueError(f"AI_CREDIT_SETTLE_RESERVATION_CONFLICT:{turn_id}")
        self._journal_write(
            self._journal_row(
                stored,
                kind=JOURNAL_RESERVE,
                state_after=STATE_RESERVED,
                credits_delta=_ZERO,
                balance_after=moved[0],
                held_after=moved[1],
                credits=amount,
            )
        )
        return SettlementResult(reservation=stored, effect=EFFECT_RESERVED)

    def get(self, tenant_id: str, turn_id: str) -> Optional[Reservation]:
        return self._read_reservation(tenant_id, turn_id)

    def settle(
        self,
        tenant_id: str,
        turn_id: str,
        *,
        catalog: PricingCatalog,
        usage: Mapping[str, Any],
        outcome: str = "answer",
        as_of: Optional[datetime] = None,
    ) -> SettlementResult:
        if outcome not in RESERVATION_OUTCOMES:
            raise ValueError(f"AI_CREDIT_SETTLE_OUTCOME_UNKNOWN:{outcome}")
        res = self._lock_reservation(tenant_id, turn_id)
        if res.state == STATE_SETTLED:
            return SettlementResult(reservation=res, effect=EFFECT_REPLAYED)
        _require_not_terminal(res)
        if not usage:
            return self._reconcile(res, reason="usage_unreported")
        try:
            quote = price_usage(catalog, res.subject, usage, as_of=as_of)
            facts = _quote_facts(quote)
        except ValueError as error:
            return self._reconcile(res, reason=_text(str(error), REASON_LIMIT))
        wallet = self._lock_wallet(tenant_id, res.payer_subject_id)
        if wallet is None:
            return self._reconcile(res, reason="wallet_unavailable")
        charge = facts["credits"]
        moved = self.connection.execute(
            """
            UPDATE ai_credit_wallet
               SET balance_credits = balance_credits - %s,
                   held_credits = held_credits - %s,
                   updated_at = %s
             WHERE tenant_id=%s AND subject_id=%s
               AND balance_credits >= %s AND held_credits >= %s
            RETURNING balance_credits, held_credits
            """,
            (
                charge, res.reserved_credits, _now(), tenant_id, res.payer_subject_id,
                charge, res.reserved_credits,
            ),
        ).fetchone()
        if moved is None:
            # The real cost no longer fits the wallet. Neither charging a partial
            # amount nor releasing the hold is honest, so the turn waits (84721 §4).
            return self._reconcile(res, reason="cost_exceeds_balance")
        stamp = _now()
        flipped = self.connection.execute(
            """
            UPDATE ai_credit_reservation
               SET state=%s, settled_credits=%s, surplus_credits=%s, over_run_credits=%s,
                   outcome=%s, state_reason=%s, provider_cost_usd=%s, customer_price_usd=%s,
                   customer_price_toman=%s, line_costs_json=%s, tariff_version=%s,
                   policy_version=%s, valuation_version=%s, settled_at=%s, updated_at=%s
             WHERE tenant_id=%s AND turn_id=%s
               AND state IN ('reserved','reconciling')
            RETURNING turn_id
            """,
            (
                STATE_SETTLED, charge, max(_ZERO, res.reserved_credits - charge),
                max(_ZERO, charge - res.reserved_credits), outcome, "",
                facts["provider_cost_usd"], facts["customer_price_usd"],
                facts["customer_price_toman"], _line_costs_json(facts["line_costs_usd"]),
                facts["tariff_version"], facts["policy_version"], facts["valuation_version"],
                stamp, stamp, tenant_id, res.turn_id,
            ),
        ).fetchone()
        # ``_lock_reservation`` already serialises this row, so an unmatched flip is
        # unreachable through the public API; it is checked because a caller that
        # bypasses the lock must fail loudly rather than double-charge quietly.
        if flipped is None:
            raise ValueError("AI_CREDIT_SETTLE_UPDATE_UNVERIFIED")
        after = self._read_reservation(tenant_id, res.turn_id)
        if after is None or after.state != STATE_SETTLED:
            raise ValueError("AI_CREDIT_SETTLE_UPDATE_UNVERIFIED")
        self._journal_write(
            self._journal_row(
                after,
                kind=JOURNAL_CHARGE,
                state_after=STATE_SETTLED,
                credits_delta=-charge,
                balance_after=moved[0],
                held_after=moved[1],
                credits=charge,
                provider_cost_usd=facts["provider_cost_usd"],
                customer_price_usd=facts["customer_price_usd"],
                customer_price_toman=facts["customer_price_toman"],
                tariff_version=facts["tariff_version"],
            )
        )
        return SettlementResult(reservation=after, effect=EFFECT_SETTLED)

    def release(self, tenant_id: str, turn_id: str, *, reason: str) -> SettlementResult:
        if not _text(reason):
            raise ValueError("AI_CREDIT_SETTLE_RELEASE_REASON_REQUIRED")
        res = self._lock_reservation(tenant_id, turn_id)
        if res.state == STATE_RELEASED:
            return SettlementResult(reservation=res, effect=EFFECT_REPLAYED)
        _require_not_terminal(res)
        moved = self.connection.execute(
            """
            UPDATE ai_credit_wallet
               SET held_credits = held_credits - %s, updated_at = %s
             WHERE tenant_id=%s AND subject_id=%s AND held_credits >= %s
            RETURNING balance_credits, held_credits
            """,
            (res.reserved_credits, _now(), tenant_id, res.payer_subject_id, res.reserved_credits),
        ).fetchone()
        if moved is None:
            raise ValueError(f"AI_CREDIT_SETTLE_WALLET_NOT_FOUND:{res.payer_subject_id}")
        flipped = self.connection.execute(
            """
            UPDATE ai_credit_reservation
               SET state=%s, released_credits=%s, state_reason=%s, updated_at=%s
             WHERE tenant_id=%s AND turn_id=%s
               AND state IN ('reserved','reconciling')
            RETURNING turn_id
            """,
            (
                STATE_RELEASED, res.reserved_credits, _text(reason, REASON_LIMIT), _now(),
                tenant_id, res.turn_id,
            ),
        ).fetchone()
        if flipped is None:
            raise ValueError("AI_CREDIT_SETTLE_UPDATE_UNVERIFIED")
        after = self._read_reservation(tenant_id, res.turn_id)
        if after is None or after.state != STATE_RELEASED:
            raise ValueError("AI_CREDIT_SETTLE_UPDATE_UNVERIFIED")
        self._journal_write(
            self._journal_row(
                after,
                kind=JOURNAL_RELEASE,
                state_after=STATE_RELEASED,
                credits_delta=_ZERO,
                balance_after=moved[0],
                held_after=moved[1],
                credits=res.reserved_credits,
                reason=_text(reason, REASON_LIMIT),
            )
        )
        return SettlementResult(reservation=after, effect=EFFECT_RELEASED)

    def mark_reconciling(self, tenant_id: str, turn_id: str, *, reason: str) -> SettlementResult:
        if not _text(reason):
            raise ValueError("AI_CREDIT_SETTLE_RECONCILE_REASON_REQUIRED")
        res = self._lock_reservation(tenant_id, turn_id)
        if res.state == STATE_RECONCILING:
            return SettlementResult(reservation=res, effect=EFFECT_REPLAYED)
        _require_not_terminal(res)
        return self._reconcile(res, reason=_text(reason, REASON_LIMIT))

    # -- reads ----------------------------------------------------------------
    def reservations(
        self,
        tenant_id: str,
        *,
        payer_subject_id: str = "",
        consumer_subject_id: str = "",
        state: str = "",
        limit: int = 100,
    ) -> Tuple[Reservation, ...]:
        sql = _RESERVATION_SELECT + " tenant_id=%s"
        params: List[Any] = [tenant_id]
        if payer_subject_id:
            sql += " AND payer_subject_id=%s"
            params.append(payer_subject_id)
        if consumer_subject_id:
            sql += " AND consumer_subject_id=%s"
            params.append(consumer_subject_id)
        if state:
            sql += " AND state=%s"
            params.append(state)
        sql += " ORDER BY reserved_at, turn_id LIMIT %s"
        params.append(max(1, int(limit)))
        return tuple(_reservation_from_row(r) for r in self.connection.execute(sql, tuple(params)).fetchall())

    def journal(self, tenant_id: str, turn_id: str) -> Tuple[CreditTransaction, ...]:
        rows = self.connection.execute(
            _JOURNAL_SELECT + " tenant_id=%s AND turn_id=%s ORDER BY created_at, transaction_id",
            (tenant_id, turn_id),
        ).fetchall()
        return tuple(_journal_from_row(r) for r in rows)

    def summary(self, tenant_id: str) -> Dict[str, object]:
        return summarise(self.reservations(tenant_id, limit=10_000))

    def reconcile_wallet(self, tenant_id: str, subject_id: str) -> Dict[str, object]:
        """Re-derive the wallet from its journal and its open holds, then compare.

        This is the answer to 84721 §1's "no parallel balances the user cannot
        reconcile": the wallet row is not a second truth, it is a cache whose
        numbers must equal the sum of its own journal.
        """
        balance_row = self.connection.execute(
            "SELECT COALESCE(SUM(credits_delta), 0) FROM ai_credit_transaction"
            " WHERE tenant_id=%s AND payer_subject_id=%s",
            (tenant_id, subject_id),
        ).fetchone()
        journal_balance = _cred((balance_row or [_ZERO])[0], "journal_balance")
        open_held = _ZERO
        for state in OPEN_STATES:
            row = self.connection.execute(
                "SELECT COALESCE(SUM(reserved_credits), 0) FROM ai_credit_reservation"
                " WHERE tenant_id=%s AND payer_subject_id=%s AND state=%s",
                (tenant_id, subject_id, state),
            ).fetchone()
            if row is not None and row[0] is not None:
                open_held += _cred(row[0], "open_held")
        wallet = self.wallet(tenant_id, subject_id)
        balance = wallet.balance_credits if wallet else _ZERO
        held = wallet.held_credits if wallet else _ZERO
        return {
            "tenant_id": tenant_id,
            "subject_id": subject_id,
            "journal_balance": str(journal_balance),
            "wallet_balance": str(balance),
            "open_held": str(open_held),
            "wallet_held": str(held),
            "matches": journal_balance == balance and open_held == held,
        }

    # -- internals ------------------------------------------------------------
    def _read_reservation(self, tenant_id: str, turn_id: str) -> Optional[Reservation]:
        row = self.connection.execute(
            _RESERVATION_SELECT + " tenant_id=%s AND turn_id=%s", (tenant_id, turn_id)
        ).fetchone()
        return None if row is None else _reservation_from_row(row)

    def _lock_reservation(self, tenant_id: str, turn_id: str) -> Reservation:
        row = self.connection.execute(
            _RESERVATION_SELECT + " tenant_id=%s AND turn_id=%s FOR UPDATE", (tenant_id, turn_id)
        ).fetchone()
        if row is None:
            raise ValueError(f"AI_CREDIT_SETTLE_RESERVATION_UNKNOWN:{turn_id}")
        return _reservation_from_row(row)

    def _lock_wallet(self, tenant_id: str, subject_id: str) -> Optional[Wallet]:
        row = self.connection.execute(
            "SELECT balance_credits, held_credits FROM ai_credit_wallet"
            " WHERE tenant_id=%s AND subject_id=%s FOR UPDATE",
            (tenant_id, subject_id),
        ).fetchone()
        if row is None:
            return None
        return Wallet(
            tenant_id=tenant_id, subject_id=subject_id,
            balance_credits=row[0], held_credits=row[1], updated_at=_now(),
        )

    def _reconcile(self, res: Reservation, *, reason: str) -> SettlementResult:
        if res.state == STATE_RECONCILING:
            return SettlementResult(reservation=res, effect=EFFECT_REPLAYED)
        wallet = self.wallet(res.tenant_id, res.payer_subject_id)
        parked = self.connection.execute(
            "UPDATE ai_credit_reservation SET state=%s, state_reason=%s, updated_at=%s"
            " WHERE tenant_id=%s AND turn_id=%s"
            " AND state IN ('reserved','reconciling') RETURNING turn_id",
            (STATE_RECONCILING, reason, _now(), res.tenant_id, res.turn_id),
        ).fetchone()
        # A turn that has already been charged or refunded is never dragged back
        # into reconciliation, whatever the caller believed when it started.
        if parked is None:
            raise ValueError("AI_CREDIT_SETTLE_UPDATE_UNVERIFIED")
        after = self._read_reservation(res.tenant_id, res.turn_id)
        if after is None or after.state != STATE_RECONCILING:
            raise ValueError("AI_CREDIT_SETTLE_UPDATE_UNVERIFIED")
        self._journal_write(
            self._journal_row(
                after,
                kind=JOURNAL_RECONCILE,
                state_after=STATE_RECONCILING,
                credits_delta=_ZERO,
                balance_after=wallet.balance_credits if wallet else _ZERO,
                held_after=wallet.held_credits if wallet else _ZERO,
                credits=res.reserved_credits,
                reason=reason,
            )
        )
        return SettlementResult(reservation=after, effect=EFFECT_RECONCILED)

    def _journal_write(self, row: CreditTransaction) -> None:
        self.connection.execute(_JOURNAL_INSERT, _journal_values(row))
        seen = self.connection.execute(
            "SELECT 1 FROM ai_credit_transaction WHERE transaction_id=%s", (row.transaction_id,)
        ).fetchone()
        if seen is None:
            # A balance movement the journal cannot prove did not happen is not
            # accounting; the caller's transaction must not stand behind it.
            raise ValueError("AI_CREDIT_SETTLE_JOURNAL_WRITE_UNVERIFIED")

    _journal_row = staticmethod(_journal_row_for)
