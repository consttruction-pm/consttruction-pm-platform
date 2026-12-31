# AI Usage Accounting and the AI-Spending Gate

**Status:** Two seams, both landed by owner mission 83419 (WP-A closes 63844 gap
G1, WP-B closes gap G3). Both are **offline-verified only** — every witness in
this document was produced against in-memory stores and recording connection
wrappers. No provider turn has ever been recorded here against a live provider,
and no durable `ai_usage_ledger` table has been read back from a real Postgres
DSN (§7 forbids that work in this mission). Neither seam contains a tariff, a
price, or a credit rule: choosing those is the owner's decision (63844 G6).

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

## Evidence

All LOCAL / offline, measured on this worktree. No live provider, no live DSN.

| Suite | Tests | Covers |
|---|---|---|
| `tests/test_ai_usage_ledger.py` | 24 | row contract + validation + privacy census + credit seam; both stores (durable DDL text, replay guard, append-only trigger, aware-timestamp rule, scoped parameterized reads); turn-service integration (one row per turn, multi-step loop once, distinct ids, failure/cancellation still recorded, refusal records nothing, dead sink never breaks the turn, `turn_id` absent from the wire envelope, step body creates/locks and never commits) |
| `tests/test_ai_entitlements.py` | 12 | named default-allow; operator hold with a bounded reason; fail-closed on every misbehaviour; mapping decisions honoured both ways; no-policy chat identical to before; hold blocks spend *before* anything is asked; scope is the acting identity not the prompt; denial per-identity both directions; engineering license first; status route free under a hold; stale revision holds behind the gate; composition forwards the seam |
| `tests/architecture/test_production_runtime_usage_ledger_wiring.py` | 3 | AST pins: composition accepts `ai_usage_ledger`, the gateway gets the caller's ledger or an honest `InMemoryUsageLedger()` fallback at exactly one site, the runtime binds `PostgresUsageLedger(connection)` and never DDLs the table at boot |

Together: 39 tests, plus the 11 of `tests/test_ai_providers_status_ladder.py`
that keep the provider ladder honest in the companion document.

## Deliberately absent

Recording is not billing. What is *not* here, with its real blocker:

- **Tariffs / credit conversion (63844 G6).** Owner decision plus a new
  migration to relax the CHECK. No number in this repository, including this
  document, is a price.
- **Reserve / settle / refund (63844 G2).** Needs its own table keyed by
  `turn_id`; a hold-then-settle lifecycle cannot be inferred from an append-only
  ledger.
- **Cross-tenant operator reporting / export.** No route reads `totals()` for an
  admin surface yet.
- **A policy implementation.** The seam ships with default-allow; installing a
  real `AIUsageEntitlements` is an owner/commerce decision, and until then the
  deployment's behaviour is unchanged — but *named*.
- **Durable verification.** `PostgresUsageLedger` has been exercised against a
  recording connection wrapper, not a live DSN. Migration step #75 applying
  cleanly on Preview/Production, and the append-only trigger rejecting an
  `UPDATE`, remain open and are blocked by §7.

## Advancing the ladder, honestly

These seams change what the deployment can *prove*, not what it can *charge*.
The provider status ladder in
[AI_ASSISTANT_PROVIDER_CONFIGURATION.md](AI_ASSISTANT_PROVIDER_CONFIGURATION.md)
stays at `NOT_CONFIGURED` for every model until real evidence tokens exist, and
usage rows only become meaningful once a provider is actually configured. The
correct next owner actions are, in order: write the tariff policy (G6), decide
the entitlement rule, then verify step #75 and a recorded row on a real DSN.
