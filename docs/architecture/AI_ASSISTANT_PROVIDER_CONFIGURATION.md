# AI Assistant Provider Configuration

**Status:** Two separate channels, one server. The native assistant is provider-free;
the remote-provider channel is a distinct opt-in surface landed by owner mission 63841
(PR pending at the time of this rewrite). Both fail closed. Neither has a live provider
connection on any deployment until a real credential is configured — the honest state
of the remote channel today is technical preparation, «آماده‌سازی فنی», not a live link.

## Channel A — native assistant (provider-free)

`CUBI_AI_ENABLED=true` composes `AIAssistantTurnOrchestrator` (production composition,
`http/production_composition.py`) with the deterministic command parser. Per
[PRODUCT_PRINCIPLES.md](PRODUCT_PRINCIPLES.md) Principle 13 this path contains no model,
no provider, no API key — architecture-guarded by
`tests/knowledge/test_architecture.py`, which keeps every `ai_assistant*`, `ai_action*`
and `ai_gateway*` module free of provider tokens, API keys and network-client imports.

`CUBI_AI_ACTIONS_ENABLED=true` enables only the persisted, approval-gated action surface
(`POST/GET /api/projects/{project_id}/ai/actions/...`) with the registered tools. It does
not initialize any chat provider. This flag exists so the proposal/approve/execute path
can run in managed preview and CI without inventing credentials; it is not a mock —
proposals land in the durable runtime store, every request is checked against the
authenticated session, project membership and exact revision. `GET /preview/health`
reports `assistant.actions_enabled`, and the panel's `provider_environment_complete`
fact reads only the presence of environment variables, never their values.

The endpoint `POST /api/projects/{project_id}/ai/assistant/turn` accepts the current
project revision, message, language and up to 12 prior user/assistant messages (12,000
total history characters; 4,000 per entry). System/tool roles, unknown fields, stale
revisions and oversized input are rejected. Its behaviour did not change when the
provider channel landed — this is pinned by `test_proof5_native_assistant_route_is_provider_free_as_before`.

Historical note: an earlier revision of this document described a single OpenAI-compatible
chat provider configured through `CUBI_AI_API_KEY` / `CUBI_AI_BASE_URL` / `CUBI_AI_MODEL`
with the server appending `/chat/completions`. That composition no longer exists in
`production_composition.py`; those names survive only inside the preview health presence
check above. Do not treat them as a configured provider.

## Channel B — remote provider router (mission 63841)

Separate opt-in, separate routes; enabling it never alters what Channel A composes.

Environment (server-side only):

- `CUBI_AI_PROVIDERS_ENABLED=true` — master switch. With the flag on but no keys the
  service still composes so the status route can report "not configured" honestly
  instead of 404ing; the chat route answers 503 `NO_PROVIDER_CONFIGURED`.
- `CUBI_MINIMAX_API_KEY` — MiniMax credential (presence is checked; the value is read
  once by composition and handed straight to the adapter).
- `CUBI_MINIMAX_BASE_URL` — optional HTTPS override, default `https://api.minimax.io/v1`.
- `CUBI_MIMO_API_KEY` — Xiaomi MiMo credential. No independent key exists yet; until one
  does, the xiaomi-mimo profile reports `configured: false` and is labelled
  «آماده‌سازی فنی» in the UI.
- `CUBI_MIMO_BASE_URL` — optional HTTPS override, default `https://api.xiaomimimo.com/v1`.
- `CUBI_MIMO_AUTH_STYLE` — optional `api-key` (default) or `bearer`.
- `CUBI_QWEN_API_KEY` — Qwen (Alibaba Cloud Model Studio) credential, added as a shipped
  profile by mission 83419 WP-C. Keys are REGION-BOUND sk- credentials; none exists in any
  CUBI target, so the qwen profile reports `configured: false` and is labelled
  «آماده‌سازی فنی» like the others.
- `CUBI_QWEN_BASE_URL` — optional HTTPS override, default the legacy international host
  `https://dashscope-intl.aliyuncs.com/compatible-mode/v1` (Singapore). Set it to the
  workspace-scoped `https://{WorkspaceId}.<region>.maas.aliyuncs.com/compatible-mode/v1`
  host when one is issued; the key's region and the host's region must match or every
  call answers 401 `invalid_api_key`.
- `CUBI_MINIMAX_ENABLED` / `CUBI_MIMO_ENABLED` / `CUBI_QWEN_ENABLED` — §6 operator switches: an explicit
  falsy value (`0/false/no/off/disabled`) disables that provider even while its key
  remains set; unset or truthy keeps it active. Disabled providers show as
  `configured: true, enabled: false, health.state: "disabled"` and drop out of Auto
  rotation and Manual availability.
- `CUBI_AI_DEFAULT_PROVIDER` — optional provider id used ONLY as the router's
  full-tie preference (equal measured quality and speed); it never outranks quality,
  unknown ids fail composition with `AI_PROVIDERS_DEFAULT_PROVIDER_UNKNOWN`, and the
  decision reason states the tie-break when it applies.
- `CUBI_AI_PROVIDER_SMOKE=1` — test-gate only: permits the one cheap live health probe
  per provider in §11-D. Never a runtime flag.

Credential change audit (§6, pinned by `test_credential_fingerprint_tracks_changes_without_exposing_value`
and `test_six_status_reports_switch_and_fingerprint_never_the_value`): every authenticated
status read reports, per shipped provider, the env-var NAME, `configured` presence, `enabled`
switch state and a 12-hex SHA-256 **fingerprint** of the credential — never the value. Rotating
a key changes the fingerprint visibly while no response, log, audit event or browser storage
ever carries the secret itself.

## Auto routing policy (mission 63842 §7)

The Auto rank is a five-component tuple, best-first: **measured quality** (the
CUBI-suite pass rate when the ledger has data, otherwise the declared tier —
labelled as such in the reason), then **speed** (only when the request prefers
speed), then **cost** (only when the request is token-heavy), then the §6
**operator default provider** (only when the first three genuinely tie across
providers), then a deterministic **model-id fallback** that states no quality
claim. Model-id alphabetical order is never a quality criterion; the reason
string always says which basis decided. `rank_key` is shared by Auto selection
and by failover candidate ordering, so the same honesty rules apply mid-turn.

- **Cost** compares declared list prices in USD per 1M tokens (input+output,
  non-cached, pay-as-you-go), re-read from each provider's own pricing page on
  2026-12-29: [MiniMax overview](https://platform.minimax.io/docs/pricing/overview)
  (M4 $0.80/$3.10, M4-Highspeed $1.60/$6.20, M3.1-Flash $0.15/$0.60) and
  [MiMo pay-as-you-go](https://mimo.mi.com/docs/zh-CN/price/pay-as-you-go),
  overseas table (pro $0.435/$0.87, flash $0.14/$0.28, ultraspeed $4.35/$8.70).
  These are marketing list prices, not measured CUBI spend. The signal fires
  only above ~10k estimated tokens (message+history length ÷ 3) and only AFTER
  quality — a cheaper model is never assumed worse, and a higher-tier model
  always beats a cheaper one. A model with no published price is treated as the
  DEAREST known candidate, never as the cheapest
  (`test_undeclared_price_never_masquerades_as_cheapest`).
- **Quota** protection uses a sliding `RateWindow` consumed conservatively per
  candidate scan. Windows are built only from DOCUMENTED account caps: MiMo
  publishes RPM 100 (`rate_windows_for`), so it gets one. MiniMax publishes no
  flat per-tier RPM on the validated pages, so it is deliberately left
  unmanaged — the runtime rate-error path (1002) handles that provider instead
  of an invented number (`test_rate_windows_exist_only_for_documented_caps`).
  Qwen likewise documents its rate limits as per-model quotas behind the
  console, not a flat account RPM on the validated pages, so it gets no window
  either — the 429 `RATE_LIMIT` path covers it
  (`test_no_invented_rate_window_for_qwen`).

Pinned by `test_cost_preference_breaks_same_tier_ties_toward_list_price`,
`test_cost_never_demotes_a_higher_quality_tier` and
`test_operator_default_never_outranks_measured_quality`.

## Live CUBI-reads protocol (mission 63842 §8)

`construction_pm/ai_providers/live_reads.py` is the canonical ten-step live-read
protocol. Invariants, each pinned by `tests/test_ai_providers_live_reads.py`:

- Every step addresses a DISTINCT canonical tool id registered as
  `action="read"` in the source registry (`wbs.tree`, `activity.read`,
  `schedule.health_summary`, `schedule.critical_path`, `progress.read`,
  `tracking.read`, `evm.summary`, `baseline.variance`, `resource.capacity`,
  `resource.leveling`); the runner executes through
  Provider → Adapter → ProviderTurnService → AIActionRuntime only — no step
  touches a repository or bespoke route.
- A gateway that does not currently register all ten step tools raises
  `CANONICAL_GATEWAY_INCOMPLETE`; the suite never silently shrinks to nine.
- «Never Mock as Live» is structural: an adapter carrying a `script` attribute
  (the test doubles) raises `MOCK_NOT_LIVE`, and a text answer that produced no
  `read_executed` trace records as FAILED quality credit, not passed
  (`test_grounded_read_rows_pass_and_silent_answers_are_recorded_as_failures`).
- The live run is triple-gated: `CUBI_AI_LIVE_READS=1` (explicit opt-in), a
  real composed adapter, and an operator-bound runtime factory / provider /
  model. Prompts run with `allow_mutations=False`, so the protocol itself
  cannot even leave proposal records on the project it reads.

**GAP log as of 2026-12-30 (LOCAL_RUNTIME host):** no qualifying model exists;
`gap_report` states the exact missing settings by NAME — `minimax: missing
CUBI_AI_PROVIDERS_ENABLED, CUBI_MINIMAX_API_KEY`; `xiaomi-mimo: missing
CUBI_AI_PROVIDERS_ENABLED, CUBI_MIMO_API_KEY`; `qwen: missing
CUBI_AI_PROVIDERS_ENABLED, CUBI_QWEN_API_KEY` — and no rung above
NOT_CONFIGURED is recorded for any provider until the ten live steps
actually pass on a bound project.

## Three-model quality suite (mission 63842 §10)

The SAME ten limited cheap checks run identically against every program model —
`MiniMax-M4`, `MiniMax-M3.1-Flash` and `mimo-v2.6-pro`
(`test_same_ten_checks_run_identically_for_every_program_model`, parametrized so
no model gets an easier list). Honesty boundaries, pinned in the same file:

- These passes are LOCAL_RUNTIME plumbing parity, never a quality claim: with
  an empty ledger the router must say «declared policy tier (no measured
  quality data yet…» and must never print "measured CUBI suite quality"
  (`test_no_program_model_is_claimed_better_without_evidence`).
- Quality is measured per model id; a sibling's perfect score never leaks into
  another model's candidate line
  (`test_quality_is_measured_per_model_never_inherited_from_a_sibling`).
- A live run of this suite records into `QualityLedger` only through the §8
  protocol on a credentialed, project-bound deployment. Today's GAP (§8 log)
  still holds: **no live winner exists for the three-model program**, and none
  may be declared without those rows.

## Write policy hold — verified (mission 63842 §9)

Nothing about the provider channel weakens the approval model, and this is now
proven over real HTTP rather than asserted: a provider-proposed write stays
`proposed` (no executor call), an execution attempt before any human decision
is refused with the writer untouched, the EXISTING decision/execute endpoints
govern the proposal with no provider bypass, and after a human approval the
writer runs exactly once with the `ai-provider:{provider}:{model}` provenance
still embedded in the record (`test_nine_provider_proposal_holds_before_approval_and_executes_once_after`,
`test_nine_rejected_provider_proposal_never_reaches_the_writer`).

**No-production-change statement:** across the whole activation work of
missions 63841/63842 no authenticated call was ever made against production
data — no credentials existed to make one (credential census: zero), every
write-path test above runs on in-memory SQLite fixtures, and the only
production-facing observations were unauthenticated reachability probes and
names-only environment listings.

Routes (same authenticated, revision-checked boundary as everything else):

- `GET  /api/projects/{project_id}/ai/provider/status` → `ai-provider-status.v1`: every
  shipped profile, `configured` as an environment-presence fact, live health state, the
  advertised-tool count, and the caller's remembered auto/manual selection.
- `POST /api/projects/{project_id}/ai/provider/chat` → `ai-provider-chat.v1`: keys are
  limited to `expected_revision`, `message`, `language`, `mode` (`auto`|`manual`),
  `model`, `history` (≤12 entries, ≤4,000 per entry, ≤12,000 total); a >128 KB body or
  any stray key (including anything credential-shaped) is a 400 before any provider contact.

Invariants, each with a repo test in `tests/test_ai_providers_*.py`:

- The model only proposes; the backend decides. Every call is revalidated against the
  canonical tool registry, the exact-scope grant and the current revision. Reads execute;
  writes can only become `proposed` rows awaiting the existing human approval flow — the
  provider path never executes an approval-required tool.
- Selection is visible and explainable: `auto` ranks by declared capability tier plus
  measured CUBI-suite quality and emits a reason; `manual` pins a model and never
  silently substitutes. The active model is shown in the UI from the server envelope.
- Failover happens only in auto mode, only for timeout/network/server errors, only before
  any tool in the turn has executed, and never to a more privileged model. Authentication
  errors never trigger a retry with the same or another credential; every switch is
  announced in the response and audit events. A cross-provider switch strips all
  `reasoning_content` from replayed history.
- Provenance rides on every record the turn leaves behind: proposals carry
  `ai-provider-turn:{turn_id}:{...}` idempotency keys and `ai-provider:{provider}:{model}:{turn_id}`
  evidence refs. Duplicate identical calls in one turn are answered from cache, never re-executed.
- Audit is metadata-only: lengths, statuses, codes, proposal ids. Prompt text never reaches
  stored events (`test_audit_stays_metadata_only_prompt_never_stored`).
- Credential values never appear in status payloads, responses, logs or browser storage.
  The browser sees presence booleans and model facts only. The OpenAI-compatible wire shape
  is shared; compatibility is not assumed — per-provider field dialects (output-budget
  field name, thinking config, auth style, tool_choice, stream usage options) are
  adapter-pinned.

## Usage accounting, pricing, settlement, sharing and the AI-spending gate (83419 WP-A/WP-B, 84721 G6/G2/§6)

Five seams sit underneath this channel, documented in
[AI_USAGE_ACCOUNTING_AND_ENTITLEMENTS.md](AI_USAGE_ACCOUNTING_AND_ENTITLEMENTS.md):
`ai_usage_ledger.py` records one append-only row per provider turn (ids, routing
provenance, raw token counts — never prompt text, and `internal_credit_units` is
CHECK-locked to NULL until the owner lifts it), `ai_entitlements.py` puts
a fail-closed spending gate on `/ai/provider/chat` *after* the project license
and *before* any provider call, `ai_credit_pricing.py` is the versioned
catalog that turns those recorded counts into a provider cost and a customer
price, `ai_credit_settlement.py` is the hold-then-settle lifecycle over a
wallet — `reserve()` before the provider call, `settle()` on the reported usage
with the surplus returned, `release()` only for a definite pre-consumption
failure, and `reconciling` whenever the cost is unclear, with the money still
held — and `ai_credit_sharing.py` is the policy layer over those two roles: an
owner grants a member leave to spend, with per-person daily/weekly/monthly
ceilings read from the settlement's own reservations, an optional service-type
restriction, immediate revocation and an append-only change history, while the
credit itself stays owned by the owner. The catalog ships empty, nothing ships
allocated, and the Rial worth of a CUBI Credit is still the
owner's open decision, so nothing holds a price, no wallet exists until an
operator funds one, and no member can charge anyone. All five are
offline-verified only, none is called from a
request path yet, and none of them advances any rung below.

## Status ladder — formal record (mission 63842 §11)

`construction_pm/ai_providers/status_ladder.py` defines the seven rungs
(`NOT_CONFIGURED → CONFIGURED → CONNECTION_TESTED → TOOL_CALL_TESTED →
MULTI_TURN_TESTED → CUBI_READ_VERIFIED → LIVE_VERIFIED`) and the six
cumulative evidence tokens that advance them, with a hard no-skip rule:
never record higher without passing prior. A partial chain is clamped to the
highest fully-passed rung and the clamp is reported with the exact missing
tokens (`test_validated_record_clamps_and_names_every_missing_token`).
Mock suites and LOCAL_RUNTIME quality runs mint no tokens, and the
unauthenticated reachability probes above mint none either — a rung moves only
on recorded execution evidence.

| Program model | Recorded rung (2026-12-30) | Basis |
| --- | --- | --- |
| `MiniMax-M4` | NOT_CONFIGURED | credential census zero (§4/§5 record below); no `connection` token |
| `MiniMax-M3.1-Flash` | NOT_CONFIGURED | same — key presence is the first token and it is absent |
| `mimo-v2.6-pro` | NOT_CONFIGURED | no independent key (§5); no tokens of any kind |
| `qwen4-max` | NOT_CONFIGURED | 83419 WP-C shipped the profile on 2026-12-30; no key in any target; ids/limits are 2026-12 documentation evidence only |
| `qwen3.7-plus` | NOT_CONFIGURED | same — mock suites mint nothing |
| `qwen3.8-flash` | NOT_CONFIGURED | same — no live call was ever made against Model Studio |

**Help reconciliation:** the documentation corpus (`docs/Jalal_Help`, assistant
screen copy) was inspected on 2026-12-29 and contains no MiniMax/MiMo/Qwen
provider-status claims to correct; the UI keeps its honest §6 three-state
display (`configured` / `enabled` / fingerprint — never a rung word). This
table is therefore the single formal record, pinned by
`tests/test_ai_providers_status_ladder.py` — advancing any row requires the
ladder's missing tokens first, test updated with the evidence, never before.

## Wire-contract re-validation — 2026-12-29 (owner mission 63842 §4/§5)

The MiniMax and MiMo official docs were re-read on the target environment the same day;
the Qwen entry below was added later (mission 83419 WP-C) and carries its own doc dates.
A credential-shaped header value was never printed, stored or copied during this work.

- **MiniMax** ([text-openai-api](https://platform.minimax.io/docs/api-reference/text-openai-api),
  [text-chat-openai](https://platform.minimax.io/docs/api-reference/text-chat-openai)):
  `max_tokens` is deprecated in the official schema — new integrations send
  `max_completion_tokens` (the adapter was switched accordingly). `reasoning_effort`
  accepts `low/medium/high/xhigh/max` (default `max`); JSON mode and the full
  `tool_choice` strategies are MiniMax-M4-only and excluded on US hosting
  (`api-us.minimax.io`, pay-as-you-go keys only); `stream_options.include_usage` is
  documented, so it is sent for MiniMax only. An intermediary integration observed in
  mission 63841 still sent the legacy `max_tokens` — that is not the official contract
  and was deliberately not copied.
- **Xiaomi MiMo** ([openai-api-post](https://mimo.mi.com/docs/zh-CN/api/chat/openai-api-post)):
  both auth forms are official (`api-key` default, `Authorization: Bearer` alternative,
  selectable via `CUBI_MIMO_AUTH_STYLE`). `max_completion_tokens` is the only documented
  budget field (range 1–131,072, default 131,072 for all three model ids
  `mimo-v2.6-pro`, `mimo-v2.6-pro-ultraspeed`, `mimo-v2.6-flash`). `stream_options`
  appears nowhere in the request schema, so CUBI never sends it to MiMo (chunk objects
  carry `usage` regardless). `tool_choice` only defines `auto`; in thinking mode the
  server forces `temperature 1.0` / `top_p 0.95` (the adapter strips them);
  `repetition_truncation` is a real finish reason and stays a stop condition.
- **Qwen / Model Studio** (mission 83419 WP-C, official English docs read
  2026-12-29: "Compatibility of OpenAI with Dashscope" upd. 2026-12-28, "OpenAI-compatible
  Chat" parameter reference upd. 2026-12-18, "Deep thinking" upd. 2026-12-28, "Select Model"
  upd. 2026-12-22, "Text generation and visual understanding" upd. 2026-12-15):
  Bearer-only auth against the legacy intl compatibility host; `max_tokens` is documented as
  deprecated in favour of `max_completion_tokens` (accepted by all three profiled ids). All
  three are hybrid thinking models, ON by default, toggled by top-level `enable_thinking`;
  `reasoning_effort` is documented for `qwen4-max` (default high) and the Qwen3.8 series
  (default xhigh) but NOT for `qwen3.7-plus` — effort there is a loud CONFIGURATION refusal,
  never a silent drop. `thinking_budget` and `preserve_thinking` are never sent (no invented
  cost choices; preserve defaults to true and reasoning echoes bill as input).
  `stream_options.include_usage` is documented, so it is sent; usage carries
  `completion_tokens_details.reasoning_tokens` / `prompt_tokens_details.cached_tokens`.
  Non-streaming calls past ~300 s return PARTIAL content instead of erroring — the reason the
  router's streaming path matters for this provider. This is documentation evidence only:
  nothing was live-verified because no credential exists and none may be spent under 83419.

### Minimum settings to move a provider off NOT_CONFIGURED

Nothing else — no other variable, no browser-side value, no repo file:

1. `CUBI_AI_PROVIDERS_ENABLED=true` (server secret store only; Vercel env for the
   deployment, never `.env` committed, never the browser).
2. MiniMax: an API key issued from the MiniMax platform console → `CUBI_MINIMAX_API_KEY`.
   Optional `CUBI_MINIMAX_BASE_URL` only to move to US hosting, with the capability
   reductions above taken into account.
3. MiMo: an independent Xiaomi MiMo open-platform key → `CUBI_MIMO_API_KEY`, optionally
   `CUBI_MIMO_AUTH_STYLE=bearer` and `CUBI_MIMO_BASE_URL`. Credentials from another
   program's channel must not be reused here without the owner's explicit authorization.
4. Qwen: an API key from the Alibaba Cloud Model Studio console → `CUBI_QWEN_API_KEY`, with
   `CUBI_QWEN_BASE_URL` set ONLY when the key's issuing region differs from the shipped
   intl default (region mismatch answers 401). Exact context-token figures for the three
   ids must be confirmed at activation (GET `/models` + console model card); the shipped
   `1_000_000` is the documented "1M" floor, not measured precision.

After setting them, run the activation checklist below in order; only then may the
status ladder be advanced one rung at a time, never by assertion.

### Target-environment status as of 2026-12-30 (honest ladder assessment)

- Credential census across every reachable target (local environment variables, Vercel
  production/preview — names only, Qoder BYOK settings, filesystem sweep): **zero**
  MiniMax, MiMo or Qwen credentials exist anywhere. All three profiles therefore answer
  `configured: false` and the chat route returns 503 `NO_PROVIDER_CONFIGURED`.
- Unauthenticated reachability probes from the local dev box (LOCAL_RUNTIME evidence,
  no credential sent, no tokens consumed): `POST https://api.minimax.io/v1/__reachability__`
  → HTTP 404 in ~2.6 s and `GET /v1/models` without auth → HTTP 401 — the official
  endpoint surface is live and network-reachable. This is network-path evidence only;
  per §11 of the mission it does **not** earn CONNECTION_TESTED, which requires an
  authenticated completion.
- **MiniMax-M4 / MiniMax-M3.1-Flash / MiniMax-M4-Highspeed: NOT_CONFIGURED** —
  adapter, contract tests and mock suites ready; a valid key is the only missing input.
- **MiMo-V2.6-Pro: NOT_CONFIGURED**, fully technically prepared (dual-auth adapter,
  health probe, contract+mock tests, this activation doc). No independent key exists;
  no mock is presented as live, and the model stays out of Auto rotation until its
  rung is honestly passed.
- **qwen4-max / qwen3.7-plus / qwen3.8-flash: NOT_CONFIGURED** — profile shipped by
  mission 83419 WP-C on documentation evidence alone (2026-12 Model Studio pages). No
  `CUBI_QWEN_API_KEY` exists in any target, so `build_adapters` composes nothing and no
  request has ever been made to the Model Studio endpoints. The 28 offline pins in
  `tests/test_ai_providers_qwen.py` prove wire shape against a recording fake only —
  LOCAL verification, never CONNECTION_TESTED.

## Activation checklist (private deployment only)

The shared Render workspace preview remains a public, intentionally read-only demo; do not
disable its guards or seed demo credentials to make either channel work. For a private
deployment: wire the runtime and adapters (done in this PR), set only the variables above
in the host secret store, then verify — in this order — a status read, a plain-answer turn,
a live read-executed turn, a write that stops at `proposed`, a Viewer session downgraded to
read-only, a stale revision refused with 409, and a fresh read-back, before anyone types a
real project fact into the box. Until every step passes on the target environment, the
channel's state is technical preparation, not live.
