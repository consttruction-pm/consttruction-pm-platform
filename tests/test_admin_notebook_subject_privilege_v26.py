"""ADM-005d - a notebook refusal names the Help v26 profile option it costs, per subject kind.

Authority, quoted from the corpus archived in this repository
(``docs/reference/help/engineering-v26/pages.txt``, split on newlines only):

* ch. 14 "Security Profile Definitions", printed pp. 165-166 of 187 - the corpus lines this
  register cites as :26513-26517, :26523-26526, :26549-26550: "Add/Edit/Delete WBS Except
  Costs/Financials" covers "other WBS level data including notebook entries"; "Add/Edit/Delete EPS
  Except Costs/Financials" covers "edit EPS notebook"; "Add/Edit Activities Except Relationships"
  covers "create and modify all activity information in projects, except activity relationships";
* the same list's :26368-26370 "Edit Project Details Except Costs/Financials" enumerates the tabs it
  reaches - General, Dates, Defaults, Resources, Settings - and the notebook is not among them, which
  is why a project-subject note is attributed to the WBS sentence as a named inference rather than a
  Help enumeration.

CUBI's grant vocabulary has one write grant per project (``Permission.PROJECT_WRITE``), so the option
cannot become a second gate without inventing a permission Help says nothing about. What it can do -
and what this file measures - is name the option on the refusal, which is the same shape
``workspace-administration.ts`` already uses for its own privilege (:3877, "Your profile does not
include Add/Edit/Delete Security Profiles (p. 63)."). The attribution rides the error's own
``privilege`` field into ``error_dto``'s ``detail``, which the route forwards as the wire's
``details`` - the one field of the refusal envelope that already reaches ``client.ts:17,257``.

Every leg runs over ``open_preview_runtime`` through WSGI environments exactly as the browser sends
them, so what is pinned here is the route, the API DTO, the service gate and the store together.

Usage: py -X utf8 -m pytest tests/test_admin_notebook_subject_privilege_v26.py
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.administration_application import NOTEBOOK_SUBJECT_PRIVILEGES
from construction_pm.administration_persistence import NOTEBOOK_ENTITY_KINDS
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE
from construction_pm.security_privileges import PRIVILEGE_BY_KEY

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"
NOTES = f"{BASE}/notebook/notes"

# The four sentences, in the dotted spelling the catalogue keys them with (security_privileges.py:818,
# :836, :860). A refusal that names a key no profile dialog offers is advice nobody can follow.
WBS_OPTION = "project.add_edit_delete_wbs_except_costs"
EPS_OPTION = "project.add_edit_delete_eps_except_costs"
ACTIVITY_OPTION = "project.add_edit_activities_except_relationships"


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
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(chunks)


def _topic(app, cookie: str, code: str, **overrides) -> None:
    """Define one Admin Categories notebook topic, marked for the views the legs write on."""

    payload = {
        "dictionary_code": "notebook_topic",
        "entry_id": code,
        "label": code.title(),
        "sequence": 0,
        "is_active": True,
        "idempotency_key": f"privilege-topic-{code}",
        "attributes": {"eps": True, "project": True, "wbs": True, "activity": True},
    }
    payload.update(overrides)
    status, body = _request(app, "POST", f"{BASE}/dictionaries", body=payload, cookie=cookie)
    assert status == 200, body


def test_the_notebook_refusal_names_the_option_its_subject_costs(tmp_path: Path) -> None:
    """One gate, four sentences: the subject kind decides which option the refusal prints."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        _topic(runtime.app, admin, "SAFETY")

        for kind, option in (
            ("wbs", WBS_OPTION),
            ("eps", EPS_OPTION),
            ("activity", ACTIVITY_OPTION),
            # The named inference: Help enumerates the tabs of Project Details and the notebook is
            # not one of them, so a project-subject note follows the WBS sentence.
            ("project", WBS_OPTION),
        ):
            status, payload = _request(
                runtime.app,
                "POST",
                NOTES,
                body={
                    "entity_kind": kind,
                    "entity_id": f"{kind.upper()}-1000",
                    "topic_code": "SAFETY",
                    "body": "A note this profile may not file.",
                },
                cookie=viewer,
            )
            assert status == 403, (kind, payload)
            assert payload["code"] == "ADMIN_PERMISSION_DENIED", (kind, payload)
            assert payload["message_key"] == "error.authorization.denied", (kind, payload)
            assert payload["details"] == {"privilege": option}, (kind, payload)
        # Nothing was written by the refusals: the gate is an attribution, not a leak.
        listed = _request(
            runtime.app,
            "GET",
            f"{NOTES}?entity_kind=wbs&entity_id=WBS-1000",
            cookie=viewer,
        )
        assert listed[1]["notes"] == [], listed[1]
    finally:
        runtime.close()


def test_every_named_option_is_a_key_the_profile_dialog_offers(tmp_path: Path) -> None:
    """Two drift guards on the table itself: no subject without a sentence, no sentence unoffered."""

    assert set(NOTEBOOK_SUBJECT_PRIVILEGES) == set(NOTEBOOK_ENTITY_KINDS), (
        "the notebook gained a subject kind whose refusal would stay silent: "
        f"{sorted(set(NOTEBOOK_ENTITY_KINDS) ^ set(NOTEBOOK_SUBJECT_PRIVILEGES))}"
    )
    for kind, key in NOTEBOOK_SUBJECT_PRIVILEGES.items():
        definition = PRIVILEGE_BY_KEY.get(key)
        assert definition is not None, (kind, key, sorted(PRIVILEGE_BY_KEY))
        # The descriptions are the reason this table reads Help rather than inventing: two of the
        # three name the notebook in so many words, and the fourth is the tab enumeration.
        assert definition.label_en, (kind, key)
    assert PRIVILEGE_BY_KEY[WBS_OPTION].summary_en.lower().count("notebook") == 1
    assert "eps notebook" in PRIVILEGE_BY_KEY[EPS_OPTION].summary_en.lower()
    assert "notebook" not in PRIVILEGE_BY_KEY["project.edit_project_details_except_costs"].summary_en.lower()
    assert (
        NOTEBOOK_SUBJECT_PRIVILEGES["project"] == NOTEBOOK_SUBJECT_PRIVILEGES["wbs"]
    ), "the project-subject reading is an inference; if it changes, the register says so"


def test_the_row_decides_the_option_when_the_request_does_not_carry_it(tmp_path: Path) -> None:
    """Modify and delete name the subject of the stored note, which the request body does not send."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        planner = runtime.sessions.create(DEMO_USERS_BY_ROLE["planner"]).session_id
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        _topic(runtime.app, admin, "SAFETY")

        created = _request(
            runtime.app,
            "POST",
            NOTES,
            body={
                "entity_kind": "eps",
                "entity_id": "EPS-7",
                "topic_code": "SAFETY",
                "body": "Turnaround window confirmed with the client.",
            },
            cookie=planner,
        )
        assert created[0] == 200, created[1]
        note_id = created[1]["note_id"]
        assert "details" not in created[1], "a write that succeeds is not a refusal"

        refused, payload = _request(
            runtime.app,
            "PUT",
            f"{NOTES}/{note_id}",
            body={"topic_code": "SAFETY", "body": "Edited by a viewer.", "expected_revision": 1},
            cookie=viewer,
        )
        assert refused == 403, payload
        assert payload["details"] == {"privilege": EPS_OPTION}, payload

        removed, payload = _request(
            runtime.app,
            "DELETE",
            f"{NOTES}/{note_id}",
            body={"expected_revision": 1},
            cookie=viewer,
        )
        assert removed == 403, payload
        assert payload["details"] == {"privilege": EPS_OPTION}, payload

        kept = _request(
            runtime.app,
            "GET",
            f"{NOTES}?entity_kind=eps&entity_id=EPS-7",
            cookie=planner,
        )
        assert [row["body"] for row in kept[1]["notes"]] == [
            "Turnaround window confirmed with the client."
        ], kept[1]
    finally:
        runtime.close()


def test_a_missing_note_now_refuses_as_missing_before_the_privilege(tmp_path: Path) -> None:
    """The booked consequence of reading the row for its subject: 404 answers a viewer first.

    Reading ``entity_kind`` off the stored row means the existence check moves ahead of the grant
    check, so a caller who may not write learns the note is absent rather than that they are refused.
    That is not a secret this gate protected - a viewer may read the whole notebook without a write
    grant, so a note's existence is public to them either way - and it is what the row's own
    "not found" answer already says to an administrator.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        _topic(runtime.app, admin, "SAFETY")

        for method, body in (
            ("PUT", {"topic_code": "SAFETY", "body": "ghost", "expected_revision": 1}),
            ("DELETE", {"expected_revision": 1}),
        ):
            refused, payload = _request(
                runtime.app, method, f"{NOTES}/note-does-not-exist", body=body, cookie=viewer
            )
            assert refused == 404, (method, payload)
            assert payload["code"] == "NOTEBOOK_NOTE_NOT_FOUND", (method, payload)
            assert "details" not in payload, (method, payload)
            same, admin_payload = _request(
                runtime.app, method, f"{NOTES}/note-does-not-exist", body=body, cookie=admin
            )
            assert same == 404 and admin_payload["code"] == "NOTEBOOK_NOTE_NOT_FOUND", (
                method,
                admin_payload,
            )
    finally:
        runtime.close()


def test_only_the_notebook_gate_names_an_option(tmp_path: Path) -> None:
    """Surfaces Help is already this granular about keep their refusal byte-identical.

    The attribution exists where this line measured a gap between one coarse grant and four printed
    sentences. Every other administration refusal keeps the envelope it has always sent, so no dialog
    that renders ``code`` today changes what it paints.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        refused, payload = _request(
            runtime.app,
            "POST",
            f"{BASE}/dictionaries",
            body={
                "dictionary_code": "notebook_topic",
                "entry_id": "UNTICKED",
                "label": "Unticked",
                "sequence": 1,
                "is_active": True,
                "idempotency_key": "privilege-other-surface",
            },
            cookie=viewer,
        )
        assert refused == 403, payload
        assert payload["code"] == "ADMIN_PERMISSION_DENIED", payload
        assert "details" not in payload, payload
        assert "privilege" not in json.dumps(payload), payload
    finally:
        runtime.close()
