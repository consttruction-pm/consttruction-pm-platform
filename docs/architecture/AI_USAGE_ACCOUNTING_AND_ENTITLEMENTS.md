# AI Usage Accounting and the AI-Spending Gate

**Status:** Three seams. WP-A and WP-B landed under owner mission 83419 (WP-A
closes 63844 gap G1, WP-B closes gap G3); the pricing catalog, G6, landed under
owner mission 84721. All three are **offline-verified only** — every witness in
this document was produced against in-memory stores and connection wrappers. No
provider turn has ever been recorded here against a live provider, and no
`ai_usage_ledger` or `ai_credit_*` table has been read back from a real Postgres
DSN. The catalog contains the *machinery* of a price list and no price: it ships
empty, and the Rial value of one CUBI Credit remains the owner's undecided
question (84721 §2).

## Why these exist

63844 §5 measured two facts about the remote-provider channel:

- No server-side record of AI consumption existed. Token counts arrived from the
  provider and were projected into the response, then dropped. Nothing could be
  totalled per tenant, per subject, or per turn, and a retried request could not
  be distinguished from a second charge.
- `POST /api/projects/{project_id}/ai/provider/chat` — the one route that
  consumes the *owner's* provider balance — gated itself on
  `Permission.PROJECT_READ` only. Reading a schedule page and spending the
  owner's money are different consents, and the second one was never asked.

WP-A and WP-B install the **plumbing and its guarantees**, not a commerce
policy. The policy belongs above these seams once the owner writes it.

## WP-A — the usage ledger (`construction_pm/ai_usage_ledger.py`)

Contract version `ai-usage-ledger.v1`. One immutable row per provider turn,
keyed by `turn_id`.

The row carries only facts: ids (`turn_id`, `tenant_id`, `project_id`,
`subject_id`, `provider_id`, `model_id`, `switched_from`), the `outcome` — one
of `answer`, `truncated`, `failed`, `unavailable`, `cancelled` — the `steps`
count, and the five token fields `prompt_tokens`, `completion_tokens`,
`total_tokens`, `reasoning_tokens`, `cached_tokens` (`TOKEN_FIELDS`). Validation
is strict at construction: a missing anchor or identity raises, an unknown
outcome raises `AI_USAGE_LEDGER_OUTCOME_UNKNOWN`, and any non-int, bool or
negative token count raises `AI_USAGE_LEDGER_TOKENS_INVALID:<field>`.

**Nothing about the conversation is stored.** `as_dict()` is the privacy census:
there is no field for prompt text, message, or reasoning content, so a row
cannot accidentally grow one (`test_row_projection_carries_only_facts_and_locks_the_credit_seam`).

**The credit seam is policy-locked.** `internal_credit_units` exists in the row
projection and in the DDL as `NUMERIC(18,6) CHECK (internal_credit_units IS
NULL)`, and `as_dict()` always emits `None`. A tariff therefore cannot be
smuggled in by an application-layer change: writing a value requires the owner
decision (63844 G6) *and* a new migration that drops the CHECK. Reserve /
settle / refund lifecycles (63844 G2) deliberately do not live here either —
they will live in their own table keyed by this ledger's `turn_id`.

Two stores implement one `UsageLedger` protocol (`record`, `rows_for`,
`totals`):

- `InMemoryUsageLedger` — dev, preview, CI, and the offline twin of the durable
  store. Replays by `turn_id`, stamps `happened_at` once when the caller left it
  empty, and isolates reads/totals by tenant.
- `PostgresUsageLedger` — the durable sink, on the same
  `connection.execute(sql, params)` wrapper contract the gateway store uses.
  `record()` requires an aware timestamp (`AI_USAGE_LEDGER_TIMESTAMP_MUST_BE_AWARE`),
  selects the `turn_id` first, and returns `"replayed"` without touching the
  table when the fact already exists. Otherwise it inserts with
  `ON CONFLICT (turn_id) DO NOTHING` and then **reads the row back**: a
  successful-looking insert it cannot verify raises
  `AI_USAGE_LEDGER_RECORD_READBACK_FAILED` rather than reporting a charge that
  may not be durable. Concurrent twins race into the primary key and still
  produce exactly one row.

Durability is append-only at the database, not by convention: a
`BEFORE UPDATE OR DELETE` trigger `ai_usage_ledger_immutable` raises
`AI_USAGE_LEDGER_APPEND_ONLY`, and reads/totals stay tenant-scoped and fully
parameterized (`test_postgres_reads_and_totals_stay_scoped_and_parameterized`).

### Where the table comes from

The relation is created by migration step **#75 `ai-usage-ledger`**
(`deployment/migrations.py:797-809`, registered at `:2435`), which runs
`PostgresUsageLedger(connection).initialize()` and then
`_harden_tables(connection, ("ai_usage_ledger",))` for the usual Revoke/RLS
treatment. `deployment/production_runtime.py` constructs
`PostgresUsageLedger(connection)` (`:2393-2395`) and must **not** DDL at boot —
that is how the gateway family avoids a half-created table after a failed first
request. All three facts are AST-pinned by
`tests/architecture/test_production_runtime_usage_ledger_wiring.py`, because a
kwarg that is accepted but never forwarded, or forwarded but never bound to the
real connection, degrades a deployment to process-local memory: rows vanish on
the next boot while every in-process test stays green.

### How a turn is recorded

`ai_providers/turn.py` accepts `usage_ledger=` (`:181`/`:193`) and records one
row when both a ledger and a `provider_id` are present (`:282-286`): one row per
turn under its own `turn_id`, including multi-step tool loops, which record the
whole loop once. Failures and cancellations are still facts. A routing refusal
records nothing, and `turn_id` never leaks into the v1 wire envelope.

Recording is **best-effort**: if the sink raises, the turn still answers and the
service emits `usage_ledger_failed` (`:304`). Accounting is never allowed to
break a user's chat.

The composition seam (`http/production_composition.py:2237`) binds
`usage_ledger=ai_usage_ledger if … else InMemoryUsageLedger()`, so absent a
durable sink the deployment substitutes the process-local ledger instead of
silently dropping the keyword. **Consequence for operators:** on a deployment
without migration step #75, usage is accounted in memory and lost at restart —
that is the honest behaviour, not durable billing.

## WP-B — the AI-spending gate (`construction_pm/ai_entitlements.py`)

Contract version `ai-entitlements.v1`. The route asks an injected
`AIUsageEntitlements` before a turn reaches any provider, and nothing else does.

`AIEntitlementDecision(allowed, reason, source)` is metadata-only — a decision,
never a price or a balance. The single funnel is
`evaluate_ai_entitlement(entitlements, tenant_id=, subject_id=, project_id=)`
(`:83`), and it is **fail-closed**:

| Situation | Decision | `source` | `reason` |
|---|---|---|---|
| No policy installed (`entitlements is None`) | allow | `default-allow` | `no_entitlement_policy_installed` |
| Hook has no callable `check` | deny | `fail-closed` | `AI_ENTITLEMENT_HOOK_INVALID` |
| Hook raises (e.g. policy store unreachable) | deny | `fail-closed` | `AI_ENTITLEMENT_HOOK_FAILED` |
| Hook returns a non-decision, non-mapping, or a mapping without a bool `allowed` | deny | `fail-closed` | `AI_ENTITLEMENT_BAD_DECISION` |
| Hook returns a decision, or a mapping with a bool `allowed` | honoured | from the hook (`hook-mapping` default) | from the hook, truncated to 120 |

Two shipped implementations make the current state explicit rather than absent:
`DefaultAllowAIUsage` — the default, which *names* today's behaviour instead of
leaving the gate missing — and `DenyAllAIUsage(reason="operator_hold")`, an
operator hold for maintenance or an abuse stop.

### Where the gate sits

In `POST /api/projects/{project_id}/ai/provider/chat`
(`http/project_lifecycle_routes.py:11356-11377`), measured in this order:

1. The project license is evaluated first. A non-member never reaches the hook
   at all, so an entitlement policy can never widen who may act on a project.
2. The entitlement hook is asked with the **acting identity** — `tenant_id`,
   `session.user_id`, `context.project_id` — never the prompt text.
3. On denial the route audits `provider_turn_entitlement_denied` with
   `reason[:120]` and `source[:64]` and returns **403
   `AI_USAGE_NOT_ENTITLED`** (`error.ai_usage.not_entitled`). No model selection
   is remembered, no provider call is made, no token is spent. The gate sits
   *before* the stale-revision check, so a denied turn reports the denial rather
   than a 409.
4. Audit stays metadata-only, as on the native assistant route: prompt text is
   never stored.

`GET …/ai/provider/status` is deliberately outside the gate — it consumes no
tokens, so an operator hold must not hide the deployment's own configuration
state from an authorised viewer. The composition forwards the seam
(`production_composition.py:2509`) and
`test_composition_accepts_and_forwards_the_entitlements_seam` pins that it is
neither dropped nor renamed.

## G6 — the pricing catalog (`construction_pm/ai_credit_pricing.py`)

Contract version `ai-credit-pricing.v1`, added by owner mission 84721. This is
the layer the ledger was built to feed: it turns *recorded usage* into a provider
cost, a customer price and — only if the owner has decided it — a CUBI Credit
amount. Provider-independent and model-independent; nothing in it is AI-only,
which is what lets a non-AI service (`document.ocr`, a `pages` unit) ride the same
catalog and the same wallet instead of becoming a second system.

One funnel, `price_usage(catalog, subject, usage, as_of=…)`, and it refuses more
than it computes:

| Condition | Result |
|---|---|
| no active, in-date tariff for the subject | `AI_PRICING_TARIFF_NOT_CONFIGURED:<subject>` — never an estimate |
| a non-zero unit the tariff does not price | `AI_PRICING_UNIT_NOT_PRICED:<subject>:<unit>` |
| a reported quantity of zero | priced as a fact, no rate demanded |
| negative quantity / naive timestamp | `AI_PRICING_QUANTITY_NEGATIVE:<unit>` / `AI_PRICING_TIMESTAMP_MUST_BE_AWARE` |

The arithmetic is owned by the mission's approved baseline, not by a literal in
the maths: provider cost = Σ (usage × tariff rate ÷ the tariff's declared
`unit_size`) at six decimal places; customer price = cost ÷ (1 − margin) with the
40 % target gross margin and the 300 000 USD→Toman baseline living in a *versioned*
`PricingPolicy`, projected to two decimal places of Toman. `PriceQuote` then
carries the tariff, policy, FX, margin and valuation versions that produced it, so
the quote itself is the audit evidence — and `customer_view()` omits
`provider_cost_usd` entirely, which is the 84721 §2 rule that an internal provider
price is never a customer-facing number. `as_dict()` keeps it, because an audit has
to be able to re-derive the margin.

**One unit for the customer, and it is still undecided.** `CreditValuation` ships
as `UNSET_VALUATION`: with no valuation installed a quote still yields cost and
price, `credits` is `None` and `purchase_enabled` is `False`. 84721 §2 forbids
guessing the Rial value of a credit or the package sizes, so the engine prices
consumption while purchases stay structurally impossible rather than running on an
invented number.

**The catalog is versioned by its key.** Two stores implement one `PricingCatalog`
protocol — `InMemoryPricingCatalog` and `PostgresPricingCatalog` over
`ai_credit_tariff`, `ai_credit_pricing_policy` and `ai_credit_valuation`, created by
migration step **#76 "ai-credit-pricing"** with the same Revoke + restrictive-RLS
hardening as step 75, and never DDL'd at boot. The tables **ship empty**: no price
is seeded anywhere, so a deployment that has not installed a tariff cannot charge.
Unlike the ledger these tables carry no append-only trigger, because switching a
tariff off is an operational act; a *price change* is a new `tariff_version` row,
and the store refuses the shortcut — installing an existing version with a
different number raises `AI_PRICING_TARIFF_VERSION_CONFLICT`, a silently lost write
raises `AI_PRICING_TARIFF_INSTALL_READBACK_FAILED`, two simultaneously active
policies or valuations raise `AI_PRICING_POLICY_AMBIGUOUS` /
`AI_PRICING_VALUATION_AMBIGUOUS`, and a deactivation that cannot be read back
raises `AI_PRICING_TARIFF_TOGGLE_UNVERIFIED`. That is what makes "a new rate must
never reprice past transactions" a schema fact instead of a convention.

**What this layer is not yet attached to.** Nothing calls `price_usage()` from a
request path yet, `ai_usage_ledger.internal_credit_units` is still CHECK-forced
NULL, and there is no reserve/settle table: pricing exists, charging does not.
Adding step 76 moved six migration-count or tail assertions across the registry
tests and the ledger's "is the tail" claim; all of them now pin their own slot
rather than the tail.

## Evidence

All LOCAL / offline, measured on this worktree. No live provider, no live DSN.

| Suite | Tests | Covers |
|---|---|---|
| `tests/test_ai_usage_ledger.py` | 24 | row contract + validation + privacy census + credit seam; both stores (durable DDL text, replay guard, append-only trigger, aware-timestamp rule, scoped parameterized reads); turn-service integration (one row per turn, multi-step loop once, distinct ids, failure/cancellation still recorded, refusal records nothing, dead sink never breaks the turn, `turn_id` absent from the wire envelope, step body creates/locks and never commits) |
| `tests/test_ai_entitlements.py` | 12 | named default-allow; operator hold with a bounded reason; fail-closed on every misbehaviour; mapping decisions honoured both ways; no-policy chat identical to before; hold blocks spend *before* anything is asked; scope is the acting identity not the prompt; denial per-identity both directions; engineering license first; status route free under a hold; stale revision holds behind the gate; composition forwards the seam |
| `tests/architecture/test_production_runtime_usage_ledger_wiring.py` | 3 | AST pins: composition accepts `ai_usage_ledger`, the gateway gets the caller's ledger or an honest `InMemoryUsageLedger()` fallback at exactly one site, the runtime binds `PostgresUsageLedger(connection)` and never DDLs the table at boot |

| `tests/test_ai_credit_pricing.py` | 37 | refusal-to-estimate (missing/inactive/expired tariff, unpriced unit, zero-as-fact); the maths (unit sizes, margin divisor, FX, six-decimal survival, provider/model independence); the unset-valuation seam in both directions; version provenance and forward-only repricing; the customer projection physically omitting provider cost; validation of every rate object; a non-AI service through the same engine; and the Postgres twin — empty catalog prices nothing, both stores produce byte-identical quotes for the same content, newest applicable version wins, deactivation is reversible, a reprice-installed-as-reinstall and a lost write are refused as two *different* errors, an ambiguous active policy is rejected, and step 76 creates + hardens its three tables without touching the ledger |

Together: 76 tests, plus the 11 of `tests/test_ai_providers_status_ladder.py`
that keep the provider ladder honest in the companion document. The 37 pricing
tests exercise the Postgres store through a row-set emulator that applies the
store's own predicates and ordering: they prove the selection and refusal logic,
not that the DDL parses on a real server.

## Deliberately absent

Recording is not billing. What is *not* here, with its real blocker:

- **Real tariff values and a credit value (84721 §2).** The catalog and the
  engine exist; the numbers do not. No tariff row is installed anywhere in this
  repository, and the Rial worth of one CUBI Credit plus the sales package sizes
  are explicitly not to be guessed — until they are installed, consumption can be
  priced but no purchase can run.
- **A caller that charges.** `price_usage()` has no production call site. The
  gateway does not reserve before a provider call and the route does not settle
  after one, so no customer balance moves anywhere (84721 G2, then the gateway
  wiring).
- **Reserve / settle / refund (63844 G2, 84721 G2).** Needs its own table keyed by
  `turn_id`; a hold-then-settle lifecycle cannot be inferred from an append-only
  ledger, and the ledger's `internal_credit_units` column is not that table.
- **Shared wallet, caps and revocation (84721 §6).** Consumer-versus-payer
  accounting, per-member and daily/weekly/monthly ceilings, and revocation are
  unbuilt; today the ledger records who acted, not whose balance paid.
- **Cross-tenant operator reporting / export.** No route reads `totals()` for an
  admin surface yet, and no route reads the catalog either.
- **A policy implementation.** The entitlement seam ships with default-allow;
  installing a real `AIUsageEntitlements` is an owner/commerce decision, and until
  then the deployment's behaviour is unchanged — but *named*.
- **Durable verification.** `PostgresUsageLedger` and `PostgresPricingCatalog` have
  been exercised against connection wrappers, not a live DSN. Migration steps #75
  and #76 applying cleanly on Preview/Production, the append-only trigger rejecting
  an `UPDATE`, and the tariff CHECK rejecting a negative price all remain open.

## Advancing the ladder, honestly

These seams change what the deployment can *prove*, not what it can *charge*.
The provider status ladder in
[AI_ASSISTANT_PROVIDER_CONFIGURATION.md](AI_ASSISTANT_PROVIDER_CONFIGURATION.md)
stays at `NOT_CONFIGURED` for every model until real evidence tokens exist, usage
rows only become meaningful once a provider is actually configured, and a pricing
catalog with no installed tariff prices nothing. The correct next owner actions
are, in order: decide the credit value and install tariffs (G6 content, now
mechanically possible), build the reserve/settle lifecycle and attach it to the
gateway (G2), then verify steps #75 and #76 and a recorded row on a real DSN.
