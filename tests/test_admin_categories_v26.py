"""G57530-01 §5 Admin Categories: tabs, hierarchy, Shift commands, in-use rules.

These run over the preview runtime's HTTP surface, so each assertion covers the
route, the application service, the SQLite store and the audit trail together.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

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
