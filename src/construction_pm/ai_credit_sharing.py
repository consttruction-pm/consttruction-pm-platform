"""Shared wallet — the owner pays, the member consumes, under caps the owner set.

Mission 84721 §6 asks for one thing that a wallet and a lifecycle do not give you:
a wallet belongs to a subject (``ai_credit_wallet.subject_id``) while the credit is
*spent by somebody else*. The lifecycle already records both halves of that fact —
every reservation carries ``payer_subject_id`` and ``consumer_subject_id`` — but it
has no opinion about whether the consumer was allowed to spend the payer's credit,
how much of it, on which kind of service, or for how long. This module is that
opinion, and it is deliberately the only place that holds it.

Two tables, created by migration step 79 ``ai-credit-sharing``:

* ``ai_credit_allocation`` — the live policy rows. One *active* row per
  ``(tenant_id, owner_subject_id, member_subject_id)`` triple (a partial unique
  index enforces it), holding the per-person caps — daily, weekly, monthly — and
  the service-type restriction. ``note`` and ``created_by`` make the row
  attributable, ``version`` moves with every amendment.
* ``ai_credit_allocation_audit`` — the change history §6 demands. Every grant,
  amendment and revocation appends one row with the field-by-field diff, the
  actor, the reason and the version it produced. UPDATE and DELETE are refused by
  a trigger, so "who raised this cap, and when" stays answerable after the fact.

There is **no usage table here**. Caps are computed from the lifecycle's own
``ai_credit_reservation`` rows: settled turns contribute what they were charged,
turns still open contribute their hold, released turns contribute nothing. A
second copy of consumption would be exactly the parallel balance 84721 §1 forbids,
and it would drift the moment a turn settled. Both stores read the same facts
through the same classification function, so the in-memory twin and the Postgres
store cannot disagree about what a member has spent.

Three rules shape every method. **Sharing is opt-in and fail-closed**: a member
with no active allocation cannot spend the owner's credit, and a cap that cannot be
evaluated — no lifecycle attached, a usage read that hit its row limit — is a
denial (``AI_CREDIT_SHARE_USAGE_UNAVAILABLE``), never a silent pass. **Money stays
owned by the owner**: nothing here touches a wallet, a reservation or the journal;
a grant, an amendment or a revocation moves zero credits, which is why revoking a
member leaves their settled turns and existing holds alone and stops only the next
request. **A credit permission is not a project permission**: a decision says
whether a spend may be charged, and its customer projection carries no project,
role or entitlement fact — tenant isolation and project access are decided
elsewhere and are never widened by a generous allocation.

One gap is stated rather than papered over: a reservation records ``subject``,
provider and model, not a pricing ``service_id``, so historical usage cannot be
attributed per service. Caps therefore count *every* turn a member ran against the
owner's wallet, which is the conservative direction, and the projections report
``service_attribution: "not-recorded-on-the-turn"`` instead of inventing numbers.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, time as day_start, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, Mapping, Optional, Protocol, Sequence, Tuple

from .ai_credit_pricing import CREDIT_PLACES
from .ai_credit_settlement import OPEN_STATES, STATE_RELEASED, STATE_SETTLED

SHARING_CONTRACT_VERSION = "ai-credit-sharing.v1"

STATE_ACTIVE = "active"
STATE_REVOKED = "revoked"
ALLOCATION_STATES = (STATE_ACTIVE, STATE_REVOKED)

CHANGE_GRANT = "grant"
CHANGE_AMEND = "amend"
CHANGE_REVOKE = "revoke"
CHANGE_ACTIONS = (CHANGE_GRANT, CHANGE_AMEND, CHANGE_REVOKE)

PERIOD_DAILY = "daily"
PERIOD_WEEKLY = "weekly"
PERIOD_MONTHLY = "monthly"
PERIODS = (PERIOD_DAILY, PERIOD_WEEKLY, PERIOD_MONTHLY)

ALLOW_ALLOCATION = "AI_CREDIT_SHARE_ALLOWS"
ALLOW_OWNER_SELF = "AI_CREDIT_SHARE_OWNER_SELF"
DENY_ALLOCATION_NOT_FOUND = "AI_CREDIT_SHARE_ALLOCATION_NOT_FOUND"
DENY_SERVICE_NOT_ALLOWED = "AI_CREDIT_SHARE_SERVICE_NOT_ALLOWED"
DENY_REVOKED = "AI_CREDIT_SHARE_REVOKED"
DENY_DAILY_CAP = "AI_CREDIT_SHARE_DAILY_CAP_EXCEEDED"
DENY_WEEKLY_CAP = "AI_CREDIT_SHARE_WEEKLY_CAP_EXCEEDED"
DENY_MONTHLY_CAP = "AI_CREDIT_SHARE_MONTHLY_CAP_EXCEEDED"
DENY_USAGE_UNAVAILABLE = "AI_CREDIT_SHARE_USAGE_UNAVAILABLE"
DENY_CAP_CODES = {
    PERIOD_DAILY: DENY_DAILY_CAP,
    PERIOD_WEEKLY: DENY_WEEKLY_CAP,
    PERIOD_MONTHLY: DENY_MONTHLY_CAP,
}
#: The reasons a caller may be told. Everything else in this module raises,
#: because a malformed request is a bug while an exhausted cap is a policy.
DENY_CODES = (
    DENY_ALLOCATION_NOT_FOUND,
    DENY_SERVICE_NOT_ALLOWED,
    DENY_REVOKED,
    DENY_DAILY_CAP,
    DENY_WEEKLY_CAP,
    DENY_MONTHLY_CAP,
    DENY_USAGE_UNAVAILABLE,
)

#: A usage read that comes back with this many rows is not a window a cap can be
#: promised about, so the decision fails closed instead of counting a prefix.
USAGE_ROW_LIMIT = 5000

REASON_LIMIT = 200
NOTE_LIMIT = 200
ACTOR_LIMIT = 120
SERVICE_ID_LIMIT = 64
SERVICE_COUNT_LIMIT = 32
DEFAULT_USAGE_WINDOW_DAYS = 30

#: A turn's service is not recorded on the lifecycle row, so per-service history
#: cannot be derived. Projections say this instead of inventing numbers.
SERVICE_ATTRIBUTION = "not-recorded-on-the-turn"

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_ZERO = Decimal("0")

_ALLOCATION_COLUMNS = (
    "allocation_id", "tenant_id", "owner_subject_id", "member_subject_id", "state",
    "daily_credits", "weekly_credits", "monthly_credits", "allowed_services_json",
    "restrict_services", "note", "created_by", "created_at", "updated_at", "revoked_at",
    "revoke_reason", "version",
)
#: Everything an ``amend``/``revoke`` rewrites, in the order the UPDATE binds it.
_MUTABLE_COLUMNS = (
    "state", "daily_credits", "weekly_credits", "monthly_credits", "allowed_services_json",
    "restrict_services", "note", "updated_at", "revoked_at", "revoke_reason", "version",
)
_AUDIT_COLUMNS = (
    "change_id", "allocation_id", "tenant_id", "owner_subject_id", "member_subject_id",
    "action", "actor_subject_id", "reason", "changes_json", "version_after", "created_at",
)
_RESERVATION_FACTS = (
    "turn_id", "payer_subject_id", "consumer_subject_id", "state", "reserved_credits",
    "settled_credits", "released_credits", "reserved_at", "settled_at",
)


class _Unset:
    """Separates "leave this cap alone" from "remove this cap"."""

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<unset>"


UNSET = _Unset()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: Optional[datetime]) -> Optional[datetime]:
    if moment is None:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment


def _utc(moment: datetime) -> datetime:
    return _aware(moment).astimezone(timezone.utc)


def _iso(moment: Optional[datetime]) -> Optional[str]:
    stamp = _aware(moment)
    return stamp.isoformat() if stamp else None


def _cred(value: Any, label: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, str, Decimal)):
        raise ValueError(f"AI_CREDIT_SHARE_AMOUNT_INVALID:{label}")
    try:
        return Decimal(str(value)).quantize(CREDIT_PLACES)
    except Exception as error:  # pragma: no cover - Decimal rejects nonsense
        raise ValueError(f"AI_CREDIT_SHARE_AMOUNT_INVALID:{label}") from error


def _cap(value: Any, label: str) -> Optional[Decimal]:
    """A cap is a credit amount, or ``None`` for "this window is uncapped"."""
    if value is None:
        return None
    amount = _cred(value, label)
    if amount < _ZERO:
        raise ValueError(f"AI_CREDIT_SHARE_CAP_NEGATIVE:{label}")
    return amount


def _text(value: Any, limit: int = 0) -> str:
    text = str(value or "")
    return text[:limit] if limit else text


def _actor(value: Any) -> str:
    """Whoever changes a policy has to be named.

    An audit row written by nobody is not an audit row: §6's history is the record an
    owner reads back after a dispute, so a blank actor would make the whole trail
    unfalsifiable. ``revoke`` is the emergency switch and needs it most.
    """
    text = _text(value, ACTOR_LIMIT).strip()
    if not text:
        raise ValueError("AI_CREDIT_SHARE_ACTOR_REQUIRED")
    return text


def _services(values: Any) -> Tuple[str, ...]:
    """Normalised service ids: trimmed, deduplicated, sorted, empty-free.

    An empty tuple is not "no services" — it means the allocation is not
    restricted by service type, which is why ``restrict_services`` is a separate
    fact a caller cannot confuse with an empty list.
    """
    if values is None:
        return ()
    if isinstance(values, str):
        values = [values]
    items = []
    for value in values:
        item = _text(value).strip()
        if item:
            items.append(item[:SERVICE_ID_LIMIT])
    if len(set(items)) > SERVICE_COUNT_LIMIT:
        raise ValueError("AI_CREDIT_SHARE_SERVICE_LIST_TOO_LONG")
    return tuple(sorted(set(items)))


def _services_json(services: Sequence[str]) -> str:
    return json.dumps(list(services), separators=(",", ":"))


def _services_from_json(blob: Any) -> Tuple[str, ...]:
    if not blob:
        return ()
    try:
        loaded = json.loads(str(blob))
    except Exception:  # pragma: no cover - a hand-mangled cell reads as unrestricted
        return ()
    if not isinstance(loaded, list):
        return ()
    return _services(loaded)


def _window_start(moment: datetime, period: str) -> datetime:
    """Start of the calendar window ``period`` that contains ``moment`` (UTC).

    Daily is the UTC calendar day, weekly starts on Monday (ISO), monthly the first
    of the month. Calendar windows rather than rolling ones: an owner who says "100
    credits a day" means a day they can point at, and a rolling window would make
    the same spend allowed or denied depending on the moment it was asked about.
    """
    local = _utc(moment)
    date = local.date()
    if period == PERIOD_DAILY:
        return datetime.combine(date, day_start(), tzinfo=timezone.utc)
    if period == PERIOD_WEEKLY:
        monday = date - timedelta(days=date.weekday())
        return datetime.combine(monday, day_start(), tzinfo=timezone.utc)
    if period == PERIOD_MONTHLY:
        return datetime.combine(date.replace(day=1), day_start(), tzinfo=timezone.utc)
    raise ValueError(f"AI_CREDIT_SHARE_PERIOD_UNKNOWN:{period}")


def _window_end(start: datetime, period: str) -> datetime:
    """First instant after the window that opened at ``start`` (exclusive).

    A calendar window has both edges. Attributing a turn to the period its own moment
    falls in means asking about last Tuesday reports last Tuesday, and a turn dated
    after the instant being asked about cannot inflate a window that has already
    closed — which is what makes the same numbers usable as a cap and as a statement.
    """
    if period == PERIOD_DAILY:
        return start + timedelta(days=1)
    if period == PERIOD_WEEKLY:
        return start + timedelta(days=7)
    if period == PERIOD_MONTHLY:
        first = start.date().replace(day=1)
        following = (first + timedelta(days=32)).replace(day=1)
        return datetime.combine(following, day_start(), tzinfo=timezone.utc)
    raise ValueError(f"AI_CREDIT_SHARE_PERIOD_UNKNOWN:{period}")


@dataclass(frozen=True)
class Allocation:
    """One owner's standing leave for one member to spend their credit."""

    allocation_id: str
    tenant_id: str
    owner_subject_id: str
    member_subject_id: str
    state: str = STATE_ACTIVE
    daily_credits: Optional[Decimal] = None
    weekly_credits: Optional[Decimal] = None
    monthly_credits: Optional[Decimal] = None
    allowed_service_ids: Tuple[str, ...] = ()
    restrict_services: bool = False
    note: str = ""
    created_by: str = ""
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None
    revoke_reason: str = ""
    version: int = 1

    def __post_init__(self) -> None:
        if not self.tenant_id or not self.owner_subject_id or not self.member_subject_id:
            raise ValueError("AI_CREDIT_SHARE_IDENTITY_REQUIRED")
        if self.owner_subject_id == self.member_subject_id:
            # An owner spending their own wallet is not a shared spend; storing a
            # row for it would invent an audit trail for doing nothing.
            raise ValueError("AI_CREDIT_SHARE_SELF_ALLOCATION")
        if self.state not in ALLOCATION_STATES:
            raise ValueError(f"AI_CREDIT_SHARE_STATE_UNKNOWN:{self.state}")
        object.__setattr__(self, "daily_credits", _cap(self.daily_credits, "daily_credits"))
        object.__setattr__(self, "weekly_credits", _cap(self.weekly_credits, "weekly_credits"))
        object.__setattr__(self, "monthly_credits", _cap(self.monthly_credits, "monthly_credits"))
        object.__setattr__(self, "allowed_service_ids", _services(self.allowed_service_ids))
        object.__setattr__(self, "restrict_services", bool(self.restrict_services))
        if self.restrict_services and not self.allowed_service_ids:
            # "restricted to nothing" would silently freeze a member; an owner who
            # means that caps the windows to zero instead.
            raise ValueError("AI_CREDIT_SHARE_SERVICE_RESTRICTION_EMPTY")
        object.__setattr__(self, "note", _text(self.note, NOTE_LIMIT))
        object.__setattr__(self, "created_by", _text(self.created_by, ACTOR_LIMIT))
        object.__setattr__(self, "revoke_reason", _text(self.revoke_reason, REASON_LIMIT))
        if isinstance(self.version, bool) or int(self.version) < 1:
            raise ValueError("AI_CREDIT_SHARE_VERSION_INVALID")
        object.__setattr__(self, "version", int(self.version))

    @property
    def live(self) -> bool:
        return self.state == STATE_ACTIVE

    @property
    def caps(self) -> Mapping[str, Optional[Decimal]]:
        return {
            PERIOD_DAILY: self.daily_credits,
            PERIOD_WEEKLY: self.weekly_credits,
            PERIOD_MONTHLY: self.monthly_credits,
        }

    def cap_for(self, period: str) -> Optional[Decimal]:
        return self.caps[period]

    def grants_service(self, service_id: str) -> bool:
        if not self.restrict_services:
            return True
        return _text(service_id).strip()[:SERVICE_ID_LIMIT] in self.allowed_service_ids

    def cap_view(self) -> Dict[str, Optional[str]]:
        return {period: (None if cap is None else str(cap)) for period, cap in self.caps.items()}

    def customer_view(self) -> Dict[str, object]:
        """What the owner and the member see about the arrangement.

        No provider, model, tariff or cost fact appears here — an allocation is a
        spending policy, and 84721 §2 keeps a supplier price out of customer
        numbers. No project, role or entitlement fact either: §6 is explicit that a
        shared credit never implies project access.
        """
        return {
            "contract_version": SHARING_CONTRACT_VERSION,
            "allocation_id": self.allocation_id,
            "owner_subject_id": self.owner_subject_id,
            "member_subject_id": self.member_subject_id,
            "state": self.state,
            "caps": self.cap_view(),
            "service_restriction": (
                list(self.allowed_service_ids) if self.restrict_services else None
            ),
            "service_attribution": SERVICE_ATTRIBUTION,
            "note": self.note,
            "created_by": self.created_by,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
            "revoked_at": _iso(self.revoked_at),
            "revoke_reason": self.revoke_reason,
            "version": self.version,
        }

    def as_dict(self) -> Dict[str, object]:
        return {**self.customer_view(), "tenant_id": self.tenant_id}


@dataclass(frozen=True)
class AllocationChange:
    """One append-only fact about how an allocation became what it is."""

    change_id: str
    allocation_id: str
    tenant_id: str
    owner_subject_id: str
    member_subject_id: str
    action: str
    actor_subject_id: str
    reason: str
    changes: Tuple[str, ...] = ()
    version_after: int = 1
    at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if self.action not in CHANGE_ACTIONS:
            raise ValueError(f"AI_CREDIT_SHARE_ACTION_UNKNOWN:{self.action}")
        if not self.allocation_id or not self.tenant_id:
            raise ValueError("AI_CREDIT_SHARE_IDENTITY_REQUIRED")
        object.__setattr__(self, "actor_subject_id", _text(self.actor_subject_id, ACTOR_LIMIT))
        object.__setattr__(self, "reason", _text(self.reason, REASON_LIMIT))
        object.__setattr__(self, "changes", tuple(_text(item) for item in self.changes))
        if isinstance(self.version_after, bool) or int(self.version_after) < 1:
            raise ValueError("AI_CREDIT_SHARE_VERSION_INVALID")
        object.__setattr__(self, "version_after", int(self.version_after))

    def customer_view(self) -> Dict[str, object]:
        return {
            "contract_version": SHARING_CONTRACT_VERSION,
            "change_id": self.change_id,
            "allocation_id": self.allocation_id,
            "action": self.action,
            "actor_subject_id": self.actor_subject_id,
            "reason": self.reason,
            "changes": list(self.changes),
            "version_after": self.version_after,
            "at": _iso(self.at),
        }

    def as_dict(self) -> Dict[str, object]:
        return {
            **self.customer_view(),
            "tenant_id": self.tenant_id,
            "owner_subject_id": self.owner_subject_id,
            "member_subject_id": self.member_subject_id,
        }


@dataclass(frozen=True)
class PeriodUsage:
    """What a member has used inside one calendar window of one allocation."""

    period: str
    cap_credits: Optional[Decimal]
    settled_credits: Decimal = _ZERO
    held_credits: Decimal = _ZERO

    @property
    def counted_credits(self) -> Decimal:
        """Charged plus still-held: an in-flight hold has already spent the headroom."""
        return _cred(self.settled_credits + self.held_credits, "counted")

    @property
    def remaining_credits(self) -> Optional[Decimal]:
        if self.cap_credits is None:
            return None
        left = _cred(self.cap_credits, "cap") - self.counted_credits
        return left if left > _ZERO else _ZERO

    def as_dict(self) -> Dict[str, object]:
        return {
            "period": self.period,
            "cap_credits": (
                None if self.cap_credits is None else str(_cred(self.cap_credits, "cap"))
            ),
            "settled_credits": str(self.settled_credits),
            "held_credits": str(self.held_credits),
            "counted_credits": str(self.counted_credits),
            "remaining_credits": (
                None if self.remaining_credits is None else str(self.remaining_credits)
            ),
        }


@dataclass(frozen=True)
class SpendDecision:
    """The answer to "may this member charge this owner's wallet right now?".

    ``allowed`` is the verdict, ``reason_code`` is one of the codes named at the top
    of this module, and ``denials`` keeps every reason seen so an owner debugging a
    refusal sees all the caps that were hit rather than just the first. Asking writes
    nothing: a denial leaves no trace anywhere, in either store.
    """

    tenant_id: str
    member_subject_id: str
    owner_subject_id: str
    allocation_id: str
    service_id: str
    requested_credits: Decimal
    allowed: bool
    reason_code: str
    usage: Mapping[str, PeriodUsage]
    denials: Tuple[str, ...] = ()
    evaluated_at: Optional[datetime] = None
    turns_counted: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "requested_credits", _cred(self.requested_credits, "requested"))
        object.__setattr__(self, "denials", tuple(self.denials))

    def as_dict(self) -> Dict[str, object]:
        return {
            "contract_version": SHARING_CONTRACT_VERSION,
            "allowed": self.allowed,
            "reason_code": self.reason_code,
            "tenant_id": self.tenant_id,
            "member_subject_id": self.member_subject_id,
            "owner_subject_id": self.owner_subject_id,
            "allocation_id": self.allocation_id,
            "service_id": self.service_id,
            "requested_credits": str(self.requested_credits),
            "turns_counted": self.turns_counted,
            "usage": {period: usage.as_dict() for period, usage in self.usage.items()},
            "denials": list(self.denials),
            "service_attribution": SERVICE_ATTRIBUTION,
            "evaluated_at": _iso(self.evaluated_at),
        }

    def customer_view(self) -> Dict[str, object]:
        """The member-facing half of a decision: verdict, reason, own headroom.

        Deliberately absent: any project, workspace, role or entitlement fact and
        any provider cost. A credit verdict is not an access verdict, and a member
        denied a cap must not be told anything about what they may see in the
        product.
        """
        return {
            "contract_version": SHARING_CONTRACT_VERSION,
            "allowed": self.allowed,
            "reason_code": self.reason_code,
            "member_subject_id": self.member_subject_id,
            "owner_subject_id": self.owner_subject_id,
            "service_id": self.service_id,
            "requested_credits": str(self.requested_credits),
            "caps": {period: usage.as_dict() for period, usage in self.usage.items()},
        }


@dataclass(frozen=True)
class _UsageRow:
    """One turn of consumption, reduced to what a cap cares about."""

    turn_id: str
    owner_subject_id: str
    member_subject_id: str
    settled_credits: Decimal
    held_credits: Decimal
    moment: Optional[datetime]

    @property
    def counted(self) -> Decimal:
        return self.settled_credits + self.held_credits


class ReservationSource(Protocol):
    """The one thing sharing needs from the lifecycle: the turn rows.

    ``InMemoryCreditSettlement`` and ``PostgresCreditSettlement`` both satisfy it,
    which is how a cap reads exactly what the wallet reads. The durable sharing
    store issues its own SELECT against ``ai_credit_reservation`` instead, on the
    same connection as its policy rows.
    """

    def reservations(
        self,
        tenant_id: str,
        *,
        payer_subject_id: str = "",
        consumer_subject_id: str = "",
        state: str = "",
        limit: int = 100,
    ) -> Sequence[Any]:
        ...


def _facts_from_reservation(reservation: Any) -> Tuple[Any, ...]:
    """Project a lifecycle row onto the shared ``_RESERVATION_FACTS`` order."""
    return (
        reservation.turn_id,
        reservation.payer_subject_id,
        reservation.consumer_subject_id,
        reservation.state,
        reservation.reserved_credits,
        reservation.settled_credits,
        reservation.released_credits,
        reservation.reserved_at,
        reservation.settled_at,
    )


def _usage_rows(facts: Sequence[Sequence[Any]]) -> Tuple[_UsageRow, ...]:
    """Classify lifecycle rows into consumption — the only place that does it.

    A settled turn contributes what it was charged at the moment it settled; a turn
    in an open state contributes its whole hold at the moment it reserved; a
    released turn consumed nothing so it contributes zero credits.
    """
    rows = []
    for fact in facts:
        cell = dict(zip(_RESERVATION_FACTS, fact))
        state = _text(cell["state"])
        settled = _ZERO
        held = _ZERO
        if state == STATE_SETTLED:
            settled = _cred(cell["settled_credits"] if cell["settled_credits"] is not None
                            else _ZERO, "settled_credits")
        elif state in OPEN_STATES:
            held = _cred(cell["reserved_credits"] if cell["reserved_credits"] is not None
                         else _ZERO, "reserved_credits")
        elif state != STATE_RELEASED:  # pragma: no cover - the schema CHECK forbids it
            raise ValueError(f"AI_CREDIT_SHARE_STATE_UNKNOWN:{state}")
        moment = _aware(cell["settled_at"]) if state == STATE_SETTLED else None
        if moment is None:
            moment = _aware(cell["reserved_at"])
        rows.append(
            _UsageRow(
                turn_id=_text(cell["turn_id"]),
                owner_subject_id=_text(cell["payer_subject_id"]),
                member_subject_id=_text(cell["consumer_subject_id"]),
                settled_credits=settled,
                held_credits=held,
                moment=moment,
            )
        )
    return tuple(rows)


def _pair_rows(
    rows: Sequence[_UsageRow], *, owner_subject_id: str = "", member_subject_id: str = ""
) -> Tuple[_UsageRow, ...]:
    return tuple(
        row
        for row in rows
        if (not owner_subject_id or row.owner_subject_id == owner_subject_id)
        and (not member_subject_id or row.member_subject_id == member_subject_id)
    )


def _window_usage(
    rows: Sequence[_UsageRow],
    caps: Mapping[str, Optional[Decimal]],
    as_of: datetime,
) -> Dict[str, PeriodUsage]:
    """Charge every turn of the pair to each of its three calendar windows.

    A turn belongs to the day, week and month its own moment falls in, so asking about
    a period reports that period's spend: neither a rolling window nor "everything
    since the period opened", which would make a statement about last Tuesday depend
    on when it is read.

    No service filter: the lifecycle row carries no service id, so a cap counts the
    member's whole usage even when the allocation restricts which services may run.
    That over-counts, which is the safe direction; §6's service restriction is still
    enforced at the gate, and ``SERVICE_ATTRIBUTION`` is what we admit about
    history.
    """
    usage: Dict[str, PeriodUsage] = {}
    for period in PERIODS:
        start = _window_start(as_of, period)
        end = _window_end(start, period)
        inside = [
            row
            for row in rows
            if row.moment is not None and start <= _utc(row.moment) < end
        ]
        usage[period] = PeriodUsage(
            period,
            caps.get(period),
            _cred(sum((row.settled_credits for row in inside), _ZERO), "settled"),
            _cred(sum((row.held_credits for row in inside), _ZERO), "held"),
        )
    return usage


_UNCAPPED: Mapping[str, Optional[Decimal]] = {period: None for period in PERIODS}


def _sort_allocations(
    allocations: Sequence[Allocation], *, newest_first: bool = False
) -> Tuple[Allocation, ...]:
    return tuple(
        sorted(
            allocations,
            key=lambda item: (_aware(item.created_at) or _EPOCH, item.allocation_id),
            reverse=newest_first,
        )
    )


def _matching(
    allocations: Sequence[Allocation],
    *,
    owner_subject_id: str,
    member_subject_id: str,
    service_id: str,
) -> Tuple[Tuple[Allocation, ...], bool, bool, bool]:
    """Live allocations that could cover this request, plus what was seen on the way.

    Returns ``(candidates, saw_live, saw_service, saw_revoked)``. Those three flags
    are what let a denial name the real reason: never having been granted is a
    different answer from "granted, but not for that service", and both differ from
    "the owner cut this off".
    """
    pair = tuple(
        item
        for item in allocations
        if (not owner_subject_id or item.owner_subject_id == owner_subject_id)
        and (not member_subject_id or item.member_subject_id == member_subject_id)
    )
    if not pair:
        return (), False, False, False
    live = tuple(item for item in pair if item.live)
    candidates = tuple(item for item in live if item.grants_service(service_id))
    if candidates:
        return _sort_allocations(candidates), True, True, False
    # Nothing can serve the request: say which of the two reasons it is, because an
    # owner told "not allowed" needs to know whether to re-grant or to re-scope.
    return (), bool(live), False, any(not item.live for item in pair)


def _unmet_reason(saw_live: bool, saw_service: bool, saw_revoked: bool) -> str:
    if saw_live and not saw_service:
        return DENY_SERVICE_NOT_ALLOWED
    if saw_revoked:
        return DENY_REVOKED
    return DENY_ALLOCATION_NOT_FOUND


def _decide(
    *,
    tenant_id: str,
    member_subject_id: str,
    owner_subject_id: str,
    service_id: str,
    requested: Decimal,
    as_of: datetime,
    candidates: Sequence[Tuple[Allocation, Mapping[str, PeriodUsage]]],
    saw_live_allocation: bool = True,
    saw_service_coverage: bool = True,
    saw_revoked: bool = False,
    usage_available: bool = True,
    explicit_denial: str = "",
    turns_counted: int = 0,
) -> SpendDecision:
    """The whole policy verdict, computed once for both stores.

    Candidates are tried in creation order and the first with headroom wins, so an
    owner who shares from two wallets with the same member stays deterministic
    instead of arbitrary. A named allocation that is revoked denies at once with
    ``DENY_REVOKED``: §6's "cut it off now" has to survive a caller that still holds
    the old id.
    """
    service_id = _text(service_id).strip()[:SERVICE_ID_LIMIT]

    def denied(
        reason: str, codes: Sequence[str], usage: Mapping[str, PeriodUsage] = {}
    ) -> SpendDecision:
        return SpendDecision(
            tenant_id=tenant_id,
            member_subject_id=member_subject_id,
            owner_subject_id=owner_subject_id,
            allocation_id="",
            service_id=service_id,
            requested_credits=requested,
            allowed=False,
            reason_code=reason,
            usage=usage,
            denials=tuple(codes),
            evaluated_at=as_of,
            turns_counted=turns_counted,
        )

    if explicit_denial:
        return denied(explicit_denial, (explicit_denial,))
    if not usage_available:
        return denied(DENY_USAGE_UNAVAILABLE, (DENY_USAGE_UNAVAILABLE,))
    if not candidates:
        reason = _unmet_reason(saw_live_allocation, saw_service_coverage, saw_revoked)
        return denied(reason, (reason,))

    codes: list = []
    blocking: Optional[Mapping[str, PeriodUsage]] = None
    for allocation, usage in candidates:
        blocked = ""
        for period in PERIODS:
            period_usage = usage[period]
            if period_usage.cap_credits is None:
                continue
            if _cred(period_usage.cap_credits, "cap") - period_usage.counted_credits < requested:
                blocked = DENY_CAP_CODES[period]
                break
        if not blocked:
            return SpendDecision(
                tenant_id=tenant_id,
                member_subject_id=member_subject_id,
                owner_subject_id=owner_subject_id,
                allocation_id=allocation.allocation_id,
                service_id=service_id,
                requested_credits=requested,
                allowed=True,
                reason_code=ALLOW_ALLOCATION,
                usage=usage,
                denials=tuple(codes),
                evaluated_at=as_of,
                turns_counted=turns_counted,
            )
        if blocked not in codes:
            codes.append(blocked)
            if blocking is None:
                # The numbers behind the reported reason travel with the denial, so an
                # owner told "daily cap" sees the cap, the charge and the hold that
                # produced it instead of having to ask a second question.
                blocking = usage
    return denied(codes[0], codes, blocking or {})


def _diff(before: Allocation, after: Allocation) -> Tuple[str, ...]:
    """Field-by-field description of a change, for the audit trail."""
    changes: list = []
    for period in PERIODS:
        was, now = before.cap_for(period), after.cap_for(period)
        if was != now:
            changes.append(
                f"{period}_credits: {'none' if was is None else was} -> "
                f"{'none' if now is None else now}"
            )
    if before.allowed_service_ids != after.allowed_service_ids:
        changes.append(
            f"allowed_service_ids: {list(before.allowed_service_ids)} -> "
            f"{list(after.allowed_service_ids)}"
        )
    if before.restrict_services != after.restrict_services:
        changes.append(
            f"restrict_services: {before.restrict_services} -> {after.restrict_services}"
        )
    if before.note != after.note:
        changes.append(
            f"note: {'set' if before.note else 'empty'} -> {'set' if after.note else 'empty'}"
        )
    return tuple(changes)


def _grant_diff(allocation: Allocation) -> Tuple[str, ...]:
    """A grant's audit diff reads from "nothing", because that is what it changed."""
    blank = Allocation(
        allocation_id=allocation.allocation_id,
        tenant_id=allocation.tenant_id,
        owner_subject_id=allocation.owner_subject_id,
        member_subject_id=allocation.member_subject_id,
    )
    return _diff(blank, allocation) + (f"state: none -> {allocation.state}",)


def _change(
    allocation: Allocation,
    *,
    action: str,
    actor_subject_id: str,
    reason: str,
    changes: Sequence[str],
    at: datetime,
) -> AllocationChange:
    return AllocationChange(
        change_id=f"shr-{uuid.uuid4().hex[:20]}",
        allocation_id=allocation.allocation_id,
        tenant_id=allocation.tenant_id,
        owner_subject_id=allocation.owner_subject_id,
        member_subject_id=allocation.member_subject_id,
        action=action,
        actor_subject_id=actor_subject_id,
        reason=reason,
        changes=tuple(changes),
        version_after=allocation.version,
        at=at,
    )


def _allocate_id() -> str:
    return f"alloc-{uuid.uuid4().hex[:20]}"


class CreditSharing(Protocol):
    """What §6 asks an owner to be able to do, as one interface."""

    def grant(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str,
        member_subject_id: str,
        created_by: str = "",
        daily_credits: Any = None,
        weekly_credits: Any = None,
        monthly_credits: Any = None,
        allowed_service_ids: Any = (),
        restrict_services: bool = False,
        note: str = "",
        as_of: Optional[datetime] = None,
    ) -> Allocation:
        ...

    def amend(
        self,
        tenant_id: str,
        allocation_id: str,
        *,
        actor_subject_id: str = "",
        reason: str = "",
        daily_credits: Any = UNSET,
        weekly_credits: Any = UNSET,
        monthly_credits: Any = UNSET,
        allowed_service_ids: Any = UNSET,
        restrict_services: Any = UNSET,
        note: Any = UNSET,
        as_of: Optional[datetime] = None,
    ) -> Allocation:
        ...

    def revoke(
        self,
        tenant_id: str,
        allocation_id: str,
        *,
        actor_subject_id: str = "",
        reason: str,
        as_of: Optional[datetime] = None,
    ) -> Allocation:
        ...

    def allocation(self, tenant_id: str, allocation_id: str) -> Optional[Allocation]:
        ...

    def allocations(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str = "",
        member_subject_id: str = "",
        state: str = "",
        limit: int = 100,
    ) -> Tuple[Allocation, ...]:
        ...

    def history(self, tenant_id: str, allocation_id: str) -> Tuple[AllocationChange, ...]:
        ...

    def authorize(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str,
        member_subject_id: str,
        credits: Any,
        service_id: str = "",
        allocation_id: str = "",
        as_of: Optional[datetime] = None,
    ) -> SpendDecision:
        ...

    def member_usage(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str = "",
        member_subject_id: str = "",
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        as_of: Optional[datetime] = None,
        limit: int = 50,
    ) -> Dict[str, object]:
        ...


class SharingPolicy:
    """Policy writes, cap maths and decisions shared by both stores.

    A subclass supplies eight read/write hooks and nothing else. No method here may
    touch a wallet, a reservation or the journal: sharing decides permission,
    settlement moves money — that separation is what keeps a cap change from
    becoming an undocumented refund.
    """

    _lock = threading.RLock()

    # -- writes ---------------------------------------------------------------
    def grant(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str,
        member_subject_id: str,
        created_by: str = "",
        daily_credits: Any = None,
        weekly_credits: Any = None,
        monthly_credits: Any = None,
        allowed_service_ids: Any = (),
        restrict_services: bool = False,
        note: str = "",
        as_of: Optional[datetime] = None,
    ) -> Allocation:
        """Give ``member_subject_id`` leave to spend ``owner_subject_id``'s wallet.

        Re-granting the same triple amends the live row instead of stacking a second
        overlapping policy, because two live allocations for one pair would make
        "what is my cap" unanswerable. An identical re-grant is a replay: the row and
        the audit trail stay as they were.
        """
        if not tenant_id or not owner_subject_id or not member_subject_id:
            raise ValueError("AI_CREDIT_SHARE_IDENTITY_REQUIRED")
        if owner_subject_id == member_subject_id:
            raise ValueError("AI_CREDIT_SHARE_SELF_ALLOCATION")
        who = _actor(created_by)
        stamp = _aware(as_of) or _now()
        wanted = Allocation(
            allocation_id=_allocate_id(),
            tenant_id=tenant_id,
            owner_subject_id=owner_subject_id,
            member_subject_id=member_subject_id,
            daily_credits=_cap(daily_credits, "daily_credits"),
            weekly_credits=_cap(weekly_credits, "weekly_credits"),
            monthly_credits=_cap(monthly_credits, "monthly_credits"),
            allowed_service_ids=_services(allowed_service_ids),
            restrict_services=bool(restrict_services),
            note=_text(note, NOTE_LIMIT),
            created_by=who,
            created_at=stamp,
            updated_at=stamp,
            version=1,
        )
        with self._lock:
            existing = self._live_allocation(tenant_id, owner_subject_id, member_subject_id)
            if existing is None:
                self._insert_allocation(wanted)
                self._append_change(
                    _change(
                        wanted,
                        action=CHANGE_GRANT,
                        actor_subject_id=who,
                        reason="grant",
                        changes=_grant_diff(wanted),
                        at=stamp,
                    )
                )
                created = self._read_allocation(tenant_id, wanted.allocation_id)
                if created is None:
                    raise ValueError("AI_CREDIT_SHARE_ALLOCATION_WRITE_LOST")
                return created
            amended = replace(
                existing,
                daily_credits=wanted.daily_credits,
                weekly_credits=wanted.weekly_credits,
                monthly_credits=wanted.monthly_credits,
                allowed_service_ids=wanted.allowed_service_ids,
                restrict_services=wanted.restrict_services,
                note=wanted.note,
                updated_at=stamp,
                version=existing.version + 1,
            )
            changes = _diff(existing, amended)
            if not changes:
                return existing
            self._update_allocation(amended)
            self._append_change(
                _change(
                    amended,
                    action=CHANGE_AMEND,
                    actor_subject_id=who,
                    reason="re-grant",
                    changes=changes,
                    at=stamp,
                )
            )
            stored = self._read_allocation(tenant_id, existing.allocation_id)
            if stored is None or stored.version != amended.version:
                raise ValueError("AI_CREDIT_SHARE_ALLOCATION_WRITE_LOST")
            return stored

    def amend(
        self,
        tenant_id: str,
        allocation_id: str,
        *,
        actor_subject_id: str = "",
        reason: str = "",
        daily_credits: Any = UNSET,
        weekly_credits: Any = UNSET,
        monthly_credits: Any = UNSET,
        allowed_service_ids: Any = UNSET,
        restrict_services: Any = UNSET,
        note: Any = UNSET,
        as_of: Optional[datetime] = None,
    ) -> Allocation:
        """Change a cap or the service restriction, with a diff in the history.

        ``UNSET`` leaves a field alone and ``None`` removes a cap: raising a limit
        and removing one are different acts and the audit row says which. A revoked
        allocation is never amended — it is history, and reviving it would silently
        rewrite what a member was permitted to do last month.
        """
        who = _actor(actor_subject_id)
        stamp = _aware(as_of) or _now()
        with self._lock:
            current = self._read_allocation(tenant_id, allocation_id)
            if current is None:
                raise ValueError(f"AI_CREDIT_SHARE_ALLOCATION_NOT_FOUND:{allocation_id}")
            if not current.live:
                raise ValueError(f"AI_CREDIT_SHARE_REVOKED_IMMUTABLE:{allocation_id}")
            updated = replace(
                current,
                daily_credits=(
                    current.daily_credits
                    if daily_credits is UNSET
                    else _cap(daily_credits, "daily_credits")
                ),
                weekly_credits=(
                    current.weekly_credits
                    if weekly_credits is UNSET
                    else _cap(weekly_credits, "weekly_credits")
                ),
                monthly_credits=(
                    current.monthly_credits
                    if monthly_credits is UNSET
                    else _cap(monthly_credits, "monthly_credits")
                ),
                allowed_service_ids=(
                    current.allowed_service_ids
                    if allowed_service_ids is UNSET
                    else _services(allowed_service_ids)
                ),
                restrict_services=(
                    current.restrict_services
                    if restrict_services is UNSET
                    else bool(restrict_services)
                ),
                note=current.note if note is UNSET else _text(note, NOTE_LIMIT),
                updated_at=stamp,
                version=current.version + 1,
            )
            changes = _diff(current, updated)
            if not changes:
                return current
            self._update_allocation(updated)
            self._append_change(
                _change(
                    updated,
                    action=CHANGE_AMEND,
                    actor_subject_id=who,
                    reason=_text(reason, REASON_LIMIT).strip(),
                    changes=changes,
                    at=stamp,
                )
            )
            stored = self._read_allocation(tenant_id, allocation_id)
            if stored is None or stored.version != updated.version:
                raise ValueError("AI_CREDIT_SHARE_ALLOCATION_WRITE_LOST")
            return stored

    def revoke(
        self,
        tenant_id: str,
        allocation_id: str,
        *,
        actor_subject_id: str = "",
        reason: str,
        as_of: Optional[datetime] = None,
    ) -> Allocation:
        """Cut this member's leave to charge the wallet, now.

        A reason is mandatory: §6's emergency switch is the one act an owner must be
        able to justify later, and an anonymous revocation is unauditable. Nothing is
        refunded — credits already committed before the revocation belong to the
        lifecycle's judgment, not this layer, so only the next request is affected.
        """
        reason_text = _text(reason, REASON_LIMIT).strip()
        if not reason_text:
            raise ValueError("AI_CREDIT_SHARE_REASON_REQUIRED")
        who = _actor(actor_subject_id)
        stamp = _aware(as_of) or _now()
        with self._lock:
            current = self._read_allocation(tenant_id, allocation_id)
            if current is None:
                raise ValueError(f"AI_CREDIT_SHARE_ALLOCATION_NOT_FOUND:{allocation_id}")
            if not current.live:
                return current  # already cut off; the first revocation keeps the record
            revoked = replace(
                current,
                state=STATE_REVOKED,
                revoked_at=stamp,
                revoke_reason=reason_text,
                updated_at=stamp,
                version=current.version + 1,
            )
            self._update_allocation(revoked)
            self._append_change(
                _change(
                    revoked,
                    action=CHANGE_REVOKE,
                    actor_subject_id=who,
                    reason=reason_text,
                    changes=(f"state: {current.state} -> {STATE_REVOKED}",),
                    at=stamp,
                )
            )
            stored = self._read_allocation(tenant_id, allocation_id)
            if stored is None or stored.state != STATE_REVOKED:
                raise ValueError("AI_CREDIT_SHARE_ALLOCATION_WRITE_LOST")
            return stored

    # -- reads ----------------------------------------------------------------
    def allocation(self, tenant_id: str, allocation_id: str) -> Optional[Allocation]:
        if not tenant_id or not allocation_id:
            return None
        with self._lock:
            return self._read_allocation(tenant_id, allocation_id)

    def allocations(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str = "",
        member_subject_id: str = "",
        state: str = "",
        limit: int = 100,
    ) -> Tuple[Allocation, ...]:
        if not tenant_id:
            raise ValueError("AI_CREDIT_SHARE_IDENTITY_REQUIRED")
        if state and state not in ALLOCATION_STATES:
            raise ValueError(f"AI_CREDIT_SHARE_STATE_UNKNOWN:{state}")
        with self._lock:
            rows = self._read_allocations(
                tenant_id,
                owner_subject_id=owner_subject_id,
                member_subject_id=member_subject_id,
                state=state,
            )
        return _sort_allocations(rows, newest_first=True)[: max(1, int(limit))]

    def history(self, tenant_id: str, allocation_id: str) -> Tuple[AllocationChange, ...]:
        if not tenant_id or not allocation_id:
            return ()
        with self._lock:
            return self._read_changes(tenant_id, allocation_id)

    def authorize(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str,
        member_subject_id: str,
        credits: Any,
        service_id: str = "",
        allocation_id: str = "",
        as_of: Optional[datetime] = None,
    ) -> SpendDecision:
        """May ``member_subject_id`` charge ``owner_subject_id`` ``credits`` right now?

        An owner paying for themselves is not a shared spend: there is no allocation
        to consult and their limit is their own wallet balance, which ``reserve()``
        guards. Everyone else is decided by the caps, and a cap that cannot be
        measured denies.
        """
        if not tenant_id or not owner_subject_id or not member_subject_id:
            raise ValueError("AI_CREDIT_SHARE_IDENTITY_REQUIRED")
        requested = _cred(credits, "requested")
        if requested < _ZERO:
            raise ValueError("AI_CREDIT_SHARE_AMOUNT_INVALID:requested")
        stamp = _aware(as_of) or _now()
        service_id = _text(service_id).strip()[:SERVICE_ID_LIMIT]

        with self._lock:
            facts, truncated = self._usage_facts(
                tenant_id,
                owner_subject_id=owner_subject_id,
                member_subject_id=member_subject_id,
            )
            rows = (
                ()
                if owner_subject_id == member_subject_id
                else self._read_allocations(tenant_id, owner_subject_id=owner_subject_id)
            )
            named = self._read_allocation(tenant_id, allocation_id) if allocation_id else None

        pair = _pair_rows(
            _usage_rows(facts),
            owner_subject_id=owner_subject_id,
            member_subject_id=member_subject_id,
        )

        if owner_subject_id == member_subject_id:
            return SpendDecision(
                tenant_id=tenant_id,
                member_subject_id=member_subject_id,
                owner_subject_id=owner_subject_id,
                allocation_id="",
                service_id=service_id,
                requested_credits=requested,
                allowed=True,
                reason_code=ALLOW_OWNER_SELF,
                usage=_window_usage(pair, _UNCAPPED, stamp),
                denials=(),
                evaluated_at=stamp,
                turns_counted=len(pair),
            )

        if named is not None:
            if not named.live:
                return _decide(
                    tenant_id=tenant_id, member_subject_id=member_subject_id,
                    owner_subject_id=owner_subject_id, service_id=service_id,
                    requested=requested, as_of=stamp, candidates=(),
                    explicit_denial=DENY_REVOKED, turns_counted=len(pair),
                )
            if (
                named.member_subject_id != member_subject_id
                or named.owner_subject_id != owner_subject_id
            ):
                # Somebody else's allocation id is not this member's permission.
                return _decide(
                    tenant_id=tenant_id, member_subject_id=member_subject_id,
                    owner_subject_id=owner_subject_id, service_id=service_id,
                    requested=requested, as_of=stamp, candidates=(),
                    explicit_denial=DENY_ALLOCATION_NOT_FOUND, turns_counted=len(pair),
                )

        candidates, saw_live, saw_service, saw_revoked = _matching(
            rows,
            owner_subject_id=owner_subject_id,
            member_subject_id=member_subject_id,
            service_id=service_id,
        )
        scored = [(item, _window_usage(pair, item.caps, stamp)) for item in candidates]
        return _decide(
            tenant_id=tenant_id,
            member_subject_id=member_subject_id,
            owner_subject_id=owner_subject_id,
            service_id=service_id,
            requested=requested,
            as_of=stamp,
            candidates=scored,
            saw_live_allocation=saw_live,
            saw_service_coverage=saw_service,
            saw_revoked=saw_revoked,
            usage_available=not truncated,
            turns_counted=len(pair),
        )

    def member_usage(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str = "",
        member_subject_id: str = "",
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        as_of: Optional[datetime] = None,
        limit: int = 50,
    ) -> Dict[str, object]:
        """Independent per-member consumption — what §6 asks an owner to be able to see.

        The numbers come from the lifecycle's rows, never from a sharing-side copy, so
        a turn appears here the moment it settles and cannot be counted twice. The
        turn count includes released turns on purpose: an owner reviewing a member's
        activity asked for their activity, not only the part that ended up billable.
        ``owner_paid`` is stated per row because the answer to "whose credit went?"
        must never be inferred from whose screen it was.
        """
        if not tenant_id:
            raise ValueError("AI_CREDIT_SHARE_IDENTITY_REQUIRED")
        end = _aware(until) or _aware(as_of) or _now()
        start = _aware(since) or (end - timedelta(days=DEFAULT_USAGE_WINDOW_DAYS))
        with self._lock:
            facts, truncated = self._usage_facts(
                tenant_id,
                owner_subject_id=owner_subject_id,
                member_subject_id=member_subject_id,
            )
            rows = self._read_allocations(
                tenant_id,
                owner_subject_id=owner_subject_id,
                member_subject_id=member_subject_id,
            )
        usage = _pair_rows(
            _usage_rows(facts),
            owner_subject_id=owner_subject_id,
            member_subject_id=member_subject_id,
        )
        bucket: Dict[Tuple[str, str], Dict[str, Any]] = {}
        for row in usage:
            if row.moment is None or not (start <= _utc(row.moment) <= end):
                continue
            entry = bucket.setdefault(
                (row.owner_subject_id, row.member_subject_id),
                {
                    "owner_subject_id": row.owner_subject_id,
                    "member_subject_id": row.member_subject_id,
                    "turns": 0,
                    "settled_credits": _ZERO,
                    "held_credits": _ZERO,
                },
            )
            entry["turns"] += 1
            entry["settled_credits"] += row.settled_credits
            entry["held_credits"] += row.held_credits
        # The most recent arrangement for the pair, live or not: an owner reviewing
        # last month's consumption needs to see that the cap they now remember was
        # revoked, not that no arrangement ever existed.
        latest: Dict[Tuple[str, str], Allocation] = {}
        for item in _sort_allocations(rows, newest_first=True):
            latest.setdefault((item.owner_subject_id, item.member_subject_id), item)
        entries = []
        for key in sorted(bucket):
            entry = bucket[key]
            settled = _cred(entry["settled_credits"], "settled")
            held = _cred(entry["held_credits"], "held")
            allocation = latest.get(key)
            entries.append(
                {
                    "owner_subject_id": entry["owner_subject_id"],
                    "member_subject_id": entry["member_subject_id"],
                    "turns": entry["turns"],
                    "settled_credits": str(settled),
                    "held_credits": str(held),
                    "allocation_id": allocation.allocation_id if allocation else "",
                    "allocation_state": allocation.state if allocation else "none",
                    "caps": (
                        allocation.cap_view()
                        if allocation
                        else {period: None for period in PERIODS}
                    ),
                    "owner_paid": True,
                }
            )
        return {
            "contract_version": SHARING_CONTRACT_VERSION,
            "tenant_id": tenant_id,
            "since": _utc(start).isoformat(),
            "until": _utc(end).isoformat(),
            "rows": entries[: max(1, int(limit))],
            "members": len(entries),
            "total_settled_credits": str(
                _cred(sum((item["settled_credits"] for item in bucket.values()), _ZERO), "total")
            ),
            "total_held_credits": str(
                _cred(sum((item["held_credits"] for item in bucket.values()), _ZERO), "total")
            ),
            "service_attribution": SERVICE_ATTRIBUTION,
            "usage_truncated": truncated,
        }

    # -- shared internals -----------------------------------------------------
    def _live_allocation(
        self, tenant_id: str, owner_subject_id: str, member_subject_id: str
    ) -> Optional[Allocation]:
        existing = self._read_allocations(
            tenant_id, owner_subject_id=owner_subject_id, member_subject_id=member_subject_id
        )
        live = tuple(item for item in existing if item.live)
        return live[0] if live else None


class InMemoryCreditSharing(SharingPolicy):
    """The reference implementation: the same policy over plain dicts.

    Consumption is read through the settlement store given to the constructor, so a
    cap sees exactly what the wallet sees. Without one there is no honest answer to
    "how much has this member used", so ``authorize`` denies rather than treating an
    unknown window as free — a memory fallback is never presented as accounting.
    """

    def __init__(self, settlement: Optional[ReservationSource] = None) -> None:
        self._lock = threading.RLock()
        self.settlement = settlement
        self._allocations: Dict[Tuple[str, str], Allocation] = {}
        self._changes: list = []

    # -- store hooks ----------------------------------------------------------
    def _read_allocations(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str = "",
        member_subject_id: str = "",
        state: str = "",
    ) -> Tuple[Allocation, ...]:
        return tuple(
            item
            for (tenant, _allocation_id), item in self._allocations.items()
            if tenant == tenant_id
            and (not owner_subject_id or item.owner_subject_id == owner_subject_id)
            and (not member_subject_id or item.member_subject_id == member_subject_id)
            and (not state or item.state == state)
        )

    def _read_allocation(self, tenant_id: str, allocation_id: str) -> Optional[Allocation]:
        return self._allocations.get((tenant_id, allocation_id))

    def _insert_allocation(self, allocation: Allocation) -> None:
        self._allocations[(allocation.tenant_id, allocation.allocation_id)] = allocation

    def _update_allocation(self, allocation: Allocation) -> None:
        key = (allocation.tenant_id, allocation.allocation_id)
        if key not in self._allocations:
            raise ValueError(f"AI_CREDIT_SHARE_ALLOCATION_NOT_FOUND:{allocation.allocation_id}")
        self._allocations[key] = allocation

    def _append_change(self, change: AllocationChange) -> None:
        self._changes.append(change)

    def _read_changes(self, tenant_id: str, allocation_id: str) -> Tuple[AllocationChange, ...]:
        rows = [
            row for row in self._changes
            if row.tenant_id == tenant_id and row.allocation_id == allocation_id
        ]
        return tuple(sorted(rows, key=lambda row: (_aware(row.at) or _EPOCH, row.version_after)))

    def _usage_facts(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str = "",
        member_subject_id: str = "",
    ) -> Tuple[Tuple[Any, ...], bool]:
        if self.settlement is None:
            return (), True
        reservations = self.settlement.reservations(
            tenant_id,
            payer_subject_id=owner_subject_id,
            consumer_subject_id=member_subject_id,
            limit=USAGE_ROW_LIMIT,
        )
        return (
            tuple(_facts_from_reservation(item) for item in reservations),
            len(reservations) >= USAGE_ROW_LIMIT,
        )


class PostgresCreditSharing(SharingPolicy):
    """Durable policy rows on the canonical connection wrapper
    (``connection.execute(sql, params)`` — the ledger's and lifecycle's contract).

    The store never commits: the migration runner and the request path own the
    transaction. Consumption is read straight from ``ai_credit_reservation`` on that
    same connection, so an ``authorize`` and the ``reserve`` it protects see one
    transaction's view of the same turns. That is what makes a daily cap real against
    two requests that arrive together, and why sharing keeps no usage table of its
    own.
    """

    placeholder = "%s"

    def __init__(self, connection: Any) -> None:
        self._lock = threading.RLock()
        self.connection = connection

    # -- schema ---------------------------------------------------------------
    def initialize(self) -> None:
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_credit_allocation (
                allocation_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                owner_subject_id TEXT NOT NULL,
                member_subject_id TEXT NOT NULL,
                state TEXT NOT NULL CHECK (state IN ('active','revoked')),
                daily_credits NUMERIC(18,6) CHECK (daily_credits IS NULL OR daily_credits >= 0),
                weekly_credits NUMERIC(18,6) CHECK (weekly_credits IS NULL OR weekly_credits >= 0),
                monthly_credits NUMERIC(18,6) CHECK (monthly_credits IS NULL OR monthly_credits >= 0),
                allowed_services_json TEXT NOT NULL DEFAULT '[]',
                restrict_services BOOLEAN NOT NULL DEFAULT false,
                note TEXT NOT NULL DEFAULT '',
                created_by TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL,
                updated_at TIMESTAMPTZ NOT NULL,
                revoked_at TIMESTAMPTZ,
                revoke_reason TEXT NOT NULL DEFAULT '',
                version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1)
            )
            """
        )
        # One live arrangement per owner/member pair, at the schema level: two
        # overlapping caps would make "what may I spend" unanswerable, and a revoked
        # row must still be readable as history.
        self.connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS ai_credit_allocation_live_idx
            ON ai_credit_allocation (tenant_id, owner_subject_id, member_subject_id)
            WHERE state = 'active'
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS ai_credit_allocation_member_idx
            ON ai_credit_allocation (tenant_id, member_subject_id, state, created_at)
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS ai_credit_allocation_owner_idx
            ON ai_credit_allocation (tenant_id, owner_subject_id, state, created_at)
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_credit_allocation_audit (
                change_id TEXT PRIMARY KEY,
                allocation_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                owner_subject_id TEXT NOT NULL,
                member_subject_id TEXT NOT NULL,
                action TEXT NOT NULL CHECK (action IN ('grant','amend','revoke')),
                actor_subject_id TEXT NOT NULL DEFAULT '',
                reason TEXT NOT NULL DEFAULT '',
                changes_json TEXT NOT NULL DEFAULT '[]',
                version_after INTEGER NOT NULL CHECK (version_after >= 1),
                created_at TIMESTAMPTZ NOT NULL
            )
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS ai_credit_allocation_audit_idx
            ON ai_credit_allocation_audit (tenant_id, allocation_id, created_at)
            """
        )
        # The history is evidence: an owner's defence that a cap was raised by
        # somebody else only holds if the rows cannot be edited.
        self.connection.execute(
            """
            CREATE OR REPLACE FUNCTION cubi_ai_credit_allocation_immutable()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN
                RAISE EXCEPTION 'AI_CREDIT_ALLOCATION_APPEND_ONLY';
            END;
            $$
            """
        )
        self.connection.execute(
            "DROP TRIGGER IF EXISTS ai_credit_allocation_audit_immutable"
            " ON ai_credit_allocation_audit"
        )
        self.connection.execute(
            """
            CREATE TRIGGER ai_credit_allocation_audit_immutable
            BEFORE UPDATE OR DELETE ON ai_credit_allocation_audit
            FOR EACH ROW EXECUTE FUNCTION cubi_ai_credit_allocation_immutable()
            """
        )

    # -- projection -----------------------------------------------------------
    def _allocation_values(self, allocation: Allocation) -> Tuple[Any, ...]:
        return (
            allocation.allocation_id, allocation.tenant_id, allocation.owner_subject_id,
            allocation.member_subject_id, allocation.state, allocation.daily_credits,
            allocation.weekly_credits, allocation.monthly_credits,
            _services_json(allocation.allowed_service_ids), allocation.restrict_services,
            allocation.note, allocation.created_by, allocation.created_at,
            allocation.updated_at, allocation.revoked_at, allocation.revoke_reason,
            allocation.version,
        )

    def _allocation_from_row(self, row: Sequence[Any]) -> Allocation:
        cell = dict(zip(_ALLOCATION_COLUMNS, row))
        return Allocation(
            allocation_id=str(cell["allocation_id"]),
            tenant_id=str(cell["tenant_id"]),
            owner_subject_id=str(cell["owner_subject_id"]),
            member_subject_id=str(cell["member_subject_id"]),
            state=str(cell["state"]),
            daily_credits=cell["daily_credits"],
            weekly_credits=cell["weekly_credits"],
            monthly_credits=cell["monthly_credits"],
            allowed_service_ids=_services_from_json(cell["allowed_services_json"]),
            restrict_services=bool(cell["restrict_services"]),
            note=str(cell["note"] or ""),
            created_by=str(cell["created_by"] or ""),
            created_at=cell["created_at"],
            updated_at=cell["updated_at"],
            revoked_at=cell["revoked_at"],
            revoke_reason=str(cell["revoke_reason"] or ""),
            version=int(cell["version"]),
        )

    def _mutable_values(self, allocation: Allocation) -> Tuple[Any, ...]:
        return (
            allocation.state, allocation.daily_credits, allocation.weekly_credits,
            allocation.monthly_credits, _services_json(allocation.allowed_service_ids),
            allocation.restrict_services, allocation.note, allocation.updated_at,
            allocation.revoked_at, allocation.revoke_reason, allocation.version,
        )

    def _change_values(self, change: AllocationChange) -> Tuple[Any, ...]:
        return (
            change.change_id, change.allocation_id, change.tenant_id,
            change.owner_subject_id, change.member_subject_id, change.action,
            change.actor_subject_id, change.reason,
            json.dumps(list(change.changes), separators=(",", ":")),
            change.version_after, change.at,
        )

    # -- store hooks ----------------------------------------------------------
    def _read_allocations(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str = "",
        member_subject_id: str = "",
        state: str = "",
    ) -> Tuple[Allocation, ...]:
        terms = ["tenant_id=%s"]
        params: list = [tenant_id]
        for column, value in (
            ("owner_subject_id", owner_subject_id),
            ("member_subject_id", member_subject_id),
            ("state", state),
        ):
            if value:
                terms.append(f"{column}=%s")
                params.append(value)
        rows = self.connection.execute(
            f"SELECT {', '.join(_ALLOCATION_COLUMNS)} FROM ai_credit_allocation"
            f" WHERE {' AND '.join(terms)} ORDER BY created_at, allocation_id",
            tuple(params),
        ).fetchall()
        return tuple(self._allocation_from_row(row) for row in rows)

    def _read_allocation(self, tenant_id: str, allocation_id: str) -> Optional[Allocation]:
        row = self.connection.execute(
            f"SELECT {', '.join(_ALLOCATION_COLUMNS)} FROM ai_credit_allocation"
            " WHERE tenant_id=%s AND allocation_id=%s",
            (tenant_id, allocation_id),
        ).fetchone()
        if row is None:
            return None
        return self._allocation_from_row(row)

    def _insert_allocation(self, allocation: Allocation) -> None:
        holders = ", ".join(["%s"] * len(_ALLOCATION_COLUMNS))
        self.connection.execute(
            f"INSERT INTO ai_credit_allocation ({', '.join(_ALLOCATION_COLUMNS)})"
            f" VALUES ({holders}) ON CONFLICT (allocation_id) DO NOTHING",
            self._allocation_values(allocation),
        )

    def _update_allocation(self, allocation: Allocation) -> None:
        assignments = ", ".join(f"{name}=%s" for name in _MUTABLE_COLUMNS)
        rowcount = self.connection.execute(
            f"UPDATE ai_credit_allocation SET {assignments}"
            " WHERE tenant_id=%s AND allocation_id=%s",
            self._mutable_values(allocation) + (allocation.tenant_id, allocation.allocation_id),
        ).rowcount
        if not rowcount:
            raise ValueError(f"AI_CREDIT_SHARE_ALLOCATION_NOT_FOUND:{allocation.allocation_id}")

    def _append_change(self, change: AllocationChange) -> None:
        holders = ", ".join(["%s"] * len(_AUDIT_COLUMNS))
        self.connection.execute(
            f"INSERT INTO ai_credit_allocation_audit ({', '.join(_AUDIT_COLUMNS)})"
            f" VALUES ({holders})",
            self._change_values(change),
        )

    def _read_changes(self, tenant_id: str, allocation_id: str) -> Tuple[AllocationChange, ...]:
        rows = self.connection.execute(
            f"SELECT {', '.join(_AUDIT_COLUMNS)} FROM ai_credit_allocation_audit"
            " WHERE tenant_id=%s AND allocation_id=%s ORDER BY created_at, version_after",
            (tenant_id, allocation_id),
        ).fetchall()
        out = []
        for row in rows:
            cell = dict(zip(_AUDIT_COLUMNS, row))
            try:
                loaded = json.loads(str(cell["changes_json"])) if cell["changes_json"] else []
            except Exception:  # pragma: no cover - defensive read of a hand-edited cell
                loaded = []
            out.append(
                AllocationChange(
                    change_id=str(cell["change_id"]),
                    allocation_id=str(cell["allocation_id"]),
                    tenant_id=str(cell["tenant_id"]),
                    owner_subject_id=str(cell["owner_subject_id"]),
                    member_subject_id=str(cell["member_subject_id"]),
                    action=str(cell["action"]),
                    actor_subject_id=str(cell["actor_subject_id"] or ""),
                    reason=str(cell["reason"] or ""),
                    changes=(
                        tuple(str(item) for item in loaded) if isinstance(loaded, list) else ()
                    ),
                    version_after=int(cell["version_after"]),
                    at=cell["created_at"],
                )
            )
        return tuple(out)

    def _usage_facts(
        self,
        tenant_id: str,
        *,
        owner_subject_id: str = "",
        member_subject_id: str = "",
    ) -> Tuple[Tuple[Any, ...], bool]:
        terms = ["tenant_id=%s"]
        params: list = [tenant_id]
        for column, value in (
            ("payer_subject_id", owner_subject_id),
            ("consumer_subject_id", member_subject_id),
        ):
            if value:
                terms.append(f"{column}=%s")
                params.append(value)
        rows = self.connection.execute(
            f"SELECT {', '.join(_RESERVATION_FACTS)} FROM ai_credit_reservation"
            f" WHERE {' AND '.join(terms)} ORDER BY reserved_at, turn_id LIMIT %s",
            tuple(params) + (USAGE_ROW_LIMIT,),
        ).fetchall()
        return tuple(tuple(row) for row in rows), len(rows) >= USAGE_ROW_LIMIT
