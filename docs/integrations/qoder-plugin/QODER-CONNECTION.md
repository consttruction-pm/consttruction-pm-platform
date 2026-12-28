# CUBI ↔ Qoder connection

Both directions of the mission, in one place: what runs today, what is only documented, and which
official Qoder mechanism each claim rests on. Status words are the ones defined in
[CAPABILITY-STATUS.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/CAPABILITY-STATUS.md);
per-tool evidence is in
[ASSISTANT_TOOL_REGISTRY.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md).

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
| Streamable HTTP (hosted) | `build_mcp_http_routes` mounted additively by `production_composition.py:2274-2281` (re-pinned 2026-12-22 after merging `main`: the row cited `:1007-1053`, which is a Comparisons passage on both trees, so the number was wrong rather than moved) | user-level HTTPS connector with `qoder_url` | `Authorization: Bearer …` header |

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

## 2. Direction B — CUBI Chatroom → Qoder (implemented, blocked on the credential)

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

### 2.2 What is implemented, and what is still missing

The mission's §11 line is `CUBI Chatroom → Native AI Assistant → Existing Gateway → Supported Qoder
Integration`. The code now exists up to the credential; the credential itself does not.

1. **Outbound client** — `src/construction_pm/qoder_cloud_agents.py`
   (`QoderCloudAgentsClient`, `client_from_environment`). HTTPS-only unless a test opener opts in,
   redirects refused, request and response size bounded, per-call timeout, injectable opener, and
   stable error codes (`QODER_UNAUTHORIZED`, `QODER_FORBIDDEN`, `QODER_NOT_FOUND`, `QODER_CONFLICT`,
   `QODER_RATE_LIMITED`, `QODER_HTTP_<status>`, `QODER_UNAVAILABLE`, `QODER_RESPONSE_INVALID`,
   `QODER_RESPONSE_TOO_LARGE`, `QODER_TOKEN_NOT_ISSUED`, …). The credential appears only in the
   `Authorization` header: never in an exception message, a `repr`, a URL or a body. Methods:
   `find_identity`, `ensure_identity`, `enable_identity`, `disable_identity`, `issue_service_token`,
   `revoke_service_token`, `identity_client`, `start_session`, `get_session`, `send_message`,
   `read_events`, `read_reply`.
2. **CUBI-side tools** — `src/construction_pm/qoder_agent_bridge.py` builds five
   `AIActionToolDefinition`s (table below) that the native assistant proposes and a human approves.
3. **Registration** — `register_qoder_agent_capabilities(registry, client=…)` in
   `qoder_capability_registration.py`. `client=None` registers nothing at all. The contracts are
   `supported_hosts=("internal",)`, permission `assistant.action` (an existing Engineering grant, not
   a new one), writes are `approval_mode=human` bound to `ai_action_runtime.propose:<id>`. They are
   composed in `deployment/production_runtime.py` beside the other tools and are deliberately absent
   from `mcp_server_cli.py`, the Qoder-facing connector.
4. **Identity and ownership** — the Forward Identity is derived from the authenticated
   `context.subject_id` as `external_id` and never from a payload. A `session_id` *is* accepted from
   a payload, so it is verified against the platform through `GET /api/v1/forward/sessions/{id}`:
   the session's own `identity_id` must equal the caller's Identity, and the check runs when the
   proposal is created and again before the handler can act.
5. **Least privilege per call** — identity provisioning uses the deployment credential; the session
   calls run on an Identity-bound token minted for that one call (`ttl_seconds=300`), which is never
   stored, logged, or returned in a tool result.
6. **No UI** — the "اتصال حساب Qoder" option stays unrendered. A button that cannot work is exactly
   the display interface §10 forbids.

| Capability id | Action | Approval | Permission | Hosts | Status |
|---|---|---|---|---|---|
| `qoder.agent.session.start` | write | human | `assistant.action` | `internal` | BLOCKED — credential |
| `qoder.agent.turn.send` | write | human | `assistant.action` | `internal` | BLOCKED — credential |
| `qoder.agent.reply.read` | read | none | `assistant.action` | `internal` | BLOCKED — credential |
| `qoder.agent.connection.reconnect` | write | human | `assistant.action` | `internal` | BLOCKED — credential |
| `qoder.agent.connection.disconnect` | write | human | `assistant.action` | `internal` | BLOCKED — credential |

Status: **BLOCKED on the credential, not on the platform.** What is missing is
`CUBI_QODER_API_KEY` (a Service Account Key or PAT) and `CUBI_QODER_TEMPLATE_ID` from the
deployment's secret store, plus the workspace binding. With them absent,
`client_from_environment` returns `None`, no tool is built, no contract is registered, and no
request is attempted — the capability is absent rather than stubbed.

Evidence: `tests/test_qoder_cloud_agents.py` (58 cases) and `tests/test_qoder_agent_bridge.py`
(24 cases), all against an injected opener, plus
`tests/architecture/test_qoder_reverse_registration_boundary.py` (5 cases), which pins the
composition itself: the credential is read from the environment only, the tools are built only when a
client exists, the Qoder-visible registration filters them out, they are registered through the
internal-only path, and the Qoder connector never imports this direction. **Nothing has been run
against the real Qoder API**, so no row above may be read as verified behaviour of the platform.

Deliberately not implemented, although the API documents it: SSE streaming (`read_reply` reads one
history page and never polls), `user.tool_confirmation` approvals inside the chatroom, session
cancel/archive/delete, session `budget`, Session Threads, Schedules, Channels and Decisions.
`revoke_service_token` exists and is tested, but no token id is persisted, so a disconnect disables
the Identity and lets the last per-call token expire on its own. Write capabilities keep
`revision_required=true`, so the chatroom session must pin a revision like every other CUBI write.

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
| stdio connect | The host will not hold a connector that has not finished the MCP handshake inside a fixed **30 000 ms**; the managed entry then reads `status: failed` with `failureCategory: connectivity` and offers only get_server / list_tools / retry, and a `retry` on an unchanged build re-reads the same failure | measured on this host 2026-12-23 against the installed plugin's managed entry, and in the boot legs of §4 item 8 |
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
2. Direction B's *platform behaviour* is still documentation-derived. The client and the CUBI
   tools are implemented and unit-tested against an injected opener, but no call has ever been
   made to the real Qoder Cloud Agents API, so every statement in §2 about what Qoder does
   remains a quote from the official documentation, not a verified integration.
3. The plugin's own `.mcp.json` still ships stdio with empty `env`, which cannot carry the bearer.
   Switching it to a hosted Streamable HTTP connector with OAuth is the remaining packaging step, and
   it changes what is syncable to Qoder Cloud. The *server* half of that step was closed on
   2026-12-23 (item 12): the hosted endpoint now answers the discovery a connector performs before it
   holds any credential, so an OAuth row needs no typed endpoints and the token stays in Qoder's own
   store. What is open is the row itself - it has to be created in Qoder against the Preview origin, and
   the shipped `.mcp.json` is not going to be replaced until such a row is observed listing tools.
4. Write tools additionally require a pinned revision (`CUBI_MCP_REVISION` in the connector's
   environment, or
   `cubi/project_select` with `revision_id`); without it the refusal is
   `GATEWAY_REVISION_REQUIRED`, which is correct behaviour but is a usability cliff for the plugin.
5. **What Qoder discovers is the connector's surface, not the assistant's.** The connector registers
   **70** capabilities on the tree this unit documents; it registered **63** when this item was written, and
   the seven `issue.*` ids mounted 2026-12-26 are the difference — `de5986b49` put them on this surface and
   item 16 names the census that pins the figure. Both are figures its own composition line prints rather
   than one counted off a table (item 8 below says when that line arrives). The enumeration below is the 63;
   the re-measurement later in this item carries the 70:
   the 26 `form_*` tools, `project.comparison`, the seven `report.*` ids added when the report family
   was composed into `mcp_server_cli.main()`, the 16 capability-family ids of
   [ASSISTANT_TOOL_REGISTRY.md Table E](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md)
   (`compliance.*`, `risk.*`, `coaching.*`, `procurement.*`, `team.*`), the three
   Work Products and Documents reads (`document.search`, `document.read`, `document.version`),
   the central audit history read (`audit.read`), the three knowledge corpus reads
   (`knowledge.search`, `knowledge.read`, `knowledge.ask`) added 2026-12-20, and the cost roll-up read
   (`cost.read`) added 2026-12-22 — the first Table E id since the knowledge family to reach this surface —
   plus `risk.create` and `risk.update`, mounted the same day, which take that family's share from 13 to
   15, and `risk.delete` mounted 2026-12-23, which take it to 16; the approval-decision pair and the three
   expense writes, both mounted the same day, are five further ids here, and they arrive differently — the
   pair needed the connector's own `EnterpriseWorkbenchStore` bag (`mcp_server_cli.py:335-341`) while the
   trio mounts over the `CostAPI` that bag's neighbour already builds (`:314-316`). Those five, the risk trio,
   `report.run` and the six `form_*` writes are the 14 ids this surface registers as anything but a read,
   and the deletes among them — `risk.delete` and `expense.delete` — are the only two the map classes
   `destructive` rather than `write`. The project-issue family, mounted 2026-12-26, is seven further ids on
   this surface and the fourth destructive one: `issue.list`, `issue.read` and `issue.history` classify
   `none`, `issue.create`, `issue.update` and `issue.comment` classify `write`, and `issue.delete` classifies
   `destructive`, all four mutations carrying `approval_mode="human"`. It needed its own register rather than a
   bag borrowed from a neighbour — the connector composes a `P6IssueAPI` at `mcp_server_cli.py:439-446` over
   the `conn` and `transaction_manager` it already holds, hands it to `build_issue_dependencies` at `:447-450`,
   and passes that bag as `issues=` at `:491` — which is why this sentence records a mount rather than a
   refusal. The bucket
   split above is the census the same composition prints (`TableE-families 16`, `decision.* 2`, `expense.* 3`,
   `form_* 26`, `report.* 7`, `document.* 3`, `knowledge.* 3`, `audit.read`, `cost.read`,
   `project.comparison` — 63 together), and its
   `side_effect` census reads 49 none, twelve writes -- six of them `form_*` -- and **two destructive** of 63.
   Re-measured on the tree that carries the issue family, the same two censuses print **70** together — the
   `TableE-families` bucket now **23**, the other nine entries unchanged — and read **52** none, **fifteen**
   writes and **three destructive**, with **18** ids carrying `approval_mode="human"`; both readings come from
   calling `mcp_server_cli.main()` in-process, and the connector's own stderr boot line prints the 70 beside
   the database path.
   The Update Progress and
   Tracking reads (`progress.read`, `tracking.read`, added 2026-12-21) are **not** among them and the
   connector booted 54 on that slice's tree: `mcp_server_cli.main()` hands `build_ai_action_tools` no `progress`
   keyword, because the connector has no lifecycle app to share a tracking object with and the run
   register it would read is the SQLite table the dialog owns. The
   [registry's gap 6](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md)
   carries the three-surface arithmetic this produced (connector 54, preview 58 on the pair's own tree
   and 59 counting SC-43's `scenario.read_reflection`, production 81). The Activity Table read
   (`activity.read`, added 2026-12-21) is absent from the connector for the same reason and for the same
   price: `mcp_server_cli.py:452` passes no `activity_api` keyword, so the whole activity family —
   including the mutations the connector has never carried — is composed on preview and production only.
   That slice moved the other two figures to **60** and **82** while leaving this one at **54**, which is
   what the registry's gap 6 re-measurement records. The Workspace control room read (`workspace.read`,
   also 2026-12-21) is absent for the same kind of reason and moves the other two to **61** and **83**:
   `mcp_server_cli.py:452` hands `build_ai_action_tools` no `workspace_read_service`, because the connector
   composes no published snapshot register, so the early and late dates, float and criticality this read
   exists to answer would come back unavailable on every row. The new architecture wiring test
   (`tests/architecture/test_production_runtime_workspace_wiring.py`) pins that absence by reading the
   call site's keywords rather than letting this sentence stand alone. The Comparisons window read
   (`schedule.compare`, also 2026-12-21) is absent from the connector for the identical reason and moves the
   preview alone to **62**, leaving this figure at **54** and production at **83**: `mcp_server_cli.py:452`
   hands `build_ai_action_tools` no `schedule_compare`, because the connector composes no scenario-lifecycle
   app, and that app is what resolves the reflection side of a comparison
   (`test_the_connector_composes_no_comparison_read_and_says_nothing_about_it` reads the keywords instead of
   trusting this). Production is the second half of the same story and the reason the figure does not move:
   the deployed runtime calls the window's own `compose_comparisons_service` at
   `deployment/production_runtime.py:1888`, that helper answers `None` for a Postgres Activity Master, and so
   neither the `/p6/comparisons` routes nor the assistant id mounts there — `schedule.compare` splits by
   store like `progress.read`, not by surface like `tracking.read`. The two comparison reads are mirror
   images on top of that: `project.comparison` is composed by the connector alone
   (`mcp_server_cli.py:343`, the one place `ProjectComparisonService(` appears in a composition), and
   `schedule.compare` by preview alone, so no surface today offers both and a Qoder prompt still cannot ask
   for the window's grid. The write half of that pair, `schedule.calculate` (2026-12-22), splits by surface the
   other way and is the first Table E id the deployed runtime composes alone: production moves to **84** while
   this figure stays **54** and the preview stays **62**. `schedule_calculate=` is passed at one call site in
   `src/` — `deployment/production_runtime.py:1974`, handed the `SchedulingJobApiHolder` built at `:1907` and
   filled when the lifecycle app returns its own `SchedulingJobAPI` through `scheduling_job_api_sink` at
   `:2573`. The other two surfaces have no durable job register, so advertising the id there would queue a run
   no worker could ever claim, and `tests/architecture/test_ai_action_tool_contracts.py::TestTheCompositionsExposeRealCapabilities::test_the_durable_run_id_reaches_only_the_surface_with_a_register`
   reads the three composed catalogs rather than trusting that sentence: the id and its `create` action are on
   the durable one, absent from the app and the connector. A recalculation sentence on a surface without the
   register is not quietly rerouted either — the resolver scores only the caller's own tool map — so with
   `schedule.calculate` removed from the 21-id live set every one of the ten primary sentences answers
   `clarification`/`AMBIGUOUS` with no command, measured on 2026-12-22 over the same fixture the routing tests
   use.
   `cost.read` (2026-12-22) moves all three of those figures by one, and is the reason this section can no
   longer say that a Qoder session reaches none of the schedule or progress reads: `mcp_server_cli.py:362`
   hands the builder `cost=CostReadDependencies(cost_api=connector_cost_api, ...)`, the very `CostAPI` this
   connector had already composed for the risk tools' overrun figures — one object behind both doors, which
   `test_the_connector_shares_its_risk_cost_api_with_the_assistant` reads out of the built registry. So the
   boot goes **54 → 55** here, **62 → 63** on the preview (`preview/runtime.py:2940`), and the deployed
   arithmetic **84 → 85** (`deployment/production_runtime.py:1867` builds `ai_cost_dependencies`, `:1979`
   passes it as `cost`). What the connector still lacks is not an id but a witness: a cost question asked in a
   Qoder session is answered on the store that transport boots on, not on the Postgres deployment, so the row
   stays inside gap 2 of the registry rather than advancing on the strength of this page.
   Of the 47 registered
   before those reads, a `write`-level member discovers 44 — `form_publish`, `form_update` and
   `form_workflow` are withheld by the grant check — and a `read`-level member discovers 40; the
   seven new reads were not re-measured through the per-account authorizer, and raise those counts
   to 51 of 54 and 47 of 54 by arithmetic only: all seven ride grants that both the `write` and the
   `read` bundle already carry (`_LEVEL_PERMISSIONS`, `knowledge.read` at
   [authorization.py:194 and :207](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/application/authorization.py#L194)).
   `cost.read` rides the same two bundles for the same reason — its canonical permission is
   `project.read` ([qoder_capability_registration.py:90](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/qoder_capability_registration.py#L90)),
   which `authorization.py:192` and `:199` both carry — so this slice's arithmetic reads **52 of 55** and
   **48 of 55**, and it is still arithmetic rather than a discovery run. The risk register's two writes
   move that pair on one side only: their canonical permission is `project.write`
   ([qoder_capability_registration.py:210 and :193](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/qoder_capability_registration.py#L210)), which the
   write bundle carries (`authorization.py:200`) and the read bundle does not (`:190-196`), so a
   write-level member discovers 54 of 57 while a read-level member stays at 48 of 57 — the
   denominator up, the numerator not, which is the arithmetic shape of a capability withheld rather than
   a capability absent. `risk.delete` rides the same grant and the same split, and the pair was read off
   the two tables rather than carried forward: replaying every one of the connector's 58 contracts against
   `_LEVEL_PERMISSIONS` (`application/authorization.py:188`) gives **55 of 58** at
   `ACCESS_LEVEL_WRITE` -- withheld there still only `form_publish`, `form_update`, `form_workflow` -- and
   **48 of 58** at `ACCESS_LEVEL_READ`, whose withheld set is those three plus `form_clone`,
   `form_create`, `form_report_export`, `form_submission_write` and the three `risk.*` writes. The
   denominator moved and the read numerator did not, which is the same shape as the line above it. Still
   arithmetic against the boot's own snapshot rather than a discovery run: no identity is authenticated.
   The schedule, calendar and global-change tools — the remainder of
   Table D — still reach the native CUBI assistant and the production composition but not the connector, so a
   Qoder prompt cannot ask for `management.report` today even though the platform can run it.
   Exposing the rest of Table D over the connector is a scope decision for the owner, not an
   oversight to patch silently. The reverse `qoder.agent.*` tools stay internal-only in every
   composition, and the package check asserts the plugin's own command never advertises one.
6. **The declared launch only works on a Windows host that can already import the package.**
   `.mcp.json` names `py -3`, which is the Windows launcher, and ships an empty `env`, so the module
   has to come from an install of this repository rather than from the plugin cache the declared
   `cwd` points at. Both are documented in
   [INSTALL-AND-VERIFY.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/INSTALL-AND-VERIFY.md);
   neither is fixed by editing the committed declaration, because the obvious fixes either name a
   machine path or drop the stdio transport that the identity flow depends on.
7. **A store nobody named used to kill the process.** With `CUBI_MCP_DB` unset the connector aborted
   in `SqlProjectAccessStore.ensure_schema()` — `no such table: preview_project_member` — because
   that helper only adds the grant columns and the membership register belongs to the preview stores,
   which nothing on the connector path had created. It now creates them and reports the ephemeral
   store on stderr, which is why the anonymous-session refusal above is observable at all.
8. **The handshake used to cost more than the host's budget, and now does not.** §3's 30 000 ms is what
   the managed entry failed against; the endpoint was never unreachable. The declared launch imported the
   whole platform before it could answer `initialize`, because every module the composition needs was
   imported at the top of `mcp_server_cli.py`. Measured with one stdin probe on one host, twice each side
   of the change — spawn `py -3 -m construction_pm.mcp_server_cli` with `CUBI_MCP_DB=:memory:` and no
   other CUBI variable, write newline-delimited JSON-RPC, read the replies as the loop framed
   them then (`Content-Length` headers - item 13 moves the wire to newline-delimited JSON), and
   timestamp from the moment the process is spawned — where the connector's own
   `cubi-mcp: 63 capabilities registered over an ephemeral in-memory store` banner is the observable proof
   of *when* it composed:
   **before, on landed main:** the import leg is **19.83 s** with **501** `construction_pm` modules loaded
   (`openpyxl` present, `construction_pm.backend_p0.models` present), `initialize` is answered at
   **t+21.19 s** and the banner precedes it at t+21.17 s, so `ping` and `tools/list` arrive at the same
   **t+21.19 s** with the surface already built. From a cold cache the same launch measured **28.5 s** of
   import alone and **31.9 s** end to end — the two seconds past the host's budget, warm being **21.6 s**.
   **after, twice:** `initialize` at **t+2.55 s** and **t+0.81 s**, `ping` in the same instant, with no
   banner in either, and the banner arriving only with the first protected request — `tools/list` answered
   `MCP_AUTHENTICATION_REQUIRED` at **t+23.96 s** and **t+12.11 s**, which is the correct refusal and the
   honest timestamp of when the composition ran. The import leg is **1.10 s** and **0.74 s** with **14**
   `construction_pm` modules, and neither `openpyxl` — **4.0 s** of that old import's **15.8 s** of self
   time over 924 modules — nor `backend_p0.models` is reachable from it.
   The mechanism is one factory handed over as a callable: `main()` shrank to a single
   `run_mcp_server(connector, identity_connector=identity_surface)`
   ([mcp_server_cli.py:503](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server_cli.py#L503))
   — item 11 records the second argument, which did not exist here — and the imports the composition needs
   sit inside the factories rather than above them: **67** statements, **65** of them relative, from `:42` to
   `:176`, plus the composition body unchanged, returning the four objects the loop used to be handed
   (`:464`). `MCPServer` gained a
   `connector` field ([mcp_server.py:182](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server.py#L182))
   that `_resolve_connector` (`:162`) memoises, called from `_dispatch` only for
   `PROTECTED_METHODS` (`:86`, hooked at `:318`) — the six methods that read an identity, a grant store, a
   project pin or the registry. `initialize`, `initialized`, `ping`, `shutdown` and `exit` stay outside
   that set, which is what makes the deferral a boundary rather than a trick.
   What it does not buy: the eleven-to-twenty-one seconds moved out of the handshake, not out of the
   session, so the first request that needs a capability surface still pays it and a `tools/list` issued
   straight after `auth/login` is the slow call. The surface did not move: **63** ids, the same
   `side_effect` split (49 none / 12 write / 2 destructive), and the id sets the probe wrote for the before
   run and for both after runs are byte-identical.
   `tests/test_mcp_server_lazy_composition.py` pins the mechanism — the handshake with the
   factory never called, one composition across two `tools/list` calls, the positional-gateway path kept,
   a composition that raises retried rather than memoised (`:189`), and the module graph asserted in a
   subprocess (`:217`) because a wall clock is the one thing this repository cannot promise a runner. Eight
   legs at this unit; fourteen since item 11.
9. **The process the plugin spawns here was a stale clone; on 2026-12-23 it was repointed at landed
   main.** With the shipped `cwd` (the plugin cache) and no `PYTHONPATH`, `construction_pm.__path__` used
   to resolve to `D:\CUBI\Documents\GitHub\consttruction-pm-platform\src\construction_pm` — a second clone
   on `feat/qoder-oauth-pkce-identity` at `3d9bf29c7`, **482 commits behind** `origin/main` as it stood at
   `073fad7ce`, with a dirty working tree and no `ai_action_expense_tools.py` — so it registered **34**
   capabilities rather than the **63** every figure above counts. That resolution came from exactly one
   machine file: `site-packages\__editable__.construction_pm_platform-0.1.0.pth`, whose whole content is a
   single path line. On the owner's decision that line now names a fresh detached worktree of landed main
   (`D:\CUBI\Documents\GitHub\cubi-served-main`, sparse over `src apps shared scripts tools tests evidence
   skills`: **2 864 files, 50.1 MB**, with `docs/` deliberately out — the surface composes 63 without it and
   `tests/test_mcp_server_lazy_composition.py` passes **8/8** on that lean tree in 3.84 s, which is the check
   that made the exclusion safe). The old clone was not pulled, reset, checked out or written; its own 63
   dirty entries are **50** under `apps/web/e2e/` and **13** other `apps/web/` paths (7 modified, one
   deleted, 5 untracked) with **zero** under `src/construction_pm`, and every present one carries an mtime
   of `2026-12-20 19:45` or earlier — three days before this repoint — so nothing server-side of the
   owner's is hidden by the move. Reverting is one
   file copy back from `__editable__.construction_pm_platform-0.1.0.pth.orig-2026-12-23.bak`, kept beside
   the original and in the probe scratch directory.
   Measured through the declaration verbatim — [.mcp.json:4-7](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/.mcp.json#L4)
   means `py -3 -m construction_pm.mcp_server_cli` with `cwd` the installed plugin directory, no
   `PYTHONPATH`, and `CUBI_MCP_DB` unset, which `mcp_server_cli.py:50` turns into `:memory:`:
   **served main before this unit landed** (`71021ac1c`) answered `initialize` at **t+44.91 s** with the
   63-banner at the same instant — the repoint fixes the id set, not the boot; **served main after it**
   (`a91c5c0e1`), on a first launch with no bytecode cache at all, answered `initialize` at **t+3.83 s**
   and `ping` in the same instant with *no* banner, and printed
   `cubi-mcp: 63 capabilities registered over an ephemeral in-memory store` only when `tools/list` was
   refused at **t+30.89 s**; the warm repeat is **t+1.39 s** / **t+18.55 s**. The census taken on that
   served path is **63** with the same `side_effect` split (49 none / 12 write / 2 destructive), and its
   id list is byte-identical (`sha256` prefix `55f67dcf4b3d`) to the list the branch wrote.
10. **What the host calls "connecting" is still not answered, and today the evidence says the host never
    spawns the process at all.** Two `retry` calls on the managed entry after the repoint left `status: failed`
    / `failureCategory: connectivity` / "did not finish connecting within 30000ms" word-for-word unchanged at
    the same configuration revision (`30196347428521`); `list_tools` on that entry returns the bare string
    `MCP_RUNTIME_NOT_READY` with zero tools; a *separate* fresh conversation reads `cubi-gateway` in its own
    session surface as `status: disconnected`, `toolCount: 0`, `hasError: false`; and a 56-second watch of
    `python.exe` in that conversation counted **no spawn at all, ending at zero** — while the same
    conversation confirmed the `.pth` on disk resolves `construction_pm.mcp_server_cli` to the fresh
    checkout. So the connector's boot is no longer the unproven part (3.83 s cold above), and the host-side
    lifecycle is: an accepted `retry` here does not appear to re-spawn a stdio connector that a session has
    not yet demanded. That was re-measured cleanly on this host: with the leftovers of an earlier probe
    killed and the process list filtered on the *command line* (`Win32_Process`, `*mcp_server_cli*`) instead
    of the image name, the baseline was **zero**, a `retry` was accepted, and **30 samples over 102 seconds**
    found **zero** spawns — after which the entry still read the same `revision 30196347428521` failure and
    `list_tools` still returned the bare `MCP_RUNTIME_NOT_READY`. The filter matters: the same window first
    matched a live `python.exe -B -m construction_pm.mcp_server_cli` that proved to be an orphaned child of
    this probe's own heredoc, minutes older than the `retry`, and an image-name watch would have read it as
    the host having spawned the connector.
    Two reads from the same registry put that on the host's side of the line. The managed entry's
    `supportedActions` are `get_server` / `list_tools` / `retry` — there is no enable/disable on a
    plugin-owned connector, so nothing on this surface forces a reload short of toggling the plugin itself.
    And an unrelated plugin connector, `plugin:office-docx:office-docx`, sits in the identical state — same
    `failureCategory: connectivity`, the same 30 000 ms sentence, the same three actions — while the other
    **five** stdio entries in that list of thirteen read `ready`. Seven stdio connectors boot on this host and
    two do not, so the wall is not stdio transport; it is these two plugin processes, and `cubi-gateway` is
    not special.
    One connector-side fact belongs next to that, because it will matter the moment a spawn does happen. The
    request an MCP client waits for after `initialize` is `tools/list`, and `tools/list` is inside
    `PROTECTED_METHODS` ([mcp_server.py:106](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server.py#L106)),
    so an anonymous caller built the entire surface at `:283` before being refused at `:424` — **t+30.89 s**
    cold, nine hundred milliseconds past the host's budget, **t+18.55 s** warm. Those were the coordinates on
    the tree before item 11: closing that gap is *not* a reorder inside `_dispatch`, because
    `_resolve_connector` assigns the authenticator itself out of the bundle
    (`mcp_server.py:205-208`), so an honest cheap anonymous refusal needs a second, smaller factory that
    composes the identity surface alone and leaves the registry for the first authenticated request. That
    factory is what item 11 records.
    Nothing in this document moves a capability row on the strength of a probe: `risk.*` and the expense trio
    stay `WIRED_WRITE` until a live Qoder session lists and calls them through the connector.

    *Superseded on 2026-12-24, and the record says so because the hypothesis was wrong twice.* The host does
    spawn these processes. Two causes, both on the connector side of the line, were read off this host in one
    window (item 13): the managed entry's `args`/`cwd` carried a literal `~`, which Windows does not expand,
    so the child died on [can't open file 'D:\CUBI\~\AppData\...'] with `rc=2` in **0.15 s** - a process that
    lives 150 ms is invisible to a 30-sample poll, which is exactly what the watch above reported as "no spawn
    at all"; and once the paths were absolute the same child answered in **0.43 s** and still timed out,
    because it wrote `Content-Length` frames into a host that reads newline-delimited JSON. The zero-spawn
    observation was real and its interpretation was not. `plugin:office-docx:office-docx` sits in the same
    reported state for reasons this line has not measured and does not claim.
11. **The anonymous refusal is cheap now; the witness that is missing belongs to the host.** Two halves,
    measured the same day.

    *Connector side — the identity-only surface.* `main()` now hands the loop a second, smaller factory
    ([mcp_server_cli.py:503](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server_cli.py#L503)):
    `identity_surface` (`:484`) memoises `_compose_identity` (`:22`) in the process that owns it, and
    `connector` (`:489`) composes the gateway *over that same bundle* — `_compose` takes it as an argument now
    (`:92`) and reuses the authenticator, the config and the already-open connection instead of building a
    second one. The identity bundle carries four keys and no gateway: `connection`, `database_path`,
    `authenticator`, `config`, the store being whatever `CUBI_MCP_DB` names (`:50`) else `:memory:`. On the
    loop side `MCPServer.identity_connector` ([mcp_server.py:191](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/mcp_server.py#L191))
    is resolved by `_resolve_identity` (`:183`), which `_require_identity` calls before it resolves a token
    (`:251`) and `_dispatch` calls for every `PROTECTED_METHODS` method (`:324`); `_require_gateway` (`:216`)
    is what composes the platform, so only a caller that passed its identity check reaches it, and
    `cubi/project_select` asks for it directly (`:417`) because it reads the pinned project. A deployment that
    declares only `connector` falls through to the full bundle, which is why `auth/status` and every existing
    caller behave unchanged. The refusal did not change shape: an `MCPAuthenticationError` still becomes a
    JSON-RPC `INVALID_REQUEST` carrying the code as its message
    (`:264`), so a client reads `-32600` / `MCP_AUTHENTICATION_REQUIRED`, not a transport error.
    Measured with every `__pycache__` deleted and a fresh temporary store per launch, on the declared command
    `py -3 -m construction_pm.mcp_server_cli` and timestamped from the spawn: **before**, on the served tree,
    `initialize` at **t+1.10 s** and the anonymous `tools/list` refusal at **t+26.20 s**, **t+45.88 s** on the
    colder of two passes; **after**, on this tree, `initialize` at **t+2.02 s** and the refusal at
    **t+6.07 s**, **t+1.79 s** on the warmer pass. The repeat `tools/list` in each run answers in the same
    instant as the first, which is the memoisation rather than a second composition. The served surface did
    not move: **63** ids counted through the new `main()` itself,
    `tests/test_qoder_plugin_package.py` **22 passed**, the seven MCP suites green including **14** legs in
    `tests/test_mcp_server_lazy_composition.py`, `tests/test_ai_action_risk_tools.py` with
    `tests/test_ai_action_expense_tools.py` **78 passed**, and the registry anchor sweep reading **72 rows /
    0 drift** against both `HEAD` and `origin/main`. One worktree note so a future reader does not misread a
    regression: the plugin suite's first five failures here were cone-mode sparseness, not code —
    `.qoder-plugin`, `skills`, `commands` and `rules` are tracked files that no `git sparse-checkout list` in
    this set named until `git sparse-checkout add` did.

    *Host side — why the witness still has no session.* Option A, the owner's restart-free attempt, put a
    **user-scope** connector row on the declared argv with
    `CUBI_MCP_DB=D:/CUBI/AppData/Local/cubi-gateway-live/identity.sqlite3`. It did what the managed plugin
    entry never did: the process appeared, a `python.exe` PID 18932 started 13:44:40 carrying that command
    line. It still ended in "did not finish connecting within 30000ms", and `list_session_servers` over its
    18 rows kept `cubi-gateway` at `status: disconnected`, `toolCount: 0`, the `cubi-named` tool absent. The
    same launch mirrored in a probe against that same store answers `initialize` at **t+1.05 s** and the
    refusal at **t+8.02 s** — twenty-two seconds inside the wall, 909 312-byte database written, stderr empty.
    The decisive control was an *instant* server on the same user-scope path: `initialize` in 0.000 s,
    `tools/list` returning two tools, and the identical 30 000 ms sentence, after the host spawned it twice
    (PID 23628 at 13:49:37, PID 6188 at 13:49:43) with `MCP_DAEMON_RELOAD_FAILED` logged in that window. A
    server that answers in a millisecond cannot be why a connect times out, so the blocker is this app
    instance's stdio connect path for newly added rows, and there is no restart-free lever in the connector
    registry that closes it. The `cubi-gateway-live` row is left in place for the idle window the owner is
    coordinating; the control row was deleted, being this probe's own file. The live-session witness — and
    with it `risk.*` and the expense trio — stays unclaimed until that window, and the boot is no longer the
    reason.

12. **A hosted row can now find §9 by itself; the deployment was the wall, not the transport.**
    Item 3's packaging step died one request earlier than anyone could see from the code. Measured on the
    Preview on 2026-12-23, with no credential: `GET /api/mcp` → **405** `MCP_STREAM_NOT_SUPPORTED`, which
    proves the endpoint is mounted and rewritten; `POST /api/mcp` → **403** `{"code":"CSRF_ORIGIN_MISMATCH"}`;
    `GET /.well-known/oauth-authorization-server` → **200**; both `GET /.well-known/oauth-protected-resource`
    and `…/api/mcp` → **404** with the *platform's* `NOT_FOUND … fra1::` page, not a CUBI body. The two
    failures are different failures, and they needed different fixes.

    *Why the 403 was fatal.* The refusal a connector is supposed to read is the transport's
    `401` + `WWW-Authenticate` ([mcp_http_routes.py:278](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/http/mcp_http_routes.py#L278));
    the deployment's browser gate ([production_web.py:893](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/deployment/production_web.py#L893))
    answered first for every non-`GET` under `/api`, so the transport never saw the request. (Seven
    coordinates in this item were re-pinned when item 16 landed: commit `70f93e995` inserted the
    session-owner code into `mcp_http_routes.py` above them and nine lines of blank-field guard into
    `production_web.py` above its gate. The code each one names is the same code; only its line moved.) The gate exists
    to protect the cookie session, and this endpoint cannot ride a cookie: the transport reads only
    `Authorization` (`_bearer`, `:453`), overwrites any body `_cubi_token`, and refuses `auth/login` outright
    (`:364`). Exempting it removes no protection, so
    [production_web.py:567](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/deployment/production_web.py#L567)
    routes `/api/mcp` and the two discovery names with `browser_gate=False`, beside the precedent the OAuth
    family already used at `:566`. Every cookie surface keeps the gate - pinned by
    `tests/test_mcp_http_production_web.py::test_a_non_mcp_post_still_requires_a_browser_origin`, and the
    exemption itself is controlled by a signed-in browser on a foreign origin posting with a live
    `cp_session` and no bearer, which still gets **401** and no `Mcp-Session-Id`
    (`test_a_cross_site_page_with_a_live_cookie_still_gets_no_session`).

    *What discovery now answers.* `PROTECTED_RESOURCE_PATH` (`:53`) is served by the transport at both the
    issuer-root name and the name a strict client derives from the endpoint, built by
    `protected_resource_metadata` (`:89`): the absolute `resource`, the single `authorization_servers`
    origin, `bearer_methods_supported: ["header"]`, and the four §9 scopes. RFC 9728 §3.3 requires that read
    to survive a cross-origin fetch, so it carries `Access-Control-Allow-Origin: *` and nothing secret
    (`:269`). The 401 points at it through `resource_metadata` (`_challenge_for`, `:70`), and the origin comes
    from the authorization server the composition already built - `OAuthAuthorizationService.issuer`
    ([oauth_authorization.py:424](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/oauth_authorization.py#L424))
    threaded at [production_composition.py:2284](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/src/construction_pm/http/production_composition.py#L2284)
    - so no second deployment knob appears and a deployment without a published origin says
    `MCP_RESOURCE_ORIGIN_UNSET` instead of inventing one. A leg in
    `tests/test_mcp_http_production_composition.py::TestTheHostedDiscoveryChainCloses` follows the whole
    chain - refusal → named document → authorization-server metadata - and asserts the origin the resource
    names is the origin that issues tokens.

    *The half that is not Python.* `/.well-known/*` sits outside `/api/:path*`, so the document the code
    serves is unreachable until the platform routes it: two rewrites and two header blocks were added to
    `apps/web/vercel.json` (`:153`, `:157`) and mirrored in the repository-root copy, because row 74 measured
    what a mapping that lives only in the unread copy costs. `tests/test_vercel_entrypoints.py::test_the_discovery_documents_are_mapped_by_every_project_configuration`
    now enumerates all three well-known names in both files and still refuses any wider `/.well-known/`
    diversion, and `tests/test_mcp_http_production_web.py::test_the_deployed_mapping_reaches_the_resource_document`
    follows the query the file really sends.

    Legs: `tests/test_mcp_http_routes.py` **28 → 36**, `tests/test_mcp_http_production_composition.py`
    **8 → 12**, `tests/test_mcp_http_production_web.py` new at **11**, `tests/test_oauth_production_web.py`
    **15 passed**, `tests/architecture` green. One pre-existing failure was found while measuring and is fixed
    here rather than papered over: `tests/test_qoder_plugin_package.py` asserted that the shipped launch
    prints `capabilities registered`, which stopped being true the moment #2777 made the anonymous refusal
    answer from the identity surface. It reproduces on the untouched served tree, and the leg now pins the
    opposite - an anonymous launch composes no gateway and writes nothing to stderr - which is what §4 item 11
    claims.

    *Landed, and read live the next morning.* #2780 squash-landed as `8c5a0eae14094fd2d3f41639ebe95049a5528127`
    with every tracked leg green, and the same four anonymous requests against the Preview now walk the chain
    instead of stopping: `POST /api/mcp` → **401** `invalid_token` carrying
    `resource_metadata="https://…vercel.app/.well-known/oauth-protected-resource"` (the wall was the gate, not
    the transport), both protection-document names → **200** with `Access-Control-Allow-Origin: *` and
    `no-store`, and `GET /.well-known/oauth-authorization-server` → **200** whose `issuer` is exactly the origin
    the resource names, with `token_endpoint`, `authorization_endpoint`, `registration_endpoint`, PKCE
    `S256` only, and the four §9 scopes. `GET /api/mcp` still answers **405**, so the exemption did not widen
    the verb surface. On the served tree the same commit reads **96 passed** across the five connector suites
    after `.qoder-plugin`, `commands`, `rules` and `docs` were added to its sparse set - six plugin legs had
    failed on absent paths, not on code - with **63** capability ids, no internal-only leak, and a cold
    handshake from outside the repository in **1.83 s** that ends in `serverInfo=cubi-gateway`.

    *One dead pointer the live read caught.* Both discovery documents advertised a documentation URL the
    deployment does not serve: `resource_documentation` / `service_documentation` named `/docs/integrations/qoder`,
    which answers Vercel's **404** while `/integrations/` answers **200**. A connector cannot read a repository
    path, so both fields now name the served page, and
    `tests/test_mcp_http_production_web.py::test_the_documentation_pointers_name_pages_the_site_ships` follows
    each field out of the composed documents and resolves it against `apps/web/public` - pointing at an
    unserved path fails there instead of in production. No test had pinned the old value, which is how it
    survived a green suite.

    *The row exists now, and it stops one hop short.* On 2026-12-24, with every line parked, a
    `{"type":"http","url":"https://…vercel.app/api/mcp"}` entry was added to this host's own registry and
    the host walked the chain without being told to: `transportKind: streamableHttp`,
    `authentication: auto`, `authorizationKind: hosted-oauth`, `status: needs-auth`,
    `failureCategory: reauth_required`, `endpointOrigin` parsed to the deployment, and `authorize` offered in
    `supportedActions`. No restart was needed and none was performed, which retires item 11's host-side half.

    `authorize` then failed before a login page could open, and the host named the hop:
    `stage: client_registration`, `MCP_OAUTH_CLIENT_REGISTRATION_REJECTED`, `httpStatus: 403`. Read live, the
    deployment's own answer to `POST /api/oauth/register` is
    `403 {"error":"invalid_client","error_description":"Dynamic registration is disabled; register the
    connector as an administrator"}` with and without an `Origin` header - so it is §12's deliberate switch
    (`oauth_routes.py:359`, fed by `CUBI_OAUTH_DYNAMIC_REGISTRATION` at `production_composition.py:2290`) and
    not the browser gate. The decision on 2026-12-24 is to keep registration closed on a public host.

    Still unclaimed: the 63 ids listed through a hosted row — the connector's catalog on that date, **70**
    today (item 16) — and therefore every `WIRED_*` row in the registry.
    What stands between the two is an operator-registered client that the host can carry. The metadata honesty
    unit that used to be on that list - the one that stops advertising `registration_endpoint` while the switch
    is off - landed on 2026-12-24 and is item 14, and the client it asked for is item 15: the route exists, so
    what is left is an owner session on the hosted origin to call it with.

13. **The 30-second wall was the wire, not the clock.** The connector has been answering fast for two
    days; what it answered with was the problem. `MCPServer._write_message` emitted
    `Content-Length: N\r\n\r\n{JSON}`, which is the LSP shape, while the MCP stdio transport is
    newline-delimited JSON - so a host that parses the spec's framing sees a header line where a message was
    due and waits out its connect budget. `_read_message` already accepted both shapes, and that asymmetry is
    why every local probe passed: a probe written to read the connector's own framing is self-consistent and
    blind. The A/B that proves it ran on one host inside one minute against one file with one set of paths:
    a zero-work stdio server answering in `Content-Length` frames goes `failed` at **30000 ms**; the same
    server answering one message per line goes **`ready`**, and its tools come back from `list_tools`
    (**2 tools**). The loop now writes newline-delimited JSON by default, with `content-length` available
    behind `MCPServerConfig.stdio_framing` (`CUBI_MCP_STDIO_FRAMING` for the stdio entry point) so a caller
    written against the old shape keeps working; an unknown value raises
    `MCP_STDIO_FRAMING_UNSUPPORTED` at construction instead of quietly defaulting, because the quiet default
    is the wall. Since the entry below, that switch governs the
    handshake too: `main` hands the loop a framing-only config (`mcp_server_cli.py:503`, env read at
    `mcp_server_cli.py:524`) rather than letting `initialize` answer from the loop's default and only then
    adopting the deployment's shape. Input stays lenient in both directions. `tests/test_mcp_server_lazy_composition.py` grew five
    legs over the wire - no `Content-Length` byte on stdout, the switch still frames, a framed request is
    still understood, an unknown value is refused, and the CLI honours the environment - and the suite that
    drives the connector as a child process was already framing-agnostic, so it went on answering without a
    change. What this repairs on the host: `cubi-gateway-live` and the plugin's `cubi-gateway` row, both of
    which were measured answering `initialize` in **0.43-0.59 s** in the same window they were reported dead.

14. **The discovery document stopped promising a route it refuses, and a loopback authorization server read
    Qoder's own registration body.** `OAuthAuthorizationService.metadata()` carried the sentence "advertises only
    what this server accepts" while naming `registration_endpoint` unconditionally, and
    `OAuthHttpRoutes._register` answered every `POST` to that endpoint with **403** unless the deployment opened
    it. So the hosted preview sent connectors on the exact round trip item 12 recorded: discovery says register,
    registration says no. The document is now built from the same field that answers the `POST` -
    `oauth_authorization.py:434` takes `allow_dynamic_registration` and adds the member only when it is on
    (`:442`), and `oauth_routes.py:169` passes `self._allow_dynamic_registration`, the value the composition fed
    from `CUBI_OAUTH_DYNAMIC_REGISTRATION` (`production_composition.py:2290`) that also gates the refusal
    (`oauth_routes.py:359`). One owner, so the two answers cannot drift: when the member is missing the route is
    still mounted and still says *register the connector as an administrator*, rather than 404-ing like a
    missing feature.

    Legs, both states: `tests/test_oauth_routes.py:328` (closed document names no registration endpoint, and the
    blind `POST` is still refused) and `:349` (open document advertises it and the advertised call returns
    **201**), `tests/test_oauth_authorization.py:903` (the switch moves that one member and nothing else in the
    document), `tests/test_oauth_production_composition.py:218` (the environment variable alone decides both the
    document and the transport), and the two hosted chains that used to pin the old promise -
    `tests/test_oauth_production_web.py:320`, `tests/test_mcp_http_production_composition.py:677` - now pin its
    absence. **151 passed** across the five OAuth suites and **80 passed** across the four adjacent connector
    suites.

    *The loopback half is what made the static-client path legible.* With registration closed on a public host the
    403 body proves only the switch, and it hides the one datum an operator-registered client needs: the redirect
    URI Qoder would have registered. So the same first-party families were served on `http://127.0.0.1` with
    `allow_dynamic_registration=True` over a throwaway SQLite identity store holding no accounts, behind a stub
    gateway the transport never reaches (an unauthenticated `POST /api/mcp` is refused before the gateway is
    consulted), and a temporary row pointed at it. Qoder then walked the whole chain on its own -
    `POST /api/mcp` → **401** with the `resource_metadata` pointer → `GET /.well-known/oauth-protected-resource/api/mcp`
    (the per-endpoint name, not just the bare one) → `GET /.well-known/oauth-authorization-server` →
    `POST /api/oauth/register` → **201** → `GET /api/oauth/authorize` - and the registration body read:

    ```json
    {"client_name": "Qoder CLI (cubi-loopback-as-capture)",
     "redirect_uris": ["http://127.0.0.1:52425/oauth/callback"],
     "grant_types": ["authorization_code", "refresh_token"],
     "response_types": ["code"],
     "token_endpoint_auth_method": "none",
     "scope": "cubi.identity cubi.tools.discover cubi.tools.invoke cubi.project.select"}
    ```

    Four things follow from those six members. The callback **path is `/oauth/callback`** and the client is
    public, so an operator-registered connector needs no secret - only that one URI, and §9's RFC 8252 matching
    (`allows_dynamic_port`) already forgives the port. The **port was 52425 in all three samples** taken across
    two rows and two attempts, so it is a stable host choice rather than a per-attempt random one. The `scope`
    line is our own `scopes_supported` echoed back, which means what CUBI advertises is what CUBI will be asked
    to grant. And the `authorize` request carries `resource=http://127.0.0.1:…/api/mcp` (RFC 8707) beside PKCE
    `S256` and `state`, so the audience the transport expects is already on the wire.

    *Two host behaviours this pinned down.* A second `authorize` on the same row registered again under a
    **different** `client_id` (`cubi-client-4ce8c625…` then `cubi-client-28f5c023…`): the host does not cache a
    dynamically registered client across attempts, which is precisely why a closed switch has to be answered by
    a client id the row carries rather than by one the host obtained once. And carrying it works - the same
    attempt on the hosted row with `oauth.clientId` in its configuration logged
    `authorization_requested` → `sdk_authorization_response` → `browser_open_requested`
    (`callbackPort: 52425`) → `browser_open_accepted` with **no `client_registration` stage at all**, where the
    identical attempt an hour earlier had died at `client_registration` / 403.

    *Nothing was left behind.* Both attempts were cancelled, `clear_authorization` returned `cleared: false` -
    no token, no client secret and no stored credential ever existed for either row, which matches the flow
    having stopped at a sign-in redirect - the temporary row was deleted, and the loopback server process was
    stopped. The capture harness lives outside the repository, so no probe code is shipped and the plugin still
    carries no credential of any kind.

15. **The sentence "register the connector as an administrator" now names a route.** Item 14 left the honest
    refusal in place and proved what an administrator would have to register; this is the registering half.
    `POST /api/oauth/admin/register` (`oauth_authorization.py:55`) is not RFC 7591 and is deliberately absent
    from the discovery document (`tests/test_oauth_routes.py:1098`): the document describes what an anonymous
    connector may call, and this answers only to a signed-in platform owner, so advertising it would show a
    scanner where to aim while telling a connector nothing it is allowed to use.

    The policy lives on the service (`oauth_authorization.py:517`), not in the transport, so a future CLI or
    operator page inherits the same three guarantees instead of re-deciding them: a live CUBI session read from
    the user row, the repository's own ownership test (`:554`, which calls
    `application/authorization.py:359` - no new role was invented), and a client that stays public. Grants are
    pinned to `authorization_code` + `refresh_token`, the two this server implements, and a caller cannot widen
    them, widen scope (`:586` is the shape check on a pinned id) or obtain a secret: `register_client` is called
    with `public=True` and the method answers 500 rather than return if that ever stops being true (`:608`),
    checked instead of asserted so an `-O` run cannot turn a public registration into a credential-bearing one.

    *The redirect set is closed, which is the whole point of an administrator route.* The only permitted value
    is the callback this host was measured using (`oauth_authorization.py:63`,
    `http://127.0.0.1:52425/oauth/callback`), and an array that contains one value off that list fails the
    request outright rather than registering the half it liked (`:565`, with the rejected values named back
    beside the permitted ones so an operator can act on the answer). The port is free to move - §9's RFC 8252
    matching already forgives it - so the allowlist constrains the *target*, not the connector's bookkeeping.
    The transport adds two things a service cannot: this namespace skips the edge browser-Origin gate (a native
    connector posts a code exchange with no Origin at all), so the double-submit CSRF token is required before
    anything is written (`oauth_routes.py:430`), and an anonymous caller is answered **401** rather than a
    refusal that reads like a permissions problem (`:422`). It also re-reads the request body for this one
    route (`:520`): every other endpoint in the family flattens a JSON array to its first element, which for a
    redirect list would mean minting a client from a request the allowlist never evaluated.

    *Nothing about the closed switch changed.* Dynamic registration stays closed on a public host; the static
    path does not open the anonymous one, and a leg pins exactly that pairing on one deployment
    (`tests/test_oauth_routes.py:1067` - operator call **201**, blind call **403**). **29 legs** cover the new
    surface: ten at the service (`tests/test_oauth_authorization.py:912`), including a pinned id that already
    exists being refused rather than quietly updated, and twelve at the boundary
    (`tests/test_oauth_routes.py:852`) plus the existing namespace and secret-leak classes extended to the new
    path. **150 tests collected** across the two OAuth modules, all passing, and **337 passed** across the
    thirteen OAuth and connector modules that mount them.

    *The route was then walked end to end over real HTTP on loopback.* The harness (`oploop_dec.py`, kept with
    the other probes outside the repository) serves the real `ProductionWebApp` - real login route, real consent
    page, real grant store and the real capability gateway - on `http://127.0.0.1:<port>` with a throwaway SQLite
    database and two throwaway accounts, and drives thirty-one steps: an owner signs in through
    `POST /api/session`, registers `cubi-loopback-proof` through the administrator route, and the answer carries
    **no `client_secret` member** (`token_endpoint_auth_method=none`, both grants, the allowlisted URI only). The
    same signed-in browser then completes §9 for real: consent page **200**, approval **302**, the code received
    by a loopback listener whose `state` matched, exchange **200** with no secret, refresh **200** with a rotated
    bearer, and that bearer opening an MCP session (`serverInfo.name=cubi-gateway`) whose `tools/list` answered
    **63 tools** - the same 63 the gateway registered in that process, so the count is the catalog rather than a
    fixture. Two refusals came out of the same run: the browser cookie alone is still **401** at the MCP
    endpoint, and `introspect` answers `unauthorized_client` because that power stays with confidential clients
    (`oauth_authorization.py:1017`). Revocation was done through the API too - `{"revoked": true}`, then **401** on
    a fresh handshake; a session opened before the revocation keeps its principal, which is how the transport
    caches one, not a grant that outlived its token. **[Superseded by item 16: that sentence recorded a gap as
    behaviour. From `70f93e995` a revocation cuts the open session on its next request — `tools/list` and `ping`
    both answer 401 with the challenge — which is what
    `tests/test_mcp_http_production_composition.py::test_revoking_the_bearer_ends_the_connection_immediately`
    and `tests/test_mcp_http_routes.py::test_a_revoked_bearer_stops_working_on_the_next_request` now pin. The
    witness paragraph above stays as the record of the run that made the discovery.]** The temporary database
    was deleted on the way out, the
    password existed only inside the login body, and no token, code or cookie was written to any log.

    *Two measurements that answer questions the hosted witness will ask.* Port **52425 was already bound by the
    running host** on this machine, so the listener took an ephemeral port and the flow still completed - the
    allowlist constrains the target and RFC 8252 port matching does the rest, exactly as item 14 predicted. And
    `tools/list` returns **0** for a bearer whose session has no project in scope: the principal falls back to the
    deployment's pinned project (`mcp_server.py:251`), and with nothing pinned and no membership row the gateway
    hides everything. That is the visibility rule working, and it is the same rule §12's empty-registry note
    describes - not a defect in the static-client path.

    *What the hosted witness still needs is one owner session, not one more piece of code.* The route is served,
    tested and documented; what it lacks is a signed-in platform owner on the hosted origin, and this repository
    seeds no owner and self-registration yields a non-owner, so the first owner has to come from the deployment
    itself. Because the CSRF cookie is deliberately readable - double-submit is what compensates for this
    namespace skipping the edge Origin gate - an owner who is signed in on that origin can register the connector
    from their own browser tab in one same-origin call and read back a `client_id`. No password, token or secret
    passes through Qoder, this plugin, or any log on this machine. That is the remaining step, and it is an
    operator decision about who signs in, not an engineering one.

    *What the stdio rows needed was the landed code under them, and they have it now.* Both rows were failing
    `did not finish connecting within 30000ms` for a reason no local probe could see: the checkout this
    install resolves (`D:/CUBI/Documents/GitHub/cubi-served-main`) was eleven commits behind main and wrote
    `Content-Length` frames with no terminating newline, so a host that reads one line per message waited for a
    line that never ends. Brought up to date with a single `git merge --ff-only origin/main` — clean tree,
    detached head, no other worktree touched — the launch `.mcp.json` declares answers `initialize` on one line
    in **0.91–1.18 s**, and `cubi-gateway` and `cubi-gateway-live` report **`ready`** after a retry. On the same
    launch path, with a bearer registered through the route above, the pipe carries **63 tools**, the same name
    set the loopback HTTP witness recorded. Two numbers belong to that sentence and not to the framing: the
    first `tools/list` pays the entire platform composition cold (**57–85 s** measured), which the unit below
    took apart; and a row launched with the manifest's empty environment still
    lists **0** tools, because it is pointed at no database, no project and no bearer — the deployment's three
    `CUBI_MCP_*` values, not a missing capability.

    *The composition cost was four imports, and a listing needs none of them.* The first `tools/list` was
    measured at **57–85 s** cold on this machine because composing the catalog also imported two libraries a
    listing never opens: `openpyxl`, reached twice — through `src/construction_pm/resources/__init__.py:22`
    into `src/construction_pm/resources/xlsx_io.py`, and through the coaching tool's `importing/__init__.py:9`
    into `src/construction_pm/importing/excel_fidelity.py` — and `psycopg`, reached twice more, through
    `form_builder_api.py:68` into `src/construction_pm/form_builder_repository.py` and through
    `http/production_composition.py:186` into `src/construction_pm/summarize_postgres.py`. Each of the four
    now imports where the work happens instead: a function-local `Workbook` at
    `src/construction_pm/resources/xlsx_io.py:13`, `_load_workbook()` at
    `src/construction_pm/importing/excel_fidelity.py:20` which re-raises the same
    "openpyxl is required for Excel import" hint a host saw before, a cached `_dict_row()` at
    `src/construction_pm/form_builder_repository.py:22`, and a `find_spec("psycopg")` guard at
    `src/construction_pm/summarize_postgres.py:47` so the summary store can be named without the driver being
    loaded. Cold, on two fresh copies per state with the bytecode cache excluded from both: **34.99 s and
    31.14 s → 16.23 s and 16.35 s**, **63** capabilities registered either way, and the heavy families present
    in `sys.modules` before and absent after. On the pipe the host actually uses: `initialize` at **t+1.33 s**
    and the first authenticated `tools/list` at **t+8.20 s** with **63 tools**, the second listing **0.05 s**
    later. `tests/test_mcp_server_lazy_composition.py:652` is what keeps that honest — it composes in a fresh
    process and fails the moment `openpyxl`, `et_xmlfile`, `psycopg` or `psycopg2` reappears.

    *No warm-up thread, deliberately.* The host gives a connector **30 000 ms** to answer, and the worst
    measured cold composition now costs **16.4 s** with the wire at **8.2 s**, so a background thread would
    buy margin by composing a platform the session may never call, plus a second lifecycle to test. What
    remains unproven is the served host's own cold start: this machine cannot reproduce it honestly, because
    copying a tree has already read its files once. So the number to watch after the served checkout carries
    this change is the first `tools/list` on that origin; if it ever crosses the window, the next lever is a
    persisted catalog snapshot so a listing answers without importing the handlers. One caution travels with
    those figures: an earlier probe of this same pipe reported ~52 s for a 6 s composition because it waited
    for a reply to `notifications/initialized`, which is a notification and never answers. A host-side
    measurement that never separates "no reply" from "slow reply" will lie the same way.

16. **A connection is an account now, not a session id.** Four gaps between what the connector promised
    about authentication and what the transports enforced, found while implementing the ten authentication
    scenarios the owner's directive made mandatory. All four were closed in the code, and the legs that prove
    them are named at the end.

    *A session id was not bound to anyone.* `MCPHttpRoutes` resolved the bearer for `initialize` and for
    nothing afterwards: `PROTECTED_METHODS` went through `_require_identity`, but a notification and `ping`
    rode the `Mcp-Session-Id` alone, and `_terminate` deleted any id it was handed with no credential at all —
    so a guessed id could empty a deployment's session table, and one account that learned another's id could
    drive its pinned project. Item 15's loopback witness recorded exactly this from the outside, and that
    sentence is superseded above. `Mcp-Session-Id` is now issued against `(tenant_id, user_id)`
    (`_session_owners`, `_owner_of`), `_post` resolves the live grant once per request before any method is read
    — so one resolve cannot be spent twice on a twenty-part batch — and every post-handshake request whose
    owner differs is answered with the same **404** `MCP_SESSION_NOT_FOUND` a never-issued id gets, so a
    foreign account learns nothing about which ids exist. `DELETE` requires the bearer of the account that
    opened the connection and answers **401** + `WWW-Authenticate` otherwise. Keyed on the account rather than
    the token on purpose: a silent refresh rotates the `coat_` bearer under a connection that is still the same
    person.

    *A cookie session outlived its account.* `IdentityService.resolve` returned the roles and account type
    snapshotted in `StoredSession` at sign-in. Global Administration deactivating, locking, re-roling or
    expiring a person revokes no sessions (`user.update` does not) and the OAuth bearer path already re-reads
    `user.active` on every MCP request, so the browser held a strictly weaker guarantee than the connector: a
    deactivated account kept browsing with its old roles. `resolve` re-reads the user row, revokes the session
    on the request that finds the account closed, and answers with live roles and `effective_account_type`.
    `StoredSession`'s columns stay as the login-time record; they are no longer what a live request trusts.

    *Validation stopped at the form.* `POST /api/session` handed `{"username": "", "password": ""}` to
    `IdentityService.login`, which normalizes an empty string into the same **401** `AUTHENTICATION_FAILED` a
    wrong password produces and spends one of five per-email throttle slots on an account nobody named. A blank
    or whitespace-only field is now refused **400** `LOGIN_FIELDS_REQUIRED` before the identity layer
    (`production_web.py:649`), and the stdio `auth/login` refuses the same shape with `-32602`
    (`mcp_server.py:693`). A username that is missing entirely still answers `LOGIN_REQUEST_INVALID` through
    the shipped `or` fallback: naming no account and naming an empty one are different refusals, and the suite
    pins the code per payload shape instead of flattening them. The account check itself stays in
    `IdentityService` — the only writer of session rows — and no parallel credential system appeared.

    *The package scan was grepping for strings no credential has.* `tests/test_qoder_plugin_package.py` looked
    for `cp_` and `car_`; neither is a CUBI credential prefix (`cp_session` is a cookie *name*), so the check
    that exists to catch a shipped token had been blind to every real one. The shapes are read from
    `construction_pm.oauth_authorization`, the module that issues them — `CODE_PREFIX`, `ACCESS_TOKEN_PREFIX`,
    `REFRESH_TOKEN_PREFIX`, `CLIENT_SECRET_PREFIX` — beside the Bearer, third-party and private-key shapes, so a
    prefix added at the source is covered automatically.

    *What the ten scenarios need is one composed application, not ten mocks.*
    `tests/test_plugin_connection_authentication.py` builds `ProductionWebApp(api_app=
    build_project_lifecycle_wsgi_app(...))` with the identity store, the OAuth authorization service and the MCP
    HTTP transport on one WSGI stack, and drives it with the helpers imported from
    `tests/test_mcp_http_production_composition.py`, so the credential, the handshake and the approval flow are
    the same objects CI already exercises. **30 legs**: valid login → consent → PKCE → bearer → `initialize` →
    `tools/list`; each blank/short/wrong credential shape refused with the code named; deactivated, locked and
    expired accounts cut mid-connection including a fresh `initialize`; revocation, absolute expiry and
    single-use codes; `grant_type=password` refused as `unsupported_grant_type` because there is no password
    grant that could bypass the login page; a foreign session id and an ownerless `DELETE`;
    `MCP_PROJECT_NOT_AUTHORIZED` on an unauthorized select, `MCP_PROJECT_MEMBERSHIP_REQUIRED` with
    `membership_count: 0` for a non-member, and `GATEWAY_INPUT_INVALID` for a `project_id` smuggled into
    `form_create` (the schema is `additionalProperties: false`, so project scope cannot arrive in an argument);
    gated writes stopping at a proposal with nothing landed; and a leak census that asserts the test password is
    absent from captured logs, every HTTP body and all six credential tables while the stored forms are a
    `scrypt$` hash and a 64-hex SHA-256. Five legs disagreed with shipped behaviour and were rewritten to it, not
    the other way round: an already-consented client redirects with a code, consent=deny answers a 403 CUBI page
    carrying `access_denied`, zero membership is a named JSON-RPC refusal rather than an empty catalog,
    `auth/status` reports `{"authenticated": false}` instead of refusing so a host can diagnose a dead
    connection, and `form_create` takes `prompt` plus optional `library`/`locale`/`template_id`.

    *Mandatory login, and where a password may not go.* The requirement is met by the two official paths, and
    the suite pins both: the hosted path opens CUBI's own page (`GET /api/oauth/authorize` with a live session,
    consent CSRF-gated, PKCE `S256` mandatory, then `POST /api/oauth/token`) and the connector path is `auth/login` against the
    same `IdentityService` over stdio. Publishing a model-visible login tool would put a password into a
    conversation transcript, which §8 of the mission forbids; the HTTP transport refuses `auth/login` outright
    (`MCP_AUTH_LOGIN_NOT_ALLOWED_ON_HTTP`, `mcp_http_routes.py:364`) for the same reason. No connection in any of
    these suites exists without a credential that a server accepted.

    *Two figures this item leaves behind.* The catalog an install sees is **70** ids, not the 63 items 12-15
    carried: the issue family — `issue.list` through `issue.history` — took the connector 63 → 70 in
    `de5986b49`, and `tests/architecture/test_assistant_surface_census.py` pins preview 78 / connector 70 / 43
    ids on both — a 105-id union — with all 37 write-class ids gated. Through the deployed HTTP composition a `tools/list`
    returns **27** ids, of which exactly six are writes (`form_clone`, `form_create`, `form_publish`,
    `form_submission_write`, `form_update`, `form_workflow`), each `approval_mode="human"` and
    `idempotent is False`, and no read carries a gate
    (`tests/test_mcp_http_production_composition.py::TestTheHostedConnectorWalksTheWholePath::test_the_hosted_set_is_counted_on_its_own_and_only_writes_are_gated`).
    INSTALL-AND-VERIFY.md carries the same figure. The remaining Gap is packaging, not code: a hosted row in
    `.mcp.json` needs one OAuth client registered on the hosted origin by a signed-in owner through the route
    item 15 names, and registering it is a production admin action outside this unit.

