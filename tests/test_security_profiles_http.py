"""Runtime evidence for the Security Profiles surface over the preview WSGI app.

These tests drive the real HTTP routes that the Engineering Administration
window calls, against the same composition the deployed Preview runs
(:func:`open_preview_runtime`), so a green result means the surface works end to
end and not only in the domain layer.

Guide basis: Administration Guide G57530-01, Chapter 8 "Managing User Security
(P6 Professional Only)", PDF pages 58-78.
"""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import DEMO_USERS_BY_ROLE, DemoUser
from construction_pm.security_privileges import GLOBAL_SCOPE, PROJECT_SCOPE
from construction_pm.security_profiles import (
    SecurityProfileService,
    SecurityProfileStore,
    TargetUser,
)

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"

# The product owner account on the deployed Preview holds ``global_admin``; the
# preview composition has no such demo user, so the invariant tests reuse the
# administrator identity with the owner role attached. No password is involved:
# preview sessions are opaque server-held tokens.
OWNER = DemoUser(
    "preview-admin", "Owner", "مالک", "owner", frozenset({"global_admin", "project_admin"})
)


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
):
    raw = b"" if body is None else json.dumps(body).encode()
    # The WSGI app reads the query from QUERY_STRING, not from PATH_INFO.
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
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


def _json(status: int, body: bytes) -> dict:
    return json.loads(body)


def test_privilege_catalogue_is_served_for_both_scopes(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id

        status, body = _request(
            runtime.app, "GET", f"{BASE}/privileges?scope=global", cookie=owner
        )
        assert status == 200, body[:400]
        data = _json(status, body)
        # G57530-01 pp. 61-67 list 55 distinct global options.
        assert len(data["privileges"]) == 55
        assert "Users & Security" in data["groups"]
        assert [m["key"] for m in data["modules"]] == ["engineering", "enterprise"]
        # p. 75: the password rules the Users dialog enforces.
        assert data["password_policy"]["policy_on_min_length"] == 8
        assert data["can_edit_security_profiles"] is True

        status, body = _request(
            runtime.app, "GET", f"{BASE}/privileges?scope=project", cookie=owner
        )
        assert status == 200, body[:400]
        # pp. 68-72 list 44 distinct project options.
        assert len(_json(status, body)["privileges"]) == 44

        status, body = _request(
            runtime.app, "GET", f"{BASE}/privileges?scope=nonsense", cookie=owner
        )
        assert status == 400, body[:400]
        assert _json(status, body)["code"] == "INVALID_PRIVILEGE_SCOPE"
    finally:
        runtime.connection.close()


def test_seeded_profiles_and_owner_effective_view(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        status, body = _request(
            runtime.app, "GET", f"{BASE}/security-profiles?scope=global", cookie=owner
        )
        assert status == 200, body[:400]
        data = _json(status, body)
        by_name = {profile["name"]: profile for profile in data["profiles"]}
        # p. 61: the shipped Admin Superuser exists and is not editable.
        assert by_name["Admin Superuser"]["is_builtin"] is True
        assert by_name["Admin Superuser"]["editable"] is False
        assert by_name["Read Only"]["is_default"] is True
        # Invariant 1: the owner holds every privilege whatever is stored.
        assert len(data["effective_privileges"]) == 55
        assert data["can_edit_security_profiles"] is True

        status, body = _request(
            runtime.app, "GET", f"{BASE}/security/effective", cookie=owner
        )
        assert status == 200, body[:400]
        view = _json(status, body)
        assert view["protected"] is True
        assert view["module_access"] == {"engineering": True, "enterprise": True}
        assert len(view["effective_privileges"]["global"]) == 55
    finally:
        runtime.connection.close()


def test_admin_creates_a_profile_with_the_auto_select_closure(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        # p. 63: Add/Delete Secure Codes "also selects" Edit, Assign and View.
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/security-profiles",
            body={
                "scope": "global",
                "name": "Secure Codes",
                "privileges": ["global.add_delete_secure_codes"],
            },
            cookie=owner,
        )
        assert status == 200, body[:400]
        profile = _json(status, body)["profile"]
        assert profile["editable"] is True
        assert profile["privileges"] == [
            "global.add_delete_secure_codes",
            "global.assign_secure_codes",
            "global.edit_secure_codes",
            "global.view_secure_codes",
        ]
        assert profile["revision"] == 1
        assert profile["assigned_users"] == 0

        # The new row is listed, so the dialog shows what was saved.
        status, body = _request(
            runtime.app, "GET", f"{BASE}/security-profiles?scope=global", cookie=owner
        )
        names = [item["name"] for item in _json(status, body)["profiles"]]
        assert "Secure Codes" in names
    finally:
        runtime.connection.close()


def test_rename_bumps_revision_and_a_stale_write_is_refused(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        created = _json(
            *_request(
                runtime.app,
                "POST",
                f"{BASE}/security-profiles",
                body={"scope": "global", "name": "Temporary", "privileges": []},
                cookie=owner,
            )
        )["profile"]
        profile_id = created["profile_id"]

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/security-profiles/{profile_id}",
            body={"expected_revision": created["revision"], "name": "Renamed"},
            cookie=owner,
        )
        assert status == 200, body[:400]
        renamed = _json(status, body)["profile"]
        assert renamed["name"] == "Renamed"
        assert renamed["revision"] == created["revision"] + 1

        status, body = _request(
            runtime.app,
            "PUT",
            f"{BASE}/security-profiles/{profile_id}",
            body={"expected_revision": created["revision"], "name": "Stale"},
            cookie=owner,
        )
        assert status == 409, body[:400]
        assert _json(status, body)["code"] == "REVISION_CONFLICT"

        status, body = _request(
            runtime.app, "DELETE", f"{BASE}/security-profiles/{profile_id}", cookie=owner
        )
        assert status == 200, body[:400]
        assert _json(status, body)["deleted"] == profile_id
    finally:
        runtime.connection.close()


def test_guarded_deletions_and_invalid_selection(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        profiles = {
            profile["name"]: profile
            for profile in _json(
                *_request(
                    runtime.app,
                    "GET",
                    f"{BASE}/security-profiles?scope=global",
                    cookie=owner,
                )
            )["profiles"]
        }

        # p. 61: the Admin Superuser profile cannot be edited or deleted.
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/security-profiles/{profiles['Admin Superuser']['profile_id']}",
            cookie=owner,
        )
        assert status == 409, body[:400]
        assert _json(status, body)["code"] == "PROFILE_IS_BUILTIN"

        # The default profile is what new users fall back to; it stays.
        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/security-profiles/{profiles['Read Only']['profile_id']}",
            cookie=owner,
        )
        assert status == 409, body[:400]
        assert _json(status, body)["code"] == "PROFILE_IS_DEFAULT"

        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/security-profiles",
            body={"scope": "global", "name": "Ghost", "privileges": ["global.not_a_privilege"]},
            cookie=owner,
        )
        assert status == 400, body[:400]
        assert _json(status, body)["code"] == "PRIVILEGE_NOT_IN_CATALOGUE"

        # p. 69: Add/Edit/Delete Template Documents cannot be selected before
        # Add/Edit/Delete Documents is also selected.
        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/security-profiles",
            body={
                "scope": "project",
                "name": "Templates Only",
                "privileges": ["project.add_edit_delete_template_documents"],
            },
            cookie=owner,
        )
        assert status == 400, body[:400]
        refused = _json(status, body)
        assert refused["code"] == "PRIVILEGE_PREREQUISITE_MISSING"
        # The message names the option and what had to be selected first (p. 69).
        assert refused["details"]["privileges"] == [
            {
                "privilege": "project.add_edit_delete_template_documents",
                "requires": ["project.add_edit_delete_documents"],
            }
        ]

        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/security-profiles",
            body={"scope": "global", "name": "", "privileges": []},
            cookie=owner,
        )
        assert status == 400, body[:400]
        assert _json(status, body)["code"] == "PROFILE_NAME_INVALID"
    finally:
        runtime.connection.close()


def test_viewer_reads_the_matrix_but_cannot_write_it(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        status, body = _request(
            runtime.app, "GET", f"{BASE}/security-profiles?scope=global", cookie=viewer
        )
        assert status == 200, body[:400]
        data = _json(status, body)
        assert data["can_edit_security_profiles"] is False

        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/security-profiles",
            body={"scope": "global", "name": "Not Allowed", "privileges": []},
            cookie=viewer,
        )
        assert status == 403, body[:400]
        assert _json(status, body)["code"] == "ADMIN_PERMISSION_DENIED"

        status, body = _request(
            runtime.app,
            "DELETE",
            f"{BASE}/security-profiles/sp-global-read-only",
            cookie=viewer,
        )
        assert status == 403, body[:400]
    finally:
        runtime.connection.close()


def test_assigned_profile_replaces_the_legacy_role_bridge(tmp_path: Path) -> None:
    """A saved assignment really is applied, in both directions.

    A project administrator that predates the profile model keeps the write path
    through its coarse role. Assigning it the Read Only profile must take that
    away, which is the difference between a stored matrix and an applied one.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        status, body = _request(
            runtime.app, "GET", f"{BASE}/security-profiles?scope=global", cookie=admin
        )
        assert status == 200, body[:400]
        before = _json(status, body)
        assert before["can_edit_security_profiles"] is True
        assert before["effective_privileges"] == []

        service = SecurityProfileService(
            SecurityProfileStore(runtime.connection, dialect="sqlite")
        )
        target = TargetUser(
            "preview-admin", before["profiles"][0]["tenant_id"], frozenset({"project_admin"})
        )
        service.assign_global_profile(admin_actor(target), target, "sp-global-read-only")
        service.assign_global_profile(
            admin_actor(target),
            target,
            service.create_profile(
                admin_actor(target),
                scope=GLOBAL_SCOPE,
                name="Codes",
                privileges=["global.view_secure_codes"],
            )["profile"]["profile_id"],
        )
        service.store.commit()

        status, body = _request(
            runtime.app, "GET", f"{BASE}/security-profiles?scope=global", cookie=admin
        )
        after = _json(status, body)
        assert after["can_edit_security_profiles"] is False
        assert after["effective_privileges"] == ["global.view_secure_codes"]
        assert after["assigned_profile_ids"]

        status, body = _request(
            runtime.app,
            "POST",
            f"{BASE}/security-profiles",
            body={"scope": GLOBAL_SCOPE, "name": "Too Late", "privileges": []},
            cookie=admin,
        )
        assert status == 403, body[:400]
        assert _json(status, body)["code"] == "ADMIN_PERMISSION_DENIED"

        # The project half of the model is scoped: without a project profile the
        # account holds nothing there (p. 68).
        status, body = _request(
            runtime.app, "GET", f"{BASE}/security-profiles?scope=project", cookie=admin
        )
        assert status == 200, body[:400]
        assert _json(status, body)["effective_privileges"] == []
        assert [p["name"] for p in _json(status, body)["profiles"]][:1] == [
            "Project Superuser"
        ]
    finally:
        runtime.connection.close()


def test_the_profiles_view_serves_the_group_ordering_the_dialog_renders(
    tmp_path: Path,
) -> None:
    """Contract witness for the missing ``groups`` key (browser pass, 2026-12-08).

    The Security Profiles page buckets its privilege list by functionality and draws
    the sections in ``view.groups`` order (workspace-administration.ts:5049-5065), so
    :func:`parseSecurityProfilesView` refuses a payload that has no ``groups`` array
    (:2622) and the whole dialog degraded to "unavailable" over a 200 response. The
    ordering is catalogue data (G57530-01 pp. 67 and 73: the guide groups each privilege
    by functionality and lists them in dialog order, so the server owns it and the
    profile list must agree with the endpoint that already serves it.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        owner = runtime.sessions.create(OWNER).session_id
        for scope in (GLOBAL_SCOPE, PROJECT_SCOPE):
            status, body = _request(
                runtime.app, "GET", f"{BASE}/privileges?scope={scope}", cookie=owner
            )
            assert status == 200, body[:400]
            catalogue = _json(status, body)

            status, body = _request(
                runtime.app, "GET", f"{BASE}/security-profiles?scope={scope}", cookie=owner
            )
            assert status == 200, body[:400]
            data = _json(status, body)

            # Every key parseSecurityProfilesView reads: a rename trips here first.
            assert {
                "contract_version",
                "scope",
                "profiles",
                "privileges",
                "groups",
                "can_edit_security_profiles",
                "can_edit_users",
                "assigned_profile_ids",
                "effective_privileges",
            } <= set(data), sorted(data)

            # One source for the ordering: the list view and the catalogue endpoint
            # cannot disagree, or the dialog sections move between the two panes.
            assert data["groups"] == catalogue["groups"]
            assert all(isinstance(group, str) and group for group in data["groups"])
            # The buckets are exhaustive: no privilege is left outside a listed group.
            assert {privilege["group"] for privilege in data["privileges"]} == set(
                data["groups"]
            )
    finally:
        runtime.connection.close()


def admin_actor(target: TargetUser):
    """An actor that may assign profiles: the preview composition is owner-driven."""

    from construction_pm.security_profiles import Actor

    return Actor(target.user_id, target.tenant_id, frozenset({"global_admin"}))
