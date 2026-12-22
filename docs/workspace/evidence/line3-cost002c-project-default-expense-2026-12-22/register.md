# Line 3 - COST-002c: Help's project default cost account, applied to new expenses (unit 16)

Date: 2026-12-22. Line 3 (Help v26 audit and coverage matrix). Branch `feat/line3-cost002c-project-default-expense`
off landed main `7b5c52968` (unit 15b's squash), code commit `f1850df7d`, PR #2700.

## Help v26 basis

Engineering Guide `G57535-02`, read from `docs/reference/help/engineering-v26/pages.txt` (`latin-1`, 43,090
`\n`-lines, 815 form-feed characters - a reader that splits on `str.splitlines()` lands ~250 lines off).

Set the project default cost account - `:14018-14032`:

- `:14019-14020` - "You can specify a project's default cost account. This cost account will be used for resource
  assignments to activities and project expenses in the open project."
- `:14021-14026` - the write: Project Details, Defaults tab, "In the Defaults for New Activities section, click …
  in the Cost Account field. Select the cost account you want to assign as the default, then click the Select button."
- `:14030-14032` - "The default cost account is only used for **new** resource assignments to activities and **new**
  project expenses. Changing this setting does not affect existing resource assignments to activities or existing
  project expenses."

Select Default Cost Account dialog box - `:35739-35749`:

- `:35740-35741` - "Use the Select Default Cost Account dialog box to specify the default cost account for resource
  assignments to activities and project expenses in the open project."
- `:35745-35746` - "Cost Account ID / Cost Account Name: Lists existing cost account IDs / names."
- `:35748` - "Select: Applies your selection…", `:35749` - "Clear: Removes the default cost account assignment from
  the project."

Meaning of the field - `:39969-39970` - "Cost Account: The default cost account for resource assignments to
activities and project expenses in the project."

## What was missing before this unit

The pointer existed and was writable - the Defaults editor ships (`apps/web/src/main.ts:1688`,
`apps/web/src/workspace-view.ts:4322-4328`, and the record's own field at `:7979`) - and unit 15b had just made
the cost register refuse to move it. But nothing *read* it on the expense side: creating an expense with no cost
account stored `null`, so Help's sentence "will be used for … project expenses in the open project" had no effect
in the Expenses window at all. Setting the default and adding an expense produced an unattributed row.

## What shipped

- `src/construction_pm/cost_application.py` - `CostApplicationService._project_default_account(expense, pointer)`,
  called from `create_expense` before the store write. Three rules, in this order: a row that already names an
  account keeps it; an empty pointer applies nothing; a pointer this register cannot name applies nothing.
- `src/construction_pm/cost_api.py` - `CostAPI.create_expense(..., project_default_account_id="")` forwards it.
- `src/construction_pm/http/project_lifecycle_routes.py` - the expenses POST branch passes
  `_cost_default_account()`, i.e. the project record is read at the insert and the value is never copied onto the
  row. That is what makes the setting forward-only: an existing expense has no reference to re-resolve.
- `apps/web/src/workspace-expenses.ts` - `fetchProjectDefaultCostAccount(transport, context)` reads
  `project.default_cost_account_id` from the project record and answers `""` for a failed read or a record without
  the field. `openExpenseDraft()` reads it when the draft opens, prefills the Cost Account select with
  `projectDefaultAccount()` - the pointer only if `state.accounts` lists it - and the form labels such a value
  with `data-cost-default-source` ("Project default cost account" / "حساب هزینهٔ پیش‌فرض پروژه").

## The five rules, and what witnesses each

| Rule | Help | Witness |
|---|---|---|
| A new expense that names no account takes the project default | `:14019-14020` | route + served + browser act 1/2 |
| A new expense that names an account keeps it - the default never overrides a choice | `:14019-14020` read with `:14025-14026` | route + served + browser act 2 |
| Moving the pointer leaves stored expenses where they are | `:14031-14032` | route + served + browser act 3 |
| A pointer this register cannot name attributes nothing and prefills nothing | `:35745-35746` + 15b's three-surface split | route + browser act 4 |
| Clear leaves the next expense with no cost account | `:35749` | served + client + browser act 5 |

The prefill is read when the draft opens rather than cached from the last save, because Help's own note makes the
setting forward-only and the Defaults page can be edited from another window while the register is open. The
source label exists so a prefilled field does not read as a decision the user made; Help puts the decision on the
Defaults page only.

## Decision where Help is silent: a master-only pointer attributes nothing

The pointer validates against `p6_cost_account` (`application/project_lifecycle.py:1275-1289` →
`p6_cost_account_repository.py:144-158`), keyed by `(tenant, project, project_revision)`, while this register is
`project_cost_account`. Unit 15b probed that the two lists are independent - a merged-away register row leaves its
master twin behind - so `default_cost_account_id` can legitimately hold an id the Expenses register has never had.
Three options, and the conservative one taken:

1. **Apply it anyway** - impossible: `cost_expense_store.py:758` refuses an unknown `cost_account_id` on the way
   in, so the write would fail with `COST_ACCOUNT_NOT_FOUND` on a row the user never asked to reject.
2. **Create the missing register row** - rejected: it invents a cost account nobody added to this list, and the
   register is the Expenses window's own data.
3. **Store the expense unattributed and prefill nothing** - taken. Same rule on both sides of the wire, so the
   form never suggests a value the server would not store. Recorded as the two-lists problem, not as parity.

## Not claimed / still open after this unit

- **The activity half of `:14019-14020`.** Help applies the same pointer to "resource assignments to activities",
  and the Activities window already prefills its Cost Account select from the project record
  (`apps/web/src/workspace-view.ts:4322-4328`). It resolves the list from the **same** Expenses register
  (`apps/web/src/main.ts:6879` passes `activeCostAccounts`, filled by `bootstrap.loadProjectCostAccounts` at
  `:2112-2117` and `:8226-8232`), and where the pointer names an id that register does not list it **adds a
  phantom selected option** for it. That is the opposite of this unit's rule, and it is reachable through the
  divergence 15b recorded: merge a register account away and its `p6_cost_account` twin survives, so a project
  can point at an id the register no longer has. Fixing it means deciding which list the pointer is supposed to
  name - a line-3 reconciliation question - and the new-activity form needs its own witness, so it is booked as a
  follow-up rather than changed under this unit.
- **The Defaults dialog's own shape.** `:35742-35744` describes a Display Options bar and a Search that filters by
  ID or name prefix; CUBI's Defaults editor is a plain `<select>` (`main.ts:1688`). Not claimed.
- **Three-surface reconciliation** (`project_cost_account` / `p6_cost_account` / the project record field) carries
  over from 15b unchanged, and this unit's fourth rule is its visible symptom.
- **Budget-line links, cost periodization, derived variance, Postgres mirror of cost facts** stay open on COST-002
  as before; none of them is what the pointer does.
- **A carried note is closed as not-reproduced.** Line 3 had flagged a suspected defect in
  `apps/web/src/project-accounts.ts` where a truthy `is_default` would read `null` as true. That file is not in the
  tree. The cost-account parser itself is strict - `workspace-expenses.ts:214` throws
  `INVALID_COST_ACCOUNT_RECORD` unless `typeof value.is_default === "boolean"` - and the app's other `is_default`
  readers are strict too (`workspace-administration.ts:2916` for calendar rows, `project-website-api.ts:296-305`
  for website schemes, which rejects a null). Nothing to fix; recorded so the claim is not re-opened from memory.

## Witnesses and numbers

| Layer | Result |
|---|---|
| python (new) | `tests/test_cost_http_routes.py::test_cost_http_new_expense_takes_the_project_default_at_insert_only` +1, `tests/test_preview_cost_register.py::test_preview_cost_new_expense_takes_the_project_default_only_at_insert` +1 (served through WSGI) |
| python (suites) | the two files together: **10 passed** in 70.4s on `f1850df7d` |
| client | `apps/web/src/workspace-expenses.test.ts` **23 passed / 0 failed** (3 new), `tsx --test` |
| typecheck | CI `typecheck (apps/web)` **pass** on `f1850df7d` (1m22s); not run locally - the worktree has no `node_modules` |
| browser harness | `apps/web/e2e/expenses-v26.mjs` +scenario 14, `node --check` clean, `node --test e2e/harness-selectors.test.mjs` **13 passed** |
| CI browser witness | run [`51012793194`](https://github.com/consttruction-pm/consttruction-pm-platform/actions/runs/51012793194) - `verdict=GREEN status=passed scenarios=14 pass=14 fail=0 gitHead=f1850df7d testedCodeSha=f1850df7d`, artifact `expenses-v26.mjs-witness-ci-51012793194` (id 17528591115) |
| matrix | line 93 (COST-002) status cell extended, §2.1 row added at the head; `tests/test_matrix_row_shape.py` 7 passed |

Scenario 14's own record from the artifact, on project `preview-rps-01`, accounts stamped
`E2E-CA-MXYGJ34Y-{DEF,OTH}`: `pointer: E2E-CA-MXYGJ34Y-DEF` (the project record after the PATCH),
`prefilled: E2E-CA-MXYGJ34Y-DEF` (the form-saved expense, with `data-cost-default-source` present in the draft),
`serverDefault: E2E-CA-MXYGJ34Y-DEF` (a `POST` that named no account, so only the route could have applied it),
`explicit: E2E-CA-MXYGJ34Y-OTH` (a `POST` that named one kept it), `afterMove: E2E-CA-MXYGJ34Y-DEF` (both stored
rows unchanged after the pointer moved to `-OTH`), `ghostDraft: {account: "", note: false}` (pointer
`E2E-CA-MXYGJ34Y-GHOST`, mirrored into `p6_cost_account` but never created in the register: no prefill, no note,
and the blank `POST` stored `cost_account_id: null`), `afterClear: null`, and `unchanged: E2E-CA-MXYGJ34Y` - the
expense that predates the scenario, snapshotted when it started and re-read after every pointer move. Two
screenshots: `14-default-prefilled-expense.png`, `14-default-cleared-draft.png`.

No local browser run: `line5-browser-witness.yml` is `workflow_dispatch`-only and this worktree has ~1.9 GB free
RAM against the harness's ~2.5 GB gate, so the scenario-14 figure above is the CI verdict. The witness went green
on its first dispatch because the act sequence was rehearsed at the HTTP level first, in
`tests/test_preview_cost_register.py`, against the served project record and the real master-validation guard.

## Mutation controls

Each clause of the new rule has to be load-bearing. Every splice was written into the shipped file, run, and
restored byte-identically; `git status` showed no source file afterwards.

| Mutant | Splice | Result |
|---|---|---|
| MA - the route stops applying the default at all | the guard's first clause → `if True:` | 2 failed, 8 passed - `test_cost_http_new_expense_takes_the_project_default_at_insert_only` **and** the served `test_preview_cost_new_expense_takes_the_project_default_only_at_insert` (59.05s) |
| MB - a default this register cannot name is applied anyway | `except KeyError: return expense` → `pass` | 1 failed, 9 passed - `test_cost_http_new_expense_takes_the_project_default_at_insert_only` |
| MC - the default overrides an account the caller named | guard → `if not requested:` | 2 failed, 8 passed - the same two tests (73.84s) |
| MD - the client prefills a default the register does not list | drop `state.accounts.some(...)` from `projectDefaultAccount()` | client rc=1 on "a default this register cannot name leaves the new-expense draft empty" |
| ME - the new-expense draft opens without the default | `costAccountId: projectDefaultAccount()` removed from the draft | client rc=1 on "the new-expense draft opens on the project's default cost account" |

MD and ME were run against the client suite rather than the browser harness: scenario 14 asserts both halves too,
but a CI witness dispatch cannot be spliced cheaply, and the unit's rule is that the harness confirms what the
cheaper layers already grade.

## Ledger

`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` carried `expenses-v26` at 12 scenarios from the dated local
`--reset` census, a hand-typed row this file has never re-scored. `expenses-v26` is now in
`docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs`'s `HARNESS` list, so the row was rewritten by
that tool from the downloaded artifact (`14+0-14`, `github-actions run 51012793194 (line5-browser-witness)`, the
12-scenario claim kept as one `Previously:` level) rather than typed. The instrument's own falsification control
still bites: `CB53_SYNC_CONTROL=1` on the same artifact refused all 7 planted falsifications.

## Pointers

- Code: `src/construction_pm/cost_application.py` (`_project_default_account`, `create_expense`),
  `src/construction_pm/cost_api.py`, `src/construction_pm/http/project_lifecycle_routes.py` (expenses POST +
  `_cost_default_account()`), `apps/web/src/workspace-expenses.ts`
  (`fetchProjectDefaultCostAccount`, `projectDefaultAccount`, `openExpenseDraft`, `data-cost-default-source`)
- Read for the pointer's own register: `application/project_lifecycle.py:1275-1289`,
  `p6_cost_account_repository.py:144-158`, `cost_expense_store.py:758`
- Tests: `tests/test_cost_http_routes.py`, `tests/test_preview_cost_register.py`,
  `apps/web/src/workspace-expenses.test.ts`, `apps/web/e2e/expenses-v26.mjs` (scenario 14)
- Matrix: `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md` line 93 (COST-002) +
  section 2.1 head row; suite ledger `docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` line 41
- Previous unit: `../line3-cost002b-merge-account-2026-12-22/register.md` (units 15 and 15b, landed `7b5c52968`)
- PR: https://github.com/consttruction-pm/consttruction-pm-platform/pull/2700

