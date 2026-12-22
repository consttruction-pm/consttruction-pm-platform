from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from .api_errors import (
    APIError,
    authorization_error,
    conflict_error,
    validation_error,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
)
from .cost_persistence import (
    CostAccount,
    CostAuditEvent,
    CostIdempotencyReuse,
    CostPersistenceError,
    CostRevisionConflict,
    CostStore,
    Expense,
    StoredCostAccount,
    StoredExpense,
)


class CostAuthorizationError(ValueError):
    pass


@dataclass(frozen=True)
class CurrencyExpenseSummary:
    currency: str
    planned_amount: Decimal
    actual_amount: Decimal
    remaining_amount: Decimal
    expense_count: int


@dataclass(frozen=True)
class CostApplicationService:
    """Authorization and derived-value boundary over stored cost facts."""

    store: CostStore
    authorization_policy: AuthorizationPolicy
    transaction_manager: object

    # -- reads ------------------------------------------------------------
    def list_accounts(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> tuple[StoredCostAccount, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.list_accounts(tenant_id, project_id)

    def read_account(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        context: AuthorizationContext,
    ) -> StoredCostAccount:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.get_account(tenant_id, project_id, account_id)

    def account_history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        context: AuthorizationContext,
    ) -> tuple[CostAuditEvent, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.account_history(tenant_id, project_id, account_id)

    def list_expenses(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        category: str | None = None,
        cost_account_id: str | None = None,
        activity_id: str | None = None,
        search: str | None = None,
    ) -> tuple[StoredExpense, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.list_expenses(
            tenant_id,
            project_id,
            category=category,
            cost_account_id=cost_account_id,
            activity_id=activity_id,
            search=search,
        )

    def read_expense(
        self,
        *,
        tenant_id: str,
        project_id: str,
        expense_id: str,
        context: AuthorizationContext,
    ) -> StoredExpense:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.get_expense(tenant_id, project_id, expense_id)

    def expense_history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        expense_id: str,
        context: AuthorizationContext,
    ) -> tuple[CostAuditEvent, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.expense_history(tenant_id, project_id, expense_id)

    def summary(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> tuple[CurrencyExpenseSummary, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        grouped: dict[str, dict[str, Decimal | int]] = {}
        for stored in self.store.list_expenses(tenant_id, project_id):
            expense = stored.expense
            bucket = grouped.setdefault(
                expense.currency,
                {
                    "planned": Decimal("0"),
                    "actual": Decimal("0"),
                    "remaining": Decimal("0"),
                    "count": 0,
                },
            )
            bucket["planned"] = bucket["planned"] + (expense.planned_amount or Decimal("0"))
            bucket["actual"] = bucket["actual"] + (expense.actual_amount or Decimal("0"))
            bucket["remaining"] = bucket["remaining"] + (
                expense.remaining_amount or Decimal("0")
            )
            bucket["count"] = int(bucket["count"]) + 1
        return tuple(
            CurrencyExpenseSummary(
                currency=currency,
                planned_amount=grouped[currency]["planned"],  # type: ignore[arg-type]
                actual_amount=grouped[currency]["actual"],  # type: ignore[arg-type]
                remaining_amount=grouped[currency]["remaining"],  # type: ignore[arg-type]
                expense_count=int(grouped[currency]["count"]),
            )
            for currency in sorted(grouped)
        )

    # -- account writes ---------------------------------------------------
    def create_account(
        self,
        account: CostAccount,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredCostAccount:
        self._authorize_write(account.tenant_id, account.project_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.create_account(
                account,
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def update_account(
        self,
        account: CostAccount,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredCostAccount:
        self._authorize_write(account.tenant_id, account.project_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.update_account(
                account,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def account_usage(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        context: AuthorizationContext,
        project_default_account_id: str | None = None,
    ) -> dict[str, object]:
        """The counts behind Help's "Cost Account in Use" dialog (:13975-13976).

        Read permission, not write: the dialog is shown while the user still has to choose between
        "Select Replacement Account" and "Delete Account(s)", so a Viewer has to be able to see why the
        account cannot simply go.
        """

        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        stored = self.store.get_account(tenant_id, project_id, account_id)
        usage: dict[str, object] = dict(
            self.store.account_usage(tenant_id, project_id, account_id)
        )
        usage["account_id"] = account_id
        usage["in_use"] = bool(
            usage["activities"] or usage["expenses"] or usage["budget_lines"]
        )
        usage["is_project_default"] = project_default_account_id == account_id
        # The register carries its own single Default marker, which is a different row from the project
        # record's pointer. Help describes one "project default cost account" (:30165-30166,
        # :39969-39970), so the dialog has to say which half it is: the marker merges with the account
        # (cost_account_take_default), the pointer is refused and moved on the Defaults page.
        usage["is_register_default"] = bool(stored.account.is_default)
        return usage

    def merge_account(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        replacement_account_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
        project_default_account_id: str | None = None,
    ) -> dict[str, object]:
        """Help's "Select Replacement Account" branch, then the delete.

        The dialog is Help's, including the default case: :30165-30166 shows it for an account that "has
        current activity assignments or is a project's default cost account", and :36004-36013 is the matching
        dictionary entry - the "Select Replacement Cost Account dialog box" is used "when you want to delete a
        cost account that is the project default cost account or has activity assignments", where "Select:
        Reassigns the deleted cost account's assignments to the selected cost account". CUBI splits that
        case by which register holds the pointer. The cost register's own Default marker moves with the
        merge (``cost_account_take_default``), because that column belongs to this transaction and
        ``set_default_account`` already rewrites it in one go. The project record's
        ``default_cost_account_id`` is still refused here rather than rewritten: it lives on the project
        register and is guarded by that register's own expected revision
        (``application/project_lifecycle.py:941-947,1275-1289``), and this unit does not write another
        register's row from the cost transaction. Help moves that pointer on the Defaults page
        (:14021-14026, and :35749 clears it), so the dialog answers the case with the Defaults-page note:
        CUBI retires a project default in two steps rather than dropping the pointer in secret, which is
        the one deliberate deviation from :30169-30170.
        """

        if not str(replacement_account_id or "").strip():
            raise ValueError("COST_ACCOUNT_REPLACEMENT_REQUIRED")
        if project_default_account_id == account_id:
            raise ValueError("COST_ACCOUNT_IS_PROJECT_DEFAULT")
        self._authorize_write(tenant_id, project_id, context, actor_id)
        with self.transaction_manager.transaction():
            moved = self.store.delete_account(
                tenant_id=tenant_id,
                project_id=project_id,
                account_id=account_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                reason=reason,
                replacement_account_id=replacement_account_id,
            )
            return {
                "merged_account_id": account_id,
                "replacement_account_id": replacement_account_id,
                "moved": dict(moved or {}),
                "accounts": self.store.list_accounts(tenant_id, project_id),
            }

    def delete_account(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
        project_default_account_id: str | None = None,
    ) -> None:
        if project_default_account_id == account_id:
            # The same reason the merge refuses it: ``default_cost_account_id`` is a row of the project
            # register, so a delete that succeeded here would leave the project pointing at an account no
            # cost register has any more - and the account list could not offer it back to the user.
            raise ValueError("COST_ACCOUNT_IS_PROJECT_DEFAULT")
        self._authorize_write(tenant_id, project_id, context, actor_id)
        with self.transaction_manager.transaction():
            self.store.delete_account(
                tenant_id=tenant_id,
                project_id=project_id,
                account_id=account_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                reason=reason,
            )

    def set_default_account(
        self,
        *,
        tenant_id: str,
        project_id: str,
        account_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> tuple[StoredCostAccount, ...]:
        self._authorize_write(tenant_id, project_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.set_default_account(
                tenant_id=tenant_id,
                project_id=project_id,
                account_id=account_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def copy_account(
        self,
        *,
        tenant_id: str,
        project_id: str,
        source_account_id: str,
        account_id: str,
        name: str,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredCostAccount:
        self._authorize_write(tenant_id, project_id, context, actor_id)
        with self.transaction_manager.transaction():
            source = self.store.get_account(tenant_id, project_id, source_account_id)
            copy = CostAccount(
                tenant_id=tenant_id,
                project_id=project_id,
                account_id=account_id,
                name=name,
                parent_account_id=source.account.parent_account_id,
                description=source.account.description,
                is_default=False,
            )
            return self.store.create_account(
                copy,
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    # -- expense writes ---------------------------------------------------
    def _project_default_account(
        self, expense: Expense, project_default_account_id: str
    ) -> Expense:
        """Help: "You can specify a project's default cost account. This cost account will be used
        for resource assignments to activities and project expenses in the open project"
        (``pages.txt:14019-14020``), and the note under it, "The default cost account is only used for new
        resource assignments to activities and new project expenses. Changing this setting does not affect
        existing resource assignments to activities or existing project expenses" (``:14030-14032``). So the
        pointer is read at the moment the row is created and is never followed afterwards - which is the same
        reason unit 15b refuses to move it from a cost write.

        The pointer names a row of the project record and CUBI validates it against the P6 cost-account master
        (``application/project_lifecycle.py:1275-1289`` -> ``p6_cost_account_repository.py:144-158``), not
        against this register, so it can hold an id the Expenses register has never had. Such an expense is
        created with no cost account rather than an unattributable one: the store refuses an unknown
        ``cost_account_id`` on the way in (``cost_expense_store.py:758``), and creating a register row just to
        satisfy another register's pointer would invent an account nobody added to this list.
        """
        requested = (project_default_account_id or "").strip()
        if (expense.cost_account_id or "").strip() or not requested:
            return expense
        try:
            self.store.get_account(expense.tenant_id, expense.project_id, requested)
        except KeyError:
            return expense
        return replace(expense, cost_account_id=requested)

    def create_expense(
        self,
        expense: Expense,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        project_default_account_id: str = "",
    ) -> StoredExpense:
        self._authorize_write(expense.tenant_id, expense.project_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.create_expense(
                self._project_default_account(expense, project_default_account_id),
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def update_expense(
        self,
        expense: Expense,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredExpense:
        self._authorize_write(expense.tenant_id, expense.project_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.update_expense(
                expense,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def delete_expense(
        self,
        *,
        tenant_id: str,
        project_id: str,
        expense_id: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> None:
        self._authorize_write(tenant_id, project_id, context, actor_id)
        with self.transaction_manager.transaction():
            self.store.delete_expense(
                tenant_id=tenant_id,
                project_id=project_id,
                expense_id=expense_id,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                reason=reason,
            )

    # -- helpers ----------------------------------------------------------
    def _check(
        self,
        context: AuthorizationContext,
        tenant_id: str,
        project_id: str,
        permission: Permission,
    ) -> None:
        if tenant_id != context.tenant_id or project_id != context.project_id:
            raise CostAuthorizationError("COST_CROSS_SCOPE_ACCESS")
        if not self.authorization_policy.is_allowed(context, permission):
            raise CostAuthorizationError("COST_PERMISSION_DENIED")

    def _authorize_write(
        self,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        actor_id: str,
    ) -> None:
        if actor_id != context.user_id:
            raise CostAuthorizationError("COST_ACTOR_MISMATCH")
        self._check(context, tenant_id, project_id, Permission.PROJECT_WRITE)

    @staticmethod
    def error_dto(exc: Exception) -> APIError:
        if isinstance(exc, KeyError):
            code = str(exc.args[0]) if exc.args else "COST_NOT_FOUND"
            return validation_error(code, code)
        if isinstance(exc, CostRevisionConflict):
            return conflict_error("COST_REVISION_CONFLICT", str(exc), retryable=True)
        if isinstance(exc, CostIdempotencyReuse):
            return conflict_error("COST_IDEMPOTENCY_KEY_REUSE", str(exc))
        if isinstance(exc, CostAuthorizationError):
            return authorization_error(str(exc), str(exc))
        if isinstance(exc, CostPersistenceError):
            return validation_error(str(exc), str(exc))
        if isinstance(exc, ValueError):
            code = str(exc) or type(exc).__name__
            if code.endswith("_ALREADY_EXISTS") or code in {
                "COST_ACCOUNT_HAS_CHILDREN",
                "COST_ACCOUNT_IN_USE",
                # Not a malformed request: the account is the project default, and Help moves that
                # pointer on the Defaults page rather than through Del./Merge.
                "COST_ACCOUNT_IS_PROJECT_DEFAULT",
            }:
                return conflict_error(code, code)
            return validation_error(code, code)
        return validation_error(type(exc).__name__, str(exc))
