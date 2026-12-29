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
- `CUBI_AI_PROVIDER_SMOKE=1` — test-gate only: permits the one cheap live health probe
  per provider in §11-D. Never a runtime flag.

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
  is shared; compatibility is not assumed — per-provider field dialects (max_tokens vs
  max_completion_tokens, thinking config, auth style, tool_choice) are adapter-pinned.

## Activation checklist (private deployment only)

The shared Render workspace preview remains a public, intentionally read-only demo; do not
disable its guards or seed demo credentials to make either channel work. For a private
deployment: wire the runtime and adapters (done in this PR), set only the variables above
in the host secret store, then verify — in this order — a status read, a plain-answer turn,
a live read-executed turn, a write that stops at `proposed`, a Viewer session downgraded to
read-only, a stale revision refused with 409, and a fresh read-back, before anyone types a
real project fact into the box. Until every step passes on the target environment, the
channel's state is technical preparation, not live.
