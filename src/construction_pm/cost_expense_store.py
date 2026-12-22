"""One expense register for the Cost surface, cash flow and Earned Value.

Before this module the application had two different expense stores:

* ``p6_expense`` — the P6-native, revision-scoped, immutable register imported
  from P6 files and read by the Earned Value read model and baseline capture;
* ``project_expense`` — the editable ``SQLiteCostStore`` register written by the
  ``/cost/expenses`` API and projected by the cash-flow panel.

Both were mounted on the preview runtime, so an expense entered on the Cost page
was invisible to Earned Value while an imported expense was invisible to the
Cost page. That is two sources of truth for the same fact.

:class:`P6ExpenseCostStore` keeps ``p6_expense`` as the single authoritative
expense register and implements the editable ``CostStore`` expense contract on
top of it. Cost accounts stay in the existing ``project_cost_account`` store;
only the expense half is redirected, so the Cost API, cash flow and Earned
Value all read and write the same rows.

The change is additive and reversible:

* the new columns are nullable/defaulted and the base columns are untouched;
* ``project_expense`` is never deleted or rewritten by the migration — legacy
  rows are copied into the register and the old table remains intact, so
  reverting the composition restores the previous behaviour with its data;
* every update carries a per-record revision and appends to
  ``p6_expense_audit`` in the caller's transaction.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable

from .backend_p0.models import MAX_SAFE_REVISION
from .cost_persistence import (
    cost_account_repoint,
    cost_account_usage,
    EXPENSE_CATEGORIES,
    CostAccount,
    CostAuditEvent,
    CostIdempotencyReuse,
    CostPersistenceError,
    CostRevisionConflict,
    CostStore,
    Expense,
    StoredCostAccount,
    StoredExpense,
    _fingerprint,
    _validate_audit,
    money_text,
)

# Existing P6-native columns. They stay exactly as imported so the importer and
# the immutable ``/p6/expenses`` register keep their payload contract.
_BASE_COLUMNS: tuple[tuple[str, str], ...] = (
    ("expense_id", "TEXT NOT NULL"),
    ("name", "TEXT NOT NULL"),
    ("category", "TEXT NOT NULL"),
    ("activity_id", "TEXT"),
    ("wbs_id", "TEXT"),
    ("expense_date", "TEXT"),
    ("planned_cost", "TEXT"),
    ("actual_cost", "TEXT"),
    ("remaining_cost", "TEXT"),
    ("currency", "TEXT"),
    ("note", "TEXT"),
)

# Columns owned by the editable Cost contract. Nullable so existing rows remain
# valid and readable by the importer/Earned Value path.
_COST_COLUMNS: tuple[tuple[str, str], ...] = (
    ("cost_account_id", "TEXT"),
    ("accrual_type", "TEXT"),
    ("record_revision", "BIGINT NOT NULL DEFAULT 1"),
    ("idempotency_key", "TEXT"),
    ("fingerprint", "TEXT"),
)

# Help's Expenses-tab columns (pages.txt:40240-40244). Nullable, so a row
# written before this unit reads back as unset rather than as a guess.
_HELP_COLUMNS: tuple[tuple[str, str], ...] = (
    ("vendor", "TEXT"),
    ("auto_compute_actuals", "INTEGER NOT NULL DEFAULT 0"),
)

_SELECT = (
    "SELECT expense_id,name,category,activity_id,wbs_id,expense_date,"
    "planned_cost,actual_cost,remaining_cost,currency,note,cost_account_id,"
    "accrual_type,record_revision,project_revision,vendor,auto_compute_actuals"
)


class CostExpenseRegisterError(CostPersistenceError):
    """The editable register cannot satisfy the request; the message is a code."""


class LegacyExpenseConflict(CostExpenseRegisterError):
    """A legacy row disagrees with an existing authoritative register row."""


@dataclass(frozen=True)
class LegacyExpenseMigration:
    copied: int
    already_present: int
    source_table: str | None

    @property
    def total(self) -> int:
        return self.copied + self.already_present


def _sqlite_columns(connection: Any, table: str) -> set[str]:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return {str(row[1]) for row in rows}


# Link targets an expense may reference. Only these two identifiers can enter
# the generated existence query, so no caller-supplied table name is ever
# interpolated into SQL.
_LINK_TARGETS = frozenset(
    {("activity_master", "activity_id"), ("wbs_master", "wbs_id")}
)


def sql_link_predicate(
    connection: Any,
    *,
    dialect: str,
    table: str,
    column: str,
) -> Callable[[str, str, str], bool]:
    """Return an existence predicate for a link target inside one project.

    The check is deliberately revision-free: ``activity_master`` and
    ``wbs_master`` keep one row per project identity, so "the activity exists in
    this project" is the fact a cost link needs. Reading through the repository
    ``get`` would raise ``REVISION_CONFLICT`` for a stale stamp instead of
    answering the question.
    """

    if (table, column) not in _LINK_TARGETS:
        raise CostExpenseRegisterError("LINK_TARGET_UNSUPPORTED")
    placeholder = "?" if dialect == "sqlite" else "%s"
    query = (
        f"SELECT 1 FROM {table} WHERE tenant_id={placeholder} "
        f"AND project_id={placeholder} AND {column}={placeholder}"
    )

    def exists(tenant_id: str, project_id: str, value: str) -> bool:
        return (
            connection.execute(query, (tenant_id, project_id, value)).fetchone()
            is not None
        )

    return exists


def initialize_cost_expense_schema(connection: Any, *, dialect: str) -> None:
    """Create/extend the authoritative expense register and its audit log.

    Additive only. The base P6 columns are created when the table is new; on an
    existing table only the missing Cost columns and the audit table are added.
    """

    if dialect not in {"sqlite", "postgres"}:
        raise CostExpenseRegisterError("COST_DIALECT_UNSUPPORTED")
    if dialect == "sqlite":
        connection.execute(
            "CREATE TABLE IF NOT EXISTS p6_expense ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, "
            "project_revision INTEGER NOT NULL, "
            + ", ".join(f"{name} {decl}" for name, decl in _BASE_COLUMNS + _HELP_COLUMNS)
            + ", PRIMARY KEY (tenant_id, project_id, expense_id))"
        )
        existing = _sqlite_columns(connection, "p6_expense")
        for name, decl in _COST_COLUMNS + _HELP_COLUMNS:
            if name not in existing:
                # SQLite has no ``ADD COLUMN IF NOT EXISTS``; the PRAGMA above
                # is the guard so re-running this stays idempotent.
                connection.execute(
                    f"ALTER TABLE p6_expense ADD COLUMN {name} {decl}"
                )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_p6_expense_scope "
            "ON p6_expense(tenant_id, project_id, activity_id, wbs_id, expense_id)"
        )
        connection.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_p6_expense_idempotency "
            "ON p6_expense(tenant_id, project_id, idempotency_key) "
            "WHERE idempotency_key IS NOT NULL"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS p6_expense_audit ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, "
            "expense_id TEXT NOT NULL, revision INTEGER NOT NULL, "
            "event_type TEXT NOT NULL, actor_id TEXT NOT NULL, "
            "occurred_at TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', "
            "PRIMARY KEY (tenant_id, project_id, expense_id, revision))"
        )
        return

    connection.execute(
        "CREATE TABLE IF NOT EXISTS p6_expense ("
        "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, "
        "project_revision BIGINT NOT NULL, "
        + ", ".join(f"{name} {decl}" for name, decl in _BASE_COLUMNS + _HELP_COLUMNS)
        + ", PRIMARY KEY (tenant_id, project_id, expense_id))"
    )
    for name, decl in _COST_COLUMNS + _HELP_COLUMNS:
        connection.execute(
            f"ALTER TABLE p6_expense ADD COLUMN IF NOT EXISTS {name} {decl}"
        )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_p6_expense_scope "
        "ON p6_expense(tenant_id, project_id, activity_id, wbs_id, expense_id)"
    )
    connection.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_p6_expense_idempotency "
        "ON p6_expense(tenant_id, project_id, idempotency_key) "
        "WHERE idempotency_key IS NOT NULL"
    )
    connection.execute(
        "CREATE TABLE IF NOT EXISTS p6_expense_audit ("
        "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, "
        "expense_id TEXT NOT NULL, revision BIGINT NOT NULL, "
        "event_type TEXT NOT NULL, actor_id TEXT NOT NULL, "
        "occurred_at TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', "
        "PRIMARY KEY (tenant_id, project_id, expense_id, revision))"
    )


def _as_amount(value: object) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _row_to_expense(
    row: tuple[object, ...],
    tenant_id: str,
    project_id: str,
) -> Expense | None:
    """Map a register row to the editable contract, or None when unreadable.

    Rows written by the P6 importer or ``POST /p6/expenses`` are allowed to use
    a free-text category or no currency. Those rows are authoritative P6 facts
    and remain visible through ``/p6/expenses`` and Earned Value; they simply
    cannot be projected by the stricter Cost API contract. Returning None keeps
    the read honest instead of inventing a category or currency.
    """

    try:
        expense = Expense(
            tenant_id=tenant_id,
            project_id=project_id,
            expense_id=str(row[0]),
            name=str(row[1]),
            category=str(row[2]),
            currency="" if row[9] is None else str(row[9]),
            activity_id=None if row[3] is None else str(row[3]),
            wbs_id=None if row[4] is None else str(row[4]),
            expense_date=None if row[5] is None else str(row[5]),
            planned_amount=_as_amount(row[6]),
            actual_amount=_as_amount(row[7]),
            remaining_amount=_as_amount(row[8]),
            note=None if row[10] is None else str(row[10]),
            cost_account_id=None if row[11] is None else str(row[11]),
            accrual_type=None if row[12] is None else str(row[12]),
            vendor=None if row[15] is None else str(row[15]),
            auto_compute_actuals=bool(row[16]),
        )
        expense.validate()
    except (TypeError, ValueError, ArithmeticError):
        return None
    return expense


class P6ExpenseCostStore:
    """Editable ``CostStore`` whose expenses live in the P6 expense register.

    Accounts are delegated to the project-scoped cost-account store. Expense
    writes stay in the caller's transaction: the store never commits, so a
    revision conflict or audit failure rolls the whole API call back.
    """

    def __init__(
        self,
        accounts: CostStore,
        connection: Any,
        *,
        dialect: str = "sqlite",
        revision_resolver: Callable[[str, str], int] | None = None,
        activity_exists: Callable[[str, str, str], bool] | None = None,
        wbs_exists: Callable[[str, str, str], bool] | None = None,
    ) -> None:
        if dialect not in {"sqlite", "postgres"}:
            raise CostExpenseRegisterError("COST_DIALECT_UNSUPPORTED")
        self.accounts = accounts
        self.connection = connection
        self.dialect = dialect
        self.placeholder = "?" if dialect == "sqlite" else "%s"
        self.revision_resolver = revision_resolver
        self.activity_exists = activity_exists
        self.wbs_exists = wbs_exists

    # -- schema -----------------------------------------------------------
    def initialize(self) -> None:
        self.accounts.initialize()
        initialize_cost_expense_schema(self.connection, dialect=self.dialect)

    def migrate_legacy_expenses(self) -> LegacyExpenseMigration:
        """Copy legacy ``project_expense`` rows without modifying them."""

        if self.dialect != "sqlite":
            return LegacyExpenseMigration(
                copied=0, already_present=0, source_table=None
            )
        return migrate_legacy_project_expenses(
            self.connection, revision_resolver=self.revision_resolver
        )

    # -- account delegation ----------------------------------------------
    def create_account(self, account: CostAccount, **kwargs: Any) -> StoredCostAccount:
        return self.accounts.create_account(account, **kwargs)

    def get_account(
        self, tenant_id: str, project_id: str, account_id: str
    ) -> StoredCostAccount:
        return self.accounts.get_account(tenant_id, project_id, account_id)

    def list_accounts(
        self, tenant_id: str, project_id: str
    ) -> tuple[StoredCostAccount, ...]:
        return self.accounts.list_accounts(tenant_id, project_id)

    def update_account(self, account: CostAccount, **kwargs: Any) -> StoredCostAccount:
        return self.accounts.update_account(account, **kwargs)

    def set_default_account(
        self, *, tenant_id: str, project_id: str, account_id: str, **kwargs: Any
    ) -> tuple[StoredCostAccount, ...]:
        return self.accounts.set_default_account(
            tenant_id=tenant_id,
            project_id=project_id,
            account_id=account_id,
            **kwargs,
        )

    def account_history(
        self, tenant_id: str, project_id: str, account_id: str
    ) -> tuple[CostAuditEvent, ...]:
        return self.accounts.account_history(tenant_id, project_id, account_id)

    def account_usage(self, tenant_id: str, project_id: str, account_id: str) -> dict[str, int]:
        """What Help's "Cost Account in Use" dialog reports before it offers a choice (:13975-13976).

        The shared carrier count lives in ``cost_persistence`` so the legacy store answers the same
        question the same way; this is the register-facing half of it.
        """

        return cost_account_usage(self.connection, self.dialect, tenant_id, project_id, account_id)

    def delete_account(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
        replacement_account_id: str | None = None,
    ) -> dict[str, int]:
        """Delete an account: unused, or with Help's replacement account taking its assignments.

        The usage count comes from ``cost_persistence.cost_account_usage``, which reads the expense
        register this database actually owns. Legacy ``project_expense`` rows are not added on top: the
        boot migration copies them into ``p6_expense`` and leaves them in place
        (:23, preview/runtime.py:1991), so an account with one migrated expense would otherwise be
        reported as holding two assignments.

        ``replacement_account_id`` is the "Select Replacement Account" branch of :13977-13978: the
        assignments move, then the account goes. Without it, an account with assignments answers
        ``COST_ACCOUNT_IN_USE`` (:13975-13976) so the caller can show the dialog instead of guessing.
        Children are refused either way - Help names no rule for what a merge does to a subtree, and
        inventing one is not this store's call.
        """

        _validate_audit(actor_id, occurred_at)
        self._check_revision(expected_revision, "INVALID_EXPECTED_COST_REVISION")
        stored = self.accounts.get_account(tenant_id, project_id, account_id)
        if stored.revision != expected_revision:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        if stored.revision >= MAX_SAFE_REVISION:
            raise CostExpenseRegisterError("COST_REVISION_EXHAUSTED")
        ph = self.placeholder
        usage = self.account_usage(tenant_id, project_id, account_id)
        if usage["child_accounts"] > 0:
            raise ValueError("COST_ACCOUNT_HAS_CHILDREN")
        assigned = usage["activities"] + usage["expenses"] + usage["budget_lines"]
        if assigned > 0 and not replacement_account_id:
            raise ValueError("COST_ACCOUNT_IN_USE")
        moved: dict[str, int] = {}
        if replacement_account_id:
            if replacement_account_id == account_id:
                raise ValueError("COST_ACCOUNT_MERGE_TARGET_IS_SOURCE")
            self.accounts.get_account(tenant_id, project_id, replacement_account_id)
            moved = cost_account_repoint(
                self.connection,
                self.dialect,
                tenant_id,
                project_id,
                account_id,
                replacement_account_id,
            )
            if moved.get("default_marker"):
                taken = self.accounts.get_account(
                    tenant_id, project_id, replacement_account_id
                )
                self.connection.execute(
                    "INSERT INTO project_cost_audit "
                    "(tenant_id, project_id, entity_type, entity_id, revision, event_type, "
                    f"actor_id, occurred_at, reason) VALUES ({ph},{ph},{ph},{ph},{ph},{ph},"
                    f"{ph},{ph},{ph})",
                    (
                        tenant_id,
                        project_id,
                        "account",
                        replacement_account_id,
                        taken.revision,
                        "default_changed",
                        actor_id,
                        occurred_at.isoformat(),
                        f"default <- {account_id}",
                    ),
                )
        next_revision = stored.revision + 1
        self.connection.execute(
            "INSERT INTO project_cost_audit "
            "(tenant_id, project_id, entity_type, entity_id, revision, event_type, "
            f"actor_id, occurred_at, reason) VALUES ({ph},{ph},{ph},{ph},{ph},{ph},"
            f"{ph},{ph},{ph})",
            (
                tenant_id,
                project_id,
                "account",
                account_id,
                next_revision,
                "merged" if replacement_account_id else "deleted",
                actor_id,
                occurred_at.isoformat(),
                (
                    f"{reason} -> {replacement_account_id}".strip()
                    if replacement_account_id
                    else reason
                ),
            ),
        )
        self.connection.execute(
            "DELETE FROM project_cost_account "
            f"WHERE tenant_id={ph} AND project_id={ph} AND account_id={ph}",
            (tenant_id, project_id, account_id),
        )
        return moved

    # -- expenses ---------------------------------------------------------
    def create_expense(
        self,
        expense: Expense,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredExpense:
        expense.validate()
        self._validate_key(idempotency_key)
        _validate_audit(actor_id, occurred_at)
        self._validate_links(expense)
        self._check_account(expense)
        fingerprint = _fingerprint(expense.as_dict())
        existing = self.connection.execute(
            "SELECT expense_id, fingerprint FROM p6_expense "
            f"WHERE tenant_id={self.placeholder} AND project_id={self.placeholder} "
            f"AND idempotency_key={self.placeholder}",
            (expense.tenant_id, expense.project_id, idempotency_key),
        ).fetchone()
        if existing is not None:
            if existing[1] != fingerprint:
                raise CostIdempotencyReuse("COST_IDEMPOTENCY_KEY_REUSE")
            return self.get_expense(
                expense.tenant_id, expense.project_id, str(existing[0])
            )
        revision = self._project_revision(expense.tenant_id, expense.project_id)
        try:
            self.connection.execute(
                "INSERT INTO p6_expense "
                "(tenant_id, project_id, project_revision, expense_id, name, category, "
                "activity_id, wbs_id, expense_date, planned_cost, actual_cost, "
                "remaining_cost, currency, note, cost_account_id, accrual_type, "
                "record_revision, idempotency_key, fingerprint, "
                "vendor, auto_compute_actuals) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
                if self.dialect == "sqlite"
                else
                "INSERT INTO p6_expense "
                "(tenant_id, project_id, project_revision, expense_id, name, category, "
                "activity_id, wbs_id, expense_date, planned_cost, actual_cost, "
                "remaining_cost, currency, note, cost_account_id, accrual_type, "
                "record_revision, idempotency_key, fingerprint, "
                "vendor, auto_compute_actuals) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                self._write_tuple(expense, revision=revision, idempotency_key=idempotency_key, fingerprint=fingerprint, record_revision=1),
            )
        except Exception as exc:
            if "UNIQUE" in str(exc).upper() or "PRIMARY KEY" in str(exc).upper():
                # Match the legacy store's contract: a duplicate id is a
                # conflict, and the application boundary maps this code to 409.
                raise ValueError("EXPENSE_ALREADY_EXISTS") from exc
            raise
        self._audit(expense, 1, "created", actor_id, occurred_at, "")
        return StoredExpense(expense, 1)

    def get_expense(
        self, tenant_id: str, project_id: str, expense_id: str
    ) -> StoredExpense:
        if not isinstance(expense_id, str) or not expense_id.strip():
            raise CostExpenseRegisterError("INVALID_EXPENSE_ID")
        row = self.connection.execute(
            _SELECT
            + f" FROM p6_expense WHERE tenant_id={self.placeholder} "
            f"AND project_id={self.placeholder} AND expense_id={self.placeholder}",
            (tenant_id, project_id, expense_id),
        ).fetchone()
        if row is None:
            raise KeyError("EXPENSE_NOT_FOUND")
        expense = _row_to_expense(row, tenant_id, project_id)
        if expense is None:
            raise KeyError("EXPENSE_NOT_READABLE")
        return StoredExpense(expense, int(row[13]))

    def list_expenses(
        self,
        tenant_id: str,
        project_id: str,
        *,
        category: str | None = None,
        cost_account_id: str | None = None,
        activity_id: str | None = None,
        search: str | None = None,
    ) -> tuple[StoredExpense, ...]:
        if category is not None and category not in EXPENSE_CATEGORIES:
            raise CostExpenseRegisterError("INVALID_EXPENSE_CATEGORY")
        for value, code in (
            (cost_account_id, "INVALID_EXPENSE_COST_ACCOUNT"),
            (activity_id, "INVALID_EXPENSE_ACTIVITY"),
            (search, "INVALID_EXPENSE_SEARCH"),
        ):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise CostExpenseRegisterError(code)
        query = (
            _SELECT
            + f" FROM p6_expense WHERE tenant_id={self.placeholder} "
            f"AND project_id={self.placeholder}"
        )
        params: list[object] = [tenant_id, project_id]
        if category is not None:
            query += f" AND category={self.placeholder}"
            params.append(category)
        if cost_account_id is not None:
            query += f" AND cost_account_id={self.placeholder}"
            params.append(cost_account_id)
        if activity_id is not None:
            query += f" AND activity_id={self.placeholder}"
            params.append(activity_id)
        if search is not None:
            query += (
                f" AND (LOWER(expense_id) LIKE {self.placeholder} "
                f"OR LOWER(name) LIKE {self.placeholder})"
            )
            needle = f"%{search.lower()}%"
            params.extend([needle, needle])
        query += " ORDER BY expense_id"
        result: list[StoredExpense] = []
        for row in self.connection.execute(query, tuple(params)).fetchall():
            expense = _row_to_expense(row, tenant_id, project_id)
            if expense is None:
                # P6-native rows outside the editable contract stay in
                # ``/p6/expenses``; they are not silently re-categorised here.
                continue
            result.append(StoredExpense(expense, int(row[13])))
        return tuple(result)

    def update_expense(
        self,
        expense: Expense,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredExpense:
        expense.validate()
        _validate_audit(actor_id, occurred_at)
        self._check_revision(expected_revision, "INVALID_EXPECTED_COST_REVISION")
        stored = self.get_expense(
            expense.tenant_id, expense.project_id, expense.expense_id
        )
        if stored.revision != expected_revision:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        if stored.revision >= MAX_SAFE_REVISION:
            raise CostExpenseRegisterError("COST_REVISION_EXHAUSTED")
        self._validate_links(expense)
        self._check_account(expense)
        next_revision = stored.revision + 1
        revision = self._project_revision(expense.tenant_id, expense.project_id)
        cursor = self.connection.execute(
            "UPDATE p6_expense SET name=?, category=?, activity_id=?, wbs_id=?, "
            "expense_date=?, planned_cost=?, actual_cost=?, remaining_cost=?, "
            "currency=?, note=?, cost_account_id=?, accrual_type=?, "
            "vendor=?, auto_compute_actuals=?, "
            "record_revision=?, project_revision=? "
            "WHERE tenant_id=? AND project_id=? AND expense_id=? "
            "AND record_revision=?"
            if self.dialect == "sqlite"
            else
            "UPDATE p6_expense SET name=%s, category=%s, activity_id=%s, wbs_id=%s, "
            "expense_date=%s, planned_cost=%s, actual_cost=%s, remaining_cost=%s, "
            "currency=%s, note=%s, cost_account_id=%s, accrual_type=%s, "
            "vendor=%s, auto_compute_actuals=%s, "
            "record_revision=%s, project_revision=%s "
            "WHERE tenant_id=%s AND project_id=%s AND expense_id=%s "
            "AND record_revision=%s",
            (
                expense.name,
                expense.category,
                expense.activity_id,
                expense.wbs_id,
                expense.expense_date,
                None if expense.planned_amount is None else str(expense.planned_amount),
                None if expense.actual_amount is None else str(expense.actual_amount),
                None if expense.remaining_amount is None else str(expense.remaining_amount),
                expense.currency,
                expense.note,
                expense.cost_account_id,
                expense.accrual_type,
                expense.vendor,
                int(expense.auto_compute_actuals),
                next_revision,
                revision,
                expense.tenant_id,
                expense.project_id,
                expense.expense_id,
                expected_revision,
            ),
        )
        if getattr(cursor, "rowcount", 1) == 0:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        self._audit(expense, next_revision, "updated", actor_id, occurred_at, "")
        return StoredExpense(expense, next_revision)

    def delete_expense(
        self,
        *,
        tenant_id: str,
        project_id: str,
        expense_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> None:
        _validate_audit(actor_id, occurred_at)
        self._check_revision(expected_revision, "INVALID_EXPECTED_COST_REVISION")
        stored = self.get_expense(tenant_id, project_id, expense_id)
        if stored.revision != expected_revision:
            raise CostRevisionConflict("COST_REVISION_CONFLICT")
        if stored.revision >= MAX_SAFE_REVISION:
            raise CostExpenseRegisterError("COST_REVISION_EXHAUSTED")
        self._audit(
            stored.expense,
            stored.revision + 1,
            "deleted",
            actor_id,
            occurred_at,
            reason,
        )
        self.connection.execute(
            "DELETE FROM p6_expense "
            f"WHERE tenant_id={self.placeholder} AND project_id={self.placeholder} "
            f"AND expense_id={self.placeholder} "
            f"AND record_revision={self.placeholder}",
            (tenant_id, project_id, expense_id, expected_revision),
        )

    def expense_history(
        self, tenant_id: str, project_id: str, expense_id: str
    ) -> tuple[CostAuditEvent, ...]:
        rows = self.connection.execute(
            "SELECT expense_id, revision, event_type, actor_id, occurred_at, reason "
            f"FROM p6_expense_audit WHERE tenant_id={self.placeholder} "
            f"AND project_id={self.placeholder} AND expense_id={self.placeholder} "
            "ORDER BY revision",
            (tenant_id, project_id, expense_id),
        ).fetchall()
        if not rows:
            raise KeyError("COST_AUDIT_NOT_FOUND")
        return tuple(
            CostAuditEvent(
                "expense",
                str(row[0]),
                int(row[1]),
                str(row[2]),
                str(row[3]),
                datetime.fromisoformat(str(row[4])),
                str(row[5]),
            )
            for row in rows
        )

    # -- helpers ----------------------------------------------------------
    def _project_revision(self, tenant_id: str, project_id: str) -> int:
        if self.revision_resolver is None:
            # A row stamped with a revision no reader asks for would be written
            # but invisible to ``/p6/expenses`` and Earned Value, so refuse
            # instead of defaulting to 0.
            raise CostExpenseRegisterError("COST_PROJECT_REVISION_UNRESOLVED")
        revision = self.revision_resolver(tenant_id, project_id)
        if (
            isinstance(revision, bool)
            or not isinstance(revision, int)
            or not 0 <= revision <= MAX_SAFE_REVISION
        ):
            raise CostExpenseRegisterError("INVALID_PROJECT_REVISION")
        return revision

    def _validate_links(self, expense: Expense) -> None:
        if expense.activity_id is not None and self.activity_exists is not None:
            if not self.activity_exists(
                expense.tenant_id, expense.project_id, expense.activity_id
            ):
                raise CostExpenseRegisterError("EXPENSE_ACTIVITY_NOT_FOUND")
        if expense.wbs_id is not None and self.wbs_exists is not None:
            if not self.wbs_exists(expense.tenant_id, expense.project_id, expense.wbs_id):
                raise CostExpenseRegisterError("EXPENSE_WBS_NOT_FOUND")

    def _check_account(self, expense: Expense) -> None:
        if expense.cost_account_id is None:
            return
        try:
            self.accounts.get_account(
                expense.tenant_id, expense.project_id, expense.cost_account_id
            )
        except KeyError as exc:
            raise CostExpenseRegisterError("COST_ACCOUNT_NOT_FOUND") from exc

    def _write_tuple(
        self,
        expense: Expense,
        *,
        revision: int,
        idempotency_key: str,
        fingerprint: str,
        record_revision: int,
    ) -> tuple[object, ...]:
        return (
            expense.tenant_id,
            expense.project_id,
            revision,
            expense.expense_id,
            expense.name,
            expense.category,
            expense.activity_id,
            expense.wbs_id,
            expense.expense_date,
            None if expense.planned_amount is None else str(expense.planned_amount),
            None if expense.actual_amount is None else str(expense.actual_amount),
            None if expense.remaining_amount is None else str(expense.remaining_amount),
            expense.currency,
            expense.note,
            expense.cost_account_id,
            expense.accrual_type,
            record_revision,
            idempotency_key,
            fingerprint,
            expense.vendor,
            int(expense.auto_compute_actuals),
        )

    def _audit(
        self,
        expense: Expense,
        revision: int,
        event_type: str,
        actor_id: str,
        occurred_at: datetime,
        reason: str,
    ) -> None:
        self.connection.execute(
            "INSERT INTO p6_expense_audit "
            "(tenant_id, project_id, expense_id, revision, event_type, actor_id, "
            "occurred_at, reason) VALUES (?,?,?,?,?,?,?,?)"
            if self.dialect == "sqlite"
            else
            "INSERT INTO p6_expense_audit "
            "(tenant_id, project_id, expense_id, revision, event_type, actor_id, "
            "occurred_at, reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                expense.tenant_id,
                expense.project_id,
                expense.expense_id,
                revision,
                event_type,
                actor_id,
                occurred_at.isoformat(),
                reason,
            ),
        )

    @staticmethod
    def _validate_key(idempotency_key: str) -> None:
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise CostExpenseRegisterError("INVALID_COST_IDEMPOTENCY_KEY")

    @staticmethod
    def _check_revision(expected_revision: object, code: str) -> None:
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
            raise CostExpenseRegisterError(code)
        if expected_revision < 1 or expected_revision > MAX_SAFE_REVISION:
            raise CostExpenseRegisterError(code)


def migrate_legacy_project_expenses(
    connection: Any,
    *,
    revision_resolver: Callable[[str, str], int] | None = None,
) -> LegacyExpenseMigration:
    """Copy ``project_expense`` rows into the authoritative register, once.

    Non-destructive: the legacy table and every row in it are left untouched so
    a rollback of the composition still sees the pre-migration data. An existing
    register row for the same ``(tenant, project, expense_id)`` is accepted only
    when every stored field matches; any disagreement is reported as a conflict
    before a single row is written, so the caller can abort the whole
    transaction.
    """

    tables = {
        str(row[0])
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if "project_expense" not in tables:
        return LegacyExpenseMigration(copied=0, already_present=0, source_table=None)

    rows = connection.execute(
        "SELECT expense_json, revision, idempotency_key, fingerprint "
        "FROM project_expense ORDER BY tenant_id, project_id, expense_id"
    ).fetchall()

    def revision_for(tenant_id: str, project_id: str) -> int:
        if revision_resolver is None:
            return 0
        return revision_resolver(tenant_id, project_id)

    prepared: list[tuple[Expense, str, str, int]] = []
    conflicts: list[str] = []
    already_present = 0
    for payload, legacy_revision, legacy_key, legacy_fingerprint in rows:
        data = json.loads(payload)
        amount = lambda key: (
            None if data.get(key) is None else Decimal(str(data.get(key)))
        )
        try:
            expense = Expense(
                tenant_id=str(data["tenant_id"]),
                project_id=str(data["project_id"]),
                expense_id=str(data["expense_id"]),
                name=str(data["name"]),
                category=str(data["category"]),
                currency=str(data["currency"]),
                activity_id=data.get("activity_id"),
                wbs_id=data.get("wbs_id"),
                cost_account_id=data.get("cost_account_id"),
                expense_date=data.get("expense_date"),
                accrual_type=data.get("accrual_type"),
                planned_amount=amount("planned_amount"),
                actual_amount=amount("actual_amount"),
                remaining_amount=amount("remaining_amount"),
                note=data.get("note"),
            )
            expense.validate()
        except (KeyError, TypeError, ValueError, ArithmeticError) as exc:
            raise LegacyExpenseConflict(
                f"LEGACY_EXPENSE_INVALID:{data.get('expense_id', '?')}"
            ) from exc
        existing = connection.execute(
            _SELECT + " FROM p6_expense WHERE tenant_id=? AND project_id=? "
            "AND expense_id=?",
            (expense.tenant_id, expense.project_id, expense.expense_id),
        ).fetchone()
        if existing is not None:
            mapped = _row_to_expense(
                existing, expense.tenant_id, expense.project_id
            )
            if mapped is None or _payload_signature(mapped) != _payload_signature(
                expense
            ):
                conflicts.append(
                    f"{expense.tenant_id}/{expense.project_id}/{expense.expense_id}"
                )
                continue
            already_present += 1
            continue
        key = (
            str(legacy_key)
            if isinstance(legacy_key, str) and legacy_key.strip()
            else f"legacy-cost:{expense.tenant_id}:{expense.project_id}:{expense.expense_id}"
        )
        fingerprint = (
            str(legacy_fingerprint)
            if isinstance(legacy_fingerprint, str) and legacy_fingerprint.strip()
            else _fingerprint(expense.as_dict())
        )
        prepared.append(
            (
                expense,
                key,
                fingerprint,
                int(legacy_revision) if legacy_revision is not None else 1,
            )
        )

    if conflicts:
        raise LegacyExpenseConflict(
            "LEGACY_EXPENSE_CONFLICT:" + ",".join(sorted(conflicts))
        )

    for expense, key, fingerprint, legacy_revision in prepared:
        connection.execute(
            "INSERT INTO p6_expense "
            "(tenant_id, project_id, project_revision, expense_id, name, category, "
            "activity_id, wbs_id, expense_date, planned_cost, actual_cost, "
            "remaining_cost, currency, note, cost_account_id, accrual_type, "
            "record_revision, idempotency_key, fingerprint) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                expense.tenant_id,
                expense.project_id,
                revision_for(expense.tenant_id, expense.project_id),
                expense.expense_id,
                expense.name,
                expense.category,
                expense.activity_id,
                expense.wbs_id,
                expense.expense_date,
                None if expense.planned_amount is None else str(expense.planned_amount),
                None if expense.actual_amount is None else str(expense.actual_amount),
                None if expense.remaining_amount is None else str(expense.remaining_amount),
                expense.currency,
                expense.note,
                expense.cost_account_id,
                expense.accrual_type,
                max(1, int(legacy_revision)),
                key,
                fingerprint,
            ),
        )
        # The legacy revision is kept on the register row; a matching audit
        # entry documents where the fact came from without inventing an actor.
        connection.execute(
            "INSERT INTO p6_expense_audit "
            "(tenant_id, project_id, expense_id, revision, event_type, actor_id, "
            "occurred_at, reason) VALUES (?,?,?,?,?,?,?,?)",
            (
                expense.tenant_id,
                expense.project_id,
                expense.expense_id,
                max(1, int(legacy_revision)),
                "migrated",
                "cost-migration",
                datetime.now().astimezone().isoformat(),
                "Copied from project_expense; legacy table retained",
            ),
        )
    return LegacyExpenseMigration(
        copied=len(prepared),
        already_present=already_present,
        source_table="project_expense",
    )


def _payload_signature(expense: Expense) -> tuple[object, ...]:
    return (
        expense.expense_id,
        expense.name,
        expense.category,
        expense.activity_id,
        expense.wbs_id,
        expense.cost_account_id,
        expense.expense_date,
        expense.accrual_type,
        None if expense.planned_amount is None else money_text(expense.planned_amount),
        None if expense.actual_amount is None else money_text(expense.actual_amount),
        None if expense.remaining_amount is None else money_text(expense.remaining_amount),
        expense.currency,
        expense.note,
    )


__all__ = [
    "CostExpenseRegisterError",
    "LegacyExpenseConflict",
    "LegacyExpenseMigration",
    "P6ExpenseCostStore",
    "initialize_cost_expense_schema",
    "sql_link_predicate",
    "migrate_legacy_project_expenses",
]