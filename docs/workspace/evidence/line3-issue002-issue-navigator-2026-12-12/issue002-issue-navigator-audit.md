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

Filled from the built head; see §4 for the transcript each claim points at.

| clause (from §1) | product behaviour built | proof |
| --- | --- | --- |
| to be filled | to be filled | to be filled |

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
  layer at `2700`. So a cross-project list has no source today, and `deployment/production_runtime.py:2024`
  records that `/p6/issues` stays `ROUTE_NOT_FOUND` in production.
- **The client has the destination windows, not the navigator.** `apps/web/src/workspace-issues.ts`
  (884 lines) is the Project Issues register for one project, `apps/web/src/workspace-field-issues.ts`
  (126 lines) its field layer, and `apps/web/e2e/issues-v26.mjs` (795 lines) already witnesses the
  register. The buttons Help names in §1.1 all point at windows the product already has; what is
  missing is the window that selects an issue and the jump.
