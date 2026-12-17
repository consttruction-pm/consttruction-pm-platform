# Test and Acceptance

## 1. Commands

| Layer | Command |
|---|---|
| Workbench Python | `PYTHONPATH=src python -m pytest tests/test_ai_workbench_http.py tests/test_ai_workbench_orchestration.py -q` |
| Deployment routing | `PYTHONPATH=src python -m pytest tests/test_workspace_shell_routing.py -q` |
| Routing Python | `PYTHONPATH=src python -m pytest tests/test_production_web_app.py tests/test_preview_runtime.py -q` |
| Web unit | `cd apps/web && npm test` |
| Web typecheck | `cd apps/web && npm run typecheck` |
| Web build | `cd apps/web && npm run build` |
| Browser E2E | `cd apps/web && CUBI_CHROME_NO_SANDBOX=1 npm run test:e2e:preview` |

## 2. Python coverage

`tests/test_ai_workbench_http.py` (29 tests) covers:

- delegation of non-owned paths;
- missing and unknown session → 401;
- forbidden or foreign project → 403;
- full context payload, including project scope, permissions and studio
  statuses;
- data date resolved from the settings provider, and `null` when unavailable;
- viewer cannot propose; planner can;
- risk command resolves to `WIRED_WRITE` and can execute;
- scenario command resolves to `BLOCKED` and cannot open;
- Persian import command resolves to the partial import studio;
- unknown command returns one clarifying question;
- empty command, invalid locale, invalid correlation, oversized body;
- wrong method → 405 and unknown action → 404;
- **Phase 7 gates**: a project owned by another tenant is not disclosed to the
  requesting session; the same project id in two tenants resolves to each
  tenant's own record; the data-date provider receives the session tenant;
  scope fields in the command body cannot override the URL project or server
  revision; encoded separators, `.`/`..` segments and control characters in the
  project id are rejected with `PROJECT_ID_INVALID` before any lookup;
- the decision studio reports `WIRED_WRITE` only when the canonical proposal
  runtime is mounted and stays `PARTIAL` with a reason otherwise.

`tests/test_ai_workbench_orchestration.py` (27 tests) covers the envelope,
intent rules, objective/constraint extraction, studio registry and the pure
planner.

`tests/test_production_web_app.py` adds:

- `_safe_next` preserves `/ai-workbench` with `project`/`lang` only, and drops
  unknown or unsafe query values;
- the document redirects without a session and preserves the deep link;
- with a session it serves `ai-workbench.html`, not the Engineering shell;
- `ai-workbench.css` is served from the web root.

`tests/test_preview_runtime.py` adds:

- the preview document gate and preserved `next` target;
- the Workbench document is not the `#app` workspace document;
- the stylesheet is served;
- an undocumented `redirect` parameter is dropped.

`tests/test_workspace_shell_routing.py` covers the deployment entrypoint that
Vercel maps every workspace document onto:

- `/app` and the retired `/enterprise` resolve without a rewrite query;
- `__path=enterprise`, `__path=cubi`, nested `/cubi/*` and `/ai-workbench`
  preserve the requested document;
- unknown, blank and traversal paths fall back to `/app` and never become a
  filesystem path;
- both API shell entrypoints use the shared resolver instead of forcing
  `PATH_INFO` to `/app`;
- the `__path` marker is stripped from the user query before the HTTP boundary
  builds a post-login `next` target;
- both `vercel.json` files route `/cubi` and `/ai-workbench` to the shell, and
  every deployment build stages `enterprise.html`, `ai-workbench.html` and
  `ai-workbench.css`.

## 3. Web unit coverage

`apps/web/src/workbench-model.test.ts` (16 tests):

- studio labels and stable studio order;
- English fallback and Persian values through the shared localization system;
- HTML escaping for dynamic values;
- status tone vocabulary only;
- plan opens a studio only when the server allows it;
- one clarifying question is surfaced;
- 5×5 matrix groups stored ratings without recalculating;
- analysis counts read server rows; critical count from stored flags;
- the canonical `workspace.wbs_nodes` collection drives the WBS count, with the
  legacy `workspace.wbs` field only as a fallback;
- stored metrics keep their values and stable order; source refs are unique;
- query/project helpers preserve only the intended parameters;
- only an `https://docs.oracle.com/` reference becomes a Help link; other
  origins, `http:` and `javascript:` are refused;
- proposal impact compares the literal `activity.create` payload with the
  current read (not present → no warnings);
- proposal impact names an existing activity id and an unknown WBS by code
  without calculating a schedule;
- proposal impact states `CURRENT_STATE_UNAVAILABLE` when no read is held and
  ignores tools other than `activity.create`;
- only a missing or failed AI provider is classified as a fallback condition; a
  stale revision or an authorization refusal is not.

`apps/web/src/workbench-render.test.ts` (23 tests):

- the edit form pre-fills stored values and the rendered revision;
- stored values are escaped in the edit form;
- the history panel renders server events and an honest empty state;
- the inspector offers edit and history; a read-only session gets no edit;
- the inspector swaps to the edit form while editing;
- without a baseline the EVM section states `INSUFFICIENT_DATA` with no control;
- a stored baseline exposes baseline, currency and data-date inputs;
- earned-value values are shown exactly as the server returned them;
- an authoritative EVM error is surfaced verbatim with no fabricated metrics;
- a read-only session sees no proposal list; an empty store is stated without a
  fabricated row;
- a pending proposal offers approve/reject and never execution, with the payload
  escaped; an approved proposal offers execution only;
- the analysis panel renders the canonical WBS element count, not the legacy
  field;
- a pending `activity.create` proposal renders the literal impact table with the
  current state, the proposed change and the "no schedule/cost/EVM calculation"
  note;
- an existing activity id and an unknown WBS render `data-impact-warning` codes
  rather than a fabricated comparison;
- an unavailable workspace read renders `data-impact-error` and
  `CURRENT_STATE_UNAVAILABLE`;
- a stale proposal shows a warning and no control; an executed proposal shows
  the canonical result and decision maker; a read error shows its stable code;
- the assistant transcript renders canonical messages, escapes them, links to
  Decision & Approval and offers no approve/execute control of its own;
- an empty transcript with nothing pending renders no region.

## 4. Browser acceptance (real preview)

The journey added to `apps/web/e2e/preview-e2e.mjs` runs headless Chrome against
the real WSGI runtime, real SQLite stores and the real API composition:

1. the preview runtime serves the landing page, and the two product
   environments resolve to their own documents: `/enterprise` redirects to
   `/cubi/` (308), `/cubi/` serves the Enterprise document and bundle, and
   `/cubi/enterprise/*` and `/ai-workbench` keep their session gates and deep
   links;
2. unauthenticated `/ai-workbench` redirects to `/login` and keeps the project
   and language;
3. planner sign-in returns to the Workbench;
4. the header carries the pinned project, five studios and the server statuses;
5. the fresh revision shows the empty risk state, not fixtures;
6. a risk is created; the table, the matrix cell and the inspector agree;
7. the risk is edited with its rendered revision; the status and revision 2 are
   read back and the audit history lists the events;
8. a full document reload reads the updated record back;
9. the typed sentence is sent to the canonical assistant turn endpoint first. On
   a runtime where that surface is composed the turn answers it without any
   external provider: a read command executes and the reply names the tool and
   the payload it measured, and a command that would change the project is
   stored as a proposal instead of executed. `AI_ASSISTANT_NOT_CONFIGURED` is
   the answer of a runtime where the turn surface is *not* composed: the panel
   states that honestly and routes the same sentence through the
   deterministic planner, which returns four separated blocks and names the
   canonical studio (the transcript keeps the user message and offers no
   approval control);
10. the scenario studio renders `BLOCKED` with zero controls;
11. the analysis studio shows four stored counts (read from the canonical
    `activities`/`wbs_nodes`/`relationships` collections) and states
    `INSUFFICIENT_DATA` for EVM with no control when no baseline exists;
12. a baseline is captured through the canonical service; the EVM form appears;
    submitting it surfaces the server refusal (`EVM_`/`EARNED_VALUE_`) and draws
    no fabricated figure;
13. the decision studio starts empty; a canonical `activity.create` proposal is
    created through the runtime, listed as proposed with approve/reject and no
    execute control; the pending proposal shows the literal impact table with
    its WBS node and no `CURRENT_STATE_UNAVAILABLE`/`ACTIVITY_ID_EXISTS`
    warning; rejecting records the decision; a reload shows the rejected
    proposal with no live control and the activity was never created;
14. the locale switch is exercised across all ten product locales (`en`, `fa`,
    `de`, `zh`, `ar`, `fr`, `ja`, `ko`, `ru`, `tr`): each keeps the five studios,
    sets its document language, flips direction only for `fa`/`ar`, and Persian
    translates the shell instead of mirroring English; the run ends in English.

Screenshots: `ai-workbench-en.png`, `ai-workbench-fa.png` under
`apps/web/e2e/artifacts/`.

### Native assistant surface witness

`apps/web/e2e/assistant-native-witness.mjs` drives headless Chrome against the real
managed preview and answers one question per user-visible assistant surface. Each
scenario is judged from independent sources recorded in the same ledger row: the
rendered DOM, the raw CDP wire capture of the turn request and response, and an
out-of-band read-only query of the store the server wrote.

| Surface | Document | What the surface itself must show |
|---|---|---|
| S0 | `/preview/health` | the health block reports the turn surface the routes really hold, and the uncompounded runtime reports the one it does not |
| S1 | `/ai-workbench` | a structured read answers with the tool and the payload it measured, the figures are the project's own, a mutating command is stored rather than executed, an unknown command and a free-form sentence clarify and record nothing, a stale revision is refused with its own code, an empty-scope read refuses before anything is reserved, an executed read over an empty register reports the zero it measured, and every turn is attributed and mutation-free in the store |
| S1-FA | `/ai-workbench?lang=fa` | the same native answer renders in the Persian document |
| S2 | `/app` | the rail opens the chat panel and the actions panel together, the panel answers a read and says the record is not pending, an empty register reads as a verified zero and never as rows, an answer that arrives across a workspace repaint reaches the visible panel, the actions panel lists the executed read without an approve control, and a read-only session can ask but cannot create or inspect records |
| S3 | `/cubi/workspace` | the enterprise surface carries no assistant entry point at all |
| S4 | `/platform/` | the public launcher is an entry point, not a pretend chat |
| S5, S6 | `/ai-workbench`, `/app` | on a runtime whose turn surface is not composed, both surfaces refuse with `503` and say so, and neither invents an answer |

Two compositions and two planted controls are required, because one green page can mean
either "answered" or "silently not wired":

```text
CUBI_LABEL=enabled  CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs
CUBI_LABEL=fallback CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs --fallback
CUBI_LABEL=plant    CUBI_PLANT=S2-RACE,S1-UNKNOWN,S0-COMPOSED CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs   # every named row must end FAIL
CUBI_LABEL=plant-fallback CUBI_PLANT=S5-HEALTH CUBI_CHROME_NO_SANDBOX=1 node e2e/assistant-native-witness.mjs --fallback
node --test e2e/witness-control.test.mjs   # the harness contract, against every body, with no browser
```

The instrument is not allowed to grade its own homework. A scenario body that
returns a field the harness owns aborts the run rather than overwriting its verdict
column; a surface whose scenarios aborted stays `UNVERDICTED` instead of passing;
stand-in text (`lorem ipsum`, `TODO`, `placeholder`, …) in a rendered answer is a
red, while the composer's own instructional `placeholder` attribute is excluded on
purpose; and every captured turn is filed with the surface that issued it, so an
orphan, misfiled or unverifiable turn is a red. An uncaught page exception is a red,
while console errors are reported and not gated, because a deliberately refused turn
request logs its own `503`. Every `/api/` response of `500` or worse is censused on both compositions and
split in the ledger between the turn route and everything else, so a `0` on the second number means nothing
unexpected broke rather than that the phase never looked. A surface with no assistant entry point is reported as
`MISSING_SURFACE` and a surface designed without a turn as `DESIGNED_WITHOUT_TURN`;
neither counts as an answer, and neither is counted as a failure of the assistant.

Two of these rules were only reachable by accident, so they no longer live inside the driver. The runtime
half is `apps/web/e2e/witness-control.mjs` and the static half is `apps/web/e2e/witness-scan.mjs`, and
`npm test` runs both against the shipped driver on every push, with no browser and no server. That matters
because `DRIVER_FIELD_COLLISION S6-REFUSED: status` fired on the fallback composition after twenty-one
enabled rows had passed the same rule unnoticed: a check that runs only when a leg happens to reach it is
not a check. The scan parses the driver with the project's own TypeScript compiler and resolves what each
body publishes, including the page-side objects reached through a `...view` spread and through a bare
`return view;`, so the claim is "24 of 24 bodies, 135 published keys, no harness column among them" rather
than "the one row this leg executed". A spread it cannot resolve is reported in `unresolved_spreads`
instead of being counted as clean, and the test asserts that list is empty.

The plant works the same way. `expect()` on a planted row used to record that the condition "would probably
have passed", which proves nothing about non-vacuity; `makeExpect()` now runs the un-planted assertion
through the same path a product red takes, writes the measured `green` or `red` into the ledger, and only
then forces the row red. `CUBI_PLANT` accepts a list, so one leg can prove several rows contradicted, and
each ledger row carries the condition it actually measured. The controls are non-vacuous by construction:
injecting a `status` key into a body literal, into a page-side evaluated object, and into a bare-returned
object each turn the scan red, while the same scan over the shipped driver stays clean.

Naming a row is not the same as contradicting it, and the instrument had to learn that twice. The S5 and S6
rows are registered only by the uncompounded composition, so `CUBI_PLANT=S2-RACE,S1-UNKNOWN,S5-HEALTH` on an
enabled leg fired two plants and silently ignored the third while the ledger still described a three-row
control; `plantCoverage()` now publishes `planted_fired` and `planted_unreached` separately, prints
`PLANT_UNREACHED=...`, and the fallback composition runs its own planted leg so the forced-red path is proved
in both compositions. A plant also used to change the page: forcing the red by throwing abandoned the row
mid-body, so planting `S2-RACE` stopped it right after its raced submit, that turn stayed in flight, and the
next workspace row graded the stale state and reported `S2-PROPOSALS` red — a red that measured the harness.
Re-mounting the surface did not repair it either; the DOM was new, the in-flight turn was not. So the rule is
now stated where it belongs: a plant never interrupts its row. `makeExpect` records the measured condition and
defers the forced red through a pending slot that `scenario()` claims with `takePlant` only after the body has
run every assertion it owns, and clears on the failure path so a plant cannot survive into the row after its
own. A planted row therefore leaves the surface exactly where a passing row would leave it. Each verdict also
publishes `red_rows`, and the trio wrapper compares a planted leg against the clean leg on the same head: a red
that neither its own plant contradicted nor the clean leg already reported refuses the stage as
`PLANT_ATTRIBUTION_REFUSED` instead of being published as a product finding.

Deferral changed what a planted row publishes, and the readback had to follow it. Because a planted body now
runs to completion, each of its own assertions records the condition it measured, so one leg contradicts three
rows through sixteen measurements (`S0-COMPOSED` measures seven on its own). The wrapper still counted records
against the armed names, and refused a leg in which every armed plant had in fact fired. Coverage is now
computed by `plantMeasurementCoverage()`, which groups measurements by row and reports an armed name with no
measurement at all as `PLANT_MEASUREMENT_REFUSED`; the wrapper imports that function and `plantAttribution()`
from `e2e/witness-control.mjs` rather than restating them, so the rule the 18-test contract suite executes is the
rule that decides the stage, and the leg's own `plant_measurement` field is recomputed independently and must
agree (`PLANT_READBACK_DISAGREEMENT`). Both refusal codes are printed before the non-zero exit: each one once
named a shell variable inside the node script, so the leg exited on a `ReferenceError` and the log carried a
stack trace where the refusal code should have been.

The same obligation falls on the legs that are not a browser. The CI mutation control for the repaint property
compares the *collected* counts of the mutant and restored runs and names the row the mutant turned red, because
moving a test from pass to fail is exactly what a mutation is for — comparing pass counts refused a control that
had fired as designed. The skip itemizer runs a withhold control (`PLANT_DROP`) and a copy of itself with the
pre-fix tally pattern, so `SKIP_ITEMIZATION=COMPLETE` means the arithmetic was seen to be capable of refusing
both a withheld reason group and a summary line it cannot parse. The RAM-sensitivity leg now has two guards over
its own comparison — a missing tally refuses with `counts_missing` and an unassigned elapsed time refuses with
`duration_missing` — and each guard is proved necessary on its own: `tools/assistant-ram-controls.sh` and the
portable `tools/ram-instrument.test.mjs` delete one guard at a time and replay a state in which the other guard is
satisfied, so the counts mutant can only be explained by the counts guard and the duration mutant only by the
duration guard. The untouched block is also replayed against four states it must refuse (variables unset, a lost
summary line, a differing pair, a non-zero leg exit) and one it must pass, with the `PASS` line required to quote
the tallies and durations read back from the finished run's own log. That proof no longer depends on this host:
`apps/web/e2e/ram-instrument.test.mjs` execs both instruments from `npm test`, so the web CI job on
GitHub-hosted `ubuntu-latest` fails unless every assertion line is recorded as PASS. The same wrapper re-reads the
bundle's threshold disclosure (`assistant-ram-threshold-disclosure.md`) and requires every quoted block to appear in
an archived run log, with a planted tally change proved to break that check, so a hosted runner can catch a quote
that was written rather than measured. A scoped workflow
(`.github/workflows/assistant-ram-instrument.yml`) is authored to add the Windows read path on
`windows-latest`; it is not delivered yet, because the token on this machine is an OAuth App token without the
`workflow` scope and GitHub rejects any commit that adds a workflow file. No hosted runner claims the local resource
gate: the instruments print
`LOCAL_RESOURCE_GATE=not_proven_here`, because the free-RAM grant that funded this gate is a property of the
instrumented machine.

## 5. Enterprise environment journey (same browser run)

The same managed run drives the Enterprise environment from its own document,
using the Enterprise persona and the same real stores:

1. `/cubi/login/` is served by the preview server; the page declares the demo
   endpoint in `meta[name="cubi-login-path"]` and renders persona buttons that
   post to `/preview/login`, not a credential form posting to `/api/session`
   (which the preview does not implement);
2. the Enterprise persona lands on the shared Personal Workbench, which shows
   the signed-in identity, both environment cards, both authorized projects and
   no restricted note; the Enterprise card links to `/cubi/enterprise/dashboard`
   and the Engineering card to `/app`;
3. the Enterprise dashboard is its own document (no `#app` root, `cubi-body`),
   renders the full sidebar (20+ targets, all `/cubi/`, `/workbench/` or `/app`,
   zero `/enterprise` links) and links back to `/workbench/`;
4. portlets answer 503 `ENGINEERING_SOURCE_NOT_CONNECTED` and the page states
   that honestly; the browser check tolerates only that recorded code on
   `/api/enterprise/{portlets,portfolio,evm}` and still fails every other 5xx;
5. the access registers read the seeded tenant store (users, roles, teams,
   organizations);
6. a task is created through the Task API form, read back from
   `/api/enterprise/tasks` and still present after a full reload;
7. the knowledge centre lists only what the server publishes, or states its
   empty/unavailable source, and never presents a failed read as guidance; the
   publication and translation badges repeat the server's status, and a card
   painted in the success tone must carry `publication_status: published`;
8. a directory record is created through the record form, accepted with a blank
   optional email, listed back from `EnterpriseWorkbenchStore` and then found in
   the append-only audit trail on `/cubi/enterprise/audit/`;
9. the Enterprise locale switch is exercised across all ten product locales:
   each keeps the Enterprise document (no Engineering root), sets `html lang`
   (including `tr-TR`), flips direction only for `fa`/`ar`, and translates the
   sidebar instead of mirroring English;
10. a non-Enterprise session (planner) is returned by the server gate to
    `/workbench/` with the restricted note and no Enterprise link.

## 6. Acceptance gates

| Gate | Requirement |
|---|---|
| Authorization | every workbench API call authorizes project + tenant on the server |
| Tenant isolation | a project id owned by another tenant is never disclosed, and a shared id resolves per-tenant |
| Scope binding | body/query cannot override tenant, project, actor, roles or revision |
| Request path | decoded project ids reject separators, dot segments and control characters |
| No fake data | empty/failed reads show explicit states; no sample records |
| Determinism | the same command with the same envelope yields the same intent/studio |
| Writes | idempotent, revision-checked, audited, read back |
| Approvals | proposal read, decision and execution use the canonical runtime with the pinned revision; a stale proposal has no control |
| Blocked studios | zero working controls |
| Environments | `/app`, `/cubi/*` and `/ai-workbench` are separate documents; Vercel builds stage each document and the shell restores the requested path |
| Localization | document `lang`/`dir` from the shared system; fallback announced |
| Help | a studio links only a recorded official page; no URL is guessed and per-control rows stay pending |
| Responsive | three columns at desktop; stacked at ≤ 980 px |
| Assistant | the panel calls `ai-assistant-turn.v1` first, and a composed runtime answers it with no external provider; the deterministic planner runs only where the turn surface is not composed, and the panel says which case it is; every other 5xx fails the browser run |
| Assistant statements | the panel may call a record an executed read only from the record the server stored for it, never from the reply text; a turn that answers across a workspace repaint is painted into the panel the user is looking at (see the witness below) |
| Cache | document is `no-store` |

## 6. Phase 7 security acceptance (implemented)

The workbench HTTP boundary now has explicit cross-tenant and scope-binding
tests, not only the lifecycle service tests:

| Test | Proves |
|---|---|
| `test_project_owned_by_another_tenant_is_not_disclosed` | tenant B receives `403 PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED` for tenant A's project, with no project payload |
| `test_same_project_id_resolves_to_each_tenants_own_record` | the same id in two tenants returns each tenant's name and revision |
| `test_data_date_provider_receives_the_session_tenant` | derived settings are resolved with the session tenant, not a client value |
| `test_command_body_cannot_override_server_scope` | body `tenant_id`, `project_id`, `revision`, `actor_id`, `roles` are ignored |
| `test_encoded_path_separator_is_rejected` | `%2F` cannot inject a path segment |
| `test_dot_segment_project_id_is_rejected` | `.` and `%2E%2E` are rejected before lookup |
| `test_control_character_project_id_is_rejected` | `%00` is rejected before lookup |

Cross-phase acceptance for import, scenario and approval stays pending because
those contracts do not exist yet (see `IMPLEMENTATION_STATUS.md`).

## 7. What is not yet proven

- Cross-phase acceptance for import and scenario stays pending because those
  contracts do not exist yet. Proposal/approval is exercised end to end where
  the canonical runtime is mounted; scenario-specific approvals await #1989.
- Per-studio Help deep links (see `HELP_CROSSWALK.md`).
- Production PostgreSQL composition is wired but only preview SQLite is
  exercised by the browser journey; the deployment path is covered by the
  existing composition tests.
