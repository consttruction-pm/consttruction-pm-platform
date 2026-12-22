# Line 3 - COST-002b: Help's Del./Merge replacement account and the in-use counts (unit 15)

Date: 2026-12-22. Line 3 (Help v26 audit and coverage matrix). Branch `feat/line3-cost002b-merge-account`,
code commit `faa84fae8` rebased on landed main `58bc5f3a6` (after unit 14 landed as `e37cc7992`), PR #2689.

## Help v26 basis

Engineering Guide `G57535-02`, "Adding Expenses and Entering Cost Information for Activities" and the
dialog dictionary, read from `docs/reference/help/engineering-v26/pages.txt` (`latin-1`, 43,090 lines).
Line numbers below are the file's own `\n` lines - the corpus also contains 815 form-feed characters, so a
reader that splits on `str.splitlines()` lands ~250 lines off by this point.

Delete a cost account - `:13973-13980`:

- `:13973` - "Delete a cost account", `:13974` - "1. Choose Enterprise, Cost Accounts."
- `:13975-13976` - "2. Select the cost account you want to delete, then click Del./Merge. If activities or
  projects are assigned to the cost account, the Cost Account in Use dialog box is displayed."
- `:13977-13978` - "To delete the cost account and specify a replacement cost account, choose Select
  Replacement Account, click OK, then select a replacement account."
- `:13979-13980` - "To delete the cost account without specifying a replacement cost account, choose Delete
  Account(s), then click OK."

Cost Account in Use dialog box - `:30164-30170`:

- `:30165-30166` - "Use the Cost Account in Use dialog box to specify how you want to delete a cost account
  that has current activity assignments **or is a project's default cost account**."
- `:30167-30168` - "Select Replacement Account: Choose to delete the selected cost account and reassign its
  activity or project assignments to a replacement cost account you specify."
- `:30169-30170` - "Delete Account(s): Choose to delete the selected cost account without reassigning its
  activity or project assignments."

Select Replacement Cost Account dialog box - `:36004-36013`:

- `:36005-36007` - "When you want to delete a cost account that **is the project default cost account** or has
  activity assignments, use the Select Replacement Cost Account dialog box to specify which cost account you
  want to substitute for the cost account you are deleting."
- `:36013` - "Select: Reassigns the deleted cost account's assignments to the selected cost account."

The pointer itself lives on the project record - `:14021-14026` (Project Details, Defaults tab, "In the
Defaults for New Activities section, click ... in the Cost Account field"), `:35749` ("Clear: Removes the
default cost account assignment from the project"), and `:39969-39970` ("Cost Account: The default cost
account for resource assignments to activities and project expenses in the project").

Copy and paste cost accounts - `:13982-13987` (the sibling action that already shipped, cited so the row's
"copy" claim stays reachable).

## What was missing before this unit

Two things, one of them a live defect rather than a gap.

1. Only the refusal existed. `COST_ACCOUNT_IN_USE` came back and the register showed an error string; the
   dialog Help describes - the counts, and the choice between reassigning and not - did not exist, and
   neither did the merge that the first button names.
2. The two mounted cost stores disagreed. `P6ExpenseCostStore` (authoritative register; mounted
   `production_runtime.py:1146`, `preview/runtime.py:784`) counted budget lines when deciding whether an
   account was in use; `SQLiteCostStore` (mounted `mcp_server_cli.py:197`) counted nothing at all, so the
   MCP connector's store deleted an account out from under rows that still named it.

## What shipped

- `cost_persistence` owns one set of primitives both stores call: `cost_table_exists`,
  `_repoint_json_document`, `cost_account_usage`, `cost_account_repoint`. A carrier table this database
  never mounted counts as `0` instead of raising `no such table`.
- `cost_account_usage` returns `activities`, `expenses`, `budget_lines`, `child_accounts` and reads **one**
  expense register (`p6_expense` when it exists, otherwise the `project_expense` JSON document). Counting
  both would show one expense as two assignments, because the boot migration copies legacy rows into
  `p6_expense` and leaves them (`cost_expense_store.py:23`, `preview/runtime.py:1991`).
- `cost_account_repoint` moves the pointer in `activity_master.cost_account_id`, `p6_expense.cost_account_id`,
  `project_budget_line.line_json`, `project_expense.expense_json` and the `project_cost_account` parent
  pointer, and reports `moved["legacy_expenses"]` separately.
- Routes: `GET /api/projects/{p}/cost/accounts/{id}/usage` (read permission - Help shows the dialog while the
  user still has to choose, so a Viewer must see the counts) and `POST .../accounts/{id}/merge`
  (write permission). Both resolve the project default so the dialog can name it.
- Client: `fetchCostAccountUsage`, `mergeCostAccount`, `renderCostAccountInUseDialog`, and a delete that
  opens the dialog when the server answers `COST_ACCOUNT_IN_USE`. The merge re-reads the expense register
  afterwards, because the moved pointers otherwise leave a dead account id in the expense column.

## The boot-abort hazard (why the repoint touches a table the count ignores)

`migrate_legacy_project_expenses` compares each legacy row's `_payload_signature` against its
`p6_expense` twin, and that signature includes `cost_account_id` (`cost_expense_store.py:983`); a
disagreement appends `LegacyExpenseConflict` (`:887-894`) and aborts the whole boot transaction. So a merge
that moved only the authoritative register was correct until the next restart and fatal after it. No test
in the repo could see this before the unit, because nothing merged while a mirror row existed.

- `tests/test_cost_expense_store.py::test_merge_moves_the_legacy_mirror_too_or_the_next_boot_migration_would_abort`
  witnesses the conflict on a deliberately diverged pair *before* the merge, then merges and reads
  `(copied, already_present) == (0, 1)`.
- `tests/test_preview_cost_register.py::test_preview_cost_merge_moves_the_assignment_and_keeps_the_next_boot_migrating`
  is the served version, and it opens a **third** runtime after the merge to show the next boot migrates.

## Decisions where Help is silent, or where the honest answer is another register's

- **Children.** `:13977-13978` says the replacement takes the assignments; it says nothing about the
  subtree. Merging an account that has children is refused (`COST_ACCOUNT_IN_USE`, with the dialog's
  child-count line and a note that a merge moves assignments, not a tree). Inventing a re-parent rule is
  not this store's call.
- **The project default.** Help shows the dialog for a project default (`:30165-30166`) and names the
  replacement flow for exactly that case (`:36005-36007`). CUBI still refuses with
  `COST_ACCOUNT_IS_PROJECT_DEFAULT` rather than rewriting it: `default_cost_account_id` is a field on the
  project record, guarded by that register's own expected revision
  (`application/project_lifecycle.py:941-947,1275-1289`), and this transaction does not write another
  register's row - nor clear the pointer in secret. The dialog answers the case with the Defaults-page note,
  which is where Help itself moves the pointer (`:14021-14026`, cleared at `:35749`): CUBI retires a project
  default in two steps instead of one. This is the unit's one deliberate deviation from `:30169-30170`,
  recorded as such rather than presented as parity.
- **Delete Account(s) without a replacement on an assigned account** stays refused. P6 drops the
  assignments; CUBI keeps them attributable, which is why the dialog's counts are never a lie.
- **Revisions on moved rows are untouched.** `activity_master.record_revision` and a budget line's revision
  belong to their own registers' optimistic concurrency; bumping them from a cost merge would either
  desync a legitimate stale write or silently accept one.

## Witnesses and numbers

| Layer | Result |
|---|---|
| python (new) | `test_cost_expense_store.py` +5, `test_cost_sqlite_store.py` +2, `test_cost_http_routes.py` +2, `test_preview_cost_register.py` +1 = 10 new |
| python (suites) | 36 passed (the four files above, run together in this worktree) |
| Mutants | 4 spliced, 4 restored byte-identically, `git status` clean afterwards |
| client | `apps/web/src/workspace-expenses.test.ts` 19 passed / 0 failed (3 new) |
| typecheck | `tsc --noEmit` - no error of its own on either changed file (worktree has no `node_modules`, so the `@types/node` module errors remain) |
| browser harness | `expenses-v26.mjs` +scenario 13, `node --check` clean, `node --test e2e/harness-selectors.test.mjs` 13 passed |
| matrix | row COST-002 (line 93) status cell rewritten + section 2.1 row (line 141); `tests/test_matrix_row_shape.py` 7 passed |

Mutation controls (each clause has to be load-bearing):

| Mutant | Splice | Result |
|---|---|---|
| legacy-mirror repoint disabled | `if False and cost_table_exists(..., "project_expense")` | unit test rc=1 **and** served test rc=1 |
| usage activity count zeroed | `AND cost_account_id=? AND 0` in the `activity_master` count | `test_account_usage_counts_activity_and_budget_assignments_the_old_check_ignored` rc=1 |
| client dialog trigger removed | `COST_ACCOUNT_IN_USE` no longer opens the dialog | `workspace-expenses.test.ts` rc=1 |
| project-default guard removed | guard dropped from `merge_account` | route refusal test rc=1; the store-level guard test stayed green, because that guard lives in the application layer |

The client's post-merge register read has its own neuter: with `await reloadExpenses(...)` replaced by
`render()`, the test fails with `the merge re-reads the expense register: 1`.

## Not claimed

The browser figure. Scenario 13 is written and statically clean, but `line5-browser-witness.yml` is
`workflow_dispatch`-only, so no scenario-13 verdict exists at the time of this commit; the dispatch runs on
this head and its `verdict=/scenarios=/pass=/fail=` line is recorded in PR #2689 and in the section 2.1 row.
Local browser runs remain impossible in this worktree (~1.9 GB free RAM against the harness's ~2.5 GB gate).

Still open for COST-002 after this unit: expense-to-budget-line links, cost periodization and derived
variance (unit 14's spending plan is the input side of those), Postgres mirror of cost facts, and Help's
enterprise-level cost-account maintenance (`:13974` says *Enterprise, Cost Accounts*; CUBI's register is
project-scoped by design).

## Pointers

- Code: `src/construction_pm/cost_persistence.py`, `cost_expense_store.py`, `cost_application.py`,
  `cost_api.py`, `http/project_lifecycle_routes.py`, `apps/web/src/workspace-expenses.ts`
- Tests: `tests/test_cost_expense_store.py`, `tests/test_cost_sqlite_store.py`,
  `tests/test_cost_http_routes.py`, `tests/test_preview_cost_register.py`,
  `apps/web/src/workspace-expenses.test.ts`, `apps/web/e2e/expenses-v26.mjs`
- Matrix: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` line 93, line 141
- PR: https://github.com/consttruction-pm/consttruction-pm-platform/pull/2689
