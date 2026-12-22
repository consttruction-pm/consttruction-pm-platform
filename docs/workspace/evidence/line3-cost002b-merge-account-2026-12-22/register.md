# Line 3 - COST-002b: Help's Del./Merge replacement account and the in-use counts (units 15 and 15b)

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
  `project_budget_line.line_json` and `project_expense.expense_json`, and reports `moved["legacy_expenses"]`
  separately. It does **not** rewrite `project_cost_account.parent_account_id` - an account with children is
  refused rather than re-parented, which is what the dialog's `child_accounts` line is for (corrected in 15b;
  this bullet originally claimed the parent pointer moved, and the only `project_cost_account` statement in the
  primitive is the child-count query).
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
  recorded as such rather than presented as parity. 15b made that refusal cover **both** dialog buttons and
  both writes, and separated it from the register's own Default marker, which merges instead.

## Unit 15b — what the browser witness caught

Run `50960696054` (`line5-browser-witness.yml`) on head `4dd013769` came back
`verdict=RED status=failed scenarios=13 pass=12 fail=1` on `ASSERTION_FAILED: default merge status 200`.
The failing thing was the model, not the product's guard rail: Help's cost-account create/edit steps
(`:13935-13964` - ID, name, description, the hierarchy arrows) contain **no** per-account Default field, so
`project_cost_account.is_default` is CUBI's own "this register has one default" marker, while Help's only
default is the project record's Defaults-tab field (`:14018-14032`, meaning at `:39969-39970`, removal at
`:35749`). `:30165-30166` lumps the two into one dialog. Scenario 13 had asserted the pointer refusal on an
account that only carried the marker.

Reading the tree that way showed two real defects, neither of which any unit-15 test could see:

1. **Merging the row that holds the marker deleted the project's default in that register.** Nothing carried
   it to the replacement, so the survivor list came back with no `is_default` row at all.
2. **A plain `DELETE` of the account the project record points at succeeded.** 15 refused only the merge, and
   unit 16 turns that pointer into a write path for new expenses, so a dangling pointer would have started
   naming an account no register has.

Shipped on top of 15:

- `cost_persistence.cost_account_take_default` moves the marker inside the repoint transaction, following the
  register's own `set_default_account` convention: the survivor's row takes its own revision bump and an
  audited `default_changed`, and `cost_account_repoint` reports `moved["default_marker"]`. Both
  `SQLiteCostStore.delete_account` and `P6ExpenseCostStore.delete_account` write that audit, so the MCP
  connector's register behaves like the authoritative one.
- `CostApplicationService.account_usage` reads the row and answers `is_register_default` beside
  `is_project_default`; the client shows a marker note for the first and refuses both buttons for the second.
- `CostApplicationService.delete_account` refuses the project pointer with `COST_ACCOUNT_IS_PROJECT_DEFAULT`
  the way `merge_account` does, plumbed through `CostAPI.delete_account` and the route's
  `_cost_default_account()`. The client opens the same dialog on either code.
- `apps/web/e2e/expenses-v26.mjs` scenario 13 rewritten as three acts: the marker riding a merge (notice names
  the survivor), the pointer refused with both buttons disabled and both routes answering 409, and Help's
  Clear unblocking the dialog while the stored expense keeps its account (`:14019-14020`, `:14030-14032`).
  It logs in as Project administrator because `update_project` needs PROJECT_ADMIN
  (`application/authorization.py:528-575`).
- **Delete Account(s) without a replacement on an assigned account** stays refused. P6 drops the
  assignments; CUBI keeps them attributable, which is why the dialog's counts are never a lie.
- **Revisions on moved rows are untouched.** `activity_master.record_revision` and a budget line's revision
  belong to their own registers' optimistic concurrency; bumping them from a cost merge would either
  desync a legitimate stale write or silently accept one.

### The second witness run — the pointer validates against a third surface

Run `50972117010` on `f07ea921f` came back `verdict=RED status=failed scenarios=13 pass=12 fail=1` again.
Act 1 passed: the marker rode the merge and the notice named the survivor. Act 2 could not set the pointer it
exists to refuse: `ASSERTION_FAILED: project default "E2E-CA-MXY7EQ1Y-CONC-COPY-AO9A" -> 400
{"code":"PROJECT_DEFAULT_COST_ACCOUNT_NOT_FOUND"}`.

The reason is a third cost-account surface. `update_project` validates `default_cost_account_id` through
`p6_cost_account_repository.cost_account_exists` (`application/project_lifecycle.py:1275-1289` →
`p6_cost_account_repository.py:144-158`), which reads `p6_cost_account` keyed by
`(tenant_id, project_id, project_revision, account_id)` - not the `project_cost_account` rows the Expenses
window writes. An account created only in the Expenses register cannot become the project default. Probed on a
fresh preview runtime, both halves: that PATCH returns 400 for a register-only id, and after
`POST /api/projects/preview-rps-01/p6/cost-accounts` mirrors the same id into the master the PATCH returns 200
with `usage` answering `is_project_default: true` beside `is_register_default: true`.

Decision, Help being silent: the validation stays. It belongs to the P6 master, and this unit's transaction
does not rewrite another register's guard. Scenario 13 now names the account in both registers before it
exercises the refusal, with the citations above in the comment so the reader can see what was worked around
rather than fixed. Rehearsed at the HTTP level first - mirror, pointer set, both writes 409
`COST_ACCOUNT_IS_PROJECT_DEFAULT`, the row at its own revision, Help's Clear storing `''`, the unblocked merge
moving `{'expenses': 1, 'default_marker': 1}`, the survivor left as the register's only default, phantom usage
404.

## Witnesses and numbers

| Layer | Result |
|---|---|
| python (new) | unit 15: `test_cost_expense_store.py` +5, `test_cost_sqlite_store.py` +2, `test_cost_http_routes.py` +2, `test_preview_cost_register.py` +1; unit 15b: +2 marker tests and the route/preview/served refusals extended on the existing cases = 12 new |
| python (suites) | 38 passed (the four files above, run together in this worktree, after 15b) |
| Mutants | 9 spliced (4 in 15, 5 in 15b), 9 restored byte-identically, `git status` clean afterwards |
| client | `apps/web/src/workspace-expenses.test.ts` 20 passed / 0 failed (4 new across both passes) |
| typecheck | `tsc --noEmit` - no error of its own on either changed file (worktree has no `node_modules`, so the `@types/node` module errors remain) |
| browser harness | `expenses-v26.mjs` +scenario 13 (rewritten in 15b, act 2 given the master mirror above), `node --check` clean, `node --test e2e/harness-selectors.test.mjs` 13 passed; two CI verdicts recorded below and a third on the fixed head |
| matrix | row COST-002 (line 93) status cell rewritten twice + section 2.1 rows 141 (15b) and 142 (15); `tests/test_matrix_row_shape.py` 7 passed |

Mutation controls (each clause has to be load-bearing):

| Mutant | Splice | Result |
|---|---|---|
| legacy-mirror repoint disabled | `if False and cost_table_exists(..., "project_expense")` | unit test rc=1 **and** served test rc=1 |
| usage activity count zeroed | `AND cost_account_id=? AND 0` in the `activity_master` count | `test_account_usage_counts_activity_and_budget_assignments_the_old_check_ignored` rc=1 |
| client dialog trigger removed | `COST_ACCOUNT_IN_USE` no longer opens the dialog | `workspace-expenses.test.ts` rc=1 |
| project-default guard removed | guard dropped from `merge_account` | route refusal test rc=1; the store-level guard test stayed green, because that guard lives in the application layer |
| (15b) marker carry disabled | `return 0` at the head of `cost_account_take_default` | 4 failed across the store, legacy-store, route **and** served tests |
| (15b) merge pointer guard removed | `if False` on `merge_account`'s guard | `test_cost_http_routes.py` 1 failed, 5 passed |
| (15b) delete pointer guard removed | `if False` on `delete_account`'s guard | `test_cost_http_routes.py` 1 failed, 5 passed |
| (15b) usage marker flag dropped | `usage["is_register_default"]` replaced by `pass` | route + served failed (2 failed, 36 passed) |
| (15b) client block removed | `const blocked = false` | `workspace-expenses.test.ts` rc=1 on "a project default opens the same dialog and offers neither button" |

The client's post-merge register read has its own neuter: with `await reloadExpenses(...)` replaced by
`render()`, the test fails with `the merge re-reads the expense register: 1`.

## Not claimed

No local browser run: `line5-browser-witness.yml` is `workflow_dispatch`-only and this worktree has ~1.9 GB
free RAM against the harness's ~2.5 GB gate, so every scenario-13 figure below is a CI verdict.

- `50960696054` on `4dd013769` - `verdict=RED status=failed scenarios=13 pass=12 fail=1`,
  `ASSERTION_FAILED: default merge status 200` (the conflated default case; answered by 15b above).
- `50972117010` on `f07ea921f` - `verdict=RED status=failed scenarios=13 pass=12 fail=1`,
  `ASSERTION_FAILED: project default "E2E-CA-MXY7EQ1Y-CONC-COPY-AO9A" -> 400
  PROJECT_DEFAULT_COST_ACCOUNT_NOT_FOUND` (answered by the master mirror above).
- `50979023396` on `d4fbd3229` - `verdict=GREEN status=passed scenarios=13 pass=13 fail=0`. Scenario 13's own record: `usage` answering `is_project_default: true` beside `is_register_default: true`, refusal `COST_ACCOUNT_IS_PROJECT_DEFAULT`, merged-account history `created,default_changed,merged`, one account left in the register, parent at revision 3. The witness was rehearsed at the HTTP level first (see the section above), which is why the third run is the first one that went green.

Still open for COST-002 after this unit: expense-to-budget-line links, cost periodization and derived
variance (unit 14's spending plan is the input side of those), Postgres mirror of cost facts, Help's
enterprise-level cost-account maintenance (`:13974` says *Enterprise, Cost Accounts*; CUBI's register is
project-scoped by design), and the three-surface reconciliation the second witness run exposed. Help describes
one list of cost accounts; CUBI stores it in `project_cost_account` (the Expenses register, which holds the
Default marker and the hierarchy), in `p6_cost_account` (the per-revision master the project pointer is
validated against), and as one field on the project record. The two lists do not know about each other: a
merged-away register row leaves its `p6_cost_account` twin behind - probed on a fresh runtime, the master still
listed the retired id while the register was down to one account - and the pointer accepts only ids the master
has. Unit 16 inherits the client half of that: a pointer id absent from the Expenses register must mean **no
prefill**, not a phantom suggestion in the new-expense Cost Account select. - closed by unit 16
(COST-002c, `../line3-cost002c-project-default-expense-2026-12-22/register.md`, PR #2700), which applies the
pointer at the insert only and leaves a register-unknown id unprefilled and unattributed. The activity half
of the same Help sentence is still open there.

## Pointers

- Code: `src/construction_pm/cost_persistence.py`, `cost_expense_store.py`, `cost_application.py`,
  `cost_api.py`, `http/project_lifecycle_routes.py`, `apps/web/src/workspace-expenses.ts`
- Read for the pointer's own register: `application/project_lifecycle.py:1275-1289`,
  `p6_cost_account_repository.py:144-158`
- Tests: `tests/test_cost_expense_store.py`, `tests/test_cost_sqlite_store.py`,
  `tests/test_cost_http_routes.py`, `tests/test_preview_cost_register.py`,
  `apps/web/src/workspace-expenses.test.ts`, `apps/web/e2e/expenses-v26.mjs`
- Matrix: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` line 93, lines 141-142
- PR: https://github.com/consttruction-pm/consttruction-pm-platform/pull/2689
