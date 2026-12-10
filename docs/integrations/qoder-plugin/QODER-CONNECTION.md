# CUBI ↔ Qoder connection

Both directions of the mission, in one place: what runs today, what is only documented, and which
official Qoder mechanism each claim rests on. Status words are the ones defined in
[CAPABILITY-STATUS.md](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/CAPABILITY-STATUS.md);
per-tool evidence is in
[ASSISTANT_TOOL_REGISTRY.md](file:///C:/Users/SAAM%20FF/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md).

Evidence commit: `245f0b1f48da218c9326e0f607a7fe17e67ad58b`, branch `feat/qoder-oauth-pkce-identity`,
recorded 2026-12-10. Qoder documentation quoted below was fetched on 2026-12-10; the API surface is
marked **Beta** by Qoder itself, so re-verify before building on a quote.

---

## 1. Direction A — Qoder → CUBI (running, tested)

`Qoder → MCP → existing CUBI Gateway → CUBI Identity / Authorization → CUBI domain APIs`

### 1.1 Entry method

| Transport | Composition point | Qoder config shape | Bearer source |
|---|---|---|---|
| stdio (desktop connector) | `construction_pm.mcp_server_cli.main()` | `mcpServers.cubi-gateway` in `~/.qoder/settings.json` or the plugin's `.mcp.json` | `CUBI_MCP_CREDENTIAL`, or `params._cubi_token` per request |
| Streamable HTTP (hosted) | `build_mcp_http_routes` mounted additively by `production_composition.py:1007-1053` | user-level HTTPS connector with `qoder_url` | `Authorization: Bearer …` header |

The stdio form cannot carry the OAuth bearer safely (see §3), so the hosted transport is the one
that matches how Qoder authorizes a standalone connector. Both compose the *same*
`UniversalCapabilityGateway`, `MCPAuthenticator` and `MCPServer`; neither has a private auth shortcut.

### 1.2 The §9 flow, step by step

| Mission step | Implementation | Proof |
|---|---|---|
| 1–2. Choose "connect to CUBI", open CUBI's page when no valid session | OAuth 2.1 Authorization Code + PKCE against `GET /oauth/authorize`; the consent screen is CUBI's own web page | `test_oauth_authorization.py`, `test_oauth_production_web.py` |
| 3–4. Enter CUBI username/password, CUBI validates the account | `IdentityService.login` in `OAuthAuthorizationService.authorize`; wrong password, unknown account and deactivated account each fail there | `test_production_identity_session.py`, `test_mcp_bearer_authentication.py::test_a_disabled_account_is_cut_mid_grant` |
| 5. User approves the connection and the requested scopes | consent parameter on `/oauth/authorize`; only `OAUTH_SCOPES` can be granted, and `cubi.tools.discover/invoke/select_project/identity` gate each MCP method | `test_oauth_authorization.py`, `Bearer:test_the_scope_gate_runs_before_the_access_check` |
| 6. CUBI issues a valid, limited token | `POST /oauth/token` → `cac_` code exchanged for an `at_` bearer with expiry, revocable, bound to one user + client + scope set | `test_migrations_oauth_authorization.py`, `Bearer:test_expiry_ends_a_bearer` |
| 7. Qoder reaches capabilities only through the existing Gateway and MCP | `MCPServer` → `UniversalCapabilityGateway.invoke` → `EngineeringGatewayAuthorizer` → the canonical `FormBuilderAPI` | `Stdio:test_the_composed_server_answers_the_bearer`, `HTTP:test_twenty_part_i_tools_are_discoverable_over_http` |

Hard rules and where each one is actually enforced:

| Requirement | Enforcement |
|---|---|
| No access merely from installing the plugin | `AUTH_REQUIRED` when no bearer; `Stdio:test_a_credential_only_server_still_refuses_anonymous_work`, `HTTP:test_an_anonymous_request_never_reaches_a_capability` |
| No fixed principal, no hardcoded user, no allow-all authorizer in production | `EngineeringGatewayAuthorizer` is the only authorizer wired; `Stdio:test_the_deployment_project_pins_without_a_credential` proves the composition carries no principal |
| Identity and role come from real CUBI Identity | `MCPAuthenticator.resolve` reads the grant row, then the identity row; `Bearer:test_a_forged_bearer_is_refused` |
| Role / organization / project scope not forgeable from the model or Qoder | payload keys are validated against the tool schema; `test_payload_cannot_smuggle_scope_claims`, `test_tools_never_read_project_scope_from_the_payload` |
| Permission checked at every invoke | grant re-read per call; `Stdio:test_a_denied_membership_leaves_the_write_unrun` (zero journal rows), `HTTP` grant-lookup counter |
| Expiry, logout, revocation and access change take effect | `Bearer:test_a_bearer_ends_its_own_family_not_the_cubi_session`, `test_cubi_logout_ends_the_bearer_it_authorized`, `test_expiry_ends_a_bearer`, `test_a_revoked_provisioned_bearer_stops_mid_session`, `HTTP:test_revoking_the_bearer_ends_the_connection_immediately` |
| CUBI password never stored in Qoder, MCP, Gateway or logs | password exists only inside the CUBI login form; `Bearer:test_no_password_or_bearer_leaks_into_a_response`, `Stdio:test_the_provisioned_bearer_is_never_echoed`, `test_a_non_bearer_credential_refuses_to_boot` |
| A scope is not an entitlement | `Bearer:test_a_scope_is_not_an_entitlement` — the owner of a project with no grant sees an empty `tools/list` |

### 1.3 Credential management and disconnection (CUBI side)

- **Issue**: consent at `/oauth/authorize` → code → bearer. `auth/status` reports `via`,
  `user_id`, and the granted scopes; the token itself is never echoed
  (`Bearer:test_the_provisioned_bearer_is_never_echoed`).
- **Inspect**: `auth/status` (stdio and HTTP) names the grant and its scopes; a grant without
  `cubi.identity` reveals no account
  (`Bearer:test_a_grant_without_identity_scope_reveals_no_account`).
- **Disconnect**: `auth/logout` revokes the bearer's own family and clears that principal's pinned
  project; it does not end the CUBI web session, and ending the CUBI session ends the bearer it
  authorized. Both directions are proven in `Bearer:test_a_bearer_ends_its_own_family_not_the_cubi_session`
  and `test_cubi_logout_ends_the_bearer_it_authorized`.
- **Reconnect**: repeat §1.2; a new bearer is a new grant row, so the old one can be revoked
  independently.
- **No shared credential**: each bearer belongs to one `user_id` + `client_id`; two bearers on one
  connector keep their own pinned project
  (`Bearer:test_two_bearers_on_one_session_keep_their_own_project`).

---

## 2. Direction B — CUBI Chatroom → Qoder (documented, not enabled)

**Verdict: Qoder officially supports the inbound call. It is not blocked by the platform — it is
blocked on the credential the owner has not supplied, and is therefore switched off with no UI.**

### 2.1 Answers to the five §10 questions, with sources

**Q1. Does Qoder offer an official API or OAuth for an external service to connect to a user's
account?** — Yes, two separate mechanisms.

- Outbound (Qoder calls an external MCP service): *"...Standalone Connectors always use OAuth 2.0"*
  and *"Once published, each end user authorizes independently with their own account; your test
  account is never used as a shared default identity."* — [developers/connectors/oauth](https://docs.qoder.com/developers/connectors/oauth)
- Inbound (an external service calls Qoder): the **Qoder Cloud Agents API**. *"The Qoder Cloud Agents
  API authenticates requests through `Authorization: Bearer <credential>`. Personal users use a
  Personal Access Token (PAT). Service Accounts can call Managed APIs directly with a Service
  Account API Key (SA Key), or use a Service Account Token (SAT)."* —
  [api/conventions/authentication](https://docs.qoder.com/cloud-agents/api/conventions/authentication)
- Per-end-user isolation without sharing a platform token: *"Issue a Service Account Token that
  represents a specified end user (Identity)... The token is bound to the Identity. Its holder can
  act only as that Identity and cannot operate on another Identity's data."* —
  [forward/service-account-tokens/create-identity](https://docs.qoder.com/cloud-agents/api/forward/service-account-tokens/create-identity)

**Q2. Can the CUBI Chatroom connect through that API/OAuth?** — Yes, server-side. Forward Mode is
described as *"the managed delivery layer built on top of Managed Mode... callers simply pass a
`template_id` and `identity_id` to use an agent — without managing the underlying runtime"*, and it
*"ships with built-in IM channel integration, scheduled triggers (Schedules), and end-user identity
isolation (Identities)"* — [forward/overview](https://docs.qoder.com/cloud-agents/api/forward/overview).
Two conditions: an organization administrator must create the Service Account and bind it to a
workspace, and *"The integrator remains responsible for authenticating the real end user"* —
[forward/identities/create](https://docs.qoder.com/cloud-agents/api/forward/identities/create).
CUBI already has its own identity system, so that condition is satisfied by §1, not by Qoder.

**Q3. Is it authentication only, or can CUBI send a request and receive the agent's answer?** —
Full request/response:

- Send: `POST /api/v1/forward/sessions/{session_id}/events` with
  *"Allowed input event types: `user.message`, `user.interrupt`, `user.tool_confirmation`,
  `user.tool_result`, `user.custom_tool_result`, `user.define_outcome`"* and
  *"Callers cannot forge agent or session status events."* —
  [forward/sessions/send-events](https://docs.qoder.com/cloud-agents/api/forward/sessions/send-events)
- Receive: `GET /api/v1/forward/sessions/{session_id}/events/stream` over SSE, whose frames carry
  `event: agent.message` with the text content block; `event_deltas[]=agent.message` gives token-level
  deltas for chatroom streaming — [forward/sessions/stream-events](https://docs.qoder.com/cloud-agents/api/forward/sessions/stream-events)
- The `user.tool_confirmation` event with `result: allow|deny` means a consequential agent action can
  be approved inside the CUBI chatroom instead of inside Qoder — which is what §7's consequential
  change lifecycle requires of a hosted agent.

**Q4. Can a CUBI chatroom conversation be linked to a Qoder session/agent?** — Yes, with CUBI owning
the mapping: an Identity is created per CUBI user (`external_id` = *"End-user ID from the integrator's
system"*), a Session per chatroom thread (`title`, `metadata` such as `{"source":"chatroom",
"biz_id":"<thread id>"}`, optional `budget`), and the SSE cursor (`Last-Event-ID`) is the resume
point. *"If a reconnect request omits `Last-Event-ID`, delivery starts at the tail of the event
stream at connection time... To retrieve Events created while disconnected, first query history
through List Session Events."* Multi-agent work is addressable too (`List Session Threads`,
`Get a Session Thread`). Sessions can be cancelled, archived and deleted.

**Q5. What limits exist per Desktop / CLI / Cloud / Plugin surface?** — see §3.

### 2.2 Architecture when a credential exists (must not deviate)

The mission's §11 line is `CUBI Chatroom → Native AI Assistant → Existing Gateway → Supported Qoder
Integration`. Concretely, and respecting "no parallel Gateway":

1. A **new outbound capability** on the existing `UniversalCapabilityGateway` (e.g.
   `qoder.agent.session.start`, `qoder.agent.turn.send`) with `side_effect=write`,
   `approval_mode=human`, `revision_required=false`, scope `tenant/project`, hosts `internal` — so
   the existing authorization, audit and idempotency journal apply unchanged. `qoder` is *not* a
   supported host for it; the plugin surface must not be able to summon Qoder.
2. An **outbound host adapter module** beside `qoder_host_adapter.py` (which is inbound-only today),
   holding the HTTP calls, the SSE reader and the error-code mapping.
3. **Credential from secret/vault only** (owner decision 3): the SA Key is read from the deployment's
   secret store, exchanged for an Identity-bound SAT per chat user, TTL no longer than the chat
   session (`ttl_seconds` max 43200). It is never in a prompt, task instruction, or repository file.
4. **Identity provisioning**: `POST /api/v1/forward/identities` on first connect with
   `external_id = <cubi user_id>`; CUBI stores only `identity_id`. Disconnect = disable/delete the
   Identity plus revoke the SAT (`.../service_account_tokens/revoke`) — both have real effect per the
   doc note *"Business requests using the token are rejected after the Identity is disabled or
   deleted."*
5. **No UI until this is live.** The "اتصال حساب Qoder" option stays unrendered until an end-to-end
   call succeeds against a real credential; a button that cannot work is exactly the "display
   interface" §10 forbids.

Status: **BLOCKED** — missing dependency is the Qoder Service Account credential (SA Key) and the
workspace binding. Source locations: no outbound adapter exists in `src/construction_pm/`; the seam
is `ai_assistant_orchestration.py`, whose orchestrator is documented in its own docstring as
*"Provider-free"*, i.e. there is deliberately no outbound provider call in the native assistant today.
Adding one is the work described above, gated on the credential.

### 2.3 Qoder credential rules — each mission requirement mapped

| §10 requirement | Mechanism Qoder documents |
|---|---|
| Do not take or store the user's Qoder password in the chatroom | PAT/SA Key/SAT bearer only; *"PATs are prefixed with `pt-`, and the full value is shown only once at creation. Never commit a token to source control or share it."* |
| Use the official OAuth if one exists | OAuth exists **for Qoder-side connectors calling MCP servers** (including `mcp_oauth` credentials in a Vault with PKCE and browser consent), not for a third-party app calling the Cloud Agents API. For the inbound call the official method is PAT/SA Key/SAT, so §10's fallback clause applies: *"if the only official supported method is a Personal Access Token or API Key, use that method with minimal permission."* |
| Credentials encrypted and held server-side | *"Credentials are encrypted at rest. Only the linked Sessions can read credential contents at runtime."* — [cloud-agents/vaults](https://docs.qoder.com/cloud-agents/vaults); plus CUBI's own secret store for the SA Key |
| No raw credential in UI, chat history, logs or audit | *"access_token is never returned in API responses"*, *"credential secrets are write-only — you can only delete and recreate"*; CUBI must likewise never persist the SAT it mints (per-call, TTL-bound) |
| Each credential tied to its own CUBI user | Identity-bound SAT: `subject_type: "identity"`, `identity_id` in the response |
| User A's credential unusable by user B | *"Its holder can act only as that Identity and cannot operate on another Identity's data."* |
| Cancellation, rotation and expiry have real effect | *"An expired SAT cannot be refreshed; use the SA Key to call the exchange endpoint again"*, `Revoke a Service Account Token`, and 403 when the target Identity is disabled |
| Do not build a demo UI when unsupported | Applied: no chatroom surface exists for this direction |

---

## 3. Official Qoder limitations, by surface

| Surface | Limitation (verbatim where quoted) | Source |
|---|---|---|
| Desktop | Custom MCP config is *"user-level and its configuration is saved under `mcpServers` in `~/.qoder/settings.json`"*; `<project>/.mcp.json` requires approval; plugin `.mcp.json` is a separate scope | [qoder/connectors](https://docs.qoder.com/qoder/connectors), [cli/mcp-reference](https://docs.qoder.com/cli/mcp-reference) |
| Desktop | *"Connectors that use stdio and connectors bundled with a plugin are ineligible for direct sync."* — this repository's `.mcp.json` is stdio with `env: {}`, so it can neither carry a per-user bearer nor be synced to the cloud | [developers/connectors/oauth](https://docs.qoder.com/developers/connectors/oauth) |
| Desktop → Cloud sync | Syncable sources are *"User-level AppHub connectors that use Streamable HTTP and that you have authorized locally with your current account"* and *"Independently configured user-level HTTPS connectors that have no static request headers and whose server URLs have no query parameters."* | [developers/connectors/oauth](https://docs.qoder.com/developers/connectors/oauth) |
| Plugin | *"Do not place secrets in task instructions or commit them to a repository; use the authentication or environment mechanism supported by the server."* | [developers/connectors/oauth](https://docs.qoder.com/developers/connectors/oauth) |
| OAuth callback | Registered callbacks are fixed: `https://mcp.qoder.com/api/mcp/oauth_callback` and `https://mcp-test.qoder.ai/api/mcp/oauth_callback`; endpoint must validate `Authorization: Bearer …`; *"Never share raw Access Tokens, Refresh Tokens, or Client Secrets."* | [developers/connectors/oauth](https://docs.qoder.com/developers/connectors/oauth) |
| CLI | PAT created at `https://qoder.com/account/integrations`, consumed as `QODER_PERSONAL_ACCESS_TOKEN`; *"If you have both set the `QODER_PERSONAL_ACCESS_TOKEN` … authentication uses the PAT from the environment variable first"*; browser sign-in gets automatic token refresh | [cli/authentication](https://docs.qoder.com/cli/authentication) |
| CLI/managed gateway | *"Managed Gateway requests use the current Qoder sign-in credential"*; *"An interrupted tool call is not replayed automatically"* — CUBI write tools therefore need their own idempotency claim, which the Gateway journal provides | [cli/mcp-reference](https://docs.qoder.com/cli/mcp-reference) |
| Cloud API | Beta: *"Lock the API version and add compatibility handling when running in production"*; new beta behaviour must be declared with `x-qoder-beta` | [api/conventions/overview](https://docs.qoder.com/cloud-agents/api/conventions/overview) |
| Cloud API | Max request body **4 MB**; *"Other APIs currently have no application-layer rate limit"*, but gateway-level burst suppression *"may return 429 or 503"*; clients must retry 5xx/429 with exponential backoff (1s→2s→4s, max 3) | same |
| Cloud API | SAT TTL 1–43200 s; an SAT with both `qca.access` and `forward.access` *"has administrator access to Forward resources... Do not provide it to end users or untrusted clients"* | [api/conventions/authentication](https://docs.qoder.com/cloud-agents/api/conventions/authentication) |
| Cloud API | Session budget is enforced (`budget.max_credit_cost`, and a new turn is rejected once cumulative Credits reach the limit); usage is metered per model call (`span.model_request_end.model_usage.credits`) and per session (`session.usage`) | [forward/sessions/create](https://docs.qoder.com/cloud-agents/api/forward/sessions/create), [stream-events](https://docs.qoder.com/cloud-agents/api/forward/sessions/stream-events) |
| SSE | Reconnection is the client's job; without `Last-Event-ID` *"Only Events created after the connection is established are delivered"* (behaviour change dated August 24, 2026) | [sse-initial-connection-behavior-change](https://docs.qoder.com/cloud-agents/sse-initial-connection-behavior-change) |
| Both | Personal vs enterprise spaces differ in ownership, auth and Credits; Forward resources are workspace-bound | [personal-and-enterprise-spaces](https://docs.qoder.com/cloud-agents/personal-and-enterprise-spaces) |

---

## 4. Named gaps in this document's own claims

1. Direction A evidence is a real composed process with a real store and real OAuth grants — run
   against SQLite in tests, not against the deployed Postgres host, and not driven by a human click
   inside Qoder Desktop. Until CMP-01 is observed in the installed plugin with production data, no
   row in the registry may be `LIVE_VERIFIED`.
2. Direction B is **documentation-derived only**. Nothing in this repository calls the Qoder Cloud
   Agents API, so every statement in §2 is a quote plus a design, not a verified integration.
3. The plugin's own `.mcp.json` still ships stdio with empty `env`, which cannot carry the bearer.
   Switching it to a hosted Streamable HTTP connector with OAuth is the remaining packaging step, and
   it changes what is syncable to Qoder Cloud.
4. Write tools additionally require a pinned revision (`CUBI_MCP_REVISION` at boot, or
   `cubi/project_select` with `revision_id`); without it the refusal is
   `GATEWAY_REVISION_REQUIRED`, which is correct behaviour but is a usability cliff for the plugin.
