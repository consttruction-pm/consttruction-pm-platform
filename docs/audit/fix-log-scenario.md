# Scenario service (Reflections) fix log (Engineering line, 2026-12-08)

Owner: the "Scenario service — Reflections, Preview Changes to Project, merge with CAS"
line (Line 2). Work happens on one branch per unit cut from the current `origin/main`
(`feat/line2-scenario-2026-12-07`, `fix/windows-host-test-parity-2026-12-08`, ...), one
PR per unit, `origin/main` merged into the branch before each squash-merge.

This file is the line's own log. The shared audit ledgers under `docs/qa/` and the other
lines' logs (`docs/audit/fix-log-commandbar.md`, `docs/audit/fix-log-structure.md`) are
**read-only** here. The line's decision authority is
`docs/architecture/SCENARIO_SERVICE_DECISION_REGISTER.md` (DEC-001..DEC-012 as of this
writing); every row below carries the DEC reference instead of restating it.

## Boundary

In scope: the Reflection lifecycle over the authenticated session (Create / List / Read),
the *Preview Changes to Project* dialog and its grid, the apply path (Merge Changes) with
revision CAS, the Prior-to-merging baseline copy, the merge journal, and the client
parsers that refuse a malformed server answer (`apps/web/src/scenario-api.ts`,
`apps/web/src/scenario-merge-dialog.ts`, `src/construction_pm/scenario_*.py`,
`src/construction_pm/http/scenario_routes.py`).

Out of scope: the command bar / toolbar / menu surfaces
(`docs/audit/fix-log-commandbar.md`), the WBS/Details/Gantt structure surfaces
(`docs/audit/fix-log-structure.md`), and per the owner's standing rules: production, the
real database, secrets, and any `.xer` transport (DEC-003 refuses the backup box, DEC-004
refuses delete/replace with an honest reason).

## Acceptance gate (owner directive, 2026-12-08, final wording)

GitHub Actions is **not** waited for. The order for every unit is fixed: finish the unit
→ run the same gates `ci.yml` and `client-typecheck.yml` run, locally, and record their
real output → exercise the unit in a real browser over the managed Preview runtime
(evidence JSON + screenshots under `docs/workspace/evidence/`) → merge to `main` on local
green → record the SHA here. A row without browser witness is not green; a defect the
probe finds is fixed with a pinning unit test in the same merge, not softened. Named
deltas that cannot run on this host: the Python 3.12/3.13 matrix and the `postgres:16`
service (`P6_TEST_POSTGRES_DSN` is unset locally, so those tests skip); no lint job exists
in `ci.yml`.

## Status

| unit | merged at | local gate | browser witness |
| --- | --- | --- | --- |
| SC-01 Reflections over HTTP + DEC-010..012 | inside `13a1626ef` (PR #2289) | backend scenario family green; full-suite baseline green | walked through as SC-02's probe (same journeys, same tree) |
| SC-02 register journey mount (menu, dialog, apply) | `13a1626ef73fdce7d9b9f241ad17914d41cdc15b` (PR #2289) | apps/web 1730+16 passed / 0 failed + `tsc --noEmit` clean; client-sync 122/122, desktop 23/23, mobile 37/37, typechecks clean | **ALL SCENARIOS PASSED** — `apps/web/e2e/projects-scenario-e2e.mjs`, contract `cubi-scenario-register-mount.v1`, evidence `docs/workspace/evidence/scenario-register-mount-2026-12-08/`, zero exceptions/consoleErrors |
| SC-03 apply-answer parser fix (`would_create` is preview-only) | inside `13a1626ef` (PR #2289, commit `8dbba9ca1`) | scenario-api 7/7 incl. the pinning test; full web gate re-run green | found **by** the probe at S5 and closed **in** the probe: S5 now asserts the dialog applies and the source carries the merged duration |
| SC-04 host-portable v26/vercel test gates | `08147144ca9a58712989d27c9afbddc87d7a59d1` (PR #2293, commit `4561aec50`) | related files 22 passed / 1 warning / 0 failed (55s); full suite **6483 passed, 349 skipped, 0 failed, exit 0** (53:58, Python 3.11) | n/a — test-gate unit; the warning it emits is the recorded limitation |

## Open rows in this boundary

| id | what blocks it | disposition |
| --- | --- | --- |
| SC-05 shared-reference refusal | the preview runtime never seeds `cubi_reference_project` (no INSERT exists), so no shared row is browser-witnessable; probe S7 records this honestly as skipped | covered by the unit test (`workspace-view.test.ts`, /read-only/ reason); stays open for a witness until a shared fixture is staged by the owner |
| SC-06 deployed-Preview walkthrough | the sign-in wall on the official Preview deployment (same finding the structure line logged); the managed local runtime is what this line exercises | queued — needs an owner-carried session; the probe script runs unchanged against `CUBI_PREVIEW_URL` |

## Unit log

### SC-01/SC-02 — the register rows had no scenario commands

Help G57535-02 p.19-24: a normal project row right-clicks into **Create Reflection**, a
what-if row into **Preview Changes to Project**; shared reference rows refuse with a
read-only reason (DEC-003/DEC-004). `workspace-view.ts` gained the `project-row` context
kind and `projectRowMenuItems`; `main.ts` owns the `ScenarioClient` and mounts the dialog;
`ProjectBootstrap.refreshProjects()` re-reads the session register so the new What-If row
appears without navigation. The journey is walked for real: the probe creates the
reflection from the menu, makes an honest difference through the live
`PATCH /api/projects/…/p6/activities/…` route (a freshly copied reflection is identical to
its source, and the server refuses that with `SCENARIO_NOTHING_TO_MERGE` 409 — the probe
initially proved that by hitting it), opens the dialog over the server grid, and merges.

### SC-03 — the apply answer was refused by its own client

Probe S5 captured the notice `INVALID_SCENARIO_RESPONSE` on a successful server apply:
`parseMergeResponse` required `baseline.would_create`, but
`scenario_merge._capture_baseline` emits that field only in the preview's prediction
(`_preview_baseline`) and omits it from the apply answer. Absent now parses as
"nothing would be created"; the apply is verified end-to-end (source activity duration
becomes the reflection's `8`, merge history records an `applied` entry).

### SC-04 — three Windows-host gates that could never go green on this machine

- **v26 recorded hashes**: hashed working-copy bytes, which `core.autocrlf=true` checks out
  with CRLF; the recorded hashes are the LF git blobs. Now hashed over
  `normalize_line_endings` — the generator's own fold, verified equal for all six slugs,
  a no-op on POSIX.
- **pages.txt reproduction**: classified any xpdf 4.06 as the reference build, but the
  mingw64 build reflows `engineering-v26` (2,706,758 extracted vs 2,904,274 blob bytes,
  first difference at byte 26: title-page spacing). The byte gate now belongs to the POSIX
  build class that produced the corpus; every digest is still compared everywhere and the
  difference is warned, not hidden.
- **deployment database path**: asserted `/tmp/...` through `str()`, which renders
  `\tmp\...` under Windows. Now asserted through `as_posix()`; the inequality and the
  explicit-override asserts are untouched.

**Environment or code? (owner asked for the separation, with witnesses)**

| gate | cause | witness | what was changed |
| --- | --- | --- | --- |
| v26 recorded hashes | **environment** — this checkout is `core.autocrlf=true`, so the working copy is CRLF while the recorded hashes are the LF blobs | `git cat-file -p :docs/reference/help/<slug>/pages.txt \| sha256sum` equals the recorded hash for all six slugs, while `sha256sum` of the checked-out file does not; folding the checked-out bytes with `normalize_line_endings` reproduces the recorded hash for all six | the test hashes the generator's own fold instead of raw checkout bytes; nothing was skipped and no assert was loosened |
| `engineering-v26` reproduction | **environment** — the installed extractor is the mingw64 xpdf 4.06 build, not the POSIX build that produced the corpus | fresh extraction is 2,706,758 bytes vs the recorded 2,904,274, first difference at byte 26 (title-page spacing); the same mismatch is already documented in PR #2245. Not a path problem: the inputs are pathlib-built and read identically | the byte-equality gate is limited to the reference extractor class (xpdf 4.06 on a non-Windows host); every digest is still computed and compared on every host, and the difference is reported as a warning naming vendor, version and platform |
| Vercel preview `/tmp` path | **test-side expectation**, production code correct | `_deployment_database` returns `Path("/tmp/cubi-preview-<token>.sqlite3")`, which is right for the Linux Vercel runtime; only `str(WindowsPath(...))` rendered `\tmp\...` | the assertion reads the path through `as_posix()`; the per-deployment uniqueness and explicit-override assertions are unchanged |

### SC-04 re-verification on the advanced main (2026-12-09)

`main` moved 30 commits past the merge chain (`13a1626ef` → `08147144c` → `6438ebce1` →
`298fd1a0e`, other lines: #2300 runtime compose, #2302/#2303 admin and access guards,
#2305 CB-16, #2306 provider-free orchestrator, #2307 account types). None of them touched
this line's files (`git log 6438ebce1..origin/main -- apps/web/src/scenario-api.ts
apps/web/src/scenario-merge-dialog.ts apps/web/e2e/projects-scenario-e2e.mjs` is empty).
The gate was re-run on a detached checkout of `298fd1a0e` to prove the merged host-portability
fix survives the move:

| gate | command | result |
| --- | --- | --- |
| the two fixed files | `py -3 -m pytest tests/test_v26_reference_reproduction.py tests/test_vercel_preview_runtime.py -q` | **22 passed, 1 warning, 0 failed** (42.5s) — the warning is the recorded mingw64 limitation |
| this line's backend family | `py -3 -m pytest tests/test_scenario_http_routes.py tests/test_scenario_merge.py tests/test_scenario_service.py tests/test_scenario_diff.py -q` | **114 passed, 0 failed** (41.3s) |
| apps/web surface | `npm run typecheck` then `npm test` | `tsc --noEmit` clean; **1823 passed / 0 failed** (`src/*.test.ts`, incl. the SC-03 pinning test) and **16 passed / 0 failed** (`preview-server.test.mjs`) |
