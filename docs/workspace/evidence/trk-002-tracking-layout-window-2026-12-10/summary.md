# TRK-002 / TRK-001: the Tracking Layouts register window in the web client (2026-12-10)

Line 3 follow-up, queue item 17. Branch `enterprise/trk-002-postgres-tracking-registers`, PR #2350.
Authority: Oracle P6 Professional Help v26 (G57535-02) Chapter 8 "Tracking Projects",
`docs/reference/help/engineering-v26/pages.txt`, printed pp.1-31.

## The measured gap

The server half of this row already existed and was already evidenced:
`docs/workspace/evidence/line3-audit-followup-2026-12-07/trk-002-tracking-layout-register.md`
built the document model, the append-only register, the eleven routes and the privilege gate, and
its live run reached the family over a socket. That package deliberately did **not** upgrade the
matrix row, and said why: "the acceptance bar the owner set needs a UI test and image/interaction
evidence, and CUBI has no Tracking Layouts window yet — the register is reachable, not clickable."

So the gap this unit closes is the client half. Before it, nothing in `apps/web` called
`/api/projects/<id>/p6/tracking-layouts`: no menu row, no rail command, no dialog. TRK-001's
layout lifecycle (save / open / share / import / export / delete) was recorded `BLOCKED_EXTERNAL`
in the matrix for exactly that reason, and TRK-002 (top/bottom layout, visibility, columns,
filter, group-and-sort, profile/timescale) stayed `NOT_AUDITED` because there was no surface whose
behaviour could be audited.

## Help clauses this window implements, and how the pages were read

Page numbers are the **printed footers** of the corpus, not PDF positions. Chapter 8 begins at `\f`
chunk index 371, so index *n* carries the footer `Page {n-370} of 31`; each sentence below was
searched for in the whitespace-normalised chunk that cites it, so the numbering here is
re-derivable from the committed file. (The earlier register package numbers the same pages by their
1-based PDF position — "p.373" here is printed "Page 2 of 31" — and its stated rule is off by one;
that document is left as its author wrote it and the difference is recorded instead.)

| Help statement (printed page) | What it forces in the window |
|---|---|
| "Choose Enterprise, Tracking, then choose View, Layout, Open." (p.2) | the register is reachable from a shell command named with Help's own words, not only from a button |
| "You can create four types of tracking layouts: Project Bar Charts, Project Gantt/Profiles, Project Tables, and Resource Analyses." (p.1, defined p.2) | the kind picker offers exactly the four kinds, and the catalogue re-states them with the top pane each owns |
| "In the Open Layout dialog box, [icon] identifies global tracking layouts. Layouts assigned to specific users are identified by [icon]." (p.2) | the list marks which rows are global, from `available_to`, not from the row's owner |
| "When you first create the layout (Tracking only), specify that it be available to All Users." / "If you specify Another User, select a specific user." (p.2) | availability is chosen at create time, and the register defaults a new layout to its author |
| "If you choose Save As, type a new name for the layout and indicate whether the layout should be available to All Users, the Current User, or Another User. If you select Another User, click in the User field, then select the user." (p.3) | the three audience rows, and a User field that only exists for `another-user` |
| "Select the layout you want to export, then click Export." / "Click Import." / "Select the layout you want to delete, then click Delete." then "Click Yes." (p.3) | export and import are register actions with a file round trip, and delete asks before it destroys |
| "To hide the Bottom Layout window … choose View, Show on Bottom, No Bottom Layout" / "Hide Top Window" / "Hide Left Columns" (p.4) | visibility is a flag on a pane that still exists, and the bottom pane has a real "no layout" choice |
| "In the Parameter column … select Any of the Following or All of the Following"; "In the Is column … select the filter's search condition or comparison operator"; "In the Value column …"; "To change the order of the filter criteria, select an item, then click [up]/[down]" (p.6) | the filter table's three columns, the combinator row, and per-row reorder |
| "Choose View, Group and Sort By, and the group and sort option you want to use" (p.6), "…Group and Sort By, Customize" (p.7) | standard group/sort is a choice list; the custom form is the same document's group/sort fields |
| "Zoom in and out of a timescaled layout" (p.8) | the timescale the layout stores is what the window reads back, not a transient view state |
| "You can include up to three bars for any data category" (p.10) | the bar rows of a Gantt/bar-chart pane are part of the saved document |
| "Project Gantt/Profiles" (p.11), profile and date-format settings (pp.11-12) | the bottom pane's profile, timescale and date format travel with the layout |

Two words in the window are **not** Help's and are labelled as the contract's where they appear: the
list operators `is one of` / `is not one of`. A whitespace-normalised search of the whole
engineering corpus finds neither phrase anywhere in it; they come from
`tracking_layout.FILTER_OPERATORS`, and p.6 only says the Is column takes "the filter's search
condition or comparison operator". The earlier comment in this file claimed p.4 for them; that
claim was wrong and is corrected here rather than repeated.

## What was built

| File | Role |
| --- | --- |
| `apps/web/src/workspace-tracking-layouts.ts` | the register window: catalogue-driven kinds/availability, the list with its global marker, create, Open, the Design tabs (top/bottom panes, columns, bars, visibility, group/sort, timescale, filter with Any/All and reorder), Save/Save As/Share/Export/Import/Delete, revision-guarded bodies, and the en/fa wording |
| `apps/web/src/main.ts` | mounts `view.tracking-layouts` with the project context, the signed-in account, the field registry and the write-permission the HTTP layer already computed |
| `apps/web/src/tracking-layout-api.ts` | the typed client for `p6-tracking-layout.v1`: catalogue, list, open, revisions, export, save, copy, share, delete, import, with the error codes the routes answer and the exchange envelope the file format uses |
| `apps/web/src/workspace-command-help.ts`, `workspace-toolbar-registry.ts`, `workspace-desktop-shell.ts`, `workspace-command-icons.ts` | the command surface: Help's own route words in the command list, the Layout rail row, the desktop shell's Tracking menu entry with its Alt key, and the icon |
| `apps/web/src/workspace-tracking-layouts.test.ts` | repo-style unit suite over the real module with a stub transport: bodies, guards, DOM states, refusal shapes |
| `apps/web/e2e/tracking-layouts-v26.mjs` | the browser witness: one real Chrome session against the local preview, asserting the DOM and the wire at the same time |

## Defects the real browser found (none of them visible from the unit tests)

1. **A broad audience carried the previous share's user id.** Switching the picker from
   `another-user` to `all-users` kept the id the operator had typed, so `POST …/share` was refused
   with `TRACKING_LAYOUT_SHARED_USER_FORBIDDEN` — the server refuses an id for any audience but
   `another-user` (`src/construction_pm/tracking_layout.py:566-570`). `sharedUserFor()` now couples
   the id to the audience that gives it meaning, on create, Save As and share alike, and
   `validateLayoutDraft` refuses the stale id before the request instead of after.
2. **A dropped re-read erased a write that had landed.** After a successful `POST …/share` (200), the
   background refresh behind it failed once and the window fell into its full-page error state,
   showing only `NETWORK_ERROR` and discarding the notice that said the availability had changed.
   `reload()` now keeps the frame on its last good read and downgrades to a warning that names the
   code; the write's answer survives the flaky read.
3. **The "Another User" directory is an admin route.** `GET /p6/users` is not readable by a tracker,
   so the users input is a loader: when the directory cannot be read the window says so and falls
   back to a plain id field rather than pretending names arrived. That is what p.3's "click in the
   User field, then select the user" costs on an account that cannot read administration.

Harness-side corrections, recorded because they were the reason several runs failed and a future
reader will otherwise re-hit them: the persona switch must sign out through `/preview/logout`
before the login page offers cards again; the state notice is the `[data-trkl-notice]` element that
is **not** the permanent read-only paragraph; `confirm()` must be answered over CDP or the renderer
freezes; the exchange document nests the layout under `format`/`name`/`layout`; and Import leaves
the frame on the Design tab, so the Open tab must be re-selected before the list is read.

## The gates, measured on the tested tree

The witness ran three times on the same content and passed three times. `gate-run18-first-run.log`
ran while the revision-naming fix, `sharedUserFor()` and the `currentUserId` mount were still
working-tree edits, so its JSON reports `testedCodeSha` = `gitHead` = `96c18cca8` — the harness
stamps HEAD, and the tree under it was dirty. `gate-run21-premerge.log` re-ran the whole scenario set
after those changes were committed, giving a witness pinned to the real commit `3818fe816`.
`gate-run22-merged-tree.log` is the one that counts for the merge: after `origin/main` came in
(`0a8f1af12`, then the two fixes in `65f4dbc9d`), the preview was **restarted** so it served the
merged Python, the bundle was rebuilt, and the set was run again at `65f4dbc9d`. The JSON in this
folder is that run. All three agree exactly: 8/8 scenarios, 59 requests and 59 responses, 56×`200` +
3×`201`, 9 screenshots, 3 dialogs, nothing thrown. The build step sits inside the chain before the
witness because `/app` serves `apps/web/dist/web/src/main.bundle.js`; a witness run against a stale
bundle, or a preview running stale server code, would prove nothing.

| Gate (merged tree, `65f4dbc9d`) | Command | Result |
| --- | --- | --- |
| Full web suite | `npm test` | **2007** tests pass / `0` fail (the `tsx` half, which contains the 45 tests of `workspace-tracking-layouts.test.ts`) plus `16` pass / `0` fail (`preview-server.test.mjs`); `merged-tree-npmtest.log` |
| Typecheck | `npm run typecheck`; `npx tsc -p tsconfig.test.json --noEmit` | exit 0 (`merged-tree-typecheck.log`, `typecheck-run20.log`) |
| Build | `npm run build` | exit 0, `dist/web/src/main.bundle.js` = 5,036,150 bytes at 11:51, before the browser ran (`merged-tree-build.log`) |
| Browser witness | `node e2e/tracking-layouts-v26.mjs` | exit 0, `OK 8/8 scenarios`, `testedCodeSha` `65f4dbc9d` |
| Register suites (Python) | `pytest -q tests/test_tracking_layout_{model,store,routes,http_routes}.py` | 106 passed in 42.15 s |
| Postgres composition + migrations | `pytest -q tests/test_tracking_layout_postgres_composition.py tests/test_migrations_tracking_registers.py tests/test_tracking_production_composition.py` | 25 passed in 28.83 s, and 22 passed for `test_migrations_tracking_registers` + `test_enterprise_register_clock` + `test_production_runtime_construction` in 36.26 s after the merge |

The full Python suite runs against the combined commit `f882edcee`, and its count lands in the ledger
entry for the closing gate, not here.

## The browser witness, as recorded

`tracking-layouts-v26.json` is the machine-readable half of this bundle; `capturedAt`
`2026-12-10T08:22:36Z` at `testedCodeSha` `65f4dbc9d`, `baseUrl` `http://127.0.0.1:4299`,
`projectId` `preview-rps-01`, contract `p6-tracking-layout.v1`, exchange format
`cubi-tracking-layout.v1`.

- 8 scenarios pass, 0 fail: S1 the command surface reaches the register, S2 create over `POST`,
  S3 a column plus the timescale survive an Open and are listed in Revisions, S4 availability over
  `POST …/share` across all three Help rows, S5 Save As then Delete with the revision guard, S6
  Export → Import round trip inside this envelope, S7 a read-only account is told why and can still
  read and export, S8 the administrator cleans up with no failed call.
- 59 register requests and 59 matching responses — the harness logs both halves, so a reader who
  counts `apiCalls` gets 118 records for 59 calls. Statuses: 56×`200` + 3×`201`, no `4xx`, no `5xx`.
  Methods: `GET` 48, `POST` 7, `PUT` 1, `DELETE` 3. Endpoints touched: the catalogue (16), the
  collection (24), one layout (7), its share (4), revisions (2), export (2), copy (1), import (1),
  plus the copy and the imported layout once each for deletion.
- 9 screenshots (`s1-register-open` … `s7-read-only`), the actual dialog texts, and empty
  `exceptions`, `consoleErrors`, `apiFailures` arrays.
- The three delete confirmations were **answered**, not bypassed: CDP reported each
  `Page.javascriptDialogOpening` with the layout's own name in the prompt, and the harness accepted
  it. Without that handler the renderer blocks and the run hangs, which is how one earlier run died.

## What the merge broke, and what it exposed

Merging `origin/main` produced two red suites, both recorded rather than smoothed over.

The first was a real product defect in code this branch did not write. `tests/test_enterprise_register_clock.py`
— the guard added in `ef30e5fc1` precisely because naive times had made register families
unreachable — walked every `_now` fallback under the HTTP layer and flagged
`src/construction_pm/http/update_progress_routes.py`: `datetime.now()` is naive by construction, and
that value is passed to `get_session(now=…)` and `open_project(now=…)`, whose boundaries are stored
aware. The file arrived with main's PRO-001 (`73686162a`, PR #2348), so the guard paid for itself the
first time it saw new code. The fallback is now `datetime.now(timezone.utc)`, an injected clock still
wins, and `tests/test_update_progress*.py` reports 73 passed.

The second was this unit's own test fixture, and it failed far from its cause. Main's boot-DDL removal
(`4739a6ff7`, PR #2362) widened the ledger read to
`SELECT version, name, checksum, structure_hash, step_revision FROM cubi_schema_migration`;
`_LedgerConnection` in `tests/test_migrations_tracking_registers.py` matched the old column list, so
it answered no rows, `apply_migrations` read that as an empty database, and it replayed **every**
step. The visible error was `AttributeError: '_LedgerConnection' object has no attribute
'transaction'` from `_initialize_knowledge` — a fake-database symptom, not a register problem. The
fake now projects its recorded rows onto whichever columns the reader selects and asserts on an
unmodelled column instead of returning nothing, and it carries the recorded `step_revision`. The
tests' own claim is unchanged: a database recorded through step 48 applies exactly steps 49 and 50.

## The second merge, and a full-suite run that failed on the disk

`origin/main` moved again after `65f4dbc9d`: `437a46e29` (SC-11, PR #2369 -- the Display menu and the
print pass of the reflection difference report). It came in at `f882edcee`, and the merge is web-only
by measurement, not by assumption: `git diff --stat 65f4dbc9d f882edcee -- src tests` is empty, and the
five files it touched are `apps/web/e2e/projects-scenario-e2e.mjs`, `scenario-difference-report.ts`,
`scenario-difference-report.test.ts`, `scenario-merge-dialog.ts`, `scenario-merge-dialog.test.ts`. The
Python tree is therefore byte-identical across the merge, which is why the closing suite is run once,
on `f882edcee`, rather than twice.

The suite launched before that merge finished at 13:04 **red**, and the red is environmental:
`134 failed, 7181 passed, 394 skipped, 43 warnings, 96 errors, 17 subtests passed in 4233.61 s
(1:10:33)`, `PYTEST_EXIT=1`. Counting the exception lines in `pytest-close-65f4dbc9d.log` says why:

| Cause in the log | Count |
| --- | --- |
| `sqlite3.OperationalError: unable to open database file` | 85 |
| `[Errno 28] No space left on device` | 83 |
| `[WinError 112] There is not enough space on the disk` | 41 |
| `sqlite3.OperationalError: database or disk is full` | 34 |
| `AttributeError: 'str' object has no attribute 'write'` (a fixture that never got its file) | 11 |

Each row is `grep -c` of the quoted pattern over the whole log, and for every pattern the line count
equals the occurrence count (`grep -o | wc -l`), so the table re-derives; the earlier draft of this row
read "49 + 21 bare", which came from matching only the `OSError:`-prefixed spelling. The census, the
summary line and the per-family error counts are kept as a standalone artifact in
`pytest-65f4dbc9d-environment-red.txt`, and the reboot-cut re-run is in
`pytest-f882edcee-truncated.log`.

The first explicit path is `…\Temp\pytest-of-SAAM FF\pytest-1226\test_preview_reset_replaces_a_19`, and
`C:` measured 2.66 GB free at 13:10; the failures cluster in the fixture-heavy families
(`test_production_web_app.py` 56 errors, `test_preview_runtime.py` 19 errors + 11 failures,
`test_reference_api.py` 12 errors), which is what a full temp volume hits first. Nothing in that run is
evidence about the code, so it is recorded as a failed environment, the stale pytest temp trees were
allowed to be pruned back to 10.56 GB free, and the gate was re-run on the combined commit.
`sc11-*.log` and `gate-run23-sc11-tree.log` in this folder are that re-run.

## The production blocker, held with a read-only probe

The deployed `main` (`cubi-web-preview-git-main-foroughichamshir-7811.vercel.app`) was probed with
`GET` requests only, no project created, no data inserted, no setting changed:

| Path (unauthenticated) | Status |
| --- | --- |
| `/login?next=%2Fapp` | 200 |
| `/app?project=cubi-hq&view=live` | 302 to login |
| `/api/health/live` | 200 |
| `/api/projects/cubi-hq/p6/tracking-layouts` | 401 `SESSION_REQUIRED` |
| `/api/projects/cubi-hq/p6/tracking-layouts/catalogue` | 401 `SESSION_REQUIRED` |

The control that makes the number readable: `/api/projects/cubi-hq/p6/not-a-real-family`,
`/api/projects/no-such-project/p6/tracking-layouts` and a random layout id all answer the same
`401 {"code":"SESSION_REQUIRED", …}`. The auth gate therefore runs before routing, so the deployed
probe proves the blocker is **an account**, not that the register is absent, and it cannot be quoted
either way about mounting. Closing it needs the owner's test account; until then TRK-001 and TRK-002
stay `WIRED_WRITE`. The same six probes were repeated at 2026-12-10T16:23:14 and returned the identical
statuses; the raw record is `production-readonly-probe.txt` in this folder.

## The closing run, and why the fifth launch is the one that counts

    7411 passed, 394 skipped, 33 warnings, 17 subtests passed in 4830.14s (1:20:30)   PYTEST_EXIT=0

Started 18:36:09, ended 19:56:48 on 2026-12-10, with `git` and `git_after` both `c95b4e2e9`, invoked
exactly as CI invokes it (`PYTHONPATH=src py -3 -m pytest -q`, Python 3.13.9, no deselect, no skip, no
`-x`). `grep -c` over the whole driver log returns **zero** `FAILED ` lines and **zero** `ERROR ` lines,
so this is a complete green pass of the full repository suite on the tree that would merge, not a
selected subset. The log is committed here as `pytest-close-c95b4e2e9-green.log` and it deliberately
contains the earlier failures of the same gate as well: gate3's holds (process-count guard only, while
the volume read `FREE_GB=0.0`), gate4's 50 holds ending in `NO_CAPACITY_AFTER_WAIT` at 17:52, and gate5
from queue to verdict.

Two things make that queue legitimate rather than an excuse. First, the machine rebooted a second time at
18:21:12 (`Win32_OperatingSystem.LastBootUpTime`), which is what released the sibling line's RAM; gate5
started only after two consecutive polls read no pytest process, 2.55 GB free RAM and 23.8 GB free disk.
Second, the two `origin/main` merges that landed while the gate was queued are provably inert for this
unit: `git log --oneline 50bdcb310..79b29e75d -- src tests apps/web` is empty, `git diff --stat f882edcee
c95b4e2e9 -- apps` is empty, and `main.bundle.js` is unchanged at 5,073,278 bytes. So the web gates and
witness run 23 stand for `c95b4e2e9`, and repeating them would have produced another timestamp, not more
evidence.

CI on `c95b4e2e9` is 10/10 green: `postgres`, `test (3.11)`, `test (3.12)`, `test (3.13)`, four
`typecheck` jobs, `web` and the Vercel preview jobs.

## The third merge was not inert, and CI caught what local gates could not

`origin/main` moved again while the closing suite ran, and this merge is the first of the three that
changes code: 16 commits, `+2525/-4` across `src`, `tests` and `apps/web/src` (ENG-KEY-K013 portfolio
selection: `portfolio_selection_persistence.py`, `project_lifecycle_routes.py`, 410 new tests in
`tests/test_portfolio_selection_routes.py`, plus `workspace-portfolio.ts` and a new
`apps/web/e2e/portfolio-v26.mjs`). So it was merged (`fafddb260`) and re-gated rather than quoted.

One file conflicted -- `http/production_composition.py`, where main adds a `SQLitePortfolioSelectionStore`
import and this branch adds `PostgresLevelingLogStore`. The resolution is the union of the two import
blocks; `git diff --cached HEAD -- …` on the merge shows **0 removed lines** on this branch's side, so
`_register_backend` and both register builders survived untouched.

CI on `fafddb260` was **not** green: `typecheck (apps/web)` and `web` failed on one assertion, and it is
main's own new test:

    not ok 1626 - the catalogue generator is present and its --check gate is runnable
    CHECK FAILED: …/v26-keyboard-parity-2026-12-01/cubi-shortcut-catalogue.tsv no longer matches DESKTOP_SHORTCUTS

Attribution, measured rather than assumed: the same `--check` passes in a scratch worktree of main
(`CHECK OK: 26 shortcut rows`) and no test of this branch touches it, so the red is the *combination* --
main regenerated that TSV against main's `workspace-desktop-shell.ts`, and this branch also inserts
shortcuts into that array, moving every row down by 15 source lines. The generator's documented use is
to be re-run when the source moves, so it was re-run (`548e0050e`), and the same was done for
`help-toolbar-parity.tsv`, which drifted for the same reason. Both are generated files, and the drift is
provably positional:

- `cubi-shortcut-catalogue.tsv`: 26 rows, and with the source-line column removed the before/after files
  are byte-identical (`diff` of columns 1,3..9 = 0 differing lines). No shortcut, label, command or gate
  changed -- only where each row now sits in the shell file.
- `help-toolbar-parity.tsv`: 139 rows, exactly one line changed -- Help's `Tools > Publish > Tracking
  Layouts` row now sees the `view.tracking-layouts` command TRK-002 registers. Its verdict stays
  `ENTERPRISE_SCOPE`, and the MATCH/GAP/PARTIAL counts (78/30/15) are unchanged.
- `cubi-command-register.tsv` was deliberately restored, not regenerated: no gate asked for it, and
  re-running its extractor rewrites twelve rows belonging to other units' commands.

Gates on the fixed merged tree: `npm run typecheck` exit 0 (`k013-typecheck.log`); `npm test` **2040 + 16
pass / 0 fail** (`k013-npmtest.log` -- the count rose from 2024 because main added its own portfolio and
shortcut tests, and the 45 tracking-layout tests are inside that half); `npm run build` exit 0 with
`main.bundle.js` = 5,090,301 bytes (md5 `ba313915cb69…`). Typecheck and build are quoted from the merge
commit itself because `git diff --name-only fafddb260 548e0050e` is only the two TSVs -- the fix is docs,
so the bundle those gates produced is the bundle the browser exercised.

Witness **run 24** then ran against a preview restarted from that bundle: **8/8 scenarios**
(`gate-run24-k013-tree.log`), `capturedAt` 2026-12-10T17:00:21Z, `gitHead` = `testedCodeSha` =
`548e0050e`, 118 register-call records, 0 exceptions, 0 console errors, 0 API failures. The screenshots
and `tracking-layouts-v26.json` in this bundle are from that run.

### The full Python suite, re-run because that merge was not inert

    7431 passed, 394 skipped, 33 warnings, 17 subtests passed in 3999.47s (1:06:39)   PYTEST_EXIT=0

`PYTHONPATH=src py -3 -m pytest -q` on Python 3.13.9 -- CI's own invocation, no deselect, no skip, no
`-x` -- queued at 20:28:44, waited out 19 capacity holds behind the sibling line's pytest (it does not
disturb that run), and launched at 20:55:39 on `c77b35149`, ending 22:02:32 on the same commit. `grep -c`
over the complete log gives **zero** `FAILED ` lines and **zero** `ERROR ` lines, and `LastBootUpTime` is
still 18:21:12, so nothing interrupted it. The count rises from the pre-merge 7411 to 7431 because main
brought its own tests, which is exactly what a combined-tree run is for: this suite covers the incoming
portfolio and scenario code as executed beside this branch's registers, not a re-statement of the earlier
verdict. The log is committed here as `pytest-close-c77b35149-green.log` with its whole queue history.

CI on `c77b35149`: **9/9 check-runs green** (`test (3.11)`, `test (3.12)`, `test (3.13)`, `postgres`, four
`typecheck` jobs, `web`). The one non-green thing on that head is the Vercel *deployment* commit status,
`failure: Deployment rate limited - retry in 24 hours`, an account quota rather than a build result; no
claim in this bundle depends on it, because the browser exercised the locally built bundle from the
committed tree.

## The fourth merge, and the fifth witness run

Main moved a fourth time while the closing suite ran, and again the merge carries code: 6 commits
(SCH-006 schedule completeness, SC-16/17/18, two docs units), `+4415/-27` across `src tests apps`. It was
merged (`2e77c3c5d`) rather than reasoned around.

The only conflict was this repository's parity-matrix change-log, where both sides appended a row at the
same position; it resolved as the union, so this unit's `TRK-001 / TRK-002` row and their `SCH-006` row
both survive and no marker was left behind. Unlike the previous merge, **neither generated artifact needed
regenerating** this time: `scan-shortcut-catalogue.mjs --check` prints `CHECK OK: 26 shortcut rows` and
`build-toolbar-parity.mjs --check` prints `toolbar parity matches the register: 139 Help rows, 139
verdicts` on the combined tree, and `production_composition.py` auto-merged with `_register_backend` and
both Postgres stores intact. That is the check to run after any merge that touches `apps/web/src`.

Gates on `2e77c3c5d`: `npm run typecheck` exit 0 with 0 TS errors (`sch006-typecheck.log`); `npm test`
**2054 + 16 pass / 0 fail** (`sch006-npmtest.log` -- 14 more tsx tests than the previous merged tree, all
main's); `npm run build` exit 0 with `main.bundle.js` = 5,104,571 bytes, md5 `09c754985b78…`
(`sch006-build.log`). The preview was stopped by its own command line (only the `--port 4299` servers, the
sibling line's servers untouched), restarted from that build, `/preview/health` 200 after 3 polls, and
browser **witness run 25** was stamped with the commit: **8/8 scenarios**, `capturedAt`
2026-12-10T18:47:44Z, `gitHead` = `testedCodeSha` = `2e77c3c5d`, 118 register-call records, 0 exceptions, 0
console errors, 0 API failures (`gate-run25-sch006-tree.log`, and the JSON + screenshots in this folder are
from this run, superseding run 24).

CI on the same head is **9/9 green** (`test (3.11)`, `test (3.12)`, `test (3.13)`, `postgres`, four
`typecheck` jobs, `web`). The full local Python suite re-runs on this tree as well; its verdict is recorded
in `pytest-close-2e77c3c5d.log` once it finishes, and the merged-tree statement above does not depend on it.

## The fifth merge, and the sixth witness run

Main moved a fifth time while the run-25 evidence was being written: `fb82f62d2`, 6 commits over 4 files,
`+457/-47` - CB-20's portfolio witness harness (`apps/web/e2e/portfolio-v26.mjs`, `launcher-reference-project.mjs`),
SC-17/SC-18 fix-log entries, and a citation-integrity sweep of the deployment register. Measured from the
merge-base, that is not an empty delta, so it was merged (`d06586769`) instead of reasoned around. No
conflict this time, zero markers, working tree clean; `production_composition.py` was re-parsed to confirm
`_register_backend` and both Postgres stores survived, and both generated parity artifacts still passed
their own `--check` on the combined tree without regeneration:

    CHECK OK: 26 shortcut rows match DESKTOP_SHORTCUTS.
    toolbar parity matches the register: 139 Help rows, 139 verdicts.

The incoming delta contains **zero `.py` files** and none of this unit's surfaces, and the build shows it:
`main.bundle.js` came out byte-identical to the run-25 tree - 5,104,571 bytes, md5 `09c754985b7829c25ac95795688f4249`
(`merge5-build.log`). That hash equality, not prose, is the argument that the fifth merge moved nothing shipped.
The two new `apps/web/e2e` harnesses are the sibling line's witnesses; they are not part of contract
`p6-tracking-layout.v1`, and run 26 below should not be read as covering them.

### Gates on `d06586769`

- `npm run typecheck` exit 0, 0 TS errors (`merge5-typecheck.log`).
- `npm test` **2054 + 16 pass / 0 fail** (`merge5-npmtest.log`) - the same counts as `2e77c3c5d`, because the
  incoming files are harnesses and docs, not suites.
- Preview stopped by its own command line (PIDs 17276, 13452; the sibling line's servers untouched), restarted
  from that build, `/preview/health` 200 after 3 polls.
- Browser **witness run 26: 8/8 scenarios** (`gate-run26-merge5-tree.log`), `capturedAt` 2026-12-10T19:23:21.021Z,
  `gitHead` = `testedCodeSha` = `d06586769`, 118 register-call records, zero exceptions, zero console errors,
  zero API failures. `tracking-layouts-v26.json` and the nine screenshots are from this run and supersede run 25.
- CI on the same head: `d06586769` carries no code change over `6335c1d77` other than main's own merged files,
  and `6335c1d77` was **9/9 green** (`test (3.11)`, `test (3.12)`, `test (3.13)`, `postgres`, four `typecheck`,
  `web`); CI re-runs on the merged head as the confirmation, not as a formality.

The queued local Python suite runs on `2e77c3c5d` (`pytest-close-2e77c3c5d.log`, 24 capacity holds so far behind
the sibling line's pytest). Since `git diff --name-only 2e77c3c5d d06586769 -- '*.py'` returns nothing, the number
it eventually prints is the Python verdict for this tree as well, and it is appended here when it lands.

## What this bundle does not claim

The witness ran against the local full-stack preview with its own SQLite file and the preview's demo
persona picker. Production was contacted only by the read-only `GET` probe above: nothing was written,
no project was created, and no production setting was changed -- not even temporarily to make a test
pass. Export/import is proven against this contract's own envelope, not against an external
Version 26 `.PLF`, so binary compatibility with Primavera's file format remains unproven. The four
tracking views stay `WIRED_READ`; only the register moved. The deployed-app witness is still open
(test accounts on the production deployment are the owner's to supply), so neither TRK-001 nor
TRK-002 is called `VERIFIED` here — both are `WIRED_WRITE` with the browser evidence above.
