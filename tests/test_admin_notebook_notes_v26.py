"""G57535-02 ch. 12 printed p. 50 + ch. 14 printed p. 67: the notebook is a stored record.

ADM-005b. These run over the preview runtime's HTTP surface, so each assertion covers the route,
the API DTO layer, the application service, the SQLite store, the migration and the audit trail
together - the same chain a deployed host answers with. Three printed rules are what is being
measured here: the notebook tab's entries belong to a topic that an administrator marked for this
view (p. 50), the Add/Modify/Delete gestures write the record rather than one browser's storage
(p. 67), and notebook entries cost the record-update privilege rather than the administrator's
dialog (ch. 14 printed pp. 165-166), which is why a planner can add a note and a viewer can only
read it.

Usage: py -X utf8 -m pytest tests/test_admin_notebook_notes_v26.py
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"
NOTES = f"{BASE}/notebook/notes"


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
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
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(status: int, body: bytes):
    assert status == 200, body[:400]
    return json.loads(body)


def _code(status: int, body: bytes) -> str:
    return str(json.loads(body).get("code"))


def _topic(app, cookie: str, code: str, *, label: str = "", **overrides) -> dict:
    """Define one Admin Categories notebook topic (ch. 12 printed p. 17).

    The four checkboxes of printed p. 50 are the ``attributes`` of the entry, so a
    caller that says nothing about them creates a topic that belongs to no view -
    the state an administrator reaches by unticking everything.
    """

    payload = {
        "dictionary_code": "notebook_topic",
        "entry_id": code,
        "label": label or code.title(),
        "sequence": 0,
        "is_active": True,
        "idempotency_key": f"notebook-topic-{code}",
    }
    payload.update(overrides)
    status, body = _request(
        app, "POST", f"{BASE}/dictionaries", body=payload, cookie=cookie
    )
    assert status == 200, body[:400]
    return json.loads(body)


def _subject(**overrides) -> dict:
    payload = {
        "entity_kind": "activity",
        "entity_id": "A-1000",
        "topic_code": "SAFETY",
        "body": "Crane inspection: http://intranet/inspection/2026",
    }
    payload.update(overrides)
    return payload


def test_notebook_note_round_trip_and_survives_a_reopen(tmp_path: Path) -> None:
    """p. 67 "Click Add" writes a row; reopening the project still shows it."""

    database = tmp_path / "preview.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        _topic(
            runtime.app,
            admin.session_id,
            "SAFETY",
            attributes={"activity": True, "wbs": True},
        )

        listed = _json(
            *_request(
                runtime.app,
                "GET",
                f"{NOTES}?entity_kind=activity&entity_id=A-1000",
                cookie=planner.session_id,
            )
        )
        assert listed["notes"] == [], listed
        assert listed["contract_version"] == "p6-administration-api.v1"

        created = _json(
            *_request(
                runtime.app,
                "POST",
                NOTES,
                body=_subject(),
                cookie=admin.session_id,
            )
        )
        note_id = created["note_id"]
        assert note_id.startswith("note-"), created
        assert created["revision"] == 1
        assert created["author"] == "preview-admin", created
        assert created["created_at"], created
        assert created["entity_kind"] == "activity" and created["entity_id"] == "A-1000"

        again = _json(
            *_request(
                runtime.app,
                "POST",
                NOTES,
                body=_subject(body="Second entry on the same activity."),
                cookie=admin.session_id,
            )
        )
        rows = _json(
            *_request(
                runtime.app,
                "GET",
                f"{NOTES}?entity_kind=activity&entity_id=A-1000",
                cookie=planner.session_id,
            )
        )["notes"]
        assert [row["note_id"] for row in rows] == [note_id, again["note_id"]], rows

        modified = _json(
            *_request(
                runtime.app,
                "PUT",
                f"{NOTES}/{note_id}",
                body={
                    "topic_code": "SAFETY",
                    "body": "Crane inspection: http://intranet/inspection/2027",
                    "expected_revision": 1,
                },
                cookie=admin.session_id,
            )
        )
        assert modified["revision"] == 2, modified
        assert modified["author"] == "preview-admin", "the writer of record is kept"
        assert modified["updated_by"] == "preview-admin" and modified["updated_at"]

        stale, stale_body = _request(
            runtime.app,
            "PUT",
            f"{NOTES}/{note_id}",
            body={"topic_code": "SAFETY", "body": "ignored", "expected_revision": 1},
            cookie=admin.session_id,
        )
        assert stale == 409, stale_body[:300]
        assert _code(stale, stale_body) == "NOTEBOOK_NOTE_REVISION_CONFLICT"

        audit = _json(
            *_request(runtime.app, "GET", f"{BASE}/history", cookie=admin.session_id)
        )
        notebook_rows = [
            (row["entity_kind"], row["action"])
            for row in audit["events"]
            if row["entity_kind"] == "notebook_note"
        ]
        assert sorted(action for _, action in notebook_rows) == [
            "created",
            "created",
            "updated",
        ], notebook_rows

        # The stored row, not a browser copy: a reopened project still answers with
        # both entries, the edited text and the bumped revision.
        reopened = open_preview_runtime(database, reset=False)
        try:
            visitor = reopened.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
            kept = _json(
                *_request(
                    reopened.app,
                    "GET",
                    f"{NOTES}?entity_kind=activity&entity_id=A-1000",
                    cookie=visitor.session_id,
                )
            )["notes"]
        finally:
            reopened.close()
        assert [row["note_id"] for row in kept] == [note_id, again["note_id"]], kept
        assert kept[0]["revision"] == 2 and kept[0]["body"].endswith("2027"), kept[0]
        assert kept[0]["author"] == "preview-admin", kept[0]
        assert kept[0]["created_at"], "a stored row stamps when it was written"

        # Delete is a stored write too: it is refused twice and leaves nothing.
        gone = _json(
            *_request(
                runtime.app,
                "DELETE",
                f"{NOTES}/{note_id}",
                body={"expected_revision": 2},
                cookie=admin.session_id,
            )
        )
        assert gone == {
            "contract_version": "p6-administration-api.v1",
            "deleted": True,
            "note_id": note_id,
        }, gone
        missing, missing_body = _request(
            runtime.app,
            "DELETE",
            f"{NOTES}/{note_id}",
            body={"expected_revision": 2},
            cookie=admin.session_id,
        )
        assert missing == 404, missing_body[:300]
        assert _code(missing, missing_body) == "NOTEBOOK_NOTE_NOT_FOUND"
    finally:
        runtime.close()


def test_the_view_checkbox_decides_which_subject_may_carry_a_note(tmp_path: Path) -> None:
    """ch. 12 printed p. 50: a topic is available only in the views ticked for it."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        cookie = admin.session_id
        _topic(runtime.app, cookie, "WBS_ONLY", attributes={"wbs": True})
        _topic(runtime.app, cookie, "UNTICKED")

        refused, refused_body = _request(
            runtime.app,
            "POST",
            NOTES,
            body=_subject(topic_code="WBS_ONLY", entity_id="A-1000"),
            cookie=cookie,
        )
        assert refused == 400, refused_body[:300]
        assert _code(refused, refused_body) == "NOTEBOOK_TOPIC_NOT_IN_VIEW"

        # The same topic does accept the view it was marked for.
        ok = _json(
            *_request(
                runtime.app,
                "POST",
                NOTES,
                body=_subject(
                    topic_code="WBS_ONLY", entity_kind="wbs", entity_id="W-1000"
                ),
                cookie=cookie,
            )
        )
        assert ok["entity_kind"] == "wbs", ok

        nowhere, nowhere_body = _request(
            runtime.app,
            "POST",
            NOTES,
            body=_subject(topic_code="UNTICKED"),
            cookie=cookie,
        )
        assert nowhere == 400, nowhere_body[:300]
        assert _code(nowhere, nowhere_body) == "NOTEBOOK_TOPIC_NOT_IN_VIEW"

        absent, absent_body = _request(
            runtime.app,
            "POST",
            NOTES,
            body=_subject(topic_code="NEVER_DEFINED"),
            cookie=cookie,
        )
        assert absent == 404, absent_body[:300]
        assert _code(absent, absent_body) == "NOTEBOOK_TOPIC_NOT_FOUND"

        # An untied subject kind is the route's own shape question, not the matrix's.
        bad, bad_body = _request(
            runtime.app,
            "POST",
            NOTES,
            body=_subject(entity_kind="resource"),
            cookie=cookie,
        )
        assert bad == 400, bad_body[:300]
        assert _code(bad, bad_body) == "INVALID_NOTEBOOK_ENTITY_KIND"

        # Order of the refusals is itself a fact the tab depends on: the matrix
        # question (which topic, marked for which view) is answered before the
        # shape question, so an unticked topic never reports a blank body.
        both, both_body = _request(
            runtime.app,
            "POST",
            NOTES,
            body=_subject(topic_code="UNTICKED", body="   "),
            cookie=cookie,
        )
        assert _code(both, both_body) == "NOTEBOOK_TOPIC_NOT_IN_VIEW", both_body[:300]

        # On a topic the view does accept, an empty note is the shape refusal.
        _topic(runtime.app, cookie, "FIELD_NOTES", attributes={"activity": True})
        empty, empty_body = _request(
            runtime.app,
            "POST",
            NOTES,
            body=_subject(topic_code="FIELD_NOTES", body="   "),
            cookie=cookie,
        )
        assert empty == 400, empty_body[:300]
        assert _code(empty, empty_body) == "INVALID_NOTEBOOK_BODY"

        # Switching the topic off is a third answer, after "never marked" and
        # "not marked for this view".
        _topic(runtime.app, cookie, "RETIRED", attributes={"activity": True})
        retired, retired_body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/dictionaries/notebook_topic/RETIRED",
            body={
                "label": "Retired",
                "is_active": False,
                "attributes": {"activity": True},
                "expected_revision": 1,
            },
            cookie=cookie,
        )
        assert retired == 200, retired_body[:300]
        off, off_body = _request(
            runtime.app,
            "POST",
            NOTES,
            body=_subject(topic_code="RETIRED"),
            cookie=cookie,
        )
        assert off == 400, off_body[:300]
        assert _code(off, off_body) == "NOTEBOOK_TOPIC_NOT_ACTIVE"
    finally:
        runtime.close()


def test_a_viewer_reads_the_notebook_and_a_planner_writes_it(tmp_path: Path) -> None:
    """ch. 14 printed pp. 165-166: notebook entries ride the record privileges."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"])
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"])
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"])
        _topic(
            runtime.app, admin.session_id, "SAFETY", attributes={"activity": True}
        )

        refused, refused_body = _request(
            runtime.app,
            "POST",
            NOTES,
            body=_subject(),
            cookie=viewer.session_id,
        )
        assert refused == 403, refused_body[:300]
        assert _code(refused, refused_body) == "ADMIN_PERMISSION_DENIED"

        written = _json(
            *_request(
                runtime.app,
                "POST",
                NOTES,
                body=_subject(body="Formwork sign-off pending on A-1000."),
                cookie=planner.session_id,
            )
        )
        assert written["author"] == "preview-planner", written

        seen = _json(
            *_request(
                runtime.app,
                "GET",
                f"{NOTES}?entity_kind=activity&entity_id=A-1000",
                cookie=viewer.session_id,
            )
        )["notes"]
        assert [row["body"] for row in seen] == ["Formwork sign-off pending on A-1000."]

        # A note belongs to its subject: reading another record's notebook is a
        # different question and answers empty rather than leaking.
        other = _json(
            *_request(
                runtime.app,
                "GET",
                f"{NOTES}?entity_kind=activity&entity_id=A-2000",
                cookie=viewer.session_id,
            )
        )["notes"]
        assert other == [], other
    finally:
        runtime.close()
