"""The preview ships its demo identities as Admin > Users rows, and nothing more.

``construction_pm.preview.identity_accounts`` is the seed that closes the gap the Users tab was
booked for: on a preview database the window answered ``200`` with ``users: []``, both Count totals
were zero, and the signed-in account had no row at all (measured in ``probe2-users.json``), while the
very same personas were already project members and already the ``current_user_id`` the window
reported. This file holds the seed to what it claims, over the composition the deployed Preview runs
(:func:`open_preview_runtime`) and the routes the window calls:

* data correctness - every listed field is the persona's own (G57530-01 p. 59: the Add dialog is
  fed a login name, a personal name, an account type, and the Module Access checkboxes on p. 60),
  so a reviewer sees the entitlements of the identity they actually sign in as;
* security - an empty ``password_hash`` is not a blank password: ``verify_password`` needs the
  self-describing ``scrypt$N$r$p$salt$digest`` encoding, so no seeded row authenticates anybody,
  while an account the window really created does;
* permission - the seed adds rows, not privileges: a viewer still reads the same directory with
  ``can_edit_users: false`` and is refused on every write (p. 63);
* Tenant isolation - the projection is scoped to the tenant it was called for, so seeding one
  directory cannot widen or leak into another;
* non-destruction - a second open is a no-op, an administrator's edit survives, and an
  administrator's Delete is respected, because the marker (not the rows) records what was projected.

Guide basis: Administration Guide G57530-01, Chapter 8, pp. 58-78 - p. 58 ("By default, new users
do not have access to resources"), p. 60 (Module Access), p. 74 (Count), pp. 73-76 (Add/Edit/Delete).
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from construction_pm.identity_session import verify_password
from construction_pm.preview.identity_accounts import (
    ENGINEERING_MODULE,
    ENTERPRISE_MODULE,
    SEED_MARKER_KEY,
    demo_accounts,
    ensure_identity_accounts,
    marker_key,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS,
    DEMO_USERS_BY_ROLE,
    DEMO_USER_IDS,
    PREVIEW_TENANT_ID,
    DemoUser,
)
from construction_pm.resource_security import (
    MODE_ALL,
    MODE_NONE,
    ResourceSecurityStore,
    resolve_resource_access,
)
from construction_pm.security_privileges import MODULE_KEYS
from construction_pm.security_profiles import SecurityProfileStore
from construction_pm.user_directory import ACCOUNT_EMAIL_DOMAIN, UserDirectoryStore

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"
USERS = f"{BASE}/users"

# What the projection is expected to produce, derived the same way the seed derives it. Hard-coding
# "6 accounts / 5 Engineering" here would make the test a second copy of the answer; deriving it from
# ``DEMO_USERS`` keeps the single source, and the assertions below still pin the shape (see the
# explicit ``== 5`` / ``== 1`` checks, which are the measured numbers this file was written against).
SEED_ROWS = demo_accounts(DEMO_USERS)
SEED_BY_LOGIN = {row.login_name: row for row in SEED_ROWS}
SEED_MODULE_TOTALS = {
    module_key: sum(1 for row in SEED_ROWS if module_key in row.modules)
    for module_key in MODULE_KEYS
}


def _request(app, method: str, path: str, *, body: dict | None = None, cookie: str = ""):
    raw = b"" if body is None else json.dumps(body).encode()
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
        "SERVER_NAME": "127.0.0.1",
        "SERVER_PORT": "0",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "HTTP_HOST": "127.0.0.1",
        "HTTP_COOKIE": f"cp_session={cookie}",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.url_scheme": "http",
        "wsgi.input": io.BytesIO(raw),
        "wsgi.errors": sys.stderr,
    }
    captured: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(chunks) if chunks else {}


def _session(runtime, persona: DemoUser) -> str:
    return runtime.sessions.create(persona).session_id


def _view(runtime, persona: DemoUser = DEMO_USERS_BY_ROLE["admin"]) -> dict:
    status, body = _request(runtime.app, "GET", USERS, cookie=_session(runtime, persona))
    assert status == 200, body
    return body


def _marker_ids(runtime, tenant_id: str = PREVIEW_TENANT_ID) -> set[str]:
    row = runtime.connection.execute(
        "SELECT value FROM preview_meta WHERE key = ?", (marker_key(tenant_id),)
    ).fetchone()
    if row is None:
        return set()
    return {token for token in str(row[0] or "").split(",") if token}


def _count(runtime, table: str, tenant_id: str = PREVIEW_TENANT_ID) -> int:
    row = runtime.connection.execute(
        f"SELECT COUNT(*) FROM {table} WHERE tenant_id = ?", (tenant_id,)
    ).fetchone()
    return int(row[0] or 0)


# --------------------------------------------------------------------------- #
# The derivation, before any database is touched
# --------------------------------------------------------------------------- #


def test_every_seeded_field_is_derived_from_the_persona() -> None:
    """The projection states no fact about an identity that ``storage.DEMO_USERS`` does not state."""

    assert [row.user_id for row in SEED_ROWS] == list(DEMO_USER_IDS), "the seed reorders the personas"
    for persona, row in zip(DEMO_USERS, SEED_ROWS):
        assert row.login_name == persona.user_id
        assert row.personal_name == persona.label_en
        assert row.email == f"{persona.user_id}@{ACCOUNT_EMAIL_DOMAIN}"
        assert row.account_type == persona.account_type
        assert row.roles == tuple(sorted(persona.roles)), row
        if persona.account_type == DEMO_USERS_BY_ROLE["free"].account_type:
            assert row.modules == (), f"{row.user_id} is the Free User and holds no module"
        elif "enterprise_admin" in persona.roles:
            assert row.modules == (ENGINEERING_MODULE, ENTERPRISE_MODULE), row
        else:
            assert row.modules == (ENGINEERING_MODULE,), row

    # The measured directory shape, restated as an explicit number so a persona added to or removed
    # from ``DEMO_USERS`` without a look at the Users window still fails here.
    assert len(SEED_ROWS) == 6, [row.user_id for row in SEED_ROWS]
    assert SEED_MODULE_TOTALS == {"engineering": 5, "enterprise": 1}, SEED_MODULE_TOTALS

    # Honesty guarantee behind "no seeded row is protected": the platform owner is the account that
    # holds ``global_admin``, and no demo persona holds it, so the window can manage everything it lists.
    assert not [
        persona.user_id for persona in DEMO_USERS if "global_admin" in persona.roles
    ], "a demo persona now holds global_admin; the seed would list an unmanageable owner row"

    # A persona with no id is skipped rather than written as an anonymous row, and a persona with no
    # English label keeps its id as the personal name instead of listing an empty one.
    bare = demo_accounts([DemoUser("", "Blank", "_blank", "blank", frozenset()),
                          DemoUser("only.id", "", "", "idonly", frozenset({"viewer"}))])
    assert [row.user_id for row in bare] == ["only.id"], bare
    assert bare[0].personal_name == "only.id", bare[0]


# --------------------------------------------------------------------------- #
# What the window answers
# --------------------------------------------------------------------------- #


def test_the_preview_directory_lists_the_demo_identities(tmp_path: Path) -> None:
    """The seeded rows read back through the route the Users tab calls, field for field."""

    runtime = open_preview_runtime(tmp_path / "seed-read.sqlite3", reset=True)
    try:
        view = _view(runtime)
        # p. 60: one Module Access row per product, and the catalogue the window paints is the
        # served one, with the guide page it cites.
        assert sorted(module["key"] for module in view["modules"]) == sorted(MODULE_KEYS), view["modules"]

        rows = {row["login_name"]: row for row in view["users"]}
        assert sorted(rows) == sorted(SEED_BY_LOGIN), sorted(rows)
        assert view["current_user_id"] in {row["user_id"] for row in view["users"]}, (
            "the signed-in persona has no row, so the window cannot show its own account"
        )

        for login_name, row in rows.items():
            expected = SEED_BY_LOGIN[login_name]
            assert row["user_id"] == expected.user_id, row
            assert row["personal_name"] == expected.personal_name, row
            assert row["email"] == expected.email, row
            assert row["account_type"] == expected.account_type, row
            assert sorted(row["roles"]) == list(expected.roles), row
            assert row["protected"] is False, row
            assert row["status"] == "active", row
            # The seed describes the persona without disarming it: All Resource Access (p. 59) is
            # what these identities actually reach, so the node list stays empty and unused.
            assert row["resource_all_access"] is True, row
            assert row["resource_nodes"] == [], row
            assert row["global_profile_id"] in (None, ""), row
            # p. 60: every module is answered, marked or unmarked, not just the granted ones.
            assert sorted(row["module_access"]) == sorted(MODULE_KEYS), row
            assert sorted(key for key, granted in row["module_access"].items() if granted) == sorted(
                expected.modules
            ), (login_name, row["module_access"])

        # p. 74: the Count strip names the accounts that hold each module.
        for module_key, total in SEED_MODULE_TOTALS.items():
            assert view["counts"][module_key]["total"] == total, (module_key, view["counts"])
            assert sorted(view["counts"][module_key]["login_names"]) == sorted(
                row.login_name for row in SEED_ROWS if module_key in row.modules
            ), (module_key, view["counts"])

        # The rows are in the store, not only in the response: one directory row per persona, one
        # extras row per persona, and one module row per (persona, module) exactly as Add writes them.
        assert _count(runtime, "identity_users") == len(SEED_ROWS), "seeded directory rows"
        assert _count(runtime, "user_directory_extras") == len(SEED_ROWS), "seeded extras rows"
        assert _count(runtime, "user_module_access") == len(SEED_ROWS) * len(MODULE_KEYS)
        granted = runtime.connection.execute(
            "SELECT m.module_key, COUNT(*) FROM user_module_access m"
            " WHERE m.tenant_id = ? AND m.granted = 1 GROUP BY m.module_key",
            (PREVIEW_TENANT_ID,),
        ).fetchall()
        assert dict(granted) == SEED_MODULE_TOTALS, granted
        assert _marker_ids(runtime) == {row.user_id for row in SEED_ROWS}, "the projection marker"
        # No seeded row was written by a person through the window; the author it carries is the
        # seed's own, and it is never the id of a directory row.
        authors = {
            str(row[0])
            for row in runtime.connection.execute(
                "SELECT DISTINCT updated_by FROM user_directory_extras WHERE tenant_id = ?",
                (PREVIEW_TENANT_ID,),
            ).fetchall()
        }
        assert authors == {"preview-identity-seed"}, authors
        assert authors.isdisjoint(set(DEMO_USER_IDS)), authors
    finally:
        runtime.close()


def test_the_seed_leaves_each_personas_resource_reach_alone(tmp_path: Path) -> None:
    """The one field in the seed that changes behaviour rather than describing it.

    ``resolve_resource_access`` reads an extras row of "box unchecked, no node" as ``MODE_NONE`` - p. 58's
    default for an account the administrator created - and refuses every resource write behind it, while a
    persona with no row at all reads as ``MODE_UNCONFIGURED`` and is left to the privilege layer. The demo
    personas had no row before this seed, so writing p. 58's default for them disarmed every reviewer
    identity: measured as ``RESOURCE_SECURITY_NO_ACCESS`` on three suites that drive the preview's resource
    master. Marking All Resource Access (p. 59) keeps ``unrestricted`` true, which is the state they had.
    """

    runtime = open_preview_runtime(tmp_path / "seed-resource-reach.sqlite3", reset=True)
    try:
        store = ResourceSecurityStore(runtime.connection, dialect="sqlite")
        for persona in DEMO_USERS:
            settings = store.settings(PREVIEW_TENANT_ID, persona.user_id)
            assert settings is not None, persona.user_id
            assert settings.nodes == (), (persona.user_id, settings.nodes)
            grant = resolve_resource_access(settings, pairs=(("R1", ""),))
            assert grant.mode == MODE_ALL, (persona.user_id, grant.mode, grant.reason)
            assert grant.unrestricted is True, (persona.user_id, grant)
            assert grant.allows("R1") is True, (persona.user_id, grant)

        # The seed does not change what the window's Add writes: a new account is still No Resources
        # until an administrator marks the box (p. 58), which is the sentence this file exists to keep.
        admin = DEMO_USERS_BY_ROLE["admin"]
        cookie = _session(runtime, admin)
        status, created = _request(
            runtime.app,
            "POST",
            USERS,
            body={
                "login_name": "seed.reach",
                "personal_name": "Seed Reach",
                "password": "Seeded-Reach-2026",
                "modules": [ENGINEERING_MODULE],
            },
            cookie=cookie,
        )
        assert status == 200, created
        new_id = created["user"]["user_id"]
        fresh = store.settings(PREVIEW_TENANT_ID, new_id)
        assert fresh is not None and fresh.all_access is False, fresh
        refused = resolve_resource_access(fresh, pairs=(("R1", ""),))
        assert refused.mode == MODE_NONE, refused
        assert refused.unrestricted is False, refused
        assert refused.allows("R1") is False, refused
        assert _request(runtime.app, "DELETE", f"{USERS}/{new_id}", cookie=cookie)[0] == 200
    finally:
        runtime.close()


def test_the_seed_adds_rows_not_privileges(tmp_path: Path) -> None:
    """A read-only persona sees the shipped accounts and still cannot write a single one."""

    runtime = open_preview_runtime(tmp_path / "seed-perms.sqlite3", reset=True)
    try:
        viewer = DEMO_USERS_BY_ROLE["viewer"]
        as_viewer = _view(runtime, viewer)
        assert as_viewer["can_edit_users"] is False, as_viewer["can_edit_users"]
        assert as_viewer["current_user_id"] == viewer.user_id
        assert sorted(row["login_name"] for row in as_viewer["users"]) == sorted(
            SEED_BY_LOGIN
        ), "the directory widened or narrowed for a read-only session"

        seeded_id = DEMO_USERS_BY_ROLE["planner"].user_id
        attempts = [
            ("POST", USERS, {"login_name": "seed.no", "personal_name": "No", "password": "Nope-2026"}),
            ("PUT", f"{USERS}/{seeded_id}", {"personal_name": "Renamed By Viewer"}),
            ("PUT", f"{USERS}/{seeded_id}/modules", {"modules": []}),
            ("DELETE", f"{USERS}/{seeded_id}", None),
        ]
        for method, path, payload in attempts:
            status, body = _request(runtime.app, method, path, body=payload, cookie=_session(runtime, viewer))
            assert status == 403, (method, path, body)
            assert body["code"] == "ADMIN_PERMISSION_DENIED", (method, path, body)

        # Nothing moved: the planner is still the persona, not a renamed or de-granted account.
        after = _view(runtime, DEMO_USERS_BY_ROLE["admin"])
        planner = next(row for row in after["users"] if row["user_id"] == seeded_id)
        assert planner["personal_name"] == SEED_BY_LOGIN[seeded_id].personal_name, planner
        assert planner["module_access"][ENGINEERING_MODULE] is True, planner
        assert {key: value["total"] for key, value in after["counts"].items()} == SEED_MODULE_TOTALS
    finally:
        runtime.close()


def test_a_seeded_account_holds_no_credential_anyone_can_use(tmp_path: Path) -> None:
    """Empty is not a blank password. The rows are listing material, not sign-in material."""

    runtime = open_preview_runtime(tmp_path / "seed-credential.sqlite3", reset=True)
    try:
        stored = dict(
            runtime.connection.execute(
                "SELECT user_id, password_hash FROM identity_users WHERE tenant_id = ?",
                (PREVIEW_TENANT_ID,),
            ).fetchall()
        )
        assert sorted(stored) == sorted(DEMO_USER_IDS), sorted(stored)
        for user_id, password_hash in stored.items():
            assert password_hash == "", user_id
            for guess in ("", user_id, "preview", "Cubi-2026!"):
                assert verify_password(guess, password_hash) is False, (user_id, guess)

        # The contrast that makes the check mean something: an account the window created carries a
        # scrypt encoding, and it authenticates that password and nothing else.
        admin = DEMO_USERS_BY_ROLE["admin"]
        cookie = _session(runtime, admin)
        status, created = _request(
            runtime.app,
            "POST",
            USERS,
            body={
                "login_name": "seed.compare",
                "personal_name": "Seed Comparison",
                "password": "Seeded-Compare-2026",
                "modules": [ENGINEERING_MODULE],
            },
            cookie=cookie,
        )
        assert status == 200, created
        real_id = created["user"]["user_id"]
        real_hash = str(
            runtime.connection.execute(
                "SELECT password_hash FROM identity_users WHERE user_id = ?", (real_id,)
            ).fetchone()[0]
        )
        assert real_hash.startswith("scrypt$"), real_hash[:20]
        assert verify_password("Seeded-Compare-2026", real_hash) is True
        assert verify_password("", real_hash) is False
        assert verify_password("seed.compare", real_hash) is False
        status, deleted = _request(
            runtime.app, "DELETE", f"{USERS}/{real_id}", cookie=cookie
        )
        assert status == 200, deleted
        assert _count(runtime, "identity_users") == len(SEED_ROWS), "the comparison account outlived the test"
    finally:
        runtime.close()


# --------------------------------------------------------------------------- #
# Reopening, and the two guarantees that make reopening safe
# --------------------------------------------------------------------------- #


def test_reopening_keeps_an_administrators_edit_and_their_deletion(tmp_path: Path) -> None:
    """The projection is a no-op the second time, and it does not undo what the window decided."""

    database = tmp_path / "seed-reopen.sqlite3"
    runtime = open_preview_runtime(database, reset=True)
    admin = DEMO_USERS_BY_ROLE["admin"]
    edited_id = DEMO_USERS_BY_ROLE["planner"].user_id
    deleted_id = DEMO_USERS_BY_ROLE["newcomer"].user_id  # holds Engineering, so the Count strip moves
    try:
        first = _view(runtime)
        revisions = {row["user_id"]: row["revision"] for row in first["users"]}
        cookie = _session(runtime, admin)
        status, edited = _request(
            runtime.app, "PUT", f"{USERS}/{edited_id}",
            body={"personal_name": "Renamed By Admin"}, cookie=cookie,
        )
        assert status == 200, edited
        status, gone = _request(runtime.app, "DELETE", f"{USERS}/{deleted_id}", cookie=cookie)
        assert status == 200, gone
    finally:
        runtime.close()

    reopened = open_preview_runtime(database, reset=False)
    try:
        view = _view(reopened, admin)
        rows = {row["user_id"]: row for row in view["users"]}
        survivors = set(DEMO_USER_IDS) - {deleted_id}
        assert set(rows) == survivors, sorted(rows)
        assert len(rows) == len(view["users"]), "the projection duplicated a row"
        assert _count(reopened, "identity_users") == len(survivors), "duplicate directory rows"
        assert _count(reopened, "user_directory_extras") == len(survivors), "duplicate extras rows"

        # The edit survives: renaming a seeded account is an administrator's decision, and a
        # re-projection that overwrote it would silently revert the window.
        assert rows[edited_id]["personal_name"] == "Renamed By Admin", rows[edited_id]
        assert rows[edited_id]["revision"] == revisions[edited_id] + 1, rows[edited_id]
        untouched = {
            user_id: rows[user_id]["revision"]
            for user_id in survivors
            if user_id not in (edited_id,)
        }
        assert untouched == {user_id: revisions[user_id] for user_id in untouched}, (
            "the projection spent a revision on an account it did not create"
        )

        # The deletion is respected: the marker is what makes that true, so the account the window
        # removed stays removed and leaves no orphan half behind.
        assert deleted_id not in rows, "the projection resurrected a deleted account"
        for table in ("identity_users", "user_directory_extras", "user_module_access"):
            column = "user_id"
            left = reopened.connection.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {column} = ?", (deleted_id,)
            ).fetchone()
            assert int(left[0] or 0) == 0, (table, deleted_id, left)
        assert _marker_ids(reopened) == set(DEMO_USER_IDS), "the marker lost track of what it projected"
        expected_counts = {
            module_key: sum(
                1
                for row in SEED_ROWS
                if module_key in row.modules and row.user_id != deleted_id
            )
            for module_key in MODULE_KEYS
        }
        assert {key: value["total"] for key, value in view["counts"].items()} == expected_counts, (
            view["counts"]
        )
    finally:
        reopened.close()


def test_the_projection_is_scoped_to_the_directory_it_seeds(tmp_path: Path) -> None:
    """Seeding another tenant's directory cannot touch, or be counted as, the preview's own.

    The two tenants cannot share a login name: ``identity_users`` indexes
    ``lower(username)`` and ``lower(email)`` globally (``identity_session.py:926``,
    ``:1017``), so a second projection of the same personas is refused by the schema rather than
    separated by tenant. The isolation claim is therefore measured with a foreign directory of its
    own identities, which is what the parameter exists for.
    """

    runtime = open_preview_runtime(tmp_path / "seed-tenant.sqlite3", reset=True)
    foreign = "cubi-foreign-tenant"
    foreign_personas = (
        DemoUser("other-planner", "Other Planner", "برنامه‌ریز دیگر", "planner", frozenset({"planner"})),
        DemoUser("other-free", "Other Free User", "کاربر آزاد", "free", frozenset(), DEMO_USERS_BY_ROLE["free"].account_type),
    )
    try:
        directory = UserDirectoryStore(runtime.connection, dialect="sqlite")
        repositories = SimpleNamespace(
            user_directory=directory,
            security_profiles=SecurityProfileStore(runtime.connection, dialect="sqlite"),
        )
        created = ensure_identity_accounts(
            repositories, tenant_id=foreign, personas=foreign_personas
        )
        assert created == tuple(persona.user_id for persona in foreign_personas), created
        assert _count(runtime, "identity_users", foreign) == len(foreign_personas)
        assert _count(runtime, "identity_users") == len(SEED_ROWS), "the preview tenant gained a row"

        # Each directory reads back only its own accounts, with only its own grants.
        foreign_rows = directory.select_users(foreign)
        assert [row.login_name for row in foreign_rows] == ["other-free", "other-planner"], [
            row.login_name for row in foreign_rows
        ]
        assert all(row.tenant_id == foreign for row in foreign_rows), [row.tenant_id for row in foreign_rows]
        assert {row.login_name: sorted(k for k, v in row.module_access.items() if v) for row in foreign_rows} == {
            "other-planner": [ENGINEERING_MODULE],
            "other-free": [],
        }

        # The preview's own answer is unchanged, row for row.
        view = _view(runtime)
        assert sorted(row["login_name"] for row in view["users"]) == sorted(SEED_BY_LOGIN)
        assert {key: value["total"] for key, value in view["counts"].items()} == SEED_MODULE_TOTALS

        # The same call for the same tenant is a no-op, whether or not rows already exist.
        again = ensure_identity_accounts(repositories, tenant_id=foreign, personas=foreign_personas)
        assert again == (), "the projection wrote the foreign tenant's accounts twice"
        assert _count(runtime, "identity_users", foreign) == len(foreign_personas)

        # One marker row per tenant: the preview's deletions cannot silence a foreign projection, and
        # a foreign projection cannot mark the preview's personas as already made.
        assert _marker_ids(runtime, foreign) == {persona.user_id for persona in foreign_personas}
        assert _marker_ids(runtime) == set(DEMO_USER_IDS)
        assert runtime.connection.execute(
            "SELECT COUNT(*) FROM preview_meta WHERE key LIKE ?", (f"{SEED_MARKER_KEY}:%",)
        ).fetchone()[0] == 2
    finally:
        runtime.close()
