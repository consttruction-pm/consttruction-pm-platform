from __future__ import annotations

import json
import sqlite3
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE, PREVIEW_TENANT_ID

PROJECT = "preview-rps-01"
COST = f"/api/projects/{PROJECT}/cost"


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str | None = None):
    raw = b"" if body is None else json.dumps(body).encode()
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path.split("?", 1)[0],
        "QUERY_STRING": path.split("?", 1)[1] if "?" in path else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _account(**overrides):
    payload = {
        "account_id": "CA-PREVIEW-1",
        "name": "Direct costs",
        "parent_account_id": None,
        "description": "Direct project costs",
        "is_default": True,
        "idempotency_key": "idem-account-1",
    }
    payload.update(overrides)
    return payload


def _expense(**overrides):
    payload = {
        "expense_id": "EX-PREVIEW-1",
        "name": "Concrete delivery",
        "category": "material",
        "currency": "USD",
        "activity_id": "A100",
        "wbs_id": "WBS-RPS-PM",
        "cost_account_id": "CA-PREVIEW-1",
        "expense_date": "2026-11-01",
        "accrual_type": "START",
        "planned_amount": "1000.00",
        "actual_amount": "900.00",
        "remaining_amount": "100.00",
        "note": "Batch 4",
        "idempotency_key": "idem-expense-1",
    }
    payload.update(overrides)
    return payload


def test_preview_cost_accounts_expenses_and_summary_persist(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])

        status, body = _request(
            runtime.app, "GET", f"{COST}/accounts", cookie=planner.session_id
        )
        assert status == 200, body[:300]
        assert json.loads(body) == {
            "contract_version": "p6-cost-api.v1",
            "cost_accounts": [],
        }

        status, body = _request(
            runtime.app,
            "POST",
            f"{COST}/accounts",
            body=_account(),
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        created = json.loads(body)
        assert created["revision"] == 1 and created["is_default"] is True

        status, body = _request(
            runtime.app,
            "POST",
            f"{COST}/accounts/CA-PREVIEW-1/copy",
            body={
                "account_id": "CA-PREVIEW-2",
                "name": "Direct costs copy",
                "idempotency_key": "idem-copy-1",
            },
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["description"] == "Direct project costs"

        status, body = _request(
            runtime.app,
            "POST",
            f"{COST}/expenses",
            body=_expense(),
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["planned_amount"] == "1000.00"

        status, body = _request(
            runtime.app,
            "PATCH",
            f"{COST}/expenses/EX-PREVIEW-1",
            body=_expense(actual_amount="1000.00", expected_revision=1),
            cookie=planner.session_id,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["revision"] == 2

        status, body = _request(
            runtime.app,
            "PATCH",
            f"{COST}/expenses/EX-PREVIEW-1",
            body=_expense(actual_amount="1.00", expected_revision=1),
            cookie=planner.session_id,
        )
        assert status == 409, body[:300]
        assert json.loads(body)["code"] == "COST_REVISION_CONFLICT"

        status, body = _request(runtime.app, "GET", f"{COST}/summary", cookie=viewer.session_id)
        assert status == 200, body[:300]
        assert json.loads(body)["currencies"] == [
            {
                "currency": "USD",
                "planned_amount": "1000.00",
                "actual_amount": "1000.00",
                "remaining_amount": "100.00",
                "expense_count": 1,
            }
        ]

        status, body = _request(
            runtime.app,
            "POST",
            f"{COST}/expenses",
            body=_expense(expense_id="EX-PREVIEW-2", idempotency_key="idem-expense-2"),
            cookie=viewer.session_id,
        )
        assert status == 403, body[:300]

        # The WSGI layer must carry the filter query, not silently return all rows.
        status, body = _request(
            runtime.app,
            "GET",
            f"{COST}/expenses?category=material&search=concrete",
            cookie=viewer.session_id,
        )
        assert status == 200, body[:300]
        assert [item["expense_id"] for item in json.loads(body)["expenses"]] == [
            "EX-PREVIEW-1"
        ]

        status, body = _request(
            runtime.app,
            "DELETE",
            f"{COST}/accounts/CA-PREVIEW-1?expected_revision=1",
            cookie=planner.session_id,
        )
        assert status == 409, body[:300]
        assert json.loads(body)["code"] == "COST_ACCOUNT_IN_USE"

        reopened = open_preview_runtime(tmp_path / "preview.sqlite3")
        try:
            reader = reopened.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
            status, body = _request(
                reopened.app, "GET", f"{COST}/expenses", cookie=reader.session_id
            )
            assert status == 200, body[:300]
            stored = json.loads(body)["expenses"]
            assert [item["expense_id"] for item in stored] == ["EX-PREVIEW-1"]
            assert stored[0]["revision"] == 2
            status, body = _request(
                reopened.app,
                "GET",
                f"{COST}/expenses/EX-PREVIEW-1/history",
                cookie=reader.session_id,
            )
            assert status == 200, body[:300]
            assert [event["event_type"] for event in json.loads(body)["events"]] == [
                "created",
                "updated",
            ]
            status, body = _request(
                reopened.app, "GET", f"{COST}/summary", cookie=reader.session_id
            )
            assert json.loads(body)["currencies"][0]["actual_amount"] == "1000.00"
        finally:
            reopened.close()
    finally:
        runtime.close()


def test_preview_cost_merge_moves_the_assignment_and_keeps_the_next_boot_migrating(
    tmp_path: Path,
) -> None:
    """The served Del./Merge pair, witnessed the way the browser reaches it.

    Three things only a served read proves: the WSGI layer has to forward the subpath (wsgi.py:67) or the
    route sees no account id, the Planner's write and the Viewer's read share one register, and the legacy
    ``project_expense`` mirror has to move with the authoritative row or the next ``open_preview_runtime``
    aborts in ``migrate_legacy_expenses`` (preview/runtime.py:1993, cost_expense_store.py:887-894). The
    mirror is seeded by hand below because the preview register is the authoritative one and no demo row
    uses it; the deployment that still has pre-migration data is the case being protected.
    """

    database = tmp_path / "preview.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    writer = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
    assert _request(
        runtime.app, "POST", f"{COST}/accounts", body=_account(), cookie=writer.session_id
    )[0] == 200
    assert (
        _request(
            runtime.app,
            "POST",
            f"{COST}/accounts",
            body=_account(
                account_id="CA-PREVIEW-2",
                name="Subcontract",
                is_default=False,
                idempotency_key="idem-account-2",
            ),
            cookie=writer.session_id,
        )[0]
        == 200
    )
    assert _request(
        runtime.app, "POST", f"{COST}/expenses", body=_expense(), cookie=writer.session_id
    )[0] == 200
    runtime.close()

    connection = sqlite3.connect(database)
    try:
        document = {
            "tenant_id": PREVIEW_TENANT_ID,
            "project_id": PROJECT,
            "expense_id": "EX-PREVIEW-1",
            "name": "Concrete delivery",
            "category": "material",
            "currency": "USD",
            "activity_id": "A100",
            "wbs_id": "WBS-RPS-PM",
            "cost_account_id": "CA-PREVIEW-1",
            "expense_date": "2026-11-01",
            "accrual_type": "START",
            "planned_amount": "1000.00",
            "actual_amount": "900.00",
            "remaining_amount": "100.00",
            "note": "Batch 4",
        }
        connection.execute(
            "INSERT INTO project_expense "
            "(tenant_id, project_id, expense_id, idempotency_key, fingerprint, revision, expense_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                PREVIEW_TENANT_ID,
                PROJECT,
                "EX-PREVIEW-1",
                "seed-legacy-1",
                "seed-fingerprint",
                1,
                json.dumps(document),
            ),
        )
        connection.commit()
    finally:
        connection.close()

    reopened = open_preview_runtime(database)
    planner = reopened.sessions.create(DEMO_USERS_BY_ROLE["planner"])
    viewer = reopened.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
    try:
        status, usage = _request(
            reopened.app,
            "GET",
            f"{COST}/accounts/CA-PREVIEW-1/usage",
            cookie=viewer.session_id,
        )
        assert status == 200, usage[:300]
        body = json.loads(usage)
        assert body["expenses"] == 1 and body["in_use"] is True
        assert body["is_project_default"] is False
        # CA-PREVIEW-1 is the account the register marks Default, which is the case a merge has to carry
        # rather than delete.
        assert body["is_register_default"] is True, body

        # Help's refusal, then the branch the dialog offers.
        status, refused = _request(
            reopened.app,
            "DELETE",
            f"{COST}/accounts/CA-PREVIEW-1?expected_revision=1",
            cookie=planner.session_id,
        )
        assert status == 409, refused[:300]
        assert json.loads(refused)["code"] == "COST_ACCOUNT_IN_USE"
        status, reader_write = _request(
            reopened.app,
            "POST",
            f"{COST}/accounts/CA-PREVIEW-1/merge",
            body={"replacement_account_id": "CA-PREVIEW-2", "expected_revision": 1},
            cookie=viewer.session_id,
        )
        assert status == 403, reader_write[:300]

        status, merged = _request(
            reopened.app,
            "POST",
            f"{COST}/accounts/CA-PREVIEW-1/merge",
            body={
                "replacement_account_id": "CA-PREVIEW-2",
                "expected_revision": 1,
                "reason": "retiring Civil",
            },
            cookie=planner.session_id,
        )
        assert status == 200, merged[:300]
        answer = json.loads(merged)
        assert answer["moved"]["expenses"] == 1
        assert answer["moved"].get("legacy_expenses") == 1
        assert {item["account_id"] for item in answer["cost_accounts"]} == {"CA-PREVIEW-2"}
        # The register's one Default marker rode along with the merge instead of disappearing with the
        # row that held it, and it is the survivor's own row that took the revision for it.
        assert answer["moved"]["default_marker"] == 1, answer
        assert answer["cost_accounts"][0]["is_default"] is True, answer
        assert answer["cost_accounts"][0]["revision"] == 2, answer

        status, expense = _request(
            reopened.app, "GET", f"{COST}/expenses/EX-PREVIEW-1", cookie=viewer.session_id
        )
        assert status == 200, expense[:300]
        assert json.loads(expense)["cost_account_id"] == "CA-PREVIEW-2"

        status, history = _request(
            reopened.app,
            "GET",
            f"{COST}/accounts/CA-PREVIEW-1/history",
            cookie=viewer.session_id,
        )
        assert status == 200, history[:300]
        events = json.loads(history)["events"]
        assert [event["event_type"] for event in events] == ["created", "merged"]
        assert events[-1]["reason"] == "retiring Civil -> CA-PREVIEW-2"

        connection = sqlite3.connect(database)
        try:
            mirror = connection.execute(
                "SELECT expense_json FROM project_expense WHERE expense_id='EX-PREVIEW-1'"
            ).fetchone()
        finally:
            connection.close()
        assert json.loads(mirror[0])["cost_account_id"] == "CA-PREVIEW-2"

        # The hazard: a stale mirror aborts the next boot, not just this request.
        boot_again = open_preview_runtime(database)
        reader = boot_again.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        try:
            status, expenses = _request(
                boot_again.app, "GET", f"{COST}/expenses", cookie=reader.session_id
            )
            assert status == 200, expenses[:300]
            assert json.loads(expenses)["expenses"][0]["cost_account_id"] == "CA-PREVIEW-2"
        finally:
            boot_again.close()
    finally:
        reopened.close()


def test_preview_cost_new_expense_takes_the_project_default_only_at_insert(
    tmp_path: Path,
) -> None:
    """Help's Defaults-page pointer, witnessed through the served project record.

    The pointer is a row of the project record and CUBI validates it against the P6 cost-account master
    (application/project_lifecycle.py:1275-1289 -> p6_cost_account_repository.py:144-158), not against the
    Expenses register, so the witness names the account in both before it can be set. That is unit 15b's
    split seen from the other side: there the pointer is what a cost write must not move; here it is the
    thing that writes, and only for the row being added ("The default cost account is only used for new
    resource assignments to activities and new project expenses", pages.txt:14030-14032).
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    project = f"/api/projects/{PROJECT}"

    def set_default(account_id: str, cookie: str):
        summary = json.loads(_request(runtime.app, "GET", project, cookie=cookie)[1])["project"]
        return _request(
            runtime.app,
            "PATCH",
            project,
            body={
                "name": summary["name"],
                "description": summary["description"],
                "expected_revision": summary["settings_revision"],
                "default_cost_account_id": account_id,
            },
            cookie=cookie,
        )

    def mirror(account_id: str, name: str, cookie: str) -> int:
        return _request(
            runtime.app,
            "POST",
            f"/api/projects/{PROJECT}/p6/cost-accounts",
            body={"account_id": account_id, "name": name},
            cookie=cookie,
        )[0]

    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        assert _request(
            runtime.app, "POST", f"{COST}/accounts", body=_account(), cookie=cookie
        )[0] == 200
        assert (
            _request(
                runtime.app,
                "POST",
                f"{COST}/accounts",
                body=_account(
                    account_id="CA-PREVIEW-2",
                    name="Subcontract",
                    is_default=False,
                    idempotency_key="idem-account-2",
                ),
                cookie=cookie,
            )[0]
            == 200
        )
        assert mirror("CA-PREVIEW-1", "Direct costs", cookie) == 200
        status, body = set_default("CA-PREVIEW-1", cookie)
        assert status == 200, body[:300]

        # A new expense that names no cost account takes the project default (:14019-14020).
        status, body = _request(
            runtime.app,
            "POST",
            f"{COST}/expenses",
            body=_expense(cost_account_id=None, idempotency_key="idem-expense-blank"),
            cookie=cookie,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["cost_account_id"] == "CA-PREVIEW-1", body[:300]

        # A new expense that names one keeps it; the default never overrides an explicit choice.
        status, body = _request(
            runtime.app,
            "POST",
            f"{COST}/expenses",
            body=_expense(
                expense_id="EX-PREVIEW-2",
                cost_account_id="CA-PREVIEW-2",
                idempotency_key="idem-expense-named",
            ),
            cookie=cookie,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["cost_account_id"] == "CA-PREVIEW-2", body[:300]

        # "Changing this setting does not affect existing ... project expenses" (:14031-14032): both rows
        # stay where they are when the pointer moves under them.
        assert mirror("CA-PREVIEW-2", "Subcontract", cookie) == 200
        status, body = set_default("CA-PREVIEW-2", cookie)
        assert status == 200, body[:300]
        status, body = _request(
            runtime.app, "GET", f"{COST}/expenses/EX-PREVIEW-1", cookie=cookie
        )
        assert status == 200, body[:300]
        assert json.loads(body)["cost_account_id"] == "CA-PREVIEW-1", body[:300]
        status, body = _request(
            runtime.app, "GET", f"{COST}/expenses/EX-PREVIEW-2", cookie=cookie
        )
        assert json.loads(body)["cost_account_id"] == "CA-PREVIEW-2", body[:300]

        # Help's Clear (:35749) leaves the next expense with no cost account at all.
        status, body = set_default("", cookie)
        assert status == 200, body[:300]
        status, body = _request(
            runtime.app,
            "POST",
            f"{COST}/expenses",
            body=_expense(
                expense_id="EX-PREVIEW-3",
                cost_account_id=None,
                idempotency_key="idem-expense-cleared",
            ),
            cookie=cookie,
        )
        assert status == 200, body[:300]
        assert json.loads(body)["cost_account_id"] is None, body[:300]
    finally:
        runtime.close()
