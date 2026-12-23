# Identity environments connection — witnessed on the served preview, in CI

The owner's connection directive for the visual-identity line was not a design brief. The environments were
already designed and built; this unit had to attach them to CUBI's executable structure, under terms the
owner stated verbatim:

> سرویس، دیتابیس یا سیستم موازی ساخته نشود
> برای کنترل‌های فاقد Backend یا قابلیت واقعی، عملکرد ساختگی ایجاد نکن
> هیچ فایل یا محیط قبلی را حذف نکن

and, in the same directive: new Router paths added without replacing the current ones, existing
authentication/roles/permissions and real backend APIs consumed, selected-project state and context
preserved between environments, every new environment's styles and layout fully scoped so that Engineering's
appearance, layout, navigation, components and logic do not change, and no interference with the other
active lines' files.

Scope agreed with the owner: every ready identity environment **except** Engineering Workspace. No service,
no database, no parallel system, no deletion of any earlier file or environment, and no deploy.

The witness that measures this is the served full-stack browser run
`apps/web/e2e/preview-e2e.mjs` under `npm run test:e2e:preview`, executed by the `web` leg of
"ConstructionPM Web CI". It boots a real preview runtime (Python server + built client + temporary SQLite)
and signs in as a real demo persona, so the claims below are about an answered HTTP request, not about a
file on disk. `witness-green-51294971346.json` is that run's report, byte for byte.

## Runs

| run | head | result |
|---|---|---|
| 51253837964 | `fa26a4334` (first head) | RED — `E2E FAILED: ASSERTION_FAILED: the workbench must offer both environments plus an honest unverified Admin card: [... "identity-workbench" ...]` |
| 51253837987 | `fa26a4334` | RED — `tests/test_vercel_entrypoints.py::test_the_two_project_configurations_diverge_only_in_their_build_fields` |
| 51294971346 | `a8378f782` (gated head) | GREEN — `CUBI full-stack preview E2E passed (136 recorded checks).`, `status: passed`, `exceptions: 0`, `started 2026-12-23T09:13:55.203Z`, `finished 09:15:14.012Z` |
| 51294971420 | `a8378f782` | GREEN — `test (3.11)`, `test (3.12)`, `test (3.13)` |
| 51294971286 | `a8378f782` | GREEN — four `typecheck (apps/…)` legs |

Landed as squash commit `beab045fd2c8e71c246e4f70b086a07990812239` on main, parent
`4ad3dc99a7c42fb4ac2309bff7ab563e7eb01ea1`, tree `f9d484916f8931126144c55f292765615baf1d2f` — the same tree
object the gated head carries and the same one `git merge-tree` predicted before the merge commit existed.

## What the green run proves, and which record proves it

1. **The environments are reachable as their own documents.** `/identity/…` answers from the same runtime,
   and the pre-existing separation check still passes:
   `{"name":"environments are separate documents with independent session gates",
   "enterprise_redirect":308,"enterprise_home":200,"enterprise_bundle":"enterprise-entry",
   "enterprise_gate":302,"workbench_gate":302}`.
2. **The Workbench offers them without displacing anything.** The record named *"Personal Workbench offers
   both environments, keeps the unverified Admin card honest and starts no workspace itself"* now carries
   `cards: 3` (`engineering`, `enterprise`, `admin`) with their original hrefs **plus**
   `identity_environments: [workbench, enterprise, scenario, reports, assistant]` and
   `identity_hrefs: ["/identity/workbench?project=CUBI-REF-003", …]`. The five identity routes reach the
   same documents; each carries the project the session actually selected.
3. **No invented capability.** The identity cards state that their content is the identity sample set, and
   the census asserts exactly that per card (sample-set note or a blocked reason). Where a real backend is
   missing the card says so instead of rendering a demo: unit test
   *"an undeployed identity document is stated, not hidden"* and the Workbench's own honest Admin card
   (`admin_open: false`, `admin_retry: true`) hold the same rule.
4. **Engineering is not part of the family, and does not absorb it.** The identity family offers five
   environments and *"never Engineering"* (`src/identity-environments.test.ts`, run 339 in the CI log), and
   the containment census on the landed tree finds `/identity/assets` referenced by four files only —
   `identity.html`, its bridge test, and two Python test files. `apps/web/styles.css`,
   `apps/web/public/styles.css`, `apps/web/app.html` and `apps/web/src/main.ts` are byte-identical to
   pre-merge main.
5. **Auth and roles were reused, not re-implemented.** `/identity/enterprise` answers from the unified
   Engineering role model (`ENGINEERING_READ_ROLES`), an anonymous session is redirected to the existing
   `/login?next=…` rather than given a second sign-in form, and an authenticated session without the grant
   is sent to `/workbench/` with 303. The probe vocabulary stays `granted | denied | unknown`: an unreadable
   session is never reported as a denial.

## What this bundle does not claim

- It is not a visual sign-off. No screenshot of `/identity/` was obtainable from this host's in-app browser
  (`HOST_CALL_FAILED`), so the DOM observations in `measured-facts.txt` section 10 stand on the document,
  not on captured pixels.
- The local full-stack witness attempt on `c14752b13` aborted on the host
  (`E2E FAILED: Runtime.evaluate: timeout after 30000ms`, 25 checks recorded ok, `exceptions: []`). It was
  not root-caused. CI is the authority for the served walk, and CI ran green on both this head and the
  previous one.
- Nothing was deployed. The root `vercel.json` rewrites are landed configuration, not a release: the owner
  withheld deploy twice ("deploy فعلاً نه؛ فقط merge").
- The Engineering Workspace environment inside the identity family stays unbuilt by instruction. This unit
  connected the ready environments; it did not design the missing one.
- Two `console_errors` and seven `api_failures` sit in the green artifact. They are deliberate: the layout
  tests force `IMMUTABLE_LAYOUT_REVISION` and `REVISION_CONFLICT`, and the 503s are the honest
  `AI_ASSISTANT_NOT_CONFIGURED` / `GLOBAL_ADMINISTRATION_NOT_MOUNTED` answers the product gives when a
  capability is not mounted. They are recorded rather than suppressed.

## Repair history worth keeping

The first head failed two gates that were right to fail.

`test_vercel_entrypoints.py` compares the two Vercel configurations and permits them to diverge only in
build fields; the branch had added identity rewrites to `apps/web/vercel.json` alone. `c14752b13` restored
parity by adding the same rewrites plus `no-store` headers to the root `vercel.json`.

The Workbench census asserted an exact environment list, and the identity cards arrived inside the
selector it read. The fix was not to widen the assertion: the census was scoped to
`.cp-wb-environments` and a second census added over `.cp-wb-identity-envs`, which is what now proves
point 2 above — including that no identity href matches `/^\/app(\?|\/|$)/`.

`befdebdb9` is an honesty fix found in this unit's own tests: the synthetic identity fixture declared
`id="identity-root"`, a marker the real document never had, so the assertion that an `/identity` address
never serves Engineering was measuring a fiction. The fixture now carries the real markers — the identity
document shares the `#app` root id with Engineering and differs by its own bundle — and the assertions
check for the bundle and for `class="cubi-app"`, which is what makes the separation claim mean something.

## Files

| file | what it is |
|---|---|
| `witness-green-51294971346.json` | the CI witness report, byte-for-byte from the run artifact (136 checks) |
| `measured-facts.txt` | every command and output behind the claims above, including the red pair and the local limits |
| `blob-carry.txt` | the 16 read-set blobs, identical on gated head and landed main |
| `digests.txt` | sha256 of each file here |
