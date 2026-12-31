# AI Usage Accounting and the AI-Spending Gate

**Status:** Five seams. WP-A and WP-B landed under owner mission 83419 (WP-A
closes 63844 gap G1, WP-B closes gap G3); the pricing catalog, G6, the
reserve/settle lifecycle, G2, and the shared-wallet policy layer, §6, landed
under owner mission 84721. All five are **offline-verified only** — every
witness in this document was produced against
in-memory stores and connection wrappers. No provider turn has ever been recorded
here against a live provider, and no `ai_usage_ledger` or `ai_credit_*` table has
been read back from a real Postgres DSN. The catalog contains the *machinery* of a
price list and no price: it ships empty, no wallet exists until an operator funds
one, nothing ships allocated, and the Rial value of one CUBI Credit remains the
owner's undecided question (84721 §2).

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
decision (63844 G6) *and* a new migration that drops the CHECK. The reserve /
settle / refund lifecycle (63844 G2, 84721 G2) does not live here either — it
lives in `ai_credit_reservation`, keyed by this ledger's `turn_id`; see the G2
section.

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

The relation is created by migration step **#76 `ai-usage-ledger`**
(`deployment/migrations.py:797-809`, registered at `:2556`), which runs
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
without migration step #76, usage is accounted in memory and lost at restart —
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
migration step **#77 "ai-credit-pricing"** with the same Revoke + restrictive-RLS
hardening as step 76, and never DDL'd at boot. The tables **ship empty**: no price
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

## G2 — the settlement lifecycle (`construction_pm/ai_credit_settlement.py`)

Contract version `ai-credit-settlement.v1`, added by owner mission 84721. Three
relations, created by migration step **#78 "ai-credit-settlement"** with the same
Revoke + restrictive-RLS hardening as steps 76 and 77 and never DDL'd at boot:
`ai_credit_wallet` (credits owned plus credits currently held), `ai_credit_reservation`
(one row per turn, primary key `(tenant_id, turn_id)` — the same anchor the usage
ledger writes, with a unique index on `(tenant_id, idempotency_key)`), and
`ai_credit_transaction`, the journal of every movement.

**A hold is not a charge.** `reserve()` runs *before* the provider call. It prices
the estimate through `price_usage()`, raises `held_credits` with a single
conditional `UPDATE … WHERE balance_credits - held_credits >= %s`, and records the
tariff, policy and valuation versions that produced the number. Owned balance is
untouched: an estimate limits what may be committed next, it does not take money
away. `spendable` is never stored — it is `balance_credits - held_credits` — so
there is no second balance a customer has to reconcile (84721 §1).

**The states.** `reserved → settled | released | reconciling`, the last two of
`settled`/`released` terminal. `settle()` re-prices the *reported* usage at the
catalog's current version, charges that, returns the surplus to spendable, and
records an over-run when the real cost exceeded the estimate; a repeated call
replays — no re-pricing, no second charge row. `release()` is the definite-failure
path and refuses to run without a reason (84721 §4: a pre-consumption failure
releases the hold *with a real transaction state*).

**Uncertainty preserves money.** An empty usage report, a tariff that vanished
mid-turn, a cost the wallet can no longer pay, or a wallet that disappeared moves
the turn to `reconciling` with the reason stored, keeps the hold, charges nothing
and releases nothing. A reconciling turn can still be settled — the cost report
arrived late — or released by an explicit operator act with a reason. Neither
outcome is ever inferred, which is exactly §4's "never wrongly released or
double-charged".

**Every movement is provable.** Each state change writes one journal row —
`reserve`, `charge`, `release`, `reconcile`, `top_up` — carrying the deltas, the
post-state, the pricing versions and the reason, and `reconcile_wallet()`
re-derives the balance from the journal sum and the open holds, then reports
whether the wallet row still matches. The journal gets a `BEFORE UPDATE OR DELETE`
trigger raising `AI_CREDIT_JOURNAL_APPEND_ONLY`; the wallet and the reservation are
ordinary rows because a hold genuinely must change state. Every write is read back:
a vanished insert raises `…_INSTALL_READBACK_FAILED`, a balance movement the
journal cannot prove raises `AI_CREDIT_SETTLE_JOURNAL_WRITE_UNVERIFIED`, and each
reservation flip is a guarded `UPDATE … WHERE … AND state IN ('reserved',
'reconciling') RETURNING turn_id`, so a caller that bypassed `SELECT … FOR UPDATE`
fails loudly instead of double-charging.

**Payer and consumer are separate columns.** `payer_subject_id` owns the wallet and
pays; `consumer_subject_id` is who actually consumed. §6's shared wallet is the layer
that sits over these same two columns — allocations, ceilings and revocation — and the
accounting shape already distinguishes "whose credit" from "who asked"; the owner's
balance is what moves.

**What this layer still refuses.** `top_up()` takes its amount from outside the
layer, so nothing here picks the value of a credit or a package size; an unvalued
quote cannot reserve at all (`AI_CREDIT_SETTLE_VALUATION_NOT_CONFIGURED`); the
tables ship with no wallet and no reservation; and `customer_view()` physically
omits `provider_cost_usd` from reservations *and* journal entries while `as_dict()`
keeps it for audit.

**What none of these layers is attached to yet.** No request path calls
`price_usage()`, `reserve()` or `settle()`. `turn_id` is still minted deep inside
`ai_providers/turn.py::_run_loop`, after routing may already have refused a turn
with an empty `turn_id`, so a hold cannot yet precede the provider call — that
restructuring plus the composition wiring is the gateway task, not a schema gap.
`ai_usage_ledger.internal_credit_units` remains CHECK-forced NULL, and no customer
balance moves anywhere. `authorize()` has no call site either, so today no member can
charge anyone's wallet. Adding steps #77 and #78 moved six migration-count or tail
assertions across the registry tests; step #79 moved **65 sites in 32 files** — tail
names, tail versions, step counts, pinned version lists and `_STEP_VERSION + N` pending
lists — because every register test written before G6 carried its own tail claim.
Integrating main moved them again: main had taken 75 for
`identity-self-registered-account`, so the four AI steps were renumbered to 76..79 and
the sweep touched **55 conflict hunks in 30 files, 35 further tail/list sites, and 15
slot claims across the four AI suites**. Two legs changed shape rather than a number,
because a tail claim written against a registry that has since grown is a false claim:
`test_step_75_is_the_new_tail_and_holds_one_column` (main's own identity step) and the
scheme-element pack both now pin the slot they arrived in. The legs that still speak
about the tail name the current one; the rest pin their own slot plus name-uniqueness,
which is the shape that survives the next step.

## §6 — the shared wallet (`construction_pm/ai_credit_sharing.py`)

Contract version `ai-credit-sharing.v1`, added by owner mission 84721 §6. Two relations,
created by migration step **#79 "ai-credit-sharing"** with the same Revoke +
restrictive-RLS hardening as steps 76–78 and never DDL'd at boot: `ai_credit_allocation`
and `ai_credit_allocation_audit`. Nothing ships allocated — an owner has to grant leave
before any member can charge a wallet.

**Policy only, and provably so.** This layer moves no money and stores no consumption. The
schema says so structurally: exactly two relations, no usage table, so a cap cannot be
answered from a second copy of consumption — the parallel balance 84721 §1 forbids, which
would drift the moment a turn settled. The tests pin both directions: the durable store's
captured statements contain no `INSERT`/`UPDATE` against `ai_credit_wallet`,
`ai_credit_reservation` or `ai_credit_transaction`, and the in-memory twin is handed an
object that exposes only `reservations()`, so a write attempt cannot even be expressed.
What moves money stays in step 78, and it moves the **owner's** balance because
`reserve()` is called with `payer_subject_id = owner` and `consumer_subject_id = member`.

**Caps are read, never remembered.** Every ceiling question is answered from step 78's
reservation rows through one classifier shared by both stores, so the two stores cannot
disagree about what a week cost. An open hold counts against the cap before any answer
arrives, a `reconciling` turn keeps consuming its window until it is resolved, and a
released turn counts as activity while charging nothing. The windows are calendar-bounded
on *both* edges — UTC day, ISO week from Monday, calendar month — so asking about last
Tuesday reports last Tuesday, and a turn dated after the instant asked about cannot inflate
a window that has already closed. That is what makes the same numbers usable as a cap and
as a statement.

**Fail-closed everywhere.** A cap with no lifecycle attached denies
(`AI_CREDIT_SHARE_USAGE_UNAVAILABLE`) rather than assuming zero, and a usage read that
hits `USAGE_ROW_LIMIT` denies rather than counting a prefix. The denial codes name the
reason and carry the numbers that caused it: `…_DAILY_CAP_EXCEEDED`, `…_WEEKLY_…`,
`…_MONTHLY_…` from the tightest window, `…_ALLOCATION_NOT_FOUND`, `…_REVOKED` (a named
revoked allocation answers *revoked*, not *missing*), `…_SERVICE_NOT_ALLOWED`. The two
allow codes are `AI_CREDIT_SHARE_ALLOWS` and `AI_CREDIT_SHARE_OWNER_SELF` — an owner
paying for their own turn needs no allocation, and an owner cannot allocate their own
wallet to themselves.

**Revocation is immediate, and every policy act is named.** `revoke()` flips the row to
`revoked`, and the next request is denied — including one that names the allocation id
explicitly. A revocation without a reason (`AI_CREDIT_SHARE_REASON_REQUIRED`) or by an
anonymous actor (`AI_CREDIT_SHARE_ACTOR_REQUIRED`) is refused rather than recorded.
`grant()`/`amend()` keep one live arrangement per `(tenant, owner, member)` — enforced by
the partial unique index `ai_credit_allocation_live_idx … WHERE state = 'active'`, which
rejects a second live row even for a caller that bypassed `grant()` — and a second grant
for a pair *moves* the caps instead of stacking a second policy. An identical re-grant is
a replay that writes no history. Every real change bumps `version` and appends an audit
row with a human diff (`daily_credits: 10.000000 -> 30.000000`, and `-> none` for a cap
that was removed rather than zeroed). The audit table carries a `BEFORE UPDATE OR DELETE`
trigger raising `AI_CREDIT_ALLOCATION_APPEND_ONLY` because "who raised this cap" is the
owner's own defence, and asking about a cap writes nothing anywhere.

**What the durable store does not promise.** `grant()` is idempotent by content —
the same caps for the same pair replay without a history row — but neither `amend()`
nor `revoke()` takes an expected version, and the durable `_update_allocation` is an
unconditional `UPDATE … WHERE tenant_id AND allocation_id`: unlike the settlement
layer, this store issues no `SELECT … FOR UPDATE` and no `WHERE version = expected`
guard. Two operators amending one allocation at the same instant therefore resolve
last-write-wins with both audit rows kept, and the surviving caps are whichever
commit landed second. Concurrent *granting* is genuinely blocked — the partial unique
index raises rather than letting a pair hold two live arrangements — and the store
commits nothing, so a request path keeps its own transaction. The expected-version
guard is wiring work, tracked with the gateway task, not something this layer should
claim.

**What a decision is not.** `authorize()` answers one question — may this member spend
this much of this owner's credit — and its projection carries credit facts only: no cost,
no project, no permission (`test_an_allocation_never_carries_a_cost_or_a_project_fact`,
`test_the_decision_projection_stays_a_credit_verdict_not_an_access_grant`). A member's
project access is never inferred from a credit grant; that stays behind `PROJECT_READ` and
the WP-B gate. Every read and decision is tenant-scoped, so another tenant sees neither
the allocation nor its history, and a borrowed allocation id is not this member's
permission. `member_usage()` reports each member independently, credits the owner as the
payer, excludes turns outside the window, shows the cap that was in force at the time, and
shows no row for an unknown member instead of a confabulated zero — with
`service_attribution` admitting honestly that a turn records no `service_id`, so a
per-service split is reported as unavailable rather than guessed.

## Evidence

All LOCAL / offline, measured on this worktree. No live provider, no live DSN.

| Suite | Tests | Covers |
|---|---|---|
| `tests/test_ai_usage_ledger.py` | 24 | row contract + validation + privacy census + credit seam; both stores (durable DDL text, replay guard, append-only trigger, aware-timestamp rule, scoped parameterized reads); turn-service integration (one row per turn, multi-step loop once, distinct ids, failure/cancellation still recorded, refusal records nothing, dead sink never breaks the turn, `turn_id` absent from the wire envelope, step body creates/locks and never commits) |
| `tests/test_ai_entitlements.py` | 12 | named default-allow; operator hold with a bounded reason; fail-closed on every misbehaviour; mapping decisions honoured both ways; no-policy chat identical to before; hold blocks spend *before* anything is asked; scope is the acting identity not the prompt; denial per-identity both directions; engineering license first; status route free under a hold; stale revision holds behind the gate; composition forwards the seam |
| `tests/architecture/test_production_runtime_usage_ledger_wiring.py` | 3 | AST pins: composition accepts `ai_usage_ledger`, the gateway gets the caller's ledger or an honest `InMemoryUsageLedger()` fallback at exactly one site, the runtime binds `PostgresUsageLedger(connection)` and never DDLs the table at boot |
| `tests/test_ai_credit_pricing.py` | 37 | refusal-to-estimate (missing/inactive/expired tariff, unpriced unit, zero-as-fact); the maths (unit sizes, margin divisor, FX, six-decimal survival, provider/model independence); the unset-valuation seam in both directions; version provenance and forward-only repricing; the customer projection physically omitting provider cost; validation of every rate object; a non-AI service through the same engine; and the Postgres twin — empty catalog prices nothing, both stores produce byte-identical quotes for the same content, newest applicable version wins, deactivation is reversible, a reprice-installed-as-reinstall and a lost write are refused as two *different* errors, an ambiguous active policy is rejected, and step 77 creates + hardens its three tables without touching the ledger |
| `tests/test_ai_credit_settlement.py` | 75 | every case runs against both stores. The hold: reduces spendable and not owned balance, cites the estimate's versions without claiming a final price, separates payer from consumer, replays on a repeated `turn_id`, conflicts on a reused idempotency key, refuses a keyless request, distinguishes an empty wallet from an absent one, moves nothing when the next hold does not fit, and cannot be overspent by eight simultaneous requests against a wallet that fits four. Settlement: re-prices reported usage, returns the surplus, records an over-run, settles zero usage at zero, never re-prices or re-charges a repeat, settles after reconciliation, cites the versions that *settled* rather than only those that estimated, and refuses an unknown outcome before anything moves. Uncertainty: empty usage, a vanished tariff, an unaffordable cost and a missing wallet each park the turn with the hold intact and one reconcile row. Refund: release needs a reason, replays, cannot undo a settled turn, and a settled turn cannot settle a released one. Reads: journal ordered per turn, reservations filtered by payer/consumer/state, `summary()` totals without double-counting, `reconcile_wallet()` matching until a permitted drift is injected. Durable promises: a lost reservation insert, a balance movement the journal cannot prove, `FOR UPDATE` plus conditional-UPDATE guards on every flip, and step 78 creating + hardening its three tables while touching no sibling relation. |
| `tests/test_ai_credit_sharing.py` | 102 | every case runs against both stores. Granting: identities and caps validated before anything is written, an owner cannot allocate their own wallet to themselves, a second grant for a pair moves the caps instead of stacking, an identical re-grant replays with no history, two owners sharing with one member are two policies. Cap windows: an open hold and a reconciling turn both consume the ceiling while a released turn charges nothing, the day is the UTC calendar day / the week the ISO week from Monday / the month the calendar month, each window bounded on both edges, an uncapped window never blocks, a zero cap blocks, the tightest window names the period that denied and the denial carries cap, charge and hold, another owner paying for the same member never fills this cap. Services: a restriction denies other services by name, an unrestricted allocation covers everything, an amendment renames the restriction and the history says so, and the history admits a turn records no `service_id`. Revocation: stops the next request immediately, refuses without a reason or by an anonymous actor, replays keeping the first record, cannot be amended, answers *revoked* rather than *missing* when named or when the member is known, and a borrowed allocation id is not this member's permission. History: ordered, diffed, records removal as removal not zero, and reading it writes nothing. Money-immutability: the policy store issues no write against the wallet, reservation or journal (structurally impossible on the in-memory twin), a cap read leaves a funded wallet exactly as it was, and a reserve→settle consumes the cap exactly once. Isolation: another tenant sees neither the allocation nor its history, and rows cannot be read by omitting the tenant. Honesty: a usage read that hits its limit denies instead of counting a prefix, and a cap with no lifecycle attached denies rather than assuming zero. Schema: step 79 creates and hardens exactly its two tables, touches no sibling and adds no usage relation, and the partial unique index rejects a second live arrangement even for a caller bypassing `grant()`. |

Together: 253 tests, plus the 11 of `tests/test_ai_providers_status_ladder.py`
that keep the provider ladder honest in the companion document. The 37 pricing,
75 settlement and 102 sharing tests drive the Postgres stores through a row-set
emulator that applies the store's own predicates, its conditional UPDATEs and the CHECK
constraints of the tables being created: they prove the selection, refusal and
money-movement logic, not that the DDL parses on a real server, and the emulator
models no transaction rollback and no blocking row lock — the concurrency races are
therefore pinned on the in-memory store (whose lock is real) and as SQL-shape
assertions for the durable one.

The emulator's four blind spots have exactly one real-server answer, and it is
CI's: `tests/integration/test_postgres_ai_credit_lifecycle_live.py` (8 legs,
skipped when `CONSTRUCTION_PM_POSTGRES_DSN` is unset, selected by the
`PostgreSQL Integration` job through its `tests/integration/test_postgres_*.py`
glob) boots the registry on `postgres:16` and asserts that the boot creates the
five credit relations with their primary keys, indexes and *both* append-only
triggers, that UPDATE and DELETE are refused on the journal and the allocation
history by error name, that a rolled-back hold leaves no reservation, no journal
row and no wallet, that a session holding the reservation row `FOR UPDATE` blocks
a second writer until it releases, that a replayed turn costs once while a reused
idempotency key conflicts, that NUMERIC caps and the service list round-trip
between sessions, that the partial unique index rejects a second *live* allocation
for one pair and accepts a revoked one, and that a priced real hold consumes the
cap which revocation then closes. Those legs skip on a laptop; that is the state
of the branch, not a pass.

## Deliberately absent

Recording is not billing. What is *not* here, with its real blocker:

- **Real tariff values and a credit value (84721 §2).** The catalog and the
  engine exist; the numbers do not. No tariff row is installed anywhere in this
  repository, and the Rial worth of one CUBI Credit plus the sales package sizes
  are explicitly not to be guessed — until they are installed, consumption can be
  priced but no purchase can run.
- **A caller that charges.** `price_usage()`, `reserve()` and `settle()` have no
  production call site. The gateway does not reserve before a provider call and the
  route does not settle after one, so no customer balance moves anywhere. The
  blocker is structural, not absent machinery: `turn_id` must be minted before the
  provider call is attempted — including on the refusal paths that today return an
  empty one — and the composition must hand the request's store to the turn service
  and refuse billable work when only an in-memory store exists (84721 §9, last
  paragraph).
- **A surface for the shared wallet (84721 §6).** Allocations, per-person and
  daily/weekly/monthly ceilings, service-type restriction, revocation and the change
  history are built as a policy layer with both stores — but nothing calls
  `authorize()`, and no route or Workbench screen lets an owner grant, amend or revoke.
  The consumer identity a decision needs is still not recorded on the chat path either,
  so the only caller able to name a member today is a test.
- **No per-service attribution on a turn.** A reservation carries no `service_id`, so
  `member_usage()` reports the service split as *unavailable* rather than guessing it,
  and a service restriction can only be enforced on the request being decided, not on
  history. Filling that in belongs with the non-AI service metering task (84721 §7).
- **Cross-tenant operator reporting / export.** No route reads `totals()` for an
  admin surface yet, and no route reads the catalog, the wallet or the reservation
  history either.
- **A policy implementation.** The entitlement seam ships with default-allow;
  installing a real `AIUsageEntitlements` is an owner/commerce decision, and until
  then the deployment's behaviour is unchanged — but *named*.
- **Durable verification.** `PostgresUsageLedger`, `PostgresPricingCatalog`,
  `PostgresCreditSettlement` and `PostgresCreditSharing` have been exercised against
  connection wrappers and a row-set emulator, not a live DSN. Migration steps #76–#79
  applying cleanly on Preview/Production, the append-only triggers rejecting an `UPDATE`
  (journal and allocation audit alike), the wallet CHECK rejecting
  `held_credits > balance_credits`, the partial unique index rejecting a second live
  allocation, and `SELECT … FOR UPDATE` actually serialising two settles all remain open.

## Advancing the ladder, honestly

These seams change what the deployment can *prove*, not what it can *charge*.
The provider status ladder in
[AI_ASSISTANT_PROVIDER_CONFIGURATION.md](AI_ASSISTANT_PROVIDER_CONFIGURATION.md)
stays at `NOT_CONFIGURED` for every model until real evidence tokens exist, usage
rows only become meaningful once a provider is actually configured, and a pricing
catalog with no installed tariff prices nothing. The correct next owner actions
are, in order: decide the credit value and install tariffs (G6 content, now
mechanically possible and still deliberately unguessed), attach the existing
reserve/settle lifecycle to the gateway so a hold really precedes the provider call
(G2 wiring), ask the shared wallet's `authorize()` on a member's turn and give owners a
route and a Workbench screen to grant, amend and revoke (§6's layer exists; its surface
does not), then verify steps #76–#79 and a recorded, settled turn on a real DSN.
