"""SCH-006 activity-count witness: stored rows == published input == engine output.

Help v26 G57535-02 shows activity counts to users (the Activities filter counter,
the progress read-outs), so a count on screen has to be the count of the
*authoritative input* the engine ran on — not the repository's current state and
not a number a client derived by itself.

The gap this witness closes is that the count used to be unobservable
read-only. :meth:`AuthoritativeScheduleQueryExecutor._resolve_snapshot_id`
(backend_p0/authoritative_schedule_query.py:502) refuses a query without
``constraints["snapshot_id"]``, and the only surface that ever returned a
snapshot id was ``POST /p6/schedule/snapshots`` — a write. The web client could
name the input behind a count only by publishing one
(apps/web/src/schedule-cycle.ts:144-168). ``GET
/api/projects/{project}/p6/schedule/snapshots/latest`` now answers the same
identity plus the input counts, taken from the snapshot's own canonical payload
— the exact bytes its hash was computed over — so a summary cannot drift from
the input it names.

Selection follows the owner's 2026-12-09 decision: use projects that already
exist, prefer the data-rich ones, and never mutate a real project. The three
CUBI-REF projects (180 activities, 238 relationships, 240 assignments, 129-135
WBS nodes each, from the frozen bundle
``src/construction_pm/importing/data/cubi_reference_projects.v1.json.gz``) are
seeded by the preview runtime itself (preview/runtime.py:1435). Nothing here
creates a project.

The runtime is module-scoped on one throw-away SQLite file, because opening it
means importing the whole reference bundle and running the engine per project;
re-opening it seven times cost 9:56 locally. Isolation is proven inside the
first test before anything writes.

Run::

    py -3 -m pytest -q tests/e2e_sch006_activity_count_witness.py
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import sqlite3
import tempfile
from datetime import datetime, timezone
from io import BytesIO
from itertools import combinations
from pathlib import Path

import pytest

from construction_pm.backend_p0.models import BackendScope
from construction_pm.p6_schedule_snapshot_publication_api import (
    activity_id_digest,
    snapshot_input_counts,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE, PREVIEW_TENANT_ID
from construction_pm.schedule_input_snapshot_repository import ScheduleInputSnapshot

TENANT = PREVIEW_TENANT_ID
REFERENCE_PROJECTS = ("CUBI-REF-001", "CUBI-REF-002", "CUBI-REF-003")
EXPECTED_ACTIVITIES = 180
EXPECTED_RELATIONSHIPS = 238
DEPLOYED_ALIAS_HOST = "cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"
SNAPSHOT_ROUTE = "/p6/schedule/snapshots/latest"
COUNT_KEYS = (
    "activities",
    "relationships",
    "activity_calendar_assignments",
    "relationship_lag_calendar_assignments",
    "constraints",
    "activity_id_digest",
)


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str = ""):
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
    if cookie:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = int(str(status).split(" ", 1)[0])

    chunks: list[bytes] = []
    for chunk in app(environ, start_response):
        chunks.append(chunk if isinstance(chunk, bytes) else str(chunk).encode())
    return int(captured["status"]), b"".join(chunks)


def _json(status: int, body: bytes, expected: int = 200):
    assert status == expected, body[:600]
    return json.loads(body)


def _digest(ids) -> str:
    """The rule the API documents: sha256 over the sorted id set, newline-joined."""

    return hashlib.sha256("\n".join(sorted(ids)).encode("utf-8")).hexdigest()


def _stored_activity_ids(app, cookie: str, project: str) -> list[str]:
    status, body = _request(app, "GET", f"/api/projects/{project}/p6/activities", cookie=cookie)
    entries = _json(status, body)["activities"]
    return [str(entry["activity"]["activity_id"]) for entry in entries]


def _stored_relationship_count(app, cookie: str, project: str) -> int:
    status, body = _request(app, "GET", f"/api/projects/{project}/p6/relationships", cookie=cookie)
    return len(_json(status, body)["relationships"])


def _summary(app, cookie: str, project: str, *, expected: int = 200) -> dict:
    status, body = _request(app, "GET", f"/api/projects/{project}{SNAPSHOT_ROUTE}", cookie=cookie)
    return _json(status, body, expected)


def _fact(app, cookie: str, user_id: str, summary: dict) -> tuple[dict, dict]:
    status, body = _request(
        app,
        "POST",
        "/api/v1/schedule/query",
        body={
            "contract_version": "schedule-query.v1",
            "query_id": "SCH006-WITNESS",
            "scope": summary["scope"],
            "requested_by": user_id,
            "query_text": "how many activities are scheduled",
            "kind": "fact",
            "language": "en",
            "constraints": {"snapshot_id": summary["snapshot_id"]},
        },
        cookie=cookie,
    )
    payload = _json(status, body)
    assert payload["contract_version"] == "schedule-query-result.v1", payload
    return payload["data"], payload


def _snapshot_rows(runtime, project: str) -> list[tuple]:
    return runtime.connection.execute(
        "SELECT snapshot_id, snapshot_hash, created_at, record_revision "
        "FROM schedule_input_snapshot WHERE tenant_id=? AND project_id=? "
        "ORDER BY created_at, snapshot_id",
        (TENANT, project),
    ).fetchall()


def _context_rows(runtime, project: str) -> list[tuple]:
    return runtime.connection.execute(
        "SELECT snapshot_id, context_sha256 FROM schedule_calculation_context "
        "WHERE tenant_id=? AND project_id=?",
        (TENANT, project),
    ).fetchall()


def _project_revision(app, cookie: str, project: str) -> int:
    status, body = _request(app, "GET", f"/api/projects/{project}", cookie=cookie)
    return int(_json(status, body)["project"]["revision"])


WITNESS_JSON = os.environ.get("SCH006_WITNESS_JSON", "")


def _witness(section: str, **facts) -> None:
    """Append one measurement to the unit's evidence file.

    Opt-in: no CI job sets `SCH006_WITNESS_JSON`, so the assertions run there
    unchanged. Locally the same run leaves a reviewable record of the numbers the
    unit report cites, per project rather than in aggregate.
    """

    if not WITNESS_JSON:
        return
    path = Path(WITNESS_JSON)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps({"section": section, **facts}, ensure_ascii=False, sort_keys=True) + "\n"
        )


@pytest.fixture(scope="module")
def preview():
    """One isolated preview runtime for the whole witness module."""

    directory = Path(tempfile.mkdtemp(prefix="cubi-sch006-"))
    runtime = open_preview_runtime(directory / "preview.sqlite3", reset=True)
    runtime.scratch_dir = directory  # type: ignore[attr-defined]
    try:
        yield runtime
    finally:
        runtime.close()
        shutil.rmtree(directory, ignore_errors=True)


@pytest.fixture(scope="module")
def admin(preview):
    return preview.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id


@pytest.fixture(scope="module")
def viewer(preview):
    return preview.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id


def test_environment_is_isolated_before_any_write(preview, admin, monkeypatch) -> None:
    """Prove the write surface cannot reach the deployed runtime, then use it.

    The owner's rule: a test may write only in an isolated Test/Preview
    environment, and isolation must be proven before the write. Three facts do
    it, and the strongest is the second:

    1. the runtime's only database connection is a file-based SQLite under a
       temp directory (read back through ``PRAGMA database_list``) and it holds
       no connection pool at all;
    2. with **every outbound socket forbidden** the publish still succeeds — so
       the write path needs no network, and a path that needs no network cannot
       reach the deployed alias however many credentials are in the environment;
    3. the row that write created is absent from the local Postgres test cluster
       too, so the two environments share no storage.
    """

    runtime = preview
    database = Path(runtime.database)
    assert isinstance(runtime.connection, sqlite3.Connection), type(runtime.connection)
    listed = runtime.connection.execute("PRAGMA database_list").fetchall()
    main_file = Path(str(listed[0][2])).resolve()
    assert main_file == database.resolve(), (main_file, database)
    assert not hasattr(runtime, "pool"), "the preview runtime holds a server connection pool"

    dsn = os.getenv("CONSTRUCTION_PM_POSTGRES_DSN") or os.getenv("P6_TEST_POSTGRES_DSN") or ""
    if dsn:
        assert "127.0.0.1" in dsn or "localhost" in dsn, "the test DSN is not loopback"
    assert DEPLOYED_ALIAS_HOST not in {TENANT, str(database), str(main_file), dsn}

    before = _snapshot_rows(runtime, "preview-rps-01")

    def _no_outbound_socket(*args, **kwargs):
        raise AssertionError("SCH-006 preview write attempted a network connection")

    monkeypatch.setattr(socket, "socket", _no_outbound_socket)
    status, body = _request(
        runtime.app,
        "POST",
        "/api/projects/preview-rps-01/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
        cookie=admin,
    )
    monkeypatch.undo()

    published = _json(status, body, 201)
    after = _snapshot_rows(runtime, "preview-rps-01")
    assert len(after) == len(before) + 1, (len(before), len(after))
    assert published["snapshot_id"] in {row[0] for row in after}, published
    assert published["activities"] == 14, published
    assert _project_revision(runtime.app, admin, "preview-rps-01") == 7

    if dsn:
        import psycopg

        probe = psycopg.connect(dsn, autocommit=True)
        try:
            try:
                rows = probe.execute(
                    "SELECT count(*) FROM schedule_input_snapshot WHERE snapshot_id=%s",
                    (published["snapshot_id"],),
                ).fetchone()
                assert rows[0] == 0, rows
            except psycopg.Error:
                # No schedule tables in this cluster's default schema: the write
                # cannot have landed there either.
                pass
        finally:
            probe.close()


def test_each_project_is_isolated_from_the_other_two(preview, admin) -> None:
    """Isolation measured per project, not once for the tenant.

    The count is only authoritative if it belongs to the project the scope names, so
    each reference project is checked against its own rows: its stored activity
    records, its published snapshot rows, its calculation-context rows, and the ids
    its summary digests. Two cross-checks close the claim — the three published
    inputs are not copies of one payload, and a schedule query cannot borrow another
    project's snapshot to answer for its own.
    """

    app = preview.app
    tenant_rows = preview.connection.execute(
        "SELECT project_id, count(*) FROM activity_master WHERE tenant_id=? "
        "GROUP BY project_id ORDER BY project_id",
        (TENANT,),
    ).fetchall()
    assert [row[0] for row in tenant_rows] == list(REFERENCE_PROJECTS), tenant_rows
    assert {row[1] for row in tenant_rows} == {EXPECTED_ACTIVITIES}, tenant_rows

    own: dict[str, dict] = {}
    for project in REFERENCE_PROJECTS:
        stored_ids = _stored_activity_ids(app, admin, project)
        summary = _summary(app, admin, project)
        snapshots = {row[0] for row in _snapshot_rows(preview, project)}
        contexts = {row[0] for row in _context_rows(preview, project)}

        assert summary["scope"] == {
            "tenant_id": TENANT,
            "project_id": project,
            "project_revision": _project_revision(app, admin, project),
        }, project
        assert summary["activities"] == len(stored_ids) == EXPECTED_ACTIVITIES, project
        assert summary["activity_id_digest"] == _digest(stored_ids), project
        assert summary["snapshot_id"] in snapshots, project
        assert contexts <= snapshots, project

        own[project] = {
            "digest": summary["activity_id_digest"],
            "snapshot_id": summary["snapshot_id"],
            "scope": summary["scope"],
        }
        _witness(
            "preview_isolation_per_project",
            store="sqlite-preview",
            project=project,
            stored_activities=len(stored_ids),
            published_snapshots=len(snapshots),
            calculation_contexts=len(contexts),
            snapshot_id=summary["snapshot_id"],
            project_revision=summary["scope"]["project_revision"],
            activity_id_digest=summary["activity_id_digest"],
        )

    own_ids = {
        project: set(_stored_activity_ids(app, admin, project)) for project in REFERENCE_PROJECTS
    }
    for first_project, second_project in combinations(REFERENCE_PROJECTS, 2):
        assert not own_ids[first_project] & own_ids[second_project], (first_project, second_project)
    digests = {item["digest"] for item in own.values()}
    assert len(digests) == len(REFERENCE_PROJECTS), "the three inputs are one payload"

    first, second = REFERENCE_PROJECTS[0], REFERENCE_PROJECTS[1]
    status, body = _request(
        app,
        "POST",
        "/api/v1/schedule/query",
        body={
            "contract_version": "schedule-query.v1",
            "query_id": "SCH006-CROSS-PROJECT",
            "scope": own[second]["scope"],
            "requested_by": str(DEMO_USERS_BY_ROLE["admin"].user_id),
            "query_text": "how many activities are scheduled",
            "kind": "fact",
            "language": "en",
            "constraints": {"snapshot_id": own[first]["snapshot_id"]},
        },
        cookie=admin,
    )
    assert status != 200, body[:400]
    assert b"activity_count" not in body, body[:400]
    refusal = json.loads(body).get("code")
    assert refusal, body[:400]
    _witness(
        "preview_cross_project_refusal",
        store="sqlite-preview",
        project=second,
        borrowed_snapshot_id=own[first]["snapshot_id"],
        status=status,
        code=refusal,
    )


def test_stored_rows_published_input_and_engine_output_agree(preview, admin) -> None:
    """The SCH-006 claim itself, read-only, on all three data-rich projects.

    Three independently obtained numbers and two independently obtained id sets
    must agree for every project:

    * the stored activity records (``GET /p6/activities``),
    * the published authoritative input (``GET .../snapshots/latest``), whose
      counts come out of the snapshot's canonical payload,
    * the engine's own answer for that snapshot (the FACT schedule query).
    """

    app = preview.app
    for project in REFERENCE_PROJECTS:
        stored_ids = _stored_activity_ids(app, admin, project)
        relationship_count = _stored_relationship_count(app, admin, project)
        summary = _summary(app, admin, project)

        assert summary["kind"] == "schedule_input_snapshot_summary", summary
        assert summary["scope"]["tenant_id"] == TENANT, summary
        assert summary["scope"]["project_id"] == project, summary
        assert summary["scope"]["project_revision"] == _project_revision(app, admin, project), summary
        assert len(stored_ids) == len(set(stored_ids)) == EXPECTED_ACTIVITIES, project
        assert summary["activities"] == len(stored_ids), (project, summary["activities"])
        assert (
            summary["relationships"] == relationship_count == EXPECTED_RELATIONSHIPS
        ), (project, summary["relationships"], relationship_count)
        assert summary["activity_calendar_assignments"] == EXPECTED_ACTIVITIES, summary
        assert summary["activity_id_digest"] == _digest(stored_ids), project

        data, envelope = _fact(app, admin, str(DEMO_USERS_BY_ROLE["admin"].user_id), summary)
        assert data["activity_count"] == summary["activities"] == EXPECTED_ACTIVITIES, project
        assert sorted(data["activities"]) == sorted(stored_ids), project
        # The engine's answer is bound to the input the summary named: same
        # snapshot id, and the same hash the payload was measured against.
        check = data["schedule_check"]
        assert check["snapshot_id"] == summary["snapshot_id"], project
        assert check["snapshot_hash"] == summary["snapshot_hash"], project
        refs = {item["source_id"] for item in envelope["source_refs"]}
        assert summary["snapshot_id"] in refs, envelope["source_refs"]
        assert data["project_finish"], project


def test_latest_summary_writes_nothing(preview, admin) -> None:
    """GET is genuinely a read: no snapshot row, no context row, no revision bump.

    This is what makes the surface safe on the owner's real projects under the
    read-only rule, and it is checked against the stored rows rather than
    inferred from the HTTP verb.
    """

    runtime, app = preview, preview.app
    project = REFERENCE_PROJECTS[0]
    rows_before = _snapshot_rows(runtime, project)
    contexts_before = _context_rows(runtime, project)
    activity_ids_before = _stored_activity_ids(app, admin, project)
    revision_before = _project_revision(app, admin, project)

    first = _summary(app, admin, project)
    for _ in range(3):
        assert _summary(app, admin, project) == first

    assert _snapshot_rows(runtime, project) == rows_before, "the read created or changed rows"
    assert _context_rows(runtime, project) == contexts_before
    assert _stored_activity_ids(app, admin, project) == activity_ids_before
    assert _project_revision(app, admin, project) == revision_before


def test_publish_reports_the_same_numbers_as_the_read_route(preview, admin) -> None:
    """Both paths answer from the same stored payload, so they cannot disagree."""

    app = preview.app
    project = REFERENCE_PROJECTS[2]
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project}/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
        cookie=admin,
    )
    published = _json(status, body, 201)
    assert published["kind"] == "schedule_input_snapshot", published
    summary = _summary(app, admin, project)

    assert summary["snapshot_id"] == published["snapshot_id"], (summary, published)
    assert summary["snapshot_hash"] == published["snapshot_hash"]
    assert summary["calculation_identity"] == published["calculation_identity"]
    for key in COUNT_KEYS:
        assert key in published, sorted(published)
        assert summary[key] == published[key], key

    stored_ids = _stored_activity_ids(app, admin, project)
    assert published["activities"] == len(stored_ids) == EXPECTED_ACTIVITIES
    assert published["activity_id_digest"] == _digest(stored_ids)


def test_read_only_role_sees_the_count_but_cannot_publish(preview, admin, viewer) -> None:
    """Help v26 p. 74 Read Only: the summary is a view, publication stays a write.

    A viewer may learn which authoritative input a count came from; a viewer may
    not create one. Were the read bar the write bar, the count would stop being
    observable to exactly the account the guide describes as view-only.
    """

    runtime, app = preview, preview.app
    project = REFERENCE_PROJECTS[1]
    baseline = _summary(app, admin, project)

    assert _summary(app, viewer, project) == baseline

    rows_before = _snapshot_rows(runtime, project)
    status, body = _request(
        app,
        "POST",
        f"/api/projects/{project}/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
        cookie=viewer,
    )
    assert status == 403, body[:400]
    assert _snapshot_rows(runtime, project) == rows_before


def test_only_get_latest_and_post_collection_are_accepted(preview, admin) -> None:
    """No other verb on either path sneaks a write in; the old 405 contract holds."""

    runtime, app = preview, preview.app
    project = REFERENCE_PROJECTS[0]
    rows_before = _snapshot_rows(runtime, project)
    for method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        status, body = _request(
            app, method, f"/api/projects/{project}{SNAPSHOT_ROUTE}", body={}, cookie=admin
        )
        if method == "GET":
            assert status == 200, body[:200]
            continue
        assert status == 405, (method, body[:200])
        assert json.loads(body)["code"] == "P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED", method
    status, body = _request(app, "GET", f"/api/projects/{project}/p6/schedule/snapshots", cookie=admin)
    assert status == 405, body[:200]
    assert _snapshot_rows(runtime, project) == rows_before


def test_counts_come_from_the_stored_payload_and_fail_closed(preview, admin) -> None:
    """The helpers read the snapshot bytes, and refuse a payload that lies.

    ``snapshot_input_counts`` must agree with the live HTTP summary for the same
    record, and both helpers must raise rather than guess when a stored canonical
    payload duplicates an activity id or stops carrying a list — a count nobody
    can trust is worse than no count.
    """

    runtime, app = preview, preview.app
    project = REFERENCE_PROJECTS[0]
    summary = _summary(app, admin, project)
    row = runtime.connection.execute(
        "SELECT snapshot_id, canonical_payload, created_at FROM schedule_input_snapshot "
        "WHERE tenant_id=? AND project_id=? AND snapshot_id=?",
        (TENANT, project, summary["snapshot_id"]),
    ).fetchone()
    assert row is not None, summary["snapshot_id"]
    payload = json.loads(row[1])
    record = ScheduleInputSnapshot(
        scope=BackendScope(TENANT, project, summary["scope"]["project_revision"]),
        snapshot_id=row[0],
        snapshot_hash=hashlib.sha256(row[1].encode("utf-8")).hexdigest(),
        canonical_payload=row[1],
        calculation_identity=summary["calculation_identity"],
        created_at=datetime.fromisoformat(row[2]),
    )
    counts = snapshot_input_counts(record)
    assert counts == {key: summary[key] for key in COUNT_KEYS[:-1]}, (counts, summary)
    assert activity_id_digest(record) == summary["activity_id_digest"]
    assert counts["activities"] == len(payload["activities"])

    duplicated = dict(payload, activities=list(payload["activities"]) + [payload["activities"][0]])
    broken = ScheduleInputSnapshot(
        scope=record.scope,
        snapshot_id="SCH006-BROKEN-1",
        snapshot_hash=hashlib.sha256(json.dumps(duplicated).encode()).hexdigest(),
        canonical_payload=json.dumps(duplicated, sort_keys=True, separators=(",", ":")),
        calculation_identity=record.calculation_identity,
        created_at=datetime.now(timezone.utc),
    )
    with pytest.raises(ValueError, match="SNAPSHOT_ACTIVITY_ID_DUPLICATED"):
        activity_id_digest(broken)

    not_a_list = ScheduleInputSnapshot(
        scope=record.scope,
        snapshot_id="SCH006-BROKEN-2",
        snapshot_hash=hashlib.sha256(b"y").hexdigest(),
        canonical_payload=json.dumps(dict(payload, relationships={"a": 1}), sort_keys=True),
        calculation_identity=record.calculation_identity,
        created_at=datetime.now(timezone.utc),
    )
    with pytest.raises(ValueError, match="SNAPSHOT_PAYLOAD_COLLECTION_INVALID:relationships"):
        snapshot_input_counts(not_a_list)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
