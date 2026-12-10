"""TOOLS-001 over the *composed* production application.

The family is mounted the way the deployment mounts it — additively, at the end of
``build_project_lifecycle_wsgi_app``'s family tuple — against the real SQLite repositories the
Apply Actuals composition fixture builds: one connection, the Activity Master rows, the resource
assignments, the schedule settings. Nothing here is a stub except the project registry the
lifecycle API is handed, and even that is honest: the checker's project list falls back to the
projects that actually have activities when no registry rows exist.

A pass means:

* ``/p6/project-checker`` answers in the composed app, and the neighbouring ``/p6/apply-actuals``
  namespace still answers as it did before the mount;
* a run over that real data finds what the data actually contains — the assignment with no
  primary marker (BR-07) — and the report the register stores names it;
* the stored run reads back through the transport, verified against its digest, and renders as
  the HTML document Help index 454 describes, open decisions included;
* a project the tenant does not have is refused instead of being scanned;
* the family is simply not mounted when the deployment has no SQLite Activity Master connection,
  so the namespace answers with the lifecycle router's own 404.

Help basis: G57535-02 Ch.11, committed ``pages.txt`` indices 452-454 (printed "Page 29 of 31" to
"Page 31 of 31").
"""

from __future__ import annotations

import io
import json
import sqlite3
from typing import Any

from construction_pm.http.production_composition import _build_project_checker_routes
from test_apply_actuals_production_composition import (
    PROJECT,
    _app,
    _call,
    _fixture,
)

PC = f"/api/projects/{PROJECT}/p6/project-checker"


def _checks(payload: dict) -> dict[str, dict]:
    return {
        check["check_id"]: check
        for section in payload["sections"]
        for check in section["checks"]
    }


def _raw(app: Any, path: str) -> tuple[str, dict[str, str], bytes]:
    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": "",
        "CONTENT_LENGTH": "0",
        "HTTP_COOKIE": "cp_session=s1",
        "wsgi.input": io.BytesIO(b""),
    }
    captured: list[tuple[str, list[tuple[str, str]]]] = []
    chunks: list[bytes] = []

    def start_response(status, headers):
        captured.append((status, list(headers)))
        return chunks.append

    emitted = list(app(environ, start_response))
    status, headers = captured[-1]
    return status, dict(headers), b"".join(chunks) or b"".join(emitted)


def test_the_namespace_answers_from_the_composed_application() -> None:
    app, _audits = _app(_fixture())
    status, row = _call(app, "GET", PC)
    assert status == "200 OK", row
    assert row["contract"] == "cubi-project-checker.v1"
    assert [entry["project_id"] for entry in row["available_projects"]] == [PROJECT]
    assert row["defaults"]["groups"] == ["business_rule", "foreign_key", "unique_key"]
    assert row["last_run"] is None

    status, catalogue = _call(app, "GET", f"{PC}/catalogue")
    assert status == "200 OK"
    assert len(catalogue["checks"]) >= 20
    assert all(entry["sql"].strip().upper().startswith("SELECT") for entry in catalogue["checks"])


def test_a_run_over_real_stored_data_finds_the_assignment_with_no_primary_marker() -> None:
    """The composition fixture assigns 40h of R-1 to A1 and marks nothing primary (BR-07)."""

    app, audits = _app(_fixture())
    status, answer = _call(app, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    assert status == "200 OK", answer
    checks = _checks(answer)
    assert [finding["subject"] for finding in checks["BR-07"]["findings"]] == ["A1"]
    assert checks["BR-07"]["severity_label"] == "Low"
    assert answer["totals"]["activities_scanned"] == 3
    assert answer["totals"]["violations"] >= 1
    assert answer["summary"].startswith(f"{answer['totals']['checks_run']}/")

    # The audit trail names the run and its numbers, not the whole document.
    run_events = [event for event in audits if event["action"] == "project_checker.run"]
    assert [event["entity_id"] for event in run_events] == [answer["run_id"]]
    assert run_events[0]["detail"]["totals"]["violations"] == answer["totals"]["violations"]

    status, listed = _call(app, "GET", f"{PC}/runs", query="limit=2")
    assert status == "200 OK"
    assert [entry["run_id"] for entry in listed["runs"]] == [answer["run_id"]]
    assert listed["limit"] == 2  # the adapter carried the query string

    status, stored = _call(app, "GET", f"{PC}/runs/{answer['run_id']}")
    assert status == "200 OK"
    assert stored["digest"] == answer["digest"]
    assert _checks(stored)["BR-07"]["findings"] == checks["BR-07"]["findings"]


def test_the_served_report_is_the_html_document_help_describes() -> None:
    app, _audits = _app(_fixture())
    _status, answer = _call(app, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    status, headers, body = _raw(app, f"{PC}/runs/{answer['run_id']}/report.html")
    assert status == "200 OK", status
    assert headers["Content-Type"].startswith("text/html")
    assert headers["Content-Disposition"] == 'inline; filename="ProjectCheckReport.html"'
    text = body.decode("utf-8")
    assert text.startswith("<!doctype html>")
    assert 'id="overview"' in text
    for label in ("Important", "Significant", "Moderate", "Low"):
        assert label in text
    assert "Business Rules" in text and "Unique Key" in text
    assert "Open decisions" in text and "Option A — implement" in text
    assert "primary resource" in text  # the clause the owner has to decide on


def test_a_project_the_tenant_does_not_have_is_refused_not_scanned() -> None:
    app, _audits = _app(_fixture())
    status, payload = _call(app, "POST", f"{PC}/run", body={"project_ids": [PROJECT, "P-GHOST"]})
    assert status == "400 Bad Request", payload
    assert payload["code"] == "PROJECT_CHECKER_PROJECT_UNKNOWN"
    assert _call(app, "GET", f"{PC}/runs")[1]["runs"] == []


def test_the_mount_shadows_no_other_family() -> None:
    app, _audits = _app(_fixture())
    status, row = _call(app, "GET", f"/api/projects/{PROJECT}/p6/apply-actuals")
    assert status == "200 OK", row
    assert row["contract_version"] == "p6-apply-actuals.v1"


def test_the_family_is_not_mounted_without_a_sqlite_activity_master() -> None:
    """A deployment the checker cannot read gets no namespace, and the router still answers."""

    assert _build_project_checker_routes(
        activities=None,
        lifecycle_api=None,
        administration_api=None,
        audit_recorder=None,
        clock=None,
    ) is None

    class _NotSQLite:
        connection = object()

    assert _build_project_checker_routes(
        activities=_NotSQLite(),
        lifecycle_api=None,
        administration_api=None,
        audit_recorder=None,
        clock=None,
    ) is None


def test_the_register_tables_live_on_the_shared_connection_without_moving_its_pragmas() -> None:
    fixture = _fixture()
    connection = fixture["connection"]
    before = connection.execute("PRAGMA foreign_keys").fetchone()[0]
    app, _audits = _app(fixture)
    _call(app, "POST", f"{PC}/run", body={"project_ids": [PROJECT]})
    names = {
        row[0]
        for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"project_checker_runs", "project_checker_run_projects"} <= names
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == before
    stored = json.loads(
        connection.execute("SELECT payload FROM project_checker_runs").fetchone()[0]
    )
    assert stored["projects"] == [PROJECT]
    assert isinstance(connection.execute("SELECT 1").fetchone()[0], int)


def test_two_runs_are_two_records_of_the_same_findings() -> None:
    """The register keeps history, which is what Help's cleared 'Overwrite Existing' is for."""

    app, _audits = _app(_fixture())
    first = _call(app, "POST", f"{PC}/run", body={"overwrite_existing": False})[1]
    second = _call(app, "POST", f"{PC}/run", body={"overwrite_existing": False})[1]
    assert first["digest"] == second["digest"]
    assert first["run_id"] != second["run_id"], "the composition clock moves one second per request"
    assert first["report_file_name"].startswith("ProjectCheckReport20")
    listed = _call(app, "GET", f"{PC}/runs")[1]["runs"]
    assert {entry["run_id"] for entry in listed} == {first["run_id"], second["run_id"]}
    assert {entry["report_file_name"] for entry in listed} == {
        first["report_file_name"],
        second["report_file_name"],
    }
