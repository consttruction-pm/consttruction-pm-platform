"""The Global Change specifications register inside the deployed composition.

Nothing here builds a router by hand. :func:`open_preview_runtime` assembles the same
application the Preview server runs -- real WSGI environ, session cookie, administration
matrix, project data -- and every claim below is read back over HTTP from it. The point
is the two things a unit test cannot show: that the register is actually *mounted* in
production, and that a saved specification expands into v1 requests that change a real
activity.

Help basis (G57535-02, committed inside the v26 corpus): Ch.11 "Create a global change
specification" (chunk 439), "Global change statements run in the order they are
presented" (chunk 442), and the two Administration-guide boxes that own this family --
"Run Global Change option" (chunk 491) and "Edit Global Change Definitions option …
available to all users" (chunk 482).

SCOPE: this file witnesses the Engineering module only. Enterprise-side roles are
announced in the audit, not implemented here, so no assertion below depends on them.
"""

from __future__ import annotations

import json
from io import BytesIO

import pytest

from construction_pm.http.global_change_definition_routes import GLOBAL_CHANGE_DEFINITION_NAMESPACE
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser

PROJECT = "preview-rps-01"
P6 = f"/api/projects/{PROJECT}/p6"
GCD = f"{P6}/{GLOBAL_CHANGE_DEFINITION_NAMESPACE}"
GC = f"{P6}/global-changes"
ADMIN = f"/api/projects/{PROJECT}/administration"
CONTRACT = "p6-global-change-definitions.v1"

OWNER = DemoUser(
    "preview-admin", "Owner", "مالک", "owner",
    frozenset({"global_admin", "project_admin"}),
)
PASSWORD = "Gcd-2026-Compose!"


# ------------------------------------------------------------- the harness


@pytest.fixture(scope="module")
def runtime(tmp_path_factory):
    runtime = open_preview_runtime(
        tmp_path_factory.mktemp("global-change-definition-composition") / "preview.sqlite3",
        reset=True,
    )
    try:
        yield runtime
    finally:
        runtime.connection.close()


@pytest.fixture()
def owner(runtime) -> str:
    return runtime.sessions.create(OWNER).session_id


def _request(runtime, method, path, *, body=None, cookie=None):
    """One real WSGI round trip against the deployed composition."""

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
        if "status" not in captured:
            captured["status"] = status

    body_bytes = b"".join(runtime.app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), body_bytes


def _json(raw: bytes) -> dict:
    return json.loads(raw)


def _register(runtime, cookie: str) -> dict[str, dict]:
    status, raw = _request(runtime, "GET", f"{P6}/activities", cookie=cookie)
    assert status == 200, raw[:400]
    activities = _json(raw)["activities"]
    assert activities, "the fixture project must have activities to change"
    return {item["activity"]["activity_id"]: item for item in activities}


def _revision(runtime, cookie: str) -> int:
    first = next(iter(_register(runtime, cookie).values()))
    return int(first["scope"]["project_revision"])


def _activity(runtime, cookie: str, activity_id: str) -> dict:
    status, raw = _request(runtime, "GET", f"{P6}/activities/{activity_id}", cookie=cookie)
    assert status == 200, raw[:400]
    return _json(raw)["activity"]


def _document(name: str, statements: list[dict], **override) -> dict:
    return {
        "contract_version": CONTRACT,
        "kind": "global_change_definition_document",
        "name": name,
        "subject": "activities",
        "available_to": "current-user",
        "statements": statements,
        **override,
    }


def _assign_statement(field: str, operator: str, value) -> dict:
    return {
        "filter": {
            "match": "all",
            "conditions": [{"field": "status", "operator": "equals", "value": "Not Started"}],
        },
        "action": {
            "kind": "assign",
            "assignments": [{"field": field, "operator": operator, "value": str(value)}],
        },
    }


def _create(runtime, cookie: str, name: str, statements: list[dict], **override):
    return _request(runtime, "POST", GCD, body=_document(name, statements, **override), cookie=cookie)


def _account(runtime, owner: str, login: str, *, roles=frozenset({"planner"})) -> tuple[str, str]:
    """Admin > Users > Add, then a session for that directory account.

    Project membership still has no Administration route, so the member row is written
    through the preview store; everything asserted from it travels over HTTP.
    """

    status, raw = _request(
        runtime, "POST", f"{ADMIN}/users",
        body={"login_name": login, "personal_name": login, "password": PASSWORD,
              "modules": ["engineering"]},
        cookie=owner,
    )
    assert status == 200, raw[:400]
    user_id = str(_json(raw)["user"]["user_id"])
    runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
    session = runtime.sessions.create(
        DemoUser(user_id, login, login, "planner", roles)
    ).session_id
    return user_id, session


def _profile(runtime, owner: str, *, name: str, privileges: list[str], scope: str) -> str:
    status, raw = _request(
        runtime, "POST", f"{ADMIN}/security-profiles",
        body={"scope": scope, "name": name, "privileges": privileges}, cookie=owner,
    )
    assert status == 200, raw[:400]
    return _json(raw)["profile"]["profile_id"]


def _attach(runtime, owner: str, user_id: str, *, profile_id: str | None, scope: str,
           project_id: str = PROJECT) -> None:
    body: dict = {"scope": scope}
    if scope == "project":
        body["project_id"] = project_id
    body.update({"profile_id": profile_id} if profile_id else {"remove": True})
    status, raw = _request(
        runtime, "PUT", f"{ADMIN}/users/{user_id}/profiles", body=body, cookie=owner
    )
    assert status == 200, raw[:400]


def _audit(runtime, cookie: str, action: str) -> list[dict]:
    status, raw = _request(runtime, "GET", f"/api/projects/{PROJECT}/audit", cookie=cookie)
    assert status == 200, raw[:400]
    return [event for event in _json(raw)["events"] if event["action"] == action]


# ---------------------------------------------------- the mount is real


def test_the_register_is_mounted_and_answers_over_http(runtime, owner) -> None:
    status, raw = _request(runtime, "GET", GCD, cookie=owner)
    assert status == 200, raw[:400]
    payload = _json(raw)
    assert payload["contract_version"] == CONTRACT
    assert payload["kind"] == "global_change_definition_list"
    assert isinstance(payload["definitions"], list)


def test_anonymous_calls_are_refused_before_the_register_is_read(runtime) -> None:
    status, raw = _request(runtime, "GET", GCD)
    assert status == 401, raw[:200]
    assert _json(raw)["code"] == "SESSION_REQUIRED"


def test_the_family_is_mounted_beside_the_engine_it_waits_for(runtime, owner) -> None:
    """``/p6/global-changes`` (the engine) and ``/p6/global-change-definitions`` (the
    register) are separate mounts; a request must not be answered twice."""

    status, raw = _request(runtime, "GET", GC, cookie=owner)
    assert status == 200, raw[:400]
    assert _json(raw)["contract_version"] == "p6-global-change-api.v1"
    status, raw = _request(runtime, "GET", f"{GCD}/gcd-does-not-exist", cookie=owner)
    assert status == 404, raw[:200]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_DEFINITION_NOT_FOUND"


def test_the_schema_is_additive_next_to_the_v1_engine(runtime) -> None:
    tables = {
        row[0]
        for row in runtime.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert "global_change_definition" in tables
    for engine_table in ("global_change_run", "global_change_run_entry", "global_change_preview"):
        assert engine_table in tables, f"the register must not disturb {engine_table}"


def test_the_catalogue_describes_the_engine_that_is_actually_mounted(runtime, owner) -> None:
    """The dialog builds its field list from this response, so the response has to be
    the engine's own surface -- including the honest gaps."""

    status, raw = _request(runtime, "GET", f"{GCD}/catalogue", cookie=owner)
    assert status == 200, raw[:400]
    catalogue = _json(raw)
    from construction_pm.global_change_api import FILTERABLE_FIELDS, SUPPORTED_SUBJECTS

    fields = {item["name"] for item in catalogue["fields"]}
    assert fields == set(FILTERABLE_FIELDS)
    status_field = next(item for item in catalogue["fields"] if item["name"] == "status")
    from construction_pm.global_change_api import FIELD_ENUMS

    assert set(status_field["enum_values"]) == set(FIELD_ENUMS["status"])
    assert "activities" in catalogue["subjects"]
    assert set(catalogue["subjects"]) == set(SUPPORTED_SUBJECTS)
    # The deviations the Help names and this contract does not deliver.
    assert catalogue["subjects_named_in_help"] != catalogue["subjects"]
    assert catalogue["not_supported"], "the gaps must be declared, not hidden"
    # A statement assembled from the catalogue's own enum values is accepted.
    status, raw = _create(runtime, owner, "Catalogue round trip",
                          [_assign_statement("status", "set", "In Progress")])
    assert status == 201, raw[:400]
    saved = _json(raw)
    assert saved["kind"] == "global_change_definition"
    _request(runtime, "DELETE", f"{GCD}/{saved['definition_id']}?revision={saved['revision']}", cookie=owner)


# ------------------------------------------- a specification, saved and read


def test_a_saved_specification_round_trips_through_the_store(runtime, owner) -> None:
    statements = [
        _assign_statement("duration_value", "add", 2),
        _assign_statement("percent_complete", "set", 50),
    ]
    status, raw = _create(runtime, owner, "Round trip spec", statements)
    assert status == 201, raw[:400]
    created = _json(raw)
    assert created["revision"] == 1
    assert created["available_to"] == "current-user"
    assert len(created["statements"]) == 2
    assert [statement["position"] for statement in created["statements"]] == [0, 1]

    status, raw = _request(runtime, "GET", GCD, cookie=owner)
    listed = [item for item in _json(raw)["definitions"]
              if item["definition_id"] == created["definition_id"]]
    assert status == 200 and len(listed) == 1
    assert listed[0]["statement_count"] == 2

    status, raw = _request(runtime, "GET", f"{GCD}/{created['definition_id']}", cookie=owner)
    opened = _json(raw)
    assert opened["name"] == "Round trip spec"
    assert {statement["digest"] for statement in opened["statements"]} == {
        statement["digest"] for statement in created["statements"]
    }

    # A second specification with the same name in the same tenant is refused.
    status, raw = _create(runtime, owner, "  ROUND TRIP  SPEC  ", statements)
    assert status == 409, raw[:400]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_DEFINITION_NAME_TAKEN"

    # Editing at the revision the window read bumps it by one; a stale tab is refused.
    edited = {**_document("Round trip spec", statements[:1]), "definition_id": created["definition_id"],
              "revision": 1}
    status, raw = _request(runtime, "PUT", f"{GCD}/{created['definition_id']}", body=edited, cookie=owner)
    assert status == 200, raw[:400]
    assert _json(raw)["revision"] == 2
    status, raw = _request(runtime, "PUT", f"{GCD}/{created['definition_id']}", body=edited, cookie=owner)
    assert status == 409, raw[:400]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT"

    # Deleting needs the revision the window is looking at.
    status, raw = _request(runtime, "DELETE", f"{GCD}/{created['definition_id']}", cookie=owner)
    assert status == 400
    assert _json(raw)["code"] == "GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED"
    status, raw = _request(
        runtime, "DELETE", f"{GCD}/{created['definition_id']}?revision=2", cookie=owner
    )
    assert status == 200, raw[:400]
    status, _ = _request(runtime, "GET", f"{GCD}/{created['definition_id']}", cookie=owner)
    assert status == 404


def test_a_private_specification_becomes_visible_only_when_it_is_published(runtime, owner) -> None:
    """Two different rules, and the test keeps them apart.

    Visibility is the register's own (chunk 14's Available To box); the profile matrix
    decides whether the account may write a specification at all. The member below is
    given "Run Global Change" so that the matrix lets them through and the row that
    refuses the overwrite can only be the ownership rule.
    """

    member_id, member = _account(runtime, owner, "gcd-member")
    run_profile = _profile(
        runtime, owner, name="gcd-member-run", privileges=["project.run_global_change"],
        scope="project",
    )
    _attach(runtime, owner, member_id, profile_id=run_profile, scope="project")

    # With that profile the member may keep their own specifications...
    status, raw = _create(runtime, member, "Member owns this",
                          [_assign_statement("duration_value", "add", 1)])
    assert status == 201, raw[:400]
    member_definition = _json(raw)["definition_id"]

    status, raw = _create(runtime, owner, "Private planner spec",
                          [_assign_statement("duration_value", "add", 1)])
    assert status == 201, raw[:400]
    definition_id = _json(raw)["definition_id"]

    status, raw = _request(runtime, "GET", GCD, cookie=member)
    assert status == 200, raw[:400]
    listed = [item["definition_id"] for item in _json(raw)["definitions"]]
    assert member_definition in listed, "a writer's own row is always listed"
    assert definition_id not in listed
    status, raw = _request(runtime, "GET", f"{GCD}/{definition_id}", cookie=member)
    assert status == 404, raw[:200]

    # Share it with the addressee: the row is the same, the audience is not.
    status, raw = _request(
        runtime, "POST", f"{GCD}/{definition_id}/availability",
        body={"contract_version": CONTRACT, "kind": "global_change_definition_availability",
              "available_to": "another-user", "shared_with": member_id, "revision": 1},
        cookie=owner,
    )
    assert status == 200, raw[:400]
    assert _json(raw)["available_to"] == "another-user"
    status, raw = _request(runtime, "GET", f"{GCD}/{definition_id}", cookie=member)
    assert status == 200, raw[:400]
    assert _json(raw)["can_edit"] is False, "the row itself says it is not theirs to change"

    # Seeing it is not the same as owning it: the addressee may not overwrite it.
    status, raw = _request(
        runtime, "PUT", f"{GCD}/{definition_id}",
        body={**_document("Hijacked spec", [_assign_statement("duration_value", "add", 1)]),
              "definition_id": definition_id, "revision": 2},
        cookie=member,
    )
    assert status == 403, raw[:400]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_DEFINITION_NOT_OWNED"
    status, raw = _request(runtime, "DELETE", f"{GCD}/{definition_id}?revision=2", cookie=member)
    assert status == 403, raw[:400]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_DEFINITION_NOT_OWNED"

    _request(runtime, "DELETE", f"{GCD}/{definition_id}?revision=2", cookie=owner)
    _request(runtime, "DELETE", f"{GCD}/{member_definition}?revision=1", cookie=member)
    _attach(runtime, owner, member_id, profile_id=None, scope="project")
    _request(runtime, "DELETE", f"{ADMIN}/security-profiles/{run_profile}", cookie=owner)


def test_a_copy_keeps_the_statements_and_starts_private_again(runtime, owner) -> None:
    status, raw = _create(runtime, owner, "Copy source",
                          [_assign_statement("duration_value", "add", 3)])
    definition_id = _json(raw)["definition_id"]
    status, raw = _request(
        runtime, "POST", f"{GCD}/{definition_id}/copy",
        body={"contract_version": CONTRACT, "kind": "global_change_definition_copy",
              "name": "Copy of source"}, cookie=owner,
    )
    assert status == 201, raw[:400]
    copy = _json(raw)
    assert copy["definition_id"] != definition_id
    assert copy["revision"] == 1
    assert copy["available_to"] == "current-user"
    assert [statement["digest"] for statement in copy["statements"]] == [
        statement["digest"] for statement in _json(
            _request(runtime, "GET", f"{GCD}/{definition_id}", cookie=owner)[1]
        )["statements"]
    ]
    _request(runtime, "DELETE", f"{GCD}/{copy['definition_id']}?revision=1", cookie=owner)
    _request(runtime, "DELETE", f"{GCD}/{definition_id}?revision=1", cookie=owner)


# -------------------------------------------- the profile matrix in production


def test_the_register_is_gated_by_the_assigned_profile_not_only_by_the_role(runtime, owner) -> None:
    """Chapter 8's precedence, over the deployed composition: an assigned profile
    outranks the coarse grant, and the profile that answers is the one the Help names."""

    member_id, member = _account(runtime, owner, "gcd-gated")
    document = _document("Gated write", [_assign_statement("duration_value", "add", 1)])

    denial_profile = _profile(runtime, owner, name="gcd-nothing", privileges=[], scope="project")
    _attach(runtime, owner, member_id, profile_id=denial_profile, scope="project")
    status, raw = _request(runtime, "POST", GCD, body=document, cookie=member)
    assert status == 403, raw[:400]
    payload = _json(raw)
    assert payload["code"] == "PRIVILEGE_DENIED", payload
    assert payload["details"]["privilege"] == "project.run_global_change"
    assert payload["details"]["reason"] == "profile-denied"
    assert _audit(runtime, owner, "privilege.denied"), "the refusal must reach the audit"

    run_profile = _profile(
        runtime, owner, name="gcd-run-only", privileges=["project.run_global_change"],
        scope="project",
    )
    _attach(runtime, owner, member_id, profile_id=run_profile, scope="project")
    status, raw = _request(runtime, "POST", GCD, body=document, cookie=member)
    assert status == 201, raw[:400]
    definition_id = _json(raw)["definition_id"]

    # "Run Global Change" makes the specification theirs to run, not everybody's to
    # see: publishing to all users is the other box's business (chunk 482).
    status, raw = _request(
        runtime, "POST", f"{GCD}/{definition_id}/availability",
        body={"contract_version": CONTRACT, "kind": "global_change_definition_availability",
              "available_to": "all-users", "revision": 1},
        cookie=member,
    )
    assert status == 403, raw[:400]
    payload = _json(raw)
    assert payload["code"] == "PRIVILEGE_DENIED"
    assert payload["details"]["privilege"] == "global.edit_global_change_definitions"
    assert _json(_request(runtime, "GET", f"{GCD}/{definition_id}", cookie=member)[1]
                 )["available_to"] == "current-user"

    _request(runtime, "DELETE", f"{GCD}/{definition_id}?revision=1", cookie=member)
    _attach(runtime, owner, member_id, profile_id=None, scope="project")
    _request(runtime, "DELETE", f"{ADMIN}/security-profiles/{denial_profile}", cookie=owner)
    _request(runtime, "DELETE", f"{ADMIN}/security-profiles/{run_profile}", cookie=owner)


# ------------------------------------- the witness: a specification really runs


def test_a_saved_specification_expands_into_requests_that_change_a_real_activity(
    runtime, owner
) -> None:
    """The requirement the owner set for this family: a page is not enough.

    A specification is saved, the run-plan is asked for, and the requests it names are
    posted exactly as written. The plan's second statement filters on the value the
    first statement produces, so it can only match *after* the first one applied --
    which is chunk 442's "statements run in the order they are presented" proved
    against stored data rather than asserted about it.
    """

    register = _register(runtime, owner)
    revision = _revision(runtime, owner)
    # One activity, so the before/after is unambiguous.
    target_id = sorted(
        key for key, item in register.items()
        if item["activity"]["status"] == "Not Started"
    )[0]
    before = _activity(runtime, owner, target_id)
    duration_before = int(float(before["duration_value"]))

    def on_target(extra, field, operator, value):
        return {
            "filter": {
                "match": "all",
                "conditions": [
                    {"field": "activity_id", "operator": "equals", "value": target_id},
                    *extra,
                ],
            },
            "action": {
                "kind": "assign",
                "assignments": [{"field": field, "operator": operator, "value": str(value)}],
            },
        }

    statements = [
        on_target([], "duration_value", "add", 2),
        on_target([{"field": "duration_value", "operator": "equals", "value": str(duration_before + 2)}],
                  "percent_complete", "set", 50),
    ]
    status, raw = _create(runtime, owner, "Live drive", statements)
    assert status == 201, raw[:400]
    definition = _json(raw)
    definition_id = definition["definition_id"]

    status, raw = _request(
        runtime, "POST", f"{GCD}/{definition_id}/run-plan",
        body={"contract_version": CONTRACT, "kind": "global_change_definition_run_plan",
              "revision": revision}, cookie=owner,
    )
    assert status == 200, raw[:400]
    plan = _json(raw)
    assert plan["kind"] == "global_change_definition_run_plan"
    assert plan["project_id"] == PROJECT and plan["project_scoped"] is True
    assert [item["position"] for item in plan["statements"]] == [0, 1]
    assert plan["caveats"], "the envelope must carry what the caller has to carry"
    assert any("order" in caveat or "revision" in caveat for caveat in plan["caveats"])

    # Statement 1: preview through the path the plan names, then apply through its path.
    first = plan["statements"][0]
    assert first["digest"] == definition["statements"][0]["digest"]
    assert first["preview"]["path"] == f"{P6}/global-changes/preview"
    status, raw = _request(runtime, "POST", first["preview"]["path"], body=first["preview"]["body"], cookie=owner)
    assert status == 200, raw[:600]
    preview = _json(raw)
    assert preview["kind"] == "global_change_preview"
    assert preview["project_revision"] == revision
    rows = preview["rows"]
    assert len(rows) == 1, f"the filter is one activity wide, got {len(rows)}"
    assert rows[0]["activity_id"] == target_id
    assert str(rows[0]["before"]["duration_value"]) == str(duration_before)
    assert str(rows[0]["after"]["duration_value"]) == str(duration_before + 2)

    # Statement 2 previews *before* statement 1 has run, and the engine says there is
    # nothing to preview: its filter asks for the duration statement 1 has not produced.
    # That refusal is the register's ordering claim (chunk 442) measured against stored
    # rows, and it is also why a drive is not idempotent -- re-running the same plan
    # hits this on the second pass.
    second = plan["statements"][1]
    status, raw = _request(runtime, "POST", second["preview"]["path"], body=second["preview"]["body"], cookie=owner)
    assert status == 404, raw[:600]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_NO_MATCHES"

    apply_body = dict(first["apply"]["body"])
    apply_body["preview_token"] = preview["preview_token"]
    status, raw = _request(runtime, "POST", first["apply"]["path"], body=apply_body, cookie=owner)
    assert status in (200, 201), raw[:600]
    run_one = _json(raw)
    assert run_one["kind"] == "global_change_run" and run_one["status"] == "applied"
    after = _activity(runtime, owner, target_id)
    assert int(float(after["duration_value"])) == duration_before + 2, (
        f"the saved statement must move the stored duration: {before['duration_value']} -> "
        f"{after['duration_value']}"
    )
    assert float(after.get("percent_complete") or 0) != 50, "statement 2 has not run yet"

    # The second statement of the same plan now matches, on the same revision: applying
    # a statement moves the activity's record revision, not the project revision, so a
    # drive does not have to re-plan between statements.
    status, raw = _request(runtime, "POST", second["preview"]["path"], body=second["preview"]["body"], cookie=owner)
    assert status == 200, raw[:600]
    preview_two = _json(raw)
    assert preview_two["project_revision"] == revision
    assert preview_two["matched_count"] == 1, "statement 2 matches only because statement 1 ran"
    # A preview row reports the fields its statement assigns, not the fields it filtered
    # on, so the ordering claim is measured as the matched_count moving from the 404 above
    # to the hit here -- the row itself cannot show statement 1's duration.
    assert set(preview_two["rows"][0]["before"]) == {"percent_complete"}
    assert preview_two["rows"][0]["after"]["percent_complete"] == "50"
    apply_two = dict(second["apply"]["body"])
    apply_two["preview_token"] = preview_two["preview_token"]
    status, raw = _request(runtime, "POST", second["apply"]["path"], body=apply_two, cookie=owner)
    assert status in (200, 201), raw[:600]
    run_two = _json(raw)
    final = _activity(runtime, owner, target_id)
    assert int(float(final["duration_value"])) == duration_before + 2
    assert float(final["percent_complete"]) == 50

    # And the guard the envelope carries is real: a plan issued against a revision the
    # project does not have is refused by the engine at the first preview, not applied.
    status, raw = _request(
        runtime, "POST", f"{GCD}/{definition_id}/run-plan",
        body={"contract_version": CONTRACT, "kind": "global_change_definition_run_plan",
              "revision": revision + 1}, cookie=owner,
    )
    assert status == 200, raw[:400]
    stale = _json(raw)["statements"][0]
    assert stale["digest"] == first["digest"], "the plan is reproducible; only the guard moved"
    status, raw = _request(runtime, "POST", stale["preview"]["path"], body=stale["preview"]["body"], cookie=owner)
    assert status == 409, raw[:600]
    assert _json(raw)["code"] == "GLOBAL_CHANGE_REVISION_CONFLICT"

    # Both applies are in the v1 run register: the runs a saved specification produced
    # are ordinary global change runs, not a second history of their own (chunk 621).
    status, raw = _request(runtime, "GET", GC, cookie=owner)
    assert status == 200, raw[:400]
    listed_runs = [run["run_id"] for run in _json(raw)["runs"]]
    assert run_one["run_id"] in listed_runs and run_two["run_id"] in listed_runs

    # History: report the drive, and the specification is associated with its runs.
    results = [
        {"position": 0, "status": "applied", "run_id": run_one["run_id"]},
        {"position": 1, "status": "applied", "run_id": run_two["run_id"]},
    ]
    status, raw = _request(
        runtime, "POST", f"{GCD}/{definition_id}/run-record",
        body={"contract_version": CONTRACT, "kind": "global_change_definition_run_record",
              "plan_id": plan["plan_id"], "statement_count": 2, "results": results},
        cookie=owner,
    )
    assert status == 201, raw[:400]
    receipt = _json(raw)
    assert receipt["kind"] == "global_change_definition_run_receipt"
    assert receipt["applied"] == 2 and receipt["failed"] == 0 and receipt["skipped"] == 0
    assert set(receipt["run_ids"]) == {run_one["run_id"], run_two["run_id"]}

    # The receipt writes no table: the association lives in the central audit, and the
    # register still holds exactly the one row it had.
    assert runtime.connection.execute(
        "SELECT COUNT(*) FROM global_change_definition WHERE definition_id = ?",
        (definition_id,),
    ).fetchone()[0] == 1
    recorded = _audit(runtime, owner, "global_change.definition.run_recorded")
    assert recorded, "the association between the specification and its runs must persist"
    serialised = json.dumps(recorded, ensure_ascii=False)
    assert definition_id in serialised and plan["plan_id"] in serialised
    assert run_one["run_id"] in serialised and run_two["run_id"] in serialised

    # The plan issues themselves are audited, with what they issued.
    plans = [row for row in _audit(runtime, owner, "global_change.definition.plan_issued")
             if definition_id in json.dumps(row, ensure_ascii=False)]
    assert len(plans) == 2, "both run-plan calls must be recorded"

    _request(runtime, "DELETE", f"{GCD}/{definition_id}?revision=1", cookie=owner)
