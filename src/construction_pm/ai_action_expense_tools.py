"""Expense writes as assistant proposals, over the canonical cost register.

The owner's ruling for this line was conditional: proceed with the expense writes only if Version 26
Help covers the write path *and* the seam is served, otherwise record the gap. Both halves are now
measured, so this module exists instead of a gap entry.

Help covers the write path. The engineering guide's chapter *Adding Expenses and Entering Cost
Information for Activities* prints the create procedure with its inputs named (``add expenses`` on
printed p.56 of 68, the Activities-window procedure on p.57, the accrual and category pages on p.58,
the cost page on p.59) and two delete procedures on p.59-60; the *Expenses tab - Activity Details*
reference page (printed p.24 of 79) prints the columns the tab edits plus its own "Add: Adds an
expense to the selected activity." and "Delete: Deletes the selected expense." The audit tables below
carry each of those sentences verbatim and say, per field, whether the printed procedure names it.

The seam is served. Every composition that mounts ``cost.read`` already holds a
:class:`construction_pm.cost_api.CostAPI` -- the connector at ``mcp_server_cli.py:200-208``,
production at ``deployment/production_runtime.py:1157-1176``, preview at
``preview/runtime.py:798-799`` and ``:2544`` -- and that object exposes ``create_expense``
(``cost_api.py:336``), ``update_expense`` (``:360``) and ``delete_expense`` (``:382``), the same three
routes the browser's Expenses tab posts to
(``http/project_lifecycle_routes.py:6479``, ``:6504``, ``:6515``). No second cost engine is written
here and no rule is restated: the payload is shaped into an ``Expense`` and the register's own
validation, idempotency and revision answers are returned as the refusal codes they carry.

What this module deliberately does *not* claim:

* It does not apply the project's default cost account. Help documents that pointer on the project's
  Defaults page (printed p.62 of 68) and the browser reads it off the project record at the insert
  (``http/project_lifecycle_routes.py:6248-6261``, passed at ``:6495``). No cost route exposes the
  project record, so the assistant passes ``project_default_account_id=""`` and the envelope says so
  rather than silently answering with a row the window would have completed.
* It is not one store's behaviour. Production and preview write through ``P6ExpenseCostStore``, which
  validates the activity and WBS links (``cost_expense_store.py:740-748``) and stamps a project
  revision (``:725-738``); the connector's ``SQLiteCostStore`` checks only that a named cost account
  exists (``cost_persistence.py:1140-1146``). The codes below are the ones both agree on.
* ``expense.update`` accepts no reason. Both stores journal an update with an empty reason
  (``cost_persistence.py:1083``, ``cost_expense_store.py:662``), so a reason the assistant invented
  would have nowhere to be stored. Only the delete audit row carries one
  (``cost_persistence.py:1104``, ``cost_expense_store.py:683-690``).
* A second service writes the same table. ``IMMUTABLE_EXPENSE`` and its project-revision-keyed POST
  path (``http/project_lifecycle_routes.py:9365+``, ``p6_expense_repository.py``) is the P6-native
  surface; this unit does not touch it, and an expense it created is patched here only if the
  register can read it back.

Nothing in this file writes to the database at build time, and no tool in it executes a mutation:
each returns a proposal, and the register is only reached when a human approves it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Callable, Mapping

from .ai_action_activity_tools import AIActionExecutionIdempotencyStore
from .ai_action_boundary import AIActionProposal
from .ai_action_runtime import (
    AIActionRuntimeContext,
    AIActionRuntimeError,
    AIActionToolDefinition,
)
from .application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    Permission,
    ProjectAccessResolver,
)
from .backend_p0.models import BackendScope
from .cost_api import COST_API_VERSION, CostAPI
from .cost_persistence import (
    ACCRUAL_TYPES,
    EXPENSE_CATEGORIES,
    CostPersistenceError,
    Expense,
    money_text,
    parse_cost_amount,
)

EXPENSE_TOOL_NAMES = ("expense.create", "expense.update", "expense.delete")

#: Mirrors ``RISK_WRITE_CONTRACT_VERSION``: an answer carrying a different version is not this
#: module's shape, and a consumer that has seen one can tell whether a stored answer predates it.
EXPENSE_WRITE_CONTRACT_VERSION = "ai-expense-write.v1"

#: The fields a create may name, which are exactly the ``Expense`` record's own
#: (``cost_persistence.py:121-139``) less the tenant and project the session supplies.
#: ``at_completion_amount`` is absent because the register derives it on read
#: (``cost_api.py:492-494``), and a proposal that asserted it could contradict its own equation
#: ("At Completion Cost = Remaining Cost + Actual Cost", printed p.24 of 79).
EXPENSE_CREATE_FIELDS = (
    "expense_id", "name", "category", "currency", "activity_id", "wbs_id", "cost_account_id",
    "expense_date", "accrual_type", "planned_amount", "actual_amount", "remaining_amount",
    "note", "vendor", "auto_compute_actuals",
)

#: ``expense_id`` is the row's identity, not a patchable field, so the patch vocabulary starts
#: after it -- the same split the risk family makes with ``RISK_PATCH_FIELDS``.
EXPENSE_PATCH_FIELDS = EXPENSE_CREATE_FIELDS[1:]

#: Help's create procedure opens by selecting the activity ("Select the activity to which you want
#: to assign the expense, then click the Select button.", printed p.56 of 68) and an accrual type is
#: defined against that activity's dates (p.58), so this gate is deliberately stricter than the row:
#: ``Expense`` leaves ``activity_id`` optional (``cost_persistence.py:128``) because imported P6 rows
#: can be unassigned and ``cost.read`` shows them, but the assistant adds no new orphan.
EXPENSE_CREATE_REQUIRED = ("expense_id", "name", "category", "currency", "activity_id")

#: What an update may name: the patch vocabulary plus the row's identity and the revision it was
#: read at. No ``reason`` -- see the module docstring.
EXPENSE_UPDATE_FIELDS = ("expense_id", "expected_revision") + EXPENSE_PATCH_FIELDS

#: What a delete may name. Identity, revision, and the note the register journals with the deletion.
EXPENSE_DELETE_FIELDS = ("expense_id", "expected_revision", "reason")

EXPENSE_TEXT_FIELDS = (
    "expense_id", "name", "category", "currency", "activity_id", "wbs_id", "cost_account_id",
    "expense_date", "accrual_type", "note", "vendor",
)

#: Money travels as text. ``ai_action_runtime.py:582-592`` JSON-serializes whatever ``validate_payload``
#: returns, and a ``Decimal`` is not JSON-safe, so the register's own ``money_text``
#: (``cost_persistence.py:64-65``) is the payload form and ``execute`` re-reads it as a ``Decimal``.
EXPENSE_MONEY_FIELDS = ("planned_amount", "actual_amount", "remaining_amount")

#: ``f"{value:.2f}"`` of a value ``parse_cost_amount`` accepted, so the shape is fixed at two decimals
#: and no exponent. The sign is excluded here because ``parse_cost_amount`` refuses a negative one
#: for an expense (``allow_negative`` defaults to False, ``cost_persistence.py:59-60``).
MONEY_TEXT_PATTERN = r"^\d+\.\d{2}$"

#: ``_CURRENCY_RE`` and ``parse_cost_date`` (``cost_persistence.py:22``, ``:68-75``) -- quoted as
#: patterns for the schema, never re-implemented here.
EXPENSE_CURRENCY_PATTERN = r"^[A-Z]{3}$"
EXPENSE_DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"

#: The refusal codes this surface can answer, read off the two stores rather than invented. A
#: proposal that trips one is refused with the register's own code, so an assistant answer and the
#: Expenses tab say the same thing about the same row.
EXPENSE_REGISTER_CODES = (
    "EXPENSE_ALREADY_EXISTS",
    "EXPENSE_NOT_FOUND",
    "COST_REVISION_CONFLICT",
    "COST_IDEMPOTENCY_KEY_REUSE",
    "COST_REVISION_EXHAUSTED",
    "COST_AUDIT_NOT_FOUND",
    "EXPENSE_ACTIVITY_NOT_FOUND",
    "EXPENSE_WBS_NOT_FOUND",
    "COST_ACCOUNT_NOT_FOUND",
)

#: The patch properties, declared once and shared by both schemas so the create and update tools
#: cannot describe the same field two ways. ``expense_id`` is absent because it is the row's identity:
#: the create schema adds it, the update schema adds it alongside ``expected_revision``.
EXPENSE_PATCH_PROPERTIES: dict[str, dict[str, object]] = {
    "name": {"type": "string", "minLength": 1},
    "category": {"type": "string", "enum": list(EXPENSE_CATEGORIES)},
    "currency": {"type": "string", "pattern": EXPENSE_CURRENCY_PATTERN},
    "activity_id": {"type": "string", "minLength": 1},
    "wbs_id": {"type": "string", "minLength": 1},
    "cost_account_id": {"type": "string", "minLength": 1},
    "expense_date": {"type": "string", "pattern": EXPENSE_DATE_PATTERN},
    "accrual_type": {"type": "string", "enum": list(ACCRUAL_TYPES)},
    "planned_amount": {"type": "string", "pattern": MONEY_TEXT_PATTERN},
    "actual_amount": {"type": "string", "pattern": MONEY_TEXT_PATTERN},
    "remaining_amount": {"type": "string", "pattern": MONEY_TEXT_PATTERN},
    "note": {"type": "string"},
    "vendor": {"type": "string", "minLength": 1},
    "auto_compute_actuals": {"type": "boolean"},
}

#: Which Version 26 Help topic backs each expense page, re-read from the committed corpus with
#: ``tools/help_pdf_lookup.py`` rather than recalled. ``page_index`` is that tool's page number (the
#: position in ``docs/reference/help/<slug>/pages.txt``); ``printed`` is the footer that same page
#: carries, and the document code appears on it. Every ``chapter`` and parent below is the outline
#: chain of the title at its own outline page, which is why several rows cite a page one or two after
#: the heading: the procedures run over the page break (``Add expenses`` is entered at p.56 and its
#: steps continue on p.57).
#:
#: ``expenses_tab_activity_details`` is the one row whose title has no outline entry. The archive's
#: outline stops before that document's pages, so its chapter is written as the surface the heading
#: names ("Expenses tab - Activity Details", which is printed at the foot of p.23 of 79) and the cited
#: page is the one that carries the four cost bullets. ``test_expense_help_basis_v26`` asserts exactly
#: that, rather than pretending the outline reaches it.
EXPENSE_HELP_TOPICS: dict[str, dict[str, object]] = {
    "expenses_overview": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Expenses", "page_index": 250, "printed": "Page 56 of 68",
        "help_wording": "Each expense has a budgeted or planned cost, actual cost, and estimated remaining cost",
    },
    "add_expenses": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Add expenses", "page_index": 250, "printed": "Page 56 of 68",
        "help_wording": "Click on the Edit toolbar or choose Edit, Add.",
    },
    "add_expenses_activities_window": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Add expenses from the Activities window", "page_index": 251, "printed": "Page 57 of 68",
        "help_wording": "Click Add, then type a name for the expense item.",
    },
    "specify_accrual_type": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Specify an accrual type for an expense", "page_index": 252, "printed": "Page 58 of 68",
        "help_wording": "In the Accrual Type field, select one of the following",
    },
    "assign_expense_category": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Assign an expense category", "page_index": 252, "printed": "Page 58 of 68",
        "help_wording": "In the Expense Category field, click",
    },
    "enter_cost_information": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Enter cost information for expenses", "page_index": 253, "printed": "Page 59 of 68",
        "help_wording": "In the Price/Unit field, type the price for each unit.",
    },
    "change_activity_assignment": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Change an expense's activity assignment", "page_index": 253, "printed": "Page 59 of 68",
        "help_wording": "Select the expense item you want to reassign, then click the Activity tab.",
    },
    "copy_expense_grouping": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Change an expense's activity assignment", "page_index": 253, "printed": "Page 59 of 68",
        "help_wording": "To add the copied expense to a specific project expense category, WBS, cost account, or vendor, click the Display Options bar, choose Group and Sort By",
    },
    "delete_expenses": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Delete expenses", "page_index": 254, "printed": "Page 60 of 68",
        "help_wording": "Select the expense you want to delete, then choose Edit, Delete.",
    },
    "delete_expenses_activities_window": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Delete expenses from the Activities window", "page_index": 254, "printed": "Page 60 of 68",
        "help_wording": "Select the expense, then click Delete.",
    },
    "expenses_tab_activity_details": {
        "document": "G57535-02", "chapter": "Expenses tab - Activity Details",
        "title": "Expenses tab - Activity Details", "page_index": 760, "printed": "Page 24 of 79",
        "help_wording": "Add: Adds an expense to the selected activity.",
    },
    "project_default_cost_account": {
        "document": "G57535-02", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Set the project default cost account", "page_index": 256, "printed": "Page 62 of 68",
        "help_wording": "This cost account will be used for resource assignments to activities and project expenses in the open project.",
    },
    "user_guide_add_expenses": {
        "document": "G57529-01", "chapter": "Adding Expenses and Entering Cost Information for Activities",
        "title": "Add expenses", "page_index": 123, "printed": "Page 32 of 50",
        "help_wording": "Click the General, Activity, Costs, and Description tabs, and enter details for the expense.",
    },
}

#: ``scope`` says which printed text a verdict is read off, so no verdict here rests on "I did not
#: look". ``create`` is the chapter's create pages (p.56-59: the overview, both Add procedures, and the
#: tab pages the create procedure defers its field list to); ``chapter`` adds the Delete procedures;
#: ``tab`` is the Expenses-tab reference page, which is where the cost identities are printed.
#: ``documented`` means every ``probe`` string is in that scope; ``extension`` means none of its
#: ``absent`` tokens are, anywhere in the chapter or on the tab page.
#:
#: The register's accrual codes (``START``/``END``/``UNIFORM``, ``cost_persistence.py:20``) stand for
#: Help's three words ("Start of Activity ... End of Activity ... Uniform Over Activity", p.58). That
#: is a storage representation of a documented input, not a CUBI concept, so ``accrual_type`` is
#: ``documented`` and the code list is cited in the field entry rather than split into a second verdict.
EXPENSE_HELP_FIELD_AUDIT: dict[str, dict[str, object]] = {
    "expense_id": {
        "verdict": "extension", "scope": "create", "topic": "add_expenses_activities_window",
        "absent": ("expense id", "Expense ID", "identifier"),
        "help_wording": (("add_expenses_activities_window", "Click Add, then type a name for the expense item."),),
        "reason": (
            "Help adds a row and asks for its name only; the register keys the row by a caller-supplied "
            "expense_id (cost_persistence.py:124, :145) and the store refuses a duplicate one "
            "(EXPENSE_ALREADY_EXISTS, cost_persistence.py:994-995, cost_expense_store.py:520-523)"
        ),
    },
    "name": {
        "verdict": "documented", "scope": "create", "topic": "add_expenses_activities_window",
        "probe": ("type a name for the expense item",),
        "help_wording": (("add_expenses_activities_window", "Click Add, then type a name for the expense item."),),
    },
    "category": {
        "verdict": "documented", "scope": "create", "topic": "assign_expense_category",
        "probe": ("In the Expense Category field, click", "Double-click in the Expense Category column, then click"),
        "help_wording": (
            ("assign_expense_category", "In the Expense Category field, click"),
            ("add_expenses_activities_window", "Double-click in the Expense Category column, then click"),
        ),
    },
    "currency": {
        "verdict": "extension", "scope": "create", "topic": "expenses_tab_activity_details",
        "absent": ("urrency",),
        "help_wording": (
            ("expenses_tab_activity_details",
             "Budgeted or Planned Cost: Lists the expected total cost for each of the selected activity's expenses. To change an expense's budgeted or planned cost, double-click it."),
        ),
        "reason": (
            "the register requires a three-letter currency on every row (cost_persistence.py:127, :152-153) "
            "and summarizes expenses per currency, but neither create procedure and no Expenses-tab column "
            "names a currency input; the price Help asks for is unit price, not a currency"
        ),
    },
    "activity_id": {
        "verdict": "documented", "scope": "create", "topic": "add_expenses",
        "probe": (
            "Select the activity to which you want to assign the expense, then click the Select button.",
            "click the Activity tab",
        ),
        "help_wording": (
            ("add_expenses", "Select the activity to which you want to assign the expense, then click the Select button."),
            ("change_activity_assignment", "Select the expense item you want to reassign, then click the Activity tab."),
        ),
    },
    "wbs_id": {
        "verdict": "extension", "scope": "create", "topic": "copy_expense_grouping",
        "absent": ("WBS field", "WBS column", "WBS tab"),
        "help_wording": (("copy_expense_grouping", "To add the copied expense to a specific project expense category, WBS, cost account, or vendor, click the Display Options bar, choose Group and Sort By"),),
        "reason": (
            "Help reaches a WBS by grouping the table and pasting into a band, not through an input on the "
            "row, so the four 'WBS' hits in this chapter are band names; the register stores wbs_id on the "
            "expense (cost_persistence.py:129) and the production store validates it against the WBS master "
            "(EXPENSE_WBS_NOT_FOUND, cost_expense_store.py:746-748)"
        ),
    },
    "cost_account_id": {
        "verdict": "documented", "scope": "create", "topic": "add_expenses_activities_window",
        "probe": ("Double-click in the Cost Account column, then click",),
        "help_wording": (
            ("add_expenses_activities_window", "Double-click in the Cost Account column, then click"),
            ("expenses_tab_activity_details", "Cost Account: List the Cost Account to which this expense item is assigned. To change the Cost Account, double-click it."),
        ),
    },
    "expense_date": {
        "verdict": "extension", "scope": "create", "topic": "specify_accrual_type",
        "absent": ("Expense Date", "expense date", "Date:"),
        "help_wording": (
            ("specify_accrual_type",
             "In the Accrual Type field, select one of the following: Start of Activity, to accrue the entire expense on the date the activity begins"),
        ),
        "reason": (
            "Help dates an expense through its activity, by way of the accrual type (printed p.58 of 68); "
            "the register additionally stores an optional ISO expense_date (cost_persistence.py:131, "
            ":162-163) that no printed procedure asks for"
        ),
    },
    "accrual_type": {
        "verdict": "documented", "scope": "create", "topic": "specify_accrual_type",
        "probe": (
            "In the Accrual Type field, select one of the following",
            "Double-click the Accrual Type column, then select the expense's accrual type.",
        ),
        "help_wording": (
            ("specify_accrual_type", "In the Accrual Type field, select one of the following"),
            ("add_expenses_activities_window", "Double-click the Accrual Type column, then select the expense's accrual type."),
            ("expenses_tab_activity_details", "Accrual Type: Lists accrual type for the selected activity's expenses."),
        ),
    },
    "planned_amount": {
        "verdict": "documented", "scope": "create", "topic": "add_expenses_activities_window",
        "probe": ("in the Budgeted or Planned Cost field", "budgeted or planned units * price/unit"),
        "help_wording": (
            ("add_expenses_activities_window",
             "the expense's budgeted or planned cost (budgeted or planned units * price/unit) in the Budgeted or Planned Cost"),
            ("enter_cost_information", "In the Price/Unit field, type the price for each unit."),
        ),
    },
    "actual_amount": {
        "verdict": "documented", "scope": "create", "topic": "add_expenses_activities_window",
        "probe": ("type the cost in the Actual Cost field.",),
        "help_wording": (
            ("add_expenses_activities_window", "type the cost in the Actual Cost field."),
            ("expenses_tab_activity_details", "Actual Cost: Lists the actual cost for each of the selected activity's expenses. To change an expense's actual cost, double-click it."),
        ),
    },
    "remaining_amount": {
        "verdict": "documented", "scope": "tab", "topic": "expenses_tab_activity_details",
        "probe": ("(Remaining Cost = Budgeted or Planned Cost - Actual Cost) To change an expense's remaining cost, double-click it.",),
        "help_wording": (
            ("expenses_tab_activity_details",
             "Remaining Cost: Lists the remaining cost for each of the selected activity's expenses. (Remaining Cost = Budgeted or Planned Cost - Actual Cost) To change an expense's remaining cost, double-click it."),
        ),
    },
    "note": {
        "verdict": "documented", "scope": "create", "topic": "add_expenses",
        "probe": ("Click the General, Activity, Costs, and Description tabs, and enter details for the expense.",),
        "help_wording": (
            ("add_expenses", "Click the General, Activity, Costs, and Description tabs, and enter details for the expense."),
            ("user_guide_add_expenses", "Click the General, Activity, Costs, and Description tabs, and enter details for the expense."),
        ),
    },
    "vendor": {
        "verdict": "documented", "scope": "create", "topic": "add_expenses_activities_window",
        "probe": ("Type the name of the vendor",),
        "help_wording": (
            ("add_expenses_activities_window", "Type the name of the vendor business or organization to which the expense is payable."),
            ("expenses_tab_activity_details", "Vendor: Lists the business or organization to which each of the selected activity's expenses are payable. To change a vendor, double-click it."),
        ),
    },
    "auto_compute_actuals": {
        "verdict": "documented", "scope": "create", "topic": "add_expenses_activities_window",
        "probe": ("mark the Auto Compute Actuals checkbox.",),
        "help_wording": (
            ("add_expenses_activities_window", "mark the Auto Compute Actuals checkbox."),
            ("expenses_tab_activity_details", "Auto Compute Actuals: Indicates if an expense's actual cost is automatically calculated according to the selected activity's completion percentage. To auto compute an expense, mark the appropriate checkbox."),
        ),
    },
}

#: Derived from the audit, so the two views cannot drift apart. ``expense.create`` and
#: ``expense.update`` publish it as ``help_basis.cubi_extension``.
EXPENSE_HELP_UNDOCUMENTED = tuple(
    name for name, entry in EXPENSE_HELP_FIELD_AUDIT.items() if entry["verdict"] == "extension"
)

#: The two inputs the delete path demands that the printed procedures do not. Same biconditional
#: discipline as ``EXPENSE_HELP_FIELD_AUDIT``: the verdict is read off what the cited steps name, and
#: a procedure that ends in a mouse confirmation cannot back a revision or a reason.
EXPENSE_DELETE_FIELD_AUDIT: dict[str, dict[str, object]] = {
    "expected_revision": {
        "verdict": "extension", "scope": "chapter", "topic": "delete_expenses",
        "absent": ("revision", "version"),
        "help_wording": (("delete_expenses", "Select the expense you want to delete, then choose Edit, Delete."),),
        "reason": (
            "both printed delete procedures remove whichever row is selected, with no revision input; the "
            "register refuses a stale one instead (COST_REVISION_CONFLICT, cost_persistence.py:1066-1067, "
            "cost_expense_store.py:612-613) and the browser's own route checks the revision's type before "
            "it calls the service (http/project_lifecycle_routes.py:6519-6523)"
        ),
    },
    "reason": {
        "verdict": "extension", "scope": "chapter", "topic": "delete_expenses",
        "absent": ("reason", "note", "comment"),
        "help_wording": (("delete_expenses", "Click Yes."),),
        "reason": (
            "Help asks for a Yes confirmation and records nothing; the register journals the deletion as an "
            "audit event that carries the reason and survives the row (cost_persistence.py:1104, "
            "cost_expense_store.py:683-690)"
        ),
    },
}

EXPENSE_DELETE_UNDOCUMENTED = tuple(
    name for name, entry in EXPENSE_DELETE_FIELD_AUDIT.items() if entry["verdict"] == "extension"
)


@dataclass(frozen=True)
class ExpenseWriteDependencies:
    """The deployment's own Cost API, the policy that gates it, and the grant source.

    The same ``cost_api`` the surface already hands to ``cost.read``: the write tools add no store and
    no service of their own, because the register the assistant must answer with is the one the
    Expenses tab is editing. ``clock`` is optional for the same reason ``risk.delete`` carries one --
    the audit event's ``occurred_at`` is a server fact, not a payload field.
    """

    cost_api: CostAPI
    authorization_policy: AuthorizationPolicy
    project_access: ProjectAccessResolver | None = None
    clock: Callable[[], datetime] | None = None


def _expense_auth_context(
    context: AIActionRuntimeContext, dependencies: ExpenseWriteDependencies
) -> AuthorizationContext:
    """``user_id`` is the session's subject, never a payload actor.

    The cost service refuses any write whose ``actor_id`` is not the caller's own
    (COST_ACTOR_MISMATCH, ``cost_application.py:476-477``), so both halves of that pair come from the
    same session value and a proposal cannot name a different one.
    """

    context.validate()
    auth = AuthorizationContext(
        tenant_id=context.tenant_id,
        project_id=context.project_id,
        user_id=context.subject_id,
        roles=context.roles,
        account_type=context.account_type,
    )
    resolver = dependencies.project_access
    if resolver is not None:
        auth = auth.with_grant(
            resolver.grant_for(context.tenant_id, context.project_id, context.subject_id)
        )
    return auth


def _checked_write_scope(
    context: AIActionRuntimeContext, dependencies: ExpenseWriteDependencies
) -> tuple[BackendScope, AuthorizationContext]:
    """The read scope's rules, with the write grant: tenant, project and revision come from the
    session, never from the payload."""

    if not context.project_id.strip():
        raise AIActionRuntimeError("EXPENSE_PROJECT_SCOPE_REQUIRED")
    try:
        revision = int(context.project_revision_id, 10)
    except (TypeError, ValueError) as exc:
        raise AIActionRuntimeError("EXPENSE_PROJECT_REVISION_INVALID") from exc
    if revision < 0 or str(revision) != context.project_revision_id:
        raise AIActionRuntimeError("EXPENSE_PROJECT_REVISION_INVALID")
    auth = _expense_auth_context(context, dependencies)
    if not dependencies.authorization_policy.is_allowed(auth, Permission.PROJECT_WRITE):
        raise AIActionRuntimeError("EXPENSE_WRITE_NOT_AUTHORIZED")
    return BackendScope(context.tenant_id, context.project_id, revision), auth


def _write_clock(dependencies: ExpenseWriteDependencies) -> datetime:
    """A UTC instant, because ``occurred_at`` is written into the audit row's ISO text.

    A naive ``datetime.now()`` journals the deployment's local clock with no offset, so a history read
    could not be compared with the event the browser wrote. A surface with a clock of its own passes
    one; a surface without still gets a stamped instant.
    """

    return (
        dependencies.clock()
        if dependencies.clock is not None
        else datetime.now(timezone.utc)
    )


def _expense_answer(answer: object) -> Mapping[str, Any]:
    """A refusal dict from the register is an answer, not a success.

    ``CostAPI`` never raises, it returns ``_error(...)`` with a ``code`` (``cost_api.py:521-529``) and
    the code is the service's own: a missing row answers EXPENSE_NOT_FOUND, a stale revision
    COST_REVISION_CONFLICT (retryable, ``cost_application.py:485-486``), a reused key
    COST_IDEMPOTENCY_KEY_REUSE, a denied grant COST_PERMISSION_DENIED, a malformed request
    INVALID_EXPENSE_AMOUNT.
    """

    if not isinstance(answer, Mapping):
        raise AIActionRuntimeError("EXPENSE_WRITE_ANSWER_INVALID")
    code = answer.get("code")
    if code:
        raise AIActionRuntimeError(str(code))
    return answer


def _proposal_matches(proposal: AIActionProposal, context: AIActionRuntimeContext) -> None:
    if (
        proposal.tenant_id != context.tenant_id
        or proposal.project_id != context.project_id
        or proposal.project_revision_id != context.project_revision_id
        or proposal.requested_by != context.subject_id
    ):
        raise AIActionRuntimeError("EXPENSE_TOOL_SCOPE_MISMATCH")


def _money_to_decimal(value: object) -> Decimal:
    """``Expense`` refuses a non-``Decimal`` amount (``cost_persistence.py:166-171``), so the text a
    validated payload carries is read back here. It cannot fail: ``validate_payload`` produced it with
    ``parse_cost_amount`` and ``money_text``."""

    return Decimal(str(value))


def _write_envelope(
    kind: str,
    scope: BackendScope,
    context: AIActionRuntimeContext,
    idempotency_key: str,
    expense: Mapping[str, Any],
    read_back: Mapping[str, Any],
    extra: Mapping[str, object],
    field_audit: Mapping[str, Mapping[str, object]] = EXPENSE_HELP_FIELD_AUDIT,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "contract_version": EXPENSE_WRITE_CONTRACT_VERSION,
        "kind": kind,
        "register_contract": COST_API_VERSION,
        "scope": {"tenant_id": scope.tenant_id, "project_id": scope.project_id},
        "expense": dict(expense),
        # ``at_completion_amount`` is the register's own arithmetic, published on read and never
        # accepted on write (cost_api.py:492-494). Remaining is in neither list as a pure derivation:
        # Help invites editing it, so ``cost_derivation`` below says when the store fills it.
        "derived_by_register": ["at_completion_amount"],
        "cost_derivation": {
            "remaining_amount": (
                "filled as Budgeted or Planned Cost - Actual Cost only when the proposal leaves it "
                "blank; a typed value stays the user's own (p6_expense_cost.py:78-102, "
                "cost_persistence.py:215-226)"
            ),
            "at_completion_amount": (
                "Remaining Cost + Actual Cost, derived on read and never stored "
                "(p6_expense_cost.py:105-119)"
            ),
        },
        "project_default_cost_account": (
            "not applied: the pointer lives on the project record, which no cost route exposes "
            "(http/project_lifecycle_routes.py:6248-6261, Help printed p.62 of 68), so this row is "
            "stored with the cost account the proposal named"
        ),
        "read_back": {"verified": True, "revision": read_back["revision"]},
        "writes_performed": 1,
        "help_basis": {
            "topics": {name: dict(entry) for name, entry in EXPENSE_HELP_TOPICS.items()},
            "fields": {name: dict(entry) for name, entry in field_audit.items()},
            "cubi_extension": [
                name
                for name, entry in field_audit.items()
                if entry["verdict"] == "extension"
            ],
        },
        "provenance": {
            "service": "cost-api",
            "service_contract": COST_API_VERSION,
            "actor_id": context.subject_id,
            "idempotency_key": idempotency_key,
        },
    }
    body.update(extra)
    return body


def build_expense_create_tool(
    *,
    dependencies: ExpenseWriteDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """One new expense on the project's activities, as a proposal.

    ``CostAPI.create_expense`` resolves Help's cost identities itself before it writes -- it calls
    ``expense.with_costs_resolved()`` at ``cost_api.py:349`` -- so this tool passes the amounts it was
    given and reports what the register stored, rather than computing a remaining cost a second time.
    """

    def validate_payload(payload: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("EXPENSE_CREATE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - set(EXPENSE_CREATE_FIELDS))
        if extra:
            raise ValueError("EXPENSE_CREATE_FIELD_NOT_ALLOWED")
        missing = [key for key in EXPENSE_CREATE_REQUIRED if payload.get(key) in (None, "")]
        if missing:
            raise ValueError("EXPENSE_CREATE_FIELD_REQUIRED")
        out: dict[str, object] = {}
        for key in EXPENSE_TEXT_FIELDS:
            value = payload.get(key)
            if value is not None:
                if not isinstance(value, str):
                    raise ValueError("EXPENSE_CREATE_TEXT_FIELD_INVALID")
                # An empty string is a blank, not a value: ``Expense`` refuses a whitespace-only
                # activity, account or note of its own (cost_persistence.py:154-161), and "" would
                # reach the store as that refusal instead of as an absent field.
                out[key] = value.strip() or None
        for key in EXPENSE_CREATE_REQUIRED:
            if out.get(key) is None:
                raise ValueError("EXPENSE_CREATE_FIELD_REQUIRED")
        # Shape only. The vocabularies and ranges are ``Expense.validate``'s rule and its codes name
        # the refusal (cost_persistence.py:141-175), so nothing is restated here.
        for key in EXPENSE_MONEY_FIELDS:
            value = payload.get(key)
            if value is None:
                continue
            try:
                out[key] = money_text(parse_cost_amount(value, code="INVALID_EXPENSE_AMOUNT"))
            except CostPersistenceError as exc:
                raise ValueError(str(exc)) from exc
        if payload.get("auto_compute_actuals") is not None:
            value = payload["auto_compute_actuals"]
            if not isinstance(value, bool):
                raise ValueError("EXPENSE_CREATE_FLAG_INVALID")
            out["auto_compute_actuals"] = value
        return out

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        scope, auth = _checked_write_scope(context, dependencies)
        stored = dependencies.cost_api.read_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(payload["expense_id"]),
            context=auth,
        )
        if isinstance(stored, Mapping) and not stored.get("code"):
            # A duplicate id is a conflict, not a second row: the stores answer
            # EXPENSE_ALREADY_EXISTS (cost_persistence.py:994-995, cost_expense_store.py:520-523) and
            # the application boundary maps that code to 409 on the same route this tool mirrors
            # (http/project_lifecycle_routes.py:6479-6496). The id belongs to the register.
            raise AIActionRuntimeError("EXPENSE_ALREADY_EXISTS")
        code = str(stored.get("code")) if isinstance(stored, Mapping) else ""
        if code and code != "EXPENSE_NOT_FOUND":
            raise AIActionRuntimeError(code)

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _proposal_matches(proposal, context)
        scope, auth = _checked_write_scope(context, dependencies)
        row = {key: payload[key] for key in EXPENSE_TEXT_FIELDS if payload.get(key) is not None}
        created = _expense_answer(dependencies.cost_api.create_expense(
            Expense(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                **{key: row[key] for key in row if key != "expense_id"},
                expense_id=str(row["expense_id"]),
                **{key: _money_to_decimal(payload[key]) for key in EXPENSE_MONEY_FIELDS
                   if payload.get(key) is not None},
                auto_compute_actuals=bool(payload.get("auto_compute_actuals", False)),
            ),
            # The proposal's key, never a fresh one: a blank key is refused by the register
            # (validate_cost_key, cost_persistence.py:1230-1231) and a replayed key answers the stored
            # row instead of adding a second expense (:969-977).
            idempotency_key=idempotency_key,
            context=auth,
            actor_id=context.subject_id,
            occurred_at=_write_clock(dependencies),
            # Not the project's default: that pointer is read off the project record by the browser
            # route (http/project_lifecycle_routes.py:6495, :6248-6261) and no cost route exposes it.
            # ``CostApplicationService._project_default_account`` leaves the row untouched for ""
            # (cost_application.py:386-388), which is what the envelope reports.
            project_default_account_id="",
        ))
        reopened = _expense_answer(dependencies.cost_api.read_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(created["expense_id"]),
            context=auth,
        ))
        cited = [key for key in EXPENSE_CREATE_FIELDS if payload.get(key) is not None]
        if {key: reopened.get(key) for key in cited} != {key: created.get(key) for key in cited}:
            raise AIActionRuntimeError("EXPENSE_REGISTER_READ_BACK_FAILED")
        return _write_envelope(
            "expense_created", scope, context, idempotency_key, created, reopened,
            {
                "fields_written": sorted(cited),
                "idempotency_key_source": "proposal",
                "revision_after": int(reopened["revision"]),
                "cost_account_source": "proposal" if payload.get("cost_account_id") else "none",
            },
        )

    return AIActionToolDefinition(
        tool_name="expense.create",
        action="create",
        resource_domain="expense",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to add one expense to a project activity, as Help's Expenses tab "
            "does. Amounts are two-decimal text and stay separate: a planned cost is never read as an "
            "actual one. At-completion cost is the register's derivation and remaining is filled only "
            "when left blank, so a typed remaining stays the user's own. The project's default cost "
            "account is not applied. Nothing is written until a human approves the proposal."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": list(EXPENSE_CREATE_REQUIRED),
            "properties": {
                "expense_id": {"type": "string", "minLength": 1},
                **EXPENSE_PATCH_PROPERTIES,
            },
        },
    )


def build_expense_update_tool(
    *,
    dependencies: ExpenseWriteDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """A field patch on one expense, bound to the revision it was read at.

    The register updates a whole row, so this reads the stored expense, merges the named patch onto
    it, and hands that back -- an unlisted field keeps its stored value instead of being blanked. No
    ``reason`` is accepted: both stores journal an update with an empty reason
    (``cost_persistence.py:1083``, ``cost_expense_store.py:662``).
    """

    allowed = set(EXPENSE_UPDATE_FIELDS)

    def validate_payload(payload: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("EXPENSE_UPDATE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - allowed)
        if extra:
            raise ValueError("EXPENSE_UPDATE_FIELD_NOT_ALLOWED")
        for key in ("expense_id", "expected_revision"):
            if payload.get(key) in (None, ""):
                raise ValueError("EXPENSE_UPDATE_FIELD_REQUIRED")
        revision = payload["expected_revision"]
        # The window checks the type before it calls the service and does not coerce a digit string;
        # neither does this (http/project_lifecycle_routes.py:6506-6507), and the code is the
        # register's own (INVALID_EXPECTED_COST_REVISION, cost_persistence.py:1064).
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise ValueError("INVALID_EXPECTED_COST_REVISION")
        patch = {key: payload[key] for key in EXPENSE_PATCH_FIELDS if key in payload}
        if not patch:
            raise ValueError("EXPENSE_UPDATE_NOTHING_TO_CHANGE")
        out: dict[str, object] = {
            "expense_id": str(payload["expense_id"]).strip(),
            "expected_revision": int(revision),
        }
        for key, value in patch.items():
            if key in EXPENSE_MONEY_FIELDS:
                try:
                    out[key] = money_text(parse_cost_amount(value, code="INVALID_EXPENSE_AMOUNT"))
                except CostPersistenceError as exc:
                    raise ValueError(str(exc)) from exc
            elif key == "auto_compute_actuals":
                if not isinstance(value, bool):
                    raise ValueError("EXPENSE_UPDATE_FLAG_INVALID")
                out[key] = value
            elif not isinstance(value, str):
                raise ValueError("EXPENSE_UPDATE_TEXT_FIELD_INVALID")
            else:
                out[key] = value.strip() or None
        return out

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        scope, auth = _checked_write_scope(context, dependencies)
        stored = _expense_answer(dependencies.cost_api.read_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(payload["expense_id"]),
            context=auth,
        ))
        if int(stored["revision"]) != int(payload["expected_revision"]):
            # AI_ACTION_STALE_REVISION applied to the expense row instead of the project: the proposal
            # was read at a revision that no longer exists, so approving it would overwrite whatever
            # the Expenses tab wrote in the meantime. The store checks this again under its own
            # transaction (cost_persistence.py:1066-1067).
            raise AIActionRuntimeError("COST_REVISION_CONFLICT")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _proposal_matches(proposal, context)
        scope, auth = _checked_write_scope(context, dependencies)
        stored = _expense_answer(dependencies.cost_api.read_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(payload["expense_id"]),
            context=auth,
        ))
        patch = {key: payload[key] for key in EXPENSE_PATCH_FIELDS if key in payload}
        merged = {key: stored.get(key) for key in EXPENSE_PATCH_FIELDS}
        merged.update(patch)
        updated = _expense_answer(dependencies.cost_api.update_expense(
            Expense(
                tenant_id=scope.tenant_id,
                project_id=scope.project_id,
                expense_id=str(stored["expense_id"]),
                **{key: merged[key] for key in EXPENSE_TEXT_FIELDS if merged.get(key) is not None},
                **{key: _money_to_decimal(merged[key]) for key in EXPENSE_MONEY_FIELDS
                   if merged.get(key) is not None},
                auto_compute_actuals=bool(merged.get("auto_compute_actuals", False)),
            ),
            expected_revision=int(payload["expected_revision"]),
            context=auth,
            actor_id=context.subject_id,
            occurred_at=_write_clock(dependencies),
        ))
        reopened = _expense_answer(dependencies.cost_api.read_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(updated["expense_id"]),
            context=auth,
        ))
        if {key: reopened.get(key) for key in patch} != {key: updated.get(key) for key in patch}:
            raise AIActionRuntimeError("EXPENSE_REGISTER_READ_BACK_FAILED")
        if int(reopened["revision"]) != int(payload["expected_revision"]) + 1:
            raise AIActionRuntimeError("EXPENSE_REVISION_DID_NOT_ADVANCE")
        return _write_envelope(
            "expense_updated", scope, context, idempotency_key, updated, reopened,
            {
                "fields_written": sorted(patch),
                "revision_before": int(payload["expected_revision"]),
                "revision_after": int(reopened["revision"]),
                "unchanged_fields": sorted(set(EXPENSE_PATCH_FIELDS) - set(patch)),
            },
        )

    return AIActionToolDefinition(
        tool_name="expense.update",
        action="update",
        resource_domain="expense",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to change stored fields on one expense. The proposal carries the "
            "revision the row was read at, so an expense the Expenses tab edited meanwhile is refused "
            "rather than overwritten; fields the request does not name keep their stored values, and "
            "no reason is accepted because the register journals an update without one."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["expense_id", "expected_revision"],
            "properties": {
                "expense_id": {"type": "string", "minLength": 1},
                "expected_revision": {"type": "integer", "minimum": 1},
                **EXPENSE_PATCH_PROPERTIES,
            },
        },
    )


def build_expense_delete_tool(
    *,
    dependencies: ExpenseWriteDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> AIActionToolDefinition:
    """Take one expense off the register, bound to the revision it was read at.

    ``CostAPI.delete_expense`` answers ``{"contract_version", "expense_id", "deleted": True}`` and
    nothing else (``cost_api.py:405-409``), so this tool reads the row twice around the write -- once
    to cite what is removed, once after to prove it is gone -- and reads the audit trail through the
    API. Unlike risk, no store dependency is needed: ``CostApplicationService.expense_history``
    (``cost_application.py:113-122``) asks for PROJECT_READ and does not read the row first, so a
    deleted expense's trail is reachable through the same seam that deleted it.
    """

    def validate_payload(payload: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(payload, Mapping):
            raise ValueError("EXPENSE_DELETE_PAYLOAD_INVALID")
        extra = sorted(set(payload) - set(EXPENSE_DELETE_FIELDS))
        if extra:
            raise ValueError("EXPENSE_DELETE_FIELD_NOT_ALLOWED")
        for key in ("expense_id", "expected_revision"):
            if payload.get(key) in (None, ""):
                raise ValueError("EXPENSE_DELETE_FIELD_REQUIRED")
        revision = payload["expected_revision"]
        # The window accepts a digit string here and coerces it (http/project_lifecycle_routes.py:
        # 6519-6523); this does not, because the register's own check is the strict one
        # (check_cost_revision, cost_persistence.py:1233-1235) and a proposal should say what it means.
        if isinstance(revision, bool) or not isinstance(revision, int):
            raise ValueError("INVALID_EXPECTED_COST_REVISION")
        reason = payload.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise ValueError("EXPENSE_DELETE_TEXT_FIELD_INVALID")
        return {
            "expense_id": str(payload["expense_id"]).strip(),
            "expected_revision": int(revision),
            "reason": (reason or "").strip(),
        }

    def validate_scope(payload: Mapping[str, object], context: AIActionRuntimeContext) -> None:
        scope, auth = _checked_write_scope(context, dependencies)
        stored = _expense_answer(dependencies.cost_api.read_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(payload["expense_id"]),
            context=auth,
        ))
        if int(stored["revision"]) != int(payload["expected_revision"]):
            # Same rule as expense.update: a row the Expenses tab edited since the proposal was read
            # must not be deleted on the strength of a revision that no longer describes it.
            raise AIActionRuntimeError("COST_REVISION_CONFLICT")

    def execute(
        payload: Mapping[str, object],
        proposal: AIActionProposal,
        idempotency_key: str,
        context: AIActionRuntimeContext,
    ) -> Mapping[str, object]:
        _proposal_matches(proposal, context)
        scope, auth = _checked_write_scope(context, dependencies)
        stored = _expense_answer(dependencies.cost_api.read_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(payload["expense_id"]),
            context=auth,
        ))
        deleted = _expense_answer(dependencies.cost_api.delete_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(payload["expense_id"]),
            # The proposal's revision, not the row's current one: validate_scope already refused a
            # stale proposal, and the store re-checks it under its own transaction and in the DELETE's
            # own WHERE clause (cost_expense_store.py:691-697).
            expected_revision=int(payload["expected_revision"]),
            context=auth,
            actor_id=context.subject_id,
            occurred_at=_write_clock(dependencies),
            reason=str(payload.get("reason") or ""),
        ))
        if deleted.get("deleted") is not True:
            raise AIActionRuntimeError("EXPENSE_DELETE_ANSWER_INVALID")
        after = dependencies.cost_api.read_expense(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(payload["expense_id"]),
            context=auth,
        )
        code = str(after.get("code")) if isinstance(after, Mapping) else ""
        if code != "EXPENSE_NOT_FOUND":
            raise AIActionRuntimeError("EXPENSE_REGISTER_READ_BACK_FAILED")
        trail = _expense_answer(dependencies.cost_api.expense_history(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            expense_id=str(payload["expense_id"]),
            context=auth,
        ))
        events = [
            event for event in trail["events"]
            if event["event_type"] == "deleted" and event["actor_id"] == context.subject_id
        ]
        if len(events) != 1:
            # The row is gone, so the audit trail is the only proof the register holds. One deleted
            # event for one approved proposal, and no more.
            raise AIActionRuntimeError("EXPENSE_DELETE_AUDIT_READ_BACK_FAILED")
        event = events[0]
        if int(event["revision"]) != int(payload["expected_revision"]) + 1:
            raise AIActionRuntimeError("EXPENSE_DELETE_AUDIT_READ_BACK_FAILED")
        if str(event["reason"]) != str(payload.get("reason") or ""):
            raise AIActionRuntimeError("EXPENSE_DELETE_AUDIT_READ_BACK_FAILED")
        return _write_envelope(
            "expense_deleted", scope, context, idempotency_key, stored,
            {"revision": int(event["revision"])},
            {
                "read_back": {"verified": True, "row_absent": True, "revision": int(event["revision"])},
                "deleted_expense_id": str(payload["expense_id"]),
                "revision_before": int(payload["expected_revision"]),
                "audit_event": event["event_type"],
                "audit_revision": int(event["revision"]),
                "reason": str(payload.get("reason") or ""),
                "history_events": len(trail["events"]),
            },
            field_audit=EXPENSE_DELETE_FIELD_AUDIT,
        )

    return AIActionToolDefinition(
        tool_name="expense.delete",
        action="delete",
        resource_domain="expense",
        requires_human_approval=True,
        validate_payload=validate_payload,
        validate_scope=validate_scope,
        execute=execute,
        description=(
            "Prepare a proposal to remove one expense from the project's cost register. The proposal "
            "carries the revision the row was read at, so an expense the Expenses tab edited meanwhile "
            "is refused rather than deleted blind, and a reason is kept in the register's audit trail "
            "after the row itself is gone. Help's own procedures end in a confirmation click, so "
            "nothing is deleted until a human approves the proposal."
        ),
        input_schema={
            "type": "object",
            "additionalProperties": False,
            "required": ["expense_id", "expected_revision"],
            "properties": {
                "expense_id": {"type": "string", "minLength": 1},
                "expected_revision": {"type": "integer", "minimum": 1},
                "reason": {"type": "string"},
            },
        },
    )


def build_expense_tools(
    *,
    dependencies: ExpenseWriteDependencies,
    idempotency_store: AIActionExecutionIdempotencyStore,
    transaction_manager: object,
) -> tuple[AIActionToolDefinition, ...]:
    """Build the expense surface over the deployment's own cost service."""

    connection = getattr(transaction_manager, "connection", None)
    store = getattr(dependencies.cost_api, "service", None)
    store_connection = getattr(getattr(store, "store", None), "connection", None)
    if connection is None or (store_connection is not None and store_connection is not connection):
        # The read-back proof only means something when the register the tool cites and the
        # transaction the execution journals through are the same connection. A service that exposes
        # no store connection at all cannot be compared and is accepted; one on a *different*
        # connection is not.
        raise AIActionRuntimeError("AI_ACTION_EXPENSE_TOOL_TRANSACTION_CONNECTION_MISMATCH")
    return (
        build_expense_create_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_expense_update_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
        build_expense_delete_tool(
            dependencies=dependencies,
            idempotency_store=idempotency_store,
            transaction_manager=transaction_manager,
        ),
    )


def build_expense_dependencies(
    *,
    cost_api: CostAPI,
    authorization_policy: AuthorizationPolicy,
    project_access: ProjectAccessResolver | None = None,
    clock: Callable[[], datetime] | None = None,
) -> ExpenseWriteDependencies:
    """Compose the write surface over the ``CostAPI`` the deployment already built for ``cost.read``.

    No statement runs here, and no store is constructed: on the deployed runtime this builder runs
    while the WSGI app is being built, outside any request, where the ``RequestConnection`` proxy
    refuses every statement. The caller hands in the same object its read bag holds, so the assistant
    reads, writes and reads back through one composed service.
    """

    return ExpenseWriteDependencies(
        cost_api=cost_api,
        authorization_policy=authorization_policy,
        project_access=project_access,
        clock=clock,
    )
