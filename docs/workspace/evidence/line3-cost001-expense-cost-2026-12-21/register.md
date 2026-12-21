# Unit 11 (COST-001) - Help's expense cost identities, vendor and auto-computed actuals

Date: 2026-12-21. Line 3 (Help v26 audit and coverage matrix). Branch `feat/line3-cost001-expense-cost`,
based on `faad0fe6a` (the landed unit 10). This unit ships what the COST-001 clause kept as absent:
Help's four Expenses-tab cost columns and the flag that makes one of them follow the activity.

## Help v26 basis

Two passages, both in the Engineering Guide (document `G57535-02`), and they agree.

Activity Details > Expenses tab, printed p. 23-24 of 79 (footer "Page 23 of 79" at
`docs/reference/help/engineering-v26/pages.txt:40217`, "Page 24 of 79" at `:40270`):

- `:40234-40236` - "Remaining Cost: Lists the remaining cost for each of the selected activity's expenses.
  (Remaining Cost = Budgeted or Planned Cost - Actual Cost) To change an expense's remaining cost, double-click it."
- `:40237-40239` - "At Completion Cost: Lists the at completion cost for each of the selected activity's expenses.
  (At Completion Cost = Remaining Cost + Actual Cost) To change an expense's at complete cost, double-click it."
- `:40240-40241` - "Vendor: Lists the business or organization to which each of the selected activity's expenses
  are payable. To change a vendor, double-click it."
- `:40242-40244` - "Auto Compute Actuals: Indicates if an expense's actual cost is automatically calculated
  according to the selected activity's completion percentage. To auto compute an expense, mark the appropriate checkbox."
- `:40206-40210` - the tab itself: "Expenses tab - Activity Details Use the Expenses tab to add, edit, and remove
  expense assignments for the selected activity. You can change the columns that display under the Expenses tab. To
  change the displayed columns, right-click the Expenses table, then choose Customize Expense Columns. Expense Item:
  Lists the selected activity's expenses. To change an expense, double-click it."

Project Details > Costs tab, the expense cost columns, printed p. 17-18 of 79 (footer "Page 17 of 79" at
`:39900`, "Page 18 of 79" at `:39951`). The extraction puts the next page's running header ("Dates tab - Project
Details", `:39902`) between `:39895` and `:39905`; the column list itself is continuous.

- `:39864-39868` - "Costs tab - Project Expense Details Use this tab to specify cost amounts for the selected
  expense item, including Budgeted or Planned units, price/unit, budgeted or planned cost, actual cost, and
  remaining cost. You can also indicate if you want P6 Professional to automatically calculate an expense item's
  actual cost according to activity completion percentage."
- `:39886-39890` - "Budgeted or Planned Cost: The budgeted or planned cost of the selected expense (budgeted or
  planned units * price/unit). You can type a new amount. Actual Cost: The actual cost of the selected expense. You
  can type a new amount. Remaining Cost: The remaining cost for the selected expense (budgeted or planned cost -
  actual cost)."
- `:39891-39895` - the lifecycle of that same amount: "Before actual expenses are incurred, remaining cost should be
  the same as budgeted or planned cost... After the expense is completed, the remaining cost should be zero. You can
  type a new amount."
- `:39905-39906` - "At Completion Cost: The total cost for the selected expense when the associated activity is
  completed. The at completion cost equals the actual cost plus the remaining cost."
- `:39907-39910` - "Expense % Complete: P6 Professional calculates the expense's percent complete based on the
  actual and remaining costs for the expense. Expense % Complete = Actual expense cost / (Actual expense cost +
  Remaining expense cost)"
- `:39911-39916` - "Auto Compute Actuals: To automatically compute actual and remaining units for the expense based
  on the budgeted or planned cost and the activity's schedule percent complete, mark this checkbox. If you mark the
  Auto Compute Actuals checkbox, P6 Professional automatically updates the actual/remaining units when project
  actuals are applied. This setting assumes that all work for the activity proceeds according to plan."

Every range above was re-read from the corpus with `latin-1` decoding (the file is not UTF-8) and matched
digit-for-digit; the printed page is the nearest following "Page N of M" footer, the rule this register keeps.

## What the sentences decide

1. Remaining Cost is a formula, not a stored-only fact - but the same bullet tells the user to double-click and
   change it, so a value the user supplied is the user's answer. `resolved_remaining_cost` fills a missing
   remaining from `planned - actual` and never recomputes a supplied one. With no planned figure it invents
   nothing (`None`).
2. At Completion Cost is derived, never stored: `remaining + actual`, and only when both halves are known. An
   unknown half stays unknown rather than being read as zero, so the register publishes `null` and the client
   prints the dash it already prints for an unknown amount.
3. Vendor is an ordinary stored text column with Help's own validation (blank is not a vendor).
4. Auto Compute Actuals changes the *earned-value* reading of an expense: Help computes the actual from the
   activity's completion percentage (`planned x percent / 100`, half-up to the two-decimal money quantum) and lets
   remaining follow equation 1. Only a marked row is re-derived, and only for an activity the selected baseline
   holds; the percentage used is the same `_effective_percent` the activity's own earned value reads, so an
   auto-computed expense can never disagree with its activity.

## Prior state and what moved

Before this unit both expense stores carried three amounts and no vendor, no flag, and no at-completion column;
the field registry had no entry for any of them; the client printed an em dash for all three; the earned-value
read model summed the stored pair.

| Site | Was | Now |
|---|---|---|
| `src/construction_pm/p6_expense_cost.py` | absent | the four Help rules, with the citations as module constants |
| `src/construction_pm/p6_expense_repository.py:133-152` | 14-column SQLite table | `vendor`, `auto_compute_actuals` columns, additive `ALTER` for a database written before them, and the same pair in the Postgres twin |
| `src/construction_pm/p6_expense_api.py` | stored amounts echoed | `with_costs_resolved()` before the save, and the three Help keys in the DTO |
| `src/construction_pm/cost_persistence.py`, `cost_expense_store.py` | register without the columns | fields, validation codes (`INVALID_EXPENSE_VENDOR`, `INVALID_EXPENSE_AUTO_COMPUTE_ACTUALS`), INSERT/UPDATE/SELECT and the additive `ALTER` |
| `src/construction_pm/cost_api.py:404-434` | 16 keys | `vendor`, `auto_compute_actuals`, `at_completion_amount` published |
| `src/construction_pm/http/project_lifecycle_routes.py` | payload dropped both fields | both read on create and update, blank vendor becoming `None` |
| `src/construction_pm/p6_activity_read_model.py` | three dashes | at-completion, vendor and the flag published per expense row |
| `src/construction_pm/p6_earned_value_read_model.py:316-333` | stored pair summed | a marked row is re-derived from the activity percentage before the sum |
| `src/construction_pm/p6_field_registry.py:174-176` | no expense cost columns | `expense.at_completion_cost` (derived, read-only), `expense.vendor`, `expense.auto_compute_actuals` |
| `shared/contracts/p6-expense-api.v1.schema.json` | 14 required members | vendor / auto_compute_actuals / at_completion_cost in the contract |
| `apps/web/src/workspace-expenses.ts` | 10 columns | record + input types, strict parse (`expenseFlag`), editor fields, and the three columns on the register table |
| `apps/web/src/workspace-activity-details.ts:1226-1256` | hardcoded dashes | the loaded record's values, a Vendor editor field, and a hint that states the derivation |

## Boundary this unit does not cross

- **Apply Actuals writes back.** `:39914-39916` says a marked expense's actual/remaining units update "when project
  actuals are applied". This unit changes the earned-value *reading*; the apply-actuals write path stays what it
  was, and the columns it would update stay uncovered. That belongs to PRO-002.
- **Expense % Complete** (`:39907-39910`) is a published column Help defines from the same two amounts. It is not
  in this unit's surfaces; it is named here as an uncovered boundary rather than silently absorbed.
- **Customize Expense Columns** (`:40208-40210`) - the right-click column customizer for this tab is a Tools-line
  surface; this unit ships the columns, not the customizer.
- Accrual distribution (front/linear/back-loaded spread of an expense over the activity) and periodization are
  still absent, exactly as the row's residual already says.

## Gates

