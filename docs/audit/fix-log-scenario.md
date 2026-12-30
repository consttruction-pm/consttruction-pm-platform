# Scenario service (Reflections) fix log (Engineering line, 2026-12-08)

Owner: the "Scenario service — Reflections, Preview Changes to Project, merge with CAS"
line (Line 2). Work happens on one branch per unit cut from the current `origin/main`
(`feat/line2-scenario-2026-12-07`, `fix/windows-host-test-parity-2026-12-08`, ...), one
PR per unit, `origin/main` merged into the branch before each squash-merge.

This file is the line's own log. The shared audit ledgers under `docs/qa/` and the other
lines' logs (`docs/audit/fix-log-commandbar.md`, `docs/audit/fix-log-structure.md`) are
**read-only** here. The line's decision authority is
`docs/architecture/SCENARIO_SERVICE_DECISION_REGISTER.md` (DEC-001..DEC-013 as of this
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
| SC-05 shared-reference refusal + its browser fixture (DEC-013) | merged head named below | scenario family **120 passed / 0 failed**; apps/web **1849+16 passed / 0 failed**, `tsc --noEmit` clean; client-sync 122/122, desktop 23/23, mobile 37/37; full suite recorded in the SC-05 sections | **ALL SCENARIOS PASSED** — probe contract `cubi-scenario-register-mount.v2`, re-run on the merged tree at `ca1204c21` (originally `bca217f33`), S7 witnesses the badged row, the disabled item with its reason and the service's 403 in one browser run; 0 exceptions / 0 console errors |
| SC-07 the dialog's controls witnessed in the page; DEC-011's mounting half closed | merged head named below | apps/web `tsc --noEmit` clean, **1849 + 16 passed / 0 failed**; the two colocated scenario client files **18 passed / 0 failed**; backend invariant set **156 passed / 0 failed**; full backend suite **6845 passed, 359 skipped, 0 failed, exit 0** (1:09:16); client-sync 122/122, desktop 23/23, mobile 37/37 — all on the merged tree `ae59d8bc9`/`c995bf15e` | **ALL SCENARIOS PASSED** — contract `cubi-scenario-register-mount.v3` re-run at `gitHead ae59d8bc9` after main was merged in: new **S4b** drives Select/Clear All, the per-activity mark, the group-by switch and the Display pair inside the real dialog; 9 pass records, 0 exceptions / 0 console errors |
| SC-08 the Prior-to-merging baseline copy witnessed in the page (contract v4) | merged head named below | the v4 journey is e2e-only: no file under `src/` or `apps/web/src/` changes; the gate rows are filled on this branch's own head | **ALL SCENARIOS PASSED** — 10 pass records; **S8** stages one cost row through the product's own `SQLiteP6ResourceAssignmentRepository` (`e2e/stage-cost-currency.py`), ticks the box in the real dialog, applies, and `GET /api/projects/preview-rps-01/p6/baselines` then lists `Riverside Pump Station Upgrade - B1` (`B1`, `USER_SELECTED`, notes citing the guarded reflection and p.22) |
| SC-09 a second-merge refusal reads as a sentence in the page (contract v5) | merged head named below | apps/web `tsc --noEmit` clean (real exit 0), **1851 + 16 passed / 0 failed**; the two colocated client files **20 passed / 0 failed**; backend rows filled on `648f62059`: this line's 10-file set **240 passed / 0 failed, exit 0** in 470.10s, and the full suite **6857 passed, 359 skipped, 0 failed, exit 0** in 4724.08s (1:18:44) | new **S9** clicks *Preview Changes to Project* on the reflection S8 already merged: no dialog opens, the register's notice carries `SCENARIO_ALREADY_MERGED` **and** its sentence, and the source duration, merge journal and baseline list are identical before and after, so “Nothing was written” is measured. First v5 pass **11 records / 0 fail** on the stacked tree `c995bf15e` (06:10:11Z); **the committed bundle is the re-run on the merged tree `8a55579eb`** (build exit 0, probe exit 0, `gitHead 8a55579eb`), where S9's notice carries the `Preview Changes failed:` lead-in and both the 409 and S7's 403 are tagged `expected` |
| SC-10 Help's four statuses reach the preview grid and its Merge column (contract v6) | head named below | _filled on the merged head_ | _filled on the merged head_ |

## Open rows in this boundary

| id | what blocks it | disposition |
| --- | --- | --- |
| SC-06 deployed-Preview walkthrough | the sign-in wall on the official Preview deployment (same finding the structure line logged); the managed local runtime is what this line exercises | queued — needs an owner-carried session; the probe script runs unchanged against `CUBI_PREVIEW_URL` |

Two rows that sat here — the SC-31/SC-32 page witness and the scenario suite beyond the touched files — were
closed by SC-34 on 2026-12-18; the numbers are in that unit’s entry at the end of this file.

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

### SC-05 — the shared reference row now has a browser surface, and the service agrees with the menu (2026-12-09)

**The recorded root cause was wrong, and it is corrected here.** The open row said
`cubi_reference_project` is never populated ("no INSERT exists"). It is populated: the
INSERT is built as an f-string over `REGISTRY_TABLE` in
`importing/reference_journal.py:203` (`register_reference`), which a literal
`INSERT[^;]*cubi_reference_project` grep cannot see, and `preview/runtime.py` calls
`ensure_reference_projects(...)` at seed (line 1429) and at open (line 1823). The real
cause is the identity pin: both read models answer "shared" only for `CUBI-DAM-001`
(`preview/storage.py:806,825,864,874` and `postgres_project_lifecycle.py:230,272`), while
the preview seeds the frozen bundle's `CUBI-REF-001..003` — registered, but excluded by
the pin, so they land in the *personal* list and classify as ordinary reflectable rows.
No browser could ever show a Shared row, which is why probe S7 honestly recorded a skip.

**What the service actually answered before this change** (live in-process HTTP against
a managed runtime, staged through the product's own paths, membership rows deleted):

| session | `POST /api/projects/CUBI-DAM-001/scenario/reflections` |
| --- | --- |
| planner | 400 `authorization denied for permission=project.admin` — a role denial for a capability question |
| project administrator | **201** — a reflection of the shared build was really created |

So the register's "read-only" badge and disabled menu item were a UI promise the service
did not keep (D-44/CUBI-ARCH-ROLE-001 says the answer should name the capability gap, and
DEC-010 says a surface may never be more permissive than the service).

**The change.** `ScenarioService.create_reflection` consults the same read model
(`list_shared_reference_projects`) through `_refuse_shared_reference_source`, before any
write, and raises `SCENARIO_SHARED_REFERENCE_READ_ONLY`, mapped to **403** in
`http/scenario_routes.py`, with `detail.source_project_id`. `global_admin` and the
platform owner are exempt (Invariant 1). `apps/web/src/main.ts` renders the menu's own
sentence for a caller that reaches the service directly. `scenario_merge.py` needed no
second gate: it resolves the write target from the stored link
(`record.source_project_id`, line 350), never from a caller-supplied target. Decided in
**DEC-013** of `docs/architecture/SCENARIO_SERVICE_DECISION_REGISTER.md`.

The sentence exists twice on purpose (`workspace-view.ts:2464-2465` for the menu reason,
`main.ts:2212-2213` for the notice) rather than as a new cross-module export, because
`apps/web/src/workspace-view.ts` is shared with the other lines; S7 asserts the exact
English string, so a drift between the two would fail the probe instead of passing
silently. Both Persian copies are byte-identical.

**The fixture (probe-owned, no Preview-line file touched).**
`apps/web/e2e/stage-shared-reference.py` writes the build into the temporary database of
the managed runtime the probe itself started, through `PreviewStore.insert_project` plus
`SQLiteReferenceJournal.prepare/register_reference/commit`, and deletes membership rows
so a grant cannot be the explanation. It is idempotent, and `fixtures.py`/`runtime.py`
are untouched. S6 keeps asserting that `CUBI-REF-001` is still reflectable, which is what
proves the classification is the registry's answer and not a project-id pattern.

**The witness.** `apps/web/e2e/projects-scenario-e2e.mjs`, contract
`cubi-scenario-register-mount.v2`, head `bca217f33110649f78c949791e380ec82765d5d9`
(the merged tree), signed in as `preview-admin` (a project administrator, not the owner):

| scenario | result |
| --- | --- |
| S1–S5 (source menu → create → edit → reflection menu → dialog → apply) | **pass** |
| S6 `CUBI-REF-001` stays personal and reflectable | **pass** |
| S7 staged row renders with `.cp-project-shared-badge`; `CUBI-REF-001` renders without it | **pass** |
| S7 `GET /api/shared-projects` = `["CUBI-DAM-001"]`; `GET /api/projects` excludes it | **pass** |
| S7 row menu: one item, `disabled: true`, reason `Shared reference projects are read-only and cannot be reflected.` | **pass** |
| S7 a forced click on that disabled control changes nothing (7 rows before, 7 after, no `-R1`, no ok notice) | **pass** |
| S7 direct `POST` over the same session cookie → **403** `SCENARIO_SHARED_REFERENCE_READ_ONLY`, `message_key=error.scenario_shared_reference_read_only`, `detail.source_project_id=CUBI-DAM-001`; source lists no reflections | **pass** |
| exceptions / console errors | **0 / 0**; the single recorded `/api/` 4xx is S7's own asserted refusal, tagged `expected` in the evidence |

Screenshots: `s7-shared-row-in-register.png` (the Shared badge in both the tree and the
table) and `s7-shared-row-menu-disabled.png` (the greyed item over that row).

**S3 also had to change, and the reason is a finding.** The committed v1 evidence
(`gitHead d2384a6d8`, 2026-12-08) asserted a one-item reflection menu; on current `main`
that row carries two commands because CUBI-003 added *Compare with Source*
(`workspace-view.ts:2456`). The probe was re-run rather than trusted, so the drift
surfaced; S3 now asserts both items by command, label and enabled state instead of a
count of one. No assertion was relaxed.

**Gates on the merged tree.**

| gate | command | result |
| --- | --- | --- |
| the two changed backend files | `py -3 -m pytest tests/test_scenario_service.py tests/test_scenario_http_routes.py -q` | **51 passed, 0 failed** (39 + 12) |
| this line's backend family | `py -3 -m pytest tests/test_scenario_service.py tests/test_scenario_http_routes.py tests/test_scenario_merge.py tests/test_scenario_diff.py -q` | **120 passed, 0 failed** (62.6s) — 114 before the six new tests |
| apps/web surface | `npm run build` → `npm run typecheck` → `npm test` | `tsc --noEmit` clean; **1823 passed / 0 failed** and **16 passed / 0 failed** |
| the other `client-typecheck.yml` packages | `npm run typecheck` then `npm test` in `apps/client-sync`, `apps/desktop`, `apps/mobile` | all three `tsc --noEmit` clean; **122 / 122**, **23 / 23**, **37 / 37** passed, 0 failed |
| browser probe | `node e2e/projects-scenario-e2e.mjs` | **ALL SCENARIOS PASSED**, exit 0, 8 scenario records, 0 exceptions, 0 console errors |
| full backend suite | `py -3 -m pytest -q --deselect tests/test_ai_action_relationship_tools.py::TestRelationshipCreateTool::test_create_fs_relationship_success --deselect tests/test_ai_action_relationship_tools.py::TestRelationshipCreateTool::test_create_ss_relationship_with_lag` | **6815 passed, 355 skipped, 2 deselected, 27 warnings, 17 subtests passed, 0 failed, exit 0** in 4221.41s (1:10:21) — the witness rows below |

**The full suite, and the red that is not this line's.** The first complete run on the
merged tree `bca217f33` (main at `6d5754e85`) ended **6812 passed, 355 skipped,
27 warnings, 5 errors, 17 subtests passed in 4587.30s (1:16:27), exit 1**. All five
errors are one file: `tests/test_ai_action_relationship_tools.py::TestRelationshipCreateTool`,
setup-raised `AI_ACTION_RELATIONSHIP_TOOL_TRANSACTION_CONNECTION_MISMATCH`
(`src/construction_pm/ai_action_relationship_tools.py:308`), which is the AI gateway
line's own composition, not this boundary. Witness that it is not this line's: a clean
worktree of `6d5754e85` carrying no line-2 commit reproduces the same five errors in
11.73s.

`main` then advanced five commits that fix exactly that file (`80d1fa9cb` …
`f38d295dd`), merged here as `653108527`. On that tree the file is **2 failed / 3
passed** — still red, still not this line's: a clean worktree of `f38d295dd` reproduces
the same **2 failed / 3 passed** in 10.01s, and GitHub's own CI for `f7005f3ba`, a commit
already on `main`, is a **failure**. This line therefore records its full-suite gate as
the complete run with those two pre-existing failures deselected, and runs the two
deselected tests separately so the red is stated with its witness instead of hidden:

| run | command | result |
| --- | --- | --- |
| this line's full-suite gate | `py -3 -m pytest -q --deselect …::test_create_fs_relationship_success --deselect …::test_create_ss_relationship_with_lag` | **6815 passed, 355 skipped, 2 deselected, 27 warnings, 17 subtests passed, exit 0** in 4221.41s (1:10:21) on head `653108527` — the only warnings are the recorded ones, incl. the mingw64 `pages.txt` limitation and the `P6_TEST_POSTGRES_DSN` skips |
| the pre-existing red, on this tree | `py -3 -m pytest tests/test_ai_action_relationship_tools.py -q` | **2 failed, 3 passed** (42.7s with the scenario family) |
| the same red, without this line | clean worktree at `f38d295dd` | **2 failed, 3 passed** (10.01s) |
| the same red, before the fix chain | clean worktree at `6d5754e85` | **5 errors** (11.73s) |

Nothing in this line's family is skipped or deselected: the scenario files run whole,
and the only exclusions are the two tests that `main` already fails.

The probe exercised `bca217f33`. The only code that reached this tree afterwards is the
AI gateway pair (`git diff --name-only bca217f33..HEAD` returns
`src/construction_pm/ai_action_relationship_tools.py`,
`tests/test_ai_action_relationship_tools.py` and this line's own docs/evidence), so no
file the browser run touches changed under it.

### SC-05 re-verification on the merged main (2026-12-09)

`main` advanced six further commits past `f38d295dd` (→ `6c599d4e3`: #2312 baseline
assignment/update/history dialogs, #2313 Roles window in the production runtime,
`1587585d0` activity.update, `f61dce31c` relationship.update/delete, `84902bea0`,
`7515d5084`), merged here as `ca1204c21`. None of them touch this line's scenario files;
the one that reaches this boundary is `apps/web/e2e/preview-e2e.mjs` — the harness the
probe imports — plus the web bundle the browser loads, so the browser witness was
**re-run** on the combined tree rather than carried over.

Two of the deselected cases turned out to be fixed by their owner: `84902bea0
fix(test): add project_admin role to relationship tool test context` makes
`tests/test_ai_action_relationship_tools.py` **5 passed** on the combined tree. The
red is therefore closed by `main` itself, not by this line, and the full-suite gate
below runs with **no deselection at all**.

| gate | command | result |
| --- | --- | --- |
| the three Windows gates + the other line's file | `py -3 -m pytest tests/test_v26_reference_reproduction.py tests/test_vercel_preview_runtime.py tests/test_ai_action_relationship_tools.py -q` | **27 passed, 1 warning, 0 failed** (50.8s) — the warning is the recorded mingw64 `pages.txt` limitation, and the relationship file is now 5/5 |
| this line's backend family | `py -3 -m pytest tests/test_scenario_service.py tests/test_scenario_http_routes.py tests/test_scenario_merge.py tests/test_scenario_diff.py -q` | **120 passed, 0 failed** (31.1s) |
| apps/web surface | `npm run typecheck` then `npm test` | `tsc --noEmit` clean; **1849 passed / 0 failed** (`src/*.test.ts`, up from 1823 because #2312 added its own tests) and **16 passed / 0 failed** (`preview-server.test.mjs`) |
| the other `client-typecheck.yml` packages | `npm run typecheck` then `npm test` in `apps/client-sync`, `apps/desktop`, `apps/mobile` | all three `tsc --noEmit` clean; **122 / 122**, **23 / 23**, **37 / 37** passed, 0 failed |
| browser probe (contract v2, re-run) | `node e2e/projects-scenario-e2e.mjs` | **ALL SCENARIOS PASSED**, exit 0 — `gitHead ca1204c21`, 8 pass records (S1, S2, S2b, S3, S4, S5, S6, S7), 0 exceptions, 0 console errors, the single `/api/` 4xx is S7's own asserted 403 tagged `expected`; evidence + screenshots rewritten under `docs/workspace/evidence/scenario-register-mount-2026-12-08/` |
| full backend suite | `py -3 -m pytest -q` (no deselect) | **6839 passed, 358 skipped, 27 warnings, 17 subtests passed, 0 failed, 0 errors, exit 0** in 4570.81s (1:16:10) on `ca1204c21` - the shell echoed its own `EXIT=0` rather than a pipe's; the warnings are the recorded ones (mingw64 `pages.txt`, `P6_TEST_POSTGRES_DSN` skips, resource warnings) |

### SC-07 — the dialog's controls have a browser witness, and DEC-011's mounting half closes (2026-12-09)

DEC-011 carried **page mounting** as OPEN while the dialog state machine was proven only
by pure-function tests. The mount itself landed in SC-02 (`apps/web/src/main.ts` owns the
`ScenarioClient`, `workspace-view.ts` offers the `project-row` menu), and the journeys S1–S5
walk it in a real browser — but nothing drove the dialog's own controls through the page.
**S4b** does: the default state marks every mergeable activity (printed p.22 of 61), Clear All
empties the marks and disables *Merge Changes* (the client-side mirror of the server's
`SCENARIO_SELECTION_EMPTY`), Select All restores both, an individual `[data-scenario-mark]`
toggle moves the Merge state exactly with the mark set, the Activity/Subject-Area switch
changes `gridKeys` while preserving the marks (regrouping is presentation, the draft is
keyed by activity), switching back restores the activity grouping, and the run ends
all-marked with Merge enabled so S5 applies from that state. The Display pair is pinned as
Help p.113 words it. Screenshot `s4b-dialog-controls.png`.

**The first S4b run was red, and it was the probe that was wrong.** The assertion required
the Display label to read `Display`, and the page answered `Display:`. The product is right:
`apps/web/src/scenario-merge-dialog.ts:425` renders `<span>${esc(ui.display)}:</span>` from
the copy key `display: t(locale, "Display", "نمایش")` (line 272), which is Help's own
"Display: Reflection Differences". The assertion was strengthened rather than relaxed — it
now pins the rendered `Display:`, the select's accessible name `Display`, and the single
option `Reflection Differences` by value instead of by count; `dialogState` gained the
`aria` field for that. Re-run: **PASS**.

Measured first on the branch at `74cf70e10`, then **re-run in full on the combined tree**:
main had advanced by the production-runtime route wiring (`#2318`, `#2319`), merged in as
`ae59d8bc9`. Every number below is from that merged tree, including the browser witness.

| gate | command | result |
| --- | --- | --- |
| probe (contract v3) | `node e2e/projects-scenario-e2e.mjs` | **ALL SCENARIOS PASSED**, exit 0 — `gitHead ae59d8bc9b63790550ffcf9a6cd6ee16fa15da5c`, **9 pass records** (S1, S2, S2b, S3, S4, S4b, S5, S6, S7), 0 exceptions, 0 console errors, the single `/api/` 4xx still S7's asserted `expected` 403 (`/api/projects/CUBI-DAM-001/scenario/reflections`); evidence captured 2026-12-09T05:03:01Z |
| the two colocated scenario client files | `npx tsx --test src/scenario-merge-dialog.test.ts src/scenario-api.test.ts` | **18 passed / 0 failed** — DEC-011 cited "17 tests", the pre-SC-03 count; corrected in the register |
| apps/web surface | `npm run typecheck` then `npm test` | `tsc --noEmit` clean (exit 0); **1849 + 16 passed / 0 failed**, suite exit 0 |
| this line's backend family + the incoming wiring test | `py -3 -m pytest tests/test_scenario_service.py tests/test_scenario_http_routes.py tests/test_scenario_merge.py tests/test_scenario_diff.py tests/test_v26_reference_reproduction.py tests/test_vercel_preview_runtime.py tests/test_ai_action_relationship_tools.py tests/architecture/test_production_runtime_route_wiring.py -q` | **156 passed, 1 warning in 129.79s, 0 failed**, exit 0 — the probe is the only thing SC-07 changes on the product side (no file under `src/` or `apps/web/src/` is touched), so the wider set is run as the invariant check; the one warning is the recorded xpdf/pages.txt limitation, not a new one |
| the three client packages | `npm test` in `apps/client-sync`, `apps/desktop`, `apps/mobile` | **122 passed / 23 passed / 37 passed, 0 failed**, shell exit 0 |
| full backend suite | `py -3 -m pytest -q --tb=no -rf` on this tree, no deselect | **6845 passed, 359 skipped, 27 warnings, 17 subtests passed, 0 failed, 0 errors** in 4156.81s (1:09:16), **exit 0** — run on `c995bf15e` itself, log `sc07b-suite.txt`; the shell echoed its own `EXIT=0` rather than a pipe's, and the 27 warnings are the recorded ones (xpdf `pages.txt`, `P6_TEST_POSTGRES_DSN` skips, resource warnings) |

An earlier full-suite pass that had been started on the pre-merge branch was **stopped at 43%**
rather than reported: after `origin/main` was merged in, its tree no longer existed, and a
number from a tree that will not be shipped is not evidence.

While the merged-tree suite ran, the host carried **two other full-suite processes** besides this
line's — `python -m pytest -q` since 07:35 (parent `bash.exe` of another remote-control session,
PID 19200) and `py -3 -m pytest -q` since 08:44 (parent `py.exe` PID 17092), next to the recorded
2C/4T / 7.9 GB ceiling. They were **not touched**, per the parallel-line rule; the wall-clock cost
is recorded here so the timing of this row is not read as a slowdown in this line's code.

**CI on PR #2321 (`c995bf15e`).** `client-typecheck.yml` is green outright: `typecheck (apps/web)`,
`(apps/client-sync)`, `(apps/desktop)`, `(apps/mobile)` all **pass**. In `ci.yml`, `test (3.11)`,
`test (3.12)`, `test (3.13)` and `web` all **pass** on the same head, so the hosted run agrees with
the local gates above, which were run on this exact tree. Two `Vercel –`
checks report **fail / "Deployment failed."**: `consttruction-pm-platform-public` and
`consttruction-pm-platform-web`. They are not this line's:

- SC-07 touches one `.mjs` probe file and three documents; nothing a Vercel build consumes.
- The identical pair fails on **PR #2320**, a docs-only branch belonging to another line, while
  `Vercel – cubi-web-preview` **passes** on both heads — including this one
  (`…/cubi-web-preview/XHXoNFMTaEAxwnfDdHuvb7Wmxo3a`, "Deployment has completed").
- PRs #2311 and #2304, opened before those two Vercel projects were connected to the repository,
  list no such checks at all — so the state is account/repo level, not commit level. It belongs to
  the Preview line's surface, which is exactly where SC-06 sits.

DEC-011 is now **CLOSED** for all three halves, with the limit stated in the register: the
command bar / toolbar surface belongs to `docs/audit/fix-log-commandbar.md`, and the
deployed-Preview walkthrough stays open as SC-06.

### SC-08 — the Prior-to-merging baseline copy has a browser witness (2026-12-09)

The service half was already pinned in `tests/test_scenario_merge.py`:
`test_the_prior_to_merge_baseline_is_named_project_name_dash_bx` (Help G57535-02 p.22's
`<project name> - Bx`, whose second half merges a *second* reflection of the same source to show
`B1 → B2` incrementing over what the source already holds), `test_a_baseline_currency_override_reaches_the_capture`
(DEC-012's `[A-Z]{3}` override reaching the capture), and
`test_a_requested_baseline_without_the_surface_refuses_the_merge` (a requested copy in a
composition without the capture surface refuses rather than quietly dropping the rollback). What
no witness covered was the page: nothing proved that ticking **Create a copy of the source project
as a baseline** in the real dialog and applying leaves a baseline a later visitor can read from the
source project.

Two wiring facts made that journey worth running rather than assuming. The preview composition
really does hand the capture surface to the service — `preview/runtime.py:2035` constructs
`P6BaselineCaptureAPI`, `:2430` passes it as `p6_baseline_api`, `:2704` as `baseline_capture` —
and `GET /api/projects/<id>/p6/baselines` (`http/project_lifecycle_routes.py:8511`) answers
`{contract_version: "p6-baseline-api.v1", baselines: [{kind: "p6_baseline", baseline: {...}}]}`
and 404s when a composition has no baseline API. So the probe can tell "the box does nothing"
apart from "the box works and the read model shows it".

**The first S8 run refused, and the refusal was the product behaving as documented.** The apply
came back `SCENARIO_BASELINE_COPY_REFUSED` (HTTP 409) with no baseline written. The reason is the
capture's own currency rule: `P6BaselineCaptureService._resolve_currency` takes the currency from
`_rollup_budget`, which reads the project's **assignments and expenses**, and raises
`BASELINE_CAPTURE_CURRENCY_REQUIRED` when there are none — exactly the case the product's own
route test documents (`tests/test_scenario_http_routes.py:166` `_seed_cost_currency`, asserting
`body["detail"]["capture_code"] == "BASELINE_CAPTURE_CURRENCY_REQUIRED"` at line 646). The preview
fixtures seed resource *rates* for `preview-rps-01`, and rates are explicitly not costs (the
fixture's own comment: costs "are never derived from assignment demand or from a calendar
default"). An earlier guess in this unit — that the two USD rate facts would satisfy detection —
was wrong, and the run is what proved it. The probe therefore stages what the Costs page would
have written instead of relaxing the assertion: `apps/web/e2e/stage-cost-currency.py`, the
product's `SQLiteP6ResourceAssignmentRepository.upsert` of one `USD` `planned_cost` row on the
project's own lowest-id activity and the fixture's own resource, written into the temporary
database of the runtime the probe started itself (same sanctioned pattern as
`stage-shared-reference.py` from SC-05, idempotent, never a production database).

**S8** (contract `cubi-scenario-register-mount.v4`) then runs the happy path end to end. DEC-008
lets one reflection merge once and S5 has already consumed the first, so S8 creates its **own**
reflection through the source row's menu, waits for the register to list the new row, stages the
cost row, edits one activity over the live `PATCH …/p6/activities/…` route so the reflection
genuinely differs, and reads the source's baselines *before* anything opens. The dialog must arrive
with the box **unticked and enabled** — Help p.22 offers the copy, it does not impose it — labelled
"Create a copy of the source project as a baseline", with the naming rule stated in the note ("…
the next available -B number"). The tick is taken by a real click, and `dialogState` proves it
survives the dialog's own re-render (`apps/web/src/scenario-merge-dialog.ts:529` routes the box
through `setBaselineCopy` and `render()`; a re-render that dropped the tick would be a
user-visible bug). *Merge Changes* then runs, the dialog closes, and the same session reads
`GET /api/projects/preview-rps-01/p6/baselines` again: exactly one new entry, named
`<source> - B<number>`, with id `B<number>` (or `B<number>.<offset>` when the id is taken),
`baseline_type: "USER_SELECTED"`, and notes naming the reflection it guards and citing
G57535-02 p.22. Screenshot `s8-baseline-box-ticked.png`. Against a runtime this probe does not own
(`CUBI_PREVIEW_URL`, i.e. the SC-06 path) S8 reports a skip rather than a fake pass, because
staging needs the local database.

| gate | command | result |
| --- | --- | --- |
| probe (contract v4) | `node e2e/projects-scenario-e2e.mjs` | **ALL SCENARIOS PASSED**, exit 0 — **10 pass records** (S1, S2, S2b, S3, S4, S4b, S5, **S8**, S6, S7), 0 exceptions, 0 console errors, the only `/api/` 4xx still S7's asserted `expected` 403. S8's own record: staged row `E2E-SCENARIO-COST` on activity `A100` with `detected_currencies: ["USD"]`; source baselines before `[]`, after `["Riverside Pump Station Upgrade - B1"]`; the created baseline is `{baseline_id: "B1", baseline_type: "USER_SELECTED", source_revision: 7, notes: "Prior to merging reflection preview-rps-01-R2 into preview-rps-01 (G57535-02 p.22)"}`. First v4 run on the stacked tree `c995bf15e` at 2026-12-09T05:32:05Z; **the committed bundle is the same journey re-run on this branch's own head** — `gitHead 86d41e626`, captured 2026-12-09T06:20:12Z, 10 pass records, 10 screenshots, 0 exceptions, 0 console errors |
| apps/web surface | `npm run typecheck` then `npm test` | `tsc --noEmit` clean (exit 0); **1849 + 16 passed / 0 failed**, suite exit 0 — on `86d41e626`, the head after main was merged in |
| this line's backend set | scenario + merge + diff + v26 + preview runtime + relationships + production wiring | **156 passed, 1 warning in 98.48s, 0 failed**, exit 0 — the one warning is the recorded xpdf `pages.txt` limitation, not a new one |
| the three client packages | `npm test` in `apps/client-sync`, `apps/desktop`, `apps/mobile` | **122 passed / 23 passed / 37 passed, 0 failed** |
| full backend suite | `py -3 -m pytest -q --tb=no -rf` on this tree, no deselect | **6845 passed, 359 skipped, 27 warnings, 17 subtests passed, 0 failed, 0 errors, exit 0** in 4262.39s (1:11:02) - started 2026-12-09 09:51:13 local on `86d41e626` (this branch's head after main was merged in) and the shell echoed its own `REAL_EXIT`, not a pipe's. The worktree advanced to the *next* unit's head (`e5c14c9d5`, SC-09) at 10:07:45 while the run was at ~23%, so these counts are the honest witness for the stacked tree that carries this branch's code, not for `19d1ca456` alone; the per-head witness for this branch is the CI row below, which ran the same suite on `19d1ca456` |
| CI on this PR | `ci.yml` + `client-typecheck.yml` | **all ten checks green on `19d1ca456`** (`test (3.11)`, `test (3.12)`, `test (3.13)`, `web`, the four client typechecks, `Vercel Preview Comments`, `Vercel - cubi-web-preview`), last one completed 2026-12-09T06:46:53Z. main had meanwhile advanced by four commits that add only six files under `evidence/` (another line's route witnesses); `tests/`, `src/` and `apps/` are untouched by them and nothing under the repo-root `evidence/` directory is read by any test, so the merged tree this PR lands on is the same tree the gates ran on |

**What this unit found about the product, and what it does not change.** The dialog has no
currency field: `setBaselineCurrency` and the `[A-Z]{3}` validation exist in the draft and in the
transport, but nothing in `scenario-merge-dialog.ts` renders an input for them, so a browser user
on a project with no cost rows can only ever meet the refusal. That is DEC-012's provisional state
("the capture takes the currency from the source's cost rows") expressed in the UI, and this line
does not widen the dialog on its own — it is recorded here as the open question for DEC-012 rather
than silently fixed.


### SC-09 — a refused merge reads as a sentence in the page (contract v5, 2026-12-09)

**What the unit is.** Not a new capability: the first unit on this line that fixes what the
user *sees* when the service is right. DEC-008's no-second-merge rule has been pinned over
HTTP since SC-01 (`tests/test_scenario_http_routes.py`), and the probe had walked
Create → Preview → Merge → baselines since then, but nothing had ever clicked *Preview
Changes to Project* on an already-merged reflection. When I did, the register answered
`Preview Changes failed (SCENARIO_ALREADY_MERGED); nothing was written.` — a code, not an
explanation.

**Measured root cause (not inferred).** `_scenario_error` in `http/scenario_routes.py`
builds `{code, message_key, message, detail?}`, so the server does write a sentence —
`_already_merged` passes "this reflection has already been merged into its source project".
But `ClientError` in `apps/web/src/client.ts` is typed `code / retryable / message_key /
available_actions / details` with **no `message` field**, so the sentence is dropped at the
transport edge and the page can only show the code. `_already_merged` adds
`status`/`merged_at`/`merged_by` to its detail and no `reason`, unlike
`SCENARIO_OPTION_INVALID`, `SCENARIO_SELECTION_EMPTY` and the .xer/delete refusals, which do
carry `reason` — so a `details.reason` fallback alone would still have shown a bare code for
this refusal.

**The change (dialog convention, no invented UI).** `apps/web/src/scenario-merge-dialog.ts`
gains four exported reason functions — `alreadyMergedReason`, `nothingToMergeReason`,
`sourceCheckedOutReason`, `emptySelectionReason` — in the same `*Reason(locale)` shape the
file already uses for `xerBackupReason`, `afterMergingUnavailableReason` and `readonlyReason`,
and a `refusalNotice(locale, error)` that puts the **stable code first** and the reason after.
The code stays because it is what the journal, the audit event and the tests name; the reason
comes from this table for the codes this line owns and falls back to the server's
`details.reason` for any other code, with a bare code only when the service sent neither.
`main.ts` routes its preview refusal through the same function instead of formatting the code
inline, and keeps its "Nothing was written" clause. No new screen, no new field, no product
decision.

**Why these four codes.** They are the refusals this repository can actually answer from the
dialog's own inputs: DEC-008's already-merged, DEC-005/DEC-008's nothing-to-merge, DEC-006's
checked-out source (Help p.25: "The source project has been checked out"), and DEC-005's empty
selection. All four strings exist in `src/construction_pm/` today; none was coined here.

**Help v26 citation audit done while writing this (register corrected, docs only).**
Recomputed against the footer rule in `docs/reference/help/engineering-v26/pages.txt`
(a printed page ends at its own `Page N of 61` footer; the next page starts with the running
`Chapter …` header): the Reflection FAQ answers the register cited as p.24 are on printed
**p.25** — duplicate resources at line 15690, the checkout/Exclusive-mode/super-user
conditions at 15684-15687, the merge-failure answer at 15694, the hidden scheduling dates at
15698. The Create-Reflection visibility bullets at 15652 are genuinely p.24, and the merge
procedure's "need superuser access to the source project" at 15468 is genuinely p.21, which is
what validates the method. DEC-005, DEC-006, DEC-008 and DEC-009 now cite p.25, and DEC-008's
Help-evidence line quotes the real sentence instead of paraphrasing it as "review the merge
log". The same off-by-one sits twice in `src/construction_pm/scenario_merge.py` — the
`p.24:` comment above the `SCENARIO_NOT_A_REFLECTION` guard and the warning string "a
Duplicate Record is not resolved automatically by a merge (G57535-02 p.24)", whose FAQ answer
is at line 15690 = p.25. They were left alone because a Python file must not move under a
running full-suite gate, and are recorded here for the next unit that touches that file.

**A corpus fact that killed a plausible unit.** The v26 corpus never names a *merge log
screen*: zero matches for "merge log" or "merge report" across all 21 files under
`docs/reference/help/`, and the only merge-failure artifact Help names is the
`prmReflectionMerge.log` **file** in the temporary directory (p.25). This repository writes no
such file (verified: `scenario_merge.py` has no `tempfile`/`gettempdir`/`.log` writer), and the
journal row is the durable record instead. That deviation is now stated in DEC-008 rather than
hidden, and no "merge log" page was built for SC-09 because v26 does not describe one.

**Gates on this branch's head.**

| gate | command | result |
| --- | --- | --- |
| apps/web typecheck | `npm run typecheck` (`tsc --noEmit`) | clean, **real exit 0** (run without a pipe; the earlier piped run only proved tail's exit) |
| apps/web suite | `npm test` | **1851 + 16 passed / 0 failed**, real exit 0 — 1849 was SC-07/SC-08's number, so the two added refusal tests are the whole delta |
| the two colocated dialog/client files | `npx tsx --test src/scenario-merge-dialog.test.ts src/scenario-api.test.ts` | **20 passed / 0 failed**, real exit 0 (DEC-011 cited 18 before this unit) — the two added tests are: a refusal reads as a sentence with the stable code in front, and an unnamed code keeps the server's `details.reason` while a reasonless one keeps the code |
| this line's backend set | `py -3 -m pytest -q --tb=line` over `tests/test_scenario_merge.py`, `test_scenario_service.py`, `test_scenario_http_routes.py`, `test_scenario_diff.py`, `test_scenario_merge_concurrency.py`, `test_v26_reference_reproduction.py`, `test_preview_runtime.py`, `test_p6_relationship_api.py`, `test_relationship_master_repository.py`, `test_production_web_app.py` | **228 passed, 1 warning in 659.48s, 0 failed**, real exit 0 — wider than SC-07's 156-test selection because this unit names the files it runs instead of describing them; the one warning is the recorded xpdf `pages.txt` limitation. Taken on `084584e7c`, whose tree under `src/`, `tests/` and `apps/web/src/` is byte-identical to this branch's head. The first attempt named a file that does not exist (`tests/test_v26_reference_help.py`; the real file is `test_v26_reference_reproduction.py`) and pytest answered usage-error exit 4 with `no tests ran` — recorded rather than quietly retried |
| the three client packages | `npm test` in `apps/client-sync`, `apps/desktop`, `apps/mobile` | **122 passed / 23 passed / 37 passed, 0 failed**, each with real exit 0 (no pipe) |
| full backend suite | `py -3 -m pytest -q` | **6845 passed, 359 skipped, 27 warnings, 17 subtests passed, 0 failed, 0 errors, exit 0** in 4262.39s (1:11:02), log `sc08-suite.txt` - that run covered this branch's head `e5c14c9d5` (SC-08 is its ancestor). The merged tree `bacbd6b97` differs from it only by six files under the repo-root `evidence/` directory and two docs rows, none of which any test reads; the combined-tree re-run is recorded below. **Run on this branch's own head:** main (`3260d2bf9`) was merged in as `8a55579eb`, the v5 witness was re-run there, and its bundle committed as `648f62059`; `py -3 -m pytest -q` was then started on that head (log `sc09-final-suite2.txt`, started 2026-12-09T12:45:44Z) and reached its own echoed exit rather than a pipe's: **6857 passed, 359 skipped, 0 failed, 0 errors in 4724.08s (1:18:44)**. Two earlier attempts on this head were killed by the host rather than by pytest - the first by a 600s tool timeout that also took its children, the second by a Ctrl+C aimed at this session's console a few seconds after launch (`SC09-FINAL-SUITE2_REAL_EXIT=-1073741510`, a 2-byte log). Both are recorded here because a killed run is not a green run; the third attempt ran in its own console and is the number above. |
| CI on this PR | `ci.yml` + `client-typecheck.yml` (PR **#2328**) | **8 checks, all `success`, on `648f62059`** (read from the API on 2026-12-09T12:40Z, not from a badge): `test (3.11)`, `test (3.12)`, `test (3.13)`, `web`, `typecheck (apps/web)`, `typecheck (apps/client-sync)`, `typecheck (apps/desktop)`, `typecheck (apps/mobile)`. The two Vercel contexts are **not attached to this head** and produced no check run at all; per the owner's standing instruction that non-attachment is witnessed once here and not chased further |
| browser probe (contract v5) | `node e2e/projects-scenario-e2e.mjs` | S9 added; re-run on this head after `npm run build`, because the preview runtime serves built bundles from `apps/web/dist/` and a stale bundle would witness the old notice. First pass (`c995bf15e`, 06:10:11Z): **11 pass records / 0 fail**, 11 screenshots, 0 exceptions, 0 console errors; S9's record read `notice: "SCENARIO_ALREADY_MERGED: This reflection has already been merged into its source project. A reflection merges once; create a new reflection to merge further changes. Nothing was written."`, `journalRows: 1`, `appliedMerges: 1`, `sourceDuration: "12"`, `baselineNames: ["Riverside Pump Station Upgrade - B1"]`. The committed run differs in two known ways, both intended: the lead-in `Preview Changes failed:` is now in front of that sentence (the parked first-pass copy of `main.ts` lacked it), and S9's own `409 …/scenario/merge/preview` is tagged `expected` in the bundle the way S7's 403 is, so the refusal reads as the scenario's subject rather than as an unexplained API failure. **Re-run on the merged tree:** main (SC-08 merged, `564d882e2`) was merged in as `bacbd6b97`, `npm run build` exited 0, and `node e2e/projects-scenario-e2e.mjs` exited 0 with **ALL SCENARIOS PASSED - 11 pass records / 0 fail**, 11 screenshots, 0 exceptions, 0 console errors, capturedAt 2026-12-09T07:37:28Z, `gitHead bacbd6b97`. The bundle in `docs/workspace/evidence/scenario-register-mount-2026-12-08/` **is** that run (contract v5), and S9's own record reads `notice: "Preview Changes failed: SCENARIO_ALREADY_MERGED: This reflection has already been merged into its source project. A reflection merges once; create a new reflection to merge further changes. Nothing was written."` with `journalRows: 1`, `appliedMerges: 1`, `sourceDuration: "12"`, `baselineNames: ["Riverside Pump Station Upgrade - B1"]`. |

**Sequencing note (so the evidence is not mistaken for a coincidence).** The build + Chromium
witness was deliberately held until SC-08's full backend suite reached its real exit: the
preview-runtime tests read `apps/web/dist/**`, so rebuilding under a running gate can produce a
red that belongs to nobody. The first v5 pass was taken on the stacked tree `c995bf15e`
(11 pass records, `gitHead c995bf15e`) to prove the assertions are satisfiable. The committed
bundle is the journey re-run on the merged tree `8a55579eb` after `npm run build` (build exit 0, probe exit 0, `ALL SCENARIOS PASSED`), and its recorded `gitHead` is that
tree (cubi-scenario-register-mount.v5, 11/11 pass records). The branch head `648f62059` is that
commit plus the bundle itself: `git diff --name-only 8a55579eb..648f62059` lists only files under
`docs/workspace/evidence/scenario-register-mount-2026-12-08/`, so no source, test or built-client
file moved between the witnessed tree and the merged tree.

### SC-10 — Help's four whole-record statuses become visible in the merge preview *and* reachable from its Merge column (contract v6, 2026-12-09)

**What the unit turned out to be.** The brief was the next un-witnessed level of the Help document:
p.113 of 187 lists four statuses the Preview Changes dialog can show — *Added*, *Updated*, *Not in
Reflection*, *Duplicate Record* — and DEC-005 promises the fourth one is never resolved by a merge.
`tests/test_scenario_diff.py:496` pins the engine half. Going after the screen half found a server
bug rather than a missing screenshot: **three of the four statuses can never reach the grid.**

**The measured cause.** `ScenarioMergeService._grid` (scenario_merge.py:1757) builds one line per
*field detail* of a difference row:

```python
for detail in row["fields"]:
    if not detail.get("shown", True):
        continue
    grid.append({...})
```

and `scenario_diff` gives a whole-record row **no fields at all** — an Added activity
(scenario_diff.py:1066), an Added relationship (1205), a Not-in-Reflection record (971, 964, 1188)
and every Duplicate Record row (1005, 1107, 1228) are built without `fields=`. The loop body never
runs for them, so the grid could only ever say *Updated*. The records were not lost, only hidden:
the plan still creates, refuses and deletes them underneath.

`grid-status-probe.py` / `grid-shape-probe.py` (parked in `$LOCALAPPDATA/cubi-gates/sc10-build/`)
drove the real SQLite stack the merge tests use — a reflection with an edited duration, a new
activity `A900`, and a duplicated relationship pair — and answered:

```
-- preview grid (1 lines) --
  activities  Updated  A100  field='duration_value' before='10' after='8' selectable=True marked=True will_apply=True op='activity.update'
SELECTION: marked_activity_ids [A100, A900]
           operations        [activity.create, activity.update, relationship.create]
           not_applied       [{entity_id: "A100~A110~RelationshipType.FS", help_status: "Duplicate Record", ...}]
HELP STATUSES THE GRID CANNOT SHOW: ['Added', 'Duplicate Record', 'Not in Reflection']
```

**Why that is more than cosmetics.** `mergeRequest` (scenario-merge-dialog.ts:167) omits the
selection only while every *grid-offered* box is marked; the moment the user clears one box it sends
exactly those ids. A band with no row can therefore never be sent, so clearing an unrelated checkbox
silently drops the creation of an added activity or relationship the user was never shown. The
dialog's default draft marks `selectableActivities(response)` from the same grid, so an invisible
record is also an unmarkable one (p.22 of 61: "all activity check boxes will be marked"). The same
`renderGridBody` had the mirror-image bug: it anchored the box to `index === 0`, so in a group whose
first row is the unmarkable one the band lost its box even though another row of that band *is*
writable, and under *Group by subject area* every activity after the first in the group had no box at
all. Visibility without markability is half the defect; the unit closes both halves.

**The fix, kept narrow.** `_grid` now synthesises one line for a row that has *no* field details,
through `_record_detail`: `field`/`label` = `record`, and the before/after columns carry the record's
own title on the side it exists — after merging for an addition, before merging for a record the
reflection dropped, both sides for a duplicate, which is precisely the state Help p.25 tells the user
to fix by hand. `status`, `classification`, `merge_selectable`, `marked`, `will_apply`, `operation`
and `not_applied_reason` all keep coming from the row and the plan, so nothing new is asserted about
what will be written; the duplicate stays unmarkable and `not_applied` (DEC-005), and a
WBS/milestone record keeps `BAND_WITHOUT_CHECKBOX_REASON`. A row that *does* carry field details and
hides them all — p.24 scheduling dates, DEC-009, pinned by
`test_scheduling_dates_hidden_from_the_grid_are_applied_and_recorded` — still produces no line, and
`test_a_row_with_only_hidden_fields_still_has_no_grid_line` pins that boundary from the other side.
The dialog side is one exported predicate, `carriesCheckBox(row, boxed)`: a row carries its band's box
when it is `merge_selectable`, has an `activity_id`, and that activity has no box yet in this group.
`renderGridBody` keeps a `boxed` set per group and reads `draft.marked[row.activity_id]` for the tick,
so a Duplicate Record row can no longer take the box of the writable row beneath it and each activity
in a subject-area group gets its own. Two tests pin it from both directions:
`a row the plan refuses never takes its band's check box` and
`subject-area grouping gives every activity in the group its own box`. Nothing about what the plan
will write changed; only which of the already-promised rows the user can reach.

**The patch was proven before it was allowed near the worktree.** `grid-fix-simulation.py` (same
directory) reads `scenario_merge.py`, applies the *same three string replacements*
`apply-grid-fix.py` will commit, exec's the result as a sibling module of the already-imported
`construction_pm` package so its relative imports resolve, and drives the real fixture stack — which
keeps the running full-suite gate untouched while still answering at runtime rather than by reading.
Before: 1 grid line. After, same fixture:

```
  activities      Updated           A100   field=duration_value        before=10 after=8   will_apply=True  op=activity.update
  activities      Added             A900   field=record                before=    after="Cure slab"       op=activity.create
  relationships   Duplicate Record  A100~A110~RelationshipType.FS field=record before=after="A100 -> A110" will_apply=False op=""
  relationships   Added             PROBE-DUP field=record           before=    after="A100 -> A110"       op=relationship.create
plan.marked ['A100','A900'] == the bands the grid offers ['A100','A900']
```

and the two boundaries held: a reflection-dropped activity arrives as `Not in Reflection` carrying
`MANUAL_DELETION_REASON` with `will_apply: false`, and a row whose only differences are hidden
scheduling dates still produces **no** line while `scheduling_fields_applied` keeps
`["A100.planned_finish"]`.

**Scenario S10 (contract v6) asserts, in order.** A third reflection is created from the register
menu and `e2e/stage-duplicate-relationship.py` gives it a colliding relationship pair through the
product's own `SQLiteRelationshipMasterRepository` — the same idiom `stage-cost-currency.py` uses,
against the managed runtime's own temporary database, idempotently. Then, over the real HTTP route:

1. exactly one `Duplicate Record` line in the relationships domain, keyed `A100~A110~RelationshipType.FS`,
   `classification: "ambiguous"`, `merge_selectable: false`, `marked: false`, `will_apply: false`,
   `operation: ""`, and the refusal sentence in `not_applied_reason` ("a Duplicate Record is not
   resolved automatically by a merge (G57535-02 p.24)"), with the record's title on **both** sides;
2. the same collision listed once in the payload's `not_applied`;
3. an `Added` line for the staged relationship itself — empty before, the title after,
   `operation: "relationship.create"`, `will_apply: true` — the second status the grid used to swallow;
4. **every band the plan marks has a row the dialog offers** (`grid.marked ⊆ offered`), which is the
   divergence closed, not merely decorated;
5. the opened dialog renders the collision once, its status cell `Duplicate Record (not applied)`
   (`renderGridBody`, scenario-merge-dialog.ts:408-417) and its Merge cell empty, and renders the
   `Added` row beside it; screenshot `s10-help-statuses-in-the-grid.png`;
6. after a real **Select All** click the mark set is non-empty, every offered mark is live, no mark
   carries the collision's identity, and the marks equal the offered set.

**Scenarios S11 and S12 carry the other three statuses all the way to a write.** The unit's acceptance
is not "the row appears" but "the row appears *and* the merge does what its own status promises", so
each status is created through the product's own routes and read back from the source project after a
real Merge Changes click:

| status | created by | in the grid | processed by the merge | witnessed in |
| --- | --- | --- | --- | --- |
| *Updated* | `PATCH /p6/activities/{id}` | duration field line | `activity.update` applied, source duration read back | S2b → S5 (already on main) |
| *Added* | `POST /p6/activities` on a fourth reflection | one `Added` line, `field: record`, empty before, the name after, `operation: activity.create`, `merge_selectable/marked/will_apply` all true, and the **box on that row** | applied — `GET /api/projects/preview-rps-01/p6/activities` shows the new id with its name | **S11** |
| *Not in Reflection* (relationship) | `DELETE /p6/relationships/{id}` on a fifth reflection | one line, title before, empty after, `operation: relationship.delete`, `will_apply: true`, no `(not applied)` | applied — the source no longer carries that edge, nor any row with the same pair | **S12** |
| *Not in Reflection* (activity) | `DELETE /p6/activities/{id}` with `confirm_dependencies` | one line with `will_apply: false` and the printed manual-deletion sentence in `not_applied_reason`, listed under `manual_deletion_required` | **refused in words** — after the same merge the activity is still in the source | **S12** |
| *Duplicate Record* | `e2e/stage-duplicate-relationship.py` | one line, title on both sides, `ambiguous`, unmarkable | refused — `not_applied`, never a write | **S10** |

So "every record shown is sendable" holds exactly where the product means to write: the two statuses
that are writes carry live boxes that `mergeRequest` sends (S11 reads the created activity back from
the source), and the two that are refusals carry a visible `(not applied)` and the sentence that says
why. No status is invisible, and nothing is dropped without being named.

**The fixtures stay honest about what the product can actually do.** `activity_master`'s key is
`(tenant_id, project_id, activity_id)`, so an *activity* id collision cannot be created at all through
the product's surface; the activities Duplicate branch is defensive code. A relationship collision can
exist in the table — `relationship_master` is keyed by `relationship_id` while the diff's identity is
`(predecessor, successor, type)` — but the create door refuses to store one:
`P6RelationshipAPI` compares the pair and type against every existing row and raises
`DUPLICATE_RELATIONSHIP` (`p6_relationship_api.py:104-109`), and the update door skips only the row
being edited, so it refuses the same way. That is why the collision is the *only* status that needs a
stager: `e2e/stage-duplicate-relationship.py` writes through the same
`SQLiteRelationshipMasterRepository.save` the API uses, which is the shape an imported or migrated
project arrives in — the case DEC-005 answers. The other three statuses need no staging at all:
`POST /p6/activities`, `PATCH /p6/activities/{id}`, `DELETE /p6/activities/{id}` (delegating to the
audited activity-operations journal, with `{"confirm_dependencies": true}`) and
`DELETE /p6/relationships/{id}` are live routes on the preview runtime, and S11/S12 use them.

**Identity parity, checked before writing the scenario.** `scenario_diff` builds the collision id
from `_display(item.relationship_type)` (scenario_diff.py:296), and `RelationshipType` is a plain
`(str, Enum)` mixin, so on this interpreter `_display` answers `"RelationshipType.FS"`: the identity
is `A100~A110~RelationshipType.FS`. The stager imports the product's own `_display` rather than
prettifying the type, and `key-parity-check.py` runs the real `_duplicates` with the real key lambda
against the stager's `_collisions`:

```
product _duplicates: {'A100\x1fA110\x1fRelationshipType.FS': 2}
product entity_id  : A100~A110~RelationshipType.FS
stager _collisions : {'A100~A110~RelationshipType.FS': 2}
KEYS MATCH
```

`rev-semantics-probe.py` separately confirmed the second insert of the same pair is accepted with
either `expected_revision=0` or `None`, so the stager's own value is not the reason a row appears.

**Recorded, not fixed here:** a Python enum repr leaking into an API-level `entity_id` is a real
rough edge, but nothing on the screen shows it — the dialog renders `title` ("A100 -> A110") and the
status cell, never the id — and changing the format would move a field that
`tests/test_scenario_diff.py` and the plan's `not_applied` keys depend on. It stays an observation.
The same applies to the new line's `label`: `record` arrives from the server in English, exactly as
`Added` / `Duplicate Record` already do (`HELP_STATUS_LABEL`), so the whole-record lines are no more
untranslated than the statuses they carry; the dialog's own chrome stays bilingual.

**The splice hazards this unit hit, recorded so the next one does not.** Three of them, all silent or
near-silent, and only the first was expected:

* The first version of the S10 block was spliced as a JS template literal (`const S10 = \`…\``), so the
  file passed `node --check`, reported contract v6, and would have completed **without ever running
  S10** — a self-congratulatory green. `resplice-s10.py` now inserts each block as statements at S6's
  own indentation and refuses a wrapper or a duplicate id.
* A nested backtick inside a `page.evaluate` template literal (`` planned: rows.map((op) => `${op.kind}…`) ``)
  ends the *outer* string, and `node --check` reports the damage at an unrelated line with
  `missing ) after argument list`. The probe's own idiom is string concatenation inside those strings.
* A Node-side `${JSON.stringify(x)}` written into a statement rather than into a page template
  compiles as nothing at all. Both new blocks were checked by `node --check` **before** anything was
  applied to the worktree (`v6-candidate.mjs`, this directory): three splices, 14 `await scenario("S…")`
  calls, PARSE_OK.

The acceptance test for this unit is the trivial one that cannot be faked: `scenarios` in the committed
bundle must hold **14** records — S10, S11 and S12 each with `status: "pass"` — not the 11 SC-09 left
behind, and `gitHead` must be the head the bundle is committed on.

**Gates on this branch.** Filled on the head this unit is merged from, exactly as SC-07..SC-09 did:

| gate | command | result |
| --- | --- | --- |
| apps/web typecheck | `npx tsc --noEmit -p tsconfig.json` | pending |
| apps/web suite | `npm test` | pending |
| colocated dialog + api tests | `npx tsx --test src/scenario-merge-dialog.test.ts src/scenario-api.test.ts` | pending |
| whole-record grid lines | `py -3 -m pytest -q tests/test_scenario_merge.py -k "grid_line_of_its_own or shows_not_in_reflection or reaches_the_grid or only_hidden_fields"` | pending |
| the box-per-band rule | `npx tsx --test src/scenario-merge-dialog.test.ts` | pending — the two new tests are the dialog half of the fix |
| the duplicate-diff engine set | `py -3 -m pytest -q tests/test_scenario_diff.py tests/test_scenario_merge.py tests/test_scenario_http_routes.py tests/test_comparisons_production_composition.py` | pending — the last two are in the set because they are the only tests that read `["grid"]` |
| full backend suite | `py -3 -m pytest -q` | pending, to its real exit |
| browser probe (contract v6) | `node e2e/projects-scenario-e2e.mjs` after `npm run build` | pending, **14 pass records** with S10/S11/S12 green; held until the previous unit's suite has exited, for the reason stated in SC-09 |

**Citation note carried into this unit.** Five user-visible strings cite the page the FAQ answers are
*not* on: the three in `scenario_diff.py` (the hidden-date note and the two "duplicate … not resolved
automatically" notes) and the two in `scenario_merge.py` (the Duplicate-Record warning string and the
scheduling-date warning). The date-fields answer is at line 15698 of `engineering-v26/pages.txt` and
the duplicate-resources answer at 15690, both inside the block that ends with the `Page 25 of 61`
footer — printed **p.25**, by the same rule that confirms the p.21 superuser line at 15468. The strings
are left untouched here because a Python file must not move under a running full-suite gate and
because changing them would invalidate the tests that quote their text; the correction is queued as
its own small unit with the tests that quote them.
### SC-11 — the Display menu prints what the grid shows, and the paper carries the collapse state (p.20 of 61, p.113–114 of 187, 2026-12-10)

**Authority, measured against the corpus rather than remembered.** "Printing a reflection
difference report" is `docs/reference/help/engineering-v26/pages.txt:15431-15450`; the footer that
closes that sheet, line 15450, reads `Page 20 of 61`, and the table of contents (line 573) agrees.
The Display menu clause is line 33859-33860 — "Display: Reflection Differences: Displays a menu that
permits you to perform the following operations: copy, select all, find, find next, print preview.
expand all, and collapse all" — which sits above the footer at line 33896, `Page 113 of 187`. The
Print Preview dialog box runs lines 33905-33956, inside the sheet whose footer (line 33964) reads
`Page 114 of 187`.

**What shipped.** `apps/web/src/scenario-difference-report.ts` (new, 678 lines) is the report and the
band model; `scenario-merge-dialog.ts:2-…` re-exports `carriesCheckBox` and `groupRows` from it
instead of redefining them, so the on-screen grid and the printed report cannot band a row
differently. p.20 step 4 — "Expand or collapse the nodes as you would like the information to be
displayed in the printout" — is the rule that gives the module its shape: collapsed bands are
*state* carried by the band, so the renderer emits a collapsed band's node line and none of its
detail rows, while the header counts keep reporting what the grid counted. p.20 step 6's paper is
not reinvented either: `scenario-difference-report.ts:476` returns `pageSetupCss(setup)` from
`workspace-page-setup.ts` — the one `@page` rule a browser honours — and the preview carries the
report in an iframe `srcdoc` (`renderPreviewSurface`, `scenario-difference-report.ts:657-676`) so the
rule applies to the sheet rather than to the dialog behind it. Printing delegates to that frame's own
`view.print()` (`scenario-merge-dialog.ts:957`).

**p.113's seven operations, each with a named test.** copy →
`p.113 copy: tab-delimited, banded, and without cell breaks` and
`a cleared grid copies as nothing marked, and the header stays`; select all → the grid-side default
asserted at `p.22 default: every mergeable activity check box is marked` (SC-21 moved the page; archived evidence logs keep the pre-sweep name); find and find next →
`p.113 find/find next: case-insensitive, visible only, wrapping, and blank is not a search`;
print preview → `p.114 output: the file name is safe and the preview carries the document, the
controls and the named gap`; expand all and collapse all →
`p.20 step 4: a collapsed node hides its rows from the printout, not from the counts` and
`the collapsed set is state, so toggling twice and the all-commands stay pure`; the menu's own
order and disabled reasons → `Display menu carries p.113's seven operations in the reference order`,
`an idle Display item states its reason in the interface language`, `an empty grid and a fully
collapsed grid refuse copy and print`.

**p.114's control inventory, shipped against deferred.** The reference dialog lists fourteen
controls (lines 33905-33956). CUBI ships: Print; Output to an HTML file (safe file name, browser
launch is the browser's own); Magnify and Reduce (clamped, with a percentage readout); Close; and the
print-size / orientation / margin half of the two page-setup lines, which come from the application's
page setup and reach the sheet through `@page`. The default-printer and header/footer-definition
halves are the browser print dialog's surface — CUBI keeps no printer registry. Not shipped:

* First page, Last page, next-page-left, next-page-right, previous-page-back, next-page-forward.
  **DOCUMENTED DIVERGENCE (proposal, not a decision).** The reference text conditions these on
  "if multiple pages are printed horizontally/vertically", and pagination here is the browser's, not
  the application's: there is no page breaker to step. Option A (keep the continuous sheet) costs
  nothing and ships no dead control. Option B (a viewport-height pager) costs roughly a scroll
  calculator plus two tests and produces a page count the *browser* may disagree with at print time.
  The owner's ruling belongs in `SCENARIO_SERVICE_DECISION_REGISTER.md`; until it lands the gap stays
  stated in the module header rather than papered over.
* "Opens Help". Line 3 owns the Help corpus mount; a preview-local Help button would be a second
  entry point to the same corpus, so it is out of this line's scope rather than unimplemented.

**Gates.** Head at merge: `437a46e29` (#2369, squash of unit head `b20d7fa99`, with `origin/main` =
`6ce5e8c65` merged in as `e30cbc512`). CI on that combined head: `test (3.11)` pass 13m21s, `test (3.12)` pass 13m0s,
`test (3.13)` pass 11m10s, `typecheck (apps/web)` pass 1m18s, `typecheck (apps/client-sync)` pass 35s,
`typecheck (apps/desktop)` pass 32s, `typecheck (apps/mobile)` pass 34s, `web` pass 3m55s;
`Vercel – cubi-web-preview` pass and `Vercel Preview Comments` pass, while
`Vercel – consttruction-pm-platform-public` and `Vercel – consttruction-pm-platform-web` report
"Deployment failed" — the same two unrelated legs every other branch reports, and not this unit's to
chase. Locally, on the combined
head: `tsc --noEmit -p apps/web` exit 0; `tsx --test src/scenario-difference-report.test.ts
src/scenario-merge-dialog.test.ts` → tests 34, pass 34, fail 0; the backend selection that covers the
merge-grid rules SC-11 renders — `py -3 -m pytest -c pyproject.toml --rootdir .
tests/test_scenario_merge.py -k "grid_line or not_in_reflection or duplicate_record or added_activity"`
→ 5 passed, 39 deselected, 40.62 s. The 3.11 f-string hazard scan over `src/` and `tests/` returned
`fstr_hits 0` (that class is what broke #2359's `test (3.11)` leg, so it is scanned before push now).
The full colocated client suite measured tests 1910, pass 1910, fail 0, `EXIT=0` on the unit head
`c169e0a25` (`%LOCALAPPDATA%\cubi-gates\sc11-build\webtest-sc11.txt`), and it was re-measured on the
combined head by CI's `web` leg on `5b8b8a755`: **tests 2009, pass 2009, fail 0**
plus 16/16 — colocated suites are the same gate this line
runs locally, so the 1910 was not carried forward as a promise, and the queued `sc11-web` stage became
unnecessary once CI measured it. The browser half ran on `fb60749c1` — the commit that carries
this branch's probes, one evidence commit before the head — and the bundle committed from that run is
what the paragraph above cites. The crossing that lets the
pre-merge 1910-test number be cited at all is measured, not assumed: `origin/main` advanced past this
branch only by #2368 (`7559057bf`), whose whole diff is 47 added lines in
`docs/audit/fix-log-scenario.md` — zero file intersection with the five `apps/web` files this unit
writes, which is the condition the line's gate rule sets for reusing a suite number with the crossing
hash instead of re-running it before the merge.

**Browser witness, executed on this branch.** `node e2e/projects-scenario-e2e.mjs` (contract
`cubi-scenario-register-mount.v7`) ran on `fb60749c1` after `npm run build` and exited 0: **16 pass records**
(S1, S2, S2b, S3, S4, S4b, S5, S8, S9, S10, S11, S12, S13, S14, S6, S7), no skips, 0 fail records,
0 exceptions, 0 console errors, and 2 `/api/` 4xx all of them
a scenario's own asserted refusal (0 are not). Captured 2026-12-10T19:22:18.154Z; the bundle in
`docs/workspace/evidence/scenario-register-mount-2026-12-08/` is that run. S13 opens the Display menu
over the real grid and gets p.113's seven commands in the reference order (`copy, select-all, find, find-next, print-preview, expand-all, collapse-all`),
finds `1 of 1` and copies `1 row copied.` from a node the grid actually banded
(`preview-rps-01-R6`, band `A100`). S14 closes `A100` on a two-node
grid and reads the document inside the frame: 1 row reach the paper for
1 row visible in the grid, 1 merge mark survives, the closed node arrives as a node
with zero rows and the note "Collapsed node: 1 difference (1 marked for merge) are not printed.", the HTML command writes 2538 bytes, and the
print button reaches the report document's own print pass once on the sheet
`size: A4 landscape; margin: 10mm 10mm 10mm 10mm;` (application rule).
The run earned its keep twice over: it exposed two stale expectations in the probe itself — print-preview
idle like copy, which p.20 steps 3-5 contradict, and a one-band grid that could not show the split S14
asserts — repaired on this branch in `adc3ecb79` and `fb60749c1` by strengthening the fixture, never the
assertion, so the controls p.114 lists and DEC-017 records as divergent are seen in a page rather than
inferred from the module.

### SC-12 — the register's row menu asks the scenario service, and a failed merge arrives as a sentence (menu-state unit, 2026-12-09)

**What the unit was.** Before SC-12 the Projects register guessed a row's merge state in the client, so two
surfaces could disagree about the same row. SC-12 made the service the single authority (**DEC-014**:
`menu_state()` in `src/construction_pm/scenario_merge.py`, answered over
`src/construction_pm/http/scenario_routes.py` and consumed by `apps/web/src/scenario-api.ts` / `main.ts`), and
made a refused apply carry Help's own wording instead of a bare code. Measured footprint of the unit's two
implementation commits: `676511113` = `scenario_merge.py` +370, `http/scenario_routes.py` +16,
`tests/test_scenario_merge.py` +230, `tests/test_scenario_http_routes.py` +150; `134e225bf` =
`apps/web/src/scenario-api.ts` +142, `main.ts` +51, `scenario-api.test.ts` +64,
`scenario-merge-dialog.test.ts` +66; `f2a6f2032` = `scenario-merge-dialog.ts` +25 with +11 test lines. The
unit also added `apps/web/e2e/projects-scenario-menu-state-e2e.mjs` (629 lines, its own file so it could not
collide with #2341) and the citation corrections `677b76c8e` made for the merge half of the FAQ.

**How it merged.** SC-12 has no code PR of its own. SC-13 was cut from this branch because it cites DEC-014,
so SC-12's head `a7d8db1d4` is an ancestor of SC-13's branch and the whole unit landed with **#2359**,
squash-merged as `6ce5e8c65`. Writing a second PR for the same tree would have re-run gates that the merged
head already carries, so this row is the unit's record against the shipped tree.

**Numbers taken on the merged main (`6ce5e8c65`, 2026-12-10).**

| gate | result |
| --- | --- |
| `tests/test_scenario_merge.py -k menu_state` | **3 passed / 0 failed**, 41 deselected, 28.16s (`-c pyproject.toml --rootdir .`, `pythonpath = ["src"]`) |
| `tests/test_scenario_http_routes.py -k "menu or register or refusal"` | **2 passed / 0 failed**, 18 deselected, 79.03s |
| `npx tsx --test src/scenario-api.test.ts` | **10 passed / 0 failed**, 23.7s |
| `npx tsx --test src/scenario-merge-dialog.test.ts` | **17 passed / 0 failed**, 13.1s |
| CI legs that covered this tree | `test (3.11)` pass 11m36s, `test (3.12)` pass 7m10s, `test (3.13)` pass 15m48s, 4 typechecks pass, `web` pass, `Vercel - cubi-web-preview` pass (run 48470783670 / 48470783572 / 48470783667, head `a6ef8dc2e`) |

**The three menu-state tests** are `test_menu_state_hides_the_merge_entry_for_the_row_shapes_p25_names`
(1144), `test_menu_state_disables_the_merge_entry_for_the_authority_rules_p25_names` (1200) and
`test_menu_state_names_the_help_rules_this_product_cannot_observe` (1264) in the merged
`tests/test_scenario_merge.py`. Their naming deserves one honest sentence: `05423f407` was a *rename* of the
disable-rule case from `_p24_names` to `_p25_names` with no new assertion in it, and the register line that
actually names that test beside the hide-rule one is `a7d8db1d4` — so the citation decision lives in DEC-014,
not in that rename.

**Deviation record — the UI witness is still owed.** `projects-scenario-menu-state-e2e.mjs` exists on main and
has **no executed pass record** committed anywhere in this repository: the host census never cleared the gate
(queued stages `sc12-web` and `sc13-gates` waited 139+ minutes against `free=0.61-1.66GB` with sibling
sessions' suites running, and those processes were not touched). This unit therefore merged on CI plus the
targeted runs above, in the same shape SC-10's and SC-13's rows record, and the row does not claim a browser
result. The owed evidence is the rendered row menu: hidden/disabled states matching `menu_state()`'s answer
for the same row, with screenshots and the JSON bundle under `docs/workspace/evidence/`. The `sc12-web` stage
owns that run; when it lands it writes a witness document and a follow-up row here, and this section is not
reopened.

**Closed 2026-12-21, as a follow-up row rather than as a rewording of the one above.** The owed run landed on CI,
not on this host: Actions run `50708393265` executed `projects-scenario-menu-state-e2e.mjs` against merged main
`2527aed38` and the gate accepted the artifact — `verdict=GREEN status=passed scenarios=5 pass=5 fail=0
gitHead=2527aed38 testedCodeSha=2527aed38 capturedAt=2026-12-21T01:36:06.428Z`, evidence
`projects-scenario-menu-state-evidence.json` in that run's artifact. The five scenarios are the harness's P1-P5
above. What the row above guessed is now measured: the rendered row menu agrees with `menu_state()`'s answer for
the same row on a composition the browser actually booted. The JSON bundle is not committed to
`docs/workspace/evidence/`; the run id and the artifact are the record, per the owner's 2026-12-18 directive
against bulky committed output, and this line owes no local screenshot.



### SC-13 — printed p.24's three open clauses: the Source Project column, the OBS assignment, and the Contributor module note (2026-12-10)

**What the unit was.** Help G57535-02, printed p.24 of 61 (corpus `docs/reference/help/engineering-v26/pages.txt`,
`Page 24 of 61` footer at line 15665, the next footer at 15718) holds three clauses no earlier unit had closed:
the *Source Project* field of the Projects register (15633-15643), the create procedure's "assigning it to the
appropriate OBS" (15621), and the Contributor-module note that says module access blocks WBS and activity writes
(15624-15629). Two more sentences on the same page are part of the first clause and are enforced here: several
reflections may point at one source (15645-15646) and deleting the source project empties the field
(15648-15649).

**Clause 2a — the column is a batch read of the stored link, not a second answer.** `ScenarioService.source_links`
(scenario_api.py) takes the page of row ids the register is rendering and returns `{requested, unlinked, orphaned,
links}`. It reuses the repository methods that already exist — one `list_for_tenant` per distinct tenant, no new
store method — and applies the same per-row authority the register's own read uses (`_readable_project`), so a row
the session cannot read gets no answer in any bucket. A stored link whose `source_tenant_id` differs from the row's
tenant is *not* served: that shape is a defect, and p.24's field never promises to display it. The same rule holds
across the transport: `GET /api/scenario/source-links?projects=a,b` (scenario_routes.py) is registered under
`/api/scenario` because a page of rows has no single project id, it answers GET only (POST is 405, an unknown
sibling path is 404), and it audits nothing, because reading a column is not an event.

The cell and the merge read the *same* stored record, which is what DEC-014's single authority means in practice:
`test_the_column_never_names_a_source_the_merge_would_not_resolve` compares the page entry against
`require_reflection` field by field, and `test_the_source_links_route_agrees_with_the_per_row_reflection_read`
compares the HTTP payload's entry against `GET /api/projects/{id}/scenario`'s `["scenario"]` object.

**The orphan bucket stands in for a surface CUBI does not have.** There is no delete-project path in this product
(`grep -rn "delete_project" src/` returns nothing), so p.24's "The link is deleted from the source project field in
the reflection" cannot be produced by a user action yet. Rather than leave the sentence unenforced, the column
resolves each link's source and separates *stored link, vanished source* (`orphaned`) from *never a reflection*
(`unlinked`). `test_deleting_the_source_project_empties_the_field` deletes the source row the way the store would
and asserts the field goes empty with `orphaned == (reflection,)`. When a delete surface arrives, it lands on an
answer that is already correct.

**Clause 2c was already implemented and is now pinned.** `create_reflection` passes `obs_id=source.obs_id` through
`lifecycle.create_project`, which validates the node, so the reflection inherits the source's OBS assignment — that
is CUBI's reading of "the appropriate OBS" when the dialog asks the user for no node.
`test_the_reflection_is_created_assigned_to_the_sources_obs` seeds a real `P6OBSNode` (`OBS-CIVIL`), creates the
source with it, and asserts the reflection record carries the same `obs_id` and the same
`obs_responsible_manager`.

**Clause 2b is a documented divergence, and the divergence is pinned too.** The Contributor note gates WBS and
activity writes on a P6 module. CUBI's module inventory is the account's right to enter an environment
(`security_privileges.MODULES`), and it holds `engineering` and `enterprise` only — there is no Contributor module
to gate against, so those writes travel the gates the product does have (project membership, then the privilege
matrix). DEC-016 records that as a divergence with the clause cited, and
`test_the_contributor_module_note_has_no_module_to_gate_yet` asserts `MODULE_KEYS == ("engineering", "enterprise")`
so the day a Contributor module is added the suite fails and p.24's sentence has to be read again instead of quietly
becoming unenforced. DEC-015 records the other half: the *value* is Line 2's, the *visibility* of the column comes
from the View ▸ Columns ▸ Customize dialog, which DEC-011 assigns to another line.

**Gates measured on this head (`7da8620b2`, chained on SC-12's `a7d8db1d4`).**

| gate | command | result |
| --- | --- | --- |
| the column's own suite | `py -3 -m pytest -q -c pyproject.toml --rootdir . tests/test_scenario_source_links.py` | **10 passed, 0 failed** (21.6 s) |
| the route half | `py -3 -m pytest -q -c pyproject.toml --rootdir . tests/test_scenario_http_routes.py -k source_links` | **6 passed, 0 failed, 14 deselected** (44.1 s) |
| apps/web typecheck | `npx tsc --noEmit -p tsconfig.json` | clean (0 errors) |
| the client parser | `npx tsx --test src/scenario-api.test.ts` | **10 passed, 0 failed** |
| the rendered cell | `npx tsx --test src/workspace-view.test.ts` | **138 passed, 0 failed** |
| full backend suite | `py -3 -m pytest -q` | pending — queued behind the resource gate, see below |
| browser witness | register paints the Source Project cell from the route, and the cell matches `GET /api/projects/{id}/scenario` | pending — queued |

The two heavy rows are queued through `queue-stage.ps1 -MinFreeGB 2.6 -MaxSiblingSuites 0` because this host has not
been able to run them honestly: the watcher's census for the SC-10 chain read `free=1.06GB heavy=1 chrome=18 node=1`
at now+157m, against the 2.6 GB threshold, with sibling suites that must not be killed. Nothing in the pending rows
is claimed as green until its own number exists.

**A stacked PR gets no CI, and that is a fact about the workflows, not this branch.** Every workflow in
`.github/workflows` triggers `pull_request` with `branches: ["main"]` (ci.yml:9-10, client-typecheck.yml:10-11,
web.yml, postgres-integration.yml). #2359 was opened against SC-12's branch so its diff stays reviewable, which
means `gh run list --branch line2/scenario-source-project-column-2026-12-10` returns nothing and
`gh pr checks 2359` reports one check only — `Vercel – cubi-web-preview`, failing with *Deployment rate limited*
from the account's build quota, unrelated to this code and not re-chased. The PR is therefore retargeted to `main`
once SC-12 merges, so the merge gate runs on a tree that CI has actually seen, and `mergeable` is `MERGEABLE` at
that point rather than assumed.

**Ordering note.** SC-12's row is written when its queued gates produce numbers; it belongs above this section and
is inserted there rather than appended, so the unit log stays numbered in the order the work ships.


**Gate note from the combined head (measured, 2026-12-10).** Merging `origin/main = fc244e630` into this branch is what finally gave SC-13 a CI run, and that run found a real defect the local interpreter had been hiding: `src/construction_pm/scenario_merge.py:1744` built the failure-log path as `f"{directory.rstrip('/\\')}/..."`, and a backslash inside an f-string replacement field is a *SyntaxError* before Python 3.12. So the module could not even import on the `test (3.11)` leg (collection errors in `tests/test_scenario_merge.py` and `tests/test_scenario_merge_concurrency.py`), while `test (3.12)` and `test (3.13)` passed because the host interpreter is 3.13.9. The separator set is now hoisted into `base = directory.rstrip("/\\")` with the same two-character value, which keeps the Windows-portability behaviour of the path untouched; the two tests that read the log's location (`test_a_failed_merge_writes_prmreflectionmerge_log_and_names_its_location`, `test_an_unwritable_temporary_directory_is_reported_not_invented`) pass 2/0 against this worktree's `src` (`pythonpath = ["src"]` in `pyproject.toml:30`, so the import is this tree's, not the editable base clone's), `compileall` is clean, and the whole-tree scan for the same pattern returns one occurrence fixed and zero left. The rest of that run: 4 typecheck legs and the `web` job pass, `test (3.12)` 18m4s and `test (3.13)` 7m33s pass, and `Vercel - cubi-web-preview` fails on the account's build rate limit, which is not attributed to this diff.

**Deviation record at merge (measured, 2026-12-10).** The browser witness of the painted cell is **not**
in this row: the host census held `free=1.66GB` against the 2.6 GB gate threshold with two queued stages
still waiting (`sc12-web`, `sc13-gates`), and sibling sessions' suites were not touched. The unit is
merging on CI instead, which is the same fallback shape SC-10's row records. Numbers actually seen:

| leg | result at head `a6ef8dc2e` |
| --- | --- |
| `ConstructionPM CI` `test (3.11)` | **pass** 11m36s (after `58530c3fb` removed the backslash-in-f-string import error) |
| `ConstructionPM CI` `test (3.12)` | **pass** 7m10s |
| `ConstructionPM CI` `test (3.13)` | **pass** 15m48s |
| `Client Typecheck` × 4 | pass (32s / 36s / 32s / 1m6s) |
| `ConstructionPM Web CI` `web` | pass 4m9s |
| `Vercel – cubi-web-preview` | pass — deployment completed |
| local targeted | `test_scenario_source_links.py` 10/0, `test_scenario_http_routes.py -k source_links` 6/0 (14 deselected), `npx tsx --test src/scenario-api.test.ts src/workspace-view.test.ts` 148/0, `tsc --noEmit` clean |

**Crossing hash and intersection.** `origin/main = 5102a4e7f` was merged into this branch as `baac87a36`.
The changed-file intersection between the tested head and main is **one documentation file**
(`docs/audit/fix-log-scenario.md`), so no code or test that CI validated changed underneath it; per the
shared gate rule the targeted runs above plus that CI evidence carry forward with the crossing hash
instead of a second full suite. **What is still owed to this row** is the UI witness itself: the cell's
value equal to the per-row `/api/projects/{id}/scenario` answer and the cell not being editable, with its
screenshots under `docs/workspace/evidence/`. The queued stage that owns it is `sc13-gates`; when the
census clears it lands as a follow-up docs row against the merged main, not as a reopened unit.

### SC-14 — the reflection FAQ's answers are printed p.25, not p.24 (citation sweep, 2026-12-10)

**Why this unit existed.** SC-10's row recorded five user-visible strings that cite the page the FAQ answers
are *not* on, and deferred the correction to its own unit because a Python file must not move under a running
full-suite gate. This is that unit, on `line2/scenario-citation-sweep-2026-12-10`, branched from
`origin/main = b05a76455` so it is independent of SC-12/#2358 and SC-13/#2359 and can merge in any order.

**The measured authority.** In `docs/reference/help/engineering-v26/pages.txt` the `Page 24 of 61` footer sits
at line 15665 and the `Page 25 of 61` footer at line 15718, so **lines 15666-15717 are printed p.25**. Four
sentences this area quotes are inside that band: the duplicate-resources answer (15690, "The resources will not
be updated…"), the failed-merge answer (15694, "The system responds with a message that the merge process
failed, creating the…"), the scheduling-date answer (15698, "Scheduling related date fields are not shown in the
preview but may be updated upon merging changes"), and the merge-disable list (15682-15687, including "You do
not have super user privileges to both the source project and the reflection" at 15687 and "The source project
has been checked out" at 15684, and both answers are printed p.25 at 15684-15687. The content that
genuinely stays p.24 at 15645-15658 was left alone: the create-hide conditions (15651-15658), several
reflections per source (15645-15646), and the source-delete rule (15648-15649).

**What moved.** Five strings — `scenario_diff.py:356,1009,1111` and `scenario_merge.py:178,1656` — plus the
comments and docstrings that quote those same sentences (`scenario_diff.py:14,122,247,268`;
`scenario_merge.py:6,34,43,368,544,735,1783`) and the tests that assert them: `test_scenario_diff.py:317`
(`assert "G57535-02 p.24" in planned["note"]` → `p.25`), `:11,299,318`, `test_scenario_merge.py:8,387,426,462,635,911`,
`test_scenario_http_routes.py:385,399,461`. The assertion was moved, never relaxed: the same note field is still
checked for the same citation shape, only with the page the corpus actually prints. `scenario_merge.py:6` also
carried a self-inconsistent range ("corpus lines 15671-15703" labelled p.24); it now reads p.25 with the band's
own bounds 15666-15717.

**Gates measured on `bbf1116f9`.**

| gate | result |
| --- | --- |
| `py -3 -m pytest -q tests/test_scenario_diff.py tests/test_scenario_merge.py` | **69 passed / 0 failed** (66.9 s) |
| `py -3 -m pytest -q tests/test_scenario_http_routes.py` | **12 passed / 0 failed** (75.2 s) |
| module attribution | `construction_pm.scenario_diff` / `.scenario_merge` resolve to `cubi-line2-sc14\src\…`; the base clone still says p.24, so these greens are only possible on this tree |
| EOL | all five files remain CRLF, `bareLF = 0`, 33 lines changed, no line-count drift |
| full backend suite | pending — host census `free=0.9GB heavy=3 chrome=18` against the 2.6 GB threshold; sibling suites are not killed |
| CI on this PR | **#2361** against `main`: `ConstructionPM CI` and `Client Typecheck` in progress at 03:19 — the result is recorded here when it lands, and a failure that is Vercel/infra only is recorded as such, not attributed to this diff |

**Recorded, not edited — handed to Line 3.** `apps/web/src/workspace-comparisons.ts:67`
("Help p.24: a scheduling field is recorded but not displayed, so the grid skips it.") and its test
`apps/web/src/workspace-comparisons.test.ts:89` (`note: "Help p.24: scheduling values are recorded but not
displayed"`) cite the same 15698 sentence, which is printed **p.25**. That surface arrived with PR #2296 and is
outside `scenario/*`, so by the blame rule the sweep stops at this line's files; the correction belongs to the
line that owns Comparisons and is declared here so the matrix row can carry it.
### SC-15 — p.25's duplicate-resources answer is served as an instruction, not a dead end (note text, 2026-12-10)

**Why this unit existed.** SC-14 moved the citation of this sentence onto printed **p.25** but left the served
string as a refusal. Help's answer is two clauses: "The resources will not be updated. You will have to update
the resources in the source project manually." (corpus lines 15688-15690, inside the p.25 band the sweep
measured — `Page 24 of 61` footer at 15665, `Page 25 of 61` footer at 15718). The second clause is the part a
reader can act on, and it was nowhere in the product. SC-15 is that sentence, on
`line2/scenario-resource-answer-2026-12-10`, retargeted to `main` and squash-merged as `019e4782c`.

**What changed.** One note string, at the place the duplicate-id conflict is already reported:
`src/construction_pm/scenario_diff.py:1110-1111` now reads "duplicate activity id: resources will not be
updated by a merge — update the resources in the source project manually (G57535-02 p.25)". No mechanism was
added or removed: the note is produced by the existing `duplicate_ids` walk (`scenario_diff.py:1035` builds the
set, `1100` iterates it), so a merge that has no duplicate activity id still says nothing about resources.

**Ownership boundary held.** `NOT_COMPARED_DOMAINS["resources"] = "resource assignments are owned by the
resource surface"` was left alone. That claim belongs to the Comparisons grid, is asserted by
`tests/test_comparisons_api.py:676` and `apps/web/src/workspace-comparisons.test.ts`, and SC-15's clause is
about what a *merge* does to resources — the two statements are not in conflict, so the sweep stops here.

**Gap kept open, with the reason.** No new pin test asserts the note's wording. The string exists only on the
duplicate-activity-id path, which a fixture would have to build as two activity rows sharing one id; nothing in
the current fixtures produces that state, and a test written around the note's *substring* without reaching the
branch would assert a constant rather than the behaviour. The witness is therefore CI's own full legs on the
PR head (`cbe7b5acb`): `test (3.11)`, `test (3.12)` and `test (3.13)` **pass**, all four `typecheck (*)` jobs
**pass**, and `Vercel - cubi-web-preview` fails on the account's build rate limit, which is recorded and not
re-chased. Merge state was `MERGEABLE`, and the only red was that Vercel leg.

**Local numbers on the merged head (`019e4782c`, 2026-12-10).**

| gate | result |
| --- | --- |
| `tests/test_scenario_diff.py` | **34 passed / 0 failed** in 13.09s (`-c pyproject.toml --rootdir .`, so `pythonpath = ["src"]` resolves this tree) |
| `tests/test_comparisons_api.py -k resource` | 0 selected / 30 deselected — there is no resource-named case there; the surface is pinned by `:676` instead, which the CI legs above ran |
| citations in `scenario_diff.py` | `G57535-02 p.25` × 3, `p.24` × 0 |
| line endings | bare LF = 0 (CRLF preserved through the scripted edit) |

**What would close the gap.** A diff fixture that carries two activity rows with one id. Then the note gets a
real assertion on both clauses, and the second sentence of 15690 stops being prose that only a human reading
the file can confirm.

### SC-16 — p.23's risk answer is cited on the page that prints it (note text, 2026-12-10)

**Why this unit existed.** `NOT_COMPARED_DOMAINS["risks"]` said only that the risk register is not merged, and it
cited `p.22`. Measured by footer rather than remembered: the
Keep/Delete check boxes are printed on p.22 at corpus 15542-15544, under the `Page 22 of 61` footer at 15554,
while the risk sentence itself is the bullet at corpus **15563-15566** — "Mark the Keep reflection checkbox if
you want to keep a record of Risk data. Otherwise, Risk data for the Reflection project will be lost since Risks
data is not merged (the source project's Risk data remains unchanged)" — printed p.23 at 15563-15566, above
the `Page 23 of 61` footer at 15610. So the note both cited the wrong page
and served only one of the two answers that page gives: the second clause, that the reflection's own risk record
is lost unless the reflection is kept, was nowhere in the product. SC-16 is that correction and that clause, on
`line2/scenario-risk-record-p23-2026-12-10`, squash-merged as `c1c5e5b57`.

**What changed.** The `risks` entry of `NOT_COMPARED_DOMAINS` (`src/construction_pm/scenario_diff.py:111-116`) now
carries both halves and names p.23, with the measurement written next to it so the next sweep does not re-drift
it; the module-level bullet list in `src/construction_pm/scenario_merge.py:43` gained p.23 among the pages that
answer "what a merge does not do". No mechanism was added or removed: the note is still produced by the same
unsupported-domain walk, so a merge of a reflection that carries no risk data still says nothing about risks.

**What is pinned.** `tests/test_scenario_diff.py:812` asserts the note's wording *and* its page, so the citation
is enforced rather than trusted, and `tests/test_scenario_http_routes.py:549` is the served answer: the
`merge/preview` payload on the deployed composition has to carry the note with p.23 in it, because the preview is
where the operator reads it.

**Ownership boundary held.** `NOT_COMPARED_DOMAINS["resources"]` and the Comparisons grid's own claims were left
alone, as in SC-15. `docs/workspace/evidence/line3-audit-followup-2026-12-07/comparisons-live-witness.txt:40`
records the old string with the p.22 citation because that is what a live transcript on 2026-12-07 actually
showed; it is another line's evidence artifact and a record of a moment, so it stays as measured and this unit's
HTTP test is the fresh record. `grep -rn "risk register is not merged" tests/ apps/ src/ docs/` matched only
`scenario_diff.py`, that transcript, and a stale `__pycache__/*.pyc`.

**p.23's other clauses, stated rather than silently skipped.**

* "If you choose the Replace reflection option, the new reflection will be created with the same baselines that
  were in the original reflection" (15561-15562): Replace is refused in CUBI (DEC-003, pinned by
  `tests/test_scenario_merge.py:862`), so the clause has no reachable surface. It stays a refusal with a reason
  instead of an invented baseline copy.
* The XLSX cost-account display rule (15578-15586) belongs to the export surface, not to the scenario service;
  handed to the line that owns Comparisons, the way the p.24→p.25 drift was.
* "We suggest opening and scheduling the source project after merging changes into it" (15576-15577) is advice to
  the user, not a system rule, so it left this unit as the follow-up row SC-18 landed: the sentence is served
  after a successful merge, in both locales, and cited on p.23 — the page that prints it — instead of p.22.
* The Activity Owner / OBS-access flow (15590-15606) is the Contributor-module question already BLOCKED as
  DEC-016 awaiting the owner's A/B ruling; its OBS half is implemented and pinned by SC-13.

**Numbers.** Taken on the branch head (`bbc86334f`, after main `79b29e75d` was merged in — the shared file was
`tests/test_scenario_http_routes.py` only, and the merge was clean): `tests/test_scenario_diff.py` 35 passed in
5.34s; the p.23 HTTP witness 1 passed in 14.88s; `tests/test_scenario_merge.py tests/test_comparisons_api.py
tests/test_comparisons_production_composition.py -k "coverage or journal or catalogue or risk or preview or
unsupported or not_compared"` 8 passed / 91 deselected in 13.31s; `py_compile` clean on all four files; the 3.11
f-string hazard scan over `src/` and `tests/` returned 0 hits; bare LF = 0 in all four files (CRLF preserved
through the scripted edit). Total targeted: 44 passed / 0 failed.

CI on that same head: 8 check runs — `test (3.11)`, `test (3.12)`, `test (3.13)`, `typecheck (apps/web)`,
`typecheck (apps/client-sync)`, `typecheck (apps/desktop)`, `typecheck (apps/mobile)` and
`Vercel Preview Comments` — all **completed/success**. Unlike SC-15's run, the Vercel
leg was not rate-limited, and the production deployment reached Ready after the merge.

**Local numbers on the merged head (`c1c5e5b57`, 2026-12-10).**

| gate | result |
| --- | --- |
| `py -3 -m pytest tests/test_scenario_diff.py tests/test_scenario_http_routes.py::test_the_served_preview_answers_the_risk_question_from_printed_p23` | **36 passed / 0 failed** in 30.46s (`PYTHONPATH=src`, so this tree's `construction_pm` is the one loaded) |
| citations in `scenario_diff.py` | `G57535-02 p.23` × 1 (the served note), `p.23` × 2, `p.22` × 2 — both p.22 mentions are inside the measurement comment that explains why the note does **not** cite p.22 |
| line endings | bare LF = 0 |

### SC-17 — p.88's access-rights Note answers as a grant refusal, not a broken write (status refusal, 2026-12-10)

**Why this unit existed.** Help's "Define a what-if project" sheet is **printed p.88 of 93** — measured in the v26 corpus at lines
**6531-6542** (title 6531, the four steps ending at `4. Select What-If in the Status field.` = 6538) with the sheet's own closing
footer `Copyright … Page 88 of 93` at line **6565**. CUBI already answered the page's procedure in the page's own order:
`scenario_api.create_reflection` copies the project first and writes the audited status second, so the source is only ever read.
What it did not honour was the Note at **6541-6542** — "Changing a project's status requires the appropriate access rights." A
missing grant surfaced as `SCENARIO_STATUS_WRITE_FAILED`, which the HTTP table maps to **500**, so an operator without the grant
was told the write broke, and the interface echoed the server's English reason in every locale.

**What changed.** `_status_failure` (`src/construction_pm/scenario_api.py:683`) now splits the two answers: an `AuthorizationError`
becomes `SCENARIO_STATUS_WRITE_DENIED` with `access_rights_required=True` (`scenario_api.py:698-704`) and a real storage failure
keeps `SCENARIO_STATUS_WRITE_FAILED` with `access_rights_required=False` (`:712`); both name the `reflection_project_id` that is
left behind, because a reflection is a project and this repository has no project-delete path (DEC-003/DEC-004).
`src/construction_pm/http/scenario_routes.py:78` maps the denial to **403**, next to the `SCENARIO_MERGE_WRITE_DENIED` precedent,
and **500** stays reserved for the write that actually failed. The client gained one reason in the shared table —
`statusWriteDeniedReason` (`apps/web/src/scenario-merge-dialog.ts:256`), wired at `:319` — and `apps/web/src/main.ts` shows that
sentence for the *Create Reflection* command instead of the code-only line that said nothing about the created-but-unlinked project.

**What is pinned.** `tests/test_scenario_service.py:677` asserts the denial's classification and `:728` asserts that a storage
failure keeps the write-failure answer, so the split cannot quietly collapse back into one code;
`tests/test_scenario_http_routes.py:1073` is the served witness on the deployed composition — 403, the code, the message key, a
sentence containing "access rights", `details.access_rights_required is True`, the leftover project reading back over HTTP as
`404 SCENARIO_NOT_A_REFLECTION`, and the same create answering **201** once the staged seam is restored.
`tests/test_scenario_service.py:444` (`test_status_event_is_recorded_for_the_what_if_change`) is untouched and remains the control
that the ordinary mark succeeds — measured, not assumed: `create_project` writes the creator's owner row and
`permissions_for_access_level` grants an owner every permission, so this refusal is defence-in-depth under the real policy.
Nothing was weakened: the unit adds two service definitions, one HTTP witness and one client test.

**Numbers.** Targeted on the branch head before the main merge: `tests/test_scenario_service.py -k "what_if_mark or status_event"`
**3 passed / 38 deselected** in 27.40s; `tests/test_scenario_http_routes.py -k denied_what_if_mark` **1 passed / 19 deselected** in
37.09s; `npx tsx --test src/scenario-merge-dialog.test.ts` **22 tests / 22 pass / 0 fail**; bare LF = 0 in all seven touched files.
The full backend gate ran to its final number on that head: **7382 passed, 367 skipped, 0 failed, exit 0** in 4615.70s (1:16:55),
with `PYTHONPATH=src` so the tree under test is the one loaded.

**On the merged main.** `7ba38d5f1` was merged into the branch (shared file: `apps/web/src/main.ts`, clean), and the same gates were
re-run on that combined head: the scenario selection (`test_scenario_diff`, `test_scenario_http_routes`, `test_scenario_merge`,
`test_scenario_merge_concurrency`, `test_scenario_postgres_runs`, `test_scenario_service`, `test_scenario_source_links`) answered
**157 passed in 70.05s**, the three client scenario files answered **45 tests / 45 pass / 0 fail**, and `npm run typecheck` exited
**0**. CI on that same head: `test (3.11)`, `test (3.12)`, `test (3.13)`, `web`, and the four `typecheck` legs all
completed/success, plus the preview deployment. The unit squash-merged as `e069e732e`.
### SC-18 — p.23's post-merge advice reaches the operator, cited on the page that prints it (note text + notice, 2026-12-10)

**Why this unit existed.** SC-16 named this clause as the follow-up row it needed: the first bullet of the Note under "Merge the
changes" — "We suggest opening and scheduling the source project after merging changes into it" — is at corpus **15576-15577**,
above the sheet's own `Copyright … Page 23 of 61` footer at **15610**. Two defects met in that one sentence. `_next_actions`
printed it as `(G57535-02 p.22)`, while p.22's body is the After-merging check boxes (corpus 15540-15547, footer at 15554) and
never mentions scheduling — `grep -i "opening and scheduling"` over the v26 corpus returns exactly one line, 15576. And the answer
reached nobody: `next_actions` was typed, parsed and journalled, but `grep -rn "next_actions" apps/web/src` matched only the type,
the parser and the fixtures, because the dialog closed on success and nothing read the field. Help is explicit here, so the
owner's 2026-12-10 ruling does not gate it: it is implemented.

**What changed.** The citation is p.23, with the footer measurement written next to it so the next sweep does not re-drift it.
Each instruction now travels with a stable id: `OPEN_AND_SCHEDULE_SOURCE_ACTION` / `DELETE_LISTED_RECORDS_ACTION`
(`src/construction_pm/scenario_merge.py:123-124`) are paired with their sentences by `_next_action_keys` (`:2025`) and emitted in
both the preview answer (`:1639`) and the applied detail (`:2112`), same order and same length, so the journal row and the sentence
the operator was shown cannot drift apart afterwards. `MERGE_SERVICE_VERSION` stays `scenario-merge.v1`: the field is additive, and
the client reads its absence as "an older payload" rather than a broken one (`apps/web/src/scenario-api.ts:117` for the type,
`:405-408` for the parse rule, `:434-435` for the frozen output). One localized table on the client
(`apps/web/src/scenario-merge-dialog.ts:389`) serves both surfaces through `postMergeInstructions` (`:412`) and
`postMergeNotice` (`:434`), and `apps/web/src/main.ts:2386` puts that notice on the screen when a merge succeeds — the applied
answer (how many record operations, into which source project) followed by p.23's instruction, in the workspace's locale. An id the
table does not know keeps the service's own sentence, and a payload without ids is read from its sentences wholesale: an
instruction the product decided to give is never dropped because a localization is missing.

**What is pinned.** `tests/test_scenario_merge.py:884` pins the pair for the preview *and* the apply, forbids `p.22` in any served
instruction, and asserts the journalled row equals the answer on both lists; `:920` pins that a manual deletion extends both lists
in the same order. `tests/test_scenario_http_routes.py` extends the apply-route witness inside
`test_the_apply_route_merges_and_the_history_route_logs_it`, so a citation that drifts back to p.22 fails a **served** route rather
than only a unit call: `next_action_keys[0] == "open_and_schedule_source"`, `G57535-02 p.23` in the served sentence, no `p.22`, and
the journal row equal on both lists. On the client, `apps/web/src/scenario-api.test.ts:330` pins the additive parse in three
directions (ids parsed, absent ids → empty list, non-list refused as `INVALID_SCENARIO_RESPONSE`) and
`apps/web/src/scenario-merge-dialog.test.ts:482` pins both locales, the unknown-id fallback and the pre-id payload fallback. The
pre-existing pin — `tests/test_scenario_merge.py:968`, shifted only because this unit's two definitions were inserted above it —
was left as it is, and the two client fixtures gained the new field only because the type now carries it.

**Numbers.** On the branch head, before the main merge: `tests/test_scenario_merge.py -k "p23 or manual_deletion_extends"`
**2 passed / 44 deselected** in 47.45s; the apply-route witness **1 passed** in 46.08s on the deployed composition;
`npx tsx --test src/scenario-merge-dialog.test.ts src/scenario-api.test.ts` **33 tests / 33 pass / 0 fail**; `npm run typecheck`
exit **0**; `py_compile` clean on the three Python files with 0 hits on the 3.11 f-string hazard scan; bare LF = 0 in all nine
touched files; the Persian rows scanned clean for U+0640, U+06C0 and the CJK ranges.

**On the merged main.** `e069e732e` (SC-17) was merged into the branch, and `apps/web/src/main.ts` was the only conflicted file —
the import list, resolved as the union of the two helpers both units added. Re-measured on that combined head: the scenario
selection (`test_scenario_diff`, `test_scenario_http_routes`, `test_scenario_merge`, `test_scenario_merge_concurrency`,
`test_scenario_service`, `test_scenario_source_links`) answered **155 passed in 87.46s**, the three client scenario files answered
**47 tests / 47 pass / 0 fail**, and `npm run typecheck` exited **0**. CI on that head: `test (3.11)` 11m42s, `test (3.12)` 12m9s,
`test (3.13)` 12m41s, `web` 3m50s and the four `typecheck` legs — all completed/success. The unit squash-merged as `a1d79e80f`.

**What is not claimed.** The post-merge notice has a served HTTP witness and a pinned client witness, but **no page-level browser
record yet**: the Vercel deployment for this branch answered `Deployment rate limited — retry in 24 hours`, so the deployed-preview
half of the witness is owed on the next window and is not substituted with a local number. The scenario probe's merge scenarios
will carry it when that stage runs on this host.

### SC-20 — p.21's six identity fields, taken one at a time: one adds a record, five cannot (test witness, 2026-12-11)

**Why this unit existed.** The clause at corpus **15471-15478** — whose sheet closes with `Copyright … Page 21
of 61` at **15501** — promises that a change to Project ID, Activity ID, Resource ID, Role ID, Cost Account or
Price/Unit "will result in new entries being added to the source project". Line 2 had witnessed only the
Activity ID half of that sentence (the A1000/A1005 example), and the residual analysis of the 61-page chapter
left the other five unaccounted for. Reading them against the code showed three different situations, not one:
`activity_id` is excluded from the mergeable field set (`src/construction_pm/scenario_merge.py:216-218`), so a
rename can only travel the `activity.create` path and Help's two-record outcome is what the product does;
`cost_account_id` is an ordinary comparable column (`src/construction_pm/scenario_diff.py:155`) whose change
travels `activity.update` and rewrites the existing source row (`src/construction_pm/scenario_merge.py:972-983`);
and Resource ID, Role ID and Price/Unit key assignment and expense rows that the difference model never reads,
because `NOT_COMPARED_DOMAINS` hands those tables to the resource and cost surfaces
(`src/construction_pm/scenario_diff.py:105-119`). Project ID is excluded as the reflection's own identity
(`:184-198`, applied at `:779`).

**What changed.** Nothing in the product. The unit adds `tests/test_scenario_identity_fields.py`, which
measures the three situations instead of asserting the sentence: the Cost Account test runs a real reflection
edit, a real difference run and a real merge, then pins both the applied value and the fact that the source
activity ids stayed `A100` and `A110`; the assignment-fields test reads `resources` and `costs` out of the
**served** contract (`result["coverage"]["not_compared"]`) so the exclusion is stated by the payload rather
than by this log; the project test first proves the project band reports a field at all (the reflection's own
description) before asserting that `project_id` is never among them; and every module the file inspects is
pinned to the checked-out tree, because this host keeps `construction_pm` editable-installed from a second
clone and a namespace package would otherwise measure the wrong one.

**DEC-018** records the divergence with the same line references, and keeps Help's Activity ID behavior as
shipped rather than as an exception.

**Witness (measured on the committed head `f101773f0`).** `py -3 -m pytest tests/test_scenario_identity_fields.py` returned **5 pass records, 0 failures, 0 errors, 0 skips** in 15.889 s (junit `tests=5 failures=0 errors=0 skipped=0`, timestamp 2026-12-11T05:48:44.538129+03:30), from a clean worktree at that head. The five: `test_a_changed_cost_account_updates_the_source_activity_itself`, `test_the_activity_id_is_not_a_mergeable_field_at_all`, `test_resource_and_cost_rows_are_outside_the_difference_model`, `test_the_source_project_keeps_its_own_identity_after_a_merge`, `test_activity_master_has_no_column_for_the_p21_assignment_fields`. The Cost Account case is the measured half: after the merge the source still holds exactly `A100` and `A110`, with `A100.cost_account_id` carrying the reflection's new value, so no second record was added; the replay of the stored difference run reports the same row set as the live comparison. The branch then took current main `70f4ca32d` as a parent (`a6d7bdc3c`), because those 125 files include 5 server modules that this unit's tests import through the same package. On that combined tree the same file re-ran from a clean worktree: **5 pass records, 0 failures, 0 errors, 0 skips** in 10.727 s (junit `tests=5 failures=0 errors=0 skipped=0`, timestamp 2026-12-11T12:04:34.545540+03:30), and the scenario family whose helpers it borrows (`test_scenario_diff.py`, `test_scenario_merge.py`, `test_scenario_service.py`) ran with it: **127 records, 0 failures, 0 errors, 0 skips** in 24.703 s. Neither run relies on the installed package: with `PYTHONPATH` pointed at this clone the interpreter resolves `construction_pm.privilege_gates` to `C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc20\src\construction_pm\privilege_gates.py` and, measured in the same command, without it the same interpreter resolves the module to `C:\Users\SAAM FF\Documents\GitHub\consttruction-pm-platform\src\construction_pm\privilege_gates.py` — a second clone. None of main's 125 files touches anything this branch touches (intersection 0), so the merge moves no line the five records assert on.

**What is not claimed.** No browser record: the clause describes data behavior, and the register's p.21 grid
rows already have their page witness from SC-10 and SC-19. The Cost Account half stays a documented divergence
until the cost surface itself grows reflection semantics — this unit does not implement a second activity for
a reclassified cost, and the reason is costed in DEC-018 rather than left implicit.


### SC-21 — the default-marked clause prints on p.22 of 61, the Copy column on p.20 (citation sweep, 2026-12-11)

**Why this unit exists.** SC-20's quote check re-ran `audit-help-citations2.py` and three citation/quote pairs still
disagreed on current main. All three share one shape: the sentence *"By default, if there are any activities with
changes, all activity check boxes will be marked"* is cited across this surface as `p.21` (and once as `p.20`),
and the Copy-Baselines sentence as `p.19`. SC-14 applied a footer measurement to the `p.24`→`p.25` drift; this unit
applies the same method to the selection and creation citations, and to the one place that names a dialog the Help
never names.

**The measured authority.** In `docs/reference/help/engineering-v26/pages.txt` the `Page 21 of 61` footer sits at
line **15501** and the `Page 22 of 61` footer at **15554**, so the Note bullet at **15508-15509** — the sentence
above, quoted verbatim by the tests, the modules and the dialog — is printed p.22 at 15508-15509, not `p.21`. The genuinely-p.21
sentences stay p.21 and were not touched: *"check boxes appear in the Merge column for activity rows"*
(**15492-15493**) and *"You will also need superuser access to the source project"* (**15468**). The `Page 20 of 61`
footer is at **15450** and the `Page 19 of 61` footer at **15392**, so the Create-Reflection procedure with
*"mark checkbox(s) in the Copy column of the Copy Baselines dialog box"* (**15418-15424**, the phrase at **15423**)
is printed **p.20** at 15418-15424, while p.19 holds *"A reflection is a copy of a project"* (15355) and the
five-step workflow (15376-15380) — which is why the ranges *`p.19-20`* elsewhere are correct and stayed. The CSH
wording *"Since all check boxes are selected by default"* is printed p.113 of 187 at 33857, under the
`Page 113 of 187` footer at **33896**.

**What moved.** 24 rules across 10 files (19 in this pass, 5 in the completeness pass below): `tests/test_scenario_merge.py:270,274`, `tests/test_scenario_diff.py:675,909`,
`tests/test_scenario_service.py:538`, `src/construction_pm/scenario_merge.py:19,1078`, `src/construction_pm/scenario_diff.py:253`,
`src/construction_pm/scenario_api.py:22,96`, `apps/web/src/scenario-merge-dialog.ts:7,99`,
`apps/web/src/scenario-merge-dialog.test.ts:111`, `apps/web/e2e/projects-scenario-e2e.mjs:713,1214,1289`, and
`docs/audit/fix-log-scenario.md:275,537,729`. Every one is a comment, a docstring, prose, one test **name**, and two
probe **assertion labels**. `test_scenario_diff.py:909` also lost a term the Help does not print: it cited
*"Preview Differences"*, which appears nowhere in the corpus; the dialog is the *Preview Changes to Project* dialog
(corpus 15432).

**What was checked and deliberately left alone.** `scenario_merge.py:203,207,763,818` are **served** strings and their
pages measure correct — p.113 for the manual-deletion reason, p.21 (15492-15493) with p.112 for the band-without-a-check-box
reason (p.112 is where the CSH *Preview Changes to Project* entry opens, 33836; the banding sentence it paraphrases is
printed on p.113, and rewriting a served string is a behavior change this unit refuses to make without a witness), p.21 (15466-15470) with p.25 for the superuser and Exclusive-mode refusals — so this sweep changes no payload
text and needs no new browser record. The refusal sentence *"if there are any changes to merge"* exists on both p.20
(15435) and p.21 (15486), so citing p.21 there is right, not drift. `apps/web/src/workspace-administration.ts:4459`
and the `p.21 step 4` / `p.22 step 2` comments in the financial-period files belong to a different chapter and a
different page band; they are outside this line's scenario surface and were not touched.

**Gates measured.**

| gate | result |
| --- | --- |
| behavior guard (`apply-sweep.py`) | 19/19 rules matched exactly once; the six touched Python files are **AST-identical with docstrings removed**, so no executable line, string literal or assertion moved; all ten files are uniform in both views: 10/10 committed blobs are bare-LF with no CRLF, 10/10 working copies are CRLF with no bare LF (this checkout runs `core.autocrlf=true`), and the sweep left no mixed-ending file |
| removed-line scan (`git diff -U0 24a3e277c..1bc029b6e`, all nine code files) | with a pattern that also counts `test(` and `it(`, the sweep removes **1** line and adds **1**: `apps/web/src/scenario-merge-dialog.test.ts`'s `test("p.21 default: every mergeable activity check box is ma…` becomes `test("p.22 default: every mergeable activity check box is ma…`. That is the `test-name` rule in *What moved*, and the body of the test is untouched; the two probe assertion labels moved the same way, page token only. The Python-only pattern the sweep used (`assert`/`raise`/`expect`/`def test_`) reports **0**, which is why the pattern is stated with the number. |
| corpus check (`verify-citations.py`) | **14 rules, 0 failures** — each phrase found at the stated corpus line and the sheet's own footer there is the cited page (9 rules at the first pass, 14 after the completeness pass) |
| `audit-help-citations2.py` on this tree | `verified_pairs=14, agreeing=14, disagreeing=0` with this row in the tree (11/11/0 over the code files alone, measured before the append; the same script on main reports 10/7/3) |
| `py -3 -m pytest -q --collect-only` on the three touched test files | **122 tests collected**, with `construction_pm.scenario_merge/.scenario_diff/.scenario_api` resolving inside this worktree's `src/` |
| full backend suite, `web` leg, typecheck | GitHub CI on this PR's head — recorded in the PR when the legs land; the base head this branch was cut from is 24a3e277c |
| completeness pass (`enumerate-cites.py` then `apply-sweep2.py`) | 466 `p.NN` cites enumerated over 33 files: 95 quote-checkable and measured against their own footers, 22 flagged and every one inspected by hand, 5 corrected; `verify-citations.py` **14 rules, 0 failures**; `audit-help-citations2.py` **14/14/0**; collect-only still **122 tests** |
| completeness pass re-run on the merged tree (`1bc029b6e`) | the same checker over the same 33 files: **477 cites** — 99 AGREE, 25 DISAGREE, 171 NO-QUOTE, 182 NOT-IN-CORPUS — against 466 at c9c8e00e8 (95/22/167/182). The 11 added cites and the 3 added disagreements are this row's own prose: it names the old wrong pages while explaining the correction, which is the class the row already discharges below. `verify-citations.py` on this tree still reports **14 rules, 0 failures**, and the three touched test files were **executed** here, not merely collected: **122 records, 0 failures, 0 errors, 0 skips in 22.76 s** (junit `sc21-pytest-combined.xml`, timestamp 2026-12-11T12:15:53.892752+03:30), with `construction_pm.scenario_merge` resolving inside this worktree's `src/`. |

**Completeness pass.** The 19 rules above are the sites one narrow checker could see, so the sweep was re-run
against the whole surface instead of against that checker: every `p.NN` token in 33 scenario files was
enumerated, the Help phrase nearest each one was located in `pages.txt`, and the printed page was taken from the
sheet's own closing footer. Two things came out of it. The first is a second class of error the checker cannot
represent: the CSH entry *Preview Changes to Project dialog box* **opens** on p.112 of 187 (corpus 33836-33838,
`Page 112 of 187` footer at 33843), but every field description quoted on this line — "if any changes have been
made to a project or WBS, these will also be displayed in their respective banding" (33852-33854) and "Select
All: Marks all check boxes" (33855-33858) — sits after that footer, on **p.113** (footer at 33896). Five cites
said p.112 while quoting p.113 text, all of them prose: `scenario_diff.py:776,1322` and
`test_scenario_diff.py:553,618,645`; `apply-sweep2.py` rewrote them under the same AST-identical and CRLF guards,
and on the code surface the re-enumeration returns no p.112 disagreement: the only three p.112 cites left in code are `src/construction_pm/scenario_diff.py:777`, `src/construction_pm/scenario_merge.py:207`, `tests/test_scenario_http_routes.py:527`, and the checker files all three as NOT-IN-CORPUS (no Help sentence in its window), not as a wrong page. Over the log the same run does report three p.112 DISAGREE lines, all of them inside this row's *Completeness pass* paragraph quoting the old page to explain the correction — so the sentence that used to sit here, that the re-enumeration returns no p.112 disagreement, was measured before this row existed and became false when the row landed. It is replaced by what the run prints.

The second result is negative and belongs on the record: 22 remaining flags were read line by line and
none is a defect. Six are historical prose that quotes the *old* wrong page to explain the correction
(`scenario_merge.py:2010,2011`, `test_scenario_merge.py:891`, fix-log 1085/1156 and the SC-21 row itself);
four are the checker pairing a cite with a different sentence in the same window (p.22 for the baseline copy at
15534-15536, p.25 for the superuser FAQ at 15687, p.21 for the identity-change note at 15466-15470, p.20 for the
print-preview steps at 15437-15440 — all measured and correct); the rest are ranges, `pp.22-23`, and page
mentions that carry no quoted Help sentence. Not one of them was silently accepted: each is named here with the
corpus line that decides it.

### SC-22 — every cite is paired with its own sentence, or with the corpus line it names (checker + controls, 2026-12-13)

**Why this unit exists.** SC-21 ended with 22 flags that a person had read and cleared, and it named four sites
where the checker attached one window's sentence to a cite belonging to another:
`src/construction_pm/scenario_merge.py:1315`, `:1993`, `tests/test_scenario_merge.py:1279`,
`apps/web/e2e/projects-scenario-e2e.mjs:1554`. A hand-cleared list is an adjudication, not a mechanism: the next
unit inherits it as folklore. This unit gives the pairing a rule, and proves the rule can still condemn. A checker
that reports fewer disagreements after being loosened has been loosened, not corrected, so the claim here is
measured against v2's own rule run over the same tree in the same process.

**What v2 could not see.** Its pairing was positional: one phrase, the first found in a nine-line window, judged
against every page cite in that window. Its agreement test was monotone in the page number —
`p_ <= cited <= max(p_, cited_to) and p_ <= cited_to or cited <= p_ <= cited_to` is satisfied by any cite numbered
*above* the phrase's own page — and running that repair alone with v2's pairing kept (the `v2r` pass) moves
DISAGREE from 29 to 52: 23 cites were passing arithmetic no cite can fail. And a quote opened on one comment line
and closed on the next did not exist for a per-line regex, which is the shape of
`tests/test_scenario_merge.py:1278-1279`.

**What v3 does.** A candidate order per cite (a quote on the cite's own line after it, then before it, then within
two lines below, then above) instead of one window phrase shared by all. `ANCHOR-AGREE` / `ANCHOR-DISAGREE` /
`ANCHOR-OUTSIDE`: where a cite names a line of `pages.txt`, the sheet's own footer decides it, and an anchor
outranks a quotation because it is a direct claim about the file rather than a sentence that may be printed twice;
this is how `src/construction_pm/scenario_diff.py:777` was finally verified, its p.112 resting on the line at
33836 and not on any neighbouring prose. `GROUP`, keyed on the *quotation* a set of cites reached — the same
open-quote/close-quote pair, not the same sentence text — so the bullet that heads "(p.113, p.22, p.23, p.25)"
over one quote reports its supported member as owner and the rest as grouped, and a correct paragraph three
hundred lines away cannot excuse a wrong page. A booklet hint read from the cite's own line, after the cite, so a
neighbour's footer cannot scope it. Quote records taken from the comment-marker-stripped join of the file, so a
sentence wrapped across comment lines is one phrase.

**The measured census.** `census.txt` in `docs/workspace/evidence/sc22-citation-pairing-2026-12-13`:
34 files, 494 cites, 26 backticked page strings read as mentions and skipped. v2: AGREE 93,
DISAGREE 29, OTHER-DOC 4. v3: NO-QUOTE 217, NOT-IN-CORPUS 148, AGREE 59, ANCHOR-AGREE 34, GROUP 25, DISAGREE 11,
and zero OTHER-DOC, zero AMBIGUOUS, zero ANCHOR-OUTSIDE. 86 of the 494 cites that both rules judge change class
between them, and the per-cite table is in the same file. ANCHOR-AGREE is 34 and not the 32 an earlier draft of
this entry wrote: one row comes from `ANCHOR` now reading the bare keyword form (`at line 15665`, `corpus 15542`)
beside the parenthesised one, which running the previously committed checker and this one side by side over the same
tree shows moves exactly that row — line 451 above, whose `p.25` rests on "duplicate resources at line 15690",
which reads `NOT-IN-CORPUS` under the previous checker and `ANCHOR-AGREE` under this one — and
the other comes from a claim this entry makes about line 1048, verified the same run it was written in.
The four
sites SC-21 cleared by hand now clear by rule: `scenario_merge.py:47` reports AGREE on p.113 at 33870 and GROUP on
the other three with that cite as owner; `test_scenario_merge.py:1279` reports AGREE on p.25 at 15687 through the
wrapped sentence and GROUP on p.21; `scenario_merge.py:1315` and `:1993` report NOT-IN-CORPUS, because the string
beside each cite is the dialog's own label and a runtime note rather than Help text — the checker declines instead
of guessing, and those two page claims remain verified only by SC-21's footer measurement at 15534;
`projects-scenario-e2e.mjs:1554` reports GROUP with the p.113 menu cite as owner. Two cites v2 could not judge at
all are now verified by their footers: `tests/test_scenario_diff.py:823` reads ANCHOR-AGREE on p.22 at (15542,
15544), and `scenario_diff.py:776` reads ANCHOR-AGREE on p.113 at 33852-33854.

**What v4 adds, and what it refuses.** v3 asks a single line who owns an anchor, so a cite whose notation wraps
gets "nobody". The population was counted before the rule moved (`probe-anchor-gap.py`, output in the evidence
folder): of the 494 cites, 34 find their anchor on their own line, 24 have one that ownership refuses, 41 sit under
an anchor on an earlier line of the same paragraph, 40 under one on a later line, and 1 has the anchor's own text
cut by the break. v4 re-asks the ownership question over the cite's line plus the one line immediately after it,
and only in that direction. Reading the previous line was built and withdrawn: it moved 26 rows where the
forward-only rule moves 14, and four of the extra ones were verdicts this log had already read at the sheet —
among them the footer measurement at line 968 and the cite at `apps/web/src/scenario-merge-dialog.ts:384`. Five
guards decide whether a following line's notation may testify, each one earned by a row that produced a false
verdict without it: the neighbour must not open a new structural element (a bullet, a heading, a table row, or a
numbered item); no full stop, colon, semicolon or exclamation may close the cite's sentence before the anchor is
reached; an anchor that the break cuts is repaired only when it still opens with its keyword; a copula between the
anchor and a later cite makes the anchor that cite's predicate; and a `Page N of M` footer phrase in the gap is
that footer's own measurement. On this tree v4 moves 14 of the 494 cites and every one lands in ANCHOR-AGREE —
AGREE 56, ANCHOR-AGREE 48, GROUP 23, DISAGREE 10, NOT-IN-CORPUS 144, NO-QUOTE 213 — so no row v3 passed is talked
out of it, and nothing new turns red. Two of the 14 are the shape this entry called the next checker unit's queue:
`src/construction_pm/scenario_diff.py:112` ends its line at the word "(corpus" and prints "15542, 15544)" on the
next, and line 1048's live p.22 rests on the "corpus 15542" the wrap carries down. The cost is named rather than
buried: the same copula guard refuses line 459's `p.24` a witness it genuinely has, because there the notation is
written "is at line 15690 = p.25" — the anchor is the predicate of the page that follows it, and taking it for the
page above convicts a correct line. That row keeps the verdict v3 gives it instead of earning one v4 has not.

**The ten rows that remain, read.** Every one is inside this log; no source, test or e2e file disagrees with
the sheet. Two classes account for them, and both were read at the sheet rather than argued. Eight rows are narration that
quotes a page the surface *used* to cite: `:974` (two rows) says content "genuinely p.24" beside a sentence the
sheet prints on p.25 at 15684; `:1048` (one row) opens the SC-16 paragraph by quoting the wrong page that unit
moved; `:1245` and `:1246` (five rows) list the
pages the selection sentence was cited on before it was measured, and that sentence sits at 15508, printed p.22.
The other two rows are the log's own evidence sitting further back than one line: `:1257` cites p.20 for a
procedure whose footer sentence ("the `Page 20 of 61` footer is at **15450**") closes two lines earlier, and
`:1258` does the same with a
*`p.19-20`* range and a CSH wording the sheet prints under the footer at 33896. `:1048`'s live claim used to be the
third of that class — its line ended at the word "corpus" and printed `15542, 15544` on the next — and v4 now reads
it from the line the wrap carries it onto. Both remaining classes are the
checker refusing to believe prose it cannot reach, not
a wrong page: each of those footers was re-read from the sheet this round — 15355 and 15392 print p.19, 15418 and
15450 print p.20, 15501 prints p.21, 15508 and 15554 print p.22, 15684 prints p.25, 33857 and 33896 sit under
Page 113 of 187 — and none of them is quoted from the row below it. The two artifact classes this entry handed to
the next checker unit were an anchor whose keyword wraps, which v4 now reads, and an anchor that sits on an earlier
line of the same paragraph, which v4 refuses on purpose: measured over the 494, 41 cites sit under an earlier
anchor and the shape is overwhelmingly a footer measurement the sentence argues *from*, so adopting it would
re-open rows that were read at the sheet.

**The convention that keeps the log out of its own counts.** A page string in backticks is a *mention*: the log
tabulates `p.23` — 2 the way it tabulates any other string, and the scanner skips it. A page in prose is a *claim*
and must be able to reach its own evidence, which means writing the corpus line on the same line as the cite, as
in "p.22 at 15508". This row is written to that rule, and the census above was taken with this row in the file.

**Verification.** Nothing outside `docs/` changed: no product code, no test, no corpus byte, and no existing fix-log
line was edited. The checker runs beside two gates in the same evidence folder. `check-pairing-controls.py` plants
sentences in a fixture corpus at known lines under known footers and pins the single verdict each of 31 synthetic
cites must earn — under `v3` and again under `v4`, so 62 verdicts, 62 passed, 0 failed, and each case is judged on
its own row rather than on whether a class appears somewhere in the file. Nine cases demand a condemnation under
`v3`, and ten more cover the window itself under both rules: three shapes v4 must adopt, seven it must refuse, so
the widening cannot be an excuse to pass everything. `check-controls-mutation.py` then removes one rule
from the checker at a time and requires that a control goes red: 17 of 17 rules are load-bearing, including the
off-by-one column in the position map, which no short fixture can see and only the three-hundred-line case catches,
and the five window guards v4 added. Outputs are `controls.txt` and `mutation.txt`; the two probes that measured
the population before the rule moved are `probe-anchor-gap.py` and `probe-row-trace.py`, and they resolve the
checkout from their own path so they run from the folder they are stored in. The claim that the widened keyword
moves exactly one row is itself gated, not asserted: `check-anchor-widening.py` extracts the checker from `082069f41`
out of git, runs both over this tree, and exits non-zero unless one and only one row moves and it is the row named
above (`check-anchor-widening.out`). Every artifact above was then re-run
after `origin/main` was merged into this branch and came back byte for byte, so the tallies are the merged tree's
and not a pre-merge snapshot; the merge brought no file this census scans into scope and moved no cite.

### SC-23 — four clauses no unit claimed: the reflection's name, the job service, the grouping correspondence, and Cancel (pins, 2026-12-14)

**Why this unit exists.** Reading the reflections chapter clause by clause against the tree, four clauses had
no cite pointing at them from anywhere: the naming rule of "Create a Reflection" (p.19, corpus 15383-15385),
the job-service note printed under it (p.20, corpus 15411-15414), the Subject Area grouping's correspondence
note (p.22, corpus 15510-15513), and the Cancel clause of "Merge the changes" (p.23, corpus 15570-15571).
Everything else in the chapter is already claimed and pinned — the After-merging refusal, the `.xer` refusal,
the superuser and checked-out and Exclusive-mode rules, the two Group Changes By orders, the default-marked
note, Select All and Clear All, and the server-side promise that a preview writes nothing. This unit claims
the four, with pins that run in CI, and names the two places where the product and the sheet do not read the
same: DEC-019 and DEC-020 in `SCENARIO_SERVICE_DECISION_REGISTER.md`, both DOCUMENTED DIVERGENCE, both
BLOCKED on the owner's ruling with both options costed, neither treated as decided.

**The name: kept whole, with an increment appended (p.19, corpus 15383-15385).** Help prints, under "Create a
Reflection": "The reflection you create will have the same name as the source project with an incremental
number appended to it." Three reflections of Tower Block A created in one session therefore have to read
"Tower Block A - Reflection 1", "Tower Block A - Reflection 2" and "Tower Block A - Reflection 3": the source
name survives whole and the increment distinguishes them, which is the clause's own two halves. The suffix's
exact wording is where the sheet and the product stop agreeing — the clause names an appended number, the
product appends the word "Reflection" in front of it — and that gap is DEC-019, costed both ways, blocked on
the owner. The pin (`test_p19s_naming_rule_keeps_the_source_name_and_appends_an_increment`,
`tests/test_scenario_service.py`) asserts three creations in one session and their derived identities
(`-R1`, `-R2`, `-R3`), so the keep half and the increment half are both load-bearing in CI, and the suffix
wording is asserted as the product's own behaviour while DEC-019 is blocked.

**The job service: an EPPM-scoped note, recorded out of scope (p.20, corpus 15411-15414).** The sheet prints, under the same procedure, a note that begins "When connected to a P6 EPPM
database:" and goes on: "P6 Professional uses a job service to create the reflection", so the user "can carry
on working while the reflection is created in the background", and "To see the progress of the job, choose
Tools, Job Status." CUBI's `create_reflection` is synchronous: the call returns the finished reflection or an
error, there is no background creation, and the product has no Job Status surface to point at. That is the
mode the note excludes by its own first words — the Professional-against-Professional case, where the
reflection is created while the user waits — so no behaviour is missing and no test is added. The clause is
claimed here as a scope record rather than a pin: the note is answered by the architecture it is scoped
outside of, and inventing a job-service mock to pin an EPPM promise would be a test of nothing this product
does.

**The grouping correspondence: one mark state, two orders (p.22, corpus 15510-15513).** The sheet's note says
"Marking or clearing an activity check box in the Activity grouping has a corresponding affect in the Subject
Area grouping even though the check boxes are not available." — "affect" is the sheet's own spelling. The
correspondence half is an invariant of the dialog's state and is now pinned: a clear made while the Subject
Area radio button is marked reads back unchanged when the order switches to Activity, a mark made under
Activity survives the switch back, and a clear under either grouping clears the other (the pin titled
`p.22's correspondence: a mark made under one grouping carries to the other`, in
`apps/web/src/scenario-merge-dialog.test.ts`). The availability half is where the sheet and the product
diverge: the note says the
check boxes are not available outside the Activity grouping, while SC-10's pin gives every activity in the
group its own box under both groupings. That gap is DEC-020, costed both ways — keeping the boxes costs the
letter of the sentence, taking the boxes away costs SC-10's pin, which this unit will not weaken — and it is
BLOCKED on the owner's ruling.

**Cancel: the clause is a promise about writes (p.23, corpus 15570-15571).** Under "Merge the changes" the
sheet prints: "If for whatever reason, you decide not to merge the changes in the Reflection into the Source
project, click Cancel and no changes will be made to the source project." The clause names its control and
promises no write follows it, so the pin is a write detector, not a label check: the dialog is mounted over a
fake document (the same shape `mountHost()` builds in `workspace-remote-exchange.test.ts`, extended to the
global `document` and the dialog element), the real `ScenarioClient` sits over a recording transport, and a
click on the footer's `data-scenario-action="cancel"` button — Help's own "Cancel" label in the English
footer, "لغو" in the Persian one — must leave the recording transport with zero calls while the dialog comes
off the screen and `onClosed` fires exactly once. The negative is worth its zero only if the detector can go
red, so the control test clicks the primary button in the same harness and requires exactly one POST, to
`/api/projects/preview-rps-01-R1/scenario/merge`; without that control a detector that could not observe
writes would pass the Cancel pin forever.

**An instrument finding, measured and left unfixed here: the checker's quotes are line-ending-sensitive at
both edges.** The SC-22 census recorded two rows at `docs/audit/fix-log-scenario.md:1048` as DISAGREE; on
this branch's fresh checkout those two rows read NO-QUOTE, and the cause is not content but line endings. The
blob in git is LF; this host checks out with `core.autocrlf=true`, so every fresh worktree reads the file
CRLF, and `quote_records` keeps the carriage returns inside quote content while the quote regex caps that
content at 220 characters. The quote those rows rest on is 219 characters of text; the two embedded carriage
returns make it 221, the record drops, and the cites fall back to NO-QUOTE because the per-line fallback
cannot see a wrapped quote. Normalizing CRLF to LF on read restores the record and the two DISAGREE verdicts,
byte for byte. The same seam cuts the other way: in `apps/web/src/scenario-difference-report.ts` two short
quotes (24 and 25 characters counting their carriage returns) fail the quote regex's 25-character floor once
the returns stop counting, their marks re-pair with the quotes behind them, and a cascade of over-long
dropped matches eats the record the `p.114` cite at `:702` rests on — so that cite reads AGREE only on a CRLF
checkout and NO-QUOTE on the blob's own bytes. Three rows move between the two reads, exactly those, and no
others (measured row by row over the whole census). This unit's census is therefore taken with reads
normalized to LF — the bytes git stores and Linux CI runs — and the difference against SC-22's committed
census is stated in the evidence folder rather than absorbed: this unit's new anchor rows arrive, and the
one AGREE that only CRLF produced is withdrawn as contaminated. The checker itself is SC-22's committed
artifact and its widening gate compares two checker blobs over one tree; changing the read here would make
that gate compare two read modes instead of one rule, so the fix is left to a tooling unit with both seams
named.

**Verification (measured on this tree, 2026-12-14).** The scenario family — `tests/test_scenario_diff.py`,
`tests/test_scenario_http_routes.py`, `tests/test_scenario_identity_fields.py`, `tests/test_scenario_merge.py`,
`tests/test_scenario_merge_concurrency.py`, `tests/test_scenario_postgres_runs.py`,
`tests/test_scenario_source_links.py`, `tests/test_scenario_service.py` — passes 165 tests in 93.86 s. The
dialog pin's file passes 26 tests under `tsx --test`, `tsc --noEmit` is clean, and the full client suite runs
green end to end: `tsc -p tsconfig.test.json` clean, `tsx --test src/*.test.ts` 2143 passed and 0 failed in
196.5 s, `node --test preview-server.test.mjs` 16 passed in 2.0 s — the same legs CI's `typecheck (apps/web)`
runs. The checker gates over this tree: the widening gate sees 505 rows under both the previous checker blob
and the working copy and moves exactly one row, the SC-22 row at `docs/audit/fix-log-scenario.md:451`; the
pairing controls pass 31 of 31; the mutation gate detects all 17 mutants. The census
(`docs/workspace/evidence/sc23-unclaimed-clauses-2026-12-14/census.py`, reads normalized to the blob's LF)
counts 505 cites with 28 code-span mentions skipped, and against SC-22's committed census the delta is
exactly this unit: eleven new anchor-agree rows — the four clause claims of this entry, each cited from its
summary line and its section heading, the two dialog pin titles, and the service test's naming docstring —
and the one AGREE the CRLF read produced is withdrawn as contaminated, that cite landing NO-QUOTE on the
blob bytes where it now sits. GROUP 25, DISAGREE 11 and NOT-IN-CORPUS 148 are unchanged row for row; the
rows that change verdict between raw and normalized reads are exactly the three named in census.txt section
2. The byte-level proof of the line-ending hazard is `crlf-read-hazard.txt` beside the census.

### SC-24 — the checker reads the blob: CRLF normalized on read, and the widening gate fed identical bytes (tooling, 2026-12-14)

**Why this unit exists.** SC-23's instrument finding named the hazard and deferred the fix: the checker read
checkout bytes, the quote regex counts carriage returns inside quote content, and on a `core.autocrlf=true`
host three rows flipped verdict between the git blob's text and the smudged checkout's. The fix was left to a
tooling unit that could re-baseline the widening gate deliberately. This is that unit.

**The patch.** `enumerate-cites3.py` now reads through one helper, `read_text`, at both of its read sites — the
corpus index and the per-file scan — and `read_text` flattens CRLF to LF before decode. The bytes git stores
are LF and Linux CI runs those bytes; after this patch every host reads that same text. Nothing in the judge
rules moved: the anchor widening, the pairing, the quote regex are exactly SC-22's.

**The widening gate, re-baselined on purpose.** `check-anchor-widening.py` compares the previous checker (git
blob `082069f41`) against the working copy over one tree and asserts the rule delta is exactly one row. With
the working copy now normalizing its own reads and the previous checker not, a CRLF checkout would have shown
the three read-sensitive rows as fake rule differences while an LF host showed none — the gate would have
become checkout-dependent. The gate therefore feeds the previous checker the same normalized bytes before the
comparison, so the claim under test stays the judge rule and nothing else. The assertion is unchanged: the
same one row at `docs/audit/fix-log-scenario.md:451`, the SC-22 widening. This is the deliberate re-baseline
SC-23's hazard note reserved for a tooling unit, written down here with its mechanism.

**The control that can go red.** `check-read-normalization.py` builds two copies of the scanned surface — one
with pure LF bytes and one with pure CRLF bytes — and requires the fixed checker's verdicts to be identical
across them. Its negative half restores the pre-fix read and requires exactly the three hazard-note rows to
move: the `p.114` cite at `apps/web/src/scenario-difference-report.ts:702` and the two `p.22` cites at
`docs/audit/fix-log-scenario.md:1048`. A control that could not observe the hazard would pass forever, so the
red half is part of the assertion.

**Measured on this tree (2026-12-14).** The control: 0 rows move between the LF and CRLF copies under the fix,
and exactly 3 under the restored read, named above. The widening gate: 505 rows under both checkers and
exactly one moving row. The pairing controls: 31 of 31. The mutation gate: all 17 mutants detected, no
leftovers. The census over this tree, run with the SC-23 tree as the baseline argument (the runner's section 1
header names its original comparison; the baseline is the argument): 0 rows differ from the SC-23 tree under
one rule — the patch changed no verdict on the blob's bytes — and 0 rows now change verdict between raw and
normalized reads, which is the hazard closed. The SC-22 count delta in section 3 is SC-23's, unchanged.

**What this unit does not do.** It does not restate any claim row: the census population is SC-23's exactly.
SC-23's committed `census.txt` stays the artifact of its own tree and checker state, hazard comparison
included; the census beside this entry is the post-fix state. The corpus, the controls fixture, and every
unit's pins are untouched.

### SC-25 — the sheet over the memory: four measured page drifts in code, and a corpus band for every surviving claim (audit, 2026-12-14)

**Why this unit exists.** SC-09 recorded an off-by-one and deliberately left it for "the next unit that touches that
file": the merge module citing `p.24` for sentences the v26 sheet prints on `p.25`. SC-22, SC-23 and SC-24 each
re-counted the census, saw the same eleven DISAGREE rows in the audit log, and carried them forward untouched,
because each row asserts a page an earlier unit remembered rather than one its own code depends on. Nothing read the
code's page claims at all. This unit measures both populations against the sheet's own `Page N of M` footers and
corrects what the measurement convicts.

**The blind spot, counted before it is fixed.** `docs/workspace/evidence/sc25-citation-page-truth-2026-12-14/audit-code-cites.py`
runs SC-22's committed checker (blob `44f19d28`, verified identical in both trees) over the base tree `25f96e7ee`:
34 files, 505 cites, 361 of them in `.py`/`.ts`/`.mjs`. Of those 361 code cites, the number the checker convicts is
zero — no DISAGREE, no ANCHOR-DISAGREE, no AMBIGUOUS — and 288 sit in NO-QUOTE or NOT-IN-CORPUS. The cause is
structural, not careless writing: a comment that names a Help sentence in its own words pairs with nothing, so the
checker never reaches a page comparison, and a wrong page in a source comment cannot redden any gate.

**Pass 2 replaces curation with a measurement.** Fifteen code sites are recorded as (file, a marker inside the
comment, the Help sentence the comment is talking about); the script reads the page the comment cites from the
comment's own bytes and the page the sentence prints from the footers. On the base tree it reports four drifts and
eleven claims that are right but unrepeatable. The four are `src/construction_pm/scenario_merge.py:380`, `:2136`,
`:2250` and `apps/web/src/scenario-merge-dialog.ts:692`; each cited `p.24`, and the sentences they name print p.25 at corpus 15673-15680 (the hide
reasons), p.25 at 15689-15691 (the duplicate-record answer) and p.25 at 15698-15699 (the scheduling dates). Each correction carries its band on the same physical line as its cite, which is the pairing contract
`anchor_for` enforces, so the site is guarded from this commit on. On the patched tree the same table reports 14 OK
and one UNANCHORED, and that one is a decision rather than an oversight: `DUPLICATE_REASON` at
`src/construction_pm/scenario_merge.py:210` is an operator-visible refusal string, and an internal corpus line number
does not belong inside a warning a user reads.

**Pass 3 needs no table.** Every code line whose cite sits beside a quotation of twenty characters or more is
resolved against the corpus and paired with the preceding cite. Seven such fragments exist in the blind population,
four resolve to a printed sentence, three are paraphrases that name no sentence, and the drifting count is zero in
both trees — so the refusal clause strings the surface shows an operator (for example the EPS-node create rule at
corpus 15657-15658 and the Exclusive-mode rule at 15685-15686) agree with the pages they claim.

**The audit log's asserted pages get bands; its reported wrong pages become mentions.** Five regions carried
assertive page claims with no repeatable measurement: the SC-14 authority paragraph, which said the
`has been checked out` answer was `p.24` when both answers print p.25 at 15684-15687; the SC-16 paragraph, which
reported the risk sentence as `p.22` when that bullet prints p.23 at 15563-15566; and three SC-21 paragraphs, whose
default-checkbox sentence prints p.22 at 15508-15509, whose reflection-default sentence prints p.20 at 15418-15424,
and whose Clear-All wording prints p.113 of 187 at 33857. The rule applied is the one the checker can execute: a
page this unit asserts is written as cite-then-band on one line, and a page an earlier unit got wrong is written as a
mention inside backticks, because `in_code_span` skips quoted code spans in markdown — the sentence still names the
old number for the reader, and stops testifying for it. In the `.py` and `.ts` files backticks protect nothing, which
is why the code corrections carry bands rather than formatting.

**SC-24's read-normalization control was re-baselined, deliberately and in writing.** Its negative half required
exactly three rows to move when the pre-fix read is restored: the `p.114` cite at
`apps/web/src/scenario-difference-report.ts:702` and two `p.22` cites at `docs/audit/fix-log-scenario.md:1048`. This
unit anchored those `:1048` rows, so no DISAGREE row is left there to move, and the control now names the one row that
still observes the seam. The requirement did not soften: the fixed half still demands zero verdict differences between
an LF tree and a CRLF tree, and the negative half still demands a named red. The seam is unchanged, the hazard is
still detectable, and the change is recorded in the control's own comment.

**Verification (measured on this tree, 2026-12-14).** `py_compile` clean on `scenario_merge.py` and `scenario_api.py`.
`pytest tests -k scenario` with this worktree on `PYTHONPATH`: 183 passed, 43 skipped, 8412 deselected in 301.14 s.
The gates over this tree: `check-anchor-widening.py` sees 507 rows under both checker blobs and moves exactly the one
SC-22 row at `docs/audit/fix-log-scenario.md:451`; `check-pairing-controls.py` 31 of 31; `check-controls-mutation.py`
detects all 17 mutants; `check-read-normalization.py` 0 moved under the fix and 1 under the restored read. The
conviction population: 11 rows on the base tree, 0 on this one (`drill-disagree-base.out` and `drill-disagree.out`).
The census (`census-sc25.py`) attributes every tally delta row by row over the final tree: 505→507 cites,
DISAGREE −11, ANCHOR-AGREE +30, AGREE −3, GROUP −1, NO-QUOTE −11, NOT-IN-CORPUS −2, skipped code-span mentions
30→46. In the code files, where line numbers are stable because each edit replaced text line-for-line, 11 rows moved
verdict into ANCHOR-AGREE and 4 left and re-entered — the four being the drift sites, one of which sits a line lower
(`:2136` → `:2137`) after its band was written — so the code-file anchor population goes 20→35 with its convictions
still at zero. In the audit log, compared as a multiset with the line dropped because its prose was rewritten, the
eleven DISAGREE rows are gone, one AGREE and one GROUP row went into backticks, and fifteen ANCHOR-AGREE rows
arrived: seven from the corrected paragraphs and eight from this entry, which states its own pages cite-then-band for
exactly the reason the rule exists. No row is unexplained in either direction.

**What this unit does not claim.** It does not make the code's page claims machine-guarded as a class. 275 code cites
are still blind on this tree across 22 files, and `blind-code-cites.txt` beside this entry lists them per file with
their line numbers, marking the 66 whose line begins inside a string literal reaching an operator or an assertion —
that list is the population a follow-up unit anchors, and it is not a claim that this unit verified them. It changes no behavior, no runtime string, no test, and no
decision row: the corpus, the checker, and the registers are untouched apart from the control note above. The
`p.19-20` ranges the SC-21 entry left standing remain standing — they were measured correct and a range cite is not a
drift.

### SC-26 — six Help quotations the sheet never wrote, and the reach limits that hid them (audit, 2026-12-14)

**Why this unit exists.** SC-25 measured the pages and left the words: it closed by recording 275 code cites still
blind. A page-truth audit cannot see the opposite defect — a comment that quotes a sentence the sheet never printed
beside a page number that happens to be right. That kind of claim reads as evidence, passes every gate, and teaches the
next reader a Help that does not exist. This unit measures the quotation population instead of the page population and
corrects what it convicts.

**The instrument.** `docs/workspace/evidence/sc26-blind-cite-anchoring-2026-12-14/check-quote-presence.py` takes every
prose blob that invokes the Help — a blob containing Help, sheet, corpus, printed, or a G-number — pulls out each
quotation and each topic name written in italics, and asks whether the sheet prints it. It measures the census's own
34-file population, asserted equal to `enumerate-cites3.scan`'s selection with a drop-one-path negative control,
because two probes with different denominators cannot be read side by side. Executable string literals are excluded:
they are not offered as Help evidence, and SC-25's audit counts that population separately (67 in this census).

**Base tree (`check-quote-presence-base.out`, exit 1).** 33 code files, 1279 prose blobs, 127 of them Help-facing, 84
quotations of three words or more checked, 24 absent from the sheet — and 6 of those 24 are offered as the Help's own
wording. Those six are the flags, and none of them prints anywhere in G57535-02:

1. `src/construction_pm/scenario_repository.py:5` cites `p.19-22` for a topic it puts in quotes as *"About reflection
   projects"*. The sheet has no such title at any page. Its chapter is Creating and Using Reflections (TOC corpus 569,
   first heading corpus 15352, printed `p.19-24`), and the definition it does print is "A reflection is a copy of a
   project" (corpus 15355, printed `p.19`) — now what the line says.
2. `:8` attributes "is linked to the source project" to "that text". Not printed; the characteristic the sheet lists is
   "contains a link to the source project" (corpus 15357, same page).
3. `:13` attributes "copies changes from the reflection project into the source project" to the same sentence. Not
   printed; the merge section's wording is "merge selected changes into the source project" (corpus 15462, printed
   `p.21`).
4. `:209` wraps "Review the merge log to see which activities were not merged" across two comment lines. The sheet
   prints no such instruction; its failure answer is the log file itself — "creating the prmReflectionMerge.log file in
   the temporary directory" (corpus 15694-15695, printed `p.25`).
5. `src/construction_pm/scenario_merge.py:505` attributes "review the merge log" to the Help. Absent, as is the
   phrase's longer form above; the same sentence supplies what the product actually does: "notifying of log file's
   location".
6. `src/construction_pm/scenario_api.py:7-8` names *About reflection projects* and *Merge with source project* as the
   documented cycle. The sheet's titles are Create a Reflection (corpus 15383, printed `p.19`), Printing a reflection
   difference report (15431, `p.20`) and Merging a Reflection with the Source project (15456, `p.21`); the line now cites
   that chapter and band instead of two invented topics.

**Why no committed gate saw any of it** (`checker-reach-base.out`). Exactly one of the six is a census row in its own
right — `scenario_repository.py:5` — and it answers NOT-IN-CORPUS, a blind class that reddens nothing.
`scenario_api.py:8` answers NO-QUOTE because its topic names are italic, and italics are not a quotation to the
checker. The other four produce no row at their own line: `:8` and `:13` are 31 and 66 characters, well over the
25-character floor, but sit eight lines from the nearest cite and so outside the ±2-line pairing window; `:209` wraps
its quote across comment lines; `scenario_merge.py:505`'s phrase is 20 characters, under the floor. The checker's
reach, not its judgement, is what let six invented Help sentences be committed as fact. This unit changes no checker
rule; it adds the measurement that reaches them.

**Two more sites that were unverifiable rather than invented.** `scenario_merge.py:34` quoted the sheet's own sentence
down to a 24-character fragment beside a bare `p.25` with no band, and `apps/web/src/scenario-difference-report.ts:61-62`
quoted two `p.113` sentences whose closing quote mark pairs with the wrong opening one when the checker reads the file as
a whole, so it reported NOT-IN-CORPUS for wording the sheet does print. Both now carry the printed clause with the
corpus band on the cite's own line — 15694-15695 for the merge failure, 33849 and 33851-33852 for the two grouping
rules — which is the form `anchor_for` enforces, and it is what clears SC-25's two actionable blind classes,
QUOTE-BELOW-FLOOR and QUOTE-PARITY, from one row each to zero.

**The interference a comment edit caused, and how it was settled.** The first cut of the `p.25` fix only lengthened the
quotation, and two rows unrelated to it went red as DISAGREE. The cause is in the checker's own design: it builds quote
records across the whole file, so moving a closing quote mark changes which sentence the next bullet's cite pairs with,
and `candidates_v3` lends that sentence to it. The answer was not to shrink the quotation but to give the neighbouring
cites bands of their own — `p.22` at corpus 15534-15536 and `p.113` at corpus 33881 in that same docstring.
`diff-kinds.py` is the evidence that the borrowed-quote conviction is gone: 11 rows moved, 7 from blind to paired, 0 the
other way, 0 convictions among them on either tree, and a line-count check on every differing path because the register
and the e2e comments name sites by number.

**Measured on this tree (2026-12-14).** `check-quote-presence.py` exit 0: 0 flags, absent quotations 24 to 19, the
remainder unattributed paraphrases or code-shaped spans that this gate reports without gating them.
`classify-blind-cites.py`: cites 507 to 509, code-file cites 361 to 363, blind code cites 275 to 268, ANCHOR-AGREE 35
to 44, AGREE 37 unchanged, GROUP 14 unchanged, NO-QUOTE 149 to 145, NOT-IN-CORPUS 126 to 123, convictions 0 on both
trees, DRIFT 0, AMBIGUOUS 0. `check-sheet-truth.py`: 17 cases, 0 failures — 5 deleted phrases unprinted, 11 quoted
phrases printed on the page their comment cites, 1 truncation restored; 2 of those needles fall under
`occurrences()`' 25-character guard, so the script searches the normalised text itself rather than reading an empty
list as absence. `check-comment-only.py`: 4 paths, all executable-identical and line-count-neutral at 1098, 975, 2326
and 729 lines, with 6 controls showing the comparator ignores an appended comment and catches an appended line of code.
`py_compile` clean on the three Python files. SC-25's five gates re-run over this tree all pass: 0 conviction rows,
15 audited sites at 14 OK / 1 UNANCHORED / 0 drift / 0 band-mismatch / 0 not-found, the widening gate moving exactly
its one named row, 31 of 31 pairing controls, 17 of 17 mutants detected, and the read-normalization control naming its
single surviving row.

**What this unit does not claim.** It changes no behavior: every edited line is inside a docstring or a block comment,
which `check-comment-only.py` measures rather than asserts, and the suite is not re-run here because no executable line
differs — CI runs it on this tree. It does not anchor the 268 code cites still blind after this unit: 170 are SHORT, 67
sit inside operator-visible string literals, and 31 fall outside the pairing window, and `blind-classified.txt` beside
this entry lists them per file with their line numbers. It does not extend `CITE` to the pp.N-M form, so 19 page
mentions across 8 files remain unread by any checker — that is a judge rule change, and SC-23's hazard note requires a
re-baselined widening gate with it, so it belongs to a tooling unit. And it adds no claim row: the register's population
is unchanged at 509 cites because every page number in this entry sits inside a code span, which the checker skips —
the 13 tokens it wraps went to the skipped-mention tally instead, which moves 46 to 59 while the row count holds.

### SC-27 — the plural citation form enters the judge rule, with the widening gate re-baselined (tooling, 2026-12-14)

**Why this unit exists.** SC-26's closing paragraph names what it left behind: `CITE` in the committed checker is
`\bp\.\s?(\d{1,3})…`, and there is no word boundary between the two letters of `pp.`, so every plural citation in
the walked surface is invisible to the instrument this line's whole audit stands on — 19 mentions across 8 files,
unread by any checker. SC-23's hazard note requires that a judge-rule change arrive with a re-baselined widening
gate, because a rule that silently re-verdicts rows would move the census underneath the entries that cite it.

**The instrument.** `enumerate-cites-pp.py` widens the prefix to `p{1,2}\.` and nothing else, and it does that by
replacing the module-global `CITE` before calling the committed `scan()` — not by forking a second scanner — so
per-line quote pairing (`candidates_v3`), the markdown code-span skip (`in_code_span`), the booklet-size hint
(`hint_for`) and the one-sentence-vouches-one-cite grouping (`share_quotes`) stay the shipped code. That is what
makes the comparison below a measurement instead of an opinion about a rewrite. The spelled-out form
`pages 281-284` is declined on evidence, not taste: `measure-pp-form.out` finds it twice
(`src/construction_pm/scenario_api.py:8`, `src/construction_pm/scenario_repository.py:4`) and the sentence reads
`pdf pages 281-284 of 647` — the big manual's pages, and no page above 187 exists anywhere in the corpus, which is
what `measure-pp-form.out` reports for both as `no-such-page`. Reading them through this rule would add two
`NOT-IN-CORPUS` rows against sentences that are correct in the document they actually cite — the same class of
error the section below finds already present in the surface, once, at a line the widened rule has to read.

**What the widening measures (`check-pp-widening.out`, exit 0, 16 controls, 0 failures).** Over this tree: the
committed rule gives 34 files, 509 rows, 61 skipped mentions; the plural rule gives 34 files, 528 rows, 69 skipped.
The skipped tally is this entry's own doing, in the way SC-26's was: every page number written here sits inside a
code span, so the row count holds at 509 while the mention count rises.
Added rows 19, dropped rows 0, existing verdicts moved 0. Three independent checks stand behind those numbers.
At the pattern level, over seven spellings, every position the committed pattern matches is reproduced with the
same span and the same groups, `up.20` and `pages.txt` are still not citations, and the only spellings the new
pattern matches alone are the plural ones. Against the tree, a third pattern — `\bpp\.` only, no pipeline — applied
to the same file list with the same code-span skip names the same 19 positions file by file and line by line, with
an empty set difference. In a planted fixture, a real corpus sentence printed on `p.5` cited as `pp.5-6` comes out
AGREE, the same sentence cited as `pp.45-46` comes out DISAGREE, the singular `p.5` keeps its verdict under both
rules, and `pp.5-6` inside a markdown code span produces no row while the skipped-mention tally moves 0 → 1. The
committed rule sees neither planted plural cite, so the fixture also proves the widening is what did the work.

**What the 19 are, and what they are worth.** All 19 land blind: 7 NO-QUOTE and 12 NOT-IN-CORPUS, 0 agreements.
`list-pp-sites.out` prints each line with the document ids it names and the booklet hint it carries, and the ranges
claimed are `pp.24-25` seventeen times, `pp.22-23` once, `pp.43-51` once. That last one is the finding:
`tests/e2e_baseline_inactivation_witness.py:11` reads `G57530-01 §5 pp.43-51`, a citation to the Administration
guide, so its `NOT-IN-CORPUS` is a cross-document citation rather than an unsupported claim — the Engineering
backlog grows by 18 real sites plus one line the rule cannot tell apart. `classify-pp-sites.out` splits the
population by where the notation sits: 9 comment lines, 5 docstring lines, 5 inside a double-quoted span on their
own line. Of those five, `src/construction_pm/scenario_merge.py:681` and `:686` are clause text the service returns
and `tests/test_scenario_merge.py:1348`/`:1349` assert against that returned text, so they are operator-visible and
cannot be answered comment-only the way SC-26 answered its six.

**The census consequence.** `measure-blind-population.out`: blind code citations go 268 → 287 (NO-QUOTE 145 → 152,
NOT-IN-CORPUS 123 → 135) with no blind position lost. The 268 is SC-26's figure re-measured on this tree under the
committed rule before the change, which is what makes +19 a measurement rather than arithmetic on a carried number.

**What this unit does not claim.** It changes no behaviour. The committed checker is untouched — `hash-object`
reads `44f19d28547076451365882897fad689335732d1`, the blob SC-22's entry names — so the shipped population stays
509 rows for every lane that cites it, and this unit adds files only under `docs/workspace/evidence/`. It anchors
none of the 19: it makes them visible so that an anchoring unit can answer them, which is exactly the work SC-26
deferred. It does not teach the rule which booklet a plural citation names, although one measured line shows why
that matters; that is a rule change of its own. And `pages N-M` stays unread by design, listed rather than silently
omitted.

### SC-28 — the plural citations get their corpus address: 18 anchored, 1 proven to belong to another booklet (audit, 2026-12-14)

**Why this unit exists.** SC-27 widened the judge rule and stopped there on purpose: it made `pp.24-25` readable and
left all 19 of the positions it revealed blind — 7 NO-QUOTE, 12 NOT-IN-CORPUS, no agreements. An unread citation is a
claim nobody tested, so this unit answers the 19 the way SC-25 answered its four page drifts and SC-26 its six phantom
quotations: measure what the sheet prints, then put the address of that text next to the cite. Nothing here weakens a
claim; every anchor had to be found on the page the cite names before it could be written.

**What the sheet actually prints, read with the committed `Corpus`.** `measure-pp-target-pages.py` over
`engineering-v26/pages.txt` resolves the two pages the 17 `pp.24-25` cites invoke. Printed `p.24` carries the
Create-Reflection pair: `A. The right click option is hidden when any of the following is true` at corpus 15652 with
`A group band node is selected` at 15653 and `More than one project is selected` at 15654, then the disabled question
at 15656 whose answer ends `projects within the EPS node` at 15658. Printed `p.25` carries the Merge-Reflection pair:
the same two bullets again at 15674 and 15675 inside the hide list at 15673, and the disabled question at 15682 whose
bullets end at 15687. The plural is therefore *correct in substance* for the two hide shapes — the sentence is printed
on both pages, verbatim — while the EPS-node scope is `p.24` only and the Exclusive-mode rule `p.25` only, which is
what the two singular clauses at `scenario_merge.py:693` and `:698` already say. The single `pp.22-23` cite is the same
shape on other pages: the after-merge heading sits at 15540 on `p.22`, the open-and-schedule advice at 15576-15577 on
`p.23`.

**The instrument.** Same principle as SC-27, different object: `verify-anchors.py` imports the committed `scan()`/
`classify()` and replaces only the prefix pattern, and it compares two *trees* rather than one tree against a
remembered count — the pristine side rebuilt from `git archive HEAD` for exactly the 36 paths the checker's own `SUBS`
and name rule select, so `selection identical: True` and the 34-file/528-row base is the same population the register's
SC-27 entry reports. Rows are matched by (file, cited range, occurrence order) instead of line number, because adding
an anchor to a comment rewraps it and shifts the lines below; a line key would report that as one removed cite plus one
added.

**What it measures (`verify-anchors.out`, exit 0).** All 18 Engineering sites move from NO-QUOTE or NOT-IN-CORPUS to
ANCHOR-AGREE, each with both endpoints resolving inside the cited range — 15651/15687 print `p.24` and `p.25` of 61,
15540/15577 print `p.22` and `p.23`. Over the widened rule, code-scope blind citations go 287 → 269 and ANCHOR-AGREE 44
→ 62: the +18 and the -18 are the same eighteen rows moving, and the population does not move (+0 rows, -0 rows, 528 →
528, 69 skipped mentions unchanged) because no anchor introduces a new citation token. Appending this section moves the
skip tally alone: `verify-anchors-final.out` reads 69 → 89 skipped with the same 528 rows, because the twenty page
tokens this row carries are all inside code spans. Under the pattern the checkout actually ships, the tree stays 509
rows with 268 blind code cites and **0 kind changes** — the pairing windows are ±2 and ±4 lines, so a rewrapped comment
could in principle have re-decided a neighbouring singular cite, and it did not. 19 tracked sites: 18 as required, 1
held for a reason given below. The comparator was run again once this row was in the tree (`verify-anchors-final.out`,
VERDICT PASS): still 528 rows and the same verdicts, while the skipped mentions rise 69 -> 89 because the register
itself now says the word `pp.` in prose - which is the reason every page token in this row sits inside a code span.

**The control that keeps the PASS from being vacuous.** `verify-negative.out` (exit 1) copies the in-scope files to
scratch, replaces one honest anchor with `corpus 15720-15800` — a range 69 lines further into the same sheet, therefore
well-formed, resolvable, and wrong only about which pages those lines are on — and the same row comes back
ANCHOR-DISAGREE with its endpoints resolving to `p.26` and `p.27`. Nothing else moves: 1 row changes kind and the
ANCHOR-AGREE census goes 102 -> 101, so the failure belongs to the planted anchor rather than to the run.
`prove-comment-only.out` (exit 0) does the same job for the edits themselves: for the three Python files, the AST is
identical once docstrings are removed; for the four TypeScript/JS files, every non-whitespace character outside
comments is identical, with the strict character-for-character comparison reported apart (
`projects-scenario-menu-state-e2e.mjs` differs only in the blank lines its rewrapped comment leaves behind). The eighth
file is this register row, and prose has no AST, so its mechanical form of the same claim is append-only: the committed
text must be a byte-for-byte prefix of the working text, which a rewrite inside any sentence already in the register
would break. 8 controls pass, including a planted `const x = 2`, a planted template-literal text change that the
comment stripper must not swallow, a planted Python code change that survives docstring removal, a planted rewrite
inside an existing register row, and a reordered register line. No shipped string value changes: the two
operator-visible clause texts and the two assertions that pin them keep their bytes, and their anchors are trailing
comments.

**The 19th site, and why this unit declines to anchor it.** `tests/e2e_baseline_inactivation_witness.py:11` reads
`G57530-01 §5 pp.43-51`, a citation into the Administration guide. `check-admin-cite.out` measures that guide's
committed corpus: 4,401 lines, 78 footers, and the only booklet sizes its own footers print are [1, 2, 3, 4, 5, 7, 9,
21, 25] — the largest printed page anywhere in the file is 25, so `pp.43-51` is not a footer range in this extraction
at all. The substance the witness asserts *is* there: `Baseline Types (P6 Professional Only)` at corpus 2207,
`Create a baseline type` at 2209, `Edit a baseline type` at 2228, a third `Choose Admin, Admin Categories` step at
2244, the section's own table-of-contents entries at 177-183 pointing at printed pages 1 and 2 of the 9-page booklet
those lines sit in, and — for the negative half of the claim, which needs a whole-corpus search rather than a page
glance — 0 lines mentioning inactivate anywhere in the file. So the claim's content stands and its page numbering does
not resolve, and the honest fix is not an Engineering anchor. This unit leaves the row NOT-IN-CORPUS, edits nothing in
that file (it belongs to commit 436107571, another lane's closed unit), and records the choice for the owner: either
the administration corpus gains the pages the cite means, which is line 3's extraction gap and a unit of its own, or
the witness line is rewritten to the footer range the committed extraction prints, which re-opens a merged unit. Both
costs are stated; neither is taken here.

**What this unit does not claim.** It changes no behaviour and no expectation: 8 files and 31 inserted lines across the
7 code files plus this register row, all of them notation. It does not touch the committed checker, so the shipped
census stays 509 rows for every lane that quotes it. It does not re-verify the 38 plural cites written in the singular
range form (`p.19-20`, `p.21-22`, `p.112-114`) that the shipped rule already saw — several of those name the 187-page
and other booklets and belong to the booklet-identification unit, not here. And it does not teach the rule which
booklet a `G#####-##` id names; the 19th site is precisely the evidence that it should, and that rule change is the
next unit's scope.

### SC-29 — a `G#####-##` id names a sheet, and a bare page number has two readings (tooling, 2026-12-15)

**The question SC-28 left open.** Its 19th site, `tests/e2e_baseline_inactivation_witness.py:11`, reads
`G57530-01 §5 pp.43-51`, and the measurement that closed that unit showed the Administration corpus printing no footer
above 25. From the shipped rule's point of view that is a citation to a page that does not exist, so SC-28 recorded two
owner options: extend the extraction, or rewrite the witness line. Both were priced against a false premise — that
`pp.43-51` was meant as a footer range. It is not. `docs/reference/help/administration-v26/pages.txt` is one PDF
extracted with `pdftotext -layout`, 84 chunks separated by `\f`, whose embedded booklets restart `Page N of M` every few
pages; a bare number in an audit row can therefore be a **printed footer page** or a **position in the file**, and the
Administration guide is cited the second way because its footers stop at 25 while its chapters run to 84.

**What the committed bytes say (`register-docs.txt`, `census-booklets.txt`).** Six corpora, each naming exactly one
Oracle document id in its own running foot: `G57530-01` = administration-v26, 84 PDF pages, footer series
[1, 2, 3, 4, 5, 7, 9, 21, 25], largest printed page 25; `G57535-02` = engineering-v26, 815 pages, 15 series
[3, 5, 6, 16, 18, 28, 31, 48, 49, 61, 66, 68, 79, 93, 187]; `G57533-01` = licensing-v26, 16; `G57532-01` =
reporting-guide-v26, 47; `G57529-01` = user-guide-v26, 266; `G57536-01` = visualizer-help-v26, 77 with series reaching
38. The derived page counts equal the counts `docs/workspace/reference/v26-source-register.md` declares for the five
documents that row-set covers; licensing is indexed from its bytes and is absent from that table, which the test says
out loud instead of leaving the loop looking complete.

**The 19th site resolves, and it resolves to a span the guide's own bookmarks state.** `tools/help_booklets.py check
"G57530-01 §5 pp.43-51"` returns administration-v26, both endpoints `pdf-position`, chapter 5 span `(43, 51)` taken
from `outline.json` depth-0 entries, and `section_matches True`. The planted rejections prove the check bites: the same
claim written `pp.44-52` or `pp.42-44` is still inside the file but no longer inside the chapter, and returns False;
`pp.43-50` returns True because quoting part of a chapter is normal and the tool is not a style judge. `page 68` of the
same document prints `Add Projects`, which the Engineering page 68 does not — the address is real, it just belongs to
another document. So neither of SC-28's two options is needed for this row, and this unit edits nothing in that witness
file: the citation was correct, the judge had no way to ask which sheet it meant.

**The identification rule and the plural-cite population (`inventory-booklet-cites.txt`).** Of the in-scope code files,
37 lines cite a page range. Fourteen start above page 61 — the length of the scenario booklet — and those fourteen are
exactly the fourteen whose endpoints only the 187-page reference region prints; the two sets are equal, and the test
asserts the equality rather than the count. The remaining 23 ranges are ambiguous by the sheet's own evidence (`p.19-20`
is printed by four booklets), and `pair_booklet` returns None for them: a rule that picked one would convert an unread
citation into a confidently wrong one. The same probe classifies the two readings for every cited page with eight
planted controls, including `G57530-01 p.900` (unresolvable), `G57535-02 p.815` (pdf-position), `G57536-01 p.40`
(pdf-position) and an unregistered `G99999-99` that the register must not know.

**What scoping alone does not buy (`measure-booklet-rule.txt`, VERDICT PASS).** Replacing only the checker's hint
function with the inferred booklet — explicit `of NNN` still wins, inference fills a gap, ambiguity refuses — scopes
92 previously unscoped rows across 509, with the row population unchanged (509 → 509, matched by file, range and
occurrence order) and the planted duplicated sentence moving `AMBIGUOUS` → `DISAGREE` as hint goes None → 187. It moves
**zero** verdicts in the tree, and code-scope blind citations stay 268 → 268. That negative result is the reason this
unit ships knowledge and a gate rather than a checker change: what the remaining blind rows lack is a quotation, not a
booklet, and rewriting the calibrated rule to re-scope rows that then fail for the same reason would trade a measured
baseline for an unmeasured one.

**The gate (`pytest-help-booklet-register.txt`: 26 passed, 43.57 s).** `tests/test_help_booklet_register.py` pins the
six-way id mapping, the derived page counts against the source register, both readings including the cases the audit
needs, chapter spans with their planted rejections, the unique-versus-ambiguous refusal, and the two facts the fix-log
rests on: that the fourteen beyond-61 ranges and the fourteen 187-only ranges are the same rows, and that the register
and SC-22's checker count the same population — 34 files, 509 citations, 81 skipped code-span mentions — asserted
against the checker's own `scan()` on this tree rather than against a quoted number, so the parity holds whatever the
census happens to be today. Selection parity is checked both
ways with a planted scratch tree, the untouched-checker claim is `git hash-object` against `HEAD:` with a planted byte
proving the comparison can fail, and `--doc G57530-01` is driven through the real `tools/help_pdf_lookup.py`, which
also gained the UTF-8 stdout reconfiguration its page printer needed to survive an RTL sheet at all.

**Scoping citations by what the file declares.** 85 in-scope lines carry a document id; 415 more cite a page and name
no document, and they inherit the id their own file prints most often rather than the Engineering default. That is what
makes `tests/e2e_baseline_inactivation_witness.py:12` and `:189` — `§8 p.61`, no id on the line, `G57530-01` declared on
line 11 — administration cites whose chapter 8 span is `(58, 78)`, instead of broken Engineering cites against a span of
`(372, 402)`. The guard is tested in both directions: a synthetic line with no document claim is placed for its page but
its section is left unjudged, which is the correct handling for `src/construction_pm/scenario_merge.py:2130`, whose
`CMP-01 §29` names an internal register section and not a Help chapter at all.

**Alignment and limits.** The branch carries main at `055cb5e43` (#2461 CB-32, #2446 DOC-002, #2463, #2464 exchange
workbook); main's delta put 7 new in-scope e2e files into the selection and the shipped census still reads 509 rows with
76 skipped mentions on the tree before this row and 81 after it, citations staying 509 throughout — the three added
mentions are this row's own backticked tokens, including the two `p.NNN` forms above 400 that the shipped range filter
drops from judging but still counts as skipped, which is what the parity test now measures on every run. This unit changes no behaviour, no
expectation and no committed checker: `tools/help_booklets.py`, one wiring change and one stdout fix in
`tools/help_pdf_lookup.py`, a test, and this row. It does not close the 268 blind citations, does not re-open SC-28's
merged anchors, and does not extend any corpus extraction — the administration guide's footers stop at 25 and that stays
line 3's business, not a defect this register hides.

**Landing.** `origin/main` was merged into the branch first, then **#2466** squash-merged as `a58908a58bcda021` (parent
`f5fbf244bbeb5040`, tree `f58cf27a784582b77653b41ef659b4d274e1b8dd`) at 2026-12-15T00:49:12Z. The seven repository legs
were green on the gated head — `test (3.11)`, `test (3.12)`, `test (3.13)` and the four `typecheck` legs; the three
Vercel preview legs stayed red on the account quota, which is an external blocker and not a reason to change code.
Landing was proved by tree equality rather than by ancestry, which a squash destroys: all 14 blobs of the landed tree
are byte-identical to the gated branch head, `git diff --name-only f5fbf244b a58908a58` returns exactly this unit's 14
paths, and a planted byte in one of them was shown to break the comparator, so the verdict is not vacuous.

### SC-30 — a cite of a printed page is given the sentence that page prints (citations, 2026-12-15)

**The row SC-29 left open.** That unit measured that booklet scoping moves **zero** verdicts and that what the remaining
blind citations lack is a quotation, not a booklet. On `a58908a58` the committed checker reports 509 citation rows over
34 in-scope files, of which 268 are blind in code (`NO-QUOTE` 203 + `NOT-IN-CORPUS` 143 = 346 including the audit log
files in scope). This unit's whole job is that class: put the sheet's own sentence beside a page cite, so a reviewer can
check the claim without opening the PDF, and so the census can stop guessing.

**How candidates were found, and how many survived being read.** `scripts/sc30-title-anchors.py` first buckets the 268
blind code rows by whether the cited page prints a heading a cite could hang on: 28 have a title on the claimed page, 26
have it on another page, 2 name a title the sheet never prints, 212 have none — which is why anchoring is not the route
here. `scripts/sc30-quotation-shortlist.py` then enumerates, per blind row, the sentences the sheet prints *on the cited
page* that are unique in the corpus: **48 of 268 rows** have at least one. `scripts/sc30-pick-quotes.py` narrows that to
page-exact, corpus-unique candidates — **40 rows** — and prints the citing lines next to the candidate sentence. Every one
of the 40 was then read in full (`windows.txt` dumps the ±3-line citing window, and the parked
`scripts/sc30-dump-windows.py` regenerates it), because a candidate that scores well can belong to another procedure: the
p.21-22 cite in `src/construction_pm/http/scenario_routes.py` scored highest against a sentence about the *context menu*,
and `src/construction_pm/scenario_diff.py:128` was the single correct fit for its cite while scoring an overlap of 1.
Thirty-two splices across thirteen files survived that reading; the rest were rejected as fragments, as another page's
procedure, or as sentences that would have restated a cite already agreed.

**Two mechanisms decided the shape of the work, and neither is visible in the diff.**

*Mark parity.* The first pass quoted with straight `"` marks, and the repair stalled on rows whose sentence was plainly
present in the file. Probing `quote_records` on the affected files showed why: it joins the whole file with comment markers blanked
and takes *non-overlapping* matches, so a code string such as `MERGE_FAILURE_LOG_NAME = "prmReflectionMerge.log"` pairs
its closing mark with the opening mark of a Help sentence 105 characters later, and the real sentence disappears from the
checker's view. `scripts/sc30-parity-probe.py` sweeps the gap: at 0 and 10 characters the sentence is visible, from
~20 to ~200 it is not, and past the 220-character cap of `QUOTE` it is visible again. Typographic marks are immune —
`“` is an acceptable opener but is excluded from the content class and from the closer class, so a stray straight quote
cannot stop on it — so the unit was reverted and re-applied with `“ … ”`, which is also the house convention the corpus
itself uses.

That dependence is measured on the committed tree rather than asserted from this log. `scripts/sc30-straight-replay.py`
flips all 96 curly quotation marks in the thirteen quoted files to a straight `"`, re-runs the checker, and restores the
files from HEAD: five cite ranges lose their only green row — the scenario-routes range at pages 112-114 falls
`AGREE → GROUP`, `apps/web/src/scenario-api.ts` at pages 112-113 and `tests/test_scenario_diff.py` at page 20 fall to
`NO-QUOTE`, `apps/web/src/scenario-api.test.ts` at page 24 and `tests/test_scenario_http_routes.py` at pages 19-20 fall
to `NOT-IN-CORPUS` — so `AGREE` drops 101 → 87 and blind rows rise 307 → 320. After the restore the census reproduces the
pinned table exactly, row for row and count for count (`mark-parity-tree-replay.txt`), which is both the proof that the
marks carry the repair and the proof that the replay left the tree as it found it.

Those ranges are written as "pages 112-114" rather than in the cite form the checker reads, and not for style: this log
is itself inside the checker's scope, so spelling them as cites would add five blind rows of the log's own to the totals
quoted below and make the entry measure its own prose. The same effect is what takes the audit file from 146 rows on the
parent to 152 here.

*One quotation, one cite.* `share_quotes` keys a group on the marks that produced it and lets one sentence testify for
one cite, demoting the rest to `GROUP`. Three splices therefore sat where an *earlier* cite could reach them as a
same-line-before candidate and were demoted instead of repairing their own row: the p.112-114 cite in
`src/construction_pm/http/scenario_routes.py` took the p.21 sentence, `tests/test_scenario_merge.py` did the same one line
later, and the p.22 cite in `apps/web/e2e/projects-scenario-e2e.mjs` had no sentence of its own at all.
`scripts/sc30-new-groups.py` is the pass that finds exactly those rows by comparing class counts before and after. The
repair was ordering and placement, not more text: each cite opens its own quotation on its own line after the cite, and
the p.22 row was given the sheet's own p.22 sentence (`By default, if there are any activities with changes, all activity
check boxes will be marked.`, corpus 15508).

**What moved, measured row-class by row-class on the tree that will be committed.** `scripts/sc30-baseline-rows.py` froze
the verdicts of the parent commit (`baseline-rows-a58908a58.json`, regenerable) and `scripts/sc30-gate-diff.py` compares
the two dumps by `(file, cited range)` — not by line number, because an inserted quotation shifts every line below it —
and aborts if any range loses a green row or gains a `DISAGREE`, `ANCHOR-DISAGREE`, `ANCHOR-OUTSIDE`, `AMBIGUOUS` or
`OTHER-DOC`. It reports `REGRESSIONS: 0` with 39 repaired ranges, and the totals are quoted from the head this PR merges,
read off `scripts/sc30-tree-census.py` on the tree exactly as the entry leaves it (`tree-census-at-fix-commit.txt`), not
from the commit the work paused on: blind rows 346 → 307 (`NO-QUOTE` 203 → 172, `NOT-IN-CORPUS`
143 → 135), `AGREE` 55 → 101, `ANCHOR-AGREE` flat at 84, `GROUP` flat at 24, total rows 509 → 516. `scripts/sc30-attribution.py`
names every row the head adds over the parent so the two extra classes are attributed rather than absorbed: one new row
is a cite this unit introduced while rewrapping a comment in `apps/web/src/scenario-difference-report.test.ts`, and it
arrived green; six new rows are cites in this unit's own SC-30 log entry below, because audit prose names printed pages
without quoting them (`docs/audit/fix-log-scenario.md` goes 146 → 152 rows, 78 → 84 blind). Forty-five rows left the
blind class, and all forty-five are inside the thirteen quoted files, whose blind totals fall 220 → 175; the arithmetic
closes exactly (45 repairs + 1 new green row = the 46-row rise in `AGREE`, and 346 − 45 + 6 = 307). No test declaration was added or removed anywhere in the
diff — `git diff -U0 | grep -E '(test|it)\('` returns nothing on either side — so this unit changes no behaviour, no
expectation, no corpus and no committed checker.

**The gate.** `tests/test_help_quote_pairing.py` — 7 passed in 6.31 s (`pytest-help-quote-pairing.txt`) — re-runs the
committed checker on the tree and pins, per repaired `(file, range)`, the exact blind and green row counts before and
after this unit, with monotone assertions so a later unit cannot quietly re-blind a cited page; the 61 sentences the
checker agreed, each with the corpus line, printed page and booklet size it resolved to, asserting again that each falls
inside the range it is cited as; the per-file blind totals as a ceiling; the checker's own `sha256`
(`7be5497b49ecc3a1…`) so these census numbers stay comparable to the log; and the two mechanisms above as executable
facts, the parity trap reproduced directly against `quote_records` in both mark styles. That digest is taken over the
newline-normalised bytes: this host checks text out with `core.autocrlf=true`, so the checker's working copy is 46142
bytes of CRLF while its committed blob is 45381 bytes of LF, and a raw `read_bytes()` pin passes here and fails on a
Linux runner. It did exactly that on this head's first `ConstructionPM CI` run — 9097 passed, 1 failed, and the single
failure was that pin, with the six remaining tests of this file green on the LF checkout, which is the stronger
statement: the pinned census reproduces on a runner, not only on this machine. The fix is in the hash, not in the number. `scripts/sc30-negative-control.py`
proves the file can fail: a reworded quotation, an inflated green count, and a page moved outside its cited range each
went red on exactly the assertion meant to catch them (`negative-control.txt`), and `scripts/sc30-final-gates.py` reports
the `compile()` sweep over all eight Python files this unit touches with 0 failures and 0 dropped assertion lines
(`final-gates.txt`). The test's basename is deliberately outside the checker's scope filter, so the instrument measuring
the tree is not one of the files being measured.

**Limits.** This does not empty the class. 307 blind rows remain on the head (175 of them in the thirteen files quoted here), and the
rows that survive do so because the sheet prints no quotable sentence on the page the cite names — which is a claim about
the citation, not a pass, and stays in the register as blind until someone either finds the sentence or corrects the page.
Where the sheet's wording is a fragment rather than a sentence (`will also be displayed in their respective banding`) the
unit quotes the fragment and the cited range rather than inventing prose, and the `SENTENCES` table is the list of what is
therefore pinned at less than full-sentence strength.

**Landing.** `origin/main` was merged into the branch first, then **#2469** squash-merged as
`0b5f12e869927eeeb8bc2b09e0869bff7d77f62f` (parent `c4c69644c7c400e8a3b53907a6be27b71954c194`, tree
`f6e73d00b9af13ef9adca90fa311701cc4b616e0`) at 2026-12-15T06:35:17Z. Eight repository legs were green on the gated head —
`test (3.11)`, `test (3.12)`, `test (3.13)`, the three `typecheck` legs and `web` — after two fix-in-place commits: the
checker's `sha256` pin moved from the working copy's raw bytes to the committed blob's digest, because this host checks
text out as CRLF under `core.autocrlf=true` while a Linux runner reads LF, and the census column was re-measured on the
head the PR merged rather than on the commit the work paused on. The only red was the `Vercel – cubi-web-preview` commit
status, which answers with a link to the account's plan page; that is the same external quota blocker recorded for
#2466, and no code changed for it.

Landing was proved by tree equality rather than by ancestry, which a squash destroys: `git diff --name-only` between the
pre-merge main and the landed commit returns exactly this unit's 54 paths, with none missing and none attributed that the
unit did not touch; all 54 landed blobs are byte-identical to the gated branch head; and the landed tree equals the
`merge-tree` prediction made from that head and that main. Two controls keep the verdict non-vacuous: no landed blob
still equals the pre-merge main's blob for its path (0 of 54), and an off-by-one pairing of landed blobs against head
blobs — a deliberately wrong answer — is flagged different for all 54 paths. The instrument is
`scripts/sc30-prove-landing.py`, output `landing-proof-2469.txt` in this unit's evidence folder. The table quoted above is
then re-read from `main` itself, outside this branch, by `scripts/sc30-landing-recheck.py`: on the landed commit it
reports 516 rows and 307 blind again (`landing-recheck-main.txt`), and the same reading taken against the working tree of the branch that carries this record, by
`scripts/sc30-tree-census.py` (`tree-census-on-sc31-base.txt`), still reports 516 rows and 307 blind, so neither the landing nor the two commits
that followed it moved the census. That recheck prints the checker's archived byte count as 46142 and its digest as the
CRLF form, which is the same autocrlf export this unit had to work around in the pin, and is why the recheck reads the
committed checker by content rather than by hash.

### SC-31 — the manual-deletion sentence reaches the operator, and every kind it names is answered in code (surface + pins, 2026-12-15)

G57535-02 printed page 113 of 187 answers the question an operator asks when a record is missing from the reflection:
“Note that merging will not necessarily remove items from the source project that have been deleted from the reflection.
If major elements of a project have been deleted from the reflection, you will have to manually delete them from the
source project if you do not want to keep the elements in the source project. Elements that are not deleted during a
merge include Activities, Resource Assignments, WBS elements, Work Products and Documents, Project Expenses, and Project
Issues.” The service already carried a version of that sentence, already shipped it in `not_applied_reason`, and the
client model already parsed it into `notAppliedReason`. Then both surfaces threw it away: the dialog printed
“Not in Reflection (not applied)” and the report printed the same marker, so the operator was told that work remained
without ever being told what it was. Three separate defects sat inside that one clause, and each is closed on its own
terms.

*The sentence promised a list it never printed.* `MANUAL_DELETION_REASON` read “Activities, WBS elements and the other
listed elements have to be deleted from the source by hand”. “The other listed elements” is a pointer at a list no
screen, paper, or tooltip shows; the sheet’s own list is four more kinds long, so the literal now names all six and the
marker phrase the client and the probe key on — “deleted from the source by hand” — is preserved rather than reworded.

*Four of the six kinds had no answer at the level the sentence implies.* Activities and WBS elements are protected
domains: `NON_DELETABLE_DOMAINS` refuses their deletion in the merge engine, and the row carries the sentence as the
instruction that replaces it. Resource Assignments, Work Products and Documents, and Project Expenses are answered one
level earlier — the difference model declares in `NOT_COMPARED_DOMAINS` that it does not read those tables, so a
reflection cannot have deleted one of them, so there is nothing to delete by hand. Project Issues was in neither list:
the sheet counts it among the kinds a merge never removes, an issue register is a real surface of this product, and no
statement anywhere said which of the two answers applies. It now appears in `NOT_COMPARED_DOMAINS` as
`"issues": "project issues are owned by the issue register surface"`, which is a claim about this difference model, not
a restatement of the sheet.

*The field was parsed and never read.* The report’s row model carried `notAppliedReason` and the dialog’s carried
`not_applied_reason`; neither surface rendered either. The dialog now annotates its marker with
`title="<the row’s own sentence>"` and says the instruction once below the grid as a `role="note"` paragraph; the
difference report prints the sentence under the marker on the paper and carries it in the tab-delimited status cell, so
the clipboard keeps what the page keeps.

**Where the translation lives, and why it is keyed by the marker.** One new module, `apps/web/src/scenario-reasons.ts`
(88 lines), is the single authority for turning a server sentence into interface text. It freezes three
`{marker, en, fa}` records and exports `notAppliedReasonText`, `isManualDeletionReason`, and `manualDeletionNotice`; a
reason the table does not name is returned untouched, because several reasons the service builds come from its own
state — a cleared check box, a vanished activity — and have no Help sentence to translate, so silence would be the
bug. The notice under the grid and the sentence in the row are the *same* string from the same record, which is what
the fifth client test asserts. The cost of that design is a coupling between two languages: the table matches the
server’s words by substring. That coupling is a gate rather than an assumption — `tests/test_scenario_manual_deletion_kinds.py`
extracts the `marker:` strings from the TypeScript and fails if any of them stops occurring in a sentence the service
writes, and the same file pins the six kinds against `NON_DELETABLE_DOMAINS` / `NOT_COMPARED_DOMAINS` with an
`account_for` helper whose negative control removes an entry and blanks another to prove the reconciliation can fail.
The two ways this unit deliberately diverges from the sheet are pinned as exact sets in the same file, not left to
prose: milestones and the project row are protected beyond the sheet’s list (DEC-007), and relationships are removed by
a merge although the sheet’s list omits them.

**What moved.** Seven files changed with 200 insertions and 5 deletions, plus three new files of 360 lines: the two
literals in `src/construction_pm/scenario_merge.py:206` and `src/construction_pm/scenario_diff.py:118`, the one module
`apps/web/src/scenario-reasons.ts`, its colocated test (6 tests; 53 across the three client files together),
the two read-sites in `scenario-merge-dialog.ts` (:715, :912) and `scenario-difference-report.ts` (:309, :646) with
their four new tests each, and 23 lines of DOM assertions in the S12 leg of `apps/web/e2e/projects-scenario-e2e.mjs`.
No behaviour of the merge itself changed: the plan, the operations, and the refusals are what SC-30 left them, and the
only server-side additions are one dictionary entry and the words inside one string.

**The gate.** `pytest tests/test_scenario_manual_deletion_kinds.py` — 6 passed in 55.51 s (`pytest-kinds.txt`) — and
`pytest tests/test_help_quote_pairing.py` — 7 passed in 5.26 s (`pytest-pairing.txt`), which is the citation regime
this unit had to leave untouched. The eleven scenario/audit files together: 208 passed, 0 failed, 0 skipped in 110.06 s
(`pytest-scenario-subset.txt`). Client: `npm run typecheck` exit 0 with no diagnostics (`typecheck.txt`); the three
touched client files under `tsx --test` — 53 tests, 53 pass, 0 fail (`client-unit-three-files.txt`); full `npm test`
green in all three legs — 2285 passed, 16 passed, 2 passed, 0 failed in each (`npm-test.txt`).
`scripts/sc31-final-gates.py` recomputes, in one pass on this tree, the compile sweep over the three Python files
touched, `node --check` on the browser probe, the presence of all five client/server paths, the marker coupling, the
six-kind sentence, the fix-log’s CRLF integrity, and the census, and reports `VERDICT: FINAL GATES PASS`
(`final-gates.txt`). Its removal scanner is proved before it is trusted: three planted removal lines (an `assert`, a
`def test_`, a `pytest.raises`) all three detected — the first draft of that pattern missed `def test_…` and the
control caught it — and an added `assert` line is not reported, after which the real diff reports 0 removed assertion
lines.

**Witness, and its limit.** The display half is witnessed against a rendered DOM by the mount harness in
`scenario-merge-dialog.test.ts`, which builds the dialog over a fake transport and reads back the marker’s `title`, the
`role="note"` notice, the Persian variant, and the two controls (a clean plan renders no notice; an empty reason leaves
the marker without a `title`). That is not the browser page. The S12 leg of the e2e probe now asserts the same things
on the running application — that the refused row’s `title` names the kinds, that the notice appears exactly once, and
that the count of sentence-carrying markers equals the count of payload rows the merge refused for that reason — but it
has not been executed on this head: the leg needs the Chrome-and-server window and this host has read 1.52 GB and
1.59 GB free against the calibrated 2.66 GB floor while the queue is armed. It is carried as its own row under “Open
rows in this boundary”, and the pending SC-18w arm and this leg take the same window; the row closes when that leg’s
log is parked in this unit’s evidence folder.

**Census.** This entry is written in the form the checker does not read — “printed page 113”, not the cite form —
because the audit file is inside the checker’s scope and a self-counting entry would move the very table it quotes.
`scripts/sc31-final-gates.py` reads the tree after the entry: rows 516 and blind 307, `AGREE` 101, `ANCHOR-AGREE` 84,
`GROUP` 24, `NO-QUOTE` 172, `NOT-IN-CORPUS` 135 — identical to landed `main` as re-measured above — and the fix-log
itself stays at 152 rows / 84 blind. The scanned-file count does move, 36 → 39, and every added file is a row-free
addition: `tests/test_scenario_manual_deletion_kinds.py`, `apps/web/src/scenario-reasons.ts` and its test are inside
the checker’s scope filter and carry no cite of their own.

### SC-32 — the records the merge leaves behind are listed, on the screen and on the paper (list + pins, 2026-12-15)

The clause is the one SC-31 read: printed page 113 of 187 ends its *Not in Reflection* entry with “If
major elements of a project have been deleted from the reflection, you will have to manually delete
them from the source project if you do not want to keep the elements in the source project.” SC-31 put
that sentence, with all six kinds it names, on the refused row and once below the grid. Half of the
instruction was still missing, because “them” is a set of records. The plan has always known which
ones — `MergePlan.manual_deletions`, shipped on the wire as `manual_deletion_required` — and the
client’s merge model had no such field, so the list died in `parseMergeResponse` while the dialog’s own
localized next action read “Delete the listed records from the source project by hand”. Neither the
screen nor the paper had ever listed a record. This unit is one level below the display defect SC-31
closed, and it is the difference between an instruction and a work order.

**What moved.** *The boundary*: `apps/web/src/scenario-api.ts` gained the exported
`ScenarioManualDeletionRecord` type, a `manual_deletion_required` field on `ScenarioMergeResponse`, and
a parser that reads an absent list as an older payload and refuses a present-but-malformed one, which
is the same additive shape `next_action_keys` had. *The words*: `apps/web/src/scenario-reasons.ts`
(88 → 171 lines) stays the single authority and gained a frozen kind table for the four protected
domains plus `manualDeletionRecordLabel`, `manualDeletionRecordKey`, `manualDeletionRecordLabels` and
`manualDeletionHeading`. *The two surfaces*: the dialog’s `role="note"` block now carries the sentence,
a heading that counts, and a `<ul>` of records, and it is rendered outside the table; the difference
report prints a `<section>` after the bands with the same labels and counts the records in
`report.counts.manualDeletions`. Nine files changed with 585 insertions and 17 deletions, plus one new
test module of 247 lines. The merge itself did not move: no plan, operation or refusal changed, and the
server side is untouched by this unit.

**Why the grid could not have carried this, tested rather than argued.** The grid builds one line per
*shown* detail and keys its reason map by `(domain, entity_id)`. A record whose details are all hidden
produces no grid line at all, and one record refused under two bands shares a single reason slot, so a
surface built on the grid can be complete and still withhold work. The Python pin `test_the_grid_cannot_carry_an_accounting_the_list_can`
fixtures exactly that pair — hidden details yield `[]` from `ScenarioMergeService._grid` while the plan
still lists the record, and two bands yield one grid key against two list entries — which is why the
printout reads the list and not the rows it is printed beside.

**One record, one line; one unknown domain, one fallback.** `manualDeletionRecordKey` folds the
domain, the entity and — only when it differs — the band, so the same record refused twice is listed
once, and the same title under two bands is listed twice. A domain the kind table has not met prints
under its raw code name rather than vanishing: the sheet’s list is a list of kinds, and an unexpected
domain is information about the engine, not a reason to say nothing. Persian labels keep the project’s
own data (the title, the ids) and translate only the kind, in both directions of the rule.

**The gate.** `pytest tests/test_scenario_manual_deletion_records.py` — 9 passed in 6.94 s
(`pytest-sc32.txt`), the module being the cross-language contract itself: wire name in both directions,
the record keys `_skip` writes against the keys the client declares required and optional, the kind
table against `NON_DELETABLE_DOMAINS`, the action ids and both of their sentences against the ids the
service emits, and the two read-sites. The scenario family as the glob collects it — ten
`tests/test_scenario_*.py` files and the citation-pairing test, eleven files in all — 187 passed, 0
failed, 0 skipped in 82.82 s (`pytest-scenario-subset.txt`). `python -m py_compile` over the Python this
unit touches exits 0 (`compile-sweep.txt`). Client: `npm run typecheck` exit 0 with no diagnostics
(`typecheck.txt`); the four touched client files under `tsx --test` — 81 tests, 81 passed, 0 failed
(`client-unit-four-files.txt`), of which 17 are new; full `npm test` green in all three legs — 2302, 16
and 2 passed, 0 failed, exit 0 (`npm-test.txt`), which is SC-31’s 2285 plus exactly the 17 tests this
unit adds. The full backend suite is not run on this head and is recorded under “Open rows”. This
worktree’s `apps/web` had no dependencies when the client legs were first attempted — `tsc` was simply
not there — so the legs above were run after `npm install --prefer-offline` in `apps/web`, whose log is
parked with the gate scripts rather than claimed as product evidence.

**The instruments were proved to react before they were trusted.** `scripts/sc32-controls.py` runs 14
negative controls against the fixtures and the pins in memory — rename the payload field on one side,
drop a domain from the kind table, hide the details of a row, remove an action sentence — and reports
`CONTROLS PASS` with 0 failures (`controls.txt`), so no pin in this unit is a substring search that
would also pass on an empty file. The client pins failed twice on their own first run, and both failures
were the test being wrong about the product rather than the product being wrong: the collapse test
clicked `[data-scenario-action="collapse-all"]`, which the dialog does not render (the Display-menu item
is `[data-scenario-display-item]`, the band node is `[data-scenario-action="toggle-band"]`), and the
empty-plan report test asserted the absence of a class string the report’s own stylesheet contains. Both
were rewritten against the real markup and made stricter, not looser: the collapse leg now asserts the
node’s `aria-expanded="false"`, that its rows carry `hidden`, and that the record line survives both;
the empty-plan leg probes the `<section>` element, the record attribute and the heading words.
`scripts/sc32-final-gates.py` recomputes the whole set in one pass on this tree — path presence, `node
--check` on the probe, the read-site probe in the new S12 lines, the compile sweep, the controls, the
static e2e legs, working-tree hygiene, the census against the recorded base, the fix-log’s own rows, and
a removed-assertion scanner — and reports `VERDICT: FINAL GATES PASS` over 12 legs (`final-gates.txt`).
Its scanner is proved before it is trusted: three planted removal lines (an `assert`, a `def test_`, a
`pytest.raises`) are all three reported, and an added `assert` line is not, after which the real diff
against this unit’s base reports 0 removed assertion lines. The script’s own first run died in its census
parser — the match groups were swapped, so it tried to read the word “rows” as a number — which is the
kind of defect that turns a green matrix into a lie if it is reported instead of fixed; it was corrected
and the leg now reads rows 517 / blind 307 / `AGREE` 102 and fix-log 152 / 84, matching the base record.

**Witness, and its limit.** The display half is witnessed against a rendered DOM by the mount harness,
which drives the real click on the real band node and reads back the list, the dedupe, the Persian
variant, and an older payload that carries no list at all. The browser probe is not yet run on this head:
the S12 leg of `apps/web/e2e/projects-scenario-e2e.mjs` gained 33 lines that tie the on-screen list to
the same preview’s payload — one line per refused record, each carrying a reference, the deleted activity
named by kind, by title and by activity id, and a heading whose number and grammar agree with the list —
and those lines are checked statically by `scripts/sc32-e2e-static.cjs`: the module parses, each touched
`page.evaluate` body parses on its own after its `${…}` holes are filled, all four rendered attributes
exist in the client source, and five planted parse mutations all fail to parse, which is what stops the
“body parses” leg from being vacuous (`e2e-static.txt`, 20 checks, `VERDICT: STATIC PASS`). Executing the
leg needs the Chrome-and-server window; it rides the same window as SC-31’s row and the armed SC-18w
queue, and is carried under “Open rows in this boundary”.

**Census.** This entry is written in the form the checker does not read, and so is every comment this
unit added to a scanned file. `scripts/sc32-census-delta.py` parks the base blob and the working copy of
the whole 132-file scenario surface and diffs the enumerator’s rows on a key that excludes line and
column numbers, because leaving them in makes a moved quote look like a new citation; the first draft of
this unit’s text did add four rows, three of them blind, and each was rewritten cite-free. What remains
is rows 516 → 517, blind 307 → 307, `AGREE` 101 → 102: the one new row is the collapse assertion’s own
pair of the sheet’s expand-or-collapse sentence in the dialog’s test file, which the checker confirms
against the corpus (`census-delta.txt`). The scanned-file count stays 40 and the fix-log itself stays at
152 rows / 84 blind, measured after this entry was written (`census-final.txt`).

**Base.** The branch is cut from SC-31’s head rather than from `main`, because the record labels live in
the module SC-31 introduces; the pull request’s base is that branch and retargets to `main` once it
lands.
### SC-33 — every merge warning arrives with an id, and the screen translates from the id (surface, 2026-12-16)

Four notes are owed by a merge and by nothing else: the relationship removal DEC-001 says the engine cannot tell apart,
the records a merge leaves behind in the source project (printed page 113 of 187), the baseline copy that makes the
operation reversible (printed page 22 of 61, corpus 15534-15536, sheet footer at 15554), and the scheduling dates the
preview never shows (printed page 25 of 61, corpus 15698-15699, sheet footer at 15718). All four were already served, in
English, as free text in the merge answer's `warnings` list, and the dialog printed that text. So an operator reading a
Persian screen was shown four English sentences and nothing else — the one surface of this service that had a
localization regime (DEC-008: the interface localizes from a stable id, never from the journalled sentence) was localizing
from prose.

*The answer carried sentences and no names.* `scenario_merge.py` built its warning list by appending strings from four
places in one function. The unit does not reword any of them — DEC-014 forbids describing one rule in two vocabularies,
and the journal stores exactly those sentences — it pairs each with an id while it is being composed:
`_warning_pairs` returns `[(id, sentence), …]` in the order the service says them, and `_warnings` is now the
sentence-only view of that one list, so the two halves cannot fall out of step. The answer gains `warning_keys`, read
additively by the client like `next_action_keys` before it: an answer without the field parses, and the dialog falls back
to the sentences it has.

*The dialog translates from the id and keeps the sentence as the fallback.* `warningSentences` maps each of the four ids
to a function of the served sentence, and each function re-derives from that sentence the only facts the service knows —
the count of removed relationships, whether the answer is a preview or an apply, the field list after the colon — and
writes them into the Persian line. A sentence whose shape has moved, an id the table has never met, and an answer that
predates the ids all take the same path: the English the service journalled, printed as it arrived. Nothing invents a
count.

*The pairing is now provable from the rendered page.* Each warning renders as its own `<li data-scenario-warning="<id>">`
under one `role="note"` list labelled "Warnings"/"هشدارها". Before this the witness could only count items; now the ids
it reads back are the ids the server sent, in the server's order, beside the text it sent with them.

**What moved.** Nine product and test files, 741 insertions against 19 deletions, recounted from the landed merge
`dd6cb8b50` rather than inherited from the branch (the draft's 8 files / 691 insertions was measured before the CI-repair
round grew `tests/test_scenario_merge.py` by 31 lines and `apps/web/src/scenario-api.test.ts` by 2, and before the pairing
table joined): `src/construction_pm/scenario_merge.py` (the four id constants and the single-pass `_warning_pairs`, with
`_warnings` reduced to its projection), `apps/web/src/scenario-api.ts` (the additive `warning_keys` field, its shape guard,
and its frozen read), `apps/web/src/scenario-merge-dialog.ts` (the table, `mergeWarningLines`, and the labelled list), the
three colocated tests, `tests/test_scenario_merge.py`, `apps/web/e2e/projects-scenario-e2e.mjs` (leg S15), and two rows of
`tests/test_help_quote_pairing.py` 's census table. Seventeen of the deletions sit in the one Python function that stopped
building two lists; the other two are rows of the pairing table that this unit's own added cites made stale,
amended to green counts only, with the reason written under the table instead of here. Three Python tests, five client
tests and one e2e leg are new; no existing assertion was removed — the gate's removal scanner reports 0 removed assertion
lines over the diff, after its own control convicts three planted removals.

**The gate.** The heavy half ran where Line 2 runs heavy legs now: on GitHub-hosted runners, on the head that merged. Run
`50149862286` on `ca5b6120f` reads `test (3.11)`, `test (3.12)` and `test (3.13)` each at 9885 passed, 25 skipped, 17
subtests passed and 0 failed, taken from each job's own pytest summary line rather than from the run's conclusion, and its
check table is 10 of 10: the three matrix jobs, `web`, the four `typecheck (apps/*)` legs and both Vercel checks.
`ci-green-ca5b6120f.txt` prints the run's `headSha` and compares it against the pushed head before it prints anything else,
and ends `VERDICT: CI MATRIX GREEN ON THE REPAIRED HEAD`. The 25 skips are quoted as the job wrote them: this unit produced
no attribution record for them, so no sentence here claims to explain them. The `web` leg's own vitest totals live in its
job log; this row quotes that leg's verdict rather than retyping a number it did not read. The static half is
`docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/sc33-final-gates.py`, which recomputes 39 legs in
one pass on this tree and reports `VERDICT: SC33 STATIC GATES PASS`: the compile sweep over both touched Python files,
`node --check` on the probe, the resolve-then-parse proof over every injected `evaluate` body (77 bodies clean, and the
planted dropped-backslash control convicted at 76), the id coupling, the fix-log's CRLF integrity, and the census. The
queued half is committed too: `docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/run-gates-sc33.py`
takes a window only after the previous lane's log reports a *passing* verdict — reading whichever `gates-2480-carried*.log`
is newest rather than a filename frozen today, because a queue that hits its ceiling is relaunched under a new name, and
following the stale one would let two runners steal the window from each other. `--selftest-order` plants all four
prior-lane states (no terminal line, ceiling, red, pass) and requires the guard to release only on the last. It also
refuses a green that collected nothing — each leg is compared against a tally floor counted from the tree's own test
declarations ( `docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/count-leg-floors.py`:
170/7/49/69/2289), and `--selftest-floors` shows the guard convicting four planted short readings. The bundle's
`witness-lane-preflight.txt` records the fifteen guard legs with each command's own exit code, including the tree guard
measured from both sides — rc 0 on the clean lane, rc 2 once a tracked file is deleted — and the ledger splice refusing
today's file, because `### SC-32 ` is not in the fix-log while #2480 is still open. That refusal is the point of
`docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/sc33-fixlog-splice.py`: the entry can only land
after that unit merges, it lands between SC-32 and whatever follows, and it keeps the ledger's CRLF-only shape. The
instrument also refuses a draft whose placeholder fields are still unfilled unless the flag says otherwise, and every one
of those rules is proved against a fabricated ledger by `--selftest` before it is trusted with the real one.

**The coupling, because it is the part that can rot silently.** The gate imports the service from this checkout, builds a
plan that earns all four notes — two relationship removals, one surviving deletion, an unmarked baseline, two hidden
dates — calls `_warning_pairs` for preview and apply, and reads each served sentence back through a transcription of the
dialog's own parse. It requires the count the Persian line would quote to equal the plan's own relationship total, the
field list to equal the plan's own scheduling list, the marker the preview/apply branch turns on to be present in the
preview answer and absent from the applied one, exactly one `): ` to split on, and the Help citation to sit on the near
side of that separator so a translated line never carries a stray parenthetical into its list. Five planted defects prove
the leg is not decorative: rewording the tense marker, leaving the preview's marker in the applied sentence, pushing the
citation past the split, serving a count off the plan, and renaming the response field inside the sentence — each one
convicted, and none of them convicted by a checker that only proves the tree parses.

**Witness, and its limit.** S15 is the browser half of the same claim: the page's own preview answer is captured from the
network, compared item-for-item against the rendered English lines, then the screen is switched to Persian and a second
preview is compared against the rendered Persian lines, which must differ from the served text while keeping the count, the
tense and the field list. It was taken, on a runner. Leg S15 of `projects-scenario-e2e.mjs` ran in witness run
`50257842780`, whose evidence JSON pins `gitHead` and `testedCodeSha` to the same commit,
`68016d76ea36ab6511348effdd575f3048f5a8fe`, and `dd6cb8b50` — SC-33's landing merge — is an ancestor of that commit, so the
page the runner drove carried this unit's ids. The bundle reads 19 scenarios, `passed 19 failed 0 skipped 0`, empty
`exceptions`, `consoleErrors` and `apiFailures` arrays, and 27 screenshots, among them `s15-warnings-in-english.png` and
`s15-warnings-in-persian.png`. The S15 record itself: `englishIds ["no_prior_merge_baseline"]`,
`persianIds ["no_prior_merge_baseline"]`, 1 English line and one Persian line under the heading `هشدارها`. That project's
preview served exactly one warning, and the ids the page rendered under the Persian heading are the ids the server sent,
translated rather than copied; the four-note plan that exercises all four ids is the Python half, which is where a missing
id would surface first.

**Census.** The branch's own baseline is re-measured here rather than inherited from the pin, because main had gained 7
commits since `890cea69b` and sat at `586d860c7`, carried into SC-33's branch by `b0b72e97f`: `base-census-head.txt` counts
a main export at that branch's base as rows 526, blind 307, `ANCHOR-AGREE` 84, and `final-gates-carried-main.txt` counts
the SC-33 tree at rows 544, blind 314, `ANCHOR-AGREE` 95 — with `AGREE` 111, `GROUP` 24 and `NO-QUOTE` 172 unchanged and
the fix-log at that merge reading 152 rows / 84 blind. The table therefore gains 18 rows, of which 7 are blind and 11 are
cited under a corpus band that proves them. `added-cite-rows.txt` lists the 20 cites that sit on lines this unit added — 11
`ANCHOR-AGREE` and 9 `NOT-IN-CORPUS`, row for row — and the row count moves by less than that because two of those cites
reuse a citation the rewrite left on the same line; the blind ones are the fixtures that copy the service's own sentences,
where a fixture that dropped the citation would be asserting against a string the product never sends. Writing them cost a
finding worth recording: the checker pairs a cite with the band on the cite's own line, so a band wrapped to the next line
is read against the neighbouring sentence, which turned two correct citations into `OTHER-DOC` rows until they were
rewrapped. That rule is now stated where the cites are, and `anchor-phrasing-probe.py` measures it against the shipped
checker instead of asserting it.

### SC-34 — the owed page witness runs where memory is not the constraint (CI, 2026-12-18)

**What moved.** *The boundary*: no product file. The unit changes how the existing journey is judged, so that
a witness can be taken on a runner instead of only inside the local window.
`apps/web/e2e/projects-scenario-e2e.mjs` writes `testedCodeSha` and `appsWebStatusAtCapture` into its bundle,
derives `passed`, `failed` and `skipped` from its own scenario records rather than from whether a leg threw,
keeps the two deliberate refusals under `expectedApiFailures` instead of deleting them, and still writes a
bundle when it fails early. Its artifact folder follows the convention every other harness and the runner’s
gate step use: `apps/web/e2e/artifacts/projects-scenario-e2e`. `npm run test:e2e:scenario` invokes it the way
the forms and preview legs are invoked. *Carried with it*: PR #2533 lifted the workbench scenario studio to
PARTIAL when the preview composes the scenario service, and pinned that in
`tests/test_ai_workbench_http.py`, but left `apps/web/e2e/preview-e2e.mjs` demanding a BLOCKED tab and a
`[data-blocked-studio]` panel. That stale expectation went red exactly where #2533 landed: main’s `8e070fb38`
carries `bc2fed8cc` and still holds three `data-blocked-studio` markers in its own `preview-e2e.mjs`, while the
main head before it, `2188ba077`, carries neither #2533 nor the PARTIAL product and was green
(`web-history-main-2541.txt`). Every pull request opened over `8e070fb38` inherited the failure, this branch’s
first head `05a29009e` among them, and the harness now asserts the five things the
product actually prints: the tab’s localized status, the `[data-partial-studio="schedule-scenario"]` panel,
its PARTIAL status line, the canonical service it names, and the server’s own reason, with the control count
still required to be zero because a partial studio must not advertise a scenario write it does not serve.

**The witness.** Run 50219357687 of `line5-browser-witness.yml`, dispatched with
`harness=projects-scenario-e2e.mjs` and `sha=85a8e3f339f10d04d4f371968b880c8a1ee6428c`: `/usr/bin/chromium`
driving the full-stack preview, `status passed pass 19 nonpass 0 skipped 0 exceptions 0 consoleErrors 0
apiFailures 0 expected 2 dirty 0`, `ALL SCENARIOS PASSED`, `harness_exit=0`, then the repo’s own gate
answering `VERDICT ok artifacts=1 red=0 expect=85a8e3f33` and `WITNESS_ACCEPTABLE`. The downloaded artifact
holds 27 screenshots and `projects-scenario-evidence.json`, whose `gitHead` and `testedCodeSha` are both that
commit. The two legs the open rows waited on are inside it: S12, which is where SC-31’s DOM assertions and
SC-32’s listed records live, and S15 with both of its screenshots, `s15-warnings-in-english.png` and
`s15-warnings-in-persian.png`. The same journey was also witnessed green on the pre-carry head `05a29009e`
(run 50214659750) before #2533’s product change was merged in; that record is kept, and `85a8e3f33` is the
tree the browser drove. Above it sit this file and four carries of main: `23f25c64a` (#2537),
`23e6417a3` (#2540), `3d0a3e3f7` (#2539) and `341cc0896` (#2541). The first three introduced 25, 6 and
24 paths here and none of them fell under `apps/` (3/3/19, 1/2/3 and 1/3/20 over `docs/`, `src/` and
`tests/`), so the client tree the browser drove stayed
`a8d969a3e1f6ae03c8452362df52d6342ff42507` from `85a8e3f33` through `9269ecbea`
(`carry-23f25c64a-proof.txt`, `carry-3d0a3e3f7-proof.txt`). The fourth carry is different in kind and is
written up as it measured rather than as a formality: main `341cc0896` is Line 1’s TOOLS-002 work, its own
delta is 12 paths under `apps/` and 9 under `docs/`, and it introduced 20 paths because one of those 21 this
branch already held byte-identically. That skipped path is the duplication question answered with a blob:
`apps/web/e2e/preview-e2e.mjs` is `21cf5fb6018476b4f6b3ca6397dc3586a9958361` on main, on this branch and at
the witnessed head, because Line 1’s branch commit `d2d339ce4` — “TOOLS-002: align the scenario-studio witness
expectations with PR #2534”, on `origin/tools/tools-002-auto-reorg`, not an ancestor of main, whose squash
`341cc0896` is — took this branch’s text into main. The stale `BLOCKED` expectation is therefore repaired once
in the repository and not twice here. After the carry the branch differs from main under `apps/` by exactly
its own two harness files, and its whole footprint over the merge base is three paths
(`carry-341cc0896-proof.txt`; the same instrument aimed at a main sha this head did not merge reads
`CARRY RED (5)`, which is what keeps the pass from being vacuous). Because the client tree under the browser
did move — `apps` is `88770c34bd4b74479e693bda99bfc60076da964a` at `96c3d7298` against main’s
`c2725a7dd5908030146979f4f72c68a7a309a8a6`, the difference being those two harness files — the page witness was
re-taken on the landing tree instead of inherited: run 50251669698, dispatched with
`harness=projects-scenario-e2e.mjs` and `sha=96c3d7298…`, its pin step printing
`PIN_SHA: 96c3d72982f5f911e31bd37fa1db973ba2d76b25` before the detached checkout, `/usr/bin/chromium`
resolved as the harness default path, `status passed pass 19 nonpass 0 skipped 0 exceptions 0 consoleErrors 0
apiFailures 0 expected 2 dirty 0`, `ALL SCENARIOS PASSED`, `harness_exit=0`, and main’s own gate answering
`FILE … verdict=GREEN status=passed scenarios=19 pass=19 fail=0`, `VERDICT ok artifacts=1 red=0
expect=96c3d7298`, `WITNESS_ACCEPTABLE`. The downloaded bundle credits `96c3d7298` in both `gitHead` and
`testedCodeSha`; `prove-witness-parity.py` reads it against the `f7f901120` bundle — 15 checks, same 19
scenario ids, same 27 screenshot names including `s15-warnings-in-persian.png`, counters agreeing with the
records — and four planted bundles (a record flipped to `fail`, a `passed` count one short of the records, a
bundle crediting another sha, the Persian screenshot deleted) are each refused with the reason named, 0
misjudged (`witness-parity-96c3d7298.txt`). The two witness jobs took 116 s and 114 s
(`witness-job-wallclock.txt`), so the second bundle is the same journey re-run rather than a shorter one.

**Why the two rows close.** The local 2.66 GB floor was never lowered and no queued leg of the armed witness
lane was stopped; the leg only moved to a host where free memory is not scarce, which is what the instruction
that opened this unit asked for. The suite beyond the touched files is the `ConstructionPM CI` matrix, and it is
read on two trees because the landing tree is not the witnessed one. On the witnessed head the three legs read
`9979 passed, 25 skipped, 17 subtests` (887.77s, 499.85s, 928.64s), every job 10 of 10 steps, so the “one-hour
leg this host cannot hold” sentence no longer describes the state (`main-ci-skipcount.txt`,
`ci-36ff7a651-tallies.txt`). On the landing head `96c3d7298` each of `test (3.11)`, `(3.12)` and `(3.13)` reads
`10048 passed, 25 skipped, 17 subtests` (883.23s, 848.86s, 906.48s), and main’s own tip `341cc0896` reads the
same `10048 passed, 25 skipped, 17 subtests` on its `test (3.11)` in 878.79s
(`final-census-96c3d7298.txt`, `matrix-warnings-attribution.txt`) — sixty-nine tests arrived with the carries of
main, the skip count never moved off 25, and the one job log read line by line holds exactly one summary line,
so the figure is not a shard’s subtotal. The warning count is not a branch property either: on one and the same
tree it reads 5 on 3.11 and 31 on 3.12 and 3.13, and 5 again on main’s 3.11. None of the skips could belong to
this unit anyway: over the merge base with main its footprint is one harness file under `apps/web/e2e`, one
script line in `apps/web/package.json`, and this file, with no pytest file among them — and the second harness
file it had to edit, the one that held the stale expectation, is main’s own text now.

The witnessed head carried one red, and it was not an Actions check but the commit status
`Vercel – cubi-web-preview` = `Deployment rate limited — retry in 24 hours.`, which was failure on main
`8e070fb38` and on the base `2188ba077` and success on `91d5dd651`, so it was the account’s build allowance
rather than anything this change does. It cleared without any action here: on `36ff7a651` — the last commit
above the witnessed tree that changes anything a check can read — `gh pr checks` read ten of ten `pass`, and
the landing head `96c3d7298` reads the same ten: `web`, the four `typecheck (apps/*)` legs, `test (3.11)`,
`(3.12)`, `(3.13)`, `Vercel – cubi-web-preview` and `Vercel Preview Comments`, with the pull request
`MERGEABLE` and `CLEAN` and that Vercel status `success` on this head as well as on main’s own tip
(`final-census-96c3d7298.txt`, `watch-2534-carried4-96c3d7298.out`).

Two `web` timeouts fell between those censuses, and both are written down rather than smoothed over. On the
docs-only head `b0178a431`, the first attempt timed out at `WAIT_TIMEOUT: schedule flyout opens`, a label
composed at `apps/web/e2e/preview-e2e.mjs:8713` inside `openWorkspaceMenu`; the `apps` blob on that head is
identical to the head where the leg was green, so the action was a rerun of the same commit and not an edit.
Attempt 2 (job `154931837415`, 05:43:43Z to 05:47:36Z, 18 steps, 0 failed) printed `CUBI full-stack preview
E2E passed (136 recorded checks).` and `Form Builder E2E passed with 14 evidence checks.`
(`web-red-attribution-b0178a431.txt`, `web-attempt2-b0178a431.txt`). The label then recurred on the third carry
`9269ecbea` (run `50245411331`, job `154967733343`, step 12 failed at 07:11:05Z, `Screenshots: 60`), again on
the `apps` tree `a8d969a3e1f6ae03c8452362df52d6342ff42507` — the tree on which this leg had already gone green
at `85a8e3f33`, `5096ef3d8`, `48293de2a`, `36ff7a651`, `b0178a431`, `f7f901120`, `36db27a42` and `c1475ed43`.
Whether a recurring red is a flake or a stale assertion is answered by history rather than by a label, so main’s
own `web.yml` runs were read (`web-history-main-2541.py`, parked as `web-history-main-2541.txt`): `341cc0896`
success, and `8e070fb38` failure with `E2E FAILED: ASSERTION_FAILED: the scenario studio must be declared
BLOCKED by the server` — which is the expectation this unit repairs — while `2188ba077`, `495577479`,
`e8ea91a9d`, `dd6cb8b50`, `d7a09bf2c`, `508f075a0`, `10936dc0b`, `d5717a9fd` and `eb71f9b38` are success. The
timeout label appears in none of the main runs whose logs could be read; `317c83c79` stayed unreadable after
eight tries and is not counted either way. Reading the harness at 8706-8716 gives the mechanism:
`openWorkspaceMenu` clicks `[data-nav-flyout-toggle]` once, and only while the flyout is hidden, then waits for
`hidden === false` with no second attempt, so a toggle click that a re-render after project creation swallows
ends the leg in a timeout instead of a retry. That is a timing weakness in a shared harness file, and since the
file is now one blob between main and this branch it is recorded here rather than patched in this unit, so that
the repair lands once. No rerun was spent on `9269ecbea` either: the head had already moved to the carried
tree, where the same leg reads `CUBI full-stack preview E2E passed (217 recorded checks).` and `Form Builder
E2E passed with 21 evidence checks.`, and a leg graded on the tree that lands is worth more than a second
attempt on a superseded commit. The carried head’s leg reads exactly what the cured attempt on `b0178a431`
read — `CUBI full-stack preview E2E passed (136 recorded checks).`, `Form Builder E2E passed with 14 evidence
checks.`, `Screenshots: 63`, and inside it `ok scenario studio reports the mounted service as PARTIAL with no
unbacked control`, with no `E2E FAILED` line anywhere in the 1 199 032-byte log
(`web-landing-leg-lines.txt`) — so the client work that arrived from main neither grew nor shrank the leg that
judges this unit.

**Verification of the judge itself.** Before trusting a green CI leg, the gate was driven over planted
bundles: `prove-sc34-verdict-surface.py` builds one exactly the way the probe builds it, runs the committed
`ci-witness-verdict.mjs` over it and over eight mutants, and checks the probe’s own text in ten places — 20
judged states, 0 misjudged. The honest bundle is accepted; a skip recorded as pass, an honestly recorded
non-pass, a bundle crediting another commit, a missing `testedCodeSha`, product dirt at capture, an untagged
4xx, a counter that disagrees with the records, and an empty artifact directory are each refused with the
reason named. One refusal is the intended kind: a bundle whose only dirty path is `apps/web/package-lock.json`
is still rejected by the gate, because the exemption lives in the probe, which reports that churn separately
under `appsWebLockfileChurn` — a runner rewriting a lockfile before the browser starts would otherwise
manufacture a red, while any other dirty path still counts against the witness.

**Landing.** Squash `a98cbdb67` (PR #2534) merged onto pre-merge main `f30d7f8b7` at 09:18:56Z, taking the branch head
`68016d76e` with it. The new main's tree is `7b6a07c85`, which is what `merge-tree` predicted for that pair, so the
tree that landed is the
tree that was gated. It gained 3 paths, all of them the unit's own: the prover counts extra 0, absent 0 and
shared-but-introduced 0. Each landed as the blob the branch carried —
`projects-scenario-e2e.mjs` `d214ab7b0`, `package.json` `6db5dc0a7`, `fix-log-scenario.md` `9fd38bb8a`.
`apps/web/e2e/preview-e2e.mjs` is deliberately absent from that list: the prover's third line reads it `21cf5fb60`
with `head == main ==
pre-merge main`, and `git rev-parse` repeats that digest at all three refs, so Line 1's text and this branch's became
one blob in the repository instead of two fixes landing side by side. The prover convicted both of its controls
(control planted tree convicted; control planted mismatch apps/web/e2e/adm006-industry-tab-v26.mjs convicted) and
reads `VERDICT: LANDING PROVED`.
Its records — `landed-proof-2534-a98cbdb67.txt`, `main-post-landing-read2.txt`, `pages-red-preexisting.txt`,
`witness-red-50265979718-attribution.txt` and their siblings — are parked with the lane's scripts under
`%LOCALAPPDATA%\cubi-gates\sc34-build\` rather than committed; this unit's records, by contrast, are all under
`docs/workspace/evidence/sc35-flyout-retry-2026-12-18` and are in the tree.

**Main after it, read rather than assumed.** Of the 6 checks the post-landing read lists, 4 were green and the 2 reds
are not this unit. `Deploy CUBI Web to GitHub Pages` run `50264973077` failed on the landed squash itself;
the same check had already failed on the 2 main heads the record lists before it (`50255338275` on `2f4af6819` at
08:16:59Z, `50248659833` on `341cc0896` at 07:30:29Z), and each of those heads is an ancestor of pre-merge main, so
the red is a pattern on main rather than a consequence of this merge. The red `Line 5 browser witness (full-stack
preview)` run `50265979718` did not test this tree at all: its own pin step
prints `PIN_SHA: 998e71470d80048f372d6ded3b0bcc76928412b8`, a Line 5 commit that `gh api .../compare` reports as
`status=diverged ahead_by=24 behind_by=43` against the landed squash, and the failing harness is
`global-change-v26.mjs`, not this unit's `projects-scenario-e2e.mjs`. The witness SC-34 does owe itself is on the
record: the page witness on the landed tip is run 50257842780 (`harness=projects-scenario-e2e.mjs`, `sha=68016d76e`,
19/19 pass, `WITNESS_ACCEPTABLE` — so the page half of that unit closed on a commit whose tree
equals main's.

**Forward reference.** The two `web` timeouts its row wrote down are the defect SC-35 cures below, in the harness
rather than by a rerun, and that retry landed as part of this unit.

### SC-35 — the workspace flyout open becomes a bounded, CI-tested driver (apps/web, 2026-12-18)

**What moved.** 3 product or test paths over the merge base `a834956c6`; everything else in the footprint is this file
and the two evidence bundles:
`apps/web/e2e/nav-flyout.test.mjs`, `apps/web/e2e/preview-e2e.mjs`, `apps/web/package.json`.

**Why, and where the red came from.** SC-34's row above writes down two `web` timeouts instead of smoothing them:
`WAIT_TIMEOUT: schedule flyout opens` on the docs-only head `b0178a431`, where rerunning the identical commit went
green, and the same label on the carry `9269ecbea` — both on the `apps` tree
`a8d969a3e1f6ae03c8452362df52d6342ff42507`, over which that leg had
already gone green at 8 other commits. Reading the harness at those lines gave the mechanism instead of a label: the
retired `openWorkspaceMenu` clicked `[data-nav-flyout-toggle]` once, only while the flyout was
hidden, and then `waitFor` gave `<menu> flyout opens` its default 20,000 ms. A click that the render following project
creation swallows leaves nothing to re-dispatch it, so the leg dies on a timer. Rerunning is not a repair, and the
harness is shared with other legs, so the fix had to be visible to CI.

**The step now.** `openWorkspaceMenu(page, menu, { maxDispatches = 3, probeBudgetMs = 2000 } = {})` is exported from
`apps/web/e2e/preview-e2e.mjs` and the scenario calls it for
both flyouts (2 call sites, `schedule` and `control`). Each attempt returns a record (`attempt`, `flyoutPresent`,
`alreadyOpen`, `clicked`), the flyout is re-clicked only while it is still hidden, and the two
existing telemetry entries carry those dispatches. The authoritative give-up wait and its label are untouched, so a
lane that greps for `WAIT_TIMEOUT: <menu> flyout opens` keeps reading the same text; a page that needs no click still
dispatches none; and a control that is never painted raises the named `FLYOUT_CONTROL_MISSING: <menu>` rather than a
`TypeError` on null.

**What did not move.** No assertion was relaxed to reach green: the retry is a precondition the scanner proves, the
harness's `record(` call count is 125 before the retry and 125 after it, so the leg's recorded-check total is
not a number this unit touched, and the footprint above keeps every product path inside `apps/web/e2e` and
`apps/web/package.json`.

**Tests.** `apps/web/e2e/nav-flyout.test.mjs` declares 14 tests and is the last step of `npm test` in
`apps/web/package.json`, which is the step the `web` job of `.github/workflows/web.yml` runs. Of those, 11
exercise the shipped routine against a fake document that executes the harness's own in-page expressions rather than
matching them as text, and reproduces `Page.evaluate`'s and `Page.waitFor`'s contracts, including the exact
`WAIT_TIMEOUT: <label>` text and the `Error: ` prefix a CDP exception description carries. The planted pages cover
already open, opens on the first/second/third click, the single-dispatch page that must go red, never opens, no
flyout, no toggle, control never painted, surface never current, and an unmapped selector, which the fake refuses as
`FAKE_HOST_MISSING_SELECTOR` so a driver that starts reaching for a new control cannot pass by being ignored. The
remaining 3 cases read the shipped source with the scanner.

**Controls.** `mutant-control.txt` plants the single anchor `{ maxDispatches = 3, probeBudgetMs = 2000 }` in the
shipped harness (blob `bba86f7d6` rewritten to `1e0e3822e`, count asserted 1), runs the suite, and convicts it: 5 red
tests with `# fail 5`. It then restores the
file byte-identically (restore `bba86f7d6`, claimed `True`) and runs the suite green at `# pass 14`. The record's
provenance block also notes that the suite's own `MUTANT:` case is *not* among those reds, because it passes
`maxDispatches: 1` explicitly and expects the timeout — the conviction comes from behaviour, not from prose. The
scanner is run over the retired one-step text as well and must convict it, and a final wait handed a borrowed 60 s
budget or a single-dispatch default is likewise read as a regression (`NEGATIVE CONTROL` cases
13 and 14).

**A method note that cost a silent verdict.** This file does not patch `process.stdout.write` to read the harness's
log line, because in this suite's shape Node v26.10.0's reporter dropped the verdict of the test
declared immediately before the intercepting one. `node26-verdict-drop.txt` measures it: 4 bisected variants each
declare 13 or 12 tests, plan one fewer, and still print `# fail 0` — the drop is silent. The same file with the
assignment removed (v5) reports 13 of 13, and a 3-test file that intercepts without importing the harness (intercept)
loses nothing, so
interception alone is not the trigger and no mechanism is claimed here — only that the silent shape exists, and that
an instrument which can eat a neighbour is worse than the red it explains in a harness shared with other legs. The
dispatch count is therefore asserted on the value the driver returns, and the log wording is asserted against the
harness source by the scanner. The neighbour rule was recomputed by the builder from each variant's own source and
report, and holds for 4 of 4 (rows v0 v1 v2 v3).

**Carried with it.** SC-33's capability landed but its fix-log row never did: the entry shipped with TODO placeholders
and the splice tool refused to place them. It is filled here from the records that already ran (`fill-sc33-row.py`,
whose selftest judges 36 planted states and reads 36 correct), and running that splice is
what exposed a real defect in it — the entry block was built in CRLF and the finished text was converted to CRLF
again, so every line landed as a doubled carriage return and 109 lone CRs would have entered the ledger's blob. A
bare-LF guard cannot see that, so the rule was fixed in the instrument, `check_ledger` now counts lone CR,
the selftest grew a planted case for it, and
`docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/logs/splice-repair-sc35.txt` runs the committed pre-fix
tool and the fixed one against the same HEAD-state ledger: the first writes bytes 247736 with lone CR 109, the second
writes bytes 247627 with lone CR 0, and they are equal after exactly one substitution. The file this unit ships is
the second one's output, which is why that record reads `VERDICT: SPLICE DEFECT FIXED IN THE INSTRUMENT AND LEDGER
RE-DERIVED`.

**Boundary.** No backend, API, migration or UI behaviour changed, and no new Help capability is claimed: this unit
makes an existing claimed journey's `web` leg deterministic, which is what SC-34's row recorded as owed rather than
cured. The branch's commits over the merge base, and the paths each one touched, are listed in the pull request body, which
is regenerated from git rather than retyped.

**Landing.** Squash `76ccabfd0` (PR #2551) merged the gated head `e71949eac` onto `a834956c6` at 2026-12-18T23:04:34Z (tree `32c5697f3391`), and landing was 
proved by tree equality rather than ancestry, which a squash destroys: the squash tree equals the pre-merge `merge-tree` prediction `32c5697f3391`, `git diff --name-only a834956c6 76ccabfd0` returns exactly the gated head's 45 paths over 
their merge base `a834956c6`, and each of those paths holds the gated head's blob rather than a hand-resolved copy.
Three planted states — an earlier first-parent tip, a rewritten unit blob, and a dropped landed path, built as unreachable synthetic commits so that no ref moved and no tracked file changed — were each convicted by the check meant to catch them, so the PASS is not a shape every input produces (`logs/landing-squash-76ccabfd0.txt`).
The legs that can read this unit were green on the gated head: `typecheck (apps/web)`, `web`. The `Test` step's own roll-up for this 
suite reads `# tests 14` and `# pass 14` — the last roll-up in the step, because `node --test 
e2e/nav-flyout.test.mjs` is the final command of `npm test` — with 0 WAIT_TIMEOUT line in the whole log; 
the witness is `ci-web-50402941341.txt`, run head `e71949eac`. `test (3.11)`, `test (3.12)`, `test (3.13)`, `typecheck (apps/client-sync)`, `typecheck (apps/desktop)`, `typecheck (apps/mobile)` also came up green, and 0 of the 45 paths this branch changed lie 
under `src/` or `tests/`, so those legs cannot see this diff. 3 of the landed paths are the unit's product 
paths (`nav-flyout.test.mjs`, `preview-e2e.mjs`, `package.json`); the rest are this ledger and the two evidence bundles.
The one red is `Vercel – cubi-web-preview`, whose own description reads `Deployment rate limited — retry in 24 hours.`; 3 of the 12 other open PRs I read carry that same 
check with that same text, so it is the account's build-rate ceiling at this hour rather than this diff's result.

### SC-36 — p.20's fork (corpus 15418-15424) gets its dialog: the Copy Baselines surface is rendered, answered, and bounded by the tab (backend + apps/web, 2026-12-19)

**What moved.** 10 paths over the merge base `7b979b725`: `src/construction_pm/scenario_api.py`,
`src/construction_pm/http/scenario_routes.py`, `src/construction_pm/preview/runtime.py`,
`tests/test_scenario_service.py`, `tests/test_scenario_http_routes.py`, `apps/web/src/scenario-api.ts`,
`apps/web/src/scenario-copy-baselines-dialog.ts` (new), `apps/web/src/scenario-copy-baselines-dialog.test.ts` (new),
`apps/web/src/main.ts`, `apps/web/e2e/projects-scenario-e2e.mjs`.

**Where the clause came from.** After SC-35 the matrix-derived queue was empty, so this unit is mined from a residual
clause inside an already-cited page rather than from a new row. G57535-02 printed p.20 of 61 (corpus 15418-15424) makes
Create Reflection branch on one fact: "If the project does not contain any baselines, the system responds by creating a
reflection. Otherwise, the system responds by displaying the Copy Baselines dialog box. For any baselines you want to
copy, mark checkbox(s) in the Copy column of the Copy Baselines dialog box and click OK." The dialog's own definition
(corpus 30097-30107) names its three columns and bounds the third: "Project Baseline: A read-only checkbox column that is
marked if the baseline is selected as the project baseline. You can select which baseline is the project baseline in the
Assign Baselines dialog box", and "Copy: Mark this checkbox to select a baseline to be copied. ... you can select multiple
baselines up to the maximum number of baselines permitted at the Admin Preferences dialog box."

**What was actually missing.** Not the read: `ScenarioService.create_reflection` has accepted and validated
`options.copy_baselines` since the copy feature landed, and `tests/test_scenario_service.py` pinned it. The missing half
was the *surface and the number*. No product surface ever rendered the dialog or sent a marked set - the only client that
named the option was `apps/web/src/scenario-api.test.ts:145`, a transport fixture - so the operator whose source had
baselines got the reflection directly, which is the sentence's other branch; and the Admin Preferences ceiling had no
enforcement site anywhere in CUBI, because CUBI implements no project-copy operation - the reflection create is the
operation that copies baselines with a project.

**The read.** `GET /api/projects/{id}/scenario/copy-baselines`, contract `cubi-scenario-copy-baselines.v1`, answers
`{kind, source, baselines[], max_copy}`. Its rows come from the same `self._baselines.list(source_scope)` the create
validates an answer against, so the ids offered and the ids accepted cannot drift. The marker is read from the `PROJECT`
role slot of the baseline-assignment store - what the Assign Baselines dialog writes - and not from `baseline_type`, so a
`PRIMARY` baseline that is not the project baseline is unmarked, and a slot aimed at current project data marks nothing.
`max_copy` is the tab's `baselines_copied_with_project`, or `null` for an account that is not bound. The route is a read
like menu-state and source-links: `tests/test_scenario_http_routes.py` takes the reflections list on either side of the
call and requires it unchanged, refuses POST with 405 `METHOD_NOT_ALLOWED`, and refuses an anonymous GET with 401
`SESSION_REQUIRED`.

**The ceiling.** Enforcement reuses the code the product already had: `P6DataLimitPolicy.check_count` with
`BASELINE_COPY_COUNT_LIMIT_REACHED` and the `{kind, limit, value}` detail the other Data Limits refusals send, converted
to `ScenarioError` so the create's refusal shape is unchanged. It counts baselines after duplicates collapse, because the
Help counts baselines marked, not clicks, and a set that exceeds the ceiling is refused rather than truncated to the
first N - a reflection that quietly holds fewer baselines than the operator chose would be the worse answer. The check
runs before any write, so a refusal leaves the register, the source and the journal untouched.

**The client.** `apps/web/src/scenario-api.ts` parses the answer strictly - a foreign contract version, an absent
`max_copy` (which `undefined` would silently read as "no limit"), a duplicated baseline id, a non-array rows field, an
unlabellable source, or a row whose read-only marker is missing are all refused as an invalid response, and the dialog is
never half-painted. `scenario-copy-baselines-dialog.ts` renders exactly Help's three columns, with the first printed as
the single heading corpus 30099 gives it ("Project Name / Baseline Name"), the project-baseline marker as a disabled
checkbox that carries state but is never actionable, and the Copy column bounded by the read's own number: at the ceiling
the unmarked rows arrive disabled and the column's documented refusal is printed, while clearing a mark is always allowed,
because a dialog that froze at the ceiling would trap the operator with the wrong set chosen. `main.ts` runs the fork, and
`selection === null` (no baselines, or a deployment whose read answers `ROUTE_NOT_FOUND`) keeps the previous create call
byte-for-byte.

**Tests.** `48 passed` in `tests/test_scenario_service.py` and `24 passed` in `tests/test_scenario_http_routes.py`
on the merged head - 65 of the 72 pre-existing and 7 new; the baseline-named subset alone answers `8 passed` and
`1 passed`: the read answers the dialog and writes nothing, the marker follows the
slot not the type, a baseline-free source answers an empty list, a selection beyond the ceiling is refused and writes
nothing while an in-ceiling selection copies, the ceiling counts baselines not clicks, and the platform-owner account is
not bound. On the web side 28 pass across `scenario-copy-baselines-dialog.test.ts` and `scenario-api.test.ts` (14 of them
new), 67 pass across the three touched suites together with 0 failures, `npm run typecheck` is 0 errors, and
`tests/test_help_quote_pairing.py` is 7 passed.

**Harness.** `apps/web/e2e/projects-scenario-e2e.mjs` gained `clickCreateReflection(page, marks)`, which carries
p.20's procedure (corpus 15418-15424) to its end whichever branch the source produces, and answers OK with nothing marked
by default so the seven steps
that only need a reflection keep their exact previous meaning now that S8 leaves a real baseline in `preview-rps-01`. The
new S8b step is the browser witness for the surface: it compares the rendered rows against the route's own answer, reads
the three headings, proves the project-baseline marker is disabled and agrees with the slot, checks the counter against the
same read's `max_copy`, requires Cancel to leave the register and its notice untouched, then marks one baseline, clicks OK,
and reads the reflection's baseline list back over its own route to prove the copy carried exactly the marked baseline and
nothing the operator did not mark. S7's forced click on a disabled command now goes through the same read-first fork, so a
`copy-baselines` refusal on the shared source is tagged expected by the rule that already tags its 403.

**Not weakened, and what did not move.** No existing assertion was relaxed: the fixtures hold at most 2 baselines against
a default ceiling of 50, so every pre-existing scenario test still passes unchanged; `options: true` keeps its meaning;
the unknown-id refusal still precedes the ceiling refusal; and nothing here writes the project-baseline slot, which belongs
to the Assign Baselines dialog (DEC-014 - one field, one writer).

**Register.** The three CI python legs found exactly one failure on the merged head, and it was this unit's own:
`tests/test_help_booklet_register.py::test_named_cross_document_citations_are_found_and_placeable` pinned the
cross-document page set to `{68, 61}`, while `src/construction_pm/scenario_api.py:846` carries the Administration
clause that bounds the ceiling - written there as `G57530-01 §4 p.39`, quoted in this row as a code span because the
row reports the address the code holds rather than adding a new one. The gate was strengthened rather than widened:
the register's walk finds five cross-document rows across three files - two in `src/construction_pm/scenario_api.py`,
one in `tests/test_scenario_service.py`, two in `tests/e2e_baseline_inactivation_witness.py` - and the old pin said
nothing about which, so a sixth row in an unrelated file, or the loss of the witness that gives the `p.61` rows their
meaning, would have stayed green. The census now names the five (file, page) pairs, requires every one of them to
place on the administration sheet, and keeps the page set as `{39, 61, 68}`. Nothing was skipped, xfailed, deleted or
loosened; `tests/test_help_booklet_register.py` is 26 passed on this tree, with the register's own references
(`docs/workspace/reference/v26-source-register.md` and SC-22's `enumerate-cites3.py`) read alongside it, and
`tests/test_help_quote_pairing.py` stays 7 passed with the ledger's blind count unmoved.

**DOCUMENTED DIVERGENCE.** Two, both recorded rather than hidden. (1) Help's sentence names the "Admin Preferences dialog
box" of the desktop product; CUBI's authority for that number is the Administration Data Limits tab's
`baselines_copied_with_project`, read through the existing policy rather than a new store (DEC-014), default 50. (2) The
platform-owner account is returned `max_copy: null` and is never bound; that exemption is not a Help clause but the
owner's 2026-12-06 instruction already recorded in `src/construction_pm/p6_data_limits.py:407-423`, reused here so one
account means one thing across gates and limits.

**CI witness.** Local memory is below the floor this line's browser leg needs, so the page verdict is taken on GitHub
Actions through `.github/workflows/line5-browser-witness.yml`, dispatched from main with `sha` pinned to this branch's
head and judged by `ci-witness-verdict.mjs --expect=<sha>`. Seven runs, and the first two are kept rather than
forgotten. Run 50427903836 (`f06c496e1`): S1-S8 green, S8b red on `PAGE_EVALUATION_FAILED: SyntaxError` - the step
built `fetch("/api/projects/${JSON.stringify(source)}/…")` inside a Node template literal, so the browser received the
id between two sets of quotes; repaired in `ba8f72faa` by concatenating with `encodeURIComponent` the way lines 1081,
1293, 1686 and 1734 of that file already do. Run 50428624846 (`ba8f72faa`): the step reached the dialog, passed its
headings, rows and marker, and stopped on an empty read-only sentence - behind which was a product defect, not a probe
mistake: `mountCopyBaselinesDialog` created its own `<dialog>` and assigned the renderer's output to its `innerHTML`,
and that output is itself a `<dialog>`, never shown and therefore `display: none`, so the operator would have met an
empty box while every string assertion stayed green. Repaired in `a052a4506` (host `<div>` + `showModal()` on the
renderer's single dialog + delegated `change`/`click` + the `data-copy-baselines-readonly` hook), and guarded so the
class cannot return: the suite asserts exactly one `<dialog>` in the rendered markup, and S8b now reads the hook count,
`innerDialogs`, the computed display and the bounding boxes of the dialog and its first row. Run 50429795348
(`a052a4506`) is the accepted witness: `verdict=GREEN status=passed scenarios=20 pass=20 fail=0
gitHead=a052a4506 testedCodeSha=a052a4506`, `VERDICT ok artifacts=1 red=0 fixtures_skipped=0`, `WITNESS_ACCEPTABLE`,
with `apiFailures=0 consoleErrors=0 exceptions=0 skipped=0`. Run 50431670523 re-took that verdict on the merged head,
which carries the other line's product paths, and reads `verdict=GREEN status=passed scenarios=20 pass=20 fail=0
gitHead=51c077e4e testedCodeSha=51c077e4e` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0` and
`WITNESS_ACCEPTABLE`, so the accepted page witness names the tree that lands rather than the one that predates the
carry. Main moved again with product paths - #2567 rewrote part of `apps/web/src/main.ts`, the one file that unit and
this branch both touch, and #2563 landed `apps/web/e2e/witness-boot.mjs` - so the carry `f437d2b02` brought 96 paths,
84 of them under `apps/`, `src/` or `tests/`, and run 50467805626 re-took the verdict on that head:
`verdict=GREEN status=passed scenarios=20 pass=20 fail=0 gitHead=f437d2b02 testedCodeSha=f437d2b02` with
`VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=f437d2b02` and `WITNESS_ACCEPTABLE`, `apiFailures` and
`consoleErrors` and `exceptions` empty in the artifact itself. Main moved twice more with product paths: #2574 (PCT-001 Tools to Approvals to Status Updates, 42 of its 60 paths under `apps/`, `src/` or `tests/`) and #2573 (39 documentation paths), so the carry `ca9a482ae` brought 99 paths over its first parent and run 50471859703 re-took the verdict there: `verdict=GREEN status=passed scenarios=20 pass=20 fail=0 gitHead=ca9a482ae testedCodeSha=ca9a482ae` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=ca9a482ae` and `WITNESS_ACCEPTABLE`, the artifact naming no `apiFailures`, `consoleErrors` or `exceptions` and the harness tally reading `expected 2` for the S7 403 and the S9 409 the harness tags itself. `apps/web/src/main.ts` was the only path either side edited twice over, and the carry proof in `logs/carry-proof-ca9a482ae.txt` records the merged file at 8767 lines out of an 8665-line base with 89 added by this branch and 12 by main, losing nothing from either. The next lag, #2577, is 3 documentation
paths with 0 product paths, which is why no seventh run is owed for it. The next two arrivals were not
documentation: #2578 added `apps/web/e2e/witness-boot.test.mjs` beside a screenshot-directory fix in three
`apps/web/e2e/wbs-*.mjs` harnesses, and #2579 replaced the module gate's legacy bridge with `MODULE_UNLISTED`
in `src/construction_pm/privilege_gates.py` - the module whose `ENGINEERING_PATH_PREFIXES` opens with
`/api/projects/`, the namespace every scenario below this dialog requests through. So the carry `3794e0253`
brought 10 paths, 6 of them product, with 0 paths edited on both sides, and run 50475285425 re-took the
verdict there: `verdict=GREEN status=passed scenarios=20 pass=20 fail=0 gitHead=3794e0253
testedCodeSha=3794e0253` with `VERDICT ok artifacts=1 red=0 fixtures_skipped=0 expect=3794e0253` and
`WITNESS_ACCEPTABLE`, the artifact again naming no `apiFailures`, `consoleErrors` or `exceptions`.
`logs/carry-proof-3794e0253.txt` holds that carry's three measurements. The seven run records, the artifacts'
 own evidence JSON and
the harness logs are in `docs/workspace/evidence/sc36-copy-baselines-dialog-2026-12-19/`; screenshots stay in the
Actions artifacts rather than in the repository. The five green artifacts are five different blobs
(`df7610464`, `3baa1fec7`, `6e4897581`, `fbf98cb18b`, `1703be78d`), each naming its own `gitHead`, so no two runs are one measurement quoted twice. All five green harness logs are exactly 5721 B, not just the last two:
a green run's log differs from the next only in the sha it names and the port the preview was given, so their
separation rests on five digests (`a91476927`, `e527060c0`, `33906dfdd`, `059ae36a4`, `fd2b68703`) and never on
their sizes. The earlier run-6 wording named only the fifth and sixth because the seventh had not been copied
in yet; re-measuring the folder found the third and fourth the same size, which is why size is not quoted as
evidence of separateness anywhere in this row.

**Instruments.** This unit's landing instruments were checked before they were trusted with a merge, and two defects
found their way out of that. `scripts/land-sc36.py` had been carried forward from SC-35's lander and still spoke in
that unit's words: it posted a squash body beginning `SC-35:`, wrote its landing record into SC-35's folder, and called
the tree-equality prover without naming which unit was being certified. Rather than copy the prover a second time, it
was generalised - it now takes `--unit`, defaults to the folder it was written for, and derives its verdict tag from
that folder, so SC-35's recorded invocation and verdict string are unchanged while SC-36's landing is certified by the
same three measurements instead of by a duplicate free to drift. The same read found a lying measurement line in that
prover: it printed "all N are the unit's own" precisely when paths had landed outside the unit folder, and now prints
the partition it counted (`35 under …, 10 outside it` on SC-35's own landing). SC-35's two parked logs still quote the
old sentence, which is what that run printed; the ledger rows for that unit are untouched, and the repair belongs here
because it is this branch that changes the instrument. The carry prover earned two fixes before its output was
parked. Its overlap census rebuilt the base file's line set once per added line, so a first attempt was still
inside that loop when its 600-second cap ended it - archived as no-verdict rather than as a red - and reading
each side once made the same proof finish in 3 seconds with byte-identical output, re-run twice to confirm.
Its check 3 also judged the live `origin/main`, which convicted a correct carry for nothing but main having
moved afterwards; it now judges the parent that was merged in, which is the claim, and prints main's later
move as a lag census with its product-path count. That is the difference between a broken merge and a busy repository.

### SC-37 — the pp.24-25 menu witness boots on CI instead of dying on its own plumbing (harness, 2026-12-19)

**What this unit is.** `projects-scenario-menu-state-e2e.mjs` is the browser witness of the right-click menu on a scenario register row. Help
asks and answers that menu's behaviour on p.25 of 61 in one line each: "Q. Why is the Merge Reflection into
Source Project disabled?" and "The source project has been checked out". The file came from SC-12 and had
never finished a run: Actions run 50413514962 died inside scenario P3 with `PAGE_EVALUATION_FAILED:
TypeError: (intermediate value).then is not a function`, and the gate then refused the whole artifact for
`no_evidence_json` - a browser leg that looked fine in its steps and proves nothing, because an empty artifact
directory is not a witness. Six defects in the probe are fixed here, two more came out of making the witness
honest rather than merely alive, and three more were imposed by main's boot contract; the product it probes was
answering correctly all along, which is why P1 and P2 passed against the live routes on that dead run.

**The six, and what each was measured against.** (1) Two `page.evaluate` bodies mixed `await` with `.then` on
the same Response; both now use the shape the same file already uses at `readMenuState`, and that shape is what
the parse gate below judges. (2) Four URLs interpolated a JS variable straight into a quoted path; they are
wrapped in `encodeURIComponent`, the idiom `projects-scenario-e2e.mjs` uses and the one that cost run 50427903836
its green. (3) `record()` spread its detail object after `status`, so P5's HTTP status overwrote the scenario
verdict, and the CI gate counts `status === "pass"` per row - a fully green browser leg would have been refused
for the shape of one record; the recorder now puts `status` last and P5 reports `answerStatus`. (4) The report
folder was named `projects-scenario-menu-state` while the gate looks in `apps/web/e2e/artifacts/<harness base>`,
so the artifact was unreachable by construction; the name now matches the working harness. (5) The report
carried `gitHead` but no `testedCodeSha`, no `status`, and no counters; those come from `stampWitnessReport` in
`apps/web/e2e/witness-boot.mjs`, the shared boot module that landed on main through SC-35's carry, together with
the harness-error bundle so a death before the report object exists reads as a failed witness instead of as no
artifact at all. (6) `mkdirSync` ran at module load, so a run that never booted anything still left two empty
directories behind; both creates moved to the point of first use, in `capture()` and in the report writer.

**Two more, found while making the witness honest rather than merely alive.** The first is why this unit almost
shipped a red for a correct product. The harness counted every failed HTTP response into `apiFailures`,
including a menu-state read that DEC-014 says may legitimately answer nothing, so the gate would have convicted
the run for an answer the service gives by design; the filter now names that route, and the
`assert(preview.disabled === true, ...)` assertion the p.25 clause depends on was pinned as untouchable inside
the instrument that edits this file, with a planted mutant proving the guard convicts anyone who weakens it. The
second is P3's refresh. The product paints that menu from a cache and refetches it when the row is right-clicked,
so the *next* menu is the current one - SC-27 and SC-28's synchronous-menu decision, recorded as DEC-014 with
the rule that a stale read may remove an entry but never invent one. P3 slept and then asked the menu to already
know a state that the UI-performed action had not yet been re-read for. It now drives one probe round and waits
on a counted `menu-state` response rather than on the clock, so its own failure message distinguishes "the
service never answered" from "the menu was wrong".

**Three more, imposed by main's boot contract.** Carrying main in brought a rewritten `witness-boot.test.mjs`,
and that guard convicted this harness three times before it released it: the Usage header advertised a
`127.0.0.1:4174` attach point no CI job serves; the boot was handed a local alias of the preview address instead
of the module-scope `baseUrl`, so the guard's boot pattern never matched and the health call still read the
retired copy; and the teardown wrote the artifact before releasing the runtime. Each answer is a property of the
shipped file rather than a promise in this row - `logs/boot-guard-attribution-733047111.txt` runs the guard,
quotes every conviction out of the transcript that recorded it, and re-reads each answer off the bytes. The same
record separates the one red that was *not* this unit's: before the carry the guard read harness lines with
anchored patterns, and this host checks text out with CRLF, so a sibling harness's stamped write looked unstamped.
Main's `normalise()` closed that, and the sibling's blob is the same bytes on both sides, so the difference was
the guard rather than the harness.

**What this witness does not claim, and where that clause lives instead.** p.25 also answers "Q. What happens if
the merge fails?" with "The system responds with a message that the merge process failed, creating the
prmReflectionMerge.log file in the temporary directory, and notifying of log file's location." No menu state on
this composition can drive it: every refusal the UI can raise is a guard refusal raised before the transaction,
and that clause describes a merge that began and rolled back. The harness therefore records it under
`limitations.mergeFailureLogNotification` and does not score it, while the behaviour stays pinned by
`tests/test_scenario_merge.py` (the file is written, its section appends on a second failure, and its path is
handed to the caller through the error detail) and `apps/web/src/scenario-merge-dialog.test.ts` (the notice names
the log location in both interface languages, and reports a refusal that never reached the write, or an unwritable
temporary directory, as what it is rather than papering over it with a path nobody can open). That sentence is the
third of the three this row has the checker verify: it is quoted here as a limitation and a hand-off, not as
something the browser saw.

**Instruments.** Every edit to the harness goes through `scripts/patch-sc37-harness.py`: 37 anchor-counted
edits, 10 forbidden patterns, 15 required needles, 10 untouchable strings and one ordering rule, applied in order
with a refusal if any count is not the one declared. Its `--selftest` drives 24 planted mutants, each convicted
by the guard named on its own line, releases the fully patched text, and convicts the untouched one. Body discovery moved off a
regex onto a lexical scanner (`scripts/splice-sc37-scanner.py`) that tracks backticks, interpolation nesting and
the regex-vs-division state; its 6 planted controls print what the replaced pattern would have counted - the
first plants a comment spelling a template assignment, where the pattern sees two body starts and the scanner
finds one - and the gate judges 24 page-evaluation bodies identically before and after the edits, up from 20
because the scanner also reads `page.waitFor` bodies. `scripts/mk-sc37-pristine.py` materialises the pre-edit
blob as CRLF so a record is written against the text the anchors were authored on. `scripts/mk-sc37-records.py`
writes the two static records from its instruments' own output only, and refuses if a verdict line is absent.
`scripts/mk-sc37-green.py` copies the evidence JSON into this bundle, runs the verdict tool against the copy
rather than the download, and quotes the runner's gate lines by taking the last line that says them: its
`--selftest` convicts an echoed `echo "WITNESS_ACCEPTABLE"` command line, because quoting a command as if it
were output is exactly how a record starts certifying a sentence nobody printed. Two green runs write the same
bundle path, so `scripts/mk-sc37-supersede.py` restores the earlier run's report out of git into
`artifacts/superseded-run-50510744604/` and annotates that record with the blob ids it reads back; its own
control flips a byte and requires the id to move, because blob equality checked against itself proves nothing.
Two records close the unit rather than a summary typed over it: `scripts/mk-sc37-bootguard.py` writes the
boot-guard attribution only if the guard is green on this tree and every conviction it quotes is in the transcript
it names, and `scripts/mk-sc37-ledger-record.py` re-measures this row in the tree that carries it - census,
pairing gate, numstat, blob ids, and a four-state selftest of its own quote test - so a row whose sentence later
drifted out of the ledger would be caught by the tool that certifies it.
This row's splicer carries a six-state `--selftest` of its own, reads the three Help sentences above back through
the committed checker before it will write them, with a fabricated sentence as the control that keeps that check
honest, and re-measures every count in this paragraph from the instrument it names, so a stale number in the row
is a refusal rather than a typo.

**Witness.** Actions run 50518435077 on head 733047111, the tree this branch ships, judged by
`docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs --expect=733047111` both on the runner and on the
copy committed here: `status passed pass 5 nonpass 0 skipped 0 exceptions 0 consoleErrors 0 apiFailures 0
expected 1`, `harness_exit=0`, `VERDICT ok artifacts=1 red=0`, `WITNESS_ACCEPTABLE`, and the evidence JSON
reading `verdict=GREEN ... gitHead=733047111 testedCodeSha=733047111` - the same sha, which is the point: the
witness measured the tree the branch ships. Five scenarios, five passing, including the two that used to kill
the run: a checked-out source and an already-merged reflection, each with its menu item disabled and carrying
the reason sentence. An earlier run, 50510744604 on 52592d3d9, was green as well and stays in the bundle as
history with its report restored beside this one; it measured the harness before main's boot contract arrived,
which is why the row points at the later run for the shipped bytes. Its five screenshots came back
byte-identical between the two runs, which is the reproducibility the deterministic fixture is meant to give,
and both records digest them. Screenshots are not committed, following SC-36's row; the images stay in each
run's artifact.

**Numbers that moved.** The citation census over the shipped harness reads 6 cite rows and 4 blind against the
ceiling of 4 that `tests/test_help_quote_pairing.py` holds for this file, and 0 of this unit's 134 added lines
carry a printed-page address: the repair is about the harness's plumbing, not about the booklet. The pairing
gate is green on the tree this row lands on, and the ledger's own census is re-measured by this splicer after
the append, which is the only edit in the unit that can move a cite count.

### SC-38 — After merging: Replace reflection refreshes the reflection from the post-merge source (p.22-23, p.113-114; 2026-12-20)

**What moved.** Product code on both sides of the dialog: `src/construction_pm/scenario_merge.py`
(`after_merging = "replace"` accepted, `_refresh_reflection` in the merge transaction,
`after_merging.applied` and `reflection_refresh` in the response and the journal),
`src/construction_pm/scenario_repository.py` (`reopen` on the protocol and both SQLite and
PostgreSQL adapters), `src/construction_pm/activity_master_repository.py` (`delete` with its
WBS assignment, SQLite and PostgreSQL), `apps/web/src/scenario-merge-dialog.ts` (Replace radio
reachable, state accepts replace, request carries `after_merging`) and
`apps/web/src/scenario-api.ts` (the request option type). Tests: `tests/test_scenario_merge.py`,
`tests/test_scenario_http_routes.py`, `apps/web/src/scenario-merge-dialog.test.ts`.
`docs/architecture/SCENARIO_SERVICE_DECISION_REGISTER.md` gains DEC-021 and DEC-003's visible
answer is updated.

**Where the clause came from.** Help G57535-02 printed p.22 of 61 (corpus 15540-15542) and the
dialog reference p.114 of 187 (corpus 33900-33902): "Replace reflection (x): Mark this radio
button to replace the reflection with an updated reflection based on the current data in the
source project after the merge." The Note on p.23 of 61 (corpus 15561-15562) bounds the
baselines: "If you choose the Replace reflection option, the new reflection will be created
with the same baselines that were in the original reflection." SC-16 refused Replace because
removing the reflection needed a project delete; DEC-021 takes the conservative path the
store allows: the same reflection project is refreshed in place from the source's post-merge
schedule (WBS, milestones, activities, logic links), its own baselines are left untouched,
and `ScenarioRepository.reopen` returns its link to open. Delete still needs that project
delete and stays refused (DEC-003). `.xer` backup stays refused (DEC-004).

**Atomicity and result.** The refresh runs inside the merge's single transaction after the
source writes and link stamp; a failure rolls the source back, leaves the reflection as it
was, journals a failed merge and surfaces `SCENARIO_MERGE_APPLY_FAILED`. A successful replace
journals `after_merging: {requested: "replace", applied: "replace", reflection_refresh: {...}}`
and leaves the link open, so an unedited refreshed reflection previews as
`SCENARIO_NOTHING_TO_MERGE`.

**Tests measured on this tree (2026-12-20).** `PYTHONPATH=src py -3 -m pytest
tests/test_scenario_merge.py tests/test_scenario_http_routes.py -q`: **76 passed** (includes
the new replace refresh, preview no-op, refresh-failure rollback and HTTP preview assertions).
The rest of the scenario family (`test_scenario_service.py`, `test_scenario_diff.py`,
`test_scenario_source_links.py`, `test_scenario_identity_fields.py`,
`test_scenario_manual_deletion_kinds.py`, `test_scenario_manual_deletion_records.py`,
`test_scenario_merge_concurrency.py`): **114 passed**. Web: `tsx --test` over
`scenario-merge-dialog.test.ts`, `scenario-api.test.ts`, `scenario-difference-report.test.ts`
and `scenario-copy-baselines-dialog.test.ts` **91 passed / 0 failed**; scenario-scoped
`tsc --noEmit` over the scenario sources and tests is clean (the full `apps/web` `tsc` could
not complete on this host's memory; CI's `typecheck (apps/web)` leg is the witness and the PR
waits on it).

### SC-39 — the Prior to merging .xer backup is built from the source stores and returned to the dialog (p.22, p.113; 2026-12-20)

**What moved.** New `src/construction_pm/scenario_xer_backup.py` builds a real XER document
with the repository's `P6XerCodec` from the source project's stored `PROJECT`, `PROJWBS`,
`WBSMILESTONE`, `TASK` and `TASKPRED` rows. `src/construction_pm/scenario_merge.py` accepts
`options.xer_backup = true`: preview answers `requested/created=false/would_create` with the
file name and table counts and writes nothing; apply builds the document before the baseline
capture and `_apply` writes, refusing with `SCENARIO_XER_BACKUP_FAILED` before any source
write when it cannot build, and returns the full document (`name`, `format`, `encoding`,
`bytes`, `sha256`, `content`) while the journal keeps only the identity (never the body).
`src/construction_pm/http/scenario_routes.py` maps the new failure to 500.
`apps/web/src/scenario-merge-dialog.ts` and `scenario-api.ts` make the checkbox live, send
`xer_backup` in the merge request, parse the optional block strictly, and download the
document when the merge completes; the e2e dialog-state assertion now checks the checkbox is
present, enabled and labelled.

**Where the clause came from and the boundary kept.** Help G57535-02's Preview Changes to
Project dialog puts "Create a backup file (.xer)" under *Prior to merging* (printed p.22 of
61, corpus 15538-15539; p.113 of 187, corpus 33884-33885): the file is meant to roll the
source back through an XER import. DEC-004 had refused it because the interchange API takes
caller-supplied rows; DEC-022 records the implemented assembly from the authoritative stores
and its boundary: the file round-trips through `P6XerCodec`, while applying it back to a
project remains the separate XER import path and is not claimed here. The desktop location
chooser is replaced by the browser's download prompt.

**Tests measured on this tree (2026-12-20).** `PYTHONPATH=src py -3 -m pytest
tests/test_scenario_merge.py tests/test_scenario_http_routes.py` → **79 passed** (includes
the pre-merge snapshot round-trip, preview shape, journal-without-content and
refusal-before-write cases). The rest of the scenario family (`test_scenario_service.py`,
`test_scenario_diff.py`, `test_scenario_source_links.py`, `test_scenario_identity_fields.py`,
`test_scenario_manual_deletion_kinds.py`, `test_scenario_manual_deletion_records.py`,
`test_scenario_merge_concurrency.py`) → **114 passed**; the citation and booklet gates
(`test_help_quote_pairing.py`, `test_help_booklet_register.py`) → **7 + 26 passed**.
`tests/test_help_quote_pairing.py` stayed green with no new page citations added to the
pinned files (the previous SC-38 counts are unchanged). Web: targeted `tsx --test` over
`scenario-merge-dialog.test.ts`, `scenario-api.test.ts`, `scenario-difference-report.test.ts`
and `scenario-copy-baselines-dialog.test.ts` → **94 passed / 0 failed**; scenario-scoped
`tsc --noEmit` is clean and `node --check` on `projects-scenario-e2e.mjs` passes. The full
`apps/web` `tsc` remains host-OOM locally; CI's `typecheck (apps/web)` leg is the gate.

### SC-40 — After merging: Delete reflection removes the merged reflection and its scoped rows in the merge transaction (p.22, p.113-114; 2026-12-20)

**What moved.** Project deletion now exists and is wired into the merge:
`src/construction_pm/preview/storage.py` (`PreviewStore.delete_project_rows`,
`PreviewProjectRepository.delete_for_user`), `src/construction_pm/postgres_project_lifecycle.py`
(`PostgresProjectRepository.delete_for_user`), `src/construction_pm/application/project_lifecycle.py`
(`ProjectLifecycleService.delete_project` / `supports_project_delete`) and
`src/construction_pm/application/project_lifecycle_api.py` (delegation).
`src/construction_pm/scenario_merge.py` accepts `after_merging = "delete"`: the deletion runs
inside the merge transaction after the source writes, the response/journal record
`after_merging.applied = delete` and the `reflection_deletion` counts, and a failed delete rolls
the source writes back. The dialog enables the Delete radio, `afterMergingExplanation` replaces
the old refusal note, and the legacy `delete_reflection` flag now points at
`after_merging = "delete"`. DEC-003 is closed for both Delete and Replace; DEC-023 records the
deletion mechanics and boundaries.

**Where the clause came from and the boundary kept.** Help G57535-02's Preview Changes to
Project dialog defines "Delete reflection (x): Mark this radio button to clean up the database
by deleting the reflection after merging it with the source project" (printed p.22 of 61,
corpus 15543-15545; p.113-114 of 187, corpus 33885-33887). The deletion is schema-discovered so
a table added by another line cannot leave an orphan; foreign keys are deferred in SQLite and
tables are deleted in dependency order in PostgreSQL. The append-only `scenario_merge` journal
deliberately survives the deleted project as the audit record (DEC-008), and the applied row for
this merge is written after the transaction commits. Shared reference projects refuse deletion,
and a composition whose project repository has no `delete_for_user` refuses `after_merging =
"delete"` before any write.

**Tests measured on this tree (2026-12-20).** `PYTHONPATH=src py -3 -m pytest
tests/test_scenario_merge.py tests/test_scenario_http_routes.py` → **82 passed** (includes the
full deletion sweep, preview no-op and failed-delete rollback). The rest of the scenario family
(`test_scenario_service.py`, `test_scenario_diff.py`, `test_scenario_source_links.py`,
`test_scenario_identity_fields.py`, `test_scenario_manual_deletion_kinds.py`,
`test_scenario_manual_deletion_records.py`, `test_scenario_merge_concurrency.py`) → **114
passed**; the citation and booklet gates (`test_help_quote_pairing.py`,
`test_help_booklet_register.py`) → **7 + 26 passed**. Web: targeted `tsx --test` over
`scenario-merge-dialog.test.ts`, `scenario-api.test.ts`, `scenario-difference-report.test.ts`
and `scenario-copy-baselines-dialog.test.ts` → **94 passed / 0 failed**; scenario-scoped
`tsc --noEmit` is clean and `node --check` on `projects-scenario-e2e.mjs` passes. The full
`apps/web` `tsc` remains host-OOM locally; CI's `typecheck (apps/web)` leg is the gate.

### SC-41 — project deletion obeys the p.24 source-delete answer and its lifecycle boundaries (tests, 2026-12-20)

**What this unit claims.** With SC-40's project deletion in place, the source-delete half of
p.24's FAQ ("The link is deleted from the source project field in the reflection") now runs
through the real lifecycle boundary rather than a raw test delete. `tests/test_scenario_source_links.py`
adds three pins:
- deleting the source through `ProjectLifecycleService.delete_project` removes the source and
  the `scenario_reflection` link rows, leaves the reflections as what-if projects whose
  Source Project field is empty (`unlinked`, not `orphaned`), and keeps the append-only merge
  journal;
- a shared reference project (`CUBI-DAM-001`) is refused with
  `PROJECT_SHARED_REFERENCE_READ_ONLY` and stays present;
- an unknown project is refused with `PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`.
The existing orphaned-link test stays as the defense for a link whose source vanished outside
the delete operation. DEC-015's delete-source bullet is updated to the new behaviour.

**Tests.** `PYTHONPATH=src py -3 -m pytest tests/test_scenario_source_links.py -q` → **13
passed**. The rest of the scenario family and the project lifecycle suite are unchanged from
SC-40 on this tree; the citation and booklet gates pass.

### SC-42 — the register's async column repaint reaches the register that asked for it (web, 2026-12-21)

**What this unit claims.** DEC-015's Source Project column has answered from the batch route since
SC-13, but the cell only filled after a page reload: `renderMainWorkspace` keys its render record by
the node it paints into (`#workspace`), while the callers that hold the app root — every async read
in `main.ts`, including `prefetchScenarioSourceLinks` — handed that root to `refreshProjectRegister`,
which looked the record up by the element it was given, found none, and returned. The same lesson is
already written down for `view.network-options` (`main.ts`, "handing over the container found no
record and the menu row silently did nothing in the served app"); this closes the register's copy of
it. Two further facts ride along:

- `refreshProjectRegister` resolves the record host (the container itself when it carries the record,
  otherwise its `#workspace` child) before the lookup, and renders from that host;
- the repaint carries the register's live `[data-scenario-operation-notice]` node across its own
  `outerHTML` swap, so making the column land did not silently erase the sentence that tells the
  operator what the create or the merge just did. Context menus and dialogs are untouched: both
  portals mount on `document.body`.
- `prefetchScenarioSourceLinks` keeps every caller's host instead of dropping it behind an in-flight
  read, and queues one follow-up read when rows appeared while that read was away, so a reflection
  created after the request left is still answered. A refusal clears the queue rather than starting a
  second read behind the caller's back.

**Tests.** `node node_modules/tsx/dist/cli.mjs --test src/workspace-view.test.ts
src/scenario-merge-dialog.test.ts src/scenario-api.test.ts` → **203 passed / 0 failed** (145 view
records, of which one is this unit's repaint pin). The pin is `a register repaint finds its record
through the #workspace host and keeps the operation notice`, and a mutation control proves it is
load-bearing: restoring the old `workspaceRenderHost` body, and removing the notice carry-over, each
turn that test red (`2 mutants planted, 0 survived`), with the file restored byte-identically.
The register's status-filter fixture gained the `querySelector` its repaint now uses, and its global
stand-in cleanup moved into `t.after` so a mid-test throw cannot leak a fake `document` into the
rest of the file.

**Page witness.** Scenario **S17** of `apps/web/e2e/projects-scenario-e2e.mjs` (contract
`cubi-scenario-register-mount.v7` → `v8`) witnesses the column from a live create in one document:
the header index and the cell's own attribute agree, the new row's cell names the source's Project ID
as a `<code>` label with zero editor controls and survives a double-click, ordinary rows show the
empty marker, every linked row is a What-If row, and the painted cell equals both
`GET /api/scenario/source-links` and `GET /api/projects/{id}/scenario` while a window marker proves no
reload happened. S17 can only pass on the repaired repaint, which is why it is the witness this row
owes SC-13 rather than a screenshot of it. The journey runs in Actions on the exact head
(`harness=projects-scenario-e2e.mjs`), so the record names the merged tree.

**First dispatch, and what it taught.** Run 50697002554 pinned the head correctly
(`gitHead=883547718 testedCodeSha=883547718`) and passed S1–S16 while S17 timed out on
`the new reflection row in the register`. That was the probe's bug, not the product's: S17 clicked
`scenario.create-reflection` and then waited for a row, but by then S8 has left a real baseline in
`preview-rps-01`, so p.20's procedure takes its second documented answer and opens the Copy Baselines
dialog. The wait that should have caught the create also passed instantly on the notice the register
keeps for the whole session — the same vacuity SC-36's helper was written to avoid, and the reason it
is now the only way S17 creates. The repair routes the create through `clickCreateReflection`, asserts
the success sentence that helper returns, and reads that same sentence back after the column repaint
inside the register, which turns the notice carry-over from a unit-test-only claim into a page fact.
Run 50704048392 then got all the way through the cell and failed on `the new row's status cell:
"فرضی"`: S17 follows S16, which pins the workspace to Persian, and the status assertion named the
English label. The probe now reads the locale off the header it located and compares the cell to the
label `projectStatusLabel` gives in that locale — an exact match in either language, so the fix
tightens the pin rather than widening it. The re-dispatched run is the record this row cites:
Actions run `50717655411`, `harness=projects-scenario-e2e.mjs sha=32262b5d1… ref_hint=main`, dispatched
2026-12-21 so the journey runs on the merged tree rather than on a PR head a squash makes unreachable. The gate has read that artifact:
`FILE projects-scenario-e2e/projects-scenario-evidence.json verdict=GREEN status=passed scenarios=21 pass=21
fail=0 gitHead=32262b5d1 testedCodeSha=32262b5d1 capturedAt=2026-12-21T03:30:01.762Z`, `VERDICT ok
artifacts=1 red=0 fixtures_skipped=0 expect=32262b5d1`, `WITNESS_ACCEPTABLE`, `harness_exit=0`, on
`target_commit=32262b5d1119d654304c5e94a2b33e62fd1148e5`. That closes the witness this row owed and changes no
claim above it: SC-42 merged on its unit and client evidence and on S1–S16's earlier green, and the twenty-one
journey scenarios now also have a CI artifact on a merged head behind them.

### SC-43 — the assistant reads a reflection the way the dialog reads it, and writes nothing (ai, 2026-12-21)

**What this unit is.** Help's reflection chapter (G57535-02 printed pp.19-24 of 61, with p.25's FAQ answers) is
mostly a chapter about *looking*:
which reflections a source has, what one row's state is, whether Merge is offered and why, what the last
comparison found. The assistant could already simulate an impact (the write-shaped `scenario.simulate_impact`)
but had no way to answer any of those without a page. SC-43 gives it `scenario.read_reflection`, one tool with
two modes — `source_reflections` (the list a source owns, capped at `MAX_REFLECTION_ROWS = 25` and reported
with `truncated`) and `reflection_detail` (one reflection, its menu state, its stored difference, its merge
history) — served by the same three services the dialog runs on
(`src/construction_pm/ai_action_scenario_read_tools.py`).

**Why it is not a merge wearing a read label.** The tempting implementation was `ScenarioMergeService.merge(dry_run=True)`,
and it is a lie: that path calls `self._differences.compare(..., persist=True)`, so a dry-run merge writes a
difference run. Advertising it as `action="read"` would make the gateway's `side_effect="none"` and
`approval_mode="none"` derivations false in the contract itself. The read is built from the five pure methods
instead — `get_reflection`, `list_for_source`, `menu_state`, `merge_history`, `latest_difference` — and it
reports the stored comparison rather than recomputing one, which is what `provenance.difference_recomputed =
False`, `merge_attempted = False`, `writes_performed = 0` state in every answer.

**One merge service, not two.** The composition moved: `ScenarioMergeService` is now constructed once, beside
`ScenarioDifferenceService`, and the object is handed both to `ScenarioHttpMiddleware` and to
`ScenarioReadDependencies`. Two instances would have been two authorities over one merge journal, and the
assistant's answer would have been able to disagree with the dialog's for reasons no test could name. The
sharing is pinned behaviourally, not by inspection: the tool's `menu_state` answer must equal, byte for byte,
the answer `GET /api/projects/{ref}/scenario/menu-state` serves.

**Refusals, named.** `AI_ACTION_SCENARIO_SESSION_REQUIRED`, `AI_ACTION_SCENARIO_READ_SCOPE_MISMATCH`,
`AI_ACTION_SCENARIO_READ_PAYLOAD_INVALID:<keys>`, `AI_ACTION_SCENARIO_READ_WRITE_FIELD_UNSUPPORTED:<keys>` (a
payload that carries a write-shaped word — `merge`, `apply`, `checkout`, … — is refused rather than ignored, so
an operator asking for a merge gets a sentence instead of a list), `AI_ACTION_SCENARIO_READ_TARGET_INVALID`,
`AI_ACTION_SCENARIO_READ_SOURCE_OUTSIDE_SCOPE`, plus the underlying `ScenarioError.code` passed through.
`qoder_capability_registration.py` maps the id to `project.read`, so the gateway derives `side_effect="none"`
and `approval_mode="none"` from the verb rather than from a claim in this file; `lexicon.py` teaches the
assistant the noun "reflection" for it and nothing else.

**Tests — measured on the merged tree, head `32262b5d1`.** `tests/test_ai_action_scenario_read_tools.py` (new)
**15 passed in 47.22 s**. Its load-bearing legs: the whole-database fingerprint (every table's ordered rows
hashed) is equal on both sides of two direct `tool.execute` calls, with `assert not moved` naming any table
that did move, and `scenario_run` scoped to the reflection answers 0; the fakes raise if the read calls
`merge()` or `compare()` at all; the positive control proves the fingerprint can see a write by persisting a
real comparison (`scenario_run` +1, `scenario_merge` unmoved) and then shows the read replaying that stored run
unchanged; and the assistant turn leg runs the actual `AIAssistantTurnOrchestrator` over the preview's own
composed tool list, so the answer arrives through the gateway path and only `ai_action_proposals` moves — read
as the journal, because a runtime does not journal an assistant read into `cubi_audit_event`. Siblings that
the merge-service relocation could break, run on the same head: `tests/test_scenario_http_routes.py` **24 passed
in 53.36 s**, `tests/test_scenario_merge.py` **58 passed in 47.73 s**,
`tests/architecture/test_ai_action_tool_contracts.py` **23 passed in 42.10 s** (schema, self-description,
calling convention, permission mapping, no-stale-mapping, no-mutation-as-read),
`tests/architecture/test_qoder_reverse_registration_boundary.py` **5 passed in 2.44 s**.
Composition counts re-measured by booting the preview: **57** ids in `runtime.ai_tool_names`, **56** with this
unit's id removed.

**What this row does not claim.** No production wiring: the read is registered by the preview runtime only,
exactly as `scenario.simulate_impact` is, and gap 6 of `docs/integrations/qoder-plugin/ASSISTANT_TOOL_REGISTRY.md`
stays open for both — a deployed scenario read needs the Postgres scenario stores wired first, which is not
this island's decision. No browser witness: the tool has no page surface, so its witness is the assistant turn
above, and the reflection flow's page evidence remains SC-12's harness (closed 2026-12-21, run `50708393265`,
`verdict=GREEN scenarios=5 pass=5 fail=0` at `2527aed38`) and SC-42's S17. Nothing in the Help parity matrix
moves for this unit: a new assistant capability is not a Help clause, and no row is raised without a witness of it.

### SC-44 — the register journey was structurally unpassable since SC-41, and v9 re-states it on the shipped menu (e2e, 2026-12-31)

**What this unit is.** The owner asked for one real page-level run of the difference-report witness
(**S13/S14**) and the fix of whatever that run proved broken, rather than another audit cycle. The run
happened, and what it proved was not a difference-report defect: it proved that
`apps/web/e2e/projects-scenario-e2e.mjs` — the instrument DEC-017's page witness, DEC-015's **S17** and the
2026-12-21 Copy Baselines walk in `docs/deploy/PRODUCTION_VERCEL.md` are all booked on — had been unable to
finish since the day SC-41 landed.

**The proven defect, measured before any edit.** First run of the series, worktree clean under `apps/web`
(`dirty 0`), contract still `cubi-scenario-register-mount.v8`:

```
[S1] a normal project row's context menu offers Create Reflection
  FAIL S1. a normal project row's context menu offers Create Reflection
status failed pass 0 nonpass 1 skipped 0 exceptions 0 consoleErrors 0 apiFailures 0 expected 0 dirty 0
E2E FAILED: ASSERTION_FAILED: unexpected menu items: [{"command":"scenario.create-reflection","text":"Create
Reflection","disabled":false,"reason":null},{"command":"project.delete","text":"Delete","disabled":false,
"reason":null}]
```

The journey aborts at its first leg, so S13/S14 were never reached at all — and the failure names the page's
answer precisely: the served row menu carries Help p.24's **Delete** next to the scenario command, enabled, with
no reason. That is the shipped product, not a regression: SC-41's `001d260accd9e66c5039aa825af84e3b4fc4eb62`
("the Projects register's Delete is routed, painted and witnessed in a served preview (SC-41, row 89)", PR #2708,
authored and committed 2026-12-22T16:35:46+03:30) is the commit that added `deleteItems` to every shape
`projectRowMenuItems` returns (`apps/web/src/workspace-view.ts:3596-3655`). This harness was last walked on
2026-12-21 at `2527aed38` (SC-42, PR #2632), and the last green artifacts of it are older than the landing that
voided them: CI `50717655411` at `32262b5d1` (`scenarios=21 pass=21`, 2026-12-21) and CI `50937593848` at
`2b0be91fb` (`status=passed scenarios=21 pass=21 fail=0`, `capturedAt=2026-12-22T00:46:59.977Z` — about twelve
and a half hours before SC-41 landed). Nine days of a witness that reads green in the registers above it and
cannot run.

**The fix.** `93f3cbf10` — `test(e2e): re-state the scenario witness's row-menu legs on the shipped menu (v9)`.
S1 now pins the two items a personal row actually answers (command, text, `disabled === false`, `reason === null`
for each), S3 pins the reflection row's three — Compare with Source, Preview Changes to Project, Delete — under
the same per-item discipline, and the contract moves v8 → v9 in both the report and the harness-error fallback.
No expectation was loosened to reach green: the only numbers that changed are two menu-item counts, and they
changed to what the merged code says. Both legs got stronger than they were, because the bare
`menu.items.length === N` rule they replaced asserted nothing about which command sat in which slot, while the
two menus' distinguishing first commands (`scenario.create-reflection` versus
`scenario.compare-with-source`) are now named — which is the anti-swap guarantee the comments had always claimed.
The read-only shape stays witnessed where it was: **S7** holds the shared-reference row whose Delete arrives
disabled with p.24's reason, so nothing about SC-41's guard went unasserted to buy this green.

**Instrument gate, measured.** `node --test e2e/harness-selectors.test.mjs e2e/witness-boot.test.mjs
e2e/witness-control.test.mjs` → **101 tests, 101 passed, 0 failed, 0 skipped** (`duration_ms 232979`, exit 0),
run against the edited harness before it was committed. `node --check` is clean on the file.

**Page witness — the artifact this row books.** Re-run on a worktree with nothing dirty under `apps/web`, so the
commit credited is the commit served. `docs/workspace/evidence/scenario-register-mount-2026-12-08/projects-scenario-evidence.json`:

```
contract cubi-scenario-register-mount.v9  status passed  gitHead 93f3cbf10  testedCodeSha 93f3cbf10
capturedAt 2026-12-30T21:12:05.008Z  passed 21  failed 0  skipped 0
exceptions 0  consoleErrors 0  apiFailures 0  expected 2  dirty 0
```

`status passed pass 21 nonpass 0 skipped 0 exceptions 0 consoleErrors 0 apiFailures 0 expected 2 dirty 0`, probe
exit 0, 29 screenshots. The two expected refusals are the ones the harness has tagged since SC-09/DEC-008: S9's
409 `SCENARIO_ALREADY_MERGED` on the preview route and S7's 403 on a shared reference's reflections. Pass records
run S1, S2, S2b, S3, S4, S4b, S5, S5b, S8, S8b, S9, S10, S11, S12, S13, S14, S15, S6, S7, S16, S17.

**What S13 and S14 say now (DEC-017's own legs, green for the first time since CI `50937593848` on 2026-12-22).** S13 (21:16:46.262Z) opens
the Display menu over the live grid of `preview-rps-01-R7`: the seven commands it offers are
`copy, select-all, find, find-next, print-preview, expand-all, collapse-all`, Find answers `1 of 1` inside the
`A100` band, and Copy reports `1 row copied.` against a one-line capture. S14 (21:16:56.679Z) collapses the node
holding `A100` and reads the print document inside the frame: paper `size: A4 landscape; margin: 10mm 10mm 10mm
10mm;` from `paperSource: application rule`, `printedRows 1` against `visibleRows 1`, `mergeMarks 1` surviving the
collapse, the note `Collapsed node: 1 difference (1 marked for merge) are not printed.`, the HTML command writing
`difference-report-preview-rps-01-R7-diff-cubi-preview-tenant-preview-rps-01-R7-99fd1859cfde5a00.html` at **2818
bytes**, and `printPassCalls 1` — one print pass on one sheet, with no page-stepping control to click, which is
the divergence DEC-017 records rather than a gap the operator discovers. `reportContract` is
`cubi-scenario-difference-report.v1`. The byte count and reflection id differ from DEC-017's original row (2538
bytes on `-R6`) because this is a fresh journey on a current tree, not a restatement of that one; every claim that
row made is re-measured here, and none of it moved the conclusion.

**Register prose that this run made stale, corrected rather than left to rot.**
`docs/architecture/SCENARIO_SERVICE_DECISION_REGISTER.md:56-58` still said the S13/S14 page witness "is queued
behind this host's resource gate and is recorded in the fix log when it runs, not before", written earlier on the
same day its own DEC-017 **Page-level witness (executed)** paragraph — `:950-961` before this unit, `:962-973`
after the header refresh that names it — declared that witness executed. The header refresh paragraph now records
the v9 walk and points at this row, so the file's two halves agree about what happened and when, and
DEC-017's executed block keeps its `v7`/`fb60749c1` numbers as the artifact they were.

**Limits.** This is a local witness on a branch head (`93f3cbf10`), which is exactly what the bundle's
`dirty 0`/`testedCodeSha` pair exists to say honestly; it is not a CI artifact, and no merge or deployment is
implied by it. The 21-leg journey and the 101-test instrument gate were run on the tree above, and
`docs/deploy/PRODUCTION_VERCEL.md` row 84's capacity note still holds for this host: a run of this size does not
overlap another line's gate, which is why the series here was serial. What this row does not re-litigate: the six
scenario capabilities themselves, which the owner ruled closed to further audit — the only product claim it makes
is that the page witness works again and that DEC-017's S13/S14 legs are green on the current tree.

