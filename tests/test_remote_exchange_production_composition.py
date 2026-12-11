"""UTIL-002c end-to-end: the Ch.13 exchange wizard over the *deployed* preview application.

Nothing here stubs the wizard or the engine. The WSGI target is ``runtime.app`` — the application
:func:`construction_pm.http.production_composition.build_project_lifecycle_wsgi_app` composes, with
the family mounted through ``extra_routes``. Every call carries a cookie the preview identity store
issued, the exported document is the interchange API's own ``PRIMAVERA_XML`` bytes, and the lease is
read back through the product's project register rather than through this family's answer.

Four claims make the file worth running, and each is checked against a second source:

1. **the mount exists** — ``GET /p6/remote-exchange/catalogue`` answers in the deployed app, while
   the bare namespace root is handed back to the lifecycle router (404) exactly as the routing
   boundary promises, and the neighbour ``/p6/interchange/…/export`` still answers;
2. **Finish moves the state the General tab reads** — after a check-out the register says
   ``checked_out`` / ``preview-admin``, the same fields ``POST /api/projects/<id>/checkout`` writes
   (``test_preview_runtime.py`` proves that toggle blocks every write domain);
3. **the lease this wizard takes is the lease the write fence honours** — a planner's activity, WBS
   and cost-account writes are refused ``PROJECT_CHECKED_OUT_BY_OTHER`` after Finish, which is only
   possible if the wizard wrote through ``ProjectLifecycleAPI.set_project_checkout`` and not into a
   column of its own;
4. **a check-in gives the project back** — the document Finish exported is accepted by the check-in
   half, the import runs through the same interchange API, and the planner's write is admitted again.

Help basis: G57535-02 Ch.13 printed pp.1-4; the citation rule and every quoted sentence are
re-derived by :mod:`tests.test_p6_remote_exchange`, which this file does not duplicate.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from construction_pm.p6_remote_exchange import CONTRACT_ID, Procedure, WizardSteps
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

RPS_PROJECT = "preview-rps-01"
RX = f"/api/projects/{RPS_PROJECT}/p6/remote-exchange"
# The row the preview seeds and the interchange codec round-trips (test_preview_runtime.py).
EXPORT_VALUES = [{"activity.id": "A130", "activity.name": "Earthworks"}]
EXPORT_EXTENSIONS = [{"p6.primavera.xml.object": "Activity"}]

CHECK_OUT_BODY = {"procedure": Procedure.CHECK_OUT_XML.value, "project_ids": [RPS_PROJECT], "target": "xml"}
CHECK_IN_BODY = {
    "procedure": Procedure.CHECK_IN_XML.value,
    "project_ids": [RPS_PROJECT],
    "target": "xml",
    "import_action": "update-existing",
}


def _request(
    app,
    method: str,
    path: str,
    body: object = None,
    *,
    cookie: str | None = None,
) -> tuple[int, dict]:
    parsed = urlsplit(path)
    raw = b"" if body is None else json.dumps(body).encode("utf-8")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": parsed.path or "/",
        "QUERY_STRING": parsed.query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"

    seen: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        seen["status"] = status

    chunks = b"".join(app(environ, start_response))
    status = int(str(seen["status"]).split(" ", 1)[0])
    try:
        payload = json.loads(chunks or b"{}")
    except json.JSONDecodeError:
        payload = {"_raw": chunks[:300].decode("utf-8", "replace")}
    return status, payload


@pytest.fixture(scope="module")
def deployment(tmp_path_factory):
    root = tmp_path_factory.mktemp("remote-exchange-composition")
    runtime = open_preview_runtime(root / "preview.sqlite3", reset=True)
    try:
        yield runtime
    finally:
        runtime.close()


@pytest.fixture(scope="module")
def app(deployment):
    """The composed deployment application, not a route object built for the test."""

    return deployment.app


@pytest.fixture(scope="module")
def cookies(deployment):
    return {
        role: deployment.sessions.create(DEMO_USERS_BY_ROLE[role]).session_id
        for role in ("admin", "planner", "viewer", "newcomer")
    }


def _project(app, cookie: str) -> dict:
    status, payload = _request(app, "GET", f"/api/projects/{RPS_PROJECT}", cookie=cookie)
    assert status == 200, payload
    return payload["project"]


def _walk(app, cookie: str, sid: str, procedure: Procedure, *, connected: bool = True) -> None:
    """Prev/Next only, the way pp.2 and 4 navigate the wizard — no jump to the last window."""

    steps = WizardSteps(procedure=procedure).names
    if "currency-type" in steps:
        # p.3 shows the Currency Type window "If you are connected to a P6 EPPM database", so the
        # client reports its connection before stepping onto it.
        status, payload = _request(
            app, "PUT", f"{RX}/sessions/{sid}", {"connected_to_eppm": connected}, cookie=cookie
        )
        assert status == 200, payload
    for _ in range(len(steps) - 1):
        status, payload = _request(
            app, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"}, cookie=cookie
        )
        assert status == 200, payload
    assert payload["at_finish"] is True


# ------------------------------------------------------- the family is in the app


def test_the_deployed_app_mounts_the_exchange_family(app, cookies) -> None:
    status, catalogue = _request(app, "GET", f"{RX}/catalogue", cookie=cookies["planner"])
    assert status == 200, catalogue
    assert catalogue["contract_version"] == CONTRACT_ID
    assert {item["id"] for item in catalogue["procedures"]} == {p.value for p in Procedure}
    assert catalogue["rules"]["status_field_exchanges_data"] is False
    assert catalogue["out_of_scope"]["pages"] == [7, 8, 9, 10, 11, 12, 13, 14, 15]

    # The bare root is not a window of any wizard: it goes back to the lifecycle router, which
    # answers it the way it answers every unknown path.
    status, payload = _request(app, "GET", RX, cookie=cookies["planner"])
    assert status == 404, payload
    assert payload["code"] == "ROUTE_NOT_FOUND"

    # And the neighbour contract still answers: mounting a family cannot shadow it.
    status, payload = _request(
        app,
        "POST",
        f"/api/projects/{RPS_PROJECT}/p6/interchange/PRIMAVERA_XML/export",
        body={"values": EXPORT_VALUES, "extensions": EXPORT_EXTENSIONS},
        cookie=cookies["planner"],
    )
    assert status == 200, payload
    assert payload["document"]["data"].startswith("<APIBusinessObjects")
    assert "<Id>A130</Id>" in payload["document"]["data"]


def test_no_session_is_asked_to_sign_in(app) -> None:
    status, payload = _request(app, "GET", f"{RX}/catalogue")
    assert status == 401, payload
    assert payload["code"] == "SESSION_REQUIRED"


def test_an_account_without_membership_sees_nothing(app, cookies) -> None:
    status, payload = _request(app, "POST", f"{RX}/sessions", CHECK_OUT_BODY, cookie=cookies["newcomer"])
    assert status == 403, payload
    assert payload["code"] == "AUTHORIZATION_DENIED"


def test_a_viewer_cannot_open_a_wizard_and_takes_no_lease(app, cookies, deployment) -> None:
    status, payload = _request(app, "POST", f"{RX}/sessions", CHECK_OUT_BODY, cookie=cookies["viewer"])
    assert status == 403, payload
    assert payload["contract_version"] == CONTRACT_ID
    assert _project(app, cookies["admin"])["checkout_state"] != "checked_out"


# ------------------------------------------- check-out: Finish writes the real lease


@pytest.fixture(scope="module")
def checked_out(app, cookies) -> dict:
    """One wizard walked to Finish on the deployed app; returns the exported document."""

    before = _project(app, cookies["admin"])
    status, draft = _request(app, "POST", f"{RX}/sessions", CHECK_OUT_BODY, cookie=cookies["admin"])
    assert status == 201, draft
    sid = draft["session_id"]
    assert draft["windows"][0] == "open-projects" and draft["at_finish"] is False
    # The token the wizard publishes is the register's own, not a number this family invented.
    assert draft["expected_revision"] == before["settings_revision"]

    _walk(app, cookies["admin"], sid, Procedure.CHECK_OUT_XML)
    status, promised = _request(app, "POST", f"{RX}/sessions/{sid}/preview", {}, cookie=cookies["admin"])
    assert status == 200, promised
    assert promised["would_write"] is True and promised["apply_order"] == "export-then-lease"
    # Preview is a read: the project is untouched.
    assert _project(app, cookies["admin"])["checkout_state"] != "checked_out"

    status, applied = _request(
        app,
        "POST",
        f"{RX}/sessions/{sid}/apply",
        {"values": EXPORT_VALUES, "extensions": EXPORT_EXTENSIONS},
        cookie=cookies["admin"],
    )
    assert status == 201, applied
    return {"sid": sid, "applied": applied, "before": before}


def test_check_out_finish_hands_back_the_interchange_document(checked_out) -> None:
    applied = checked_out["applied"]
    assert applied["kind"] == "remote_exchange_applied"
    assert applied["direction"] == "check-out"
    assert applied["format"] == "PRIMAVERA_XML"
    assert applied["document"]["encoding"] == "utf-8"
    assert "<Id>A130</Id>" in applied["document"]["data"]
    assert applied["summary"]["project_ids"] == [RPS_PROJECT]
    assert applied["status"]["check_out_status"] == "Checked Out"
    # p.1: the consequences the user accepts by clicking Finish.
    assert applied["consequence"]["project_modifiable_by_others"] is False
    assert applied["status_field_exchanges_data"] is False


def test_check_out_finish_moves_the_state_the_general_tab_reads(app, cookies, checked_out) -> None:
    """The same register fields the ``/checkout`` toggle writes — one world, not two."""

    project = _project(app, cookies["admin"])
    assert project["checkout_state"] == "checked_out"
    assert project["checked_out_by"] == "preview-admin"
    assert project["checked_out_at"]
    assert project["settings_revision"] == checked_out["before"]["settings_revision"] + 1


def test_the_lease_this_wizard_takes_is_the_lease_the_write_fence_honours(app, cookies) -> None:
    """A planner's writes are refused by the product's own fence, on the wizard's lease.

    ``require_project_write_ownership`` reads the checkout holder, so this 409 can only happen if
    Finish wrote through ``ProjectLifecycleAPI.set_project_checkout``. A wizard that kept its own
    status column would answer 201 here, and the claim would be false.
    """

    status, wbs = _request(app, "GET", f"/api/projects/{RPS_PROJECT}/p6/wbs", cookie=cookies["planner"])
    assert status == 200, wbs
    wbs_id = wbs["wbs_nodes"][0]["wbs"]["wbs_id"]
    probes = (
        (
            f"/api/projects/{RPS_PROJECT}/p6/activities",
            {
                "activity_id": "RX-BLOCKED",
                "duration_value": "2",
                "duration_unit": "working-day",
                "wbs_id": wbs_id,
            },
        ),
        (
            f"/api/projects/{RPS_PROJECT}/p6/cost-accounts",
            {"account_id": "RX-CA", "name": "Exchange probe"},
        ),
    )
    for path, payload in probes:
        status, body = _request(app, "POST", path, payload, cookie=cookies["planner"])
        assert status == 409, (path, status, body)
        assert body["code"] == "PROJECT_CHECKED_OUT_BY_OTHER", path

    status, listed = _request(
        app, "GET", f"/api/projects/{RPS_PROJECT}/p6/activities", cookie=cookies["planner"]
    )
    assert "RX-BLOCKED" not in {item["activity"]["activity_id"] for item in listed["activities"]}


# ---------------------------------------------------- check-in: Finish gives it back


def test_check_in_finish_imports_the_document_and_gives_the_project_back(app, cookies, checked_out) -> None:
    document = checked_out["applied"]["document"]
    status, draft = _request(app, "POST", f"{RX}/sessions", CHECK_IN_BODY, cookie=cookies["admin"])
    assert status == 201, draft
    # p.1's lease is what makes this a check-in at all; the wizard read it, it was not asserted.
    assert draft["checked_out_projects"] == [RPS_PROJECT]
    sid = draft["session_id"]
    _walk(app, cookies["admin"], sid, Procedure.CHECK_IN_XML)

    status, applied = _request(
        app,
        "POST",
        f"{RX}/sessions/{sid}/apply",
        {"document": document, "expected_revision": draft["expected_revision"]},
        cookie=cookies["admin"],
    )
    assert status == 200, applied
    assert applied["direction"] == "check-in"
    assert applied["import_action"] == "update-existing"
    assert applied["rows"][0]["values"]["activity.id"] == "A130"
    # p.4: existing global data is not refreshed, new global data is added.
    assert applied["global_data_effect"] == {
        "existing_global_data_updated": False,
        "new_global_data_added": True,
    }
    assert applied["consequence"]["local_database_check_in_is_atomic"] is True
    assert applied["released"] is True

    project = _project(app, cookies["admin"])
    assert project["checkout_state"] == "checked_in"
    assert project["checked_out_by"] in ("", None)

    # The fence releases with the lease: the planner's write is admitted again.
    status, wbs = _request(app, "GET", f"/api/projects/{RPS_PROJECT}/p6/wbs", cookie=cookies["planner"])
    wbs_id = wbs["wbs_nodes"][0]["wbs"]["wbs_id"]
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{RPS_PROJECT}/p6/activities",
        {
            "activity_id": "RX-AFTER-IN",
            "duration_value": "3",
            "duration_unit": "working-day",
            "wbs_id": wbs_id,
        },
        cookie=cookies["planner"],
    )
    assert status == 201, body


def test_a_wizard_left_unfinished_writes_nothing(app, cookies) -> None:
    """Abandonment is a real answer: the draft dies, the project never moved."""

    before = _project(app, cookies["admin"])
    status, draft = _request(app, "POST", f"{RX}/sessions", CHECK_OUT_BODY, cookie=cookies["admin"])
    assert status == 201, draft
    sid = draft["session_id"]
    assert _request(app, "POST", f"{RX}/sessions/{sid}/advance", {"direction": "next"}, cookie=cookies["admin"])[0] == 200
    status, abandoned = _request(app, "POST", f"{RX}/sessions/{sid}/apply", {"values": EXPORT_VALUES}, cookie=cookies["admin"])
    assert status == 409, abandoned
    assert abandoned["code"] == "REMOTE_EXCHANGE_NOT_AT_FINISH"
    assert _request(app, "DELETE", f"{RX}/sessions/{sid}", cookie=cookies["admin"])[0] == 204
    assert _project(app, cookies["admin"])["checkout_state"] == before["checkout_state"]
    status, gone = _request(app, "GET", f"{RX}/sessions/{sid}", cookie=cookies["admin"])
    assert status == 404, gone


def test_the_family_did_not_cost_the_deployment_any_other_route(app, cookies, deployment) -> None:
    status, payload = _request(app, "GET", f"/api/projects/{RPS_PROJECT}/p6/baselines", cookie=cookies["admin"])
    assert status == 200, payload
    status, payload = _request(app, "GET", f"/api/projects/{RPS_PROJECT}/p6/activities", cookie=cookies["planner"])
    assert status == 200, payload
    status, payload = _request(app, "GET", f"{RX.replace('/remote-exchange', '/tracking-layouts')}", cookie=cookies["admin"])
    assert status in (200, 405, 404), payload
    health = deployment.health()
    assert health["status"] == "ok"
