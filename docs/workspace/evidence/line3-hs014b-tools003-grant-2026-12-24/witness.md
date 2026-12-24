# HS-014b - the Tools walk's Chapter-14 precondition, measured before it was written

Line 3 / Help-and-coverage audit. Unit HS-014b moves matrix row 113's entitlement precondition inside
`apps/web/e2e/external-applications-v26.mjs`, so the walk boots, grants, and judges itself instead of depending on an
archived driver nobody runs. No product behaviour changes; the register row for `external-applications-v26` keeps its
11 scenarios and gains a run that was produced by the file it certifies.

Parent head `7e0af0d99` (#2784, HS-015) on main `8f4cd94db` (#2779, HS-014).

## 1. Why this unit exists

CI's line-5 leg lost row 113 on run 51328485595: scenario 02 answered
`403 EXTERNAL_APPLICATION_PRIVILEGE_DENIED`, because the persona the harness signs in as has no Chapter-14 box. The
harness's own header said the driver opened that box through `SecurityProfileStore.assign_profile`; the file contained
no such call. The call lived in
`docs/workspace/evidence/line3-tools003-external-applications-2026-12-15/tools003-served-witness.py`, a driver the
witness job never runs. So the row was certified by a precondition that only existed on the machine that first
certified it - and a green leg would not have said so either way.

## 2. What was measured, before any of it was written

Seven probes (`D:/Temp/line3-hs014b/probe-grant*.mjs`, scratch) against a managed preview booted from this park at
`8f4cd94db`. Each line below is a status code from the served surface, not an inference:

| probe | call | answer |
| --- | --- | --- |
| v1 | `POST /api/projects/preview-rps-01/external-applications` as the booted persona | `403 EXTERNAL_APPLICATION_PRIVILEGE_DENIED` - CI's red, reproduced locally |
| v1 | `PATCH /administration/users/preview-admin/profiles` with `sp-global-admin-superuser` | `404 USER_NOT_FOUND` |
| v2 | `POST /administration/security-profiles`, scope `global`, holding a `project.*` box | `400 PRIVILEGE_NOT_IN_CATALOGUE` - the global list holds global boxes only |
| v3 | `GET /administration/users` on a fresh boot | `200` with `users: []`, `current_user_id: "preview-admin"`, `can_edit_users: true` - the persona has no directory row |
| v4 | `POST /administration/users` (`login_name: preview-admin`) | `200`, but the row is minted as `usr-9d5298f6b3a43867`; the session id stays `preview-admin`, and the Ch.14 write is still 403 after re-login |
| v5 | store `assign_profile` of a narrow global profile to `preview-admin` | `POST` global entry -> **200**; `POST /project` entry -> `403 EXTERNAL_APPLICATION_PRIVILEGE_DENIED` |
| v6 | store assignment of the project profile at `project_id=""` only | `POST /project` -> `403 PRIVILEGE_DENIED`; `GET /security/effective` reports `project_profile_id: null` |
| v6 | store assignment at `project_id="preview-rps-01"` instead | `POST /project` -> **200** |
| v7 | served `PATCH` on a directory account (`usr-88487e883055eb77`) | global -> `200`; project keyed to the project -> `200`; project with an empty `project_id` -> **`409 PROFILE_SCOPE_MISMATCH`** |
| v7 | store rows: global@`""` + project@`preview-rps-01` + project@`""` | global `200`, project `200`; after `unassign_profile` of all three, both verbs are `403` again |

The two gates that disagree, read from the tree:

- `privilege_gates.py:626` with `:789` scores the write against the request's own project, so it wants the project
  profile keyed to `preview-rps-01`.
- `external_application_api.py:415` reaches `security_write_allowed` through `preview/runtime.py:3337`, which builds a
  `TargetUser` from the actor alone (`administration_api.py:1439`) and calls `can()` without a project id
  (`security_profiles.py:1717`), so it wants the same profile with an empty `project_id`.

Neither row alone satisfies both, and the served Admin > Users window cannot write the second one. That is the whole
reason an out-of-band store call is in this harness at all.

## 3. The rule the harness now follows

`grantChapter14(page)` runs between scenario 01, which measures the refusal, and scenario 02, which needs the box:

1. Read `GET /administration/security/effective` over HTTP. The persona id comes from the service, so nothing in the
   harness hardcodes `preview-admin` as a key. Before the grant the Ch.14 box must be absent, which is the same fact
   scenario 01's 403 states.
2. Create two **narrow** profiles through the served Admin > Security Profiles surface, one box each, both
   `is_builtin: false`. The archived driver assigned the built-in `sp-global-admin-superuser` instead; that profile is
   guarded by `_assert_profile_assignable` for a reason (Help pp. 60/61/76/78, G57530-02 p. 488, decision D-48), and a
   witness has no business reaching past it. Two single-box profiles grant exactly what Chapter 14 describes.
3. Prove the served assignment route, in the same run, on a directory account it can address: create
   `tools003.e2e.dir`, then assert global `200`, per-project `200`, and the EPS-level row `409 PROFILE_SCOPE_MISMATCH`.
   This is what stops the store call from hiding a broken window. It runs before the grant because assigning any
   profile to the persona removes the coarse administrator bridge - measured: `POST /administration/users` answers 403
   afterwards.
4. Write the three rows through `SecurityProfileStore.assign_profile`, the product's own method, with the tenant from
   `construction_pm.preview.storage.PREVIEW_TENANT_ID`. No SQL is written here; a schema change moves the precondition
   with the product rather than leaving it granted on stale statements.
5. Re-read `security/effective` and assert both boxes are now in the persona's effective set, before any scenario
   depends on it.

Against an attached preview (`CUBI_PREVIEW_URL`) the harness refuses with `HS014B_ENTITLEMENT_UNAVAILABLE` instead of
skipping the grant: an attached server has no database path this process owns, and a walk that silently started
ungranted would be a walk whose 403s mean nothing.

## 4. Run proof

- Local managed boot of this park (`CI=true`, so the dated committed evidence under §2's archived directory stays
  untouched), on the file as it lands: **11 scenarios passed, 0 failed**, exit 0, twice in a row.
  `report.entitlement` carries the persona the service named
  (`preview-admin`), the two profiles the served surface minted (`sp-8d51588af7d9`, `sp-3d6894175607`), the
  directory-account proof (`200` / `200` / `409 PROFILE_SCOPE_MISMATCH`), the three `assigned …` store lines, and the
  effective-set counts before (`0` / `0`) and after (`1` / `1`) the grant.
- `py -3 -m pytest tests/test_e2e_harness_register_census.py -q` → **35 passed**, four of them `hs014*`. The mutation
  test gives each of six claims its own mutant and requires exactly the named entries to flip; dropping either project
  row is the mistake that cost row 113 its green leg, and it is two of the six.
- Scenario 09 failed on two of the first four completed boots of this harness with the code unchanged - runs 3 and 4
  answered `menu rows after delete []` while the served `/menu` still answered the two surviving rows. Runs 2, 5 and 6
  of the same walk passed 11/11. That is the shell, not the delete: see F-SHELL-LATE-READ below. The harness now reads
  `/menu` before it clicks - the order scenario 03 has always used, and the reason scenario 03 never flaked - re-opens
  the popup in the same document, and reloads once before it declares the row set wrong. A walk that paints nothing
  says nothing either way, so the failure text carries the popup rows, every popup row, and the served rows together.

## 5. What stays open, by name

- **F-CH14-SCOPE** - `preview/runtime.py:3337` composes `privilege_granted` without the request's project id, so the
  project-scoped Chapter-14 box can only be satisfied by a profile row with an empty `project_id`, while the route gate
  that runs before it demands the named one. Closes by passing `context.project_id` into `security_write_allowed` and
  `can()`, plus a test that a per-project assignment alone opens the project write. Until then the harness writes both
  rows and this file records the reading. Not a witness fix; a product one, in another line's file.
- **F-PERSONA-DIRECTORY** - the preview role picker signs in as identities that have no directory row (`users: []`,
  `current_user_id: preview-admin`), while Admin > Users mints `usr-…` ids that the preview cannot sign in as
  (`/preview/private-login` yields only `DEMO_USERS_BY_ROLE["admin"]` or `PRIVATE_OWNER_USER`). Every Admin-window
  witness therefore needs an out-of-band entitlement step. Closes by giving the preview a persona-with-directory-row
  seed, or a demo password login for created accounts. Deliberately not touched here: changing the preview seed is a
  product change that other lines' witnesses read from.
- **F-SHELL-LATE-READ** - the Tools rows reach the popup through a fire-and-forget read: `main.ts:9037` calls
  `void loadActiveExternalApplications(...)` at boot, `:8553` later writes them into a module variable, and
  `workspace-desktop-shell.ts:1305` reads that variable when the menu is clicked. Nothing in the DOM says the read has
  landed, and the cache key (`:8537`, project plus open tabs) does not change when a Chapter-14 write adds or deletes a
  row, so a popup opened soon after a document load can paint no application rows at all. Measured on 2026-12-24:
  scenario 09 failed on two of four boots of this harness with the served `/menu` still answering both surviving rows.
  `main.ts:662` also stores the refusal code (`activeExternalApplicationsError`, set at `:8559`) that no render path
  reads, which is why an empty popup cannot be told apart from a refused one from the page. Closes in `main.ts` - a
  completion signal for the read, and a key that the write paths invalidate - not here; every window witness that
  counts menu rows inherits this, and the harness only makes its own failure readable.
