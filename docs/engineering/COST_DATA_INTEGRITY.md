# Cost data integrity: one expense register

Status: implemented 2026-11-29 (migration step 24, preview composition).
Scope: expense facts only. Cost accounts, budgets, baselines and financial
periods keep their existing stores.

## The gap this closes

Two expense stores existed:

| Path | Store | Writer | Readers | Semantics |
| --- | --- | --- | --- | --- |
| P6-native register | `p6_expense` | P6 import (`importing/reference_persistence.py`, `importing/reference_postgres.py`), `POST /p6/expenses` (`P6ExpenseAPI`) | Earned Value (`p6_earned_value_read_model.py`), baseline capture (`p6_baseline_capture`), `/p6/expenses` | Immutable per `expense_id`, stamped with `project_revision`, upsert is replay-safe and refuses any changed payload (`IMMUTABLE_EXPENSE`) |
| Editable cost register | `project_expense` (`SQLiteCostStore`) | `POST/PATCH/DELETE /cost/expenses` (`CostAPI` → `CostApplicationService`) | Cost page, cash-flow read model (`P6CashFlowService`), threshold `ProjectMetricReader` | Per-record revision, idempotency key + fingerprint, append-only `project_cost_audit`, create/update/delete |

The preview runtime mounted both. An expense created on the Cost page was
invisible to Earned Value; an imported P6 expense was invisible to the Cost
page. Cash flow summed the editable store while forecast-quality EVM facts came
from the other. That is two sources of truth for the same fact.

In production the `/cost/*` routes are not mounted, so Earned Value already read
only `p6_expense`. The divergence existed wherever the editable surface ran
(preview/CI and any future composition), and it is the reason a cost entry could
not move an EVM number.

## Decision

`p6_expense` is the single authoritative expense register.

`P6ExpenseCostStore` (`src/construction_pm/cost_expense_store.py`) implements the
editable `CostStore` expense contract on top of that table:

* expense create/update/delete keep per-record `record_revision`, idempotency
  key/fingerprint and append to `p6_expense_audit`;
* accounts are delegated unchanged to the project-scoped account store
  (`project_cost_account`), and account deletion now also checks the register;
* `activity_id` / `wbs_id` are validated against the project's real activity and
  WBS stores through injected predicates — a write cannot fabricate a link;
* the project revision is resolved by the composition and stamped on the row, so
  the existing revision-scoped P6 readers see the same fact. A composition with
  no resolver fails closed with `COST_PROJECT_REVISION_UNRESOLVED` instead of
  writing a row no reader would ever select;
* `planned_amount` / `actual_amount` / `remaining_amount` map to the P6
  `planned_cost` / `actual_cost` / `remaining_cost` columns, so Earned Value's
  AC/ETC inputs are exactly the amounts entered on the Cost page.

No calculator was added. Earned Value continues to compute PV/EV/AC/ETC/EAC/VAC
in `p6_earned_value_read_model.py`; cash flow continues to bucket expenses in
`P6CashFlowReadModelService`. Only the store they read changed.

## Compatibility and unreadable P6 rows

Rows written by the importer or `POST /p6/expenses` may use a free-text category,
a non-ISO currency or none. They remain authoritative P6 facts and are still
returned by `/p6/expenses` and read by Earned Value. The stricter Cost API
contract (six categories, ISO-4217 currency, ISO date) cannot represent them, so
`list_expenses` omits them and `get_expense` raises `EXPENSE_NOT_READABLE`
instead of inventing a category or currency. This is an explicit contract
boundary, not silent data loss.

## Migration (additive, reversible)

1. Migration step 24 `cost-expense-register` creates `p6_expense` if absent and
   adds `cost_account_id`, `accrual_type`, `record_revision` (default 1),
   `idempotency_key`, `fingerprint`, the idempotency partial unique index and
   `p6_expense_audit`. All existing columns and rows are untouched.
2. `migrate_legacy_project_expenses` copies `project_expense` rows into
   `p6_expense`. It never deletes or rewrites `project_expense`. A conflicting
   existing register row aborts the whole copy before any insert
   (`LEGACY_EXPENSE_CONFLICT`), so a half-merged state cannot occur. Re-running
   is idempotent (`already_present`).
3. Preview composition calls the copy on open, then serves Cost API, cash flow
   and Earned Value from the one register.

Rollback: revert the composition/wiring. `project_expense` still holds every
pre-migration row and `p6_expense` keeps its original columns, so the previous
readers resume on their own data. Deleting the added columns is possible but not
required and is deliberately not automated.

## Evidence

* `tests/test_cost_expense_store.py` — lifecycle, revision guard, audit,
  idempotency, real activity/WBS validation, account-in-use, unreadable rows,
  legacy copy/idempotent rerun/conflict fail-closed.
* `tests/test_preview_expenses.py::test_cost_and_p6_expense_surfaces_read_one_register`
  — `/cost/expenses` write is read back by `/p6/expenses`, duplicate id is a
  conflict, and a PATCH is visible to the native register.
* `tests/integration/test_cost_expense_register_postgres_live.py` — PostgreSQL
  round trip, native visibility, revision guard, audit and isolation.
* `tests/integration/test_cubi_database_operationalization_postgres_live.py` —
  migration registry is now version 24, idempotent, drift-aware.

## Remaining gaps (tracked, not hidden)

* Production still does not mount `/cost/*` (ledger: preview-only surface), so
  the editable Cost page is composed in preview only. `p6_expense` is canonical
  in both environments; adding a PostgreSQL account store and mounting CostAPI
  in production is a separate, reviewable step.
* Forecast, variance-to-baseline and the P6 budget spending plan are not part of
  this change; EVM facts are now trustworthy inputs for them.
* Cost accounts remain in the SQLite-only store; only expenses were unified.
* Removal of `project_expense` after a proven release window remains an
  operator decision with a documented backup, per the migration rules.