from __future__ import annotations

from dataclasses import dataclass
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
from .budget_persistence import (
    BudgetAuditEvent,
    BudgetChange,
    BudgetIdempotencyReuse,
    BudgetLine,
    BudgetRevisionConflict,
    BudgetStore,
    FundingSource,
    SpendingPlanEntry,
    StoredBudgetChange,
    StoredBudgetLine,
    StoredFundingSource,
    spending_plan_window,
)


@dataclass(frozen=True)
class SpendingPlanMonth:
    """One column of the Spending Plan tab, read back as Help's grid shows it.

    ``revision`` 0 means the cell was never typed, which Help renders as a blank column rather
    than a zero; the two are the same to every sum on the tab (:39676, :39681), but they are not
    the same to the reader, so the distinction is carried to the client instead of being
    collapsed here.
    """

    month: str
    spending_amount: Decimal | None
    benefit_amount: Decimal | None
    revision: int


class BudgetAuthorizationError(ValueError):
    pass


@dataclass(frozen=True)
class CurrencyBudgetSummary:
    """The Budget Summary tab of Project Details, per currency.

    ``pages.txt:39663-39682`` (printed p. 13 of 79) lists the tab's fields and states each as one
    equation over the Budget Log and Spending Plan tabs. Five of them are arithmetic on rows this
    store holds, so they are computed here:

    * Current Budget - "Original budget plus approved budgets" (:39668).
    * Current Variance - "Current budget minus the total spending plan" (:39673).
    * Total Spending Plan - "Sum of the monthly spending plan" (:39676).
    * Total Benefit Plan - "Sum of the monthly benefit plan" (:39681).
    * Proposed Budget - the original plus approved and pending, kept as the two separate sums
      ``approved_changes`` and ``pending_changes`` (:39649).

    The remaining four are ``None``, and the reason is one fact: every one of them is stated
    against a *tally*, and Help defines a tally as the rollup of the projects below a selected
    EPS node - "Spending Plan Tally: When an EPS node is selected, this field contains summarized
    spending information from the projects below it" (:42226-42227). CUBI has no EPS hierarchy to
    summarize: "CUBI replaces the P6 EPS classification with a Business Domain. It is a persisted
    project attribute, so the Projects register groups real records rather than deriving a
    hierarchy from names" (``application/project_lifecycle.py:87-91``). So ``distributed_current_budget``
    (:39670, "Sum of current budget values" of the nodes below), ``unallocated_budget`` (:39669),
    ``total_spending_plan_tally`` (:39678) and the two fields derived from a tally -
    ``undistributed_current_variance`` (:39677) and ``benefit_variance`` (:42234-42235), together
    with ``total_benefit_plan_tally`` (:39682) - are reported as null rather than as zero. Zero
    would be a figure the tab never had: it would read as "nothing is unallocated" on a project
    whose children were simply never summed.
    """

    currency: str
    original_budget: Decimal
    approved_changes: Decimal
    current_budget: Decimal
    pending_changes: Decimal
    funding: Decimal
    funding_balance: Decimal
    total_spending_plan: Decimal = Decimal("0.00")
    total_benefit_plan: Decimal = Decimal("0.00")
    current_variance: Decimal = Decimal("0.00")
    distributed_current_budget: Decimal | None = None
    unallocated_budget: Decimal | None = None
    total_spending_plan_tally: Decimal | None = None
    undistributed_current_variance: Decimal | None = None
    total_benefit_plan_tally: Decimal | None = None
    benefit_variance: Decimal | None = None


@dataclass(frozen=True)
class BudgetApplicationService:
    """Authorization and derived-value boundary over stored budget facts."""

    store: BudgetStore
    authorization_policy: AuthorizationPolicy
    transaction_manager: object
    approver_roles: frozenset[str] = frozenset({"project_admin"})

    # -- reads ------------------------------------------------------------
    def list_lines(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        currency: str | None = None,
        cost_account_id: str | None = None,
        search: str | None = None,
    ) -> tuple[StoredBudgetLine, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.list_lines(
            tenant_id,
            project_id,
            currency=currency,
            cost_account_id=cost_account_id,
            search=search,
        )

    def read_line(
        self, *, tenant_id: str, project_id: str, budget_line_id: str, context: AuthorizationContext
    ) -> StoredBudgetLine:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.get_line(tenant_id, project_id, budget_line_id)

    def list_changes(
        self,
        *,
        tenant_id: str,
        project_id: str,
        budget_line_id: str,
        context: AuthorizationContext,
    ) -> tuple[StoredBudgetChange, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        self.store.get_line(tenant_id, project_id, budget_line_id)
        return self.store.list_changes(tenant_id, project_id, budget_line_id)

    def list_funding(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> tuple[StoredFundingSource, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.list_funding(tenant_id, project_id)

    def line_history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        budget_line_id: str,
        context: AuthorizationContext,
    ) -> tuple[BudgetAuditEvent, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.line_history(tenant_id, project_id, budget_line_id)

    def summary(
        self, *, tenant_id: str, project_id: str, context: AuthorizationContext
    ) -> tuple[CurrencyBudgetSummary, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        lines = self.store.list_lines(tenant_id, project_id)
        grouped: dict[str, dict[str, Decimal]] = {}
        for stored in lines:
            bucket = grouped.setdefault(
                stored.line.currency,
                {
                    "original": Decimal("0"),
                    "approved": Decimal("0"),
                    "pending": Decimal("0"),
                    "funding": Decimal("0"),
                },
            )
            bucket["original"] += stored.line.original_amount
            for change in self.store.list_changes(
                tenant_id, project_id, stored.line.budget_line_id
            ):
                if change.change.status == "approved":
                    bucket["approved"] += change.change.amount
                elif change.change.status == "pending":
                    bucket["pending"] += change.change.amount
        for funding in self.store.list_funding(tenant_id, project_id):
            bucket = grouped.setdefault(
                funding.funding.currency,
                {
                    "original": Decimal("0"),
                    "approved": Decimal("0"),
                    "pending": Decimal("0"),
                    "funding": Decimal("0"),
                },
            )
            bucket["funding"] += funding.funding.amount
        spending: dict[str, dict[str, Decimal]] = {}
        for stored in self.store.list_spending(tenant_id, project_id):
            totals = spending.setdefault(
                stored.entry.currency, {"spending": Decimal("0"), "benefit": Decimal("0")}
            )
            totals["spending"] += stored.entry.spending_amount
            totals["benefit"] += stored.entry.benefit_amount
        rows = []
        for currency in sorted(set(grouped) | set(spending)):
            bucket = grouped.get(
                currency,
                {
                    "original": Decimal("0"),
                    "approved": Decimal("0"),
                    "pending": Decimal("0"),
                    "funding": Decimal("0"),
                },
            )
            totals = spending.get(currency, {"spending": Decimal("0"), "benefit": Decimal("0")})
            current = bucket["original"] + bucket["approved"]
            rows.append(
                CurrencyBudgetSummary(
                    currency=currency,
                    original_budget=bucket["original"],
                    approved_changes=bucket["approved"],
                    current_budget=current,
                    pending_changes=bucket["pending"],
                    funding=bucket["funding"],
                    funding_balance=current - bucket["funding"],
                    # "Total Spending Plan: Sum of the monthly spending plan" and
                    # "Current Variance: Current budget minus the total spending plan"
                    # (pages.txt:39676 and :39673). Both are sums of stored cells, so a project
                    # with no spending plan typed reads 0.00 and a zero variance, which is what
                    # an empty tab adds up to.
                    total_spending_plan=totals["spending"],
                    total_benefit_plan=totals["benefit"],
                    current_variance=current - totals["spending"],
                )
            )
        return tuple(rows)

    # -- spending plan ----------------------------------------------------
    def spending_plan(
        self,
        *,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        project_start_date: str | None,
        currency: str,
    ) -> tuple[SpendingPlanMonth, ...]:
        """Help's fifty-two monthly columns, filled with what is stored.

        The grid is returned even when nothing has been typed, because the tab is defined by its
        columns - "Date: Shows spending information by month for the project" (:42223) - and a
        client that has to invent the columns cannot show the range Help anchors on the project
        start date.
        """
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        months = spending_plan_window(project_start_date)
        stored = {
            stored.entry.month: stored
            for stored in self.store.list_spending(tenant_id, project_id, currency=currency)
        }
        return tuple(
            (
                SpendingPlanMonth(
                    month=month,
                    spending_amount=stored[month].entry.spending_amount,
                    benefit_amount=stored[month].entry.benefit_amount,
                    revision=stored[month].revision,
                )
                if month in stored
                else SpendingPlanMonth(
                    month=month, spending_amount=None, benefit_amount=None, revision=0
                )
            )
            for month in months
        )

    def set_spending(
        self,
        *,
        entry: SpendingPlanEntry,
        expected_revision: int,
        project_start_date: str | None,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> SpendingPlanMonth:
        """Type one monthly cell pair of the tab, inside Help's window only.

        Two bounds come from Help rather than from preference. The month has to be one of the
        tab's columns (:42223-42224), and the currency has to be one this project already spends
        in - the tab records "monthly spending of budgeted funds" (:14373-14375), so a plan in a
        currency no budget line or funding source carries would be a figure with nothing to be
        spent against.
        """
        self._authorize_write(entry.tenant_id, entry.project_id, context, actor_id)
        months = spending_plan_window(project_start_date)
        if entry.month not in months:
            raise ValueError("SPENDING_PLAN_MONTH_OUTSIDE_HELP_WINDOW")
        known = {
            stored.line.currency for stored in self.store.list_lines(entry.tenant_id, entry.project_id)
        } | {
            funding.funding.currency for funding in self.store.list_funding(entry.tenant_id, entry.project_id)
        }
        if entry.currency not in known:
            raise ValueError("SPENDING_PLAN_CURRENCY_UNKNOWN")
        with self.transaction_manager.transaction():
            stored = self.store.put_spending(
                entry,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                audit_reason=audit_reason,
            )
        return SpendingPlanMonth(
            month=stored.entry.month,
            spending_amount=stored.entry.spending_amount,
            benefit_amount=stored.entry.benefit_amount,
            revision=stored.revision,
        )

    def spending_history(
        self,
        *,
        tenant_id: str,
        project_id: str,
        currency: str,
        month: str,
        context: AuthorizationContext,
    ) -> tuple[BudgetAuditEvent, ...]:
        self._check(context, tenant_id, project_id, Permission.PROJECT_READ)
        return self.store.spending_history(tenant_id, project_id, currency, month)


    # -- writes -----------------------------------------------------------
    def create_line(
        self,
        line: BudgetLine,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredBudgetLine:
        self._authorize_write(line.tenant_id, line.project_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.persist_line(
                line,
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def update_line(
        self,
        line: BudgetLine,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> StoredBudgetLine:
        self._authorize_write(line.tenant_id, line.project_id, context, actor_id)
        with self.transaction_manager.transaction():
            current = self.store.get_line(
                line.tenant_id, line.project_id, line.budget_line_id
            )
            if current.line.currency != line.currency and self.store.list_changes(
                line.tenant_id, line.project_id, line.budget_line_id
            ):
                # Changes are denominated in the line currency. Re-denominating
                # a line with recorded changes would silently restate them.
                raise ValueError("BUDGET_CURRENCY_LOCKED_BY_CHANGES")
            return self.store.update_line(
                line,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                audit_reason=audit_reason,
            )

    def create_change(
        self,
        change: BudgetChange,
        *,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredBudgetChange:
        self._authorize_write(change.tenant_id, change.project_id, context, actor_id)
        if change.status != "pending":
            raise ValueError("BUDGET_CHANGE_MUST_START_PENDING")
        with self.transaction_manager.transaction():
            return self.store.create_change(
                change, actor_id=actor_id, occurred_at=occurred_at
            )

    def transition_change(
        self,
        *,
        tenant_id: str,
        project_id: str,
        change_id: str,
        status: str,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        reason: str = "",
    ) -> StoredBudgetChange:
        self._authorize_write(tenant_id, project_id, context, actor_id)
        if not (self.approver_roles & frozenset(context.roles)):
            raise BudgetAuthorizationError("BUDGET_APPROVAL_REQUIRES_ADMIN")
        if status not in ("approved", "rejected"):
            raise ValueError("INVALID_BUDGET_CHANGE_STATUS")
        with self.transaction_manager.transaction():
            return self.store.transition_change(
                tenant_id=tenant_id,
                project_id=project_id,
                change_id=change_id,
                status=status,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                reason=reason,
            )

    def create_funding(
        self,
        funding: FundingSource,
        *,
        idempotency_key: str,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredFundingSource:
        self._authorize_write(funding.tenant_id, funding.project_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.persist_funding(
                funding,
                idempotency_key=idempotency_key,
                actor_id=actor_id,
                occurred_at=occurred_at,
            )

    def update_funding(
        self,
        funding: FundingSource,
        *,
        expected_revision: int,
        context: AuthorizationContext,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> StoredFundingSource:
        self._authorize_write(funding.tenant_id, funding.project_id, context, actor_id)
        with self.transaction_manager.transaction():
            return self.store.update_funding(
                funding,
                expected_revision=expected_revision,
                actor_id=actor_id,
                occurred_at=occurred_at,
                audit_reason=audit_reason,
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
            raise BudgetAuthorizationError("BUDGET_CROSS_SCOPE_ACCESS")
        if not self.authorization_policy.is_allowed(context, permission):
            raise BudgetAuthorizationError("BUDGET_PERMISSION_DENIED")

    def _authorize_write(
        self,
        tenant_id: str,
        project_id: str,
        context: AuthorizationContext,
        actor_id: str,
    ) -> None:
        if actor_id != context.user_id:
            raise BudgetAuthorizationError("BUDGET_ACTOR_MISMATCH")
        self._check(context, tenant_id, project_id, Permission.PROJECT_WRITE)

    @staticmethod
    def error_dto(exc: Exception) -> APIError:
        if isinstance(exc, KeyError):
            code = str(exc.args[0]) if exc.args else "BUDGET_LINE_NOT_FOUND"
            return validation_error(code, code)
        if isinstance(exc, BudgetRevisionConflict):
            return conflict_error("BUDGET_REVISION_CONFLICT", str(exc), retryable=True)
        if isinstance(exc, BudgetIdempotencyReuse):
            return conflict_error("BUDGET_IDEMPOTENCY_KEY_REUSE", str(exc))
        if isinstance(exc, BudgetAuthorizationError):
            return authorization_error(str(exc), str(exc))
        if isinstance(exc, ValueError):
            code = str(exc) or type(exc).__name__
            if code.endswith("_ALREADY_EXISTS"):
                return conflict_error(code, code)
            return validation_error(code, code)
        return validation_error(type(exc).__name__, str(exc))
