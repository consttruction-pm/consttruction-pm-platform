"""Mission 84721 G6 — the versioned pricing catalog and cost/price engine.

Three things this pins, because each is a rule the mission states and a silent
failure mode if the code drifts:

* pricing is LOOKED UP, never estimated: a missing, inactive, expired or
  incomplete tariff raises rather than inventing a number, and a zero usage
  quantity is a fact rather than a missing price;
* the customer price is DERIVED: cost / (1 - margin), with the FX step on top,
  so a raw provider price can never reach a customer, and the customer-facing
  projection physically omits the provider cost;
* every quote cites the versions that produced it, and the CUBI Credit value is
  UNSET by default — with no valuation there is no credit amount and purchases
  stay disabled, because 84721 §2 forbids guessing what a credit is worth.

The Postgres twin store is checked to the same rules as the in-memory one, so the
durable catalog cannot quietly develop different selection or reprice behaviour.

Everything here is offline: no provider call, no live DSN.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest

from construction_pm.ai_credit_pricing import (
    PRICING_CONTRACT_VERSION,
    CreditValuation,
    InMemoryPricingCatalog,
    ModelTariff,
    PostgresPricingCatalog,
    PricingPolicy,
    UnitRate,
    UNSET_VALUATION,
    price_usage,
)

NOW = datetime(2026, 12, 31, 9, 0, tzinfo=timezone.utc)
AI_SUBJECT = "xiaomi-mimo/mimo-v2.6-pro"


def _ai_tariff(**over) -> ModelTariff:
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


def _catalog(*tariffs, policy=None, valuation=None) -> InMemoryPricingCatalog:
    return InMemoryPricingCatalog(
        tariffs or (_ai_tariff(),), policy=policy, valuation=valuation
    )


# -- pricing is looked up, never estimated -----------------------------------------

def test_missing_tariff_raises_instead_of_estimating():
    catalog = _catalog()
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_NOT_CONFIGURED:other/model"):
        price_usage(catalog, "other/model", {"prompt_tokens": 10}, as_of=NOW)


def test_inactive_and_expired_tariffs_are_not_used():
    inactive = _catalog(_ai_tariff(active=False))
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_NOT_CONFIGURED"):
        price_usage(inactive, AI_SUBJECT, {"prompt_tokens": 10}, as_of=NOW)
    expired = _catalog(
        _ai_tariff(valid_from=None, valid_until=datetime(2026, 1, 1, tzinfo=timezone.utc))
    )
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_NOT_CONFIGURED"):
        price_usage(expired, AI_SUBJECT, {"prompt_tokens": 10}, as_of=NOW)


def test_unpriced_unit_raises_rather_than_defaulting_to_zero():
    catalog = _catalog()
    with pytest.raises(ValueError, match="AI_PRICING_UNIT_NOT_PRICED:xiaomi-mimo/mimo-v2.6-pro:image_units"):
        price_usage(catalog, AI_SUBJECT, {"image_units": 3}, as_of=NOW)


def test_reported_zero_is_a_fact_not_a_missing_price():
    # A zero-count unit costs nothing and must not demand a rate; an unreported
    # or non-zero unpriced unit still raises (test above).
    catalog = _catalog()
    quote = price_usage(catalog, AI_SUBJECT, {"prompt_tokens": 0, "completion_tokens": 0}, as_of=NOW)
    assert quote.provider_cost_usd == Decimal("0.000000")
    assert dict(quote.line_costs_usd) == {}


# -- the maths: real usage, margin, FX ---------------------------------------------

def test_cost_comes_from_usage_times_tariff_at_its_declared_unit_size():
    catalog = _catalog()
    quote = price_usage(
        catalog, AI_SUBJECT, {"prompt_tokens": 1000, "completion_tokens": 500}, as_of=NOW
    )
    # 0.5/1M * 1000 = 0.0005  and  1.5/1M * 500 = 0.00075
    assert quote.line_costs_usd["prompt_tokens"] == Decimal("0.000500")
    assert quote.line_costs_usd["completion_tokens"] == Decimal("0.000750")
    assert quote.provider_cost_usd == Decimal("0.001250")
    assert sum(quote.line_costs_usd.values(), Decimal("0")) == quote.provider_cost_usd


def test_customer_price_is_cost_over_margin_divisor_never_the_raw_cost():
    catalog = _catalog()
    quote = price_usage(
        catalog, AI_SUBJECT, {"prompt_tokens": 1000, "completion_tokens": 500}, as_of=NOW
    )
    assert quote.customer_price_usd == Decimal("0.002083")  # 0.00125 / 0.60, six dp
    assert quote.customer_price_usd != quote.provider_cost_usd
    assert quote.customer_price_usd > quote.provider_cost_usd


def test_toman_amount_uses_the_policy_fx_rate():
    quote = price_usage(_catalog(), AI_SUBJECT, {"prompt_tokens": 1000, "completion_tokens": 500}, as_of=NOW)
    assert quote.customer_price_toman == Decimal("624.90")  # 0.002083 * 300000


def test_a_hundredth_of_a_cent_survives_the_six_decimal_policy():
    # Rounding USD to 2dp would price a small turn at zero and give the
    # provider away for free; the engine keeps six places.
    quote = price_usage(_catalog(), AI_SUBJECT, {"prompt_tokens": 100}, as_of=NOW)
    assert quote.provider_cost_usd == Decimal("0.000050")
    assert quote.customer_price_usd == Decimal("0.000083")


def test_engine_is_provider_and_model_independent():
    tariffs = (
        _ai_tariff(),
        _ai_tariff(
            tariff_version="m1", provider_id="minimax", model_id="MiniMax-M4",
            rates=(UnitRate("prompt_tokens", Decimal("0.25"), 1_000),),
        ),
    )
    catalog = _catalog(*tariffs)
    ai = price_usage(catalog, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    other = price_usage(catalog, "minimax/MiniMax-M4", {"prompt_tokens": 1000}, as_of=NOW)
    assert ai.provider_cost_usd == Decimal("0.000500")
    assert other.provider_cost_usd == Decimal("0.250000")  # same engine, per-1K tariff
    assert other.tariff_version == "m1"


# -- one credit unit, and the owner's unset valuation -------------------------------

def test_valuation_unset_by_default_so_no_credit_amount_and_no_purchase():
    assert UNSET_VALUATION.configured is False
    quote = price_usage(_catalog(), AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    assert quote.credits is None
    assert quote.purchase_enabled is False
    assert quote.as_dict()["credits"] is None
    # consumption is still priced — the ambiguity does not block the engine
    assert quote.customer_price_toman > Decimal("0")


def test_configured_valuation_yields_credits_and_enables_purchase():
    catalog = _catalog(
        valuation=CreditValuation(credits_per_toman=Decimal("0.01"), valuation_version="val-1")
    )
    quote = price_usage(catalog, AI_SUBJECT, {"prompt_tokens": 1000, "completion_tokens": 500}, as_of=NOW)
    assert quote.credits == Decimal("6.249000")
    assert quote.purchase_enabled is True
    assert quote.valuation_version == "val-1"


def test_credit_value_is_configurable_not_hardcoded():
    rates = {}
    for value in ("0.01", "0.02", "0.005"):
        catalog = _catalog(
            valuation=CreditValuation(credits_per_toman=Decimal(value), valuation_version=f"val-{value}")
        )
        quote = price_usage(catalog, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
        rates[value] = quote.credits
    assert rates["0.01"] != rates["0.02"] != rates["0.005"]


# -- versioning: the past is never repriced ----------------------------------------

def test_quote_carries_every_version_that_produced_it():
    quote = price_usage(_catalog(), AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    record = quote.as_dict()
    assert record["contract_version"] == PRICING_CONTRACT_VERSION
    for key in ("tariff_version", "policy_version", "fx_version", "margin_version"):
        assert record[key], key


def test_a_newer_tariff_prices_forward_without_touching_the_old_quote():
    old = _ai_tariff(tariff_version="t1", valid_from=datetime(2026, 1, 1, tzinfo=timezone.utc))
    new = _ai_tariff(
        tariff_version="t2",
        valid_from=datetime(2026, 12, 1, tzinfo=timezone.utc),
        rates=(UnitRate("prompt_tokens", Decimal("2.0"), 1_000_000),),
    )
    catalog = _catalog(old, new)
    historic = price_usage(catalog, AI_SUBJECT, {"prompt_tokens": 1000},
                           as_of=datetime(2026, 6, 1, tzinfo=timezone.utc))
    current = price_usage(catalog, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    assert historic.tariff_version == "t1"
    assert current.tariff_version == "t2"
    # the old quote object is untouched by the new rate existing
    assert historic.provider_cost_usd == Decimal("0.000500")
    assert current.provider_cost_usd == Decimal("0.002000")
    chosen = catalog.tariff_for(AI_SUBJECT, as_of=datetime(2026, 6, 1, tzinfo=timezone.utc))
    assert chosen.tariff_version == "t1"


def test_policy_versions_are_recorded_and_overrideable():
    policy = PricingPolicy(
        policy_version="policy-x", fx_rate_usd_to_toman=Decimal("400000"), fx_version="fx-x",
        target_gross_margin=Decimal("0.50"), margin_version="margin-50",
    )
    catalog = _catalog(policy=policy)
    quote = price_usage(catalog, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    assert quote.policy_version == "policy-x"
    assert quote.margin_version == "margin-50"
    assert quote.provider_cost_usd == Decimal("0.000500")
    assert quote.customer_price_usd == Decimal("0.001000")  # / 0.50
    assert quote.customer_price_toman == Decimal("400.00")  # * 400000


# -- §2: an internal provider price is never a customer-facing number ---------------

def test_customer_projection_omits_the_provider_cost_entirely():
    quote = price_usage(_catalog(), AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    view = quote.customer_view()
    assert "provider_cost_usd" not in view
    assert "cost" not in " ".join(view).lower()
    assert view["price_toman"] == str(quote.customer_price_toman)
    # the internal record still has it: audit needs the margin traceable
    assert quote.as_dict()["provider_cost_usd"] == str(quote.provider_cost_usd)


# -- validation: refuse nonsense before it becomes a charge -------------------------

@pytest.mark.parametrize("margin", ["1", "1.5", "-0.1"])
def test_margin_out_of_range_is_rejected(margin):
    with pytest.raises(ValueError, match="AI_PRICING_MARGIN_OUT_OF_RANGE"):
        PricingPolicy(target_gross_margin=Decimal(margin))


def test_non_positive_fx_is_rejected():
    with pytest.raises(ValueError, match="AI_PRICING_FX_RATE_MUST_BE_POSITIVE"):
        PricingPolicy(fx_rate_usd_to_toman=Decimal("0"))


def test_valuation_requires_a_version_and_a_positive_rate():
    with pytest.raises(ValueError, match="AI_PRICING_VALUATION_VERSION_REQUIRED"):
        CreditValuation(credits_per_toman=Decimal("0.01"))
    with pytest.raises(ValueError, match="AI_PRICING_VALUATION_MUST_BE_POSITIVE"):
        CreditValuation(credits_per_toman=Decimal("0"), valuation_version="v")
    with pytest.raises(ValueError, match="AI_PRICING_VALUATION_VERSION_WITHOUT_RATE"):
        CreditValuation(valuation_version="v")


def test_tariff_validation():
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_RATES_REQUIRED"):
        ModelTariff(tariff_version="t", provider_id="p", model_id="m")
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_SUBJECT_REQUIRED"):
        ModelTariff(tariff_version="t", rates=(UnitRate("u", Decimal("1")),))
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_DUPLICATE_UNIT"):
        _ai_tariff(rates=(UnitRate("prompt_tokens", Decimal("1")),
                          UnitRate("prompt_tokens", Decimal("2"))))
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_VALIDITY_INVERTED"):
        _ai_tariff(valid_from=NOW, valid_until=datetime(2026, 1, 1, tzinfo=timezone.utc))


def test_negative_quantity_and_naive_timestamp_are_refused():
    catalog = _catalog()
    with pytest.raises(ValueError, match="AI_PRICING_QUANTITY_NEGATIVE:prompt_tokens"):
        price_usage(catalog, AI_SUBJECT, {"prompt_tokens": -5}, as_of=NOW)
    with pytest.raises(ValueError, match="AI_PRICING_TIMESTAMP_MUST_BE_AWARE"):
        price_usage(catalog, AI_SUBJECT, {"prompt_tokens": 5},
                    as_of=datetime(2026, 12, 31, 9, 0))


def test_unit_rate_validation():
    with pytest.raises(ValueError, match="AI_PRICING_UNIT_REQUIRED"):
        UnitRate("", Decimal("1"))
    with pytest.raises(ValueError, match="AI_PRICING_RATE_NEGATIVE"):
        UnitRate("pages", Decimal("-1"))
    with pytest.raises(ValueError, match="AI_PRICING_UNIT_SIZE_INVALID"):
        UnitRate("pages", Decimal("1"), 0)


# -- §7: non-AI services ride the same catalog and engine ---------------------------

def test_a_non_ai_service_prices_through_the_same_engine():
    service = ModelTariff(
        tariff_version="doc-1", service_id="document.ocr",
        rates=(UnitRate("pages", Decimal("0.02"), 1),), valid_from=NOW,
    )
    catalog = _catalog(_ai_tariff(), service)
    quote = price_usage(catalog, "document.ocr", {"pages": 12}, as_of=NOW)
    assert quote.subject == "document.ocr"
    assert quote.provider_cost_usd == Decimal("0.240000")
    assert quote.customer_price_usd == Decimal("0.400000")
    # same margin, same FX, same credit seam as the AI path
    assert quote.customer_price_toman == Decimal("120000.00")
    assert quote.purchase_enabled is False


# -- the durable twin: PostgresPricingCatalog ---------------------------------------
#
# There is no live DSN in this environment (the same limit that keeps the usage
# ledger's Postgres tests structural), so the store is exercised through an
# emulator that applies the store's OWN predicates and ordering to real row sets.
# That proves the decisions that matter — which rows count as applicable, which
# version wins, that a reinstall cannot reprice a version, that a toggle is
# verified, that an ambiguous policy is refused. It does NOT prove the DDL parses
# on Postgres, so nothing here is claimable as LIVE VERIFIED.

_MIN = datetime.min.replace(tzinfo=timezone.utc)


class _Rows:
    def __init__(self, rows=()) -> None:
        self._rows = list(rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class _FakePostgres:
    """Row-set emulator for exactly the statements the catalog store issues."""

    def __init__(self) -> None:
        self.tariffs: list[dict] = []
        self.policies: list[dict] = []
        self.valuations: list[dict] = []
        self.ddl: list[str] = []
        self.writes = 0
        self.drop_tariff_inserts = False

    @staticmethod
    def _subject(row: dict) -> str:
        return row["service_id"] or f"{row['provider_id']}/{row['model_id']}"

    @staticmethod
    def _same_version(row: dict, key: tuple) -> bool:
        return (row["tariff_version"], row["provider_id"], row["model_id"],
                row["service_id"]) == key

    def execute(self, sql, params=()):  # noqa: C901 - one dispatcher, many shapes
        text = " ".join(sql.split())
        p = tuple(params)
        if text.startswith(("CREATE ", "REVOKE ", "ALTER TABLE", "DO ")):
            self.ddl.append(text)
            return _Rows()
        if text.startswith("SELECT rolname FROM pg_roles"):
            # Both Supabase client roles exist, so hardening must actually run.
            return _Rows([("anon",), ("authenticated",)])
        if text.startswith("INSERT INTO ai_credit_tariff"):
            if self.drop_tariff_inserts:
                return _Rows()  # the write never landed
            if not any(r["key"] == p[:5] for r in self.tariffs):
                self.tariffs.append({
                    "key": p[:5], "tariff_version": p[0], "provider_id": p[1],
                    "model_id": p[2], "service_id": p[3], "unit": p[4],
                    "per_unit_price_usd": p[5], "unit_size": p[6], "active": p[7],
                    "valid_from": p[8], "valid_until": p[9],
                })
                self.writes += 1
            return _Rows()
        if text.startswith("UPDATE ai_credit_tariff SET active="):
            for row in self.tariffs:
                if self._same_version(row, p[1:5]):
                    row["active"] = p[0]
            return _Rows()
        if text.startswith("INSERT INTO ai_credit_pricing_policy"):
            if not any(r["policy_version"] == p[0] for r in self.policies):
                self.policies.append({
                    "policy_version": p[0], "fx_rate_usd_to_toman": p[1],
                    "fx_version": p[2], "target_gross_margin": p[3],
                    "margin_version": p[4], "active": True,
                })
                self.writes += 1
            return _Rows()
        if text.startswith("INSERT INTO ai_credit_valuation"):
            if not any(r["valuation_version"] == p[0] for r in self.valuations):
                self.valuations.append({
                    "valuation_version": p[0], "credits_per_toman": p[1], "active": True,
                })
                self.writes += 1
            return _Rows()
        if text.startswith("SELECT DISTINCT active FROM ai_credit_tariff"):
            flags = {r["active"] for r in self.tariffs if self._same_version(r, p)}
            return _Rows([(f,) for f in sorted(flags, key=repr)])
        if text.startswith("SELECT unit, per_unit_price_usd, unit_size FROM ai_credit_tariff"):
            rows = [r for r in self.tariffs
                    if r["tariff_version"] == p[0] and self._subject(r) == p[1]]
            return _Rows([(r["unit"], r["per_unit_price_usd"], r["unit_size"])
                          for r in sorted(rows, key=lambda r: r["unit"])])
        if text.startswith("SELECT fx_rate_usd_to_toman, margin_version FROM"):
            row = next((r for r in self.policies if r["policy_version"] == p[0]), None)
            return _Rows([] if row is None else [(row["fx_rate_usd_to_toman"], row["margin_version"])])
        if text.startswith("SELECT credits_per_toman FROM ai_credit_valuation"):
            row = next((r for r in self.valuations if r["valuation_version"] == p[0]), None)
            return _Rows([] if row is None else [(row["credits_per_toman"],)])
        if text.startswith("SELECT policy_version, fx_rate_usd_to_toman"):
            rows = sorted((r for r in self.policies if r["active"]),
                          key=lambda r: r["policy_version"], reverse=True)[:2]
            return _Rows([(r["policy_version"], r["fx_rate_usd_to_toman"], r["fx_version"],
                           r["target_gross_margin"], r["margin_version"]) for r in rows])
        if text.startswith("SELECT valuation_version, credits_per_toman"):
            rows = sorted((r for r in self.valuations if r["active"]),
                          key=lambda r: r["valuation_version"], reverse=True)[:2]
            return _Rows([(r["valuation_version"], r["credits_per_toman"]) for r in rows])
        if "per_unit_price_usd, unit_size, active, valid_from, valid_until" in text:
            listed = "LIMIT %s" in text
            subject = p[0] if "WHERE CASE" in text else ""
            if listed:
                limit = p[-1]
                candidates = [r for r in self.tariffs
                              if not subject or self._subject(r) == subject]
            else:
                when = p[1]
                candidates = [
                    r for r in self.tariffs
                    if self._subject(r) == subject and r["active"]
                    and (r["valid_from"] is None or r["valid_from"] <= when)
                    and (r["valid_until"] is None or r["valid_until"] > when)
                ]
            # ORDER BY valid_from DESC NULLS LAST, tariff_version DESC, unit
            ordered = sorted(candidates, key=lambda r: r["unit"])
            ordered = sorted(ordered, key=lambda r: r["tariff_version"], reverse=True)
            ordered = sorted(
                ordered,
                key=lambda r: (r["valid_from"] is not None, r["valid_from"] or _MIN),
                reverse=True,
            )
            if listed:
                ordered = ordered[:limit]
            return _Rows([(r["tariff_version"], r["provider_id"], r["model_id"],
                           r["service_id"], r["unit"], r["per_unit_price_usd"],
                           r["unit_size"], r["active"], r["valid_from"], r["valid_until"])
                          for r in ordered])
        raise AssertionError(f"unhandled SQL: {text[:140]}")


def _durable(*tariffs, policy=None, valuation=None) -> PostgresPricingCatalog:
    db = _FakePostgres()
    store = PostgresPricingCatalog(db)
    store.initialize()
    for tariff in tariffs:
        store.install_tariff(tariff)
    if policy is not None:
        store.install_policy(policy)
    if valuation is not None:
        store.install_valuation(valuation)
    return store


def test_initialize_creates_three_tables_and_seeds_no_price():
    db = _FakePostgres()
    PostgresPricingCatalog(db).initialize()
    ddl = "\n".join(db.ddl)
    for table in ("ai_credit_tariff", "ai_credit_pricing_policy", "ai_credit_valuation"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in ddl, table
    assert db.tariffs == [] and db.policies == [] and db.valuations == []
    assert not [s for s in db.ddl if s.startswith("INSERT")], "a seeded price would be an invented tariff"
    for rule in ("CHECK (per_unit_price_usd >= 0)", "CHECK (unit_size > 0)",
                 "target_gross_margin < 1", "CHECK (credits_per_toman > 0)"):
        assert rule in ddl, rule


def test_an_empty_durable_catalog_refuses_to_price():
    store = _durable()
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_NOT_CONFIGURED"):
        price_usage(store, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    # with no policy row the shipped, versioned baseline applies
    assert store.policy().policy_version == "pricing-policy-baseline-1"
    assert store.valuation() is UNSET_VALUATION


def test_both_stores_price_the_same_usage_identically():
    tariff = _ai_tariff(rates=(
        UnitRate("prompt_tokens", Decimal("0.5"), 1_000_000),
        UnitRate("completion_tokens", Decimal("1.5"), 1_000_000),
        UnitRate("cached_tokens", Decimal("0.05"), 1_000_000),
    ))
    policy = PricingPolicy(policy_version="p-dual", fx_rate_usd_to_toman=Decimal("320000"),
                           fx_version="fx-dual", target_gross_margin=Decimal("0.45"),
                           margin_version="margin-45")
    durable = _durable(tariff, policy=policy)
    memory = _catalog(tariff, policy=policy)
    usage = {"prompt_tokens": 1234, "completion_tokens": 567, "cached_tokens": 89}
    durable_quote = price_usage(durable, AI_SUBJECT, usage, as_of=NOW).as_dict()
    assert durable_quote == price_usage(memory, AI_SUBJECT, usage, as_of=NOW).as_dict()
    assert durable_quote["line_costs_usd"]["cached_tokens"] == "0.000004"


def test_the_durable_store_picks_the_newest_applicable_version():
    store = _durable(
        _ai_tariff(tariff_version="t1", valid_from=datetime(2026, 1, 1, tzinfo=timezone.utc)),
        _ai_tariff(
            tariff_version="t2", valid_from=datetime(2026, 6, 1, tzinfo=timezone.utc),
            rates=(UnitRate("prompt_tokens", Decimal("2.0"), 1_000_000),),
        ),
    )
    historic = price_usage(store, AI_SUBJECT, {"prompt_tokens": 1000},
                           as_of=datetime(2026, 3, 1, tzinfo=timezone.utc))
    current = price_usage(store, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    assert historic.tariff_version == "t1" and current.tariff_version == "t2"
    assert historic.provider_cost_usd == Decimal("0.000500")
    assert current.provider_cost_usd == Decimal("0.002000")
    history = store.list_tariffs(AI_SUBJECT)
    assert [t.tariff_version for t in history] == ["t2", "t1"]
    assert [sorted(r.unit for r in t.rates) for t in history] == [["prompt_tokens"],
                                                                  ["completion_tokens", "prompt_tokens"]]


def test_deactivating_a_version_stops_it_being_charged_and_is_reversible():
    store = _durable(_ai_tariff())
    assert store.set_tariff_active(AI_SUBJECT, "t1", active=False) is False
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_NOT_CONFIGURED"):
        price_usage(store, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    store.set_tariff_active(AI_SUBJECT, "t1", active=True)
    assert price_usage(store, AI_SUBJECT, {"prompt_tokens": 1000},
                       as_of=NOW).provider_cost_usd == Decimal("0.000500")


def test_reinstalling_a_version_with_a_different_price_is_refused():
    store = _durable(_ai_tariff())
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_VERSION_CONFLICT:xiaomi-mimo/mimo-v2.6-pro:t1"):
        store.install_tariff(_ai_tariff(rates=(UnitRate("prompt_tokens", Decimal("9.9"), 1_000_000),)))
    # the refusal is the whole point: the installed number still prices turns
    assert price_usage(store, AI_SUBJECT, {"prompt_tokens": 1000},
                       as_of=NOW).provider_cost_usd == Decimal("0.000500")


def test_a_silent_write_failure_is_an_install_failure_not_a_conflict():
    db = _FakePostgres()
    store = PostgresPricingCatalog(db)
    store.initialize()
    db.drop_tariff_inserts = True
    with pytest.raises(ValueError,
                       match="AI_PRICING_TARIFF_INSTALL_READBACK_FAILED:xiaomi-mimo/mimo-v2.6-pro:t1"):
        store.install_tariff(_ai_tariff())


def test_toggling_an_unknown_tariff_version_is_reported_not_swallowed():
    store = _durable(_ai_tariff())
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_TOGGLE_UNVERIFIED"):
        store.set_tariff_active(AI_SUBJECT, "t-does-not-exist", active=False)


def test_two_active_policies_are_refused_rather_than_arbitrarily_picked():
    store = _durable(_ai_tariff(), policy=PricingPolicy())
    store.install_policy(PricingPolicy(policy_version="policy-2", fx_version="fx-2",
                                       margin_version="margin-2"))
    with pytest.raises(ValueError, match="AI_PRICING_POLICY_AMBIGUOUS"):
        store.policy()
    # and an installed policy version cannot be re-pointed at new numbers either
    with pytest.raises(ValueError, match="AI_PRICING_POLICY_VERSION_CONFLICT:policy-2"):
        store.install_policy(PricingPolicy(policy_version="policy-2", fx_version="fx-2",
                                           margin_version="margin-99"))


def test_installed_policy_and_valuation_are_what_quotes_cite():
    store = _durable(
        _ai_tariff(),
        policy=PricingPolicy(policy_version="policy-y", fx_rate_usd_to_toman=Decimal("400000"),
                             fx_version="fx-y", target_gross_margin=Decimal("0.50"),
                             margin_version="margin-50-y"),
    )
    with pytest.raises(ValueError, match="AI_PRICING_VALUATION_NOT_CONFIGURED"):
        store.install_valuation(UNSET_VALUATION)
    quote = price_usage(store, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    assert quote.policy_version == "policy-y" and quote.margin_version == "margin-50-y"
    assert quote.customer_price_usd == Decimal("0.001000")
    assert quote.credits is None and quote.purchase_enabled is False
    store.install_valuation(CreditValuation(Decimal("0.01"), "val-1"))
    priced = price_usage(store, AI_SUBJECT, {"prompt_tokens": 1000}, as_of=NOW)
    assert priced.credits == Decimal("4.000000")  # 0.001 USD -> 400.00 Toman -> 4 credits
    assert priced.purchase_enabled is True and priced.valuation_version == "val-1"
    with pytest.raises(ValueError, match="AI_PRICING_VALUATION_VERSION_CONFLICT:val-1"):
        store.install_valuation(CreditValuation(Decimal("0.02"), "val-1"))


def test_a_service_subject_round_trips_through_the_durable_store():
    store = _durable(ModelTariff(
        tariff_version="doc-1", service_id="document.ocr",
        rates=(UnitRate("pages", Decimal("0.02"), 1),), valid_from=NOW,
    ))
    assert price_usage(store, "document.ocr", {"pages": 12},
                       as_of=NOW).customer_price_usd == Decimal("0.400000")
    store.set_tariff_active("document.ocr", "doc-1", active=False)
    with pytest.raises(ValueError, match="AI_PRICING_TARIFF_NOT_CONFIGURED:document.ocr"):
        price_usage(store, "document.ocr", {"pages": 12}, as_of=NOW)


def test_step_77_installs_the_catalog_hardens_it_and_touches_nothing_else():
    from construction_pm.deployment.migrations import (
        PRODUCTION_STEPS,
        _initialize_ai_credit_pricing,
    )

    step = next(entry for entry in PRODUCTION_STEPS if entry.name == "ai-credit-pricing")
    # main took 75 for "identity-self-registered-account", so pricing sits at 77 with
    # 78 "ai-credit-settlement" and 79 "ai-credit-sharing" behind it: this asserts the
    # slot rather than a tail claim, and pricing appears exactly once.
    assert PRODUCTION_STEPS[76] is step
    assert step.version == 77 and step.run is _initialize_ai_credit_pricing
    assert [entry.name for entry in PRODUCTION_STEPS].count("ai-credit-pricing") == 1
    db = _FakePostgres()
    _initialize_ai_credit_pricing(db)
    ddl = "\n".join(db.ddl)
    assert "CREATE TABLE IF NOT EXISTS ai_credit_tariff" in ddl
    # the step-16 direct-API lock extends to the new tables
    assert ("REVOKE ALL PRIVILEGES ON TABLE ai_credit_tariff, ai_credit_pricing_policy, "
            "ai_credit_valuation FROM anon") in ddl
    assert "ENABLE ROW LEVEL SECURITY" in ddl
    # additive: the append-only ledger schema is not re-run or widened from here
    assert "ai_usage_ledger" not in ddl
