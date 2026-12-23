# CUBI Identity Environments — connection record

**Document ID:** CUBI-IDENTITY-CONNECT-001
**Status:** Implemented and landed on `main`; not deployed
**Date:** 2026-12-23
**Landed as:** `beab045fd2c8e71c246e4f70b086a07990812239` (PR #2756, squash, 42 files)
**Evidence:** `docs/workspace/evidence/identity-envs-connect-2026-12-23/`
**Governed by:** `CUBI-DESIGN-SYSTEM-001` (`docs/design/CUBI_PRODUCT_DESIGN_SYSTEM_AND_ENVIRONMENT_SHELLS.md`), `CUBI-ARCH-ENV-001`, `CUBI-ARCH-ROLE-001` (D-44)

## 1. What this unit was

The identity line had already designed and built five environments as an interactive prototype. This unit is
the connection step: attach those ready environments to CUBI's executable structure so they are reachable
through the real HTTP boundary, the real session, and the real project context — without redesigning them,
without building a parallel service, and without touching CUBI Engineering.

Nothing here is a new product capability. Each identity environment is an appearance of an environment
CUBI already has or states it does not have.

## 2. Address map

| route | document | gate |
|---|---|---|
| `/identity`, `/identity/` | `apps/web/identity.html` | session required, then 200 |
| `/identity/workbench` | same document, environment `workbench` | session required |
| `/identity/enterprise` | same document, environment `enterprise` | session + Enterprise grant |
| `/identity/scenario` | same document, environment `scenario` | session |
| `/identity/reports` | same document, environment `reports` | session |
| `/identity/ai` | same document, environment `assistant` | session |
| `/identity/<file>` (a tail with a dot) | the static file itself | none — assets are plain static |

Three surfaces answer these addresses, and each was wired rather than assumed:

- **Production** — root `vercel.json` rewrites `/identity`, `/identity/`, `/identity/:path*/` and
  `/identity/:path*` to `/api/shell?__path=identity…`, which
  `src/construction_pm/deployment/workspace_routes.py` resolves; `no-store` headers are declared for
  `/identity` and `/identity/`.
- **Served preview** — `src/construction_pm/preview/server.py` dispatches `/identity` ahead of `/app` in
  `_identity_shell()`.
- **Static Node preview** — `apps/web/preview-server.mjs` (port 4173) serves the document and its assets
  with no `/api`, which is exactly the case the honesty probes are written for.

Existing routes were not replaced. `/app`, `/workbench/`, `/cubi/enterprise/...` and the login flow are
byte-identical to their pre-unit state; `apps/web/app.html`, `apps/web/src/main.ts`, `apps/web/styles.css`
and `apps/web/public/styles.css` are unchanged blobs (see `measured-facts.txt` §9).

## 3. Session and role reuse

The identity gate decides only the two things the platform already decides elsewhere, and says so in its own
docstring:

- No session → `302 /login?next=<the requested /identity address>` with the cookie cleared, so a deep link
  survives sign-in. `_safe_next()` keeps only the `project` query parameter and rejects control characters
  and over-long values.
- Session without the Enterprise grant, requesting `/identity/enterprise` → `303 /workbench/`. The predicate
  is the existing one: `unified_roles(session.roles).intersection(ENGINEERING_READ_ROLES | {PLATFORM_OWNER_ROLE})`,
  where `ENGINEERING_READ_ROLES = {"viewer", "planner", "project_admin"}` and `PLATFORM_OWNER_ROLE = "global_admin"`.
  No role, permission or account type was invented for the identity family.
- Document not installed in this build → `503 {"code": "IDENTITY_SHELL_MISSING"}`. An `/identity` address is
  never answered with the Engineering or Enterprise shell, so a preview cannot show the wrong environment.

The identity document is deliberately not a static file: `scripts/prepare-vercel-runtime.mjs` lists
`identity.html` in the runtime webroot and copies the `identity/` family recursively, while the served stack
resolves it through the gate. A static path must not be able to bypass the session check.

## 4. Context carried between environments

The Personal Workbench builds the identity cards from `apps/web/src/identity-environments.ts`, and each href
carries the selected project: `/identity/{workbench,enterprise,scenario,reports,ai}?project=<id>`. The
document restores project, locale and theme from the product's own storage keys
(`cubi:workspace-project`, `cubi:workspace-locale`, `cubi:workspace-theme`) and keeps the prototype's namespaced
key (`cubi-design-proto:v1`) separate from them. Inside the document the environment is addressed by hash
(`#/workbench`), and `apps/web/identity/bridge.js` publishes the resolved context so the document can state
which project and which data set it is showing.

The exit back to the real product is explicit: the identity document's Engineering entry is
`href=/app?view=live&project=<id>` with `data-cubi-exit="engineering"` and a title that says it opens the live
workspace; its return entry is `/workbench/`.

## 5. Honesty rules the connection enforces

1. **Three-state availability.** `granted | denied | unknown` for the Enterprise probe and
   `installed | absent | unknown` for the document probe. A 2xx is a grant, a definitive 403 is a denial, and
   a transport failure or 5xx is *unknown* — never a silent removal of an entitlement, and never an absence
   claimed on an unreadable answer.
2. **No synthetic behaviour for controls with no backend.** Availability comes from server answers only
   (`resolveIdentityEnvironments`). Where a capability is not mounted, the card states the reason
   (`not_installed`, `no_server_grant`, `server_unknown`) instead of animating a demo.
3. **Sample data is labelled as sample data.** Every identity card states that the environment shows the
   identity sample set, and the document title carries "Interactive Prototype (synthetic data)". The witness
   asserts this per card rather than trusting the copy.
4. **Engineering is not offered as an identity environment.** The family is exactly
   `workbench, enterprise, scenario, reports, assistant`. The Engineering identity environment stays unbuilt
   by the owner's scope decision, and `src/identity-environments.test.ts` pins "the identity family offers the
   five designed environments, never Engineering".

## 6. Style and bundle scoping

The identity appearance cannot leak into Engineering, and the mechanism is structural rather than a rule to
remember:

- `npm run build` bundles five entries — `src/main.ts`, `src/landing-entry.ts`,
  `src/global-assistant-launcher.ts`, `src/enterprise-entry.ts`, `src/ai-workbench-entry.ts`. There is no
  identity entry point; the identity document loads plain JS from `identity/assets/js/`.
- `tokens.css`, `app.css` and `engineering.css` under `identity/assets/css/` are linked only from
  `apps/web/identity.html` (lines 15-17). A grep of the landed tree finds `/identity/assets` referenced by
  `identity.html`, `identity-bridge.test.mjs` and two Python test files.
- The identity stylesheets are class- and document-scoped, counted on the landed tree: `tokens.css` carries
  all 16 `:root` blocks of the family (its `--cubi-*` custom properties), `app.css` has exactly one — a
  `:root[data-focus-ring="always"]` focus rule — and frames the app under `.cubi-app`, and `engineering.css`
  has none at all, using only its own `.eng-*` and `.cmdbar*` class selectors. Those `:root` rules live in the
  identity document, which the product document never loads. The file named `engineering.css` belongs to the
  identity family's Engineering-*looking* screen; it is not the product's `apps/web/styles.css` and nothing
  imports it from there.
- `identity/tokens/cubi.design-tokens.json` ships as the family's token record; no application code reads it.
  The only reference to it on `main` is `tests/test_identity_environment_routing.py`, which proves it travels
  with the document.
- The shared logo is the canonical artwork only: `identity/assets/brand/cubi-platform-logo-primary.svg` is the
  official CUBI mark, copied, not a new or alternative logo.

## 7. How the separation is tested

`tests/test_preview_runtime.py::test_identity_documents_are_gated_and_their_design_files_stay_static` and
`tests/test_identity_environment_routing.py` cover the served gate, the static passthrough, the redirect
shapes and the 503. Their fixtures carry the *real* document markers: the identity document shares the `#app`
root id with Engineering and differs by its own bundle, so the assertion
`b"/dist/main.bundle.js" not in body` ("an /identity address never serves Engineering") measures which
document actually answered. An earlier draft of that fixture declared an invented `id="identity-root"`, which
made the assertion vacuous; commit `befdebdb9` corrected it.

The served browser witness keeps the two censuses apart: the product environment census reads
`.cp-wb-environments`, the identity census reads `.cp-wb-identity-envs`, and it asserts that every identity
href starts with `/identity/`, that none of them matches `/^\/app(\?|\/|$)/`, and that each card states its
sample set or its blocked reason.

## 8. What is open after this unit

- **Deploy.** Not performed and not authorized. The root `vercel.json` rewrites are landed configuration only.
- **Identity Engineering environment.** Out of scope by instruction; it is the one environment in the family
  that has no document yet, and the cards say so rather than guessing.
- **Real-data binding for the identity documents.** The environments are connected to session, role and
  project context; their *content* is still the identity sample set. Binding screens such as Reports or
  Scenario to live endpoints is a design decision plus a unit of its own, not part of this connection step.
- **Visual sign-off on captured pixels.** Screenshots were not obtainable on the development host
  (`HOST_CALL_FAILED` from the in-app browser), so the walk in `measured-facts.txt` §10 is a DOM observation.
  The local full-stack witness also aborted on that host (`Runtime.evaluate: timeout after 30000ms`) and was
  not root-caused; CI's green run on the same tree is the authority here.
- **The register/matrix rows** for this unit are not written into
  `docs/qa/tools/v26-help-parity-audit/*` or the Help decision matrix, which other active lines own.
