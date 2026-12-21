# Unit 11 (COST-001) - Help's expense cost identities, vendor and auto-computed actuals

Date: 2026-12-21. Line 3 (Help v26 audit and coverage matrix). Branch `feat/line3-cost001-expense-cost`,
based on `faad0fe6a` (the landed unit 10), with `origin/main f7801c985` folded in as `0272ece1b`
because ADM-004h's industry captions landed on the same Expenses header line this unit extends,
then `origin/main 45020586c` folded in as `f3cd359f1`, then `origin/main 29c2cdeb5` folded in as
`5d530af6f`. Every gate number below was measured on `0272ece1b`; the Second fold and Third fold
paragraphs say which legs carry from that head by blob identity and which were re-run on each fold.
`561507f85` is the repair CI's `postgres` leg forced, and it is why the python figures after it are
re-measured. Every commit after `5d530af6f` is documentation: `git diff --name-only 5d530af6f
origin/feat/line3-cost001-expense-cost` lists this register and the matrix row and nothing else, so
whatever head CI certifies, the code it certified is byte-identical to the gated fold head.
This unit ships what the COST-001 clause kept as absent:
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

Every number below was read out of a log this unit wrote, with the time it was measured. All
times are UTC on 2026-12-21.

**Broad python gate** - `D:/Temp/line3-cost001/run_gate_py.sh`, log
`D:/Temp/line3-cost001/gate-py.log`, on the merged head from 14:20:34 to 14:55:08
(`GATE_PY rc=0 parts=4 total=99`). The scope is derived, not hand-picked: `grep -ln "p6_expense\|cost_expense_store\|cost_persistence\|earned_value\|p6_field_registry\|expense" tests/*.py`
selects 99 files here and selected 98 before the fold - the extra file is
`tests/test_industry_terminology_v26.py`, which ADM-004h brought onto main and which names the
expense surfaces. Four chunks of 30/30/30/9 are an exact partition: the per-chunk file counts sum
to the declared total of 99, every file runs once, no chunk overlaps another.

| Chunk | Files | Result | Wall |
|---|---|---|---|
| 1 (1-30) | 30 | 770 passed | 1134.36s |
| 2 (31-60) | 30 | 291 passed, 1 skipped | 89.91s |
| 3 (61-90) | 30 | 567 passed, 4 skipped | 736.91s |
| 4 (91-99) | 9 | 159 passed, 2 skipped | 91.21s |

Aggregate: **1787 passed, 7 skipped, 0 failed**. The 7 skips have one named cause, read off the
sources rather than counted: the module-scoped `postgres_dsn` fixture skips with
`P6_TEST_POSTGRES_DSN is not configured` - one test in `tests/test_p6_earned_value_period_series_postgres.py`,
four in `tests/test_p6_postgres_persistence.py`, two in `tests/test_threshold_postgres_store.py`.
Per-chunk counts are not comparable with the pre-fold run below, because the ninth file landing in
the last chunk moved every alphabetical boundary; the aggregate and the partition are what carry.

The same gate ran on the pre-fold head `5e7b931aa` from 12:57:27 to 13:36:07
(`D:/Temp/line3-cost001/gate-py-prefold.log`, 98 files in 30/30/30/8, aggregate 1736 passed /
7 skipped / 0 failed after the re-run described here).

One leg was red on the first pass and that red is recorded rather than hidden: chunk 2 at
13:19:26 reported `1 failed, 300 passed, 1 skipped` on
`tests/test_p6_activity_read_model.py::test_activity_read_model_maps_authoritative_sources_without_calculation`
with `AttributeError: 'types.SimpleNamespace' object has no attribute 'costs'`. The read model
publishes `at_completion_cost` from `P6Expense.costs` (`p6_expense_repository.py:53-62`), which
is a derived property on the real row type; the test's hand-built namespace predated the
columns and could not carry it. Only this one test feeds non-empty expense rows to the activity
read model (`tests/test_p6_activity_read_model.py:12` is the only non-empty `list_expenses` fake
there; the sibling `tests/test_p6_activity_read_model_api.py:19` and `:37` return `()`),
so the fix was to make the fake a real `P6Expense` - it cannot drift from the contract again -
and to assert the three published keys, including Help's rule that an unknown half leaves
at-completion unknown (`e-1` actual is absent, so `at_completion_cost is None`; `e-2` sums to
`"20.50"`). Chunk 2 was re-run alone with the same scope derivation and the same chunk index
(`run_gate_py_chunk2.sh`, log `gate-py-chunk2-retry.log`, 13:30:01-13:32:46): 301 passed,
1 skipped. Chunks 1, 3 and 4 were green on their first pass and were not re-run. On the merged head
that repair holds: chunk 2 passed on its first pass (291 passed, 1 skipped in 89.91s), so the
1787 / 7 / 0 figure above is one uninterrupted run over the head the PR carries, not a composite.

**Targeted python** - `tests/test_p6_expense_cost_rules.py` plus the extended
`tests/test_cost_api.py`: **24 passed in 17.41s** (20 + 4) before the repair, **25 passed in
11.69s** on `561507f85` after it. The transitive set that imports `p6_expense_cost`,
`cost_persistence`, `p6_expense_repository` or `p6_earned_value_read_model` - listed by
`git grep -l` over both test trees, 22 files - is **180 passed, 1 skipped in 54.14s** on that
repair head, the one skip being the DSN skip named above. Same set with
`tests/test_admin_consent_notices_v26.py` added, because the third fold moved it, run on the merged
tree: **216 passed in 119.77s**.

**Citation instrument** - `D:/Temp/line3-cost001/verify_register.py`, run on the merged head at
14:55:10-14:55:12, re-reads this register's
11 Help quotes, 4 printed-page footers and 10 code cites from the corpus (`latin-1`) and from
the source files: `HELP quotes=11 footers=4 code=10`, `REGISTER verbatim_gaps=0`,
`VERDICT bad=0`. The instrument carries three planted negatives and reports all three:
`CONTROLS planted_quote=1/1 planted_footer=1 planted_code=1/1`.

**Client** - `D:/Temp/line3-cost001/run_client_legs.sh`, log `gate-client.log`, run on the merged
head `0272ece1b` from 13:59:32 to 14:16:46. Nine legs, every one `exit=0`
(`SUMMARY TSC=0 TSC_TEST=0 TARGETED=0 ALL_CLIENT=0 PREVIEW=0 HARNESS=0 WITNESS=0 RAM=0 NAV=0`).
The two typecheck legs report no tallies - `npx tsc --noEmit` and
`npx tsc -p tsconfig.test.json` are verdicts, not runners; the seven runner legs total
**3110 passed, 0 failed, 0 skipped**: `TARGETED` 51 (this unit's two files),
`ALL_CLIENT` 2995 (all 225 `src/*.test.ts` files), `PREVIEW` 16,
`HARNESS` 13, `WITNESS` 18, `RAM` 3, `NAV` 14. The `tsconfig.test.json` leg is the one that
matters for this unit's own test edit: `tsx --test` never typechecks, and the payload
assertion in `apps/web/src/workspace-expenses.test.ts` only compiled after the `unknown`
reads were replaced.

**Second fold** - `origin/main` moved again, to `45020586c` (REL-001's e2e scenario supplement,
#2670), while this unit's gates ran, so it is folded in as `f3cd359f1`. What that fold moved is
measured rather than assumed: `D:/Temp/line3-cost001/prove_fold2_carry.py` compares two
`git ls-tree -r` dumps (`810a25a1b` against `f3cd359f1`) as path -> blob-OID dicts and reports
`paths_moved=1 paths_removed=0`; the one moved path is `apps/web/e2e/relationships-v26.mjs`.
No `.py` file and no file under `apps/web/src/` changed, so the python gate, both `tsc` legs,
`TARGETED`, `ALL_CLIENT`, `PREVIEW` and `WITNESS` carry by blob identity, and only the three
legs that read `apps/web/e2e/` were re-run on the new head:
`D:/Temp/line3-cost001/run_fold2_legs.sh`, log `gate-client-fold2.log`, 15:03:04-15:06:17 -
HARNESS 13 passed, RAM 3 passed, NAV 14 passed, each leg `fail 0` and `exit=0`
(`SUMMARY2 HARNESS=1 RAM=1 NAV=1`). So the client figures above hold unchanged on `f3cd359f1`,
and no python number in this register needed re-measurement for it.

**CI caught what this unit's own oracle encoded** - the PR head `2bd7ce592` went red on four legs
with one cause. The `postgres` leg (run 50831229525, job 156878685047) and `test (3.11)`,
`test (3.12)`, `test (3.13)` (run 50831229610, jobs 156878685715/6375/350) all failed
`tests/integration/test_cubi_database_operationalization_postgres_live.py::test_expenses_are_operational_and_roll_into_the_baseline`
at `:4821`, the `stored_rows` assertion; 3.11 reported `1 failed, 11831 passed, 25 skipped,
17 subtests passed in 955.55s`, so nothing else in the twenty files moved. The row at `:4823`
asserts `(expense_w, None, root_wbs, "100", None, None, "USD", revision)`: an expense POSTed with a
planned figure and no actual must store `remaining_cost` as NULL. `resolved_remaining_cost` returned
`planned_cost - Decimal("0")` there, so the write boundary at `cost_api.py:288` and `:310` persisted
a number the user never entered.

Why the local gate could not see it, stated plainly: this line's python gate greps `tests/*.py`, so
`tests/integration/` is outside its scope, and every Postgres-backed test skips here without
`P6_TEST_POSTGRES_DSN` - CI is the only place that leg runs, under
`CONSTRUCTION_PM_POSTGRES_DSN`. Worse, the unit-level oracle asserted the wrong value:
`tests/test_p6_expense_cost_rules.py` required `resolved_remaining_cost(planned=1000, actual=None,
remaining=None) == Decimal("1000.00")`, which is the defect written as a requirement. That is also
why the mutant suite stayed green over it: M2 mutates `resolved_at_completion_cost`, not
`resolved_remaining_cost`, so no mutant probed a rule the test itself defined wrongly. A mutant
cannot kill a rule its oracle endorses.

`561507f85` repairs three things. `resolved_remaining_cost` (`p6_expense_cost.py:78-102`) now needs
both operands and returns `None` otherwise, which is the stance `resolved_at_completion_cost`
already took and the one Help supports - "Remaining Cost = Budgeted or Planned Cost - Actual Cost"
with the blank left blank, not read as zero. That test premise flips to `is None`. And
`tests/test_cost_api.py` gains `test_blank_actual_is_not_read_as_zero_at_the_write_boundary`, the
runtime witness this unit lacked: through `CostAPI.create_expense` on sqlite, an expense with
`actual_amount=None` keeps `remaining_amount` and `at_completion_amount` NULL, the read-back through
`list_expenses` shows the stored row as NULL rather than a computed figure, and a known actual still
fills the difference (`750.00` remaining, `1000.00` at completion). Control:
`D:/Temp/line3-cost001/mutate_remaining_control.py` splices the old arithmetic back into the real
source file and reports `MUTANT rc=1 2 failed, 19 passed` - exactly the two witnesses, so both can
fail - then restores the file, verified by re-hashing (`RESTORED True sha=6aa6a8551`, the same
prefix measured before the run). No client change was needed: the surfaces render
`remainingCost ?? "-"` (`apps/web/src/workspace-expenses.ts:604`,
`apps/web/src/workspace-cost.ts:888`), so a blank actual now shows the placeholder instead of a
fabricated remaining figure.

**Third fold** - CI's python legs were still running when `origin/main` moved to `29c2cdeb5`
(ADM-004i's consent Email and Print buttons, #2671), which made this PR `CONFLICTING` with
`mergeStateStatus=DIRTY`; folding it in as `5d530af6f` clears that. Eleven paths moved between
`45020586c` and `29c2cdeb5`, and two of them are paths this PR also touches.
`src/construction_pm/http/project_lifecycle_routes.py` auto-merged: this unit's `vendor` and
`auto_compute_actuals` payload keys sit in the two expense-route builders, ADM-004i's consent
commands elsewhere in the same file. The matrix conflicted once, in section 2.1, because both lines
appended a dated row to the head of a newest-first table - the resolution keeps this unit's COST-001
row and ADM-004i's row. `D:/Temp/line3-cost001/resolve_matrix_fold3.py` proves that against the merge
base rather than by eye: measured there ours added 2 lines and theirs added 2, and all four are
present in the merged file exactly once with no marker left.

A merged tree is a tree neither side ever tested, so the fold head was gated rather than carried.
`D:/Temp/line3-cost001/gate_fold3.sh`, log `gate-fold3.log`, run 01:32:40-01:39:12 on `5d530af6f`:
`apps/web` `tsc --noEmit` rc=0 (01:32:40-01:34:15), `tsc -p tsconfig.test.json` rc=0
(01:35:10-01:36:37), the client leg that reads the file the fold moved
(`src/workspace-administration.test.ts`, `src/workspace-expenses.test.ts`, `src/workspace-cost.ts`)
**207 passed, 0 failed** (01:36:37-01:36:58), then HARNESS 13, RAM 3 and NAV 14 passed, each
`exit=0` (01:36:58-01:39:12). Python on the merged tree, the 21-file expense/cost/EVM set with
`tests/test_admin_consent_notices_v26.py` added because the fold moved it: **216 passed in 119.77s**.
The derived ledger, which ADM-004i regenerates and which this line owns, was checked on the merged
tree: `coverage ledger matches its inputs: 974 Help topics`. The row-shape census on the merged
matrix reports 8 tables and one violation - line 185, the pre-existing unclosed ADM-004d cell, which
is the hygiene unit's row and is not something this fold introduced.

**Mutation** - `D:/Temp/line3-cost001/run_mutants.py`, log `gate-mutants.log`: **6/6 killed, all
six product files restored** (`VERDICT mutants_killed=6/6 restored_all=True`), run 14:16:49-14:20:22
on the merged head. Each mutant rewrites one rule this unit ships and the suite must go red on it:
M1 stored remaining is ignored, M2 an unknown half reads as zero, M3 half-even instead of half-up,
M4 the flag is not consulted in earned value, M5 the vendor pair never reaches the row, M6
at-completion cost becomes an editable column. The same six definitions ran on the pre-fold head at
13:37:21-13:40:48 (`gate-mutants-prefold.log`) with the same verdict, so the fold changed no
behaviour these mutants probe. The script rewrites product files between runs, which is why this
stage and the python gate run strictly sequentially and never overlap.

**Live browser** - no walk was taken, and none is claimed. `VERIFIED` on this window is the stamp
that requires a browser witness; this unit deliberately leaves COST-001 at `WIRED_WRITE`, so the
client evidence is the 225-file `src/*.test.ts` suite and `preview-server.test.mjs`, which render
the Expenses register and the activity-details editor against the shipped read models. Naming the
missing witness here is the point: the row's status must not read as stronger than what was run.
