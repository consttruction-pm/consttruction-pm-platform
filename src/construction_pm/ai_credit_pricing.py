"""Server-side credit pricing catalog (mission 84721, closes 63844 gap G6).

The cost/price engine the usage ledger was built to feed. One catalog, one
engine, provider-independent and model-independent:

* A tariff prices a NAMED BILLABLE UNIT (``prompt_tokens``,
  ``completion_tokens``, ``cached_tokens``, or any service-specific unit such
  as ``pages`` or ``minutes``) per a declared ``unit_size``. Nothing about the
  engine is AI-only, which is what lets mission 84721 §7 put non-AI services on
  the same wallet without inventing a second system.
* Prices are never invented. A missing, inactive or expired tariff raises —
  the engine refuses to estimate a provider's price from a default. Cost comes
  from REAL usage (the ledger's five token counts, or a service's own units)
  multiplied by a versioned tariff.
* Customer price is derived, never raw: ``provider_cost / (1 - margin)``. The
  approved baseline is a 40% target gross margin (84721 §2), but the divisor
  lives in a versioned policy object, not in the arithmetic.
* Every quote carries the exact versions that produced it (tariff, policy, FX,
  margin, valuation). A later rate change therefore cannot reprice a past
  transaction: the quote is the immutable evidence of the rates used.
* The value of one CUBI Credit is the owner's decision and is UNSET here
  (84721 §2 forbids guessing it). Until a valuation is configured, a quote
  still yields provider cost and customer price, but ``credits`` is ``None``
  and ``purchase_enabled`` is False with a named reason — so no purchase can
  silently run on a made-up number.

The five token field NAMES match ``ai_usage_ledger.TOKEN_FIELDS`` on purpose:
this engine reads the facts that ledger stores, it does not redefine them.

Two stores sit behind the one ``PricingCatalog`` protocol, mirroring the ledger:
``InMemoryPricingCatalog`` for dev/preview/CI and ``PostgresPricingCatalog`` for
durable operation, whose schema migration step 76 ("ai-credit-pricing") installs.
The tables ship EMPTY — no provider price is seeded anywhere (the FX and margin
baselines in ``PricingPolicy`` are the owner-approved policy parameters of 84721
§2, not prices) — so until an operator installs a versioned tariff every quote
raises ``AI_PRICING_TARIFF_NOT_CONFIGURED`` rather than charging a number this
file invented. Unlike ``ai_usage_ledger`` these tables carry no append-only
trigger: switching a tariff off is operations, not a reprice, and a price change
is a new ``tariff_version`` row rather than an UPDATE.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Protocol, Tuple

PRICING_CONTRACT_VERSION = "ai-credit-pricing.v1"

# Approved financial baseline (mission 84721 §2). These are the SHIPPED DEFAULT
# policy values, each with its own version label: a deployment can install a
# different PricingPolicy without touching this arithmetic, and every quote
# records which policy produced it.
FX_USD_TO_TOMAN_BASELINE = Decimal("300000")
TARGET_GROSS_MARGIN_BASELINE = Decimal("0.40")

# USD maths keeps six decimal places: a fraction of a token costs well under a
# tenth of a cent, and rounding early would silently zero out small turns.
USD_PLACES = Decimal("0.000001")
TOMAN_PLACES = Decimal("0.01")
CREDIT_PLACES = Decimal("0.000001")

_ZERO = Decimal("0")


def _money(value: Decimal, places: Decimal) -> Decimal:
    return value.quantize(places, rounding=ROUND_HALF_UP)


def _dec(value: Any, label: str) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, str, float)):
        raise ValueError(f"AI_PRICING_RATE_INVALID:{label}")
    try:
        return Decimal(str(value))
    except Exception:
        raise ValueError(f"AI_PRICING_RATE_INVALID:{label}") from None


@dataclass(frozen=True)
class UnitRate:
    """Price of one billable unit, expressed per ``unit_size`` units.

    ``unit_size`` is explicit rather than assumed: providers quote per 1K, per
    1M and per item, and baking one convention in would silently misprice the
    rest.
    """

    unit: str
    per_unit_price_usd: Decimal
    unit_size: int = 1_000_000

    def __post_init__(self) -> None:
        if not self.unit:
            raise ValueError("AI_PRICING_UNIT_REQUIRED")
        price = _dec(self.per_unit_price_usd, self.unit)
        if price < _ZERO:
            raise ValueError(f"AI_PRICING_RATE_NEGATIVE:{self.unit}")
        object.__setattr__(self, "per_unit_price_usd", price)
        size = int(self.unit_size)
        if size <= 0:
            raise ValueError(f"AI_PRICING_UNIT_SIZE_INVALID:{self.unit}")
        object.__setattr__(self, "unit_size", size)

    def cost_usd(self, quantity: Decimal) -> Decimal:
        return _money(self.per_unit_price_usd * quantity / Decimal(self.unit_size), USD_PLACES)

    def as_dict(self) -> Dict[str, object]:
        return {
            "unit": self.unit,
            "per_unit_price_usd": str(self.per_unit_price_usd),
            "unit_size": self.unit_size,
        }


@dataclass(frozen=True)
class ModelTariff:
    """A versioned price list for one provider+model, or one non-AI service.

    ``service_id`` is the second naming axis: an AI tariff is keyed by
    (provider_id, model_id), a service tariff by (service_id, ""). Both live in
    one table so a customer sees one catalog and one wallet.
    """

    tariff_version: str
    provider_id: str = ""
    model_id: str = ""
    rates: Tuple[UnitRate, ...] = ()
    service_id: str = ""
    active: bool = True
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not self.tariff_version:
            raise ValueError("AI_PRICING_TARIFF_VERSION_REQUIRED")
        if not self.provider_id and not self.service_id:
            raise ValueError("AI_PRICING_TARIFF_SUBJECT_REQUIRED")
        if not self.rates:
            raise ValueError("AI_PRICING_TARIFF_RATES_REQUIRED")
        keyed = {rate.unit for rate in self.rates}
        if len(keyed) != len(self.rates):
            raise ValueError("AI_PRICING_TARIFF_DUPLICATE_UNIT")
        for when in (self.valid_from, self.valid_until):
            if when is not None and (when.tzinfo is None or when.utcoffset() is None):
                raise ValueError("AI_PRICING_TARIFF_TIMESTAMP_MUST_BE_AWARE")
        if (self.valid_from and self.valid_until and self.valid_from > self.valid_until):
            raise ValueError("AI_PRICING_TARIFF_VALIDITY_INVERTED")
        object.__setattr__(self, "rates", tuple(self.rates))

    @property
    def subject(self) -> str:
        return self.service_id or f"{self.provider_id}/{self.model_id}"

    def applies_at(self, when: datetime) -> bool:
        if not self.active:
            return False
        if self.valid_from and when < self.valid_from:
            return False
        if self.valid_until and when >= self.valid_until:
            return False
        return True

    def rate_for(self, unit: str) -> Optional[UnitRate]:
        for rate in self.rates:
            if rate.unit == unit:
                return rate
        return None

    def as_dict(self) -> Dict[str, object]:
        return {
            "contract_version": PRICING_CONTRACT_VERSION,
            "tariff_version": self.tariff_version,
            "provider_id": self.provider_id,
            "model_id": self.model_id,
            "service_id": self.service_id,
            "active": bool(self.active),
            "valid_from": self.valid_from.isoformat() if self.valid_from else None,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "rates": [rate.as_dict() for rate in self.rates],
        }


@dataclass(frozen=True)
class PricingPolicy:
    """Versioned FX + margin policy. The divisor is derived, never hand-typed."""

    policy_version: str = "pricing-policy-baseline-1"
    fx_rate_usd_to_toman: Decimal = FX_USD_TO_TOMAN_BASELINE
    fx_version: str = "fx-irr-baseline-1"
    target_gross_margin: Decimal = TARGET_GROSS_MARGIN_BASELINE
    margin_version: str = "margin-40-baseline-1"

    def __post_init__(self) -> None:
        if not self.policy_version or not self.fx_version or not self.margin_version:
            raise ValueError("AI_PRICING_POLICY_VERSIONS_REQUIRED")
        fx = _dec(self.fx_rate_usd_to_toman, "fx_rate_usd_to_toman")
        if fx <= _ZERO:
            raise ValueError("AI_PRICING_FX_RATE_MUST_BE_POSITIVE")
        object.__setattr__(self, "fx_rate_usd_to_toman", fx)
        margin = _dec(self.target_gross_margin, "target_gross_margin")
        if margin < _ZERO or margin >= Decimal("1"):
            # 1.0 would divide by zero; anything above is not a margin at all.
            raise ValueError("AI_PRICING_MARGIN_OUT_OF_RANGE")
        object.__setattr__(self, "target_gross_margin", margin)

    @property
    def price_divisor(self) -> Decimal:
        return Decimal("1") - self.target_gross_margin


@dataclass(frozen=True)
class CreditValuation:
    """How many CUBI Credits one Toman buys. The owner's decision, unset today.

    ``credits_per_toman`` stays ``None`` until mission 84721 §2's open question
    (the Rial value of one credit, and the package sizes) is answered. That is
    not a gap to fill by guessing: with no valuation the engine still prices
    consumption, but no credit amount exists and purchases stay disabled.
    """

    credits_per_toman: Optional[Decimal] = None
    valuation_version: str = ""

    def __post_init__(self) -> None:
        if self.credits_per_toman is None:
            if self.valuation_version:
                raise ValueError("AI_PRICING_VALUATION_VERSION_WITHOUT_RATE")
            return
        rate = _dec(self.credits_per_toman, "credits_per_toman")
        if rate <= _ZERO:
            raise ValueError("AI_PRICING_VALUATION_MUST_BE_POSITIVE")
        if not self.valuation_version:
            raise ValueError("AI_PRICING_VALUATION_VERSION_REQUIRED")
        object.__setattr__(self, "credits_per_toman", rate)

    @property
    def configured(self) -> bool:
        return self.credits_per_toman is not None


UNSET_VALUATION = CreditValuation()


@dataclass(frozen=True)
class PriceQuote:
    """The immutable evidence of one pricing decision, versions included."""

    subject: str
    provider_cost_usd: Decimal
    customer_price_usd: Decimal
    customer_price_toman: Decimal
    credits: Optional[Decimal]
    tariff_version: str
    policy_version: str
    fx_version: str
    margin_version: str
    valuation_version: str
    purchase_enabled: bool
    line_costs_usd: Mapping[str, Decimal] = field(default_factory=dict)
    priced_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "line_costs_usd", MappingProxyType(dict(self.line_costs_usd)))

    def customer_view(self) -> Dict[str, object]:
        """What a customer may be shown.

        ``provider_cost_usd`` is deliberately absent: mission 84721 §2 forbids
        surfacing an internal provider price to the user. Anything that renders
        a price must go through this projection rather than ``as_dict()``.
        """
        return {
            "subject": self.subject,
            "price_toman": str(self.customer_price_toman),
            "price_usd": str(self.customer_price_usd),
            "credits": str(self.credits) if self.credits is not None else None,
            "purchase_enabled": self.purchase_enabled,
            "tariff_version": self.tariff_version,
        }

    def as_dict(self) -> Dict[str, object]:
        return {
            "contract_version": PRICING_CONTRACT_VERSION,
            "subject": self.subject,
            "provider_cost_usd": str(self.provider_cost_usd),
            "customer_price_usd": str(self.customer_price_usd),
            "customer_price_toman": str(self.customer_price_toman),
            "credits": str(self.credits) if self.credits is not None else None,
            "purchase_enabled": self.purchase_enabled,
            "tariff_version": self.tariff_version,
            "policy_version": self.policy_version,
            "fx_version": self.fx_version,
            "margin_version": self.margin_version,
            "valuation_version": self.valuation_version,
            "line_costs_usd": {unit: str(value) for unit, value in self.line_costs_usd.items()},
            "priced_at": self.priced_at.isoformat() if self.priced_at else None,
        }


class PricingCatalog(Protocol):
    """Read side of the catalog. Prices are looked up, never estimated."""

    def tariff_for(self, subject: str, *, as_of: datetime) -> Optional[ModelTariff]:
        ...

    def policy(self) -> PricingPolicy:
        ...

    def valuation(self) -> CreditValuation:
        ...


class InMemoryPricingCatalog:
    """Dev/preview/CI catalog and the offline twin of the Postgres store."""

    def __init__(
        self,
        tariffs: Tuple[ModelTariff, ...] = (),
        *,
        policy: Optional[PricingPolicy] = None,
        valuation: Optional[CreditValuation] = None,
    ) -> None:
        self._tariffs: Dict[str, Tuple[ModelTariff, ...]] = {}
        for tariff in tariffs:
            self._tariffs[tariff.subject] = self._tariffs.get(tariff.subject, ()) + (tariff,)
        self._policy = policy or PricingPolicy()
        self._valuation = valuation or UNSET_VALUATION

    def tariff_for(self, subject: str, *, as_of: datetime) -> Optional[ModelTariff]:
        candidates = [t for t in self._tariffs.get(subject, ()) if t.applies_at(as_of)]
        if not candidates:
            return None
        # Several versions can coexist (a successor with a later valid_from);
        # the newest applicable one wins so a rate change takes effect without
        # ever rewriting the older rows that past quotes cite.
        return max(candidates, key=lambda t: (t.valid_from or datetime.min.replace(tzinfo=timezone.utc),
                                              t.tariff_version))

    def policy(self) -> PricingPolicy:
        return self._policy

    def valuation(self) -> CreditValuation:
        return self._valuation


def price_usage(
    catalog: PricingCatalog,
    subject: str,
    usage: Mapping[str, Any],
    *,
    as_of: Optional[datetime] = None,
) -> PriceQuote:
    """Price real usage through the catalog. The single funnel every caller uses.

    ``usage`` maps a billable unit name to a quantity — the ledger's five token
    counts for AI, or any service's own units. Unknown units raise: pricing a
    quantity nobody priced would be guessing, and the resulting charge would be
    invisible in the catalog.
    """
    when = as_of or datetime.now(timezone.utc)
    if when.tzinfo is None or when.utcoffset() is None:
        raise ValueError("AI_PRICING_TIMESTAMP_MUST_BE_AWARE")
    tariff = catalog.tariff_for(subject, as_of=when)
    if tariff is None:
        raise ValueError(f"AI_PRICING_TARIFF_NOT_CONFIGURED:{subject}")
    policy = catalog.policy()
    valuation = catalog.valuation()

    lines: Dict[str, Decimal] = {}
    total = _ZERO
    for unit, quantity in sorted(usage.items()):
        amount = _dec(quantity, unit)
        if amount < _ZERO:
            raise ValueError(f"AI_PRICING_QUANTITY_NEGATIVE:{unit}")
        if amount == _ZERO:
            continue  # a reported zero costs nothing and is not a missing price
        rate = tariff.rate_for(unit)
        if rate is None:
            raise ValueError(f"AI_PRICING_UNIT_NOT_PRICED:{subject}:{unit}")
        cost = rate.cost_usd(amount)
        lines[unit] = cost
        total += cost

    provider_cost = _money(total, USD_PLACES)
    customer_usd = _money(provider_cost / policy.price_divisor, USD_PLACES)
    customer_toman = _money(customer_usd * policy.fx_rate_usd_to_toman, TOMAN_PLACES)
    credits: Optional[Decimal] = None
    if valuation.configured and valuation.credits_per_toman is not None:
        credits = _money(customer_toman * valuation.credits_per_toman, CREDIT_PLACES)

    return PriceQuote(
        subject=subject,
        provider_cost_usd=provider_cost,
        customer_price_usd=customer_usd,
        customer_price_toman=customer_toman,
        credits=credits,
        tariff_version=tariff.tariff_version,
        policy_version=policy.policy_version,
        fx_version=policy.fx_version,
        margin_version=policy.margin_version,
        valuation_version=valuation.valuation_version,
        purchase_enabled=valuation.configured,
        line_costs_usd=lines,
        priced_at=when,
    )


# -- durable catalog ---------------------------------------------------------------
#
# Migration step 76 ("ai-credit-pricing") installs this schema through
# ``initialize()``; nothing here runs DDL at boot. Unlike the usage ledger these
# tables are NOT append-only, because operating a catalog legitimately means
# being able to switch a tariff off — but a rate row is never repriced in place:
# a change installs a NEW ``tariff_version``, so the version a past quote cites
# keeps resolving to the number it was priced at. That is the 84721 §2 rule
# "a new rate must never reprice past transactions", enforced by the key rather
# than by discipline.

SUBJECT_SQL = (
    "CASE WHEN service_id <> '' THEN service_id "
    "ELSE provider_id || '/' || model_id END"
)


def split_subject(subject: str) -> Tuple[str, str, str]:
    """Return ``(provider_id, model_id, service_id)`` for a catalog subject.

    Mirrors ``ModelTariff.subject``: a subject with a slash is a provider/model
    pair, one without is a service id — so a service id must not contain a slash.
    """
    if "/" in subject:
        provider_id, _, model_id = subject.partition("/")
        return provider_id, model_id, ""
    return "", "", subject


class PostgresPricingCatalog:
    """Durable, versioned pricing catalog on the canonical connection wrapper
    (``connection.execute(sql, params)`` — same contract as the usage ledger)."""

    placeholder = "%s"

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_credit_tariff (
                tariff_version TEXT NOT NULL,
                provider_id TEXT NOT NULL DEFAULT '',
                model_id TEXT NOT NULL DEFAULT '',
                service_id TEXT NOT NULL DEFAULT '',
                unit TEXT NOT NULL,
                per_unit_price_usd NUMERIC(18,8) NOT NULL CHECK (per_unit_price_usd >= 0),
                unit_size INTEGER NOT NULL DEFAULT 1000000 CHECK (unit_size > 0),
                active BOOLEAN NOT NULL DEFAULT TRUE,
                valid_from TIMESTAMPTZ,
                valid_until TIMESTAMPTZ,
                PRIMARY KEY (tariff_version, provider_id, model_id, service_id, unit),
                CHECK (provider_id <> '' OR service_id <> ''),
                CHECK (valid_from IS NULL OR valid_until IS NULL OR valid_from <= valid_until)
            )
            """
        )
        self.connection.execute(
            """
            CREATE INDEX IF NOT EXISTS ai_credit_tariff_subject_idx
            ON ai_credit_tariff (provider_id, model_id, service_id, valid_from DESC)
            """
        )
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_credit_pricing_policy (
                policy_version TEXT PRIMARY KEY,
                fx_rate_usd_to_toman NUMERIC(18,8) NOT NULL CHECK (fx_rate_usd_to_toman > 0),
                fx_version TEXT NOT NULL,
                target_gross_margin NUMERIC(6,4) NOT NULL
                    CHECK (target_gross_margin >= 0 AND target_gross_margin < 1),
                margin_version TEXT NOT NULL,
                active BOOLEAN NOT NULL DEFAULT TRUE
            )
            """
        )
        # Its own table because "what is a credit worth" is the open decision of
        # 84721 §2: while no row exists here the store reports UNSET_VALUATION,
        # consumption stays priced, and purchases stay disabled.
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS ai_credit_valuation (
                valuation_version TEXT PRIMARY KEY,
                credits_per_toman NUMERIC(18,8) NOT NULL CHECK (credits_per_toman > 0),
                active BOOLEAN NOT NULL DEFAULT TRUE
            )
            """
        )

    # -- install side ---------------------------------------------------------------

    def install_tariff(self, tariff: ModelTariff) -> str:
        """Insert one tariff version's rates. Never mutates an existing version."""
        for rate in tariff.rates:
            self.connection.execute(
                """
                INSERT INTO ai_credit_tariff
                    (tariff_version, provider_id, model_id, service_id, unit,
                     per_unit_price_usd, unit_size, active, valid_from, valid_until)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tariff_version, provider_id, model_id, service_id, unit)
                DO NOTHING
                """,
                (
                    tariff.tariff_version, tariff.provider_id, tariff.model_id,
                    tariff.service_id, rate.unit, rate.per_unit_price_usd,
                    rate.unit_size, bool(tariff.active), tariff.valid_from,
                    tariff.valid_until,
                ),
            )
        rows = self.connection.execute(
            f"""
            SELECT unit, per_unit_price_usd, unit_size FROM ai_credit_tariff
             WHERE tariff_version=%s AND {SUBJECT_SQL}=%s
             ORDER BY unit
            """,
            (tariff.tariff_version, tariff.subject),
        ).fetchall()
        # Two different refusals, and telling them apart matters: a rate that did
        # not persist at all is an install failure, while a rate that persisted
        # with a DIFFERENT number is somebody re-pricing an installed version.
        stored = {row[0]: (row[1], int(row[2])) for row in rows}
        for rate in tariff.rates:
            if rate.unit not in stored:
                raise ValueError(
                    f"AI_PRICING_TARIFF_INSTALL_READBACK_FAILED:{tariff.subject}:{tariff.tariff_version}"
                )
            stored_price, stored_size = stored[rate.unit]
            if _dec(stored_price, rate.unit) != rate.per_unit_price_usd \
                    or stored_size != rate.unit_size:
                raise ValueError(
                    f"AI_PRICING_TARIFF_VERSION_CONFLICT:{tariff.subject}:{tariff.tariff_version}"
                )
        if len(stored) != len(tariff.rates):
            # The version already carries rates this install never declared: the
            # same version cannot mean two price lists.
            raise ValueError(
                f"AI_PRICING_TARIFF_VERSION_CONFLICT:{tariff.subject}:{tariff.tariff_version}"
            )
        return "installed"

    def install_policy(self, policy: PricingPolicy) -> str:
        self.connection.execute(
            """
            INSERT INTO ai_credit_pricing_policy
                (policy_version, fx_rate_usd_to_toman, fx_version, target_gross_margin,
                 margin_version, active)
            VALUES (%s, %s, %s, %s, %s, TRUE)
            ON CONFLICT (policy_version) DO NOTHING
            """,
            (
                policy.policy_version, policy.fx_rate_usd_to_toman, policy.fx_version,
                policy.target_gross_margin, policy.margin_version,
            ),
        )
        row = self.connection.execute(
            "SELECT fx_rate_usd_to_toman, margin_version FROM ai_credit_pricing_policy "
            "WHERE policy_version=%s",
            (policy.policy_version,),
        ).fetchone()
        if row is None:
            raise ValueError(f"AI_PRICING_POLICY_INSTALL_READBACK_FAILED:{policy.policy_version}")
        if _dec(row[0], "fx_rate_usd_to_toman") != policy.fx_rate_usd_to_toman \
                or row[1] != policy.margin_version:
            raise ValueError(f"AI_PRICING_POLICY_VERSION_CONFLICT:{policy.policy_version}")
        return "installed"

    def install_valuation(self, valuation: CreditValuation) -> str:
        if not valuation.configured or valuation.credits_per_toman is None:
            # Nothing to install: the owner has not fixed the value of a credit.
            raise ValueError("AI_PRICING_VALUATION_NOT_CONFIGURED")
        self.connection.execute(
            """
            INSERT INTO ai_credit_valuation (valuation_version, credits_per_toman, active)
            VALUES (%s, %s, TRUE)
            ON CONFLICT (valuation_version) DO NOTHING
            """,
            (valuation.valuation_version, valuation.credits_per_toman),
        )
        row = self.connection.execute(
            "SELECT credits_per_toman FROM ai_credit_valuation WHERE valuation_version=%s",
            (valuation.valuation_version,),
        ).fetchone()
        if row is None:
            raise ValueError(
                f"AI_PRICING_VALUATION_INSTALL_READBACK_FAILED:{valuation.valuation_version}"
            )
        if _dec(row[0], "credits_per_toman") != valuation.credits_per_toman:
            raise ValueError(
                f"AI_PRICING_VALUATION_VERSION_CONFLICT:{valuation.valuation_version}"
            )
        return "installed"

    def set_tariff_active(self, subject: str, tariff_version: str, *, active: bool) -> bool:
        """Switch a whole tariff version on or off (84721 §5 tariff state).

        Verified by readback rather than by a rowcount the wrapper does not
        define: an operator deactivating a tariff must be told if it did not take.
        """
        provider_id, model_id, service_id = split_subject(subject)
        self.connection.execute(
            "UPDATE ai_credit_tariff SET active=%s WHERE tariff_version=%s "
            "AND provider_id=%s AND model_id=%s AND service_id=%s",
            (bool(active), tariff_version, provider_id, model_id, service_id),
        )
        rows = self.connection.execute(
            "SELECT DISTINCT active FROM ai_credit_tariff WHERE tariff_version=%s "
            "AND provider_id=%s AND model_id=%s AND service_id=%s",
            (tariff_version, provider_id, model_id, service_id),
        ).fetchall()
        flags = [bool(r[0]) for r in rows]
        if flags != [bool(active)]:
            raise ValueError(
                f"AI_PRICING_TARIFF_TOGGLE_UNVERIFIED:{subject}:{tariff_version}"
            )
        return bool(active)

    # -- read side ------------------------------------------------------------------

    def tariff_for(self, subject: str, *, as_of: datetime) -> Optional[ModelTariff]:
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("AI_PRICING_TIMESTAMP_MUST_BE_AWARE")
        rows = self.connection.execute(
            f"""
            SELECT tariff_version, provider_id, model_id, service_id, unit,
                   per_unit_price_usd, unit_size, active, valid_from, valid_until
              FROM ai_credit_tariff
             WHERE {SUBJECT_SQL}=%s AND active
               AND (valid_from IS NULL OR valid_from <= %s)
               AND (valid_until IS NULL OR valid_until > %s)
             ORDER BY valid_from DESC NULLS LAST, tariff_version DESC, unit
            """,
            (subject, as_of, as_of),
        ).fetchall()
        if not rows:
            return None
        winner = rows[0][0]
        rates = tuple(
            UnitRate(r[4], _dec(r[5], r[4]), int(r[6])) for r in rows if r[0] == winner
        )
        return ModelTariff(
            tariff_version=winner,
            provider_id=rows[0][1],
            model_id=rows[0][2],
            service_id=rows[0][3],
            rates=rates,
            active=True,
            valid_from=rows[0][8],
            valid_until=rows[0][9],
        )

    def list_tariffs(self, subject: str = "", *, limit: int = 200) -> Tuple[ModelTariff, ...]:
        """Every stored version, newest first — the catalog history an operator
        and the Workbench credits page read."""
        sql = f"""
            SELECT tariff_version, provider_id, model_id, service_id, unit,
                   per_unit_price_usd, unit_size, active, valid_from, valid_until
              FROM ai_credit_tariff
        """
        params: List[object] = []
        if subject:
            sql += f" WHERE {SUBJECT_SQL}=%s"
            params.append(subject)
        sql += " ORDER BY valid_from DESC NULLS LAST, tariff_version DESC, unit LIMIT %s"
        params.append(max(1, int(limit)))
        rows = self.connection.execute(sql, tuple(params)).fetchall()
        grouped: Dict[str, List[Any]] = {}
        order: List[str] = []
        for row in rows:
            key = f"{row[0]}|{row[1]}|{row[2]}|{row[3]}"
            if key not in grouped:
                grouped[key] = [row]
                order.append(key)
            else:
                grouped[key].append(row)
        out: List[ModelTariff] = []
        for key in order:
            first = grouped[key][0]
            out.append(
                ModelTariff(
                    tariff_version=first[0],
                    provider_id=first[1],
                    model_id=first[2],
                    service_id=first[3],
                    rates=tuple(
                        UnitRate(r[4], _dec(r[5], r[4]), int(r[6])) for r in grouped[key]
                    ),
                    active=bool(first[7]),
                    valid_from=first[8],
                    valid_until=first[9],
                )
            )
        return tuple(out)

    def policy(self) -> PricingPolicy:
        rows = self.connection.execute(
            "SELECT policy_version, fx_rate_usd_to_toman, fx_version, target_gross_margin, "
            "margin_version FROM ai_credit_pricing_policy WHERE active "
            "ORDER BY policy_version DESC LIMIT 2"
        ).fetchall()
        if len(rows) > 1:
            # Two active policies would make "which rate applied" unanswerable.
            raise ValueError("AI_PRICING_POLICY_AMBIGUOUS")
        if not rows:
            return PricingPolicy()  # shipped baseline, versions included
        row = rows[0]
        return PricingPolicy(
            policy_version=row[0],
            fx_rate_usd_to_toman=_dec(row[1], "fx_rate_usd_to_toman"),
            fx_version=row[2],
            target_gross_margin=_dec(row[3], "target_gross_margin"),
            margin_version=row[4],
        )

    def valuation(self) -> CreditValuation:
        rows = self.connection.execute(
            "SELECT valuation_version, credits_per_toman FROM ai_credit_valuation "
            "WHERE active ORDER BY valuation_version DESC LIMIT 2"
        ).fetchall()
        if len(rows) > 1:
            raise ValueError("AI_PRICING_VALUATION_AMBIGUOUS")
        if not rows:
            return UNSET_VALUATION
        return CreditValuation(
            credits_per_toman=_dec(rows[0][1], "credits_per_toman"),
            valuation_version=rows[0][0],
        )
