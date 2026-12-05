"""Deleting a financial period, exactly as the Administration Guide describes it.

Authority: *P6 Professional Administration Guide*, G57530-01 (October 9, 2026),
Chapter 7 "Managing Financial Periods (P6 Professional Only)", printed pp. 54-57:

* p. 55, p. 56, p. 57 repeat one note: "You must have the Add/Edit/Delete
  Financial Period Calendars global privilege to add or edit data in the
  Financial Periods dialog box."  The box itself is catalogued on p. 67
  (``global.add_edit_delete_financial_period_calendars``).
* p. 56: "The start and end dates of a financial period cannot overlap existing
  financial period dates."
* p. 57 "Delete a financial period": select the period, click Delete, with the
  qualifier "You cannot delete a financial period that contains past period
  actual data for at least one project. If you attempt to delete multiple
  financial periods at the same time, none of the financial periods will be
  deleted if any period contains past period actual data."

``tests/test_p6_financial_period_repository.py`` and
``tests/test_p6_financial_period_api.py`` cover the store and the typed boundary;
this file drives the shipped composition over HTTP, which is where the dialog's
Delete button lives, so a green run means the register really loses the row,
really keeps a row that still carries actuals, and really refuses the command for
a profile that does not hold the box.

Every account and profile created here is deleted before the test returns, and
every period is deleted again except where a scenario is *about* a period that
must survive; the final assertions compare the user list, the profile list and
the period register with the baseline read first.
The platform-owner persona is reproduced through the store because no route may
remove it.  Passwords below are throwaway test values, never the owner's.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
P6 = f"/api/projects/{PROJECT}/p6"

# The product owner of the deployed Preview holds ``global_admin``; the preview
# composition has no such demo persona, so the owner identity is composed here.
OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)
PASSWORD = "Fin-2026-Test-1"  # throwaway, never the owner's
PERIODS_PRIVILEGE = "global.add_edit_delete_financial_period_calendars"
READ_ONLY_PROFILE = "sp-global-read-only"
# An activity of the seeded reference schedule; period actuals hang off a real one.
ACTIVITY = "A140"


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
):
    raw = b"" if body is None else json.dumps(body).encode()
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "HTTP_HOST": "preview",
        "wsgi.url_scheme": "http",
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


def _register(runtime, cookie: str) -> list[str]:
    """The period register as the Financial Periods dialog lists it."""

    status, body = _request(runtime.app, "GET", f"{P6}/financial-periods", cookie=cookie)
    assert status == 200, body[:400]
    return [
        item["financial_period"]["period_id"]
        for item in _json(body)["financial_periods"]
    ]


def _create_period(runtime, cookie: str, period_id: str, start: str, end: str) -> None:
    status, body = _request(
        runtime.app,
        "POST",
        f"{P6}/financial-periods",
        body={
            "period_id": period_id,
            "name": period_id,
            "start_date": start,
            "end_date": end,
            "status": "OPEN",
        },
        cookie=cookie,
    )
    assert status == 200, body[:400]


def _add_period_actual(runtime, cookie: str, actual_id: str, period_id: str) -> None:
    status, body = _request(
        runtime.app,
        "POST",
        f"{P6}/activity-period-actuals",
        body={
            "actual_id": actual_id,
            "activity_id": ACTIVITY,
            "period_id": period_id,
            "actual_units": "8",
            "actual_cost": "1200",
            "unit": "h",
            "currency": "USD",
        },
        cookie=cookie,
    )
    assert status == 200, body[:400]


def _owner_session(runtime) -> str:
    return runtime.sessions.create(OWNER).session_id


def _global_profiles(runtime, owner: str) -> list[str]:
    status, body = _request(
        runtime.app, "GET", f"{ADMIN}/security-profiles?scope=global", cookie=owner
    )
    assert status == 200, body[:400]
    return sorted(profile["profile_id"] for profile in _json(body)["profiles"])


def _listed_logins(runtime, owner: str) -> list[str]:
    status, body = _request(runtime.app, "GET", f"{ADMIN}/users", cookie=owner)
    assert status == 200, body[:400]
    return sorted(user["login_name"] for user in _json(body)["users"])


def _create_account(runtime, owner: str, login_name: str) -> str:
    status, body = _request(
        runtime.app,
        "POST",
        f"{ADMIN}/users",
        body={
            "login_name": login_name,
            "personal_name": f"Financial {login_name}",
            "password": PASSWORD,
            "modules": ["engineering"],
        },
        cookie=owner,
    )
    assert status == 200, body[:400]
    return str(_json(body)["user"]["user_id"])


def _create_profile(runtime, owner: str, *, name: str, privileges: list[str]) -> str:
    status, body = _request(
        runtime.app,
        "POST",
        f"{ADMIN}/security-profiles",
        body={"scope": "global", "name": name, "privileges": privileges},
        cookie=owner,
    )
    assert status == 200, body[:400]
    return _json(body)["profile"]["profile_id"]


def _assign(runtime, owner: str, user_id: str, profile_id: str | None) -> None:
    body: dict = {"scope": "global"}
    if profile_id is None:
        body["remove"] = True
    else:
        body["profile_id"] = profile_id
    status, response = _request(
        runtime.app, "PUT", f"{ADMIN}/users/{user_id}/profiles", body=body, cookie=owner
    )
    assert status == 200, response[:400]


def _member_session(runtime, user_id: str, *, roles: frozenset[str]) -> str:
    # CUBI has no Administration route for project membership yet, so the
    # membership row is written through the preview store; every claim below is
    # still made over HTTP.
    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    return runtime.sessions.create(
        DemoUser(user_id, "Financial User", "کاربر آزمون", "planner", roles)
    ).session_id


def _delete_account(runtime, owner: str, user_id: str) -> None:
    status, body = _request(runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner)
    assert status == 200, body[:400]


def _delete_profile(runtime, owner: str, profile_id: str) -> None:
    status, body = _request(
        runtime.app, "DELETE", f"{ADMIN}/security-profiles/{profile_id}", cookie=owner
    )
    assert status == 200, body[:400]


def test_a_selected_period_leaves_the_register(tmp_path: Path) -> None:
    """G57530-01 p. 57: "In the list of financial periods, select the period you
    want to delete. Click Delete."  The register is the only place a period lives,
    so the row has to be gone for every reader afterwards."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline = _register(runtime, owner)
        _create_period(runtime, owner, "V26-FP-DEL", "2027-01-01", "2027-01-31")
        assert _register(runtime, owner) == baseline + ["V26-FP-DEL"]

        status, body = _request(
            runtime.app, "DELETE", f"{P6}/financial-periods/V26-FP-DEL", cookie=owner
        )
        assert status == 200, body[:400]
        deleted = _json(body)
        assert deleted["kind"] == "p6_financial_period"
        assert deleted["financial_period"]["period_id"] == "V26-FP-DEL"
        assert deleted["contract_version"] == "p6-financial-period-api.v1"

        assert _register(runtime, owner) == baseline
        status, body = _request(
            runtime.app, "GET", f"{P6}/financial-periods/V26-FP-DEL", cookie=owner
        )
        assert status == 404, body[:200]
        assert _json(body)["code"] == "P6_FINANCIAL_PERIOD_NOT_FOUND"

        # Deleting what is already gone reports the same not-found answer the
        # dialog shows for a row that another user removed.
        status, body = _request(
            runtime.app, "DELETE", f"{P6}/financial-periods/V26-FP-DEL", cookie=owner
        )
        assert status == 404, body[:200]
        assert _register(runtime, owner) == baseline
    finally:
        runtime.close()


def test_a_period_with_past_period_actuals_cannot_be_deleted(tmp_path: Path) -> None:
    """p. 57: "You cannot delete a financial period that contains past period
    actual data for at least one project."  The refusal names the period so the
    dialog can say which selection has to stay."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline = _register(runtime, owner)
        _create_period(runtime, owner, "V26-FP-LOCK", "2027-02-01", "2027-02-28")
        _add_period_actual(runtime, owner, "V26-FP-LOCK-ACT", "V26-FP-LOCK")

        status, body = _request(
            runtime.app, "DELETE", f"{P6}/financial-periods/V26-FP-LOCK", cookie=owner
        )
        assert status == 409, body[:400]
        payload = _json(body)
        assert payload["code"] == "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS", payload
        assert payload["retryable"] is False, payload
        assert payload["details"]["period_id"] == "V26-FP-LOCK", payload

        # The blocked period is still there, with its actuals intact.
        assert _register(runtime, owner) == baseline + ["V26-FP-LOCK"]
        status, body = _request(
            runtime.app,
            "GET",
            f"{P6}/activity-period-actuals?period_id=V26-FP-LOCK",
            cookie=owner,
        )
        assert status == 200, body[:400]
        assert len(_json(body)["activity_period_actuals"]) == 1
    finally:
        runtime.close()


def test_a_batch_selection_deletes_none_of_itself_when_one_period_is_blocked(
    tmp_path: Path,
) -> None:
    """p. 57: "If you attempt to delete multiple financial periods at the same
    time, none of the financial periods will be deleted if any period contains
    past period actual data."”"""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline = _register(runtime, owner)
        for index, period_id in enumerate(("V26-FP-B1", "V26-FP-B2", "V26-FP-B3")):
            _create_period(
                runtime, owner, period_id, f"2027-0{index + 3}-01", f"2027-0{index + 3}-28"
            )
        _add_period_actual(runtime, owner, "V26-FP-B2-ACT", "V26-FP-B2")
        registered = _register(runtime, owner)
        assert registered == baseline + ["V26-FP-B1", "V26-FP-B2", "V26-FP-B3"]

        status, body = _request(
            runtime.app,
            "DELETE",
            f"{P6}/financial-periods",
            body={"period_ids": ["V26-FP-B1", "V26-FP-B2", "V26-FP-B3"]},
            cookie=owner,
        )
        assert status == 409, body[:400]
        assert _json(body)["code"] == "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS", body[:300]
        assert _register(runtime, owner) == registered, "a blocked member must roll the batch back"

        # The unblocked part of the selection deletes in one action afterwards.
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{P6}/financial-periods",
            body={"period_ids": ["V26-FP-B1", "V26-FP-B3"]},
            cookie=owner,
        )
        assert status == 200, body[:400]
        payload = _json(body)
        assert payload["kind"] == "p6_financial_period_batch_delete"
        assert payload["deleted_period_ids"] == ["V26-FP-B1", "V26-FP-B3"], payload
        assert _register(runtime, owner) == baseline + ["V26-FP-B2"]

        # A batch that names a period the register does not have fails the same
        # way: the action is refused before any row is removed.
        _create_period(runtime, owner, "V26-FP-B4", "2027-06-01", "2027-06-30")
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{P6}/financial-periods",
            body={"period_ids": ["V26-FP-B4", "V26-FP-GHOST"]},
            cookie=owner,
        )
        assert status == 404, body[:400]
        assert _json(body)["code"] == "FINANCIAL_PERIOD_NOT_FOUND", body[:300]
        assert _register(runtime, owner) == baseline + ["V26-FP-B2", "V26-FP-B4"]

        # Only the period with past actuals is left behind, which is the rule of
        # p. 57 rather than litter: each scenario gets its own temporary database.
        status, body = _request(
            runtime.app, "DELETE", f"{P6}/financial-periods/V26-FP-B4", cookie=owner
        )
        assert status == 200, body[:200]
        assert _register(runtime, owner) == baseline + ["V26-FP-B2"]
    finally:
        runtime.close()


def test_period_dates_may_not_overlap_the_register(tmp_path: Path) -> None:
    """p. 56: "The start and end dates of a financial period cannot overlap
    existing financial period dates."”"""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline = _register(runtime, owner)
        _create_period(runtime, owner, "V26-FP-Q1", "2028-01-01", "2028-01-31")

        status, body = _request(
            runtime.app,
            "POST",
            f"{P6}/financial-periods",
            body={
                "period_id": "V26-FP-Q2",
                "name": "V26-FP-Q2",
                "start_date": "2028-01-15",
                "end_date": "2028-02-14",
                "status": "OPEN",
            },
            cookie=owner,
        )
        assert status == 409, body[:400]
        assert _json(body)["code"] == "OVERLAPPING_FINANCIAL_PERIOD", body[:300]
        assert _register(runtime, owner) == baseline + ["V26-FP-Q1"]

        # Touching the edge is not overlapping: the next period starts the day
        # after the stored one ends.
        _create_period(runtime, owner, "V26-FP-Q3", "2028-02-01", "2028-02-29")
        assert _register(runtime, owner) == baseline + ["V26-FP-Q1", "V26-FP-Q3"]
        for period_id in ("V26-FP-Q1", "V26-FP-Q3"):
            status, body = _request(
                runtime.app, "DELETE", f"{P6}/financial-periods/{period_id}", cookie=owner
            )
            assert status == 200, body[:200]
        assert _register(runtime, owner) == baseline
    finally:
        runtime.close()


def test_period_writes_need_the_financial_period_calendars_box(tmp_path: Path) -> None:
    """The note repeated on pp. 55-57 makes one box own the whole dialog, so the
    delete path answers to ``Add/Edit/Delete Financial Period Calendars`` (p. 67,
    committed inside G57535-02 at p. 487) exactly as the add path does."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline_users = _listed_logins(runtime, owner)
        baseline_profiles = _global_profiles(runtime, owner)
        baseline = _register(runtime, owner)
        _create_period(runtime, owner, "V26-FP-GATE", "2029-01-01", "2029-01-31")

        user_id = _create_account(runtime, owner, "fin.gate")
        client = _member_session(runtime, user_id, roles=frozenset({"planner"}))

        for method, path, body in (
            (
                "POST",
                f"{P6}/financial-periods",
                {
                    "period_id": "V26-FP-GATE-2",
                    "name": "V26-FP-GATE-2",
                    "start_date": "2029-02-01",
                    "end_date": "2029-02-28",
                    "status": "OPEN",
                },
            ),
            ("DELETE", f"{P6}/financial-periods/V26-FP-GATE", None),
            (
                "DELETE",
                f"{P6}/financial-periods",
                {"period_ids": ["V26-FP-GATE"]},
            ),
        ):
            status, raw = _request(runtime.app, method, path, body=body, cookie=client)
            assert status == 403, (method, path, raw[:300])
            payload = _json(raw)
            assert payload["code"] == "PRIVILEGE_DENIED", payload
            details = payload["details"]
            assert details["privilege"] == PERIODS_PRIVILEGE, details
            assert details["reason"] == "profile-denied", details
            assert details["help_page"] == 67, details
            assert details["v26_page"] == 487, details
        # Reads stay open: p. 54 describes the register as something users look at.
        status, raw = _request(runtime.app, "GET", f"{P6}/financial-periods", cookie=client)
        assert status == 200, raw[:300]
        assert _register(runtime, owner) == baseline + ["V26-FP-GATE"]

        granted = _create_profile(
            runtime, owner, name="Financial periods", privileges=[PERIODS_PRIVILEGE]
        )
        _assign(runtime, owner, user_id, granted)
        status, raw = _request(
            runtime.app,
            "POST",
            f"{P6}/financial-periods",
            body={
                "period_id": "V26-FP-GATE-2",
                "name": "V26-FP-GATE-2",
                "start_date": "2029-02-01",
                "end_date": "2029-02-28",
                "status": "OPEN",
            },
            cookie=client,
        )
        assert status == 200, raw[:400]
        assert _register(runtime, owner) == baseline + ["V26-FP-GATE", "V26-FP-GATE-2"]

        status, raw = _request(
            runtime.app, "DELETE", f"{P6}/financial-periods/V26-FP-GATE-2", cookie=client
        )
        assert status == 200, raw[:400]
        assert _register(runtime, owner) == baseline + ["V26-FP-GATE"]

        # Taking the box away takes the command back with it.
        _assign(runtime, owner, user_id, READ_ONLY_PROFILE)
        status, raw = _request(
            runtime.app, "DELETE", f"{P6}/financial-periods/V26-FP-GATE", cookie=client
        )
        assert status == 403, raw[:300]
        assert _json(raw)["details"]["privilege"] == PERIODS_PRIVILEGE

        # p. 57's other qualifier: deleting several selected periods at once.
        _assign(runtime, owner, user_id, granted)
        status, raw = _request(
            runtime.app,
            "DELETE",
            f"{P6}/financial-periods",
            body={"period_ids": ["V26-FP-GATE"]},
            cookie=client,
        )
        assert status == 200, raw[:400]
        assert _register(runtime, owner) == baseline

        _assign(runtime, owner, user_id, None)
        _delete_account(runtime, owner, user_id)
        _delete_profile(runtime, owner, granted)
        assert _listed_logins(runtime, owner) == baseline_users
        assert _global_profiles(runtime, owner) == baseline_profiles
        assert _register(runtime, owner) == baseline
    finally:
        runtime.close()


def test_the_platform_owner_deletes_periods_under_a_restricted_profile(
    tmp_path: Path,
) -> None:
    """The owner invariant, on the delete path: a ``global_admin`` account keeps
    every command even when the profile assigned to it grants nothing (the
    environment owner is the authority Chapter 8 is written against)."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner_session(runtime)
        baseline = _register(runtime, owner)
        _create_period(runtime, owner, "V26-FP-OWNER", "2030-01-01", "2030-01-31")

        user_id = _create_account(runtime, owner, "fin.owner")
        _assign(runtime, owner, user_id, READ_ONLY_PROFILE)
        admin = _member_session(
            runtime, user_id, roles=frozenset({"global_admin", "project_admin", "planner"})
        )
        status, raw = _request(
            runtime.app, "GET", f"{ADMIN}/security/effective", cookie=admin
        )
        assert status == 200, raw[:400]
        effective = _json(raw)
        assert effective["global_profile_id"] == READ_ONLY_PROFILE, effective
        # The effective set of an owner account is the whole catalogue by design
        # (p. 67: an Admin Superuser holds every global privilege), and the row is
        # marked protected so no profile edit can shrink it.
        assert effective["protected"] is True, effective
        assert PERIODS_PRIVILEGE in effective["effective_privileges"]["global"], effective

        status, raw = _request(
            runtime.app, "DELETE", f"{P6}/financial-periods/V26-FP-OWNER", cookie=admin
        )
        assert status == 200, raw[:400]
        assert _register(runtime, owner) == baseline

        _assign(runtime, owner, user_id, None)
        _delete_account(runtime, owner, user_id)
        assert _register(runtime, owner) == baseline
    finally:
        runtime.close()
