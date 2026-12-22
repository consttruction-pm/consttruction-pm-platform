"""Row 91: the Delete Projects box decides the delete, and this refusal is journalled.

Unit SC-41 wired ``DELETE /api/projects/<id>`` onto the privilege box that G57530-01
Chapter 8 defines (p. 68, "Delete Projects … Delete, cut and paste projects within the
EPS node", committed inside G57535-02 Chapter 12 p. 488). ``privilege_gates`` has mapped
that route to that box ever since, and ``tests/test_privilege_gates_v26.py`` pins the
mapping table - but no instrument had ever sent the verb *through* the matrix, because the
preview login offers demo personas only and a persona is not a directory account: a
granted profile therefore never exists for a served session (``docs/deploy/
PRODUCTION_VERCEL.md`` books that as row 90's limit, with the reasons row 91 measured).

So this file witnesses the enforcement where the composition can be driven: the same
``open_preview_runtime`` the deployed Preview boots, over HTTP, with the account created
through Admin > Users > Add (p. 76) and the profile assigned through Admin > Security
Profiles (pp. 61-73) - the two dialogs that own this command. Every refusal here answers
from the matrix rather than from the coarse role, and every one of them writes the audit
event that the shared-reference refusal of row 90 leaves unwritten. A fifth test walks the
opposite state - an account with no profile at all, which is what every preview persona is -
and records that the matrix never speaks there, so the browser's inability to show the
refusal is a missing profile row rather than a missing enforcement.

Guide basis: Administration Guide G57530-01, Chapter 8, PDF pp. 58-78, committed to this
repository inside P6 Professional Help G57535-02, Chapter 12, PDF pp. 481-495.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import PREVIEW_TENANT_ID, DemoUser

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
BOX = "project.delete_projects"

OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)

PASSWORD = "Row-91-Test!"  # a throwaway test password, never a real credential


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
) -> tuple[int, bytes]:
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


def _owner(runtime) -> str:
    return runtime.sessions.create(OWNER).session_id


def _account(runtime, owner: str, login_name: str) -> str:
    """POST Admin > Users > Add (p. 76). Returns the directory ``user_id``.

    The Add dialog stores the new account on the seeded Read Only profile, which holds no
    box at all; that is the state the guide describes, not a shortcut this test invents.
    """

    status, body = _request(
        runtime.app,
        "POST",
        f"{ADMIN}/users",
        body={
            "login_name": login_name,
            "personal_name": f"Row 91 {login_name}",
            "password": PASSWORD,
            "modules": ["engineering"],
        },
        cookie=owner,
    )
    assert status == 200, body[:400]
    created = _json(body)["user"]
    assert created["global_profile_id"] == "sp-global-read-only", created
    return str(created["user_id"])


def _admin_session(runtime, user_id: str, project_id: str) -> str:
    """Sign the account in holding the coarse ``project_admin`` role.

    Membership has no Administration route in CUBI yet, so that one row is written
    through the preview store; every assertion after it travels over HTTP. The role token
    is deliberately granted: the whole point of the box is that a project administrator
    without it is still refused.
    """

    runtime.store.add_members(PREVIEW_TENANT_ID, project_id, [user_id])
    return runtime.sessions.create(
        DemoUser(
            user_id,
            "Row 91 Account",
            "حساب ردیف ۹۱",
            "planner",
            frozenset({"project_admin"}),
        )
    ).session_id


def _profile(runtime, owner: str, *, name: str, privileges: list[str]) -> str:
    status, body = _request(
        runtime.app,
        "POST",
        f"{ADMIN}/security-profiles",
        body={"scope": "project", "name": name, "privileges": privileges},
        cookie=owner,
    )
    assert status == 200, body[:400]
    return str(_json(body)["profile"]["profile_id"])


def _grant(
    runtime, owner: str, user_id: str, *, profile_id: str, project_id: str
) -> None:
    status, body = _request(
        runtime.app,
        "PUT",
        f"{ADMIN}/users/{user_id}/profiles",
        body={"scope": "project", "profile_id": profile_id, "project_id": project_id},
        cookie=owner,
    )
    assert status == 200, body[:400]


def _target(runtime, owner: str, project_id: str) -> None:
    status, body = _request(
        runtime.app,
        "POST",
        "/api/projects",
        body={"project_id": project_id, "name": project_id},
        cookie=owner,
    )
    assert status == 201, body[:400]


def _audit(runtime, owner: str, project_id: str) -> list[dict]:
    status, body = _request(
        runtime.app, "GET", f"/api/projects/{project_id}/audit?limit=50", cookie=owner
    )
    assert status == 200, body[:400]
    payload = _json(body)
    assert payload["contract_version"] == "cubi-central-audit.v1", payload
    return list(payload["events"])


def test_the_delete_projects_box_decides_the_delete(tmp_path: Path) -> None:
    """Chapter 8's box, not the coarse role, answers the administrator's DELETE.

    p. 68 lists *Delete Projects* as one box of the project privilege matrix. Row 89 put
    ``DELETE /api/projects/<id>`` on that box; this is the request meeting it. The account
    holds ``project_admin``, which is the token ``application/project_lifecycle.py`` asks
    the policy for - so the only thing standing between it and a deleted project is the
    box the guide says decides.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        user_id = _account(runtime, owner, "row91.nodelete")
        _target(runtime, owner, "ROW91-T1")
        client = _admin_session(runtime, user_id, "ROW91-T1")

        status, body = _request(runtime.app, "DELETE", "/api/projects/ROW91-T1", cookie=client)
        assert status == 403, body[:400]
        payload = _json(body)
        assert payload["code"] == "PRIVILEGE_DENIED", payload
        assert payload["message_key"] == "error.privilege.denied", payload
        assert payload["retryable"] is False, payload
        details = payload["details"]
        assert details["privilege"] == BOX, details
        assert details["privilege_label"] == "Delete Projects", details
        assert details["scope"] == "project", details
        assert details["route"] == "DELETE /api/projects/<id>", details
        assert details["reason"] == "profile-denied", details
        assert details["help_document"] == "G57530-01", details
        assert details["help_page"] == 68, details
        assert details["v26_help_document"] == "G57535-02", details
        assert details["v26_page"] == 488, details

        # And the refused row is still there, readable, untouched.
        status, body = _request(runtime.app, "GET", "/api/projects/ROW91-T1", cookie=owner)
        assert status == 200, body[:200]
        status, body = _request(runtime.app, "GET", "/api/projects", cookie=owner)
        assert "ROW91-T1" in [p["project_id"] for p in _json(body)["projects"]], body[:300]
    finally:
        runtime.close()


def test_the_matrix_refusal_writes_the_audit_event_the_read_only_refusal_does_not(
    tmp_path: Path,
) -> None:
    """A refusal by the box is journalled; row 90 measured that a refusal by the registry is not.

    ``http/project_lifecycle_routes.py`` calls ``_record_audit`` on the way out of the
    privilege gate and nothing on the way out of ``PROJECT_SHARED_REFERENCE_READ_ONLY``.
    Row 90 booked the second half as a recorded gap from a served page (``events: []``).
    This pins the first half so the pair stays a measured asymmetry rather than an
    assumption that all refusals are silent - and so the audit line inherits two
    witnesses instead of one.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        user_id = _account(runtime, owner, "row91.audit")
        _target(runtime, owner, "ROW91-T2")
        client = _admin_session(runtime, user_id, "ROW91-T2")
        before = _audit(runtime, owner, "ROW91-T2")
        assert [e["action"] for e in before] == ["project.create"], before

        for _ in range(2):
            status, _ = _request(
                runtime.app, "DELETE", "/api/projects/ROW91-T2", cookie=client
            )
            assert status == 403, status

        events = _audit(runtime, owner, "ROW91-T2")
        denials = [e for e in events if e["action"] == "privilege.denied"]
        assert len(denials) == 2, [e["action"] for e in events]
        newest = events[0]
        assert newest["action"] == "privilege.denied", newest
        assert newest["entity_kind"] == "security", newest
        assert newest["entity_id"] == BOX, newest
        assert newest["actor_user_id"] == user_id, newest
        assert newest["project_id"] == "ROW91-T2", newest
        assert newest["detail"] == {
            "help_document": "G57530-01",
            "help_page": 68,
            "privilege": BOX,
            "privilege_label": "Delete Projects",
            "reason": "profile-denied",
            "route": "DELETE /api/projects/<id>",
            "scope": "project",
            "v26_help_document": "G57535-02",
            "v26_page": 488,
        }, newest["detail"]
        # Newest first, and the create row is still beneath them.
        assert [e["action"] for e in events] == [
            "privilege.denied",
            "privilege.denied",
            "project.create",
        ], [e["action"] for e in events]
    finally:
        runtime.close()


def test_a_persona_with_no_profile_never_reaches_the_matrix(tmp_path: Path) -> None:
    """The fourth leg: no profile means no matrix, which is why row 91 needs a directory account.

    ``privilege_gates.evaluate_gate`` orders the answer as owner → profile-granted → the coarse
    role, and the coarse answer is only taken when *no* profile is assigned
    (``privilege_gates.py:922-927``, reason ``legacy-role-bridge``). The preview's personas are
    exactly that state, so the same verb that test 1 refuses for an account answers ``200`` here.
    Booking this is what turns row 90's "the box is unreachable in a browser" from a guess into the
    composition's measured behaviour: the refusal the browser cannot show is not a missing
    enforcement, it is a missing profile row.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        _target(runtime, owner, "ROW91-T5")
        persona = runtime.sessions.create(
            DemoUser(
                "preview-admin",
                "Project administrator",
                "مدیر پروژه",
                "admin",
                frozenset({"project_admin"}),
            )
        ).session_id
        runtime.store.add_members(PREVIEW_TENANT_ID, "ROW91-T5", ["preview-admin"])

        # What the served dialog reports about this session, over the same route scenario 07 walks.
        status, body = _request(
            runtime.app, "GET", f"{ADMIN}/security-profiles?scope=project", cookie=persona
        )
        assert status == 200, body[:300]
        view = _json(body)
        assert view["assigned_profile_ids"] == [], view["assigned_profile_ids"]
        assert BOX not in view["effective_privileges"], view["effective_privileges"]

        status, body = _request(
            runtime.app, "GET", "/api/projects/ROW91-T5/audit?limit=50", cookie=owner
        )
        assert [e["action"] for e in _json(body)["events"]] == ["project.create"], body[:300]

        status, body = _request(runtime.app, "DELETE", "/api/projects/ROW91-T5", cookie=persona)
        assert status == 200, body[:400]
        payload = _json(body)
        assert payload["deleted"] is True, payload
        assert payload["result"]["project_id"] == "ROW91-T5", payload

        # And the row is gone rather than merely unlisted, so the 200 was the real command.
        status, _ = _request(runtime.app, "GET", "/api/projects/ROW91-T5", cookie=owner)
        assert status == 403, status
    finally:
        runtime.close()


def test_granting_the_box_gives_the_same_command_back_to_the_same_account(
    tmp_path: Path,
) -> None:
    """The control half: one assignment changes, and the identical verb now deletes.

    Same runtime, same session, same project row; the only difference is a project profile
    that carries the box. Without this leg a green refusal would prove nothing but that the
    verb is broken.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        user_id = _account(runtime, owner, "row91.grant")
        _target(runtime, owner, "ROW91-T3")
        client = _admin_session(runtime, user_id, "ROW91-T3")
        refused = _request(runtime.app, "DELETE", "/api/projects/ROW91-T3", cookie=client)
        assert refused[0] == 403, refused[1][:200]

        granted = _profile(
            runtime, owner, name="Row 91 Deleter", privileges=["project.summarize_projects", BOX]
        )
        _grant(runtime, owner, user_id, profile_id=granted, project_id="ROW91-T3")

        status, body = _request(runtime.app, "DELETE", "/api/projects/ROW91-T3", cookie=client)
        assert status == 200, body[:400]
        payload = _json(body)
        assert payload["deleted"] is True, payload
        assert payload["result"]["project_id"] == "ROW91-T3", payload
        assert payload["result"]["removed"], payload
        # The refusal did not damage the trail either: it is read back inside the cascade.
        assert payload["result"]["removed"].get("cubi_audit_event", 0) >= 1, payload

        status, body = _request(runtime.app, "GET", "/api/projects/ROW91-T3", cookie=owner)
        assert status == 403, body[:200]
        status, body = _request(runtime.app, "GET", "/api/projects", cookie=owner)
        assert "ROW91-T3" not in [p["project_id"] for p in _json(body)["projects"]], body[:300]
    finally:
        runtime.close()


def test_the_matrix_never_answers_for_a_project_the_account_cannot_reach(
    tmp_path: Path,
) -> None:
    """Order of the walls, one level above row 90's scenario 05.

    Row 90 fixed the order inside the service (role policy before the read-only gate). This
    fixes the order at the route: the matrix only speaks about a project the caller can
    open, so an out-of-scope row answers ``PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED`` and leaves
    no ``privilege.denied`` event anywhere - the refusal is a scope failure, and the audit
    trail says so by staying empty.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = _owner(runtime)
        user_id = _account(runtime, owner, "row91.scope")
        _target(runtime, owner, "ROW91-T4")
        box_less = _profile(
            runtime, owner, name="Row 91 Boxless", privileges=["project.summarize_projects"]
        )
        _grant(runtime, owner, user_id, profile_id=box_less, project_id="ROW91-T4")

        # The account is a member of ROW91-T4 only; the seeded project is out of scope.
        client = _admin_session(runtime, user_id, "ROW91-T4")
        status, body = _request(runtime.app, "DELETE", f"/api/projects/{PROJECT}", cookie=client)
        assert status == 403, body[:300]
        payload = _json(body)
        assert payload["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", payload
        assert "details" not in payload or not payload.get("details"), payload

        status, body = _request(
            runtime.app, "GET", f"/api/projects/{PROJECT}/audit?limit=50", cookie=owner
        )
        assert status == 200, body[:200]
        events = _json(body)["events"]
        assert [e["action"] for e in events if e["action"] == "privilege.denied"] == [], events
    finally:
        runtime.close()
