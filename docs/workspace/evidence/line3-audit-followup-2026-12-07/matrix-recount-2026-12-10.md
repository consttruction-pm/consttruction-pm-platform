# Matrix re-count against the committed Help v26 corpus — 2026-12-10

Line 3's charter makes the matrix the authority and requires that no Version 26 Help clause is left
without a final status. The last full count of that claim was made against a matrix copy of 76 rows on
`ef508b649d890be2090b762d22fb633875c68d91` (`not-audited-rows-audit.md`); the matrix has grown a long way
since, and the growth itself had not been checked back against the Help bookmark tree. This pass does that
check mechanically rather than from memory, and it is the reason 24 rows are opened in the same PR.

## Inputs, measured rather than assumed

| Input | Measured value |
| --- | --- |
| Matrix read | `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` on `origin/main 327de401c` (the merge of #2356) |
| Requirement rows in that copy | **80** |
| Status distribution before this PR | 52 WIRED_WRITE, 12 WIRED_READ, 8 NOT_AUDITED, 6 VERIFIED, 2 MISSING |
| Authority column that is not a Help document | 7 rows (CUBI product/AI/design owner requirements) |
| Help corpus | `docs/reference/help/engineering-v26/outline.json` — P6 Professional Help G57535-02, edition V26, **815 PDF pages, 988 bookmarks** |
| Bookmarks by depth | depth 0: 14 (chapter openers + Contents), depth 1: 110, depth 2: 572, depth 3: 258, depth 4: 34 |
| Text layer | `docs/reference/help/engineering-v26/pages.txt` — 43,089 lines, split on `\f`, so PDF page *n* is `pages[n-1]` |
| Printed page labels | taken from each page's own `Page N of M` footer, which restarts per chapter: Ch.2 of 93, Ch.3 of 66, Ch.5 of 68, Ch.6 of 61, Ch.8 of 31, Ch.9 of 16, Ch.10 of 5, Ch.11 of 31, Ch.12 of 49, Ch.13 of 18 |

## Method, and what it can and cannot prove

Every depth-1 and depth-2 bookmark (682 sections) was compared with the matrix text: a section counts as
traced when its own title appears in the file, or when at least 66% of its content words appear inside one
row, or 80% appear across the file. Of the 682 sections, **614 trace to a row and 68 do not**. Each of those
68 was then decided by hand against source on `327de401c` — a code pointer, a privilege name, or the absence
of either — and given one of four decisions: a new row, already covered by a named row, not applicable under
the owner's Enterprise/EPPM scope rule, or informational text with no product command behind it.

The matcher is deliberately generous, so it can only ever produce a *candidate list*, never a status: a
section whose words appear in a row is not proof that the row satisfies it. That is why the residual 68 were
read individually and why the table below records the deciding evidence for each. Conversely the matcher is
not exact: 13 of the 68 turned out to be clauses the matrix already covers under different wording, and three
of those 13 are recorded as **proof gaps** in existing rows rather than as new rows, because the behaviour
exists but the row's Required-proof text does not name it.

## The 68 sections that did not trace, and the decision for each

| Chapter | Help section (bookmark) | PDF page | Printed page | Decision | Deciding evidence |
| --- | --- | --- | --- | --- | --- |
| 11 Tools | Launching External Applications | pdf 424 | printed page 1 | NEW ROW → TOOLS-003 | privilege names only (security_privileges.py:413, :662) |
| 11 Tools | P6 Visualizer | pdf 426 | printed page 3 | NEW ROW → TOOLS-007 | governed also by visualizer-help-v26 |
| 11 Tools | P6 Visualizer overview | pdf 426 | printed page 3 | NEW ROW → TOOLS-007 | same clause family |
| 11 Tools | Launching P6 Visualizer from P6 Professional | pdf 427 | printed page 4 | NEW ROW → TOOLS-007 | only the visualizer_login preference exists (administration_persistence.py:987) |
| 11 Tools | Timesheets overview | pdf 427 | printed page 4 | NOT_APPLICABLE → EPPM-001 | sits under Approvals (P6 EPPM Only) |
| 11 Tools | Set a project's summarization options | pdf 432 | printed page 9 | NEW ROW → TOOLS-005 | summarize.py:70 states periods are not stored |
| 11 Tools | Automating processes with Job Services (P6 Professional Only) | pdf 434 | printed page 11 | NEW ROW → TOOLS-004 | same clause family |
| 11 Tools | Job Services (P6 Professional Only) | pdf 434 | printed page 11 | NEW ROW → TOOLS-004 | one SchedulingJobService exists (production_composition.py:710) |
| 11 Tools | Select a baseline for summarization | pdf 434 | printed page 11 | NEW ROW → TOOLS-005 | same service |
| 11 Tools | Configure a job service (P6 Professional Only) | pdf 435 | printed page 12 | NEW ROW → TOOLS-004 | same clause family |
| 11 Tools | Change data globally | pdf 439 | printed page 16 | COVERED → UTIL-001 | Global Change preview/apply row already carries this clause |
| 11 Tools | Rearrange Global change statements | pdf 442 | printed page 19 | COVERED → UTIL-001 | reorder is implemented in global_change_definition.py:272; the row's Required proof does not name statement order — recorded as a proof gap |
| 11 Tools | Auto-Reorganization | pdf 449 | printed page 26 | NEW ROW → TOOLS-002 | desktop-shell.ts:593 states the refusal |
| 11 Tools | Reorganizing window data automatically | pdf 449 | printed page 26 | NEW ROW → TOOLS-002 | same clause family |
| 11 Tools | Enable or disable auto-reorganization | pdf 450 | printed page 27 | NEW ROW → TOOLS-002 | same clause family |
| 11 Tools | Performing top-down estimations using prior experience (P6 Professional Only) | pdf 451 | printed page 28 | NEW ROW → TOOLS-006 | no code trace at all |
| 11 Tools | Project Checker | pdf 452 | printed page 29 | NEW ROW → TOOLS-001 | twice in the bookmark tree (section + topic) |
| 11 Tools | Project Checker | pdf 452 | printed page 29 | NEW ROW → TOOLS-001 | twice in the bookmark tree (section + topic) |
| 11 Tools | Running the Project Checker | pdf 453 | printed page 30 | NEW ROW → TOOLS-001 | same clause family |
| 11 Tools | Viewing the project checker report | pdf 454 | printed page 31 | NEW ROW → TOOLS-001 | same clause family |
| 6 Managing Projects | Establish budgets | pdf 263 | printed page 1 | COVERED → COST-003 | same row |
| 6 Managing Projects | Establishing budgets | pdf 263 | printed page 1 | COVERED → COST-003 | Budget, spending and funding sources |
| 6 Managing Projects | Tracking and analyzing budgets | pdf 263 | printed page 1 | COVERED → COST-003 | same row; variance proof is also BASE-002 |
| 6 Managing Projects | Compare budgets and variances | pdf 265 | printed page 3 | COVERED → COST-003 | with BASE-002 for the baseline/variance half |
| 6 Managing Projects | Progress Spotlight | pdf 275 | printed page 13 | COVERED → PRO-001 | the spotlight window is the subject of #2348 (not yet merged) |
| 6 Managing Projects | Suspend or resume an activity's progress | pdf 278 | printed page 16 | NEW ROW → PRO-004 | ActivityStatus has three values, no Suspended (scheduling/activity.py:15) |
| 6 Managing Projects | Scheduling "nondriving" resource assignments | pdf 288 | printed page 26 | NEW ROW → SCH-007 | forward_pass.py excludes LOE/WBS Summary from the driving network |
| 6 Managing Projects | Use the issue navigator | pdf 305 | printed page 43 | NEW ROW → ISSUE-002 | no navigator surface exists |
| 6 Managing Projects | Disable or enable a threshold | pdf 309 | printed page 47 | NEW ROW → THR-002 | THR-001 covers definitions, monitoring and issue linkage |
| 6 Managing Projects | Responding to a risk (P6 Professional Only) | pdf 315 | printed page 53 | COVERED → RISK-001 | response strategy/owner is inside its recorded proof |
| 6 Managing Projects | Identify a work product or document as a deliverable | pdf 318 | printed page 56 | NEW ROW → DOC-002 | only demo copy mentions a deliverable |
| 12 Administration | About Consent Notices | pdf 455 | printed page 1 | NOT_APPLICABLE → LEGAL-001 | informational privacy text |
| 12 Administration | Managing Personal Information in P6 Professional | pdf 455 | printed page 1 | NOT_APPLICABLE → LEGAL-001 | informational privacy text |
| 12 Administration | Your Responsibilities | pdf 456 | printed page 2 | NOT_APPLICABLE → LEGAL-001 | informational privacy text |
| 12 Administration | Administrative preferences (P6 Professional Only) | pdf 457 | printed page 3 | NEW ROW → ADM-004 | administration line owns the implementation |
| 12 Administration | Define Clickable Websites | pdf 458 | printed page 4 | NEW ROW → ADM-005 | no dictionary exists |
| 12 Administration | Setting the Industry Type | pdf 463 | printed page 9 | NEW ROW → ADM-006 | INDUSTRY_TYPES exists (administration_persistence.py:123) |
| 12 Administration | Administrative categories (P6 Professional Only) | pdf 465 | printed page 11 | COVERED → ADM-002 | System preferences and categories/dictionaries |
| 5 Developing Projects | Associate a primary resource with an activity | pdf 219 | printed page 25 | NEW ROW → RES-006 | field registry + details cell exist |
| 5 Developing Projects | Future period bucket planning | pdf 225 | printed page 31 | NEW ROW → RES-007 | privilege name only |
| 5 Developing Projects | How do user preference settings affect manual future period planning? | pdf 248 | printed page 54 | NEW ROW → RES-007 | same clause family |
| 5 Developing Projects | Here are some other considerations - Export projects to a Microsoft Project file | pdf 249 | printed page 55 | COVERED → UTIL-002 | Search, import/export and data exchange; the Microsoft Project target is not named in its proof — recorded as a proof gap |
| 2 Getting Started | About Consent Notices | pdf 30 | printed page 1 | NOT_APPLICABLE → LEGAL-001 | the same consent clause repeated in Getting Started |
| 2 Getting Started | Symbols | pdf 30 | printed page 1 | INFORMATIONAL | legend of iconography; no product command to trace |
| 2 Getting Started | Tile windows horizontally or vertically | pdf 36 | printed page 7 | NEW ROW → WS-011 | no tiling command |
| 2 Getting Started | Change my password | pdf 112 | printed page 83 | NEW ROW → AUTH-001 | production_web.py:638 implements the route |
| 10 Publishing Project Web sites | Project Web Site Publisher | pdf 419 | printed page 1 | NEW ROW → PUB-001 | menu entry routes to an announcement dialog (workspace-desktop-shell.ts:1412) |
| 10 Publishing Project Web sites | Delete a Project Website scheme | pdf 423 | printed page 5 | NEW ROW → PUB-001 | same clause family |
| 13 Reference | Exchanging data with Oracle Primavera Cloud using Primavera Gateway (P6 EPPM Only) | pdf 510 | printed page 7 | NOT_APPLICABLE → EPPM-001 | same cluster |
| 13 Reference | Working With Oracle Primavera Cloud (P6 EPPM Only) | pdf 510 | printed page 7 | NOT_APPLICABLE → EPPM-001 | Enterprise/EPPM connector, announced and unimplemented by the owner's scope rule |
| 13 Reference | Primavera Cache Service (P6 EPPM Only) | pdf 511 | printed page 8 | NOT_APPLICABLE → EPPM-001 | same cluster |
| 13 Reference | Primavera.CacheService.exe | pdf 511 | printed page 8 | NOT_APPLICABLE → EPPM-001 | same cluster |
| 13 Reference | Logging on and creating a local cache for Cloud | pdf 512 | printed page 9 | NOT_APPLICABLE → EPPM-001 | same cluster |
| 13 Reference | Synchronizing the Local Cache and Cloud Connect Database | pdf 512 | printed page 9 | NOT_APPLICABLE → EPPM-001 | same cluster |
| 13 Reference | Working offline | pdf 513 | printed page 10 | NOT_APPLICABLE → EPPM-001 | client_sync/ exists for the CUBI client, not for Cloud caching |
| 13 Reference | Link a project with a Primavera Unifier Project (P6 EPPM Only) | pdf 515 | printed page 12 | NOT_APPLICABLE → EPPM-002 | same cluster |
| 13 Reference | Linking Primavera Unifier data (P6 EPPM only) | pdf 515 | printed page 12 | NOT_APPLICABLE → EPPM-002 | Enterprise/EPPM integration cluster |
| 13 Reference | Operations that are Not Cached for Cloud | pdf 515 | printed page 12 | NOT_APPLICABLE → EPPM-001 | same cluster |
| 13 Reference | Exchanging data with Primavera Unifier using Schedule Sheet Integration | pdf 517 | printed page 14 | NOT_APPLICABLE → EPPM-002 | same cluster |
| 13 Reference | Exchanging data with Primavera Unifier using Activity Sheet Integration | pdf 518 | printed page 15 | NOT_APPLICABLE → EPPM-002 | same cluster |
| 13 Reference | Exchanging data with Primavera Unifier using Summary Sheet Integration | pdf 518 | printed page 15 | NOT_APPLICABLE → EPPM-002 | same cluster |
| 13 Reference | Cookies Policy P6 Professional | pdf 520 | printed page 17 | NOT_APPLICABLE → LEGAL-001 | legal text, not a product command |
| 1 Welcome | Introducing P6 Professional | pdf 27 | printed page 1 | INFORMATIONAL | product overview page |
| 1 Welcome | P6 Professional Cloud Connect | pdf 28 | printed page 2 | NOT_APPLICABLE → EPPM-001 | Cloud connect belongs to the Enterprise/EPPM cluster |
| 3 Structuring Projects | Determine a WBS element's status | pdf 129 | printed page 7 | COVERED → WBS-002 | WBSStatus is modelled (wbs_master_repository.py:30) with an INVALID_WBS_STATUS guard at :89 |
| 7 Customizing Activity Layouts | Customize activity column titles | pdf 330 | printed page 7 | COVERED → ACT-001 | the Columns dialog's edit-title/width/alignment proof covers it |
| 8 Tracking Projects | Resource Explorer window | pdf 383 | printed page 12 | NEW ROW → TRK-003 | no such surface |
| 9 Grouping, Filtering, and Summarizing Data | Remove activity groupings | pdf 407 | printed page 5 | COVERED → ACT-002 | grouping plan with band collapse; removal is the inverse of the same saved plan — recorded as a proof gap |

## Rows opened by this pass

Twenty-four rows were added to §2, all with an initial status, a Help citation carrying both the PDF page and
the chapter-relative printed page, and the source pointer that decided the status:

| Status | Count | Rows |
| --- | --- | --- |
| MISSING | 11 | TOOLS-001, TOOLS-003, TOOLS-006, TOOLS-007, PRO-004, ISSUE-002, DOC-002, RES-007, TRK-003, WS-011, ADM-005 |
| SHELL_ONLY | 2 | TOOLS-002 (the menu answers with its own unavailability sentence), PUB-001 (Tools > Project Web Site opens an announcement dialog) |
| NOT_AUDITED | 8 | TOOLS-004, TOOLS-005, THR-002, RES-006, SCH-007, AUTH-001, ADM-004, ADM-006 |
| NOT_APPLICABLE | 3 | EPPM-001, EPPM-002, LEGAL-001 — the owner's standing rule keeps Enterprise/EPPM capability announced and unimplemented; the rows exist so the Help clauses carry a final status instead of being invisible |

Three findings in that list are worth stating plainly because they change what "wired" means elsewhere in the
matrix:

- **PRO-004 is a vocabulary hole, not a missing button.** `src/construction_pm/scheduling/activity.py:15`
  declares Not Started, In Progress and Completed and nothing else, while
  `apps/web/src/workspace-activity-details.ts:859` already renders a `suspend_date` cell. The product shows a
  field whose producing operation does not exist, so every schedule answer involving a suspended activity is
  currently unrepresentable.
- **PUB-001 was already decided by the product, in a comment.** `workspace-desktop-shell.ts:616` and `:1403`
  say layout snapshots to an EPPM project web site are not exposed by this deployment, and the menu entry
  opens an announcement instead. That is a documented divergence with a code pointer; recording it as
  SHELL_ONLY keeps it visible rather than letting an absent row imply it was never in Help.
- **ADM-005 has neither a dictionary nor a consumer.** `git grep -i clickable` returns one unrelated comment.
  Since Clickable Websites is what turns stored document URLs into the Help-described links, this is a real
  gap behind DOC-001, which the matrix currently reports as WIRED_WRITE.

## Proof gaps inside rows that already exist (no status changed here)

| Row | Clause Help states that the row's Required proof does not name | Where it was checked |
| --- | --- | --- |
| UTIL-001 | "Rearrange Global change statements" — run order of statements (Help Ch.11, printed page 19 of 31, PDF 442) | `src/construction_pm/global_change_definition.py:272` implements the reorder; the row's proof speaks of condition logic, preview count and before/after |
| UTIL-002 | Export to a Microsoft Project file (Help Ch.5, printed page 55 of 68, PDF 249) | the row names "Search, import/export and data exchange" without the MS Project target |
| ACT-002 | "Remove activity groupings" (Help Ch.9, printed page 5 of 16, PDF 407) | the row's proof covers building and saving the grouping plan, not clearing it |

These belong to their owning lines under the same independent-PR rule as REF-001..REF-003: line 3 records the
clause and the pointer, and the status moves only on that line's witness.

## What this pass does not claim

No row was moved to VERIFIED, and none was moved at all: every row in §2 that already existed keeps the status
its owning line gave it. The 24 new rows are **source-inspected only** — no Preview browser session was opened
and no runtime was executed for this pass, which is the same limitation §1 attaches to MISSING/SHELL_ONLY
readings until a witness exists. The matcher's 614 "traced" sections are not evidence of correctness; they are
the complement of the residual list, and the residual list is what was examined.

The depth-3 and depth-4 bookmarks (292 sections below the level this pass counted) remain untraced. That is a
deliberate scope line for this pass, not an oversight: those levels are per-field and per-option detail, and the
matrix is written at window/command granularity. Where a depth-3 clause contradicts a row (as the Reflection
page did), it will be found by the per-window audits rather than by this sweep.

## Identifier correction, same day

The sweep above checked the residual sections against the matrix text but did not check the *identifiers* it
was minting against the identifiers already in the file, and one collision slipped through with PR #2360: the
suspend/resume row was opened as PRO-003, which this matrix has used for earned value and cost analysis since
2026-11-12. It is renumbered **PRO-004** in the follow-up docs PR, together with the four mentions in this
document and the §2.1 entry that lists the opened rows. A duplicate sweep over the whole file after the
correction gives 104 row identifiers, 104 distinct (80 before this pass, 24 added), so no other new row shares
an identifier with a pre-existing one. The earned-value row and the 2026-11-12 history entry that names it are
not touched — the collision was introduced here, so the correction is scoped to the lines introduced here.

## Next

1. Queue the new rows the way the charter's queue works: TOOLS-001 (Project Checker), TOOLS-002
   (Auto-Reorganization), PRO-004 (suspend/resume, which needs a status vocabulary change in the scheduling
   core), RES-007 (future-period buckets) and TRK-003 (Resource Explorer) are server-measurable and buildable
   without an owner login; WS-009, WS-010, CUBI-001 and CUBI-002 still need live Preview runs, and TRK-002
   stays with the line that owns the tracking registers.
2. Re-count on the next matrix change with the same script inputs, so the 80-row figures above stay comparable.
3. Keep the row count and the corpus figures in the §2.1 entry of the matrix itself, which is where a reader
   looks for them.
