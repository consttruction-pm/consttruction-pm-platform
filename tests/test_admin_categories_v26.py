"""G57530-01 §5 Admin Categories: tabs, hierarchy, Shift commands, in-use rules.

These run over the preview runtime's HTTP surface, so each assertion covers the
route, the application service, the SQLite store and the audit trail together.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
    DemoUser,
)

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
    headers: dict[str, str] | None = None,
):
    raw = b"" if body is None else json.dumps(body).encode()
    route_path, _, raw_query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route_path,
        "QUERY_STRING": raw_query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    for key, value in (headers or {}).items():
        environ[f"HTTP_{key.upper().replace('-', '_')}"] = value
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _resource_ids(rows) -> list[str]:
    return sorted(
        str(row.get("resource_id") or row.get("resource", {}).get("resource_id"))
        for row in rows
    )


def _json(status: int, body: bytes):
    assert status == 200, body[:400]
    return json.loads(body)


def _entry(code: str, entry_id: str, label: str, **overrides) -> dict:
    payload = {
        "dictionary_code": code,
        "entry_id": entry_id,
        "label": label,
        "sequence": overrides.pop("sequence", 0),
        "is_active": True,
        "idempotency_key": f"cat-{code}-{entry_id}",
    }
    payload.update(overrides)
    return payload


def _create(app, cookie: str, code: str, entry_id: str, label: str, **overrides):
    return _request(
        app,
        "POST",
        f"{BASE}/dictionaries",
        body=_entry(code, entry_id, label, **overrides),
        cookie=cookie,
    )


def test_admin_categories_dialog_lists_the_help_tabs(tmp_path: Path) -> None:
    """§5 p.43: the dialog offers the eight named category tabs."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        tabs = _json(
            *_request(app=runtime.app, method="GET", path=f"{BASE}/categories",
                      cookie=admin.session_id)
        )
        names = [tab["en"] for tab in tabs["tabs"]]
        for expected in (
            "Baseline Types",
            "Expense Categories",
            "Document Categories",
            "Document Status",
            "Risk Categories",
            "Notebook Topics",
            "Units of Measure",
        ):
            assert expected in names, names
        wbs = next(tab for tab in tabs["tabs"] if tab["code"] == "wbs_category")
        assert wbs["en"] == "Project Phase", wbs
        assert tabs["contract_version"] == "p6-administration-api.v1"
    finally:
        runtime.close()


def test_wbs_tab_renamed_from_the_preference_and_persisted(tmp_path: Path) -> None:
    """§5 p.45: the tab that displays the WBS category name is that name."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        preferences = _json(
            *_request(runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id)
        )
        assert preferences["wbs_category_name"] == "Project Phase"
        stored = _json(
            *_request(
                runtime.app,
                "PUT",
                f"{BASE}/preferences",
                body={
                    "currency": preferences["currency"],
                    "unit_of_measure": preferences["unit_of_measure"],
                    "date_display": preferences["date_display"],
                    "decimal_places": preferences["decimal_places"],
                    "fiscal_year_start_month": preferences["fiscal_year_start_month"],
                    "wbs_category_name": "Project Stage",
                    "expected_revision": preferences["revision"],
                },
                cookie=admin.session_id,
            )
        )
        assert stored["wbs_category_name"] == "Project Stage"
        assert stored["revision"] == preferences["revision"] + 1

        tabs = _json(
            *_request(runtime.app, "GET", f"{BASE}/categories", cookie=admin.session_id)
        )
        wbs = next(tab for tab in tabs["tabs"] if tab["code"] == "wbs_category")
        assert wbs["en"] == "Project Stage", wbs

        reopened = _json(
            *_request(runtime.app, "GET", f"{BASE}/preferences", cookie=admin.session_id)
        )
        assert reopened["wbs_category_name"] == "Project Stage"
        history = _json(
            *_request(runtime.app, "GET", f"{BASE}/history", cookie=admin.session_id)
        )
        assert any(
            event["entity_kind"] == "preferences" for event in history["events"]
        )
    finally:
        runtime.close()


def test_shift_up_down_reorders_a_tab_and_survives_reload(tmp_path: Path) -> None:
    """§5 p.44: Shift Up / Shift Down change the order the values are listed."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        for index, entry_id in enumerate(("MONTHLY", "ANNUAL", "COMBAT"), start=1):
            assert _create(
                runtime.app,
                admin.session_id,
                "baseline_type",
                entry_id,
                entry_id.title(),
                sequence=index,
            )[0] == 200

        grid = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/baseline_type",
                cookie=admin.session_id,
            )
        )
        assert [row["entry_id"] for row in grid["rows"]] == [
            "MONTHLY",
            "ANNUAL",
            "COMBAT",
        ], grid["rows"]

        moved = _json(
            *_request(
                runtime.app,
                "POST",
                f"{BASE}/dictionaries/baseline_type/COMBAT/move",
                body={"direction": "up"},
                cookie=admin.session_id,
            )
        )
        order = [row["entry_id"] for row in moved["entries"]]
        assert order == ["MONTHLY", "COMBAT", "ANNUAL"], order

        reloaded = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/baseline_type",
                cookie=admin.session_id,
            )
        )
        assert [row["entry_id"] for row in reloaded["rows"]] == [
            "MONTHLY",
            "COMBAT",
            "ANNUAL",
        ]
        assert [row["sequence"] for row in reloaded["rows"]] == [1, 2, 3]

        # Shift Up on the first row is the disabled button in the dialog.
        unchanged = _json(
            *_request(
                runtime.app,
                "POST",
                f"{BASE}/dictionaries/baseline_type/MONTHLY/move",
                body={"direction": "up"},
                cookie=admin.session_id,
            )
        )
        assert [row["entry_id"] for row in unchanged["entries"]] == [
            "MONTHLY",
            "COMBAT",
            "ANNUAL",
        ]
    finally:
        runtime.close()


def test_risk_categories_nest_and_shift_right_left(tmp_path: Path) -> None:
    """§5 p.48-49: risk categories are hierarchical and reorder with four arrows."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _create(runtime.app, admin.session_id, "risk_category", "cost", "Cost")[0] == 200
        assert _create(
            runtime.app, admin.session_id, "risk_category", "labour", "Labour"
        )[0] == 200
        moved = _json(
            *_request(
                runtime.app,
                "POST",
                f"{BASE}/dictionaries/risk_category/labour/move",
                body={"direction": "right"},
                cookie=admin.session_id,
            )
        )
        labour = next(row for row in moved["entries"] if row["entry_id"] == "labour")
        assert labour["parent_entry_id"] == "cost", labour
        assert labour["sequence"] == 1, labour

        grid = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/risk_category",
                cookie=admin.session_id,
            )
        )
        assert [row["entry_id"] for row in grid["rows"]] == ["cost", "labour"]
        rows = {row["entry_id"]: row for row in grid["rows"]}
        assert rows["cost"]["depth"] == 0 and rows["labour"]["depth"] == 1
        assert rows["cost"]["child_count"] == 1

        # A value cannot be its own parent, and a flat tab refuses nesting.
        assert _request(
            runtime.app,
            "POST",
            f"{BASE}/dictionaries",
            body=_entry("risk_category", "loop", "Loop", parent_entry_id="loop"),
            cookie=admin.session_id,
        )[0] == 400
        flat = _request(
            runtime.app,
            "POST",
            f"{BASE}/dictionaries/baseline_type/MONTHLY/move",
            body={"direction": "right"},
            cookie=admin.session_id,
        )
        assert flat[0] == 400, flat[1][:200]
        assert b"ADMIN_DICTIONARY_NOT_HIERARCHICAL" in flat[1]

        # Shift Left lifts the child back to the root level.
        lifted = _json(
            *_request(
                runtime.app,
                "POST",
                f"{BASE}/dictionaries/risk_category/labour/move",
                body={"direction": "left"},
                cookie=admin.session_id,
            )
        )
        labour = next(row for row in lifted["entries"] if row["entry_id"] == "labour")
        assert labour["parent_entry_id"] is None, labour
        assert [row["entry_id"] for row in lifted["entries"]] == ["cost", "labour"]
    finally:
        runtime.close()


def test_deleting_a_risk_category_removes_its_children(tmp_path: Path) -> None:
    """§5 p.49 Note: deleting a risk category deletes all children."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _create(runtime.app, admin.session_id, "risk_category", "safety", "Safety")[0] == 200
        assert _create(
            runtime.app,
            admin.session_id,
            "risk_category",
            "ppe",
            "PPE shortage",
            parent_entry_id="safety",
        )[0] == 200
        assert _create(
            runtime.app,
            admin.session_id,
            "risk_category",
            "ppe_import",
            "Import delay",
            parent_entry_id="ppe",
        )[0] == 200

        parent = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/dictionaries/risk_category/safety",
                cookie=admin.session_id,
            )
        )
        blocked = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/dictionaries/risk_category/safety?expected_revision={parent['revision']}",
            cookie=admin.session_id,
        )
        assert blocked[0] == 409, blocked[1][:200]
        assert b"ADMIN_DICTIONARY_HAS_CHILDREN" in blocked[1]

        cascade = _json(
            *_request(
                runtime.app,
                "DELETE",
                f"{BASE}/dictionaries/risk_category/safety"
                f"?expected_revision={parent['revision']}&cascade=1",
                cookie=admin.session_id,
            )
        )
        assert cascade["deleted"] is True
        assert cascade["deleted_entries"] == ["ppe_import", "ppe", "safety"], cascade
        assert cascade["children_removed"] == ["ppe_import", "ppe"]

        grid = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/risk_category",
                cookie=admin.session_id,
            )
        )
        assert grid["rows"] == []
        history = _json(
            *_request(runtime.app, "GET", f"{BASE}/history", cookie=admin.session_id)
        )
        deleted = {
            event["entity_id"]
            for event in history["events"]
            if event["action"] == "deleted"
        }
        assert deleted == {
            "risk_category/safety",
            "risk_category/ppe",
            "risk_category/ppe_import",
        }, deleted
    finally:
        runtime.close()


def test_unit_of_measure_is_a_table_and_prompts_while_in_use(tmp_path: Path) -> None:
    """§5 p.50-51: units are abbreviation/name rows; delete warns when in use."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        assert _create(runtime.app, admin.session_id, "unit_of_measure", "KG", "Kilogram")[0] == 200
        assert _create(runtime.app, admin.session_id, "unit_of_measure", "EA", "Each")[0] == 200

        created = _json(
            *_request(
                runtime.app,
                "POST",
                f"/api/projects/{PROJECT}/p6/resources",
                body={
                    "resource_id": "R-KG",
                    "name": "Bagged cement",
                    "resource_type": "material",
                    "unit_of_measure": "KG",
                },
                cookie=admin.session_id,
            )
        )
        assert created["resource"]["resource_id"] == "R-KG", created
        assert created["resource"]["unit_of_measure"] == "KG", created

        grid = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/unit_of_measure",
                cookie=admin.session_id,
            )
        )
        rows = {row["entry_id"]: row for row in grid["rows"]}
        before = _json(
            *_request(
                runtime.app, "GET", f"/api/projects/{PROJECT}/p6/resources",
                cookie=admin.session_id,
            )
        )
        assert rows["KG"]["label"] == "Kilogram"
        assert rows["KG"]["reference_count"] == 1, rows["KG"]
        assert rows["EA"]["reference_count"] == 0, rows["EA"]

        kg = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/dictionaries/unit_of_measure/KG",
                cookie=admin.session_id,
            )
        )
        refusal = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/dictionaries/unit_of_measure/KG?expected_revision={kg['revision']}",
            cookie=admin.session_id,
        )
        assert refusal[0] == 409, refusal[1][:200]
        assert b"ADMIN_DICTIONARY_IN_USE" in refusal[1]

        forced = _json(
            *_request(
                runtime.app,
                "DELETE",
                f"{BASE}/dictionaries/unit_of_measure/KG"
                f"?expected_revision={kg['revision']}&confirm_in_use=1",
                cookie=admin.session_id,
            )
        )
        assert forced["deleted"] is True
        assert forced["references"] == {"KG": 1}, forced
        assert forced["detached_assignments"] == {"resources": 1}, forced

        # The unit is gone from the dictionary, the resource itself remains.
        remaining = _json(
            *_request(
                runtime.app, "GET", f"/api/projects/{PROJECT}/p6/resources",
                cookie=admin.session_id,
            )
        )
        assert _resource_ids(remaining["resources"]) == _resource_ids(
            before["resources"]
        ), remaining
        kg_row = next(
            row.get("resource", row)
            for row in remaining["resources"]
            if (row.get("resource_id") or row.get("resource", {}).get("resource_id"))
            == "R-KG"
        )
        assert kg_row.get("unit_of_measure") in (None, ""), kg_row
        gone = _request(
            runtime.app,
            "GET",
            f"{BASE}/dictionaries/unit_of_measure/KG",
            cookie=admin.session_id,
        )
        assert gone[0] == 404, gone[1][:200]
    finally:
        runtime.close()


def test_notebook_topics_carry_their_view_checkboxes(tmp_path: Path) -> None:
    """§5 p.50: the new notebook is made available in EPS, Project, WBS or Activity."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        created = _json(
            *_create(
                runtime.app,
                admin.session_id,
                "notebook_topic",
                "hse",
                "HSE briefings",
                attributes={"wbs": True, "activity": True},
            )
        )
        assert created["attributes"] == {
            "eps": False,
            "project": False,
            "wbs": True,
            "activity": True,
        }, created

        grid = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/notebook_topic",
                cookie=admin.session_id,
            )
        )
        assert grid["rows"][0]["attributes"]["wbs"] is True
        assert grid["tab"]["attributes"] == ["eps", "project", "wbs", "activity"]

        rejected = _request(
            runtime.app,
            "POST",
            f"{BASE}/dictionaries",
            body=_entry(
                "notebook_topic", "bad", "Bad", attributes={"unknown_column": True}
            ),
            cookie=admin.session_id,
        )
        assert rejected[0] == 400, rejected[1][:200]
        assert b"INVALID_ADMIN_DICTIONARY_ATTRIBUTES" in rejected[1]
    finally:
        runtime.close()


def test_document_status_rename_and_viewer_read_only(tmp_path: Path) -> None:
    """§5 p.47-48: rename applies to assigned documents; viewers cannot edit."""
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        assert _create(
            runtime.app, admin.session_id, "document_status", "in_review", "In Review"
        )[0] == 200
        entry = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/dictionaries/document_status/in_review",
                cookie=admin.session_id,
            )
        )
        renamed = _json(
            *_request(
                runtime.app,
                "PATCH",
                f"{BASE}/dictionaries/document_status/in_review",
                body={
                    "label": "Awaiting Approval",
                    "sequence": entry["sequence"],
                    "is_active": True,
                    "expected_revision": entry["revision"],
                },
                cookie=admin.session_id,
            )
        )
        assert renamed["label"] == "Awaiting Approval"
        assert renamed["entry_id"] == "in_review", renamed

        denied = _request(
            runtime.app,
            "POST",
            f"{BASE}/dictionaries",
            body=_entry("document_status", "sneak", "Sneak"),
            cookie=viewer.session_id,
        )
        assert denied[0] == 403, denied[1][:200]
        readable = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/document_status",
                cookie=viewer.session_id,
            )
        )
        assert readable["rows"][0]["label"] == "Awaiting Approval"
        assert readable["movable"] is True and readable["nestable"] is False
    finally:
        runtime.close()
# ---------------------------------------------------------------------------
# The §8 privilege behind the §5 tabs.
#
# G57530-01 p. 58 separates the two questions a profile answers: the module
# decides whether an account can enter the application, the profile decides which
# commands inside it work. Admin Categories is the case that the coarse
# ``project_admin`` role alone cannot answer, so the accounts below are created
# through Admin > Users itself (p. 76, "Add"), hold the same coarse role, and
# differ only in the profile assigned to them. Each account and each profile is
# deleted again before the test returns, and the last assertion confirms both
# lists are back to the shipped set. No real credential is involved: preview
# sessions are opaque server-held tokens and the password field only satisfies the
# create form.
# ---------------------------------------------------------------------------

PASSWORD = "Cat-2026-Test-1"  # a throwaway test password, never the owner's
CATEGORIES_PRIVILEGE = "global.add_edit_delete_categories"
READ_ONLY_PROFILE = "sp-global-read-only"

# The deployed Preview owner holds ``global_admin``; the preview composition has no
# such demo persona, so that identity is composed here the way
# tests/test_privilege_gates_http.py composes it.
OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)


def _global_profiles(app, cookie: str) -> list[str]:
    payload = _json(
        *_request(app, "GET", f"{BASE}/security-profiles?scope=global", cookie=cookie)
    )
    return sorted(profile["profile_id"] for profile in payload["profiles"])


def _create_profile(app, owner: str, *, name: str, privileges: list[str]) -> str:
    status, body = _request(
        app,
        "POST",
        f"{BASE}/security-profiles",
        body={"scope": "global", "name": name, "privileges": privileges},
        cookie=owner,
    )
    assert status == 200, body[:400]
    return str(json.loads(body)["profile"]["profile_id"])


def _assign_profile(app, owner: str, user_id: str, profile_id: str) -> None:
    status, body = _request(
        app,
        "PUT",
        f"{BASE}/users/{user_id}/profiles",
        body={"scope": "global", "profile_id": profile_id},
        cookie=owner,
    )
    assert status == 200, body[:400]


def _gate_account(
    runtime, owner: str, login_name: str, *, roles: frozenset[str]
) -> tuple[str, str]:
    """Add an account, give it membership, and return its (user_id, session)."""

    status, body = _request(
        runtime.app,
        "POST",
        f"{BASE}/users",
        body={
            "login_name": login_name,
            "personal_name": f"Categories {login_name}",
            "password": PASSWORD,
            "modules": ["engineering"],
        },
        cookie=owner,
    )
    assert status == 200, body[:400]
    created = json.loads(body)["user"]
    user_id = str(created["user_id"])
    # p. 76: a new account inherits the shipped default profile, which is what
    # switches the coarse-role bridge off for it.
    assert created["global_profile_id"] == READ_ONLY_PROFILE, created
    # Project membership has no Administration route in CUBI yet, so this one row
    # is written through the preview store; everything asserted after it is HTTP.
    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    cookie = runtime.sessions.create(
        DemoUser(user_id, "Categories Gate", "کاربر آزمون", "planner", roles)
    ).session_id
    return user_id, cookie


def _revision(app, cookie: str, entry_id: str) -> int:
    entry = _json(
        *_request(
            app, "GET", f"{BASE}/dictionaries/cost_category/{entry_id}", cookie=cookie
        )
    )
    return int(entry["revision"])


def _seed_two_entries(app, cookie: str) -> None:
    for index, entry_id in enumerate(("GATE-A", "GATE-B"), start=1):
        assert _create(
            app,
            cookie,
            "cost_category",
            entry_id,
            entry_id.title(),
            sequence=index,
            idempotency_key=f"cat-gate-{entry_id}",
        )[0] == 200


def test_category_writes_follow_the_categories_privilege(tmp_path: Path) -> None:
    """§8 p. 61: Add/Edit/Delete Categories is what opens the §5 tabs to write."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        profiles_before = _global_profiles(runtime.app, owner)

        # An administrator with no profile assigned keeps the write path (the
        # coarse-role bridge), so the shipped persona is unaffected by the gate.
        _seed_two_entries(runtime.app, admin)

        user_id, client = _gate_account(
            runtime, owner, "cat-gate", roles=frozenset({"project_admin"})
        )

        # Reading stays open: the privilege list describes what a user may change.
        readable = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/cost_category",
                cookie=client,
            )
        )
        assert [row["entry_id"] for row in readable["rows"]] == ["GATE-A", "GATE-B"]

        for label, call in (
            ("add", lambda: _create(
                runtime.app, client, "cost_category", "GATE-C", "Gate C",
                sequence=3, idempotency_key="cat-gate-deny-add")),
            ("edit", lambda: _request(
                runtime.app, "PUT", f"{BASE}/dictionaries/cost_category/GATE-A",
                body={"label": "Renamed Under Read Only", "sequence": 1,
                      "is_active": True,
                      "expected_revision": _revision(runtime.app, admin, "GATE-A")},
                cookie=client)),
            ("move", lambda: _request(
                runtime.app, "POST",
                f"{BASE}/dictionaries/cost_category/GATE-B/move",
                body={"direction": "up"}, cookie=client)),
            ("delete", lambda: _request(
                runtime.app, "DELETE",
                f"{BASE}/dictionaries/cost_category/GATE-A",
                body={"expected_revision": _revision(runtime.app, admin, "GATE-A")},
                cookie=client)),
        ):
            status, body = call()
            assert status == 403, (label, body[:300])
            assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED", (label, body[:300])

        # Nothing was written: the entries and their revisions are untouched, so the
        # refusals came from the privilege and not from a stale revision.
        unchanged = _json(
            *_request(
                runtime.app, "GET", f"{BASE}/categories/cost_category", cookie=admin
            )
        )
        assert [row["entry_id"] for row in unchanged["rows"]] == ["GATE-A", "GATE-B"]
        assert unchanged["rows"][0]["revision"] == 1, unchanged["rows"]
        # The account itself is known to the directory, so the refusals above are
        # privilege answers rather than an unresolved identity.
        assert "cat-gate" in [
            user["login_name"]
            for user in _json(
                *_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)
            )["users"]
        ]

        # Tick the box: the identical account can now add, reorder and edit.
        granted = _create_profile(
            runtime.app, owner, name="Categories Writer",
            privileges=[CATEGORIES_PRIVILEGE],
        )
        _assign_profile(runtime.app, owner, user_id, granted)
        assert (
            _create(
                runtime.app, client, "cost_category", "GATE-C", "Gate C",
                sequence=3, idempotency_key="cat-gate-allow-add",
            )[0]
            == 200
        )
        moved = _json(
            *_request(
                runtime.app, "POST",
                f"{BASE}/dictionaries/cost_category/GATE-C/move",
                body={"direction": "up"}, cookie=client,
            )
        )
        assert [row["entry_id"] for row in moved["entries"]] == [
            "GATE-A",
            "GATE-C",
            "GATE-B",
        ], moved["entries"]
        renamed = _json(
            *_request(
                runtime.app, "PUT", f"{BASE}/dictionaries/cost_category/GATE-A",
                body={"label": "Renamed By The Box", "sequence": 1,
                      "is_active": True,
                      "expected_revision": _revision(runtime.app, admin, "GATE-A")},
                cookie=client,
            )
        )
        assert renamed["label"] == "Renamed By The Box", renamed

        # Clear the box again: the write path closes, the reads do not.
        _assign_profile(runtime.app, owner, user_id, READ_ONLY_PROFILE)
        status, body = _request(
            runtime.app, "DELETE",
            f"{BASE}/dictionaries/cost_category/GATE-B",
            body={"expected_revision": _revision(runtime.app, admin, "GATE-B")},
            cookie=client,
        )
        assert status == 403, body[:300]
        assert json.loads(body)["code"] == "ADMIN_PERMISSION_DENIED"

        # Cleanup: the account and the test profile are removed again.
        assert (
            _request(runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner)[0]
            == 200
        )
        assert (
            _request(
                runtime.app, "DELETE", f"{BASE}/security-profiles/{granted}",
                cookie=owner,
            )[0]
            == 200
        )
        assert _global_profiles(runtime.app, owner) == profiles_before
        assert "cat-gate" not in [
            user["login_name"]
            for user in _json(
                *_request(runtime.app, "GET", f"{BASE}/users", cookie=owner)
            )["users"]
        ]
    finally:
        runtime.close()


def test_the_platform_owner_writes_categories_under_a_restricted_profile(
    tmp_path: Path,
) -> None:
    """The owner invariant: no profile can take the §5 tabs away from the owner."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        user_id, client = _gate_account(
            runtime,
            owner,
            "cat-owner",
            roles=frozenset({"global_admin", "project_admin"}),
        )
        # The account inherits the profile that grants nothing at all, and is still
        # marked protected: p. 67 puts every global privilege on the owner's profile.
        effective = _json(
            *_request(runtime.app, "GET", f"{BASE}/security/effective", cookie=client)
        )
        assert effective["global_profile_id"] == READ_ONLY_PROFILE, effective
        assert effective["protected"] is True, effective
        assert CATEGORIES_PRIVILEGE in effective["effective_privileges"]["global"], (
            effective["effective_privileges"]["global"][:5]
        )

        assert (
            _create(
                runtime.app, client, "cost_category", "OWNER-1", "Owner Entry",
                sequence=1, idempotency_key="cat-owner-add",
            )[0]
            == 200
        )
        assert (
            _request(
                runtime.app, "DELETE",
                f"{BASE}/dictionaries/cost_category/OWNER-1",
                body={"expected_revision": _revision(runtime.app, client, "OWNER-1")},
                cookie=client,
            )[0]
            == 200
        )

        assert (
            _request(runtime.app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner)[0]
            == 200
        )
    finally:
        runtime.close()
