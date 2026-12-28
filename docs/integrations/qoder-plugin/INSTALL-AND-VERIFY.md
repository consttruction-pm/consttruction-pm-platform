# Install and verify in Qoder Desktop

## What this package ships

| Component | Path | Loaded by the host |
| --- | --- | --- |
| Manifest | `.qoder-plugin/plugin.json` | yes |
| Skills | `skills/cubi-capability-discovery/SKILL.md`, `skills/cubi-engineering-lifecycle/SKILL.md` | yes — activated on the `description` trigger in each file's frontmatter |
| Command | `commands/cubi-project-status.md` | yes — appears as `/cubi-project-status` |
| MCP connector | `.mcp.json` → `py -3 -m construction_pm.mcp_server_cli` | yes — a stdio child process the host starts |
| Safety rules | `rules/safety-and-authorization.md` | **no** — `rules/` is not one of the host's convention directories, so each skill links it explicitly instead of relying on automatic loading |

There is one command and two skills. Earlier drafts of this file listed
`cubi-audit`, `cubi-status`, `cubi-scenario-review`, `cubi-release-gate` and
`cubi-handoff`; none of those files exist in the package, so a checker following them
would have reported a broken import where there was none.

## Two conditions the declaration cannot carry

`.mcp.json` ships `"env": {}` because no credential, token or machine-specific path may
travel in a committed package. That is correct for security and incomplete for launch,
so both consequences have to be handled on the host:

1. **The interpreter must be able to import `construction_pm`.** The declared `cwd` is
   the plugin root, which after installation is the plugin cache directory, not this
   checkout. The launch therefore depends on the package being installed into that
   interpreter (`pip install -e .` of this repository, or a `PYTHONPATH` the host passes
   through). Verified on this host, where the editable install resolves.
2. **`py` is the Windows launcher.** On macOS or Linux the declared command is not on
   `PATH` and the server fails to start. Until the declaration picks a portable launcher,
   install on Windows or adapt `.mcp.json` locally — and do not commit a local adaptation
   that names a machine path.

An unset or blank `CUBI_MCP_DB` is not an error: the connector composes over an ephemeral in-memory
store and says so on stderr — on the first request that needs a capability surface rather than at
process start, since the handshake-only boot recorded as item 8 of §4 in
[QODER-CONNECTION.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md).
That store has none of the engineer's rows, so every report answers empty. Name the deployed SQLite
file with `CUBI_MCP_DB` in the server's environment (host-side configuration, never the committed
declaration) before expecting project data.

## Import

1. Open **Extensions → Plugins → Add Plugins** and choose **Import plugin**.
2. Select this repository root — the folder containing `.qoder-plugin/plugin.json`. A ZIP
   must carry that file at its root with no wrapper folder.
3. Enable the plugin at user or project scope, then start a new task.
4. Confirm the surface: `/cubi-project-status` appears in the slash menu, the two skills
   are listed, and the `cubi-gateway` MCP server shows as connected with 70 capabilities.
   A red server that timed out in the handshake prints no log line at all, because the
   surface has not composed yet; `capabilities registered over an ephemeral in-memory
   store` means it composed and no database was named.

## STDIO verification, measured

`tests/test_qoder_plugin_package.py::TestTheDeclaredLaunchSpeaksStdio` starts the exact
argv the package declares, from a directory outside the checkout, with no `PYTHONPATH` and
no CUBI variables, and speaks real JSON-RPC to the child:

| Check | Measured result |
| --- | --- |
| `initialize` | `serverInfo` = `cubi-gateway` `0.1.0`, capabilities `[tools]` |
| capabilities registered | 70 (the figure the stderr line below carries; the leg asserts the line, not the number — `tools/architecture/test_assistant_surface_census.py` pins the set at 70) |
| `tools/list` without a credential | `MCP_AUTHENTICATION_REQUIRED` |
| `tools/call` without a credential | `MCP_AUTHENTICATION_REQUIRED` |
| exit code after stdin close | 0 |
| stderr | `cubi-mcp: 70 capabilities registered over an ephemeral in-memory store (set CUBI_MCP_DB to the engineer database)` |

The leg closes on `tools/list`, so the banner it reads is the composition that request forced rather
than one printed at process start. Measured twice on this host against the landed tree, the same child
answers `initialize` at **t+0.81 s** and **t+2.55 s** from spawn — inside the **30 000 ms** the host
allows a connector, on a machine where the same launch took **t+21.19 s** before this change and
**31.9 s** cold. Item 8 of §4 in
[QODER-CONNECTION.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md)
carries the full before/after table.

Anonymous sessions therefore discover nothing and invoke nothing, which is the owner's
"هیچ دسترسی ناشناس یا مشترک مجاز نیست" requirement, tested rather than asserted.

An install that lists no `progress.read` or `tracking.read` after the Update Progress / Tracking
slice (2026-12-21) is correct, not stale: the connector composes neither the Update Progress service nor a tracking read
model, so `progress.read` and `tracking.read` are absent from this surface by design and are verified
on the preview composition instead. The Activity Table read (2026-12-21, same day) left the connector figure where
that slice had it — **54** at the time — for the same kind of reason — no `activity_api` reaches `build_ai_action_tools` on this surface, so no
activity id is published here and the read is verified on the preview composition (61 capabilities
since the Workspace control room read the same day, which registers nothing here either) and
by its own family suite. The three-surface arithmetic is gap 6 of
[ASSISTANT_TOOL_REGISTRY.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md).

A cost question is the exception, and the reason this page moved from 54 to 57 on 2026-12-22 and to
**63** on 2026-12-23:
`cost.read` mounts over the `CostAPI` this connector already composes for the risk tools' overrun
figures (`mcp_server_cli.py:362`), so it needs nothing the transport lacks, and the first Table E id
since the knowledge family to change the number an install sees, and the risk register's two writes take
it two further steps: `cost.read` moved 54 → 55, `risk.create` with `risk.update` moved 55 → 57, and
`risk.delete` 57 → 58; the approval-decision pair needed its own dependency bag and took 58 → 60, and
the expense trio mounts over the same `CostAPI` to reach the **63** a 2026-12-23 install saw — each one
measured by calling `mcp_server_cli.main()` in-process with the loop replaced by a stub that resolves
the bundle the way `MCPServer._resolve_connector` does, rather than counted off a table
(`cubi-mcp: 63 capabilities registered`). It is **70** today: the issue family — `issue.list`, `issue.read`,
`issue.create`, `issue.update`, `issue.delete`, `issue.comment`, `issue.history` — took the connector 63 → 70
in `de5986b49`, and `tests/architecture/test_assistant_surface_census.py`, added by the next unit
(`49288be22`), pinned the figure where a stale paragraph cannot: preview 78, connector 70, 43 ids on both, 37
write-class ids all gated. The preview figure the sentence above
carried as 61 is **71** here, and it moved six times to get there: `schedule.compare` took the booted
catalog 61 → 62 on 2026-12-21, `cost.read` took it 62 → 63, the two writes took it 63 → 65 because
`build_risk_tools` answered four ids where it answered two, and the family's destructive member took it
65 → 66 on the same single call, the decision pair 66 → 68 and the three expense writes 68 → **71** —
counted by the census leg in
`tests/test_ai_action_schedule_tools.py:784`, which is a test rather than a document. That ledger stops at 71:
the preview boots **78** tool definitions today, and `tests/architecture/test_assistant_surface_census.py` is
what pins it.

Re-run with:

```
PYTHONPATH=src py -3 -m pytest tests/test_qoder_plugin_package.py -q
```

## Authentication the connection cannot skip

A connection to CUBI is only usable once the account behind it has been accepted **by the server**. The
package carries no credential (`.mcp.json` ships `"env": {}`), and the surface above refuses everything to an
anonymous caller, so an install that never signs in discovers nothing and invokes nothing. There are exactly
two official ways in, and no parallel account system exists or was added:

1. **Hosted HTTP** — CUBI's own login page (`/login`, posting to `POST /api/session`), then
   `GET /api/oauth/authorize` for the consent screen and `POST /api/oauth/token` for the PKCE `S256` exchange,
   then the bearer on `Authorization`. The MCP
   transport refuses `auth/login` outright on this path
   (`MCP_AUTH_LOGIN_NOT_ALLOWED_ON_HTTP`): a model-visible login tool would put a password into a conversation
   transcript, and a bearer-shaped credential already exists for exactly this job.
2. **stdio connector** — `auth/login` with the same username and password, verified by the same
   `IdentityService` that signs the browser in. This is the only path where a credential crosses the pipe, and
   it is the path an operator configures, not a model.

Validation happens server-side, and the shipped codes differ per failure so a host can tell them apart:

| Payload | Answer |
| --- | --- |
| blank or whitespace-only username or password | **400** `LOGIN_FIELDS_REQUIRED` (stdio: `-32602`) |
| username member absent from the body | **400** `LOGIN_REQUEST_INVALID` |
| named account, wrong password | **401** `AUTHENTICATION_FAILED` — same shape either way, scrypt with a dummy hash so a missing account is not faster |
| sixth attempt on one address | **429** `AUTHENTICATION_THROTTLED` + `Retry-After` (5 per email, 20 per IP, 15 min) |
| foreign `Origin` on a state-changing call | **403** `ORIGIN_NOT_ALLOWED` |

What a session then is, and when it stops being one: only a SHA-256 hash of the credential is stored
(`cp_session` cookie, `cubi_csrf` double-submit), absolute lifetime 12 h, idle 2 h; authorization codes are
single-use with a 5-minute life; `grant_type=password` does not exist, so nothing can bypass the login page;
a refresh rotates the `coat_` bearer under a connection that stays the same person. Revoking the bearer,
deactivating, locking or expiring the account ends an **open** MCP session on its next request — `tools/list`
and `ping` alike answer **401** with the `WWW-Authenticate` challenge — and an `Mcp-Session-Id` belongs to the
account that was issued it: another account gets the same **404** a never-issued id gets, and a `DELETE`
without the owner's bearer gets **401**. Item 16 of §4 in
[QODER-CONNECTION.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md)
carries the reasoning and the code coordinates.

Every write on both transports stops at a server-side proposal that a *different* human approves, bound to the
exact operation, arguments, project and revision; a changed argument set, an expired window, a consumed
reference or a foreign project is refused rather than executed. Reads are unchanged. Nothing the client sends
can switch that off — a composition without the gate refuses with `AI_ACTION_APPROVAL_SURFACE_UNAVAILABLE`
instead of falling through.

Evidence, all of it on the real composed application rather than a mock:
`tests/test_plugin_connection_authentication.py` (**30** legs, the ten mandatory scenarios),
`tests/test_mcp_http_routes.py` (**38**), `tests/test_mcp_http_production_composition.py` (**28**),
`tests/test_hosted_write_approval.py` (**24**), `tests/test_mcp_server_composition.py` (**19**),
`tests/test_qoder_plugin_package.py` (**22**, including the credential-shape census over the shipped package).
No password, token or client secret appears in the package, in a log line, in an HTTP body or in any of the six
credential tables — the stored forms are a `scrypt$` hash and a 64-hex SHA-256 — and the accounts and
credentials used by those suites are throwaways created inside a temporary database.

## What this does not prove

- The plugin **is** installed on this host and its managed entry was read on 2026-12-23, twice more after
  the install was repointed: `plugin:cubi-engineering-enterprise-assistant:cubi-gateway` still comes back
  `status: failed` with `failureCategory: connectivity` — "did not finish connecting within 30000ms" —
  offering only get_server / list_tools / retry, and each accepted `retry` re-reads the identical failure
  at the same configuration revision, while a separate fresh conversation reads the same entry as
  `disconnected` with `toolCount: 0`. What changed is *which* build answers that spawn: the editable-install
  line now names a worktree of landed main, so `construction_pm` resolves to the tree whose surface this
  page describes — **70** capabilities, which read **63** the day that entry was sampled, not the **34** the
  stale sibling clone used to register (items 9
  and 10 of §4 in
  [QODER-CONNECTION.md](file:///D:/CUBI/Documents/GitHub/consttruction-pm-platform/docs/integrations/qoder-plugin/QODER-CONNECTION.md)).
  Measured through the declaration verbatim, the same cold process answers `initialize` at **t+3.83 s** and
  only reaches the anonymous `tools/list` refusal at **t+30.89 s**. What is left is not this tree's boot: the
  same fresh conversation that read `disconnected` watched `python.exe` for 56 seconds and saw the connector
  **never spawn**, and a clean repeat on this host — leftovers of the probe killed, the watch filtered on the
  command line (`*mcp_server_cli*`) instead of the image name, baseline zero — produced **zero** spawns across
  30 samples over 102 seconds after an accepted `retry`, before the same revision and the same
  `MCP_RUNTIME_NOT_READY` came back (item 10 of §4). So host-side counts will now match the figures here
  whenever a session does spawn one, but this page still does not prove a connected host surface.
- No authenticated CUBI session has been completed *from within* Qoder Desktop against a
  deployed runtime, so no capability in `CAPABILITY-STATUS.md` may be raised to
  `LIVE_VERIFIED` on the strength of this file.
- The connector's own stdio answers are not Preview UI evidence; a result that must be
  visible to an engineer in CUBI still needs the browser witness.

## Acceptance checklist

- [ ] Plugin appears in Installed and is enabled.
- [ ] `/cubi-project-status` appears in the slash menu and carries its argument hint.
- [ ] Both skills are discoverable and each names its activation trigger.
- [ ] `cubi-gateway` reports connected with 70 capabilities.
- [ ] `CUBI_MCP_DB` names the engineer's database before any report is requested.
- [ ] No CUBI password, token or API key appears in the package, the host configuration
      written for it, or the server log.
- [ ] An anonymous `tools/list` is refused.
- [ ] A blank or whitespace-only username or password is refused **by the server** with the code
      named above, before any throttle slot is spent on an unnamed account.
- [ ] Revoking the bearer (or deactivating the account) ends the open MCP session on its next
      request, and another account cannot drive or delete that session id.
- [ ] A write reaches a proposal and stops there until a distinct human approves it; a read answers
      with no proposal row created.
- [ ] The authenticated §9 OAuth flow is completed in a real Qoder session, and its
      evidence recorded separately from the checks above.
