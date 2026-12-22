from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from construction_pm.application.authorization import default_project_policy
from construction_pm.application.project_lifecycle import AuthenticatedSession, ProjectSummary
from construction_pm.application.project_lifecycle import ProjectLifecycleService
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.cost_api import CostAPI
from construction_pm.cost_application import CostApplicationService
from construction_pm.cost_persistence import SQLiteCostStore
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes

NOW = datetime(2026, 11, 12, 13, 0, tzinfo=timezone.utc)


class Sessions:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class Projects:
    def __init__(self, default_cost_account: str = "") -> None:
        self.default_cost_account = default_cost_account

    def _summary(self, tenant_id: str) -> ProjectSummary:
        return ProjectSummary(
            "p1", tenant_id, "Project One", 2, default_cost_account_id=self.default_cost_account
        )

    def list_for_user(self, tenant_id: str, user_id: str):
        return (self._summary(tenant_id),)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str):
        if project_id != "p1":
            return None
        return self._summary(tenant_id)

    def create_for_user(self, tenant_id: str, user_id: str, project_id: str, name: str, **_):
        return ProjectSummary(project_id, tenant_id, name, 0)


def routes(
    roles: frozenset[str] = frozenset({"planner"}),
    *,
    store: SQLiteCostStore | None = None,
    default_cost_account: str = "",
) -> ProjectLifecycleHttpRoutes:
    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    service = ProjectLifecycleService(
        Sessions(session), Projects(default_cost_account), default_project_policy()
    )
    if store is None:
        connection = sqlite3.connect(":memory:")
        store = SQLiteCostStore(connection)
        store.initialize()
    api = CostAPI(
        CostApplicationService(
            store, default_project_policy(), SQLiteTransactionManager(store.connection)
        )
    )
    return ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        cost_api=api,
    )


def _call(router, method: str, path: str, payload: dict | None = None, session: str = "s1"):
    body = b"" if payload is None else json.dumps(payload).encode()
    status, _, raw = router.handle(method, path, cookies={"cp_session": session}, body=body)
    return status, json.loads(raw) if raw else {}


def _account(**overrides: object) -> dict[str, object]:
    payload = {
        "account_id": "CA-1",
        "name": "Direct costs",
        "parent_account_id": None,
        "description": "Direct project costs",
        "is_default": False,
        "idempotency_key": "account-key-1",
    }
    payload.update(overrides)
    return payload


def _expense(**overrides: object) -> dict[str, object]:
    payload = {
        "expense_id": "EX-1",
        "name": "Concrete delivery",
        "category": "material",
        "currency": "USD",
        "activity_id": "A-1000",
        "wbs_id": "WBS-1",
        "cost_account_id": "CA-1",
        "expense_date": "2026-11-01",
        "accrual_type": "START",
        "planned_amount": "1000.00",
        "actual_amount": "900.00",
        "remaining_amount": "100.00",
        "note": "Batch 4",
        "idempotency_key": "expense-key-1",
    }
    payload.update(overrides)
    return payload


def test_cost_http_account_lifecycle_default_copy_and_history() -> None:
    router = routes()
    status, created = _call(router, "POST", "/api/projects/p1/cost/accounts", _account())
    assert status == 200, created
    assert created["account_id"] == "CA-1" and created["revision"] == 1
    assert created["contract_version"] == "p6-cost-api.v1"

    status, read = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-1")
    assert status == 200 and read["description"] == "Direct project costs"

    status, updated = _call(
        router,
        "PATCH",
        "/api/projects/p1/cost/accounts/CA-1",
        _account(name="Direct project costs", expected_revision=1),
    )
    assert status == 200 and updated["revision"] == 2

    status, conflict = _call(
        router,
        "PATCH",
        "/api/projects/p1/cost/accounts/CA-1",
        _account(name="Stale", expected_revision=1),
    )
    assert status == 409 and conflict["code"] == "COST_REVISION_CONFLICT"

    status, defaulted = _call(
        router,
        "POST",
        "/api/projects/p1/cost/accounts/CA-1/default",
        {"expected_revision": 2},
    )
    assert status == 200 and defaulted["cost_accounts"][0]["is_default"] is True

    status, copied = _call(
        router,
        "POST",
        "/api/projects/p1/cost/accounts/CA-1/copy",
        {"account_id": "CA-2", "name": "Direct costs copy", "idempotency_key": "copy-1"},
    )
    assert status == 200 and copied["account_id"] == "CA-2"
    assert copied["description"] == "Direct project costs"

    status, history = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-1/history")
    assert status == 200, history
    assert [event["event_type"] for event in history["events"]] == [
        "created",
        "updated",
        "default_changed",
    ]

    status, deleted = _call(router, "DELETE", "/api/projects/p1/cost/accounts/CA-2")
    assert status == 400 and deleted["code"] == "COST_REQUEST_INVALID"
    status, deleted = _call(
        router,
        "DELETE",
        "/api/projects/p1/cost/accounts/CA-2?expected_revision=1",
    )
    assert status == 200 and deleted["deleted"] is True
    status, missing = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-2")
    assert status == 404 and missing["code"] == "COST_ACCOUNT_NOT_FOUND"


def test_cost_http_expense_lifecycle_filters_summary_and_delete() -> None:
    router = routes()
    _call(router, "POST", "/api/projects/p1/cost/accounts", _account())
    status, created = _call(router, "POST", "/api/projects/p1/cost/expenses", _expense())
    assert status == 200, created
    assert created["planned_amount"] == "1000.00" and created["revision"] == 1

    status, listed = _call(
        router,
        "GET",
        "/api/projects/p1/cost/expenses?category=material&cost_account_id=CA-1&search=concrete",
    )
    assert status == 200 and [item["expense_id"] for item in listed["expenses"]] == ["EX-1"]

    status, updated = _call(
        router,
        "PATCH",
        "/api/projects/p1/cost/expenses/EX-1",
        _expense(actual_amount="1000.00", expected_revision=1),
    )
    assert status == 200 and updated["actual_amount"] == "1000.00" and updated["revision"] == 2

    status, conflict = _call(
        router,
        "PATCH",
        "/api/projects/p1/cost/expenses/EX-1",
        _expense(actual_amount="1.00", expected_revision=1),
    )
    assert status == 409 and conflict["code"] == "COST_REVISION_CONFLICT"

    status, summary = _call(router, "GET", "/api/projects/p1/cost/summary")
    assert status == 200, summary
    assert summary["currencies"] == [
        {
            "currency": "USD",
            "planned_amount": "1000.00",
            "actual_amount": "1000.00",
            "remaining_amount": "100.00",
            "expense_count": 1,
        }
    ]

    status, history = _call(router, "GET", "/api/projects/p1/cost/expenses/EX-1/history")
    assert status == 200 and [event["event_type"] for event in history["events"]] == [
        "created",
        "updated",
    ]

    status, deleted = _call(
        router,
        "DELETE",
        "/api/projects/p1/cost/expenses/EX-1",
        {"expected_revision": 2, "reason": "duplicate entry"},
    )
    assert status == 200 and deleted["deleted"] is True
    status, missing = _call(router, "GET", "/api/projects/p1/cost/expenses/EX-1")
    assert status == 404 and missing["code"] == "EXPENSE_NOT_FOUND"


def test_cost_http_rejects_invalid_payloads_and_unknown_routes() -> None:
    router = routes()
    status, invalid = _call(
        router, "POST", "/api/projects/p1/cost/expenses", _expense(planned_amount="12.345")
    )
    assert status == 400 and invalid["code"] == "COST_REQUEST_INVALID"
    status, invalid = _call(
        router, "POST", "/api/projects/p1/cost/expenses", _expense(category="travel")
    )
    assert status == 400 and invalid["code"] == "INVALID_EXPENSE_CATEGORY"
    status, unknown = _call(router, "GET", "/api/projects/p1/cost/unknown")
    assert status == 400 and unknown["code"] == "COST_REQUEST_INVALID"
    status, missing = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-404")
    assert status == 404 and missing["code"] == "COST_ACCOUNT_NOT_FOUND"
    status, cross = _call(router, "GET", "/api/projects/p2/cost/accounts")
    assert status == 403


def test_cost_http_viewer_can_read_but_not_write() -> None:
    viewer = routes(roles=frozenset({"viewer"}))
    status, empty = _call(viewer, "GET", "/api/projects/p1/cost/expenses")
    assert status == 200 and empty["expenses"] == []
    status, denied = _call(viewer, "POST", "/api/projects/p1/cost/expenses", _expense())
    assert status == 403 and denied["code"] == "COST_PERMISSION_DENIED"


def _shared_store() -> SQLiteCostStore:
    """One register behind two routers, so a Viewer reads the facts a Planner wrote."""

    connection = sqlite3.connect(":memory:")
    store = SQLiteCostStore(connection)
    store.initialize()
    return store


def test_cost_http_usage_answers_the_dialog_and_merge_moves_the_assignment() -> None:
    """Help :13975-13980 needs the counts before it can offer either button, then the move.

    A Viewer is allowed the read: the dialog appears while the user still has to choose between
    "Select Replacement Account" and "Delete Account(s)", so refusing it would leave the read-only role
    looking at a refusal instead of a reason.
    """

    store = _shared_store()
    router = routes(store=store)
    assert _call(router, "POST", "/api/projects/p1/cost/accounts", _account())[0] == 200
    assert (
        _call(
            router,
            "POST",
            "/api/projects/p1/cost/accounts",
            _account(account_id="CA-2", name="Subcontract", idempotency_key="account-key-2"),
        )[0]
        == 200
    )
    assert (
        _call(router, "POST", "/api/projects/p1/cost/expenses", _expense())[0] == 200
    )

    status, usage = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-1/usage")
    assert status == 200, usage
    assert usage["contract_version"] == "p6-cost-api.v1"
    assert usage["account_id"] == "CA-1"
    assert usage["expenses"] == 1 and usage["activities"] == 0
    assert usage["in_use"] is True and usage["is_project_default"] is False

    reader = routes(frozenset({"viewer"}), store=store)
    status, viewed = _call(reader, "GET", "/api/projects/p1/cost/accounts/CA-1/usage")
    assert status == 200, viewed
    assert viewed["in_use"] is True, viewed
    status, refused = _call(
        reader,
        "POST",
        "/api/projects/p1/cost/accounts/CA-1/merge",
        {"replacement_account_id": "CA-2", "expected_revision": 1},
    )
    assert status == 403, refused

    status, merged = _call(
        router,
        "POST",
        "/api/projects/p1/cost/accounts/CA-1/merge",
        {
            "replacement_account_id": "CA-2",
            "expected_revision": 1,
            "reason": "retiring Civil",
        },
    )
    assert status == 200, merged
    assert merged["merged_account_id"] == "CA-1"
    assert merged["replacement_account_id"] == "CA-2"
    assert merged["moved"]["expenses"] == 1
    assert {item["account_id"] for item in merged["cost_accounts"]} == {"CA-2"}

    status, expense = _call(router, "GET", "/api/projects/p1/cost/expenses/EX-1")
    assert status == 200, expense
    assert expense["cost_account_id"] == "CA-2"

    status, history = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-2/history")
    assert status == 200, history
    assert [event["event_type"] for event in history["events"]] == ["created"]


def test_cost_http_merge_refusals_keep_the_account_and_the_money_attributable() -> None:
    router = routes()
    assert _call(router, "POST", "/api/projects/p1/cost/accounts", _account())[0] == 200
    assert (
        _call(
            router,
            "POST",
            "/api/projects/p1/cost/accounts",
            _account(account_id="CA-2", name="Subcontract", idempotency_key="account-key-2"),
        )[0]
        == 200
    )
    assert _call(router, "POST", "/api/projects/p1/cost/expenses", _expense())[0] == 200

    # A stale revision must not move anything.
    status, stale = _call(
        router,
        "POST",
        "/api/projects/p1/cost/accounts/CA-1/merge",
        {"replacement_account_id": "CA-2", "expected_revision": 7},
    )
    assert status == 409, stale
    assert stale["code"] == "COST_REVISION_CONFLICT"

    # No replacement named: Help's dialog has to answer, not guess.
    status, missing = _call(
        router, "POST", "/api/projects/p1/cost/accounts/CA-1/merge", {"expected_revision": 1}
    )
    assert status == 400, missing
    assert missing["code"] == "COST_ACCOUNT_REPLACEMENT_REQUIRED"

    # The project default is changed on Help's Defaults page, not through Del./Merge - and here CUBI
    # refuses BOTH of the dialog's buttons, because either one that got through would leave the project
    # record naming an account no cost register has any more.
    defaulted = routes(default_cost_account="CA-1")
    assert _call(defaulted, "POST", "/api/projects/p1/cost/accounts", _account())[0] == 200
    assert (
        _call(
            defaulted,
            "POST",
            "/api/projects/p1/cost/accounts",
            _account(account_id="CA-2", name="Subcontract", idempotency_key="account-key-2"),
        )[0]
        == 200
    )
    status, refusal = _call(
        defaulted,
        "POST",
        "/api/projects/p1/cost/accounts/CA-1/merge",
        {"replacement_account_id": "CA-2", "expected_revision": 1},
    )
    assert status == 409, refusal
    assert refusal["code"] == "COST_ACCOUNT_IS_PROJECT_DEFAULT"
    status, anyway = _call(
        defaulted, "DELETE", "/api/projects/p1/cost/accounts/CA-1", {"expected_revision": 1}
    )
    assert status == 409, anyway
    assert anyway["code"] == "COST_ACCOUNT_IS_PROJECT_DEFAULT"
    status, usage = _call(defaulted, "GET", "/api/projects/p1/cost/accounts/CA-1/usage")
    assert usage["is_project_default"] is True
    # The project's pointer and the register's own Default marker are different rows, and the dialog has
    # to tell them apart: the pointer is refused, the marker merges.
    assert usage["is_register_default"] is False
    status, surviving = _call(defaulted, "GET", "/api/projects/p1/cost/accounts/CA-1")
    assert status == 200 and surviving["revision"] == 1

    # Usage of an account this register never had is not a zero-filled dialog: the dialog is only ever
    # shown for a row the register can name.
    status, phantom = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-NOPE/usage")
    assert status == 404, phantom
    assert phantom["code"] == "COST_ACCOUNT_NOT_FOUND"

    # A non-integer revision is a malformed request, not a zero. The cost block maps any malformed
    # request to COST_REQUEST_INVALID (:6458-6461), which is what every sibling clause answers too, so
    # this asserts the served code rather than the name the clause raises internally.
    status, invalid = _call(
        router,
        "POST",
        "/api/projects/p1/cost/accounts/CA-1/merge",
        {"replacement_account_id": "CA-2", "expected_revision": "one"},
    )
    assert status == 400, invalid
    assert invalid["code"] == "COST_REQUEST_INVALID"

    status, surviving = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-1")
    assert status == 200 and surviving["revision"] == 1

    # The register's own marker rides along with the merge instead of vanishing with the source row.
    assert (
        _call(router, "POST", "/api/projects/p1/cost/accounts/CA-1/default", {"expected_revision": 1})[0]
        == 200
    )
    status, marked_usage = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-1/usage")
    assert marked_usage["is_register_default"] is True, marked_usage
    assert marked_usage["is_project_default"] is False, marked_usage
    status, merged = _call(
        router,
        "POST",
        "/api/projects/p1/cost/accounts/CA-1/merge",
        {"replacement_account_id": "CA-2", "expected_revision": 2},
    )
    assert status == 200, merged
    assert merged["moved"]["default_marker"] == 1, merged
    carried = {item["account_id"]: item for item in merged["cost_accounts"]}
    assert carried["CA-2"]["is_default"] is True and carried["CA-2"]["revision"] == 2, carried
    assert "CA-1" not in carried, carried
    status, marker_history = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-2/history")
    assert [event["event_type"] for event in marker_history["events"]] == [
        "created",
        "default_changed",
    ], marker_history
    status, retired = _call(router, "GET", "/api/projects/p1/cost/accounts/CA-1")
    assert status == 404, retired


def test_cost_http_new_expense_takes_the_project_default_at_insert_only() -> None:
    # Help's Project Details / Defaults tab: "You can specify a project's default cost account. This cost
    # account will be used for resource assignments to activities and project expenses in the open project"
    # (`pages.txt:14019-14020`), and the note under it: "The default cost account is only used for new
    # resource assignments to activities and new project expenses. Changing this setting does not affect
    # existing resource assignments to activities or existing project expenses" (`:14030-14032`). Only the
    # route can see the project record, so only the route may apply it - and only to the row being created.
    connection = sqlite3.connect(":memory:")
    store = SQLiteCostStore(connection)
    store.initialize()
    router = routes(store=store, default_cost_account="CA-DEFAULT")
    for account_id in ("CA-DEFAULT", "CA-CHOSEN"):
        assert _call(
            router,
            "POST",
            "/api/projects/p1/cost/accounts",
            _account(
                account_id=account_id,
                name=f"Cost {account_id}",
                idempotency_key=f"key-{account_id}",
            ),
        )[0] == 200

    status, blank = _call(
        router,
        "POST",
        "/api/projects/p1/cost/expenses",
        _expense(cost_account_id=None, idempotency_key="expense-key-blank"),
    )
    assert status == 200, blank
    assert blank["cost_account_id"] == "CA-DEFAULT", blank

    # A named account is never overridden. A default is a default, not a mandate.
    status, named = _call(
        router,
        "POST",
        "/api/projects/p1/cost/expenses",
        _expense(
            expense_id="EX-2",
            cost_account_id="CA-CHOSEN",
            idempotency_key="expense-key-named",
        ),
    )
    assert status == 200, named
    assert named["cost_account_id"] == "CA-CHOSEN", named

    # Moving the pointer afterwards changes nothing that is already stored (:14030-14032).
    moved = routes(store=store, default_cost_account="CA-CHOSEN")
    status, stored = _call(moved, "GET", "/api/projects/p1/cost/expenses/EX-1")
    assert status == 200 and stored["cost_account_id"] == "CA-DEFAULT", stored

    # Help's Clear on the Defaults page (:35749) means the next expense has no cost account at all.
    cleared = routes(store=store, default_cost_account="")
    status, orphan = _call(
        cleared,
        "POST",
        "/api/projects/p1/cost/expenses",
        _expense(
            expense_id="EX-3",
            cost_account_id=None,
            idempotency_key="expense-key-cleared",
        ),
    )
    assert status == 200 and orphan["cost_account_id"] is None, orphan

    # And a pointer this register has never had is answered the same way, not with a dangling attribution:
    # the project record validates its pointer against the P6 cost-account master
    # (application/project_lifecycle.py:1275-1289 -> p6_cost_account_repository.py:144-158), so the two lists
    # can disagree, and inventing a register row to satisfy a pointer would add an account nobody asked for.
    ghost = routes(store=store, default_cost_account="CA-NEVER-IN-THIS-REGISTER")
    status, ghosted = _call(
        ghost,
        "POST",
        "/api/projects/p1/cost/expenses",
        _expense(
            expense_id="EX-4",
            cost_account_id=None,
            idempotency_key="expense-key-ghost",
        ),
    )
    assert status == 200 and ghosted["cost_account_id"] is None, ghosted

    # The contrast is deliberate: an unknown id the caller *named* is a refusal, not a silent blank.
    status, phantom = _call(
        ghost,
        "POST",
        "/api/projects/p1/cost/expenses",
        _expense(
            expense_id="EX-5",
            cost_account_id="CA-NEVER-IN-THIS-REGISTER",
            idempotency_key="expense-key-phantom",
        ),
    )
    assert status == 404 and phantom["code"] == "COST_ACCOUNT_NOT_FOUND", phantom
