# ISSUE-002 — the Issue Navigator lists issues across projects and jumps to the record: clause-by-clause audit and build notes

Branch `feat/line3-issue002-issue-navigator`, base `origin/main` `de337f608` (the PRO-004 merge
`03668e184` plus this unit's docs record), matrix row 119 of
`docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`, 2026-12-12.
Work line 3. Owner of the remaining decisions: the platform owner.

This section pair (§1, §3) is written before any code change so the gap is recorded as found; §2,
§4 and §5 are filled from the built head, and every number in them comes from a transcript in this
directory.

## 1. The Help pages that decide this row

Corpus: `docs/reference/help/engineering-v26/pages.txt` (Oracle Primavera P6 Professional Reference
Manual G57535-02, v26). Line numbers below are the corpus lines the quotation was read from, and the
page numbers are the footer of the page that carries the text, which is not the same numbering as the
audit register's `printed_page` index. Each quotation was grepped from the corpus on `de337f608`.

**1.1 The task itself — Chapter 6, "Use the issue navigator", footer `Page 43 of 61` at corpus line
16704** (matrix source cell: printed page 43 of 61 / PDF page 305; `index.json` puts Chapter 6 at PDF
page 264, and the PRO-004 anchor `Page 16 of 61` / PDF 278 sits on the same offset):

> Use the issue navigator
> 1. Choose Tools, Issue Navigator.

> 2. Select the issue you want to review.
> 3. To view the issue's details with its assigned tracking layout, click Tracking. To view the
> issue's Activity Details in the Activities window, click Activities. To view the issue's work
> breakdown structure details in the Work Breakdown Structure window, click WBS. To view the issue's
> resource details in the Resources window, click Resources. To view the issue's details in the
> Project Issues window, click Issue Details.

(The steps continue on the next page of the same chapter; corpus lines 16698-16703 and 16710-16717.)

**1.2 The window reference — "Issue Navigator dialog box", footer `Page 92 of 187` at corpus line
32801:**

> Use the Issue Navigator dialog box to track the open project's issues. This includes associated
> activities, resources, and work breakdown structure (WBS) elements. The Issue Navigator dialog box
> is displayed when you click Issue Navigator on the Tools menu.
> Display Options bar: Lists options for changing the issues display.
> Issue Navigator table: Lists open issues (and associated details) including project issues, if
> any.
> Tracking: Click to display the selected issue's details with its assigned tracking layout.
> Activities: Click to display the selected issue's Activity Details in the Activities window.
> WBS: Click to display the selected issue's work breakdown structure (WBS) details in the Work
> Breakdown Structure window.
> Resources: Click to display the selected issue's resource details in the Resources window.
> Issue Details: Click to display the selected issue's details in the Project Issues window.
> Notify: Sends email about the selected issue.

**1.3 The menu entry — the Tools toolbar table, footer `Page 42 of 93` at corpus line 3817:**

> Issue Navigator    Opens the Issue Navigator dialog box. In this dialog box, you can track the open
> project's issues, including associated activities, resources, and work [breakdown structure
> elements …]

**1.4 What the navigator is for — Chapter 6 introduction, footer `Page 40 of 61` at corpus line
16528:**

> In addition to these features, an Issue Navigator feature enables you to select a current issue
> and navigate to specific areas of the module to view different issue details quickly.

**1.5 The destination windows are defined elsewhere, and the navigator must reuse them rather than
redraw them — "Project Issues window", footer `Page 44 of 79` at corpus line 41320:**

> Use the Project Issues window to add, edit, and delete issues for the open project and to send
> Email notifications about issues. You can customize the columns that display in the issue table,
> and you can group, sort, and filter issues.

**1.6 Startup preference — "Apply Actuals dialog box" (User Preferences, Application tab), corpus
lines 28679-28680 and 6334:**

> Show the Issue Navigator dialog at startup: Mark to view the Issue Navigator each time you
> open the module.

**1.7 Why the tracking button is not decorative — corpus lines 16838-16840 and 36255-36257:**

> You can assign default tracking layouts to thresholds and their issues. This enables you to use
> the Issue Navigator to quickly open the tracking layout that best displays the threshold's issue
> details.

> Use the Select Tracking Layout dialog box to assign a tracking layout to a threshold or an
> issue. When you assign a tracking layout to a threshold or issue and use the Issue Navigator,
> you can more quickly open and track the issue using the specified layout.

**1.8 The one clause the matrix adds beyond Help's words.** Help 1.2 and 1.3 both say "the open
project's issues", singular, while 1.2 also says the table lists issues "including project issues, if
any" and P6 supports several open projects at once. The matrix criterion for this row reads "Issues
from multiple projects list with their status, and a row opens the issue in its project". This unit
implements the plural reading — one navigator over every project the preview has open, with the
project named on each row — and records the singular wording as decision **D1** rather than silently
narrowing the row to one project.

## 2. Clause by clause: what Help says, what the code now does

Each row is one clause quoted in §1. "Proof" names the artifact in this directory that carries the
assertion; §4 records the transcripts themselves and the counts they contain.

| clause (from §1) | product behaviour built | proof |
| --- | --- | --- |
| 1.1 "Choose Tools, Issue Navigator." | The desktop Tools menu carries `tools.issue-navigation`, and choosing it opens a real `<dialog>` appended to `document.body` with class `cp-desktop-dialog cp-issue-navigator-dialog cp-modal-register`, labelled by `#cp-issue-navigator-heading`, whose heading reads "Issue Navigator" / "ناوبری مسئله". | `browser-witness-transcript.txt` scenario 02; `client-tests-2026-12-13.txt` (`workspace-issue-navigator.test.ts`) |
| 1.2 "Issue Navigator table: Lists open issues (and associated details)" | The window's first read sends no `state` parameter, and the server's default status set is `ISSUE_OPEN_STATUSES` = {open, in_progress}; a `resolved` record is absent until the override is used. | `tests/test_p6_issue_navigator_routes.py::test_navigator_defaults_to_open_work_and_state_all_adds_the_rest`; browser 02/03; served witness "the default scan is the open vocabulary only" |
| 1.2 "Display Options bar: Lists options for changing the issues display" | The options bar holds the resolved/closed override checkbox plus scope, status, priority, type, owner, free-text search and Reload. Each change re-reads the register rather than filtering the rendered rows, a cleared field is sent as no filter at all, and a control changed while a read is already in flight is applied when that read settles instead of being dropped. | browser 03/04/05; `workspace-issue-navigator.test.ts` "a cleared filter re-reads…" and "a filter changed while a read is in flight…" |
| 1.2 the buttons "display the selected issue's details in the window that owns them" | Footer buttons are gated on the row's own links: Activities needs `activity_id`, WBS needs `wbs_id`, Issue Details needs a selected row. A disabled button says why in its `title` ("The selected issue has no link for this view.") instead of failing silently. | browser 06 (arming) and 07/08/09 (jumps); `workspace-issue-navigator.test.ts` |
| 1.2 the same clause, read as "the details are then visible" | Every hand-off closes the modal *before* it asks the shell for the record: `showModal()` would otherwise park a dialog over the window the jump opened, and closing after the hand-off would return focus to the control that opened the dialog and snatch it off the row the jump had just selected. | browser 07/08/09 each wait for `[data-issue-navigator-dialog]` to be gone; `workspace-issue-navigator.test.ts` "a jump dismisses the modal before it hands the record to the shell" |
| 1.5 the destination window is the one that owns the record | The reveal rebuilds from the last painted state, not from the state its own closure captured, so activating the Activities or WBS window survives the selection render that follows it; and a jump parked for a project the shell has not read yet is claimed by the register that ends up on screen, after the repaints a project switch goes through. | browser 07/08 (`data-active-menu`) and 09 (`[data-issue-row].is-selected` after the tab switch); `apps/web/src/main.ts` `revealFindHit`, `apps/web/src/workspace-issues.ts` `reload` |
| 1.1/1.2 jump into the Activities window | The jump does not redraw an activity table: it selects the owning project when the row came from another one, then runs the existing reveal path `revealFindHit(menu, {key:"activity:<id>"})`, so the row lands `is-selected`, `aria-selected="true"` and focused in the schedule view. | browser 07 |
| 1.1/1.2 jump into the Work Breakdown Structure window | Same hand-off with `key:"wbs:<id>"`; the asserted marker is `[data-wbs-id].is-selected` in the WBS view after the window is made active. | browser 08 |
| 1.1/1.2 "Issue Details … in the Project Issues window" | `requestIssueReveal(projectId, issueId)` returns `revealed` when that project's register is mounted and `queued` when it is not, and the register consumes the parked request on mount. The cross-project case switches the project tab first, so the row that opens belongs to the issue's own project. | browser 09; `workspace-issue-navigator.test.ts` |
| 1.2 "including project issues, if any" + the matrix's plural | One `GET /api/p6/issue-navigator` scan covers every project the session's own `/api/projects` list returns; each row carries `{tenant_id, project_id, project_revision}` in its own `scope`, rows order by project then issue id, and `listed_by_project` counts per project. | served witness (whole transcript); browser 02/12; routes tests 1/5 |
| 1.2 a project the read cannot reach | A named project that is not visible answers as `skipped: [{project_id, error: "PROJECT_NOT_VISIBLE"}]` with HTTP 200, and a visible-but-unreadable one as `PROJECT_NOT_READABLE`; the register still answers for the projects it could open, and the window's summary names the skip. | routes `test_navigator_narrows_to_named_projects_and_keeps_an_unreachable_one_as_a_row`; served witness "an unlisted project answers as its own skip row" |
| 1.4 "navigate to specific areas of the module to view different issue details quickly" | The window is reachable without the mouse path: Alt+T then I opens it through the Tools accelerator, and the row commands are one click from a selected row. | browser 10; `apps/web/src/workspace-desktop-shell.test.ts` (the row keeps `accessKey: "i"` and now carries `command: "tools.issue-navigation"` with no `window`); `docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` row `ENG-KEY-K096`, whose letter binding this unit keeps and whose *destination* it changes — see D8 |
| 1.5 the destination windows "can customize the columns … group, sort, and filter" | The navigator reuses the existing Project Issues register as the destination; it introduces no second register, so the record opened by a jump is the one the row's own project already governs. | browser 09; `apps/web/src/workspace-issues.ts` reveal binding |
| the stored vocabularies (`ISSUE_STATUSES`, `ISSUE_PRIORITIES`, `ISSUE_TYPES`) | A filter value outside the stored vocabulary is refused with HTTP 400 and a stable code (`INVALID_STATE_FILTER`, `INVALID_STATUS_FILTER`, `INVALID_PRIORITY_FILTER`, `INVALID_ISSUE_TYPE_FILTER`); the check is case-sensitive because the stored values are the codes, and an empty field is no filter. | routes `test_navigator_refuses_an_unknown_filter_with_a_stable_code`; served witness refusal block |
| the read is bounded, not infinite | `limit` is clamped to the aggregated-read bound (default 200, maximum 1 000), the store fetches `limit + 1` rows, and `truncated` reports that rows exist beyond what was returned rather than the client guessing from a full page. | routes `test_navigator_reports_a_cut_instead_of_hiding_rows_beyond_the_page`; served witness truncation checks |
| 1.2 "Tracking" / "Resources" / "Notify" | Not built in this unit: the tracking-layout and resource-detail paths are separate matrix rows and email is not a product capability here. Recorded as decision **D4**, not left implicit. | §5 D4, §7 |
| 1.6 "Show the Issue Navigator dialog at startup" | Not built: no user-preference key was introduced for it. Recorded as decision **D6**. | §5 D6, §7 |


## 3. The gap as measured on `de337f608`, before any change

Re-measured on this branch's base rather than carried over from the row's original `327de401c`
inspection:

- **No navigator anywhere in the product tree.** `grep -rniE "issue[ _-]?navigator" src/construction_pm
  apps/web/src apps/web/e2e --include="*.py" --include="*.ts"` returns exactly one file,
  `src/construction_pm/p6_code_reference.py:770`, and there it is only prose inside ISSUE-001's
  `p6_ui_entry` string ("Project > Issues / Assign responsibility / Issue Navigator"). There is no
  route, no window, no menu item, and no witness. `p6_code_reference.py` has no `ISSUE-002` entry at
  all, so the catalogue covers ISSUE-001 only.
- **Issues exist, but only ever inside one project.** The subsystem is real and tested:
  `src/construction_pm/p6_issue_api.py` (239 lines) exposes `create/get/list/update/delete/add_comment/history`,
  `src/construction_pm/p6_issue_repository.py` (732 lines) carries `ISSUE_STATUSES = {open,
  in_progress, resolved, closed}`, `ISSUE_PRIORITIES = {low, normal, high, critical}` and a
  transition graph whose `closed` set is empty. The HTTP surface is mounted only under the project
  id: `src/construction_pm/http/wsgi.py:58` admits a path when it `startswith("/api/projects/") and
  "/p6/issues" in path`, and `src/construction_pm/http/project_lifecycle_routes.py:7762` parses the
  same prefix. `src/construction_pm/preview/server.py` contains no `issue` string at all; the preview
  wires the API object in `src/construction_pm/preview/runtime.py:2402` and hands it to the route
  layer at `2700`. So a cross-project list has no source today. The per-project register itself *is*
  composed for production: `src/construction_pm/deployment/production_runtime.py:2025` passes
  `p6_issue_api=issue_api`, built at `1851`, and `src/construction_pm/http/production_composition.py:1182`
  forwards it to the route layer. The comment above that argument (2022-2024) is the rationale for the
  wiring, not a record of a missing route: it warns that the API *must* reach the router *or else*
  `/p6/issues` stays `ROUTE_NOT_FOUND`. What the base lacks is only the aggregated read, its window,
  and the jump.
- **The client has the destination windows, not the navigator.** `apps/web/src/workspace-issues.ts`
  (884 lines) is the Project Issues register for one project, `apps/web/src/workspace-field-issues.ts`
  (126 lines) its field layer, and `apps/web/e2e/issues-v26.mjs` (795 lines) already witnesses the
  register. The buttons Help names in §1.1 all point at windows the product already has; what is
  missing is the window that selects an issue and the jump.

### 3.1 What this branch changed on top of that gap

- `src/construction_pm/p6_issue_repository.py` — `navigator()` scans a set of
  `(BackendScope, AuthorizationContext)` targets in one read, applies the stored vocabularies to the
  filters, fetches `limit + 1` rows so truncation is reported rather than guessed, and refuses a
  target set that spans tenants with `NAVIGATOR_TENANT_MIXED`.
- `src/construction_pm/p6_issue_api.py` — `P6IssueAPI.navigator` authorizes each target before it is
  read, so a project the caller may not open becomes a skip row instead of a leaked count.
- `src/construction_pm/http/project_lifecycle_routes.py` — the `GET /api/p6/issue-navigator` route,
  its query parsing, the display-bound clamp, and `src/construction_pm/http/wsgi.py` carrying a
  top-level query-driven path to it.
- `apps/web/src/workspace-issue-navigator.ts` — the window itself: frame, filters, summary, row
  arming, and the hand-off.
- `apps/web/src/main.ts` — the Tools menu command `tools.issue-navigation` (row, accelerator and the
  `revealFindHit` hand-off the jump needs, including the destination-window activation this unit
  uncovered as broken for cross-window reveals).
- `src/construction_pm/p6_code_reference.py` — the `ISSUE-002` catalogue entry, `MAPPED_NOT_PROVEN`
  with its `known_gap` naming what this row still does not do.
- `src/construction_pm/privilege_gates.py` — `ENGINEERING_PATH_PREFIXES` gains the top-level
  `/api/p6/` prefix, because the navigator path is not under a project id and the gate's project
  matcher would otherwise never see it; the tests for that are in
  `tests/test_privilege_gates_v26.py`.
- `apps/web/src/workspace-issues.ts` — the register consumes a parked navigator jump inside its own
  `reload`, so the landing survives the repaints a project switch goes through, and scrolls the
  landed row into view.
- `apps/web/public/styles.css` and `apps/web/styles.css` — the `.cp-modal-register` selection block
  the navigator's armed row needs (the shared-scope decision is recorded in the project notes), and
  the CSS-scope guard `apps/web/src/workspace-modal-register-css.test.ts` that keeps it there.
- The tests and witnesses: `tests/test_p6_issue_navigator_routes.py`,
  `tests/test_p6_issue_repository.py`, `apps/web/src/workspace-issue-navigator.test.ts`,
  `apps/web/src/workspace-issues.test.ts`, the accelerator row in
  `apps/web/src/workspace-desktop-shell.test.ts`, the shortcut catalogue row in
  `docs/workspace/evidence/v26-keyboard-parity-2026-12-01/cubi-shortcut-catalogue.tsv`,
  `apps/web/e2e/issue-navigator-v26.mjs` and `served-http-witness.py` in this directory.

## 4. Gates and witnesses, each from its own transcript

Nothing below is carried over from an earlier commit, and no two counts are added together: the two
`npm test` blocks are separate runs over separate files, the targeted suites are reported both combined
and per file, and the witnesses each have their own transcript. Every gate and both witnesses ran on
the merged head `425f4f678`, which is `c2a4f2209` (this unit's twelfth commit) with `origin/main`
`69da22944` merged in — PRO-004's landing `ef7b090ab`, its record commit, and CB-22's Chart Box Template
`69da22944`. Seven files changed on both sides (`apps/web/styles.css`, `apps/web/public/styles.css`,
`apps/web/src/main.ts`, `apps/web/src/workspace-desktop-shell.ts` and its test, the generated
`cubi-shortcut-catalogue.tsv`, and `src/construction_pm/http/project_lifecycle_routes.py`); all merged
clean except the catalogue, which was resolved by re-running its own scanner over the merged shell rather
than by hand, so `scan-shortcut-catalogue.mjs --check` prints `CHECK OK: 26 shortcut rows match
DESKTOP_SHORTCUTS.` on the merged tree. The merge is measured, not assumed: `compile()` over every Python file in `de337f608...HEAD` — 23 files,
which after the merge includes the Python that arrived with main — reports
`COMPILE_SCANNED=23 COMPILE_FAILED=0` in `issue002-compile-sweep.txt`, and the two stylesheet copies are
byte-identical on the merged tree (`2fcca88e…` each), which is what
`apps/web/src/workspace-modal-register-css.test.ts` pins.

**4.1 Client gates** — `issue002-client-gates.sh` stamps `HEAD=425f4f678` into each transcript.

| command | result | transcript |
| --- | --- | --- |
| `npm run typecheck` (`tsc --noEmit`) | `TYPECHECK_EXIT=0`, no diagnostics | `typecheck-2026-12-13.txt` |
| `npm run build` (`tsc -p tsconfig.build.json` + esbuild 0.28.2) | `BUILD_EXIT=0`, `Done in 1797ms`, five bundles | `build-2026-12-13.txt` |
| `npm test`, workspace suite block | `tests 2169 / suites 11 / pass 2169 / fail 0`, 87,345 ms | `client-tests-2026-12-13.txt` |
| `npm test`, preview-server block | `tests 16 / pass 16 / fail 0`, 377 ms | `client-tests-2026-12-13.txt` |

The workspace block runs every `apps/web/src/*.test.ts` file, so on this tree it includes the suites
that arrived with main; that is why its count is measured on the merged head and no figure is inherited
from the branch's own earlier run. `issue002-client-per-file.txt` runs the five files this clause is
credited to on their own — `workspace-issue-navigator.test.ts` 28, `workspace-issues.test.ts` 13,
`workspace-modal-register-css.test.ts` 8, `workspace-desktop-shell.test.ts` 73,
`workspace-shortcut-catalogue.test.ts` 4, each `fail 0` — as a breakdown of what the 2,169-block
contains, not as tests additional to it.

**4.2 Per-clause backend suites** — `issue002-targeted-suites.txt` ends `140 passed in 5.92s`,
`TARGETED_EXIT=0`, stamped `HEAD=425f4f678`. `issue002-targeted-per-file.txt` runs the same four files
apart: `test_p6_issue_navigator_routes.py` 10, `test_p6_issue_repository.py` 15,
`test_p6_code_reference.py` 21, `test_privilege_gates_v26.py` 94 — which sum to the 140 exactly, so the
combined figure contains no duplicate run of any test.

**4.3 Which checkout the suites imported** — `issue002-module-origin.txt` prints
`PROBE_HEAD=425f4f678` and `PACKAGE_PATHS=[…]`, and because `construction_pm` is a namespace package on
this checkout (its own `__file__` is `None`), the proof is the three `MODULE_ORIGIN_*` lines:
`p6_issue_repository.py`, `privilege_gates.py` and `p6_code_reference.py` all resolve inside
`…\GitHub\cubi-line3-sch007\src\construction_pm`, with `PYTHONPATH` set to that same `src`. The second
entry in `PACKAGE_PATHS` is the other clone's `src` from the editable install; it is listed, not used.

**4.4 What the browser actually executed** — `served-bundle-proof.txt` names the artifact from the
socket rather than from a path: `apps/web/app.html:29` loads `/dist/main.bundle.js`, and that URL answers
`HTTP=200 BYTES=5274130 SHA256=e205d65ebd7112eb186b121c8613be7d1c686dc3a7a1aa3c37769856f7068b58`, which is
the same hash as `/dist/web/src/main.bundle.js` and as `apps/web/dist/web/src/main.bundle.js` on disk. So
the page walk below drove the build this head produced, not a stale bundle.

**4.5 Served HTTP witness** — `served-http-witness-transcript.txt`, ending `SERVED_WITNESS_SUMMARY
checks=32 passed=32 failed=0` and `SERVED_EXIT=0 SHA=425f4f678`. It runs
`served-http-witness.py` from this directory (222 lines, `git status` clean against the commit that added
it, so the executed file is the reviewed file) against the same preview process on port 4191 that the page
witness uses, over real HTTP with no test harness. The statuses it recorded are 14×`200`, 1×`201`,
1×`303`, 4×`400`, 1×`401`, 1×`404`, and the refused ones are the assertions: an unauthenticated scan
answers `SESSION_REQUIRED`, each out-of-vocabulary filter answers `INVALID_*_FILTER`, and
`/api/p6/issue-navigator/anything` answers `ROUTE_NOT_FOUND` instead of being matched by prefix.

| matrix clause | witness checks | served answer |
| --- | --- | --- |
| one window, many projects | `one read lists both projects`, `the aggregated rows order by project then issue id` | rows from `CUBI-REF-001` and the witness project, ordered by project then issue id |
| the scan is the session's own list | `the scan covers every project the session lists`, `nothing was skipped for a reader that can open them all` | `scanned=7 listed_after_create=7`, `skipped=[]` |
| open work by default | `the default scan is the open vocabulary only`, `state=all reveals the resolved record` | `open`+`in_progress` rows, then `n=30` at `state=all` |
| per-project counts agree with rows | `the per-project counts match the rows they describe` | `listed_by_project` tally equals the row grouping |
| filters follow the stored vocabulary | `one status filter narrows the aggregate`, `the owner column is searchable across projects`, `a named project scopes the scan` | `resolved` rows only, one foreign owner, `scanned=1` |
| an unreadable project is reported | `an unlisted project answers as its own skip row` | `200` with `skipped:[{project_id, error:"PROJECT_NOT_VISIBLE"}]` |
| a bad filter is refused, not ignored | the four `INVALID_*_FILTER` checks | `400` with the code named in each line |
| the bound is a bound, not a lie | `a meaningless limit falls back…`, `a limit above the cap is clamped…`, `the limit cuts after ordering and says so`, `a limit above the row count does not claim truncation` | `limit=200`, `limit=1000`, `n=1 truncated=True`, `n=30 truncated=False` |

**4.6 Page witness** — `apps/web/e2e/issue-navigator-v26.mjs` (873 lines) drives Chromium against that
bundle. `browser-witness-transcript.txt` ends `Scenarios: 13 passed, 0 failed`, `BROWSER_EXIT=0
SHA=425f4f678`, and `browser/issue-navigator-v26.json` records `testedCodeSha 425f4f678`,
`contract cubi-issue-navigator-v26.v1`, `baseUrl http://127.0.0.1:4191`, the seed
`{activityId: "A100", wbsId: "WBS-RPS-ROOT"}`, `exceptions 0`, `consoleErrors 0`, `apiFailures 0`,
25 requests to `/api/p6/issue-navigator` (24×`200`, 1×`400`), and 12 screenshots — all 12 with distinct
`sha256`, so no scenario is a re-shoot of another. The PNGs live under `browser/`, named
`01-two-projects-open` … `11-navigator-1280x720` and `13-viewer-navigator`; scenario 12 is the
aggregate-versus-session-list comparison and has no frame to photograph.

| scenario | what the page showed |
| --- | --- |
| 01 two projects, issues in both | the second project is created through the canonical route (`201`), its read model carries activities and WBS nodes, the issue writes answer `200`, and a reload lists the foreign project among the six the session reports |
| 02 Tools ▸ Issue Navigator | the window is a `<dialog>` carrying `cp-modal-register` and `cp-desktop-dialog`, headed "Issue Navigator", rows come from more than one project with every project cell filled, and the single read (no `state=` parameter) matches the served list row for row and in store order |
| 03 the default list is open work | the resolved witness issue is absent from the default rows, ticking Display Options sends `state=all` and reveals it, the box stays checked, and the summary stops calling the rows "open issues" |
| 04 the window's filters | `status=resolved` and `state=all` arrive together and every row is resolved, the free-text box matches the foreign issue by id and nothing by resolution note (empty text `No issue matches the current filters`), the owner filter sends `owner=`, and `priority=critical` returns only critical rows |
| 05 "this project only" | the scope select starts at `all` with options `all,current`, the scoped read sends `project=<open id>` only, every row belongs to that project, the summary says "one project", and switching back restores both projects |
| 06 an armed row | clicking the linked row arms it, all three destination buttons are enabled and their titles say "Open this issue"; an unlinked row leaves Activities and WBS disabled with "no link for this view"; the armed row carries the selection class, a painted background distinct from its neighbours, an inset marker, and sits inside the table's visible band after the repaint |
| 07 jump to Activities | the schedule window becomes active with exactly one row claiming the selection, that row is the issue's own `A100`, it holds focus, and no confirmation dialog interrupts the jump |
| 08 jump to WBS | the WBS window becomes active and selects the connected node `WBS-RPS-ROOT` |
| 09 jump from a foreign project | after the switch the Issues window is active, the foreign project is the active tab, one register row is selected (`NAV-OTHER-MXLJACXD`), it is `in_progress`, its caption is not "No selection", and no dialog frame survives |
| 10 Alt+T then I | the accelerator opens the same window (heading "Issue Navigator", every control present) and closing leaves `0` navigator frames mounted |
| 11 1280×720 | the dialog has a real layout box inside the viewport, the table box has height, rows survive, and the destination buttons still render |
| 12 aggregate equals the session list | the read answers `p6-issue-navigator.v1` / `p6_issue_navigator`, `scanned_projects` equals the length of the session's own `/api/projects` list, nothing is skipped, every row's project is one of those ids with an integer project revision, the foreign row carries `record_revision 1`, an unlisted project returns `200` with a skip entry and no rows, a bad status returns `400 INVALID_STATUS_FILTER`, and `limit=1` reports `truncated` |
| 13 a reviewer | the reader persona's read answers `200` over the same project set, the window opens with the served row count, the window renders no `submit` control, and the walk ends with `exceptions 0`, `consoleErrors 0`, `apiFailures 0` |

### 4.7 Re-measured on the head that carries RES-006's tree — `03d774b91`

While §4.1–§4.6 measured `425f4f678`, `origin/main` moved twice more (PRO-004's landing, then RES-006's
final head). The row is credited on a tree that carries both, so the branch merged RES-006's
`7f0299147` — the exact tree PR #2406 squash-merges — producing **`03d774b91`**. The merge was previewed
before it was made: `git merge-tree --write-tree --name-only 6ed2a9c59 7f0299147` printed a tree OID and
exited 0, i.e. **no conflicted file**, and the merge brought 89 files, all of them main's and RES-006's
own work (scenario/WBS code, `activity_master_repository.py`, the evidence bundles) — this unit's files
are not in that delta except where main also touched them.

The worktree also matters: the C: cleanup removed the sibling worktrees, and the `425f4f678` transcripts
were produced in a checkout whose `apps/web/node_modules` was a symlink into one of them. A fresh
worktree at `…\GitHub\cubi-line3-issue002` was therefore created **from this branch alone** and given its
own toolchain by `npm ci`, so nothing below runs through a dangling link.

| gate, re-run on `03d774b91` | printed result | transcript |
| --- | --- | --- |
| `compile()` sweep over `de337f608...HEAD` Python | `COMPILE_SCANNED=43 COMPILE_FAILED=0` | `issue002-combined-2026-12-13-compile-sweep.txt` |
| shortcut catalogue scanner | `CHECK OK: 26 shortcut rows match DESKTOP_SHORTCUTS.` | `issue002-combined-2026-12-13-catalogue-check.txt` |
| module origin | `PROBE_HEAD=03d774b91`; all four `MODULE_ORIGIN_*` lines (`p6_issue_repository`, `privilege_gates`, `p6_code_reference`, `http.project_lifecycle_routes`) resolve inside `cubi-line3-issue002\src` | `issue002-combined-2026-12-13-module-origin.txt` |
| targeted backend suites, together | `140 passed in 26.23 s`, `TARGETED_EXIT=0` | `issue002-combined-2026-12-13-targeted-suites.txt` |
| the same four files, apart | 10 + 15 + 21 + 94 = **140**, each `exit=0` | `issue002-combined-2026-12-13-targeted-per-file.txt` |
| `npm run typecheck` | `TYPECHECK_EXIT=0`, no diagnostics | `issue002-combined-2026-12-13-typecheck.txt` |
| `npm run build` | `BUILD_EXIT=0`, `Done in 25366ms`, `main.bundle.js` = **5,278,064 bytes** sha256 `c1bc873433686c9656502f221f5f78e4494e9ff9a340496f88969e0f57bd77fb` | `issue002-combined-2026-12-13-build.txt` |
| `npm test` | **2,170 tests / 11 suites / 2,170 pass / 0 fail** in 710,493 ms, then a separate block **16 tests / 16 pass / 0 fail** in 479 ms; `NPM_TEST_EXIT=0`. One client test more than `425f4f678`'s 2,169, added by the code this merge brought in. The duration is inflated: this run shared four threads with RES-006's whole-suite gate, which is recorded here rather than hidden, because the pass/fail counts are what the row claims | `issue002-combined-2026-12-13-client-tests.txt` |
| the five client files this clause is credited to, run apart | 28 + 13 + 8 + 73 + 4 = **126 pass / 0 fail**, every file `exit=0` — the same split §4.1 reported on `425f4f678`, re-measured. A breakdown of the 2,170-block, never an addition to it | `issue002-combined-2026-12-13-client-per-file.txt` |
| served HTTP witness | `SERVED_WITNESS_SUMMARY checks=32 passed=32 failed=0`, `SERVED_EXIT=0`, stamped `HEAD=9f72ad4da` | `issue002-combined-2026-12-13-served-transcript.txt` |
| page witness | `Scenarios: 13 passed, 0 failed`, `BROWSER_EXIT=0`; `browser/issue-navigator-v26-combined.json` carries `testedCodeSha 9f72ad4da`, `gitHead 9f72ad4da7b0fb9759a37ec6bb29701a607d63a7`, 13 scenarios all `pass`, `exceptions []`, `consoleErrors []`, `apiFailures []`, 12 screenshots, `capturedAt 2026-12-13T17:39:04.801Z` → `finishedAt 2026-12-13T17:40:25.670Z` | `issue002-combined-2026-12-13-browser-transcript.txt` |

**Which head each figure was taken on.** The gates above ran on `03d774b91` — this branch with RES-006's
final head `7f0299147` merged in. The two witnesses ran one commit later, on `9f72ad4da`, which is that
merge plus the transcripts the gate pass wrote; `git diff --name-only 03d774b91..9f72ad4da` lists no
non-`docs/` file, so the code the preview server executed is `03d774b91`'s code, and both witness outputs
stamp `9f72ad4da` because that is the checkout they were driven from. The witness pass kept **port 4191**
on purpose: `served-http-witness.py` hardcodes `BASE = "http://127.0.0.1:4191"`, and §4.5's claim that the
executed file is the reviewed file only holds if the committed script runs unchanged — unlike RES-006's
4190, 4191 is not on the browser's restricted-port list, which node's own `fetch` confirmed before the
server was started. The `425f4f678` artifacts were copied to `…-425f4f678` names (transcripts, JSON, and
every PNG) before this run overwrote them in place, so the earlier head's evidence stays reviewable, and
the server closed cleanly at the end of the run (`SERVER_CLOSED`, no listener left on 4191).

**Pointer shift caused by the merge.** Four of §3's anchors name lines in files that the merge changed,
so they are listed rather than quietly rewritten: §3 measures the *gap* on `de337f608` and keeps that
head's numbers, while the same facts were located again on `03d774b91`:

| §3 claim | pointer on `de337f608` | same content on `03d774b91` |
| --- | --- | --- |
| the route layer parses the `/p6/issues` prefix | `http/project_lifecycle_routes.py:7762` | `:7924-7925` |
| the preview wires the issue API object | `preview/runtime.py:2402` | `:2418` (`issue_api = P6IssueAPI(...)`) |
| the preview hands it to the route layer | `preview/runtime.py:2700` | `:2716` (`p6_issue_api=issue_api,`) |
| production composes the per-project register | `deployment/production_runtime.py:2025` | `:2028` |
| production forwards it to the route layer | `http/production_composition.py:1182` | `:1186` |
| §5's cross-project park in `onJump` | `main.ts:3816` | `:3832` (`if (target === "issues") requestIssueReveal(row.project_id, row.issue.issueId);`) |
| §5's switch-and-return after the park | `main.ts:3817-3820` | `:3833-3836` |
| the WSGI admission rule | `http/wsgi.py:58` | `:58` — unchanged |
| `preview/server.py` carries no issue route | `grep -ic issue` = 0 | re-checked on this tree: still **0** |

Only those five files moved, and every other path this bundle cites is byte-identical between
`425f4f678` and `03d774b91` — `git diff --quiet 425f4f678..HEAD -- <path>` prints nothing for
`apps/web/app.html`, `apps/web/styles.css`, `apps/web/public/styles.css`,
`apps/web/src/workspace-issue-navigator.ts`, `apps/web/src/workspace-desktop-shell.ts`, its test,
`src/construction_pm/p6_issue_repository.py`, `src/construction_pm/p6_code_reference.py` and
`src/construction_pm/http/wsgi.py` — so the client-side pointers in §2 and §4 hold without adjustment.

### 4.8 The whole-suite red, its root cause, and the head that closes it — `e017a97d0`

The first whole-python-suite run on the combined tree was taken on `3ecddd4ef` (that head's own
transcript, `issue002-3ecddd4ef-full-suite.txt`): **1 failed, 8209 passed, 394 skipped, 33 warnings,
17 subtests passed in 4901.80 s (1:21:41)**. The failure was not in this unit's code but in this unit's
debt: `tests/test_web_scheduling_reference_generator.py::test_web_scheduling_reference_catalog_is_generated_from_authoritative_registry`
compares the committed Web catalogue against the registry it is generated from, and this branch added the
ISSUE-002 requirement to `src/construction_pm/p6_code_reference.py` without re-running
`scripts/generate_web_scheduling_reference.py`, so the served catalogue carried 72 requirement IDs against
a registry of 73. The fix is the generator's own output, not an exception: `e017a97d0` regenerates the
artifact and re-pins the client count. The regeneration also carries two gap sentences that are main's
registry prose catching up in the generated view — the ID/status check the test polices does not cover
them, which the commit message says out loud rather than leaving to the diff.

Everything the row is credited on was then measured on that head, and on no other:

| re-measured on `e017a97d0` | printed result | transcript |
| --- | --- | --- |
| whole Python suite | **8210 passed, 394 skipped, 33 warnings, 17 subtests passed in 6356.32 s (1:45:56)**, `HEAD=e017a97d0 FULL_PYTEST_EXIT=0`. 8210 is `3ecddd4ef`'s 8209 passed plus the one catalogue test that this head repairs — the two figures are the same population, not an addition. The duration is longer than the earlier 4901.80 s because this run shared four threads with RES-007's combined gate (`npm run typecheck` / `npm run build` / `npm test`, 21:16:52Z → 21:23:55Z); the counts are what the row claims, the wall-clock is recorded so nobody reads it as a regression | `issue002-e017a97d0-full-suite.txt` |
| `npm test` (client) | **2,170 tests / 2,170 pass / 0 fail**, then a separate block **16 tests / 16 pass / 0 fail**; `HEAD=e017a97d0 CLIENT_EXIT=0 DURATION_MS=236619`. The 2,170 block and the 16 block are two suites, never summed | `issue002-e017a97d0-client-tests.txt` |
| served HTTP witness | `SERVED_WITNESS_SUMMARY checks=32 passed=32 failed=0`, opened `2026-12-13T19:22:42.321884+00:00`, stamped `HEAD=e017a97d0 SERVED_EXIT=0` | `issue002-postfix-2026-12-13-served-transcript.txt` |
| page witness | `Scenarios: 13 passed, 0 failed`, `HEAD=e017a97d0 BROWSER_EXIT=0`; `browser/issue-navigator-v26-postfix.json` carries `gitHead e017a97d05a3a04089babc8eff9a1fce681a2402`, `testedCodeSha e017a97d0`, all 13 scenarios `pass`, `exceptions []`, `consoleErrors []`, `apiFailures []`, 12 screenshots, `capturedAt 2026-12-13T19:23:00.065Z` → `finishedAt 2026-12-13T19:24:39.645Z` | `issue002-postfix-2026-12-13-browser-transcript.txt` |

The `9f72ad4da` witnesses §4.7 records were kept rather than overwritten: that head's 12 screenshots are
preserved under `browser/9f72ad4da-*.png` and its bundle stays at
`browser/issue-navigator-v26-combined.json`, while the plain-named PNGs and
`browser/issue-navigator-v26.json` now hold the `e017a97d0` run. The regeneration commit changes a
generated artifact and the client count that pins it; it touches none of the navigator's own files, which
is why both witnesses re-run green instead of being re-authored.

### 4.9 The combined tree that is level with current main — `f643a3fd7`

PR #2425's branch was one commit behind main after the responsive-audit parity guard landed
(`cb03f0cad`), so `origin/main` was merged in as `f643a3fd7` (no local merge to main; the merge
commit is the branch's own). `issue002-merged-tree.sh` then re-measured the row on that head,
preserving the previous head's artifacts first (`browser/e017a97d0-*.png`,
`issue-navigator-v26-e017a97d0.json`).

| leg | result | transcript |
| --- | --- | --- |
| compile() sweep over `de337f608..HEAD -- '*.py'` (two-dot, so the merge's files count) | **45 files scanned, 0 failed**, `COMPILE_EXIT=0` | `issue002-merged-2026-12-14-compile-sweep.txt` |
| module origin (in-checkout lines) | **4 of 4** point into `cubi-line3-issue002/src/construction_pm`, run `2026-12-13T22:57:51Z` | `issue002-merged-2026-12-14-module-origin.txt` |
| targeted suites together | **140 passed in 37.83 s** | `issue002-merged-2026-12-14-targeted-suites.txt` |
| targeted suites per file | **4 of 4 exit=0** — 10 + 15 + 21 + 94 = 140, the same population as the together run, never summed | `issue002-merged-2026-12-14-targeted-per-file.txt` |
| `npm run typecheck` | `TYPECHECK_EXIT=0` | `issue002-merged-2026-12-14-typecheck.txt` |
| `npm run build` | `BUILD_EXIT=0`, bundle **5,308,059 bytes**, sha256 `cff8f2c17ec4d74f6400df6cd4d1416c805870c7f20c1e87e10fe33471b0b1ce` (`main.bundle.js`), ran `2026-12-13T23:03:18Z` | `issue002-merged-2026-12-14-build.txt` |
| `npm test` | **2,172 tests / 2,172 pass / 0 fail** (11 suites, 553,222.6 ms), then a separate block **16 / 16 / 0** (2,474.3 ms); `HEAD=f643a3fd7 CLIENT_EXIT=0 DURATION_MS=687122`, ended `2026-12-13T23:19:52Z`. The two blocks are two suites, never summed. This is the merged tree's own population — §4.8's 2,170 belongs to `e017a97d0`'s tree and is not added to it. The wall-clock is inflated because the run shared four threads with RES-007's gate chain on `9a2829a88` | `issue002-merged-2026-12-14-client-tests.txt` |
| shortcut catalogue `--check` | `CHECK OK: 26 shortcut rows match DESKTOP_SHORTCUTS`, `CATALOGUE_EXIT=0` | `issue002-merged-2026-12-14-catalogue-check.txt` |
| served HTTP witness (32 checks, committed script unmodified) | **32 passed / 0 failed**, `HEAD=f643a3fd7 SERVED_EXIT=0`, finished `2026-12-13T23:21:02Z` | `issue002-merged-2026-12-14-served-transcript.txt` |
| page witness (13 scenarios) | **13 passed / 0 failed**, `HEAD=f643a3fd7 BROWSER_EXIT=0`; `browser/issue-navigator-v26-merged-2026-12-14.json` carries `gitHead f643a3fd73236238bf745d2b36a79ea523a87549`, `testedCodeSha f643a3fd7`, 13 scenarios `status:pass`, `exceptions []`, `consoleErrors []`, `apiFailures []`, 12 screenshots, `capturedAt 2026-12-13T23:21:13.178Z` → `finishedAt 2026-12-13T23:23:37.820Z` (transcript closes `23:25:23Z` after the server shutdown) | `issue002-merged-2026-12-14-browser-transcript.txt` |

The whole-suite figure this row claims is §4.8's `e017a97d0` run (8210 passed / 394 skipped /
0 failed, transcript `issue002-e017a97d0-full-suite.txt`); the merged tree's whole-suite number is
CI's job on `f643a3fd7`, recorded in §4.10 once the checks land — never re-attributed to
`e017a97d0`'s transcript.

### 4.10 CI on the PR head — `990ecf90d`

CI runs on the PR head (`f643a3fd7` plus the evidence/docs commit, the code tree unchanged since the
§4.9 witnesses), and both check-runs and commit statuses are recorded — they are different systems and
neither is read as the other (`issue002-ci-heads.txt`).

| CI leg | result |
| --- | --- |
| `test (3.11)` / `test (3.12)` / `test (3.13)` | all three `completed/success` |
| `typecheck (apps/web)` / `(apps/client-sync)` / `(apps/mobile)` / `(apps/desktop)` | all `completed/success` |
| `web` | `completed/success` |
| `Vercel Preview Comments` (check-run) | `completed/success` |
| `Vercel – cubi-web-preview` (commit status) | `success`, aggregate state `success` |

9 of 9 check-runs green and the one commit status green. The merged-tree whole-suite number this row
claims stays §4.8's `e017a97d0` run; CI's green here is the combined-tree leg, recorded as CI and not
re-attributed as a local suite figure.

## 5. Open decisions for the owner (costed; nothing below was changed silently)

**D1 — "the open project's issues" (singular) versus the matrix's plural.** §1.2 and §1.3 both say
the navigator tracks *the open project's* issues, while §1.2 also says the table lists issues
"including project issues, if any" and §1.8 records the matrix criterion as plural. This unit ships
the plural: one read over every project the session's own `/api/projects` list returns, each row
carrying its project. The narrow reading is available inside the shipped behaviour — the scope switch
sends `project=<id>` and the scan covers one project — so the owner can settle on the singular by
changing the switch's default rather than the route. Cost to make the singular read the *only*
behaviour: the aggregated route, its five route tests and the served witness's cross-project checks
would all be withdrawn, and row 119's criterion would no longer be met; that is a scope reduction,
so it is not done here.

**D2 — the Tools row reads "Issue Navigation…", the dialog heading reads "Issue Navigator".** §1.1
says "Choose Tools, Issue Navigator", and the hot-key table (corpus line 2186, footer `Page 16 of
93`) names the same command "Issue Navigation". The menu row follows the hot-key page and keeps the
shell's `…` convention for a command that opens a dialog; the heading follows the dialog-box
reference, which is what the window is called. If the owner wants Help's Ch.6 wording on the menu
instead, the change is one label in `apps/web/src/workspace-desktop-shell.ts:1553` and its assertion in
`workspace-desktop-shell.test.ts:1444`; nothing else in the tree names the row's text, because the
generated `cubi-shortcut-catalogue.tsv` covers only the `shortcut.*` ids in `DESKTOP_SHORTCUTS` and the
parity matrix's `ENG-KEY-K096` records Help's own capability name rather than CUBI's label. No
behaviour changes.

**D3 — the display bound is a product choice, not a Help clause.** Help states no row limit for this
window. `ProjectLifecycleHttpRoutes.NAVIGATOR_DEFAULT_LIMIT = 200` and
`NAVIGATOR_MAX_LIMIT = 1_000` cap one read, and a cut is reported as `truncated` rather than shown as
a complete list. Paging the window (a "next 200" that keeps the same filters) would cost a cursor on
the aggregated read plus the client control and its witness; raising or lowering the two constants
costs nothing but the constants and the assertions that name them.

**D4 — three of Help's five buttons are not built: Tracking, Resources, Notify.** This is the row's
largest honest gap, and for two of the three the record has no target to jump to: an issue stores
`wbs_id`, `activity_id` and `document_refs` (`src/construction_pm/p6_issue_repository.py:84-86`) but
no tracking-layout id and no resource id, so "the selected issue's details with its assigned tracking
layout" (§1.7) and "the selected issue's resource details" (§1.2) have nothing to resolve. Building
them means the assignment surface first (layout→issue, resource→issue) and only then the button.
Notify sends email (§1.2), and the product has no mail transport in this scope. Each is priced as its
own unit; recording the omission here is what keeps the row from claiming a five-button parity it does
not have.

**D5 — across projects, the Issue Details jump lands on the record; the other two open the window.**
Inside the open project, the Activities and WBS buttons resolve the row the issue points at and select
it. For a row in another project, `onJump` parks the Issue Details request one line earlier
(`requestIssueReveal(row.project_id, row.issue.issueId)` at `main.ts:3816`), then runs the canonical
project switch and returns (`main.ts:3817-3820`), so the foreign project's register consumes the
parked request on mount and the issue row is selected there — which is what browser scenario 09
measures. The Activities and WBS cases have no park: their destination window opens at its own last
selection and the user picks the row. Closing D5 means the same park-and-consume for the activity
grid and the WBS tree — both painted from a schedule model that does not exist until the switched
project's bootstrap has been read — plus two more witness scenarios that jump a foreign row into
those windows. The row's criterion ("a row opens the issue in its project") is met today by the Issue
Details landing; landing on the activity in a project that was not open is beyond it, which is why it
is a decision rather than a defect.

**D6 — "Show the Issue Navigator dialog at startup" is not implemented.** §1.6 quotes the User
Preferences clause. There is no preference key for it, no read of one at workspace start, and no
witness of such an open. Cost: one preferences field plus the startup hook; it belongs with the User
Preferences row rather than smuggled in here.

**D7 — one read never joins two tenants.** `P6IssueAPI.navigator` raises `NAVIGATOR_TENANT_MIXED`
before it authorizes anything when the target set spans tenants, because a project id is only unique
inside its tenant and a joined row could not honestly name where it came from. The route builds its
targets from the session's own list, so in the shipped runtime the guard is unreachable; the preview
runtime lists every project under one tenant, which is why the served witness scans seven projects
without tripping it. If the owner wants one read to span a multi-tenant portfolio, the contract has
to carry the tenant per row to the client first.

**D8 — the keyboard line's `ENG-KEY-K096` row now describes the old destination.**
`docs/qa/CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv` carries Tools: Issue Navigation (Alt-T, I) as
`VERIFIED`, probed on the base where the row was bound to `window: "issues"`; its `actual` column
records a window-strip change (`12737->12742`) and the note that Help's name was modelled as
`tools.period-performance` on `O`. This unit keeps the letter binding — `accessKey: "i"` on the same
row id, asserted in `workspace-desktop-shell.test.ts` and opened by keyboard in browser scenario 10 —
and changes what running it does: a `<dialog>` over `/api/p6/issue-navigator` instead of a window
switch. The keyboard line's row is not this unit's to re-status, so nothing was edited there; the
divergence is recorded here so that a reader of `K096`'s evidence knows it predates row 119. Re-probing
the cascade for the dialog belongs to the keyboard line.

## 6. Reproduction

The three client/browser/served artifacts come from one process tree: `npm run build` on the tested
head, then a preview server booted against a fresh SQLite file, then the page witness, then the
served HTTP witness — in that order, against the same running server, so the served transcript
describes the database the page witness left behind. The runner is
`$LOCALAPPDATA/cubi-gates/issue002-run.sh`; equivalently, by hand:

```bash
cd apps/web && npm run build                       # the preview serves apps/web/dist off disk
PYTHONPATH="$PWD/../src" python -m construction_pm.preview.server \
  --database "$LOCALAPPDATA/Temp/issue002-browser-fresh.sqlite3" --port 4191   # fresh file, health 200 first
CUBI_PREVIEW_URL=http://127.0.0.1:4191 CUBI_TESTED_CODE_SHA=<head> node e2e/issue-navigator-v26.mjs
CUBI_PREVIEW_URL=http://127.0.0.1:4191 CUBI_TESTED_CODE_SHA=<head> \
  python docs/workspace/evidence/line3-issue002-issue-navigator-2026-12-12/served-http-witness.py
```

The gates:

```bash
cd apps/web && npm run typecheck && npm run build && npm test && cd ../..
PYTHONPATH="$PWD/src" python -m pytest -q -p no:cacheprovider
```

`PYTHONPATH` has to point at this clone's `src`: `construction_pm` is a namespace package that is
editable-installed from a sibling clone, so a gate or witness that does not set it measures that other
tree. The served witness and the page witness both stamp `CUBI_TESTED_CODE_SHA` into their transcripts
and the build precedes both, because `construction_pm.preview.server` reads `apps/web/dist` from disk
per request — an unbuilt tree would serve a bundle without the navigator and the witness would fail
for the wrong reason. The page witness seeds its own two projects
(`E2E-NAV-<stamp>` and its issue pair) and asserts against the seeded reference corpus rather than
against a two-project fixture, so it passes on a database that already holds other issues; it is
idempotent against a runtime that has seen it before.

## 7. What this row still cannot claim

- **Three of Help's five destination buttons do not exist**, and two of them have no target field on
  the record (§1.2, §1.7, decision D4). The window's own doc comment names the omission in the code,
  the client suite asserts the three absent buttons are not rendered
  (`workspace-issue-navigator.test.ts`, "the window asks for open issues first…") and the page witness
  asserts it against the served DOM, so a future reader cannot mistake the window for parity.
- **A cross-project jump lands on the issue, not on the record the issue names.** The Issue Details
  hand-off does select the foreign project's own issue row (browser 09), but its Activities and WBS
  hand-offs stop at opening the destination window (decision D5). Within the open project both of
  those select and focus the row (browser 07/08); across projects the user selects it.
- **No saved filters, no column customization, no per-user layout for the navigator itself.** §1.2's
  Display Options bar is honoured as a set of controls that re-read the register, not as a layout the
  user can persist. The register's layout machinery is keyed to windows that own a table layout; the
  navigator is a modal, and this unit does not give it one.
- **Notify has no mail transport** (§1.2 "Sends email about the selected issue"), so the row makes no
  email claim anywhere.
- **Where the proofs run.** The page witness drives Chromium against the built bundle served by
  `construction_pm.preview.server` on port 4191 from a fresh SQLite file; the served witness drives
  the same process over HTTP; the backend gate runs on SQLite. Postgres is pinned only by stub
  connections in `tests/test_p6_issue_repository.py` (`:272`, `:317`, `:338`), so no claim is made
  about navigator behaviour on a Postgres deployment. Nothing here was witnessed against a deployed
  artifact or the owner's live 4188 preview.
- **The row is WIRED_WRITE, not VERIFIED.** The clauses this unit cannot close are D4's two buttons,
  D5's cross-project selection, and D6's startup preference; the acceptance row also carries the
  owner's click-through, which has not been performed.
