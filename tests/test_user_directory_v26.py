"""Domain tests for Admin > Users (Administration Guide G57530-01, Chapter 8).

Every assertion names the page of G57530-01 that states the rule, so a future
change to the Users window has to argue with the guide rather than with a test.

Guide basis: PDF pp. 58-78 (chapter 8 "Managing User Security (P6 Professional
Only)"), which is 21 chapter pages starting on PDF page 58.

The account rows live in the identity store's ``identity_users`` table, the same
table the deployed login path authenticates against, so these tests create it
through the real store instead of a stand-in.
"""

from __future__ import annotations

import inspect
import json
import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.identity_session import (
    SQLiteIdentityStore,
    hash_password,
    verify_password,
)
from construction_pm.security_privileges import GLOBAL_SCOPE
from construction_pm.security_profiles import (
    GLOBAL_ADMIN_PROTECTED,
    Actor,
    SecurityProfileError,
    SecurityProfileService,
    SecurityProfileStore,
    SUPERUSER_PROFILE_REQUIRES_OWNER,
    TargetUser,
)
from construction_pm.user_directory import (
    CANNOT_DELETE_SELF,
    EMAIL_INVALID,
    EMAIL_TAKEN,
    LOGIN_NAME_REQUIRED,
    LOGIN_NAME_TAKEN,
    PASSWORD_CONFIRM_MISMATCH,
    PASSWORD_REJECTED,
    PERSONAL_NAME_REQUIRED,
    REVISION_CONFLICT,
    RESOURCE_NODES_LIMIT,
    STATUS_INVALID,
    USER_NOT_FOUND,
    DirectoryUser,
    UserDirectoryService,
    UserDirectoryStore,
    login_name_error,
    module_labels,
)

TENANT = "cubi-preview"
OWNER_USER_ID = "usr-platform-owner"
ADMIN = Actor("usr-admin", TENANT, frozenset({"project_admin"}))
OWNER_ACTOR = Actor(
    "someone-else", TENANT, frozenset({"global_admin", "project_admin"})
)
VALID_PASSWORD = "Planner2026"


def _build():
    """A preview-shaped database: identity accounts plus the profile tables."""

    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    SQLiteIdentityStore(connection).initialize()
    profiles = SecurityProfileStore(connection, dialect="sqlite")
    profiles.initialize(TENANT)
    directory = UserDirectoryStore(connection, dialect="sqlite")
    directory.initialize()
    # The platform owner account, as it exists on the deployed Preview: the owner
    # role, a real credential, module access and the shipped superuser profile.
    directory.insert_account(
        user_id=OWNER_USER_ID,
        tenant_id=TENANT,
        login_name="GLOBAL_ADMIN",
        personal_name="Platform Owner",
        email="owner@example.com",
        password_hash=hash_password("Owner-Original-Secret-9"),
        when=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    connection.execute(
        "UPDATE identity_users SET roles_json = ? WHERE user_id = ?",
        (json.dumps(["global_admin"]), OWNER_USER_ID),
    )
    profiles.assign_profile(
        tenant_id=TENANT,
        user_id=OWNER_USER_ID,
        scope="global",
        project_id="",
        profile_id="sp-global-admin-superuser",
        actor_id=OWNER_USER_ID,
        when="2026-01-01T00:00:00+00:00",
    )
    profiles.set_module_access(
        tenant_id=TENANT,
        user_id=OWNER_USER_ID,
        module_key="engineering",
        granted=True,
        actor_id=OWNER_USER_ID,
        when="2026-01-01T00:00:00+00:00",
    )
    connection.commit()
    service = UserDirectoryService(directory, SecurityProfileService(profiles))
    return connection, profiles, service


def _snapshot(connection) -> tuple:
    return tuple(
        connection.execute(
            "SELECT username, display_name, email, roles_json, active, password_hash"
            " FROM identity_users WHERE user_id = ?",
            (OWNER_USER_ID,),
        ).fetchone()
    ) + tuple(
        sorted(
            (str(row[0]), str(row[1]), bool(row[2]))
            for row in connection.execute(
                "SELECT scope, profile_id, 1 FROM user_security_profiles"
                " WHERE user_id = ?",
                (OWNER_USER_ID,),
            )
        )
    ) + tuple(
        sorted(
            (str(row[0]), bool(row[1]))
            for row in connection.execute(
                "SELECT module_key, granted FROM user_module_access WHERE user_id = ?",
                (OWNER_USER_ID,),
            )
        )
    )


def _credential_keys(payload: object) -> set[str]:
    """Field names that would leak a secret. ``password_changed`` is a flag, not
    a credential, so it is deliberately not listed here."""

    found: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key in {"password", "password_hash", "token", "token_hash"}:
                    found.add(str(key))
                walk(value)
        elif isinstance(node, (list, tuple)):
            for item in node:
                walk(item)

    walk(payload)
    return found


# ---------------------------------------------------------------- login name
def test_login_name_rules_come_from_page_59() -> None:
    """p. 59: "Login names for users must be between 1 and 255 characters long"."""

    assert login_name_error("") == LOGIN_NAME_REQUIRED
    assert login_name_error("   ") == LOGIN_NAME_REQUIRED
    assert login_name_error("a" * 255) is None
    assert login_name_error("a" * 256) == LOGIN_NAME_REQUIRED
    # The window keys the account on the login name, so it cannot carry the
    # separators the guide warns about for reported data (p. 59).
    assert login_name_error("has space") == LOGIN_NAME_REQUIRED
    assert login_name_error("has@at") == LOGIN_NAME_REQUIRED


def test_add_requires_a_personal_name_and_a_valid_email() -> None:
    """p. 73: the Add User dialog fills Login Name, Personal name, email, phone."""

    _connection, _profiles, service = _build()
    with pytest.raises(SecurityProfileError) as missing_name:
        service.create_user(
            ADMIN, login_name="no.name", personal_name=" ", password=VALID_PASSWORD
        )
    assert missing_name.value.code == PERSONAL_NAME_REQUIRED

    with pytest.raises(SecurityProfileError) as bad_email:
        service.create_user(
            ADMIN,
            login_name="bad.email",
            personal_name="Bad Email",
            password=VALID_PASSWORD,
            email="not-an-email",
        )
    assert bad_email.value.code == EMAIL_INVALID


# ------------------------------------------------------------------ password
def test_password_policy_off_allows_a_short_password() -> None:
    """p. 59: with the checkbox cleared, passwords are 1-20 characters.

    The clearing is stated here rather than inherited: ch. 14 printed p. 72 gives the
    checkbox a marked default, so an un-cleared project enforces the 8-character rule.
    """

    _connection, _profiles, service = _build()
    created = service.create_user(
        ADMIN,
        login_name="short",
        personal_name="Short Pass",
        password="abc123",
        password_policy_enabled=False,
    )
    assert created["user"]["login_name"] == "short"


def test_password_policy_on_enforces_eight_characters_alpha_and_numeric() -> None:
    """p. 59 and p. 75: >= 8 characters with one alpha and one numeric."""

    _connection, _profiles, service = _build()
    for weak in ("abc", "abcdefgh", "12345678"):
        with pytest.raises(SecurityProfileError) as refused:
            service.create_user(
                ADMIN,
                login_name=f"weak-{len(weak)}",
                personal_name="Weak",
                password=weak,
                password_policy_enabled=True,
            )
        assert refused.value.code == PASSWORD_REJECTED
        assert refused.value.detail["policy_enabled"] is True

    created = service.create_user(
        ADMIN,
        login_name="strong",
        personal_name="Strong",
        password="Passw0rd",
        password_policy_enabled=True,
    )
    assert created["user"]["login_name"] == "strong"


def test_the_confirmation_entry_is_checked_before_anything_is_written() -> None:
    """pp. 73 and 75, restated in G57535-02 pp. 493 and 495: both dialogs type the
    password twice, so the store - not the browser - has the last word.

    A blank confirmation is a different answer from no confirmation field: the
    first is refused, the second leaves the request exactly as the guides describe
    for an API that has no such field. Neither answer repeats a credential.
    """

    connection, _profiles, service = _build()
    before = len(service.users(TENANT)["users"])

    with pytest.raises(SecurityProfileError) as refused:
        service.create_user(
            ADMIN,
            login_name="typed",
            personal_name="Typed Twice",
            password=VALID_PASSWORD,
            password_confirm=f"{VALID_PASSWORD}x",
        )
    assert refused.value.code == PASSWORD_CONFIRM_MISMATCH
    assert _credential_keys(refused.value.detail) == set()
    assert VALID_PASSWORD not in json.dumps(refused.value.detail or {}, default=str)

    with pytest.raises(SecurityProfileError) as blank:
        service.create_user(
            ADMIN,
            login_name="typed",
            personal_name="Typed Twice",
            password=VALID_PASSWORD,
            password_confirm="",
        )
    assert blank.value.code == PASSWORD_CONFIRM_MISMATCH
    # Nothing reached the account table: the refusal is earlier than the insert.
    assert len(service.users(TENANT)["users"]) == before

    created = service.create_user(
        ADMIN,
        login_name="typed",
        personal_name="Typed Twice",
        password=VALID_PASSWORD,
        password_confirm=VALID_PASSWORD,
    )
    assert created["user"]["login_name"] == "typed"
    assert len(service.users(TENANT)["users"]) == before + 1

    user_id = created["user"]["user_id"]
    stored_hash = str(
        connection.execute(
            "SELECT password_hash FROM identity_users WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    )
    with pytest.raises(SecurityProfileError) as rotation:
        service.set_password(
            ADMIN, user_id, "Rotate2026x", password_confirm="Rotate2026y"
        )
    assert rotation.value.code == PASSWORD_CONFIRM_MISMATCH
    assert (
        str(
            connection.execute(
                "SELECT password_hash FROM identity_users WHERE user_id = ?",
                (user_id,),
            ).fetchone()[0]
        )
        == stored_hash
    )

    rotated = service.set_password(
        ADMIN, user_id, "Rotate2026x", password_confirm="Rotate2026x"
    )
    assert rotated["password_changed"] is True
    fresh_hash = str(
        connection.execute(
            "SELECT password_hash FROM identity_users WHERE user_id = ?", (user_id,)
        ).fetchone()[0]
    )
    assert verify_password("Rotate2026x", fresh_hash)
    assert not verify_password(VALID_PASSWORD, fresh_hash)


def test_password_is_stored_for_the_existing_login_path() -> None:
    """The window creates a signable account, not a shadow row."""

    connection, _profiles, service = _build()
    created = service.create_user(
        ADMIN,
        login_name="planner1",
        personal_name="Planner One",
        password=VALID_PASSWORD,
        email="planner1@example.com",
    )
    stored = connection.execute(
        "SELECT password_hash, email, username FROM identity_users WHERE user_id = ?",
        (created["user"]["user_id"],),
    ).fetchone()
    assert verify_password(VALID_PASSWORD, str(stored[0]))
    assert str(stored[1]) == "planner1@example.com"
    assert str(stored[2]) == "planner1"

    changed = service.set_password(ADMIN, created["user"]["user_id"], "Rotate2026x")
    assert changed["password_changed"] is True
    # The reply must not carry the credential, hashed or plain, in any field.
    assert _credential_keys(changed) == set()
    assert "Rotate2026x" not in json.dumps(changed)
    re_hashed = connection.execute(
        "SELECT password_hash FROM identity_users WHERE user_id = ?",
        (created["user"]["user_id"],),
    ).fetchone()[0]
    assert verify_password("Rotate2026x", str(re_hashed))
    assert not verify_password(VALID_PASSWORD, str(re_hashed))


# ------------------------------------------------------- duplicates and state
def test_login_name_and_email_are_unique() -> None:
    """The identity store's unique indexes answer for both keys."""

    _connection, _profiles, service = _build()
    service.create_user(
        ADMIN,
        login_name="dupe",
        personal_name="First",
        password=VALID_PASSWORD,
        email="dupe@example.com",
    )
    with pytest.raises(SecurityProfileError) as same_login:
        service.create_user(
            ADMIN, login_name="DUPE", personal_name="Second", password=VALID_PASSWORD
        )
    assert same_login.value.code == LOGIN_NAME_TAKEN

    with pytest.raises(SecurityProfileError) as same_email:
        service.create_user(
            ADMIN,
            login_name="other",
            personal_name="Third",
            password=VALID_PASSWORD,
            email="dupe@example.com",
        )
    assert same_email.value.code == EMAIL_TAKEN


def test_status_maps_to_the_account_flag() -> None:
    """Module access "controls whether users can attempt to log in" (p. 60); the
    account itself is enabled or disabled through the same row."""

    connection, _profiles, service = _build()
    created = service.create_user(
        ADMIN, login_name="paused", personal_name="Paused", password=VALID_PASSWORD
    )
    user_id = created["user"]["user_id"]
    assert service.update_user(ADMIN, user_id, status="inactive")["user"]["status"] == (
        "inactive"
    )
    assert connection.execute(
        "SELECT active FROM identity_users WHERE user_id = ?", (user_id,)
    ).fetchone()[0] == 0
    with pytest.raises(SecurityProfileError) as bad_status:
        service.update_user(ADMIN, user_id, status="archived")
    assert bad_status.value.code == STATUS_INVALID


def test_missing_account_is_reported_not_created() -> None:
    _connection, _profiles, service = _build()
    with pytest.raises(SecurityProfileError) as missing:
        service.update_user(ADMIN, "usr-nope", personal_name="Ghost")
    assert missing.value.code == USER_NOT_FOUND


# ------------------------------------------------------------- the p. 74 tip
def test_new_user_lands_on_the_default_global_profile() -> None:
    """p. 74: "When you create new users, they are automatically assigned the
    default global profile", the tip shown under the Add dialog."""

    _connection, profiles, service = _build()
    seeded_default = next(
        profile.profile_id
        for profile in profiles.list_profiles(TENANT, "global")
        if profile.is_default
    )
    created = service.create_user(
        ADMIN, login_name="defaulted", personal_name="Defaulted", password=VALID_PASSWORD
    )
    assert created["assigned_default_profile"] is True
    assert created["user"]["global_profile_id"] == seeded_default


def test_module_access_is_written_per_user_and_counted() -> None:
    """p. 60 (one checkbox per product) and p. 74 (the Count dialog)."""

    _connection, _profiles, service = _build()
    for login in ("eng.only", "both.users"):
        service.create_user(
            ADMIN,
            login_name=login.replace(".", "_"),
            personal_name=login,
            password=VALID_PASSWORD,
            modules=(
                ["engineering"] if login == "eng.only" else ["engineering", "enterprise"]
            ),
        )
    view = service.users(TENANT)
    by_login = {user["login_name"]: user for user in view["users"]}
    assert by_login["eng_only"]["module_access"] == {
        "engineering": True,
        "enterprise": False,
    }
    assert by_login["both_users"]["module_access"] == {
        "engineering": True,
        "enterprise": True,
    }
    assert [module["key"] for module in module_labels()] == ["engineering", "enterprise"]
    # p. 74: Count gives the number of users and their names per module. The
    # seeded owner holds engineering access too, and is listed with everyone else.
    assert view["counts"]["engineering"] == {
        "total": 3,
        "login_names": ["both_users", "eng_only", "GLOBAL_ADMIN"],
    }
    assert view["counts"]["enterprise"] == {"total": 1, "login_names": ["both_users"]}
    assert view["password_policy"]["enabled"] is False
    # The Module Access tab filters the list on the rows it writes (p. 76).
    assert [
        user["login_name"]
        for user in service.users(TENANT, module_key="enterprise")["users"]
    ] == ["both_users"]

    revoked = service.set_modules(
        ADMIN, by_login["both_users"]["user_id"], ["engineering"]
    )
    assert revoked["module_access"] == {"engineering": True, "enterprise": False}
    assert service.users(TENANT)["counts"]["enterprise"] == {
        "total": 0,
        "login_names": [],
    }


def test_search_and_status_filters_narrow_the_list() -> None:
    _connection, _profiles, service = _build()
    service.create_user(ADMIN, login_name="anna", personal_name="Anna A", password=VALID_PASSWORD)
    service.create_user(ADMIN, login_name="bruno", personal_name="Bruno B", password=VALID_PASSWORD)
    assert [u["login_name"] for u in service.users(TENANT, query="bru")["users"]] == [
        "bruno"
    ]
    anna = service.users(TENANT, query="anna")["users"][0]["user_id"]
    service.update_user(ADMIN, anna, status="inactive")
    assert [
        u["login_name"]
        for u in service.users(TENANT, status="active")["users"]
        if not u["protected"]
    ] == ["bruno"]
    assert [
        u["login_name"] for u in service.users(TENANT, status="inactive")["users"]
    ] == ["anna"]


# ------------------------------------------------------------ resource rules
def test_resource_access_defaults_off_and_caps_at_five_nodes() -> None:
    """p. 59: "By default, new users do not have access to resources" and
    "select up to five resource nodes"."""

    _connection, _profiles, service = _build()
    created = service.create_user(
        ADMIN, login_name="worker", personal_name="Worker", password=VALID_PASSWORD
    )
    user_id = created["user"]["user_id"]
    assert created["user"]["resource_all_access"] is False
    assert created["user"]["resource_nodes"] == []

    five = service.update_user(
        ADMIN, user_id, resource_all_access=True, resource_nodes=["r1", "r2", "r3", "r4", "r5"]
    )
    assert five["user"]["resource_all_access"] is True
    assert five["user"]["resource_nodes"] == ["r1", "r2", "r3", "r4", "r5"]

    with pytest.raises(SecurityProfileError) as too_many:
        service.update_user(
            ADMIN,
            user_id,
            resource_nodes=["r1", "r2", "r3", "r4", "r5", "r6"],
        )
    assert too_many.value.code == RESOURCE_NODES_LIMIT
    assert too_many.value.detail["limit"] == 5


def test_revision_guard_protects_concurrent_edits() -> None:
    _connection, _profiles, service = _build()
    user_id = service.create_user(
        ADMIN, login_name="raced", personal_name="Raced", password=VALID_PASSWORD
    )["user"]["user_id"]
    service.update_user(ADMIN, user_id, office_phone="+98 21 1111", expected_revision=1)
    with pytest.raises(SecurityProfileError) as stale:
        service.update_user(ADMIN, user_id, office_phone="+98 21 2222", expected_revision=1)
    assert stale.value.code == REVISION_CONFLICT


# ------------------------------------------------------------- profile rules
def test_superuser_profile_needs_the_owner_even_from_the_users_window() -> None:
    """p. 60: "Only an Admin Superuser can apply the Admin Superuser profile"."""

    _connection, _profiles, service = _build()
    user_id = service.create_user(
        ADMIN, login_name="assignee", personal_name="Assignee", password=VALID_PASSWORD
    )["user"]["user_id"]
    with pytest.raises(SecurityProfileError) as refused:
        service.assign_profile(
            ADMIN, user_id, scope="global", profile_id="sp-global-admin-superuser"
        )
    assert refused.value.code == SUPERUSER_PROFILE_REQUIRES_OWNER

    granted = service.assign_profile(
        OWNER_ACTOR, user_id, scope="global", profile_id="sp-global-admin-superuser"
    )
    assert granted["user"]["global_profile_id"] == "sp-global-admin-superuser"
    assert len(granted["effective_privileges"]) == 55  # pp. 61-67


def test_project_profile_is_scoped_and_removable() -> None:
    """p. 59 / p. 77: Project Access assigns a profile to an OBS element."""

    _connection, profiles, service = _build()
    user_id = service.create_user(
        ADMIN, login_name="projuser", personal_name="Project User", password=VALID_PASSWORD
    )["user"]["user_id"]
    starter = next(
        profile.profile_id
        for profile in profiles.list_profiles(TENANT, "project")
        if not profile.is_builtin
    )
    assigned = service.assign_profile(
        ADMIN, user_id, scope="project", profile_id=starter, project_id="PRJ-1"
    )
    assert assigned["user"]["project_profiles"] == [{"project_id": "PRJ-1", "profile_id": starter}]
    removed = service.unassign_profile(
        ADMIN, user_id, scope="project", project_id="PRJ-1"
    )
    assert removed["user"]["project_profiles"] == []


def test_clearing_the_global_profile_falls_back_to_the_default() -> None:
    """p. 61: "P6 Professional requires that all users have a global profile"."""

    _connection, profiles, service = _build()
    default = next(
        profile.profile_id
        for profile in profiles.list_profiles(TENANT, "global")
        if profile.is_default
    )
    other = next(
        profile.profile_id
        for profile in profiles.list_profiles(TENANT, "global")
        if not profile.is_default and not profile.is_builtin
    )
    user_id = service.create_user(
        ADMIN,
        login_name="fallback",
        personal_name="Fallback",
        password=VALID_PASSWORD,
        global_profile_id=other,
    )["user"]["user_id"]
    assert service.users(TENANT, query="fallback")["users"][0]["global_profile_id"] == other
    back = service.unassign_profile(ADMIN, user_id, scope="global")
    assert back["user"]["global_profile_id"] == default


# ------------------------------------------------------- the owner invariant
def test_platform_owner_cannot_be_touched_from_this_window() -> None:
    """Product-owner constraint, and p. 60 read strictly: nothing reachable here
    may change the owner's login name, email, role, status, password, modules,
    profile, or delete the account - not even another owner-role account."""

    connection, profiles, service = _build()
    before = _snapshot(connection)
    default_profile = next(
        profile.profile_id
        for profile in profiles.list_profiles(TENANT, "global")
        if profile.is_default
    )

    def attempts(actor: Actor) -> dict[str, object]:
        return {
            "edit": lambda: service.update_user(
                actor, OWNER_USER_ID, personal_name="Hacked"
            ),
            "email": lambda: service.update_user(
                actor, OWNER_USER_ID, email="attacker@example.com"
            ),
            "status": lambda: service.update_user(
                actor, OWNER_USER_ID, status="inactive"
            ),
            "password": lambda: service.set_password(
                actor, OWNER_USER_ID, "AttackerPass1"
            ),
            "modules": lambda: service.set_modules(actor, OWNER_USER_ID, []),
            "global profile": lambda: service.assign_profile(
                actor, OWNER_USER_ID, scope="global", profile_id=default_profile
            ),
            "unassign profile": lambda: service.unassign_profile(
                actor, OWNER_USER_ID, scope="global"
            ),
            "delete": lambda: service.delete_user(actor, OWNER_USER_ID),
        }

    # Every attempt is refused, whatever role the acting account carries - the
    # owner cannot reach their own row either, so no path in this window can.
    for actor in (ADMIN, OWNER_ACTOR, Actor(OWNER_USER_ID, TENANT, frozenset({"global_admin"}))):
        for label, attempt in attempts(actor).items():
            with pytest.raises(SecurityProfileError) as refused:
                attempt()
            assert refused.value.code == GLOBAL_ADMIN_PROTECTED, (actor.user_id, label)
            assert refused.value.detail["user_id"] == OWNER_USER_ID

    # The account key is not offered for editing at all, owner or not: the Add
    # User dialog fixes the login name (p. 73), and the identity store keys the
    # account on it (p. 59).
    assert "login_name" not in inspect.signature(service.update_user).parameters
    assert _snapshot(connection) == before
    listed = {user["login_name"]: user for user in service.users(TENANT)["users"]}
    assert listed["GLOBAL_ADMIN"]["protected"] is True
    # The owner stays supreme whatever this window tried to store (invariant 1).
    service_view = service.profiles.user_security_view(
        TargetUser(OWNER_USER_ID, TENANT, frozenset({"global_admin"})), ""
    )
    assert len(service_view["effective_privileges"][GLOBAL_SCOPE]) == 55  # pp. 61-67
    assert service_view["module_access"] == {"engineering": True, "enterprise": True}


def test_administrator_cannot_delete_their_own_account() -> None:
    """CUBI guard (the guide states no rule here): the signed-in administrator
    stays able to finish the session instead of locking themselves out."""

    connection, _profiles, service = _build()
    connection.execute(
        "INSERT INTO identity_users (user_id, tenant_id, email, display_name,"
        " roles_json, password_hash, username, active, created_at,"
        " password_changed_at) VALUES"
        " (?, ?, ?, ?, ?, ?, ?, 1, '2026-01-01T00:00:00', '2026-01-01T00:00:00')",
        (
            ADMIN.user_id,
            TENANT,
            "admin@example.com",
            "Administrator",
            json.dumps(["project_admin"]),
            hash_password("Administrator-Secret-7"),
            "admin",
        ),
    )
    connection.commit()
    with pytest.raises(SecurityProfileError) as refused:
        service.delete_user(ADMIN, ADMIN.user_id)
    assert refused.value.code == CANNOT_DELETE_SELF


def test_delete_removes_the_account_and_every_row_it_owns() -> None:
    """p. 76: "Select the user you want to remove, then click Delete." """

    connection, profiles, service = _build()
    created = service.create_user(
        ADMIN,
        login_name="temporary",
        personal_name="Temporary",
        password=VALID_PASSWORD,
        modules=["engineering"],
        office_phone="+98 21 5555",
    )
    user_id = created["user"]["user_id"]
    default_profile = next(
        profile.profile_id
        for profile in profiles.list_profiles(TENANT, "global")
        if profile.is_default
    )
    # The account is the only holder of the default profile's assignment row, so
    # deleting it also releases that "in use" claim (pp. 76-78).
    assert profiles.profile_users(TENANT, default_profile) == [user_id]
    connection.execute(
        "INSERT INTO identity_sessions (token_hash, user_id, tenant_id, roles_json,"
        " created_at, last_seen_at, expires_at) VALUES"
        " ('hash-1', ?, ?, '[\"viewer\"]', 'now', 'now', 'later')",
        (user_id, TENANT),
    )
    connection.commit()

    removed = service.delete_user(ADMIN, user_id)
    assert removed["deleted"]["login_name"] == "temporary"
    for table in (
        "identity_users",
        "identity_sessions",
        "user_security_profiles",
        "user_module_access",
        "user_directory_extras",
    ):
        assert connection.execute(
            f"SELECT COUNT(*) FROM {table} WHERE user_id = ?", (user_id,)
        ).fetchone()[0] == 0, table
    assert profiles.profile_users(TENANT, default_profile) == []
    assert [user["login_name"] for user in service.users(TENANT)["users"]] == [
        "GLOBAL_ADMIN"
    ]


def test_directory_user_reports_owner_state_from_its_roles() -> None:
    user = DirectoryUser(
        user_id="u", tenant_id=TENANT, login_name="u", personal_name="U", email="u@e",
        status="active", roles=frozenset({"global_admin"}),
    )
    assert user.is_platform_owner is True
    assert user.as_dict()["protected"] is True
    plain = DirectoryUser(
        user_id="v", tenant_id=TENANT, login_name="v", personal_name="V", email="v@e",
        status="active", roles=frozenset({"viewer"}),
    )
    assert plain.is_platform_owner is False


class _RecordingCursor:
    def fetchall(self) -> list:
        return []

    def fetchone(self):
        return None


class _RecordingConnection:
    """Captures the statement and parameters so a dialect can be read, not run.

    ``identity_users.active`` is BOOLEAN under PostgreSQL
    (``construction_pm/identity_session.py``) and INTEGER under the SQLite
    preview file. The production Administration window answered
    ``ADMIN_REQUEST_INVALID`` to every list and create call because the directory
    store bound bare ``1`` against that column, and PostgreSQL refuses
    ``boolean = integer`` long before the route can say anything useful - the
    collapse D-610 in ``docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md`` already
    records how the route group hides such a database error.
    """

    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple]] = []

    def execute(self, statement, params=()):
        self.calls.append((statement, tuple(params)))
        return _RecordingCursor()

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


def _active_binding(statement: str, params: tuple):
    """The value bound for ``identity_users.active`` in one captured statement.

    Handles both shapes the store emits: an ``active = <placeholder>`` predicate
    and an insert that lists the column and passes it positionally.
    """

    marker = "%s" if "%s" in statement else "?"
    predicate = f"active = {marker}"
    if predicate in statement:
        index = statement[: statement.find(predicate)].count(marker)
        return params[index]
    columns = statement.split("VALUES", 1)[0].split("(", 1)[1].split(")")[0]
    names = [name.strip() for name in columns.split(",")]
    return params[names.index("active")]


def _directory_calls(dialect: str) -> list[tuple[str, tuple]]:
    connection = _RecordingConnection()
    store = UserDirectoryStore(connection, dialect=dialect)
    store.select_users("tenant-dialect", status="active")
    store.select_users("tenant-dialect", status="inactive")
    store.count_by_module("tenant-dialect")
    store.insert_account(
        user_id="u-dialect",
        tenant_id="tenant-dialect",
        login_name="dialect.user",
        personal_name="Dialect User",
        email="dialect.user@example.test",
        password_hash="hash",
        when=datetime(2026, 12, 8, tzinfo=timezone.utc),
    )
    store.update_account("tenant-dialect", "u-dialect", {"active": 1})
    store.update_account("tenant-dialect", "u-dialect", {"active": 0})
    return connection.calls


def test_the_postgres_dialect_binds_the_active_column_as_a_boolean() -> None:
    """Every active-typed statement PostgreSQL receives must send a bool.

    This is the regression the live file proves end to end, asserted here so it
    cannot come back without a database in the loop.
    """

    calls = _directory_calls("postgres")
    statements = [statement for statement, _ in calls]
    assert all("%s" in statement for statement in statements), statements
    touched = [
        (statement, params)
        for statement, params in calls
        if "active" in statement
    ]
    assert touched, "the fixture stopped exercising the active column"
    for statement, params in touched:
        bound = _active_binding(statement, params)
        assert bound is True or bound is False, (statement, params, bound)


def test_the_sqlite_preview_dialect_still_binds_integers() -> None:
    """The preview file is unchanged: 1 and 0, exactly as before the fix."""

    calls = _directory_calls("sqlite")
    statements = [statement for statement, _ in calls]
    assert all("%s" not in statement for statement in statements), statements
    bounds = [
        _active_binding(statement, params)
        for statement, params in calls
        if "active" in statement
    ]
    assert bounds, "the fixture stopped exercising the active column"
    for bound in bounds:
        assert isinstance(bound, int) and not isinstance(bound, bool), bound
    assert bounds.count(1) >= 3 and bounds.count(0) >= 2, bounds


def test_the_status_filter_and_the_count_panel_agree_on_the_active_shape() -> None:
    """The two reads the Users window makes on open carry the same typed flag.

    The filter row (p. 58, the Status combo) and the Count dialog (p. 74) both
    narrow on the active column, so a fix that reached only one of them would
    still leave the window half broken.
    """

    calls = _directory_calls("postgres")
    listed = next(
        (statement, params) for statement, params in calls
        if "FROM identity_users u" in statement
    )
    counted = next(
        (statement, params) for statement, params in calls
        if "FROM user_module_access m" in statement
    )
    assert _active_binding(*listed) is True, listed
    assert _active_binding(*counted) is True, counted
