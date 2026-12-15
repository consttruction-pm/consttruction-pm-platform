from __future__ import annotations

"""WBS root handling across the real Exchange application path.

``uq_wbs_master_project_root`` lets a project own exactly one project-parent WBS
node, so an imported tree has to resolve its root against the target's root
instead of writing a second one. Every case here goes through the HTTP routes
and the persisted preview database, and asserts on stored rows.
"""

import csv
import io
import json
import sqlite3
from pathlib import Path

import pytest

from construction_pm.exchange_application import WBS_COLUMNS
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE


SRC = "xwbs-src"
DST = "xwbs-dst"
SRC_ROOT = f"WBS-{SRC}"
DST_ROOT = f"WBS-{DST}"


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str):
    raw = b"" if body is None else json.dumps(body).encode()
    captured: dict[str, object] = {}

    def start_response(status, headers) -> None:
        captured["status"] = status

    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path.partition("?")[0],
        "QUERY_STRING": path.partition("?")[2],
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": io.BytesIO(raw),
        "HTTP_COOKIE": f"cp_session={cookie}",
    }
    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


def _csv(rows: list[dict[str, object]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(WBS_COLUMNS), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in WBS_COLUMNS})
    return buffer.getvalue()


def _create_project(app, cookie: str, project_id: str, name: str) -> None:
    status, body = _request(
        app,
        "POST",
        "/api/projects",
        body={"project_id": project_id, "name": name},
        cookie=cookie,
    )
    assert status == 201, body[:400]


def _preview(
    app, cookie: str, project_id: str, content: str, root_policy: str | None = None
) -> dict:
    payload: dict[str, object] = {"dataset": "wbs", "content": content, "format": "csv"}
    if root_policy is not None:
        payload["wbs_root_policy"] = root_policy
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/exchange/import/preview",
        body=payload,
        cookie=cookie,
    )
    assert status == 200, body[:800]
    return _json(body)


def _apply(
    app,
    cookie: str,
    project_id: str,
    content: str,
    key: str,
    root_policy: str | None = None,
) -> tuple[int, dict]:
    payload: dict[str, object] = {
        "dataset": "wbs",
        "content": content,
        "idempotency_key": key,
        "format": "csv",
    }
    if root_policy is not None:
        payload["wbs_root_policy"] = root_policy
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project_id}/exchange/import",
        body=payload,
        cookie=cookie,
    )
    return status, _json(body)


def _stored_wbs(runtime, project_id: str) -> dict[str, dict[str, object]]:
    rows = runtime.connection.execute(
        "SELECT wbs_id, parent_kind, parent_wbs_id, code, name, sequence_number "
        "FROM wbs_master WHERE project_id=?",
        (project_id,),
    ).fetchall()
    return {
        str(row[0]): {
            "parent_kind": row[1],
            "parent_wbs_id": row[2],
            "code": row[3],
            "name": row[4],
            "sequence_number": row[5],
        }
        for row in rows
    }


def _roots(runtime, project_id: str) -> list[str]:
    return sorted(
        str(row[0])
        for row in runtime.connection.execute(
            "SELECT wbs_id FROM wbs_master WHERE project_id=? AND parent_kind='project'",
            (project_id,),
        ).fetchall()
    )


def _error_codes(result: dict) -> set[str]:
    return {str(error["code"]) for error in result["errors"]}


SOURCE_TREE = [
    {
        "wbs_id": "WBS-SRC-A",
        "code": "A",
        "name": "Design",
        "parent_wbs_id": SRC_ROOT,
        "sequence_number": "10",
    },
    {
        "wbs_id": "WBS-SRC-B",
        "code": "B",
        "name": "Build",
        "parent_wbs_id": SRC_ROOT,
        "sequence_number": "20",
    },
    {
        "wbs_id": "WBS-SRC-B1",
        "code": "B.1",
        "name": "Foundation",
        "parent_wbs_id": "WBS-SRC-B",
        "sequence_number": "21",
    },
    {
        "wbs_id": "WBS-SRC-B1a",
        "code": "B.1.1",
        "name": "Excavation",
        "parent_wbs_id": "WBS-SRC-B1",
        "sequence_number": "22",
    },
]


def _export(app, cookie: str, project_id: str) -> str:
    status, body = _request(
        app,
        "GET",
        f"/api/projects/{project_id}/exchange/export?dataset=wbs",
        cookie=cookie,
    )
    assert status == 200, body[:400]
    return _json(body)["content"]


def _export_rows(app, cookie: str, project_id: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(_export(app, cookie, project_id))))


def _seed_source(app, cookie: str) -> str:
    """Hang a multi-level tree off the source project's own root, then export it."""
    status, result = _apply(
        app, cookie, SRC, _csv(SOURCE_TREE), "wbs-seed-src", root_policy=None
    )
    assert status == 200, result
    return _export(app, cookie, SRC)


def test_wbs_root_conflict_blocks_preview_and_apply_without_writing_anything(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, SRC, "Source project")
        _create_project(runtime.app, cookie, DST, "Destination project")
        content = _seed_source(runtime.app, cookie)

        preview = _preview(runtime.app, cookie, DST, content)
        assert preview["valid"] is False
        assert "WBS_ROOT_CONFLICT" in _error_codes(preview)
        assert preview.get("wbs_root") is None

        status, applied = _apply(runtime.app, cookie, DST, content, "wbs-reject-1")
        assert status == 400, applied
        assert applied["valid"] is False
        assert "WBS_ROOT_CONFLICT" in _error_codes(applied)
        # The rejected file left the target exactly as the initializer made it.
        assert _stored_wbs(runtime, DST) == {
            DST_ROOT: {
                "parent_kind": "project",
                "parent_wbs_id": None,
                "code": "1",
                "name": "Destination project",
                "sequence_number": 0,
            }
        }
        assert _roots(runtime, DST) == [DST_ROOT]
    finally:
        runtime.close()


def test_wbs_root_map_rehangs_the_tree_and_keeps_one_project_root(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, SRC, "Source project")
        _create_project(runtime.app, cookie, DST, "Destination project")
        content = _seed_source(runtime.app, cookie)

        preview = _preview(runtime.app, cookie, DST, content, root_policy="map")
        assert preview["valid"] is True, preview["errors"]
        assert preview["wbs_root"] == {
            "policy": "map",
            "action": "map",
            "source_root_id": SRC_ROOT,
            "target_root_id": DST_ROOT,
            "notes": preview["wbs_root"]["notes"],
        }
        assert "root_plan" not in preview  # the internal plan is not part of the DTO

        status, applied = _apply(
            runtime.app, cookie, DST, content, "wbs-map-1", root_policy="map"
        )
        assert status == 200, applied
        assert applied["created"] == [
            "WBS-SRC-A",
            "WBS-SRC-B",
            "WBS-SRC-B1",
            "WBS-SRC-B1a",
        ]
        assert applied["wbs_root"]["action"] == "map"

        stored = _stored_wbs(runtime, DST)
        assert _roots(runtime, DST) == [DST_ROOT]
        # The target root is untouched: mapping is an identity decision, not an
        # overwrite of live data.
        assert stored[DST_ROOT] == {
            "parent_kind": "project",
            "parent_wbs_id": None,
            "code": "1",
            "name": "Destination project",
            "sequence_number": 0,
        }
        assert stored["WBS-SRC-A"]["parent_wbs_id"] == DST_ROOT
        assert stored["WBS-SRC-A"]["parent_kind"] == "wbs"
        assert stored["WBS-SRC-B"]["parent_wbs_id"] == DST_ROOT
        assert stored["WBS-SRC-B1"]["parent_wbs_id"] == "WBS-SRC-B"
        assert stored["WBS-SRC-B1a"]["parent_wbs_id"] == "WBS-SRC-B1"
        assert SRC_ROOT not in stored

        source_rows = {
            row["wbs_id"]: row
            for row in _export_rows(runtime.app, cookie, SRC)
            if row["wbs_id"] != SRC_ROOT
        }
        target_rows = {
            row["wbs_id"]: row
            for row in _export_rows(runtime.app, cookie, DST)
            if row["wbs_id"] != DST_ROOT
        }
        assert set(target_rows) == set(source_rows)
        for wbs_id, row in source_rows.items():
            other = target_rows[wbs_id]
            assert other["code"] == row["code"]
            assert other["name"] == row["name"]
            assert other["sequence_number"] == row["sequence_number"]
            assert other["parent_wbs_id"] == (
                DST_ROOT if row["parent_wbs_id"] == SRC_ROOT else row["parent_wbs_id"]
            )
    finally:
        runtime.close()


def test_wbs_root_map_still_enforces_the_project_root_constraint(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, SRC, "Source project")
        _create_project(runtime.app, cookie, DST, "Destination project")
        content = _seed_source(runtime.app, cookie)
        status, applied = _apply(
            runtime.app, cookie, DST, content, "wbs-map-1", root_policy="map"
        )
        assert status == 200, applied
        row = runtime.connection.execute(
            "SELECT tenant_id, project_revision FROM wbs_master WHERE wbs_id=?",
            (DST_ROOT,),
        ).fetchone()
        assert row is not None
        tenant_id, project_revision = str(row[0]), int(row[1])
        with pytest.raises(sqlite3.IntegrityError):
            runtime.connection.execute(
                "INSERT INTO wbs_master (tenant_id, project_id, project_revision, "
                "wbs_id, parent_kind, parent_wbs_id, code, name, sequence_number, "
                "record_revision) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    tenant_id,
                    DST,
                    project_revision,
                    "WBS-SECOND-ROOT",
                    "project",
                    None,
                    "99",
                    "A second root",
                    99,
                    1,
                ),
            )
        runtime.connection.rollback()
        assert _roots(runtime, DST) == [DST_ROOT]
        index = runtime.connection.execute(
            "SELECT sql FROM sqlite_master WHERE name='uq_wbs_master_project_root'"
        ).fetchone()
        assert index is not None and "parent_kind = 'project'" in str(index[0])
    finally:
        runtime.close()


def test_wbs_matching_roots_are_reused_without_renaming_the_target_root(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, DST, "Destination project")
        content = _csv(
            [
                {
                    "wbs_id": DST_ROOT,
                    "code": "Z",
                    "name": "Attempted root rename",
                    "parent_wbs_id": "",
                    "sequence_number": "5",
                },
                {
                    "wbs_id": "WBS-MATCH-1",
                    "code": "Z.1",
                    "name": "Real child",
                    "parent_wbs_id": DST_ROOT,
                    "sequence_number": "6",
                },
            ]
        )

        preview = _preview(runtime.app, cookie, DST, content)
        assert preview["valid"] is True, preview["errors"]
        assert preview["wbs_root"]["action"] == "reuse"
        assert preview["wbs_root"]["source_root_id"] == DST_ROOT
        assert preview["wbs_root"]["target_root_id"] == DST_ROOT

        status, applied = _apply(runtime.app, cookie, DST, content, "wbs-match-1")
        assert status == 200, applied
        assert applied["created"] == ["WBS-MATCH-1"]
        stored = _stored_wbs(runtime, DST)
        assert stored[DST_ROOT]["code"] == "1"
        assert stored[DST_ROOT]["name"] == "Destination project"
        assert stored["WBS-MATCH-1"]["parent_wbs_id"] == DST_ROOT
        assert _roots(runtime, DST) == [DST_ROOT]
    finally:
        runtime.close()


def test_wbs_root_map_never_repurposes_an_existing_node_identity(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, SRC, "Source project")
        _create_project(runtime.app, cookie, DST, "Destination project")
        content = _seed_source(runtime.app, cookie)
        status, seeded = _apply(
            runtime.app, cookie, DST, content, "wbs-seed-dst", root_policy="map"
        )
        assert status == 200, seeded

        # A file root that claims an identity the target already uses for an
        # ordinary node would silently re-parent live data.
        claim = _csv(
            [
                {
                    "wbs_id": "WBS-SRC-B",
                    "code": "Q",
                    "name": "Claimed node",
                    "parent_wbs_id": "",
                    "sequence_number": "1",
                },
                {
                    "wbs_id": "WBS-CLAIM-CHILD",
                    "code": "Q.1",
                    "name": "Claimed child",
                    "parent_wbs_id": "WBS-SRC-B",
                    "sequence_number": "2",
                },
            ]
        )
        preview = _preview(runtime.app, cookie, DST, claim, root_policy="map")
        assert preview["valid"] is False
        assert "WBS_ROOT_IDENTITY_COLLISION" in _error_codes(preview)

        # And an ordinary row cannot take the root's identity either.
        usurp = _csv(
            [
                {
                    "wbs_id": DST_ROOT,
                    "code": "K",
                    "name": "Child wearing a root",
                    "parent_wbs_id": "WBS-SRC-A",
                    "sequence_number": "3",
                }
            ]
        )
        preview = _preview(runtime.app, cookie, DST, usurp, root_policy="map")
        assert preview["valid"] is False
        assert "WBS_ROOT_IDENTITY_COLLISION" in _error_codes(preview)
        assert _roots(runtime, DST) == [DST_ROOT]
    finally:
        runtime.close()


def test_wbs_import_refuses_a_file_with_two_roots(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, DST, "Destination project")
        content = _csv(
            [
                {
                    "wbs_id": "WBS-TOP-1",
                    "code": "T1",
                    "name": "First top level",
                    "parent_wbs_id": "",
                    "sequence_number": "1",
                },
                {
                    "wbs_id": "WBS-TOP-2",
                    "code": "T2",
                    "name": "Second top level",
                    "parent_wbs_id": "",
                    "sequence_number": "2",
                },
            ]
        )
        preview = _preview(runtime.app, cookie, DST, content, root_policy="map")
        assert preview["valid"] is False
        assert "WBS_MULTIPLE_SOURCE_ROOTS" in _error_codes(preview)
        status, applied = _apply(
            runtime.app, cookie, DST, content, "wbs-two-roots", root_policy="map"
        )
        assert status == 400, applied
        assert _stored_wbs(runtime, DST) == {
            DST_ROOT: {
                "parent_kind": "project",
                "parent_wbs_id": None,
                "code": "1",
                "name": "Destination project",
                "sequence_number": 0,
            }
        }
    finally:
        runtime.close()


def test_wbs_rootless_target_receives_the_file_root_as_the_project_parent(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, SRC, "Source project")
        _create_project(runtime.app, cookie, DST, "Destination project")
        content = _seed_source(runtime.app, cookie)

        # A target whose project-parent node was removed: the file root is
        # written as the root rather than folded into a non-existent one.
        runtime.connection.execute(
            "DELETE FROM wbs_master WHERE project_id=? AND wbs_id=?", (DST, DST_ROOT)
        )
        runtime.connection.commit()
        assert _roots(runtime, DST) == []

        preview = _preview(runtime.app, cookie, DST, content, root_policy="map")
        assert preview["valid"] is True, preview["errors"]
        assert preview["wbs_root"]["action"] == "create"

        status, applied = _apply(
            runtime.app, cookie, DST, content, "wbs-create-1", root_policy="map"
        )
        assert status == 200, applied
        assert SRC_ROOT in applied["created"]
        assert _roots(runtime, DST) == [SRC_ROOT]
        stored = _stored_wbs(runtime, DST)
        assert stored[SRC_ROOT]["parent_kind"] == "project"
        assert stored[SRC_ROOT]["code"] == "1"
        assert stored["WBS-SRC-A"]["parent_wbs_id"] == SRC_ROOT
    finally:
        runtime.close()


def test_wbs_root_map_rolls_the_whole_batch_back_on_a_mid_write_conflict(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, DST, "Destination project")
        # Deeper than the Data Limits tab ceiling, so the write fails halfway
        # through the batch even though every row validated.
        rows = []
        parent = DST_ROOT
        for step in range(1, 61):
            wbs_id = f"WBS-DEEP-{step:02d}"
            rows.append(
                {
                    "wbs_id": wbs_id,
                    "code": f"D{step}",
                    "name": f"Level {step}",
                    "parent_wbs_id": parent,
                    "sequence_number": str(step),
                }
            )
            parent = wbs_id
        content = _csv(rows)
        preview = _preview(runtime.app, cookie, DST, content)
        assert preview["valid"] is True, preview["errors"][:3]

        status, applied = _apply(runtime.app, cookie, DST, content, "wbs-deep-1")
        assert status == 400, applied
        assert applied["atomic"] is True
        assert applied["errors"][0]["code"] == "WBS_LEVEL_LIMIT_REACHED"
        assert _stored_wbs(runtime, DST) == {
            DST_ROOT: {
                "parent_kind": "project",
                "parent_wbs_id": None,
                "code": "1",
                "name": "Destination project",
                "sequence_number": 0,
            }
        }
    finally:
        runtime.close()


def test_wbs_root_policy_is_validated_and_scoped_to_the_wbs_dataset(
    tmp_path: Path,
) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _create_project(runtime.app, cookie, DST, "Destination project")

        status, body = _request(
            runtime.app,
            "POST",
            f"/api/projects/{DST}/exchange/import/preview",
            body={
                "dataset": "wbs",
                "content": _csv(
                    [
                        {
                            "wbs_id": "WBS-X",
                            "code": "X",
                            "name": "X",
                            "parent_wbs_id": DST_ROOT,
                            "sequence_number": "1",
                        }
                    ]
                ),
                "format": "csv",
                "wbs_root_policy": "force",
            },
            cookie=cookie,
        )
        assert status == 400, body[:400]
        assert _json(body)["code"] == "EXCHANGE_WBS_ROOT_POLICY_UNKNOWN"

        status, body = _request(
            runtime.app,
            "POST",
            f"/api/projects/{DST}/exchange/import/preview",
            body={
                "dataset": "activities",
                "content": "activity_id,name\n",
                "format": "csv",
                "wbs_root_policy": "map",
            },
            cookie=cookie,
        )
        assert status == 400, body[:400]
        assert _json(body)["code"] == "EXCHANGE_WBS_ROOT_POLICY_NOT_APPLICABLE"
    finally:
        runtime.close()
