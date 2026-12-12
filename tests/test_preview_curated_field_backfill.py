"""PRO-004: an existing preview project gains curated fields added after it was seeded.

Help (G57535-02), Ch. 6 *Suspend or resume an activity's progress*, printed page 16 of 61
(PDF page 278): "You can show suspend and resume dates as columns." A project created before
those ids joined ``CURATED_FIELD_IDS`` already stores and serves the dates, but the Columns
dialog could not offer them, because the preview seeds the catalogue only at project creation.
``backfill_curated_fields`` is wired as the field service's ``presentation_initializer`` --
the same hook production uses for ``ensure_project_presentation`` -- so reading the registry
repairs the catalogue instead of leaving the field unreachable.

Every step below goes through the WSGI app and the real SQLite store; the absence and the
return are both checked in the table, not only in the response body.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

RPS_PROJECT = "preview-rps-01"
NSE_PROJECT = "preview-nse-02"
REGISTRY_VERSION = "p6-field-registry.v1"
REGISTRY_PATH = f"/api/projects/{RPS_PROJECT}/p6/fields/{REGISTRY_VERSION}"
LAYOUT_PATH = f"/api/projects/{RPS_PROJECT}/p6/layouts/project/activity"
SUSPEND_PAIR = ("activity.suspend_date", "activity.resume_date")


def _request(app, method: str, path: str, *, cookie: str):
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "CONTENT_LENGTH": "0",
        "wsgi.input": BytesIO(b""),
        "HTTP_COOKIE": f"cp_session={cookie}",
    }
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    body = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(body)


def _stored_ids(runtime, project_id: str = RPS_PROJECT) -> set[str]:
    return {
        row[0]
        for row in runtime.connection.execute(
            "SELECT field_id FROM p6_field_registry WHERE project_id = ?", (project_id,)
        ).fetchall()
    }


def test_reading_the_registry_backfills_the_curated_ids_an_older_seed_lacks(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        cookie = planner.session_id

        status, payload = _request(runtime.app, "GET", REGISTRY_PATH, cookie=cookie)
        assert status == 200, payload
        seeded = {entry["field_id"] for entry in payload["fields"]}
        assert set(SUSPEND_PAIR) <= seeded, sorted(seeded)

        # Simulate the database this branch inherits: a project row written before the
        # pair joined CURATED_FIELD_IDS.
        runtime.connection.execute(
            "DELETE FROM p6_field_registry WHERE project_id = ? AND field_id IN (?, ?)",
            (RPS_PROJECT, *SUSPEND_PAIR),
        )
        runtime.connection.commit()
        assert set(SUSPEND_PAIR) & _stored_ids(runtime) == set()

        layout_before = _request(runtime.app, "GET", LAYOUT_PATH, cookie=cookie)

        status, repaired = _request(runtime.app, "GET", REGISTRY_PATH, cookie=cookie)
        assert status == 200, repaired
        offered = {entry["field_id"] for entry in repaired["fields"]}
        assert set(SUSPEND_PAIR) <= offered, sorted(offered)

        # The repair is persisted catalogue rows, not a response the next read forgets.
        assert set(SUSPEND_PAIR) <= _stored_ids(runtime)

        # Scope: the backfill adds the curated catalogue, never the whole field registry.
        assert "activity.accounting_variance" not in offered
        assert "activity.accounting_variance" not in _stored_ids(runtime)

        # The project's persisted layout is untouched -- no invented column order.
        assert _request(runtime.app, "GET", LAYOUT_PATH, cookie=cookie) == layout_before

        # And re-reading is idempotent: one row per curated id, no duplicates.
        _request(runtime.app, "GET", REGISTRY_PATH, cookie=cookie)
        rows = runtime.connection.execute(
            "SELECT field_id, COUNT(*) FROM p6_field_registry "
            "WHERE project_id = ? AND field_id IN (?, ?) GROUP BY field_id",
            (RPS_PROJECT, *SUSPEND_PAIR),
        ).fetchall()
        assert sorted(rows) == [(field_id, 1) for field_id in sorted(SUSPEND_PAIR)], rows
    finally:
        runtime.close()


def test_the_backfill_is_per_project_scope(tmp_path: Path) -> None:
    """Repairing one project's catalogue must not quietly rewrite another project's."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        cookie = planner.session_id
        nse_path = f"/api/projects/{NSE_PROJECT}/p6/fields/{REGISTRY_VERSION}"
        placeholders = ", ".join("?" for _ in SUSPEND_PAIR)
        for project_id in (RPS_PROJECT, NSE_PROJECT):
            runtime.connection.execute(
                f"DELETE FROM p6_field_registry WHERE project_id = ? AND field_id IN ({placeholders})",
                (project_id, *SUSPEND_PAIR),
            )
        runtime.connection.commit()

        status, _ = _request(runtime.app, "GET", REGISTRY_PATH, cookie=cookie)
        assert status == 200
        assert set(SUSPEND_PAIR) <= _stored_ids(runtime)
        # The untouched project stays exactly as its own seed left it.
        assert set(SUSPEND_PAIR) & _stored_ids(runtime, NSE_PROJECT) == set()

        status, _ = _request(runtime.app, "GET", nse_path, cookie=cookie)
        assert status == 200
        assert set(SUSPEND_PAIR) <= _stored_ids(runtime, NSE_PROJECT)
    finally:
        runtime.close()
