# Line 3 - COST-003: Help's monthly Spending Plan tab and the Budget Summary equations it feeds (unit 14)

Date: 2026-12-22. Line 3 (Help v26 audit and coverage matrix). Branch `feat/line3-cost003-spending-plan`,
folded over origin/main after PR #2678 landed main at `68928b603`, after the row-shape gate landed at
`1978fa6fe`, after PR #2680 landed the placement gate at `450f5ab21`, and after `27b643893`.

## Help v26 basis

Engineering Guide `G57535-02`, Budgeting. Two pages, read in the `latin-1` corpus
`docs/reference/help/engineering-v26/pages.txt` (43,090 lines), where the printed page is the nearest
following `Page N of M` footer.

Spending Plan tab - Project Details, printed p. 62 of 79 (footer `Page 62 of 79` at `:42241`):

- `:42222` - "Use this tab to view or record spending information for the project."
- `:42223-42224` - "Date: Shows spending information by month for the project. The date range spans three
  months before a project starts to four years after the project start date."
- `:42225` - "Spending Plan: Specifies how much will be spent on a per monthly basis."
- `:42226-42229` - "Spending Plan Tally: When an EPS node is selected, this field contains summarized
  spending information from the projects below it." and "Undistributed Current Variance: Equals the
  spending plan monthly value minus the spending plan tally monthly value."
- `:42230-42235` - "Benefit Plan: Shows a profit portion of the monthly amount; benefit values are usually
  entered at the end of a project." plus the Benefit Plan Tally and Benefit Variance definitions.

Budget Summary tab - Project Details, printed p. 13 of 79:

- `:39664-39665` - "All fields on this tab are calculated from values entered in the Budget Log and
  Spending Plan tab as follows" - the tab is derived, so the spending register is the input, not a report.
- `:39673` - "Current Variance: Current budget minus the total spending plan."
- `:39676-39678` - "Total Spending Plan: Sum of the monthly spending plan.", "Undistributed Current
  Variance: Total spending plan minus the total spending plan tally.", "Total Spending Plan Tally: Sum of
  the monthly spending tally."
- `:39681-39682` - "Total Benefit Plan: Sum of the monthly benefit plan." and the benefit tally sum.

Two monthly-spending statements elsewhere in the corpus agree with the tab rather than qualifying it:
`:14373-14375` and `:14485-14489`.

## The conservative decision Help does not make

Three of the six tally-derived fields (`spending_plan_tally`, `total_spending_plan_tally`,
`benefit_plan_tally`) and the two variances computed from them exist in Help only as an **EPS-node
rollup** - "when an EPS node is selected". CUBI has no EPS hierarchy: `src/construction_pm/application/
project_lifecycle.py:87-91` records that Business Domain replaces the P6 EPS tree. Help gives no rule for
a product that groups differently, and this line does not ask the owner (charter: document the
conservative path). So those fields ship as `null` and the client renders a dash. A `Decimal("0.00")`
there would be an invented figure that reads as "this project contributes nothing", which is a claim the
code cannot support. `current_variance`, which Help defines without EPS at `:39673`, ships computed.

## What shipped

1. `src/construction_pm/budget_persistence.py:67-71,94-112` - `SPENDING_PLAN_MONTHS_BEFORE_START = 3`,
   `SPENDING_PLAN_MONTHS_AFTER_START = 48`, `SPENDING_PLAN_MONTH_COUNT` **derived** as
   `BEFORE + AFTER + 1` so the 52 cannot drift from the window rule, and `spending_plan_window(start_date)`
   which refuses an unset start (`SPENDING_PLAN_PROJECT_START_UNSET`) or an unparseable one
   (`INVALID_PROJECT_START_DATE`) instead of defaulting.
2. A monthly entry is a register row keyed `spending_audit_id(currency, month)` = `"{currency}:{month}"`,
   written through the same expected-revision + audit trail every other budget fact uses, on both SQLite
   and Postgres (`put_spending/get_spending/list_spending/spending_history`).
3. `src/construction_pm/budget_application.py:275` - an untouched column is
   `spending_amount=None, benefit_amount=None`, not `0.00`, because `:42225` describes a user typing a
   value. `:302-303` refuses a write outside Help's window with
   `SPENDING_PLAN_MONTH_OUTSIDE_HELP_WINDOW`. `:237` emits
   `current_variance=current - totals["spending"]`, i.e. `:39673` literally. `:93-99` keeps
   `current_variance` non-null and the six rollup-derived fields `Decimal | None = None`.
4. `src/construction_pm/budget_api.py` - `_spending(row)` returns
   `{contract_version, month, spending_amount, benefit_amount, revision}`, so the PUT answer is the same DTO
   the grid reads rather than a narrower shape, and `_money_or_null` keeps null null across the wire.
5. `apps/web/src/workspace-budget.ts` - Help's nine columns in the order the page lists them (Date,
   Spending Plan, Spending Plan Tally, Undistributed Current Variance, Benefit Plan, Benefit Plan Tally,
   Benefit Variance, Revision, Actions), a month `select` over all 52 columns, a form note naming the
   window and that "a blank column is not zero", and `loadSpending()` surfacing
   `SPENDING_PLAN_PROJECT_START_UNSET` as a notice instead of failing the panel. Parsing is contract-checked:
   a grid whose length is not `SPENDING_PLAN_MONTH_COUNT` is `INVALID_SPENDING_PLAN_GRID`; money text is
   validated before it is sent. New summary figures **append** after funding/balance rather than
   interleaving, because `apps/web/e2e/budget-v26.mjs` reads summary cells positionally
   (`values[1..6]` must keep their meaning).

## Witnesses

- Python: `tests/test_budget_spending_plan.py` - a new file, **14 tests** (0 test functions existed at
  `bf1d145ec^`) - and `tests/test_budget_http_routes.py`, **5 tests added (5 -> 10)**. Together
  **24 passed in 27.76 s** (`BASELINE rc=0` of the mutation run).
- Mutation control (`D:/Temp/line3-cost003/mutate_cost003_control.py`): six named mutants, each splicing
  one shipped clause back to the form it would have had without Help, running both witnessing files, then
  restoring -
  `M1_three_months_before_start caught=True rc=1 1 failed`,
  `M2_fifty_two_columns caught=True rc=1 1 failed`,
  `M3_variance_uses_benefit caught=True rc=1 1 failed, 10 passed`,
  `M4_blank_month_becomes_zero caught=True rc=1 1 failed, 7 passed`,
  `M5_window_guard_dropped caught=True rc=1 1 failed, 8 passed`,
  `M6_tally_fields_zeroed caught=True rc=1 1 failed, 11 passed`,
  `VERDICT caught=6/6 missed=none`, `RESTORED True budget_persistence.py=1f8475413102
  budget_application.py=2a8469adebd7`. Every clause the register cites has a mutant that fails without it.
- Client: `apps/web/src/workspace-budget.test.ts` **10 passed, 0 failed** (4 new), and `tsc --noEmit` plus
  `tsc -p tsconfig.test.json --noEmit` both clean. A deliberate witness flip: the old one-line summary
  assertion became a full `deepEqual` over 16 camelCase fields with two drift throws, so a renamed summary
  key now fails instead of rendering blank.
- Bounded consumer run: the 8 `tests/*.py` files that mention the budget application (found by grep, not by
  hand) - **71 passed**. The 60-file sweep was abandoned as an instrument: it exceeds the 600 s gate budget
  on this host and a targeted consumer set answers the actual question.
- Live preview probe (`D:/Temp/line3-cost003/probe_preview_spend.py`): `GET spending-plan` on a real
  register returned `status=200`, `WINDOW {"first_month": "2026-06", "last_month": "2030-09",
  "month_count": 52}`, `MONTHS n=52`, and a PUT against an empty register returned
  `status=400 SPENDING_PLAN_CURRENCY_UNKNOWN` - the refusal is real, not asserted.
- Matrix gates on the final tree: `tests/test_matrix_row_shape.py` **7 passed** on main's blob (see the
  row-shape section below - this branch no longer ships its own copy of the placement gate),
  `ledger-verify-matrix.py` `main_rows=105 main_shape_problems=0`,
  `history_rows=218 history_shape_problems=0`, `VERDICT=GREEN`, and
  `build-help-coverage-matrix.mjs --check` still reports `974 Help topics`.

## The served layer dropped the query - only the browser could see it

Two dispatch runs of `line5-browser-witness.yml` on this branch came back red before this section existed:
`50935474549` reported `spending columns at 1280x720: 0`, and `50940208929`, after the harness was widened to
read the panel's own state instead of only the row count, reported
`grid=false currency=USD notice=INVALID_SPENDING_PLAN_GRID`. The first reading was a render race, which the
bounded wait (12 x 500 ms) removed; the second was a product defect, and it survived every python test in the
suite because those tests build their own WSGI environ and set `QUERY_STRING` directly.

Measured with `D:/Temp/line3-cost003/probe_served_grid.py`, which boots the same runtime behind `wsgiref` and
asks the exact URL the client asks:

```
admin served GET status=200 contract='p6-budget-api.v1' currency=''(start empty? True) start='2026-09-21'
        window={"first_month": "2026-06", "last_month": "2030-09", "month_count": 52} n_months=52
        PARSER_WOULD_THROW=INVALID_SPENDING_PLAN_GRID reason=requiredText on ['currency']
viewer served GET status=200 (identical)
```

A 200 with 52 correct months and an empty currency - the body `parseSpendingPlan` is right to refuse. The
cause is one line up the stack: `src/construction_pm/http/wsgi.py:53` takes
`path = urlsplit(raw_path).path`, which discards any query that arrived inside `PATH_INFO`, and then
re-attaches `QUERY_STRING` only for an explicit allow-list of path families (`/budget/lines`,
`/budget/funding`, `/cost/accounts`, ...). `/budget/spending-plan` had not been added, so
`project_lifecycle_routes.py:6136` read `query.get("currency") or payload.get("currency", "")` and got `""`
on a GET, which has no payload.

Fix: the spending-plan family is on that allow-list (`src/construction_pm/http/wsgi.py`, with the Help
citation at the clause). Witness:
`tests/test_preview_budget.py::test_preview_served_spending_plan_carries_the_currency_query` drives the served
preview app exactly as the browser does - planner GET with `?currency=USD`, the PUT on the bare path the
client uses, viewer GET, viewer PUT refused 403, the summary the tab feeds, and the history path - and
asserts `currency == "USD"` with all 52 named months from `2026-06` to `2030-09`. Control: with the two
allow-list clauses neutered, that test fails on the `currency` assertion; restored, `tests/test_preview_budget.py`
is **2 passed**. That is the shape of witness this unit was missing - a served read, not a route call.

## The row-shape defect this unit found - landed by someone else, adopted here

Unit 12's §2.1 row landed **between** that table's header and its separator (`...matrix.md:140` above
`:141`), where Markdown renders nothing and `ledger-verify-matrix.py`, which starts at header + 2, cannot
see it. Measured proof that it was invisible rather than merely untidy: that instrument reported
`history_rows=202` before the repair and `history_rows=204` after it - the row only entered the count once
it sat under its separator.

The gate that now ships is **not** this branch's. PR #2680 landed an equivalent placement check on main at
`450f5ab21` ("make the matrix gate require a delimiter on the second line of the block") and repaired the
same unit-12 row there. Following the align-to-main rule, this branch adopts main's
`tests/test_matrix_row_shape.py` blob (7 tests, identical to `450f5ab21`) rather than landing a second copy
of the same check, and keeps only its own matrix edits: the reworded COST-003 requirement row and this
unit's §2.1 row. No authorship of the shipped gate is claimed here.

The patch scripts stay honest about what they write: `patch_matrix_cost003.py` refuses to touch the file
unless each anchor appears exactly once, the separator sits directly under its header, and every edited row
keeps its table's cell count (4 for §2.1, 6 for requirement line 94); it is idempotent-guarded on both the
new row and the new line-94 clause, and re-runs after each fold rather than carrying a stale blob.

## The browser walk: closed on the fourth dispatch

`apps/web/e2e/budget-v26.mjs` gained scenarios 12-14 for this tab (summary overflow measured on the scroll
wrap plus the 52-row assertion; a Project-administrator leg that types one month and re-reads the Budget
Summary; a viewer read-only leg), and `node --check` passes. It is **not** exercised by pull-request CI:
`.github/workflows/line5-browser-witness.yml` is `workflow_dispatch`-only and auto-plans from
`git diff --name-only BASE HEAD -- 'apps/web/e2e/*-v26.mjs'`. Four dispatches were needed, and the three red
ones are what made this unit's evidence real rather than assumed. The local alternative is gated by roughly
2.5 GB of free RAM on this host, against about 1.9 GB available.

The third dispatch, `50944746148` on head `27ca17413`, is the one that proves the fix:
`verdict=RED status=failed scenarios=13 pass=12 fail=1 gitHead=27ca17413 testedCodeSha=27ca17413`, and
**scenario 12 passed** - the 52-column Spending Plan grid rendered in a real browser at 1280x720, which is
what the currency-query fix was for. The one remaining failure is the instrument, not the product: scenario
13 read 104 spending columns because `budgetState` matched any `[data-budget-spending-month]` element and the
per-row "Type" button carries the same attribute as its row (`workspace-budget.ts:957`), so a writer's grid
was counted twice while a viewer's was counted once. All four reads are now scoped to
`tr[data-budget-spending-month]`, `node --check` passes and `e2e/harness-selectors.test.mjs` is 13 passed.

Dispatch 4, `50945681395`, on head `2406f7e99`:

```
verdict=GREEN status=passed scenarios=14 pass=14 fail=0 gitHead=2406f7e99 testedCodeSha=2406f7e99
```

So the tab is witnessed in a browser at 1280x720 (RTL, Persian) and at 1440x900 (English): 52 columns from
`2026-06` to `2030-09`, all blank cells rendered as blanks rather than zeros, one month typed through the
real form, its revision read back as R1, the four EPS-tally columns rendered as dashes, and the Budget
Summary figures that depend on the plan (`totalSpending 1000.00`, `totalBenefit 50.00`,
`variance -100.00`) taken from the served page. `testedCodeSha` equals `gitHead`, so the walk ran against
the code this unit ships.

## Residuals and status

`WIRED_WRITE` stays on COST-003; this unit moves the spending register, its window, and the summary
equations it feeds. Named residuals, all recorded in matrix line 94: **actuals** against the spending plan,
**periodization** of existing amounts to activities/WBS, **bulk import/export**, the three EPS-tally
figures plus `undistributed_current_variance` (null by the conservative decision above, so a real tally
needs a Business-Domain rollup rule that Help does not provide). The browser witness is no longer a
residual - dispatch 4 is green on the shipped head. Requirement row
COST-003 keeps its status token with a dated clause appended; a new §2.1 row carries the figures above.
