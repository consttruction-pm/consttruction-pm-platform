"""Admin > Users maintenance of an Admin Superuser (Administration Guide G57530-01 §8).

Guide basis, quoted verbatim from PDF p. 60 (the identical bullets are in
G57535-02 p. 480):

    "Only an Admin Superuser can add, edit, or delete Admin Superusers or change
     an Admin Superuser's password."

    "Only an Admin Superuser can apply the Admin Superuser profile to a user.
     Any user with the Add/Edit/Delete Users privilege can apply the Project
     Superuser profile to a user."

and from the assign-procedures, G57530-01 p. 78 / G57535-02 p. 497:

    "A project profile, Project Superuser, allows complete access to a
     project/OBS assignment. To grant the user read/write privileges for all
     aspects of a project, select Project Superuser as the user's profile. Only
     an Admin Superuser can apply the Project Superuser profile to a user."

G57535-02 p. 488 is what turns those two sentences from a contradiction into a
switch: the Add/Edit/Delete-Users half belongs to "When P6 Professional is
connected to a P6 Professional database", and the strict half to "When P6
Professional is connected to a P6 EPPM database: ... Only an Admin Superuser can
apply the Admin Superuser or Project Superuser profile to a user." CUBI's
Administration area is the EPPM-shaped case, so the strict sentence governs both
built-in profiles (recorded as D-48 in
docs/branding/design-system/11-decision-log.md).

Owner invariant (the owner's 2026-12-06 rule, D-44): the platform-owner account
is never restricted by a profile, a ceiling or a gate, and it is also untouchable
from this window; both are asserted below rather than assumed.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.identity_session import SQLiteIdentityStore, hash_password
from construction_pm.security_privileges import GLOBAL_SCOPE
from construction_pm.security_profiles import (
    ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED,
    ERROR_CATEGORY_BY_CODE,
    GLOBAL_ADMIN_PROTECTED,
    SUPERUSER_GLOBAL_PROFILE_ID,
    SUPERUSER_PROJECT_PROFILE_ID,
    SUPERUSER_PROFILE_REQUIRES_OWNER,
    Actor,
    SecurityProfileError,
    SecurityProfileService,
    SecurityProfileStore,
    admin_superuser_maintenance_allowed,
    holds_admin_superuser_profile,
)
from construction_pm.user_directory import (
    USER_NOT_FOUND,
    UserDirectoryService,
    UserDirectoryStore,
)

TENANT = "cubi-preview"
OWNER_USER_ID = "usr-platform-owner"
VALID_PASSWORD = "Delegate2026"
OWNER = Actor(OWNER_USER_ID, TENANT, frozenset({"global_admin", "project_admin"}))
ADMIN = Actor("usr-plain-admin", TENANT, frozenset({"project_admin"}))


class Fixture:
    """A preview-shaped database plus the two windows that read it."""

    def __init__(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        SQLiteIdentityStore(connection).initialize()
        self.connection = connection
        self.profiles_store = SecurityProfileStore(connection, dialect="sqlite")
        self.profiles_store.initialize(TENANT)
        self.directory_store = UserDirectoryStore(connection, dialect="sqlite")
        self.directory_store.initialize()
        self.directory_store.insert_account(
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
            (__import__("json").dumps(["global_admin"]), OWNER_USER_ID),
        )
        self.profiles_store.assign_profile(
            tenant_id=TENANT,
            user_id=OWNER_USER_ID,
            scope="global",
            project_id="",
            profile_id=SUPERUSER_GLOBAL_PROFILE_ID,
            actor_id=OWNER_USER_ID,
            when="2026-01-01T00:00:00+00:00",
        )
        connection.commit()
        self.profiles = SecurityProfileService(self.profiles_store)
        self.users = UserDirectoryService(self.directory_store, self.profiles)

    def add(self, login_name: str, *, profile_id: str | None = None) -> str:
        payload = self.users.create_user(
            OWNER,
            login_name=login_name,
            personal_name=login_name.title(),
            password=VALID_PASSWORD,
            email="",
            global_profile_id=profile_id,
            modules=("engineering",),
        )
        return str(payload["user"]["user_id"])

    def row(self, user_id: str) -> tuple:
        return tuple(
            self.connection.execute(
                "SELECT username, display_name, email, active, password_hash"
                " FROM identity_users WHERE user_id = ?",
                (user_id,),
            ).fetchone()
            or ()
        )

    def profiles_of(self, user_id: str) -> list[tuple[str, str]]:
        return sorted(
            (str(row[0]), str(row[1]))
            for row in self.connection.execute(
                "SELECT scope, profile_id FROM user_security_profiles WHERE user_id = ?",
                (user_id,),
            )
        )


@pytest.fixture()
def world() -> Fixture:
    fixture = Fixture()
    fixture.super_one = fixture.add("super.one", profile_id=SUPERUSER_GLOBAL_PROFILE_ID)
    fixture.super_two = fixture.add("super.two", profile_id=SUPERUSER_GLOBAL_PROFILE_ID)
    fixture.plain = fixture.add("plain.one")
    return fixture


def as_admin(user_id: str) -> Actor:
    """An actor with ordinary administrator roles and no superuser profile."""

    return Actor(user_id, TENANT, frozenset({"project_admin"}))


# ---------------------------------------------------------------- the rule
def test_the_predicate_follows_the_profile_not_a_role_or_a_privilege() -> None:
    # p. 61: "You can assign the Admin Superuser profile to as many users as you
    # like", so the protected subject is a profile holder and there can be many.
    assert holds_admin_superuser_profile([SUPERUSER_GLOBAL_PROFILE_ID]) is True
    assert holds_admin_superuser_profile([SUPERUSER_PROJECT_PROFILE_ID]) is False
    assert holds_admin_superuser_profile([None, "sp-custom"]) is False
    # A target outside the named set needs no special maintainer at all, which is
    # why the rule can only ever add a refusal.
    assert admin_superuser_maintenance_allowed(["sp-custom"], []) is True
    assert admin_superuser_maintenance_allowed([None], []) is True
    # Inside it: only an Admin Superuser, or the owner, may maintain.
    assert admin_superuser_maintenance_allowed([SUPERUSER_GLOBAL_PROFILE_ID], []) is False
    assert (
        admin_superuser_maintenance_allowed(
            [SUPERUSER_GLOBAL_PROFILE_ID], [SUPERUSER_GLOBAL_PROFILE_ID]
        )
        is True
    )
    assert (
        admin_superuser_maintenance_allowed(
            [SUPERUSER_GLOBAL_PROFILE_ID], [], actor_is_platform_owner=True
        )
        is True
    )


def test_an_ordinary_administrator_cannot_edit_an_admin_superuser(
    world: Fixture,
) -> None:
    # p. 60: "Only an Admin Superuser can add, edit, or delete Admin Superusers".
    before = world.row(world.super_one)
    with pytest.raises(SecurityProfileError) as refused:
        world.users.update_user(
            as_admin(world.plain), world.super_one, personal_name="Renamed By Admin"
        )
    assert refused.value.code == ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED
    assert refused.value.detail["user_id"] == world.super_one
    assert world.row(world.super_one) == before
    # The refusal names both parties and the profile that caused it, and it is an
    # authorization answer, not a validation one: 403, not 400.
    assert ERROR_CATEGORY_BY_CODE[ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED] == "authorization"
    # The same administrator keeps editing ordinary accounts: the guard is about
    # Admin Superusers, and nothing else.
    edited = world.users.update_user(
        as_admin(world.plain), world.plain, personal_name="Renamed Ordinary"
    )
    assert edited["user"]["personal_name"] == "Renamed Ordinary"


def test_an_admin_superuser_maintains_another_admin_superuser(
    world: Fixture,
) -> None:
    # p. 60 does not reserve the act for one account: an Admin Superuser may
    # maintain Admin Superusers, and p. 61 says the profile is assignable to as
    # many users as the organization likes.
    renamed = world.users.update_user(
        as_admin(world.super_two), world.super_one, personal_name="Renamed By Peer"
    )
    assert renamed["user"]["personal_name"] == "Renamed By Peer"
    # The platform owner stays untouched even for a peer Admin Superuser
    # (invariant 1, D-44: the owner's row is out of reach from this window).
    with pytest.raises(SecurityProfileError) as owner_row:
        world.users.update_user(
            as_admin(world.super_two), OWNER_USER_ID, personal_name="Not Allowed"
        )
    assert owner_row.value.code == GLOBAL_ADMIN_PROTECTED


def test_an_admin_superuser_cannot_change_an_admin_superuser_password(
    world: Fixture,
) -> None:
    # p. 60, the last verb of the sentence: "... or change an Admin Superuser's
    # password". The stored credential is the proof, not the status code.
    hash_before = world.row(world.super_one)[4]
    with pytest.raises(SecurityProfileError) as refused:
        world.users.set_password(
            as_admin(world.plain), world.super_one, "Attacker-Pass-7"
        )
    assert refused.value.code == ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED
    assert world.row(world.super_one)[4] == hash_before
    # An Admin Superuser may, and so may the owner (never restricted, D-44).
    changed = world.users.set_password(
        as_admin(world.super_two), world.super_one, "Peer-Reset-11"
    )
    assert changed["password_changed"] is True
    assert world.row(world.super_one)[4] != hash_before


def test_an_admin_superuser_cannot_delete_an_admin_superuser(world: Fixture) -> None:
    # p. 76: "Remove users (P6 Professional Only) ... click Delete"; p. 60 bounds
    # who may do it to an Admin Superuser.
    with pytest.raises(SecurityProfileError) as refused:
        world.users.delete_user(as_admin(world.plain), world.super_one)
    assert refused.value.code == ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED
    assert world.row(world.super_one)
    assert world.users.delete_user(as_admin(world.super_two), world.super_one)
    assert not world.row(world.super_one)
    with pytest.raises(SecurityProfileError) as gone:
        world.users.delete_user(OWNER, world.super_one)
    assert gone.value.code == USER_NOT_FOUND


def test_module_access_and_profile_changes_are_edits_of_the_same_row(
    world: Fixture,
) -> None:
    # p. 60 is the Module Access tab of the same dialog, so clearing a module or
    # moving the profile of an Admin Superuser is one of the three named verbs.
    profiles_before = world.profiles_of(world.super_one)
    with pytest.raises(SecurityProfileError) as modules:
        world.users.set_modules(as_admin(world.plain), world.super_one, ())
    assert modules.value.code == ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED
    with pytest.raises(SecurityProfileError) as moved:
        world.users.assign_profile(
            as_admin(world.plain),
            world.super_one,
            scope=GLOBAL_SCOPE,
            profile_id=SUPERUSER_GLOBAL_PROFILE_ID,
        )
    assert moved.value.code == ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED
    assert world.profiles_of(world.super_one) == profiles_before


def test_a_privilege_holder_is_not_thereby_an_admin_superuser(world: Fixture) -> None:
    # p. 60 gives "Any user with the Add/Edit/Delete Users privilege" a different
    # act (applying the Project Superuser profile in the Professional-database
    # sentence), so the privilege does not make its holder an Admin Superuser.
    delegated = world.profiles.create_profile(
        OWNER,
        scope=GLOBAL_SCOPE,
        name="Delegated Users",
        privileges=["global.add_edit_delete_users"],
    )["profile"]["profile_id"]
    holder = world.add("privilege.holder")
    world.profiles.assign_global_profile(
        OWNER,
        world.users._target(world.users._require_target(TENANT, holder)),
        delegated,
    )
    actor = as_admin(holder)
    assert world.profiles.actor_is_admin_superuser(actor) is False
    with pytest.raises(SecurityProfileError) as refused:
        world.users.update_user(actor, world.super_one, personal_name="No")
    assert refused.value.code == ADMIN_SUPERUSER_MAINTENANCE_RESTRICTED
    # The ordinary account that holder is not protecting stays editable by them.
    assert (
        world.users.update_user(actor, world.plain, personal_name="Edited By Holder")[
            "user"
        ]["personal_name"]
        == "Edited By Holder"
    )


# ------------------------------------------------------- applying a profile
def test_applying_the_admin_superuser_profile_needs_an_admin_superuser(
    world: Fixture,
) -> None:
    # p. 60 and p. 61: "Only an Admin Superuser can apply the Admin Superuser
    # profile to a user". An administrator holding the Add/Edit/Delete Users
    # privilege is not one, and a profile holder below is.
    candidate = world.add("fresh.one")
    target = world.users._target(world.users._require_target(TENANT, candidate))
    with pytest.raises(SecurityProfileError) as refused:
        world.profiles.assign_global_profile(
            as_admin(world.plain), target, SUPERUSER_GLOBAL_PROFILE_ID
        )
    assert refused.value.code == SUPERUSER_PROFILE_REQUIRES_OWNER
    # The platform owner applies it (D-44: the owner is never restricted).
    assert world.profiles.assign_global_profile(OWNER, target, SUPERUSER_GLOBAL_PROFILE_ID)
    assert world.profiles_of(candidate) == [("global", SUPERUSER_GLOBAL_PROFILE_ID)]
    # And so may an Admin Superuser who is not the owner, which the shipped guard
    # used to refuse: p. 60 names "an Admin Superuser", not "the platform owner".
    other = world.add("fresh.two")
    granted = world.profiles.assign_global_profile(
        as_admin(candidate),
        world.users._target(world.users._require_target(TENANT, other)),
        SUPERUSER_GLOBAL_PROFILE_ID,
    )
    assert granted["profile"]["profile_id"] == SUPERUSER_GLOBAL_PROFILE_ID


def test_project_superuser_stays_an_admin_superuser_act_in_the_eppm_shape(
    world: Fixture,
) -> None:
    # G57530-01 p. 78 / G57535-02 p. 497: "Only an Admin Superuser can apply the
    # Project Superuser profile to a user." The looser sentence on p. 60 belongs
    # to a P6 Professional database (G57535-02 p. 488 states both), so the strict
    # one governs CUBI and the divergence is recorded rather than silent.
    with pytest.raises(SecurityProfileError) as refused:
        world.profiles.assign_project_profile(
            as_admin(world.plain),
            world.users._target(world.users._require_target(TENANT, world.plain)),
            SUPERUSER_PROJECT_PROFILE_ID,
            project_id="prj-1",
        )
    assert refused.value.code == SUPERUSER_PROFILE_REQUIRES_OWNER
    # An Admin Superuser applies it, and that assignment does not make the target
    # an Admin Superuser, so an ordinary administrator may still edit the target.
    world.profiles.assign_project_profile(
        as_admin(world.super_two),
        world.users._target(world.users._require_target(TENANT, world.plain)),
        SUPERUSER_PROJECT_PROFILE_ID,
        project_id="prj-1",
    )
    assert (
        world.users.update_user(
            as_admin(world.plain), world.plain, personal_name="Still Editable"
        )["user"]["personal_name"]
        == "Still Editable"
    )


def test_no_credential_or_secret_leaks_from_the_new_refusal(world: Fixture) -> None:
    # The refuse path is allowed to name ids and the profile; it is never allowed
    # to echo a password, a hash or a token.
    stored = world.row(world.super_one)[4]
    try:
        world.users.set_password(
            as_admin(world.plain), world.super_one, "Attacker-Pass-7"
        )
        raise AssertionError("the p. 60 guard did not fire")
    except SecurityProfileError as error:
        rendered = f"{error.code} {error.detail}"
        assert "Attacker-Pass-7" not in rendered
        assert stored[:4] not in rendered  # no hash fragment reaches the message
        assert world.row(world.super_one)[4] == stored
