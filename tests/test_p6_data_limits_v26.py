"""The Admin Preferences Data Limits tab, applied to the trees and counts it names.

Authority, quoted from the documents archived in this repository:

* G57530-01 §4 p. 38, "Define maximum hierarchy levels (P6 Professional Only)":
  "Click the Data Limits tab, then specify the maximum number of levels each
  hierarchy can have", with the Note "If you change the maximum number of levels
  in a hierarchy, your change only applies when you add new elements or edit
  existing elements."
* G57530-01 §4 p. 39: "Define maximum activity codes and baselines (P6 Professional
  Only) ... Click the Data Limits tab, then specify the maximum number of activity
  codes and baselines each project can have."
* G57535-02 p. 565-566, "Data Limits tab - Admin Preferences dialog box": the tab
  "enables you to specify the maximum number of levels that can exist in a
  hierarchy", then thirteen fields - EPS/WBS tree maximum levels 1-50; OBS,
  Resources, Role, Cost Account, Activity Code, Resource Code, Project Code,
  Assignment Code and Role Code tree maximum levels 1-25 each; "Maximum activity
  codes per project ... Valid values are 0-500"; "Maximum baselines per project
  ... There is no limit to the number of baselines per project, so you can enter
  any number in this field"; "Maximum baselines copied with project ... You can
  enter a number between 1 and 50".

Before this file CUBI stored neither the levels nor the counts: any tree could grow
without bound and a project could accumulate codes and baselines past what an
administrator documents as its limit. Reading the tab back, refusing a value
outside its stated range, and refusing the next add or edit past the stored ceiling
are all driven here over the shipped preview composition, so a green run means the
written ceiling is the ceiling the write paths obey.

Two boundaries are written into the tests rather than smoothed over. The five
code-tree ceilings (Activity, Resource, Project, Assignment, Role Code) measure the
levels the General tab's Code Separator creates, so they bind a write only once an
administrator has stored a separator: that applied half lives in
tests/test_p6_code_separator_v26.py, and while the tab is unset a code value stays at
level 1 and no ceiling bites, which the stored-only scenario below still shows.
"Maximum baselines copied with project" bounds a project-copy operation CUBI does not
implement, so its ceiling is obeyed on the nearest write the product has - the
copy-baselines step of creating a reflection (ScenarioService._check_copy_ceiling,
src/construction_pm/scenario_api.py; tests/test_scenario_service.py) - and that
substitution is stated in the closure record.

The last scenario enforces the owner's 2026-12-06 instruction: the platform-owner
account is the single account no security profile, ceiling or permission gate may
block. Every other role, including the enterprise administrator, keeps the stored
ceilings, so no Help-documented role changes meaning.

Each scenario runs on its own freshly created preview database
(``open_preview_runtime(..., reset=True)``). Accounts and profiles the gate
scenario creates are deleted through the Administration routes before it returns.
Passwords here are throwaway test values, never the owner's.
"""

from __future__ import annotations

import json
import uuid
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
    DemoUser,
)

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
P6 = f"/api/projects/{PROJECT}/p6"

# G57535-02 p. 565-566, in the order the tab lists them.
DOCUMENTED_FIELDS = (
    "eps_wbs_levels",
    "obs_levels",
    "resource_levels",
    "role_levels",
    "cost_account_levels",
    "activity_code_levels",
    "resource_code_levels",
    "project_code_levels",
    "assignment_code_levels",
    "role_code_levels",
    "activity_codes_per_project",
    "baselines_per_project",
    "baselines_copied_with_project",
)

# The widest value each field's own documented range allows (p. 565-566). An
# unset tab is that value, so a database that predates the tab keeps today's
# behaviour instead of inventing a limit the Help does not state.
WIDEST = {
    "eps_wbs_levels": 50,
    "obs_levels": 25,
    "resource_levels": 25,
    "role_levels": 25,
    "cost_account_levels": 25,
    "activity_code_levels": 25,
    "resource_code_levels": 25,
    "project_code_levels": 25,
    "assignment_code_levels": 25,
    "role_code_levels": 25,
    "activity_codes_per_project": 500,
    "baselines_per_project": None,
    "baselines_copied_with_project": 50,
}

PASSWORD = "DataLim-2026-Test-1"  # throwaway, never the owner's
PREFERENCES_PRIVILEGE = "global.edit_admin_preferences"
ROOT_WBS = "WBS-RPS-ROOT"

OWNER = DemoUser(
    "dl-platform-owner",
    "Platform owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)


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


def _payload(status: int, body: bytes) -> dict:
    assert status == 200, body[:400]
    return _json(body)


def _read(app, cookie: str) -> dict:
    status, body = _request(app, "GET", f"{ADMIN}/preferences", cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


def _set_tab(app, cookie: str, **limits) -> tuple[int, bytes]:
    """Save the preferences row with the Data Limits tab set to ``limits``."""

    current = _read(app, cookie)
    tab = dict(current["data_limits"])
    tab.update(limits)
    return _request(
        app,
        "PUT",
        f"{ADMIN}/preferences",
        body={
            "currency": current["currency"],
            "unit_of_measure": current["unit_of_measure"],
            "date_display": current["date_display"],
            "decimal_places": current["decimal_places"],
            "fiscal_year_start_month": current["fiscal_year_start_month"],
            "wbs_category_name": current["wbs_category_name"],
            "password_policy_enabled": current["password_policy_enabled"],
            "view_currency": current.get("view_currency", ""),
            "id_lengths": current["id_lengths"],
            "data_limits": tab,
            "expected_revision": current["revision"],
        },
        cookie=cookie,
    )


def _tab(app, cookie: str) -> dict:
    return _read(app, cookie)["data_limits"]


def _post(path: str, app, cookie: str, body: dict):
    return _request(app, "POST", path, body=body, cookie=cookie)


def _code(body: bytes) -> str:
    return str(_json(body).get("code", ""))


def _details(body: bytes) -> dict:
    return _json(body).get("details") or {}


def _tag() -> str:
    """Unique id prefix so one scenario cannot collide with the seeded register."""

    return uuid.uuid4().hex[:5].upper()


# --------------------------------------------------------------------- the tab
def test_the_data_limits_tab_lists_the_thirteen_documented_fields(
    tmp_path: Path,
) -> None:
    """G57535-02 p. 565-566 lists thirteen fields, and CUBI had none of them."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        tab = _tab(runtime.app, admin.session_id)
        assert sorted(tab) == sorted(DOCUMENTED_FIELDS), tab
        assert tab == WIDEST, tab
        # baselines_per_project is the one field the Help leaves open: "There is no
        # limit to the number of baselines per project" (p. 566), so an unset tab is
        # no ceiling rather than a made-up one.
        assert tab["baselines_per_project"] is None, tab

        # The tab is one row of the revision-guarded preferences record.
        before = _read(runtime.app, admin.session_id)["revision"]
        status, body = _set_tab(runtime.app, admin.session_id, eps_wbs_levels=4)
        assert status == 200, body[:400]
        saved = _tab(runtime.app, admin.session_id)
        assert saved["eps_wbs_levels"] == 4 and saved["obs_levels"] == 25, saved
        assert _read(runtime.app, admin.session_id)["revision"] == before + 1
    finally:
        runtime.close()


def test_the_tab_refuses_what_the_dialog_does_not_offer(tmp_path: Path) -> None:
    """Each field has its own stated range on p. 565-566, and no fourteenth field."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cases = [
            ({"eps_wbs_levels": 0}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"eps_wbs_levels": 51}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"obs_levels": 26}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"role_levels": 0}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"cost_account_levels": 26}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"activity_codes_per_project": -1}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"activity_codes_per_project": 501}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"baselines_copied_with_project": 0}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"baselines_copied_with_project": 51}, "ADMIN_DATA_LIMIT_OUT_OF_RANGE"),
            ({"obs_levels": "8"}, "INVALID_ADMIN_DATA_LIMIT"),
            ({"eps_wbs_levels": True}, "INVALID_ADMIN_DATA_LIMIT"),
            ({"resource_levels": 1.5}, "INVALID_ADMIN_DATA_LIMIT"),
            ({"role_levels": None}, "INVALID_ADMIN_DATA_LIMIT"),
            ({"wbs_levels": 4}, "UNKNOWN_ADMIN_DATA_LIMIT_FIELD"),
        ]
        for tab, expected in cases:
            status, body = _set_tab(runtime.app, admin.session_id, **tab)
            assert status == 400, (tab, status, body[:300])
            assert _code(body) == expected, (tab, body[:300])
        # The refusal names the box it refused, so the dialog can mark it: the field,
        # the bound from the Help, and the number that broke the bound.
        status, body = _set_tab(runtime.app, admin.session_id, obs_levels=26)
        assert _details(body) == {
            "kind": "obs_levels",
            "limit": 25,
            "value": 26,
        }, _details(body)
        # Nothing was written, and a refused save does not even burn a revision.
        assert _tab(runtime.app, admin.session_id) == WIDEST
        assert _read(runtime.app, admin.session_id)["revision"] == 0

        # The boundaries of each documented range are inside the dialog.
        assert _set_tab(runtime.app, admin.session_id, eps_wbs_levels=1)[0] == 200
        assert _set_tab(runtime.app, admin.session_id, eps_wbs_levels=50)[0] == 200
        # 0 is a valid "Maximum activity codes per project" (p. 566: 0-500).
        assert _set_tab(runtime.app, admin.session_id, activity_codes_per_project=0)[
            0
        ] == 200
    finally:
        runtime.close()


def test_the_unbounded_baselines_field_takes_any_number(tmp_path: Path) -> None:
    """p. 566: "you can enter any number in this field" - no ceiling is invented."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        for value in (0, 1, 999_999):
            status, body = _set_tab(runtime.app, admin.session_id, baselines_per_project=value)
            assert status == 200, (value, status, body[:300])
            assert _tab(runtime.app, admin.session_id)["baselines_per_project"] == value
        # Clearing it is the unlimited reading of the same sentence.
        assert _set_tab(runtime.app, admin.session_id, baselines_per_project=None)[0] == 200
        assert _tab(runtime.app, admin.session_id)["baselines_per_project"] is None
    finally:
        runtime.close()


def test_a_payload_that_omits_the_tab_keeps_the_stored_ceilings(
    tmp_path: Path,
) -> None:
    """The Note's "only applies when you add or edit" means an untouched tab stays."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _set_tab(runtime.app, admin.session_id, obs_levels=3)[0] == 200
        current = _read(runtime.app, admin.session_id)
        status, body = _request(
            runtime.app,
            "PUT",
            f"{ADMIN}/preferences",
            body={
                "currency": current["currency"],
                "unit_of_measure": current["unit_of_measure"],
                "date_display": current["date_display"],
                "decimal_places": current["decimal_places"],
                "fiscal_year_start_month": current["fiscal_year_start_month"],
                "wbs_category_name": "Project Stage",
                "expected_revision": current["revision"],
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:400]
        assert _tab(runtime.app, admin.session_id)["obs_levels"] == 3
        # A re-key of the same row - the currency change the administration screen
        # can make under it - carries the tab along instead of widening it back.
        assert _read(runtime.app, admin.session_id)["wbs_category_name"] == "Project Stage"
    finally:
        runtime.close()


# ------------------------------------------------------------------ enforcement
def _wbs_child(app, cookie: str, wbs_id: str, parent: str):
    return _post(
        f"{P6}/wbs",
        app,
        cookie,
        {
            "wbs_id": wbs_id,
            "parent_kind": "wbs",
            "parent_wbs_id": parent,
            "code": wbs_id,
            "name": f"WBS {wbs_id}",
            "sequence_number": 1,
        },
    )


def test_the_wbs_ceiling_bounds_the_next_add_and_the_next_edit(
    tmp_path: Path,
) -> None:
    """p. 38: "specify the maximum number of levels each hierarchy can have"."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        tag = _tag()
        # The seeded project root is level 1, so two levels allows one child.
        assert _set_tab(runtime.app, admin.session_id, eps_wbs_levels=2)[0] == 200
        status, body = _wbs_child(runtime.app, admin.session_id, f"W{tag}A", ROOT_WBS)
        assert status in (200, 201), body[:300]

        status, body = _wbs_child(runtime.app, admin.session_id, f"W{tag}B", f"W{tag}A")
        assert status == 400, body[:300]
        assert _code(body) == "WBS_LEVEL_LIMIT_REACHED", body[:300]
        listed = _payload(*_request(runtime.app, "GET", f"{P6}/wbs", cookie=admin.session_id))
        assert f"W{tag}B" not in {node["wbs"]["wbs_id"] for node in listed["wbs_nodes"]}

        # The Note: lowering the ceiling does not rewrite what is already stored.
        assert _set_tab(runtime.app, admin.session_id, eps_wbs_levels=1)[0] == 200
        nodes = _payload(*_request(runtime.app, "GET", f"{P6}/wbs", cookie=admin.session_id))
        assert f"W{tag}A" in {node["wbs"]["wbs_id"] for node in nodes["wbs_nodes"]}
        # But the next edit of that stored node is refused while it sits too deep.
        stored = next(
            node["wbs"] for node in nodes["wbs_nodes"] if node["wbs"]["wbs_id"] == f"W{tag}A"
        )
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{P6}/wbs/{f'W{tag}A'}",
            body={
                "name": "Renamed under a tighter ceiling",
                "sequence_number": 2,
                "expected_revision": stored["record_revision"],
            },
            cookie=admin.session_id,
        )
        assert status == 400, body[:300]
        assert _code(body) == "WBS_LEVEL_LIMIT_REACHED", body[:300]

        # Raising the ceiling is enough; the tab is read live, on every write.
        assert _set_tab(runtime.app, admin.session_id, eps_wbs_levels=4)[0] == 200
        status, body = _wbs_child(runtime.app, admin.session_id, f"W{tag}B", f"W{tag}A")
        assert status in (200, 201), body[:300]
        status, body = _request(
            runtime.app,
            "PATCH",
            f"{P6}/wbs/{f'W{tag}A'}",
            body={
                "name": "Renamed once the ceiling fits",
                "sequence_number": 2,
                "expected_revision": stored["record_revision"],
            },
            cookie=admin.session_id,
        )
        assert status == 200, body[:300]
        assert _json(body)["wbs"]["name"] == "Renamed once the ceiling fits"
    finally:
        runtime.close()


def test_the_obs_ceiling_bounds_the_enterprise_tree(tmp_path: Path) -> None:
    """p. 38 with p. 565: the OBS tree maximum levels is its own field."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        roots = _payload(*_request(runtime.app, "GET", f"{P6}/obs-nodes", cookie=admin.session_id))
        parent = roots["obs_nodes"][0]["obs_id"]
        tag = _tag()
        assert _set_tab(runtime.app, admin.session_id, obs_levels=2)[0] == 200
        status, body = _post(
            f"{P6}/obs-nodes",
            runtime.app,
            admin.session_id,
            {"obs_id": f"OBS-{tag}A", "parent_obs_id": parent, "name": "Level two",
             "code": "L2", "sequence_number": 1},
        )
        assert status == 200, body[:300]
        status, body = _post(
            f"{P6}/obs-nodes",
            runtime.app,
            admin.session_id,
            {"obs_id": f"OBS-{tag}B", "parent_obs_id": f"OBS-{tag}A", "name": "Level three",
             "code": "L3", "sequence_number": 1},
        )
        assert status == 400, body[:300]
        # A documented ceiling keeps its own code instead of the route's generic
        # P6_OBS_NODE_REQUEST_INVALID collapse of every ValueError.
        assert _code(body) == "OBS_LEVEL_LIMIT_REACHED", body[:300]
        assert _details(body) == {"kind": "obs_levels", "limit": 2, "value": 3}, _details(body)
        nodes = _payload(*_request(runtime.app, "GET", f"{P6}/obs-nodes", cookie=admin.session_id))
        assert f"OBS-{tag}B" not in {node["obs_id"] for node in nodes["obs_nodes"]}
    finally:
        runtime.close()


def test_each_tree_follows_its_own_ceiling(tmp_path: Path) -> None:
    """Ten level fields: lowering one must not move the others (p. 565)."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        tag = _tag()
        # Only the resource tree is tightened; role and cost account stay at 25.
        assert _set_tab(runtime.app, admin.session_id, resource_levels=2)[0] == 200

        def chain(kind: str, create):
            first, second, third = (f"{kind}{tag}{n}" for n in (1, 2, 3))
            assert create(first, None)[0] == 200, first
            assert create(second, first)[0] == 200, second
            return third, create(third, second)

        def make_resource(node_id, parent):
            return _post(
                f"{P6}/resources", runtime.app, admin.session_id,
                {"resource_id": node_id, "name": node_id, "resource_type": "labor",
                 "parent_resource_id": parent},
            )

        def make_role(node_id, parent):
            return _post(
                f"{P6}/roles", runtime.app, admin.session_id,
                {"role_id": node_id, "name": node_id, "parent_role_id": parent},
            )

        def make_cost(node_id, parent):
            return _post(
                f"{P6}/cost-accounts", runtime.app, admin.session_id,
                {"account_id": node_id, "name": node_id, "parent_account_id": parent},
            )

        third, (status, body) = chain("RES", make_resource)
        assert status == 400, body[:300]
        assert _code(body) == "RESOURCE_LEVEL_LIMIT_REACHED", body[:300]
        assert third not in {
            item["resource"]["resource_id"]
            for item in _payload(*_request(runtime.app, "GET", f"{P6}/resources", cookie=admin.session_id))["resources"]
        }
        for kind, create in (("ROL", make_role), ("CAS", make_cost)):
            _, (status, body) = chain(kind, create)
            # The other trees still take a third level: their field was not lowered.
            assert status == 200, (kind, status, body[:300])

        # The cost-account refusal is a ceiling of its own, with its own details.
        assert _set_tab(runtime.app, admin.session_id, cost_account_levels=2)[0] == 200
        _, (status, body) = chain("CAT", make_cost)
        assert status == 400, body[:300]
        assert _code(body) == "COST_ACCOUNT_LEVEL_LIMIT_REACHED", body[:300]
        assert _details(body)["kind"] == "cost_account_levels", _details(body)
    finally:
        runtime.close()


def _code_count(app, cookie: str, code_id: str, subject_area: str):
    return _post(
        f"{P6}/codes",
        app,
        cookie,
        {
            "code_id": code_id,
            "name": f"Code {code_id}",
            "subject_area": subject_area,
            "scope_kind": "PROJECT",
            "scope_key": PROJECT,
            "values": [{"value_id": "V1", "value": "One", "description": "one"}],
        },
    )


def test_the_activity_code_count_ceiling_bounds_the_next_code_added(
    tmp_path: Path,
) -> None:
    """p. 39 with p. 566: "Maximum activity codes per project ... 0-500"."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        seeded = [
            item["code"]
            for item in _payload(*_request(runtime.app, "GET", f"{P6}/codes", cookie=admin.session_id))["codes"]
        ]
        held = sum(
            1 for item in seeded if item["subject_area"].strip().lower() == "activity"
        )
        tag = _tag()
        # Fill the tab exactly: the ceiling counts the codes already in the project.
        assert _set_tab(runtime.app, admin.session_id, activity_codes_per_project=held)[0] == 200
        status, body = _code_count(runtime.app, admin.session_id, f"DL{tag}A", "ACTIVITY")
        assert status == 400, body[:300]
        assert _code(body) == "ACTIVITY_CODE_COUNT_LIMIT_REACHED", body[:300]
        assert _details(body) == {
            "kind": "activity_codes_per_project",
            "limit": held,
            "value": held + 1,
        }, _details(body)

        # The tab counts activity codes, so another subject area is not affected.
        status, body = _code_count(runtime.app, admin.session_id, f"DL{tag}B", "RESOURCE")
        assert status == 200, body[:300]

        # Raising the ceiling by one lets exactly one more code in, and no more.
        assert _set_tab(
            runtime.app, admin.session_id, activity_codes_per_project=held + 1
        )[0] == 200
        status, body = _code_count(runtime.app, admin.session_id, f"DL{tag}A", "ACTIVITY")
        assert status == 200, body[:300]
        status, body = _code_count(runtime.app, admin.session_id, f"DL{tag}C", "ACTIVITY")
        assert status == 400, body[:300]
        assert _code(body) == "ACTIVITY_CODE_COUNT_LIMIT_REACHED", body[:300]

        # Editing a code that already exists does not add one (p. 38-39 read the
        # same way as the ID Lengths note: an add or an edit is not a new element).
        status, body = _code_count(runtime.app, admin.session_id, f"DL{tag}A", "ACTIVITY")
        assert status in (200, 409), (status, body[:300])
    finally:
        runtime.close()


def test_the_baseline_count_ceiling_bounds_the_next_baseline_added(
    tmp_path: Path,
) -> None:
    """p. 39 with p. 566: "Maximum baselines per project"."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        tag = _tag()
        assert _set_tab(runtime.app, admin.session_id, baselines_per_project=1)[0] == 200

        def baseline(baseline_id: str, kind: str):
            return _post(
                f"{P6}/baselines",
                runtime.app,
                admin.session_id,
                {"baseline_id": baseline_id, "name": baseline_id, "baseline_type": kind,
                 "source_revision": 7, "created_at": "2026-12-06T00:00:00+00:00"},
            )

        status, body = baseline(f"BL-{tag}1", "SECONDARY")
        assert status == 200, body[:300]
        status, body = baseline(f"BL-{tag}2", "TERTIARY")
        assert status == 400, body[:300]
        assert _code(body) == "BASELINE_COUNT_LIMIT_REACHED", body[:300]
        assert _details(body) == {
            "kind": "baselines_per_project",
            "limit": 1,
            "value": 2,
        }, _details(body)
        listed = _payload(*_request(runtime.app, "GET", f"{P6}/baselines", cookie=admin.session_id))
        assert [item["baseline"]["baseline_id"] for item in listed["baselines"]] == [f"BL-{tag}1"]

        # Clearing the field is the Help's unlimited reading, and the same add then
        # goes through with no restart.
        assert _set_tab(runtime.app, admin.session_id, baselines_per_project=None)[0] == 200
        status, body = baseline(f"BL-{tag}2", "TERTIARY")
        assert status == 200, body[:300]
    finally:
        runtime.close()


# ------------------------------------------------- the owner is never restricted
def test_the_platform_owner_account_is_not_restricted(tmp_path: Path) -> None:
    """Owner instruction 2026-12-06: no profile, ceiling or gate blocks that account.

    Two separate blocks are covered, because the platform has both: the permission
    gate that decides who may change Admin Preferences at all (G57530-01 §4 p. 36,
    "a user must have special security privileges to edit them"), and the ceilings
    the tab stores. The owner holds the box without being granted it and is refused
    by neither; every other role - including the enterprise administrator, who is a
    tier and not the account owner - keeps both.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    owner = runtime.sessions.create(OWNER).session_id
    user_id = ""
    profile_ids: list[str] = []
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        enterprise = runtime.sessions.create(DEMO_USERS_BY_ROLE["enterprise"]).session_id
        tag = _tag()

        # A ceiling the tab allows the operator to store, held by everyone but the
        # owner account.
        assert _set_tab(runtime.app, owner, eps_wbs_levels=2)[0] == 200
        assert _wbs_child(runtime.app, admin, f"W{tag}O", ROOT_WBS)[0] in (200, 201)

        # The same account as a member of the project is refused the third level.
        status, body = _wbs_child(runtime.app, admin, f"W{tag}P", f"W{tag}O")
        assert status == 400, body[:300]
        assert _code(body) == "WBS_LEVEL_LIMIT_REACHED", body[:300]

        # The owner is not: it writes one level deeper on the same tree.
        status, body = _wbs_child(runtime.app, owner, f"W{tag}Q", f"W{tag}O")
        assert status in (200, 201), body[:300]

        # An enterprise administrator tier is not the owner account, and stays bound.
        status, body = _wbs_child(runtime.app, enterprise, f"W{tag}R", f"W{tag}O")
        assert status == 400, body[:300]
        assert _code(body) == "WBS_LEVEL_LIMIT_REACHED", body[:300]

        # Counts obey the same rule: the owner adds a code past a full tab.
        held = sum(
            1
            for item in _payload(*_request(runtime.app, "GET", f"{P6}/codes", cookie=admin))["codes"]
            if item["code"]["subject_area"].strip().lower() == "activity"
        )
        assert _set_tab(runtime.app, owner, activity_codes_per_project=held)[0] == 200
        status, body = _code_count(runtime.app, admin, f"DL{tag}X", "ACTIVITY")
        assert status == 400, body[:300]
        assert _code(body) == "ACTIVITY_CODE_COUNT_LIMIT_REACHED", body[:300]
        status, body = _code_count(runtime.app, owner, f"DL{tag}Y", "ACTIVITY")
        assert status == 200, body[:300]

        # And the permission gate: an account whose global profile has no
        # edit-admin-preferences box is refused the write, while the owner account
        # - holding no such profile either - is never gated from its own settings.
        created = _payload(
            *_request(
                runtime.app,
                "POST",
                f"{ADMIN}/users",
                body={
                    "login_name": "datalimits-gate",
                    "personal_name": "Data Limits Gate",
                    "password": PASSWORD,
                    "modules": ["engineering"],
                },
                cookie=owner,
            )
        )["user"]
        user_id = str(created["user_id"])
        assert created["global_profile_id"] == "sp-global-read-only", created
        runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
        member = runtime.sessions.create(
            DemoUser(user_id, "Gate", "کاربر آزمون", "planner", frozenset({"project_admin"}))
        ).session_id
        # Reading the tab stays open for that account (p. 36: "all users can view
        # these settings").
        assert _tab(runtime.app, member)["eps_wbs_levels"] == 2
        status, body = _set_tab(runtime.app, member, eps_wbs_levels=6)
        assert status == 403, body[:300]
        assert _code(body) == "ADMIN_PERMISSION_DENIED", body[:300]
        # And the owner writes the same tab without ever being granted the box.
        status, body = _set_tab(runtime.app, owner, eps_wbs_levels=3)
        assert status == 200, body[:300]
        assert _tab(runtime.app, owner)["eps_wbs_levels"] == 3
        # The exemption is the account, not a payload field: no dialog row can claim
        # it, so a stored tab always reports the ceiling everybody else is held to.
        assert "owner_exempt" not in _tab(runtime.app, owner), _tab(runtime.app, owner)
        status, body = _set_tab(runtime.app, admin, owner_exempt=True)
        assert status == 400, body[:300]
        assert _code(body) == "UNKNOWN_ADMIN_DATA_LIMIT_FIELD", body[:300]
    finally:
        if user_id:
            assert _request(
                runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner
            )[0] == 200
        for profile_id in profile_ids:
            _request(runtime.app, "DELETE", f"{ADMIN}/security-profiles/{profile_id}", cookie=owner)
        users = _payload(*_request(runtime.app, "GET", f"{ADMIN}/users", cookie=owner))["users"]
        assert "datalimits-gate" not in [user["login_name"] for user in users]
        runtime.close()


# ------------------------------------------------------- what the tab only stores
def test_an_unset_tab_stores_the_code_tree_fields_without_binding_a_write(
    tmp_path: Path,
) -> None:
    """What the tab does while nobody has filled it in, stated rather than assumed.

    ``P6CodeValue`` has no parent column (src/construction_pm/p6_code_repository.py), so
    a code tree's levels come from the General tab's separator and from nothing else.
    With that separator unset - the shipped state this database is in - the five
    *Code tree maximum levels* fields are stored, read back and range-checked, and bind
    no write, which is what the first leg of tests/test_p6_code_separator_v26.py proves
    from the other side. "Maximum baselines copied with project" is the field whose
    written operation CUBI does not have: no project-copy exists, so its ceiling binds
    the copy-baselines step of creating a reflection
    (ScenarioService._check_copy_ceiling, src/construction_pm/scenario_api.py) instead,
    which tests/test_scenario_service.py measures, and the substitution stays recorded
    in the closure document.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        stored_only = (
            "activity_code_levels",
            "resource_code_levels",
            "project_code_levels",
            "assignment_code_levels",
            "role_code_levels",
            "baselines_copied_with_project",
        )
        changes = {field: 3 for field in stored_only}
        assert _set_tab(runtime.app, admin.session_id, **changes)[0] == 200
        tab = _tab(runtime.app, admin.session_id)
        for field in stored_only:
            assert tab[field] == 3, (field, tab)
        # With no separator stored, a code definition still lands: the five level
        # fields have nothing to measure yet (tests/test_p6_code_separator_v26.py
        # stores the character and shows them refusing).
        tag = _tag()
        status, body = _code_count(runtime.app, admin.session_id, f"DL{tag}Z", "PROJECT")
        assert status == 200, body[:300]
    finally:
        runtime.close()
