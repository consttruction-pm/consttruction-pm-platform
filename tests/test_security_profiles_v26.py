from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from construction_pm.security_privileges import (
    GLOBAL_PRIVILEGES,
    GLOBAL_SCOPE,
    MODULE_KEYS,
    POLICY_OFF_PASSWORD_MAX_LENGTH,
    POLICY_ON_PASSWORD_MAX_LENGTH,
    PRIVILEGE_BY_KEY,
    PROJECT_PRIVILEGES,
    PROJECT_SCOPE,
    catalogue,
    expand,
    login_name_error,
    missing_prerequisites,
    password_policy_error,
)
from construction_pm.security_profiles import (
    GLOBAL_ADMIN_PROTECTED,
    PRIVILEGE_NOT_IN_CATALOGUE,
    PRIVILEGE_PREREQUISITE_MISSING,
    PROFILE_IN_USE,
    PROFILE_IS_BUILTIN,
    PROFILE_IS_DEFAULT,
    PROFILE_NAME_DUPLICATE,
    PROFILE_NOT_FOUND,
    REVISION_CONFLICT,
    SUPERUSER_GLOBAL_PROFILE_ID,
    SUPERUSER_PROFILE_REQUIRES_OWNER,
    SUPERUSER_PROJECT_PROFILE_ID,
    Actor,
    SecurityProfileError,
    SecurityProfileService,
    SecurityProfileStore,
    TargetUser,
)

TENANT = "tenant-a"
OWNER = Actor("usr-owner", TENANT, frozenset({"global_admin"}))
ADMIN = Actor("usr-admin", TENANT, frozenset({"project_admin"}))
PLANNER = Actor("usr-planner", TENANT, frozenset({"planner"}))
PROJECT = "prj-1"


@pytest.fixture()
def service(tmp_path: Path) -> SecurityProfileService:
    connection = sqlite3.connect(tmp_path / "security.sqlite3")
    store = SecurityProfileStore(connection, dialect="sqlite")
    store.initialize(TENANT)
    return SecurityProfileService(store)


# ---------------------------------------------------------------- catalogue
def test_catalogue_matches_the_guide_counts_and_order() -> None:
    # G57530-01 pp. 61-67 document 55 distinct global options; pp. 68-72
    # document 44 distinct project options. The guide repeats five project rows
    # and one global row across its functional groups; the dialogue shows each
    # once, so the catalogue holds the distinct set.
    assert len(GLOBAL_PRIVILEGES) == 55
    assert len(PROJECT_PRIVILEGES) == 44
    assert len({definition.key for definition in GLOBAL_PRIVILEGES}) == 55
    assert len({definition.key for definition in PROJECT_PRIVILEGES}) == 44


def test_catalogue_pages_stay_inside_the_documented_sections() -> None:
    assert all(61 <= d.page <= 67 for d in GLOBAL_PRIVILEGES)
    assert all(68 <= d.page <= 73 for d in PROJECT_PRIVILEGES)


def test_every_catalogue_reference_resolves_inside_its_scope() -> None:
    for definition in (*GLOBAL_PRIVILEGES, *PROJECT_PRIVILEGES):
        for related in (*definition.implies, *definition.requires):
            target = PRIVILEGE_BY_KEY[related]
            assert target.scope == definition.scope, (definition.key, related)
        for related in definition.also_requires:
            assert related in PRIVILEGE_BY_KEY, (definition.key, related)


def test_delete_privileges_pull_their_add_and_edit_pair() -> None:
    # p. 63: "Delete Global Activity Codes ... also selects the 'Add Global
    # Activity Codes' and 'Edit Global Activity Codes' global privileges."
    assert expand(GLOBAL_SCOPE, ["global.delete_global_activity_codes"]) == frozenset(
        {
            "global.delete_global_activity_codes",
            "global.add_global_activity_codes",
            "global.edit_global_activity_codes",
        }
    )
    # p. 65-66: Add/Delete Secure Codes selects Edit, Assign and View. The
    # closure is transitive because Edit itself selects Assign and View.
    assert expand(GLOBAL_SCOPE, ["global.add_delete_secure_codes"]) >= frozenset(
        {
            "global.edit_secure_codes",
            "global.assign_secure_codes",
            "global.view_secure_codes",
        }
    )
    # p. 70: the project-scope activity-code chain.
    assert expand(PROJECT_SCOPE, ["project.delete_project_activity_codes"]) == frozenset(
        {
            "project.delete_project_activity_codes",
            "project.add_project_activity_codes",
            "project.edit_project_activity_codes",
        }
    )


def test_selection_preconditions_are_separate_from_auto_select() -> None:
    # p. 69: "A profile must be assigned the 'Add/Edit/Delete Work Products and
    # Documents' project privilege before you can select this privilege."
    assert missing_prerequisites(
        PROJECT_SCOPE, ["project.add_edit_delete_template_documents"]
    ) == {"project.add_edit_delete_template_documents": ("project.add_edit_delete_documents",)}
    assert (
        missing_prerequisites(
            PROJECT_SCOPE,
            [
                "project.add_edit_delete_template_documents",
                "project.add_edit_delete_documents",
            ],
        )
        == {}
    )
    # p. 69: Store Period Performance needs Add/Edit Activities first.
    assert "project.store_period_performance" in missing_prerequisites(
        PROJECT_SCOPE, ["project.store_period_performance"]
    )


def test_password_and_login_rules_follow_admin_preferences_policy() -> None:
    # p. 58: policy cleared -> 1..20; policy selected -> >=8 with one alpha and
    # one numeric. p. 58: login names 1..255 characters.
    assert password_policy_error("x", policy_enabled=False) is None
    assert password_policy_error("x" * 21, policy_enabled=False) == "PASSWORD_TOO_LONG"
    assert password_policy_error("short1", policy_enabled=True) == "PASSWORD_POLICY_TOO_SHORT"
    assert password_policy_error("12345678", policy_enabled=True) == "PASSWORD_POLICY_NEEDS_ALPHA"
    assert password_policy_error("abcdefgh", policy_enabled=True) == "PASSWORD_POLICY_NEEDS_DIGIT"
    assert password_policy_error("abcdefgh1", policy_enabled=True) is None
    # ch.14 printed p.72 states the same rules from the Admin Preferences side:
    # "a minimum of 8 characters long, including one alpha and one numeric
    # character", "password limitations are not put into effect until this
    # checkbox is marked", and "If this checkbox is not marked, passwords can be
    # up to 20 characters in length". Twenty is the printed original policy, so
    # the ceiling holds on both sides of the flag (D-605).
    assert password_policy_error("a" * 21, policy_enabled=True) == "PASSWORD_POLICY_TOO_LONG"
    assert POLICY_ON_PASSWORD_MAX_LENGTH == POLICY_OFF_PASSWORD_MAX_LENGTH == 20
    assert login_name_error("") == "LOGIN_NAME_REQUIRED"
    assert login_name_error("a" * 256) == "LOGIN_NAME_LENGTH_INVALID"
    assert login_name_error("user.one") is None


def test_module_access_covers_the_product_environments_only() -> None:
    # p. 60 controls whether a user "can attempt to log into" a product. CUBI's
    # products are Engineering and Enterprise; Global Administration is entered
    # by the owner role, never by a grant from this surface.
    assert MODULE_KEYS == ("engineering", "enterprise")


# ------------------------------------------------------------ seeded profiles
def test_seed_ships_the_two_locked_superuser_profiles(service: SecurityProfileService) -> None:
    global_profiles = {p.profile_id: p for p in service.store.list_profiles(TENANT, GLOBAL_SCOPE)}
    project_profiles = {p.profile_id: p for p in service.store.list_profiles(TENANT, PROJECT_SCOPE)}
    admin = global_profiles[SUPERUSER_GLOBAL_PROFILE_ID]
    super_user = project_profiles[SUPERUSER_PROJECT_PROFILE_ID]
    assert admin.is_builtin and super_user.is_builtin
    assert admin.privileges == frozenset(d.key for d in catalogue(GLOBAL_SCOPE))
    assert super_user.privileges == frozenset(d.key for d in catalogue(PROJECT_SCOPE))
    # p. 67 Tip: the default checkbox marks one profile per scope.
    assert [p.profile_id for p in global_profiles.values() if p.is_default] == [
        "sp-global-read-only"
    ]
    assert [p.profile_id for p in project_profiles.values() if p.is_default] == [
        "sp-project-read-only"
    ]
    # The starter set the product owner named must exist as editable profiles.
    names = {p.name for p in global_profiles.values()} | {p.name for p in project_profiles.values()}
    assert {"Admin Superuser", "Project Superuser", "Project Manager", "Resource Manager", "Portfolio Manager"} <= names


@pytest.mark.parametrize(
    "profile_id,scope",
    [
        (SUPERUSER_GLOBAL_PROFILE_ID, GLOBAL_SCOPE),
        (SUPERUSER_PROJECT_PROFILE_ID, PROJECT_SCOPE),
    ],
)
def test_superuser_profiles_refuse_every_mutation(
    service: SecurityProfileService, profile_id: str, scope: str
) -> None:
    with pytest.raises(SecurityProfileError) as edit:
        service.update_profile(
            OWNER, profile_id, expected_revision=1, privileges=[]
        )
    assert edit.value.code == PROFILE_IS_BUILTIN
    with pytest.raises(SecurityProfileError) as rename:
        service.update_profile(OWNER, profile_id, expected_revision=1, name="Changed")
    assert rename.value.code == PROFILE_IS_BUILTIN
    with pytest.raises(SecurityProfileError) as drop:
        service.delete_profile(OWNER, profile_id)
    assert drop.value.code == PROFILE_IS_BUILTIN


def test_superuser_profile_stays_complete_even_if_its_rows_are_tampered(
    service: SecurityProfileService,
) -> None:
    # Invariant 2: the answer does not depend on the grant rows surviving.
    service.store.replace_grants(TENANT, SUPERUSER_GLOBAL_PROFILE_ID, [])
    target = TargetUser("usr-x", TENANT, frozenset({"planner"}))
    service.store.assign_profile(
        tenant_id=TENANT,
        user_id=target.user_id,
        scope=GLOBAL_SCOPE,
        project_id="",
        profile_id=SUPERUSER_GLOBAL_PROFILE_ID,
        actor_id=OWNER.user_id,
        when="2026-12-04T00:00:00+00:00",
    )
    applied = service.effective_privileges(target, GLOBAL_SCOPE)
    assert applied == frozenset(d.key for d in catalogue(GLOBAL_SCOPE))


# ------------------------------------------------------------- profile editing
def test_admin_creates_and_edits_a_profile_with_the_auto_select_closure(
    service: SecurityProfileService,
) -> None:
    created = service.create_profile(
        ADMIN,
        scope=GLOBAL_SCOPE,
        name="Scheduler",
        privileges=["global.delete_resource_codes"],
    )["profile"]
    assert created["is_builtin"] is False
    assert set(created["privileges"]) == {
        "global.delete_resource_codes",
        "global.add_resource_codes",
        "global.edit_resource_codes",
    }
    assert created["editable"] is True
    # Clearing the implied child must clear the parent, not leave a broken row.
    updated = service.update_profile(
        ADMIN,
        created["profile_id"],
        expected_revision=created["revision"],
        privileges=["global.edit_resource_codes"],
    )["profile"]
    assert updated["privileges"] == ["global.edit_resource_codes"]
    assert updated["revision"] == created["revision"] + 1


def test_profile_writes_reject_unknown_privileges_and_stale_revisions(
    service: SecurityProfileService,
) -> None:
    created = service.create_profile(ADMIN, scope=GLOBAL_SCOPE, name="Codes")["profile"]
    with pytest.raises(SecurityProfileError) as unknown:
        service.update_profile(
            ADMIN,
            created["profile_id"],
            expected_revision=created["revision"],
            privileges=["global.teleport"],
        )
    assert unknown.value.code == PRIVILEGE_NOT_IN_CATALOGUE
    assert unknown.value.detail["privileges"] == ["global.teleport"]
    # A successful write advances the revision, so the editor that still holds
    # the earlier one is refused rather than silently overwriting.
    second = service.update_profile(
        ADMIN,
        created["profile_id"],
        expected_revision=created["revision"],
        name="Codes Renamed",
    )["profile"]
    assert second["revision"] == created["revision"] + 1
    with pytest.raises(SecurityProfileError) as stale:
        service.update_profile(
            ADMIN, created["profile_id"], expected_revision=1, name="Stale Editor"
        )
    assert stale.value.code == REVISION_CONFLICT
    assert service.profile(TENANT, created["profile_id"]).name == "Codes Renamed"


def test_profile_names_are_unique_per_scope_and_the_scopes_are_independent(
    service: SecurityProfileService,
) -> None:
    service.create_profile(ADMIN, scope=GLOBAL_SCOPE, name="Duplicate")
    with pytest.raises(SecurityProfileError) as clash:
        service.create_profile(ADMIN, scope=GLOBAL_SCOPE, name="duplicate")
    assert clash.value.code == PROFILE_NAME_DUPLICATE
    # The guide lists the same profile names under both scopes.
    other = service.create_profile(ADMIN, scope=PROJECT_SCOPE, name="Duplicate")
    assert other["profile"]["scope"] == PROJECT_SCOPE


def test_profile_must_be_empty_and_unassigned_before_it_can_be_deleted(
    service: SecurityProfileService,
) -> None:
    default = service.default_profile_id(TENANT, GLOBAL_SCOPE)
    with pytest.raises(SecurityProfileError) as is_default:
        service.delete_profile(ADMIN, default)
    assert is_default.value.code == PROFILE_IS_DEFAULT
    spare = service.create_profile(ADMIN, scope=GLOBAL_SCOPE, name="Spare")["profile"]
    target = TargetUser("usr-used", TENANT, frozenset({"planner"}))
    service.assign_global_profile(ADMIN, target, spare["profile_id"])
    with pytest.raises(SecurityProfileError) as in_use:
        service.delete_profile(ADMIN, spare["profile_id"])
    assert in_use.value.code == PROFILE_IN_USE
    assert in_use.value.detail["users"] == 1
    service.delete_profile(ADMIN, service.create_profile(ADMIN, scope=GLOBAL_SCOPE, name="Unused")["profile"]["profile_id"])


def test_granting_a_privilege_with_an_unmet_prerequisite_is_refused(
    service: SecurityProfileService,
) -> None:
    with pytest.raises(SecurityProfileError) as exc:
        service.create_profile(
            ADMIN,
            scope=PROJECT_SCOPE,
            name="Docs",
            privileges=["project.add_edit_delete_template_documents"],
        )
    assert exc.value.code == PRIVILEGE_PREREQUISITE_MISSING


# ------------------------------------------------------- applied to a user
def test_assigning_a_superuser_profile_is_an_admin_superuser_act(
    service: SecurityProfileService,
) -> None:
    target = TargetUser("usr-plain", TENANT, frozenset({"planner"}))
    with pytest.raises(SecurityProfileError) as exc:
        service.assign_global_profile(ADMIN, target, SUPERUSER_GLOBAL_PROFILE_ID)
    assert exc.value.code == SUPERUSER_PROFILE_REQUIRES_OWNER
    # The Project Superuser half is the assign-procedure Tip on p. 78 and
    # G57535-02 p. 497; p. 60 states the P6-Professional-database variant of the
    # same pair ("Any user with the Add/Edit/Delete Users privilege can apply the
    # Project Superuser profile"), which G57535-02 p. 488 shows is the other
    # database mode. CUBI is the EPPM-shaped case, so p. 78 governs (D-48).
    with pytest.raises(SecurityProfileError) as second:
        service.assign_project_profile(ADMIN, target, SUPERUSER_PROJECT_PROFILE_ID, project_id=PROJECT)
    assert second.value.code == SUPERUSER_PROFILE_REQUIRES_OWNER
    granted = service.assign_global_profile(OWNER, target, SUPERUSER_GLOBAL_PROFILE_ID)
    assert granted["effective_privileges"] == sorted(
        d.key for d in catalogue(GLOBAL_SCOPE)
    )


def test_admin_superuser_ignores_the_missing_project_profile(
    service: SecurityProfileService,
) -> None:
    target = TargetUser("usr-plain", TENANT, frozenset({"planner"}))
    assert service.effective_privileges(target, PROJECT_SCOPE, PROJECT) == frozenset()
    service.assign_global_profile(OWNER, target, SUPERUSER_GLOBAL_PROFILE_ID)
    assert service.effective_privileges(target, PROJECT_SCOPE, PROJECT) == frozenset(
        d.key for d in catalogue(PROJECT_SCOPE)
    )


def test_project_profile_applies_only_to_the_project_it_is_assigned_to(
    service: SecurityProfileService,
) -> None:
    target = TargetUser("usr-plain", TENANT, frozenset({"planner"}))
    profile_id = service.create_profile(
        ADMIN,
        scope=PROJECT_SCOPE,
        name="Progress Only",
        privileges=["project.apply_actuals"],
    )["profile"]["profile_id"]
    service.assign_project_profile(ADMIN, target, profile_id, project_id=PROJECT)
    assert service.effective_privileges(target, PROJECT_SCOPE, PROJECT) == frozenset(
        {"project.apply_actuals"}
    )
    assert service.effective_privileges(target, PROJECT_SCOPE, "prj-2") == frozenset()
    assert service.can(target, "project.apply_actuals", PROJECT) is True
    assert service.can(target, "project.apply_actuals", "prj-2") is False
    # Removing the assignment removes the access; the default project profile
    # is deliberately not a fallback (p. 68).
    service.unassign_project_profile(ADMIN, target, project_id=PROJECT)
    assert service.effective_privileges(target, PROJECT_SCOPE, PROJECT) == frozenset()


def test_unassigned_user_gets_the_default_global_profile(service: SecurityProfileService) -> None:
    target = TargetUser("usr-new", TENANT, frozenset({"planner"}))
    default_id = service.default_profile_id(TENANT, GLOBAL_SCOPE)
    applied = service.effective_privileges(target, GLOBAL_SCOPE)
    assert applied == frozenset(
        expand(GLOBAL_SCOPE, service.store.get_profile(TENANT, default_id).privileges)
    )
    assert applied == frozenset()  # the seeded Read Only default grants nothing


def test_module_access_controls_the_environments(service: SecurityProfileService) -> None:
    target = TargetUser("usr-plain", TENANT, frozenset({"planner"}))
    assert service.effective_module_access(target) == {
        "engineering": False,
        "enterprise": False,
    }
    granted = service.set_module_access(
        ADMIN, target, module_key="engineering", granted=True
    )
    assert granted["module_access"] == {"engineering": True, "enterprise": False}
    revoked = service.set_module_access(
        ADMIN, target, module_key="engineering", granted=False
    )
    assert revoked["module_access"]["engineering"] is False


def test_unknown_module_is_refused(service: SecurityProfileService) -> None:
    target = TargetUser("usr-plain", TENANT, frozenset({"planner"}))
    with pytest.raises(SecurityProfileError) as exc:
        service.set_module_access(ADMIN, target, module_key="visualizer", granted=True)
    assert exc.value.code == "MODULE_UNKNOWN"


# ------------------------------------------------------ GLOBAL_ADMIN invariant
def test_platform_owner_holds_every_privilege_against_any_restriction(
    service: SecurityProfileService,
) -> None:
    owner_user = TargetUser("usr-owner", TENANT, frozenset({"global_admin"}))
    # The owner has no assignment at all, and is nominally given the least
    # powerful profile in the catalogue.
    narrow = service.create_profile(
        ADMIN, scope=GLOBAL_SCOPE, name="Narrow", privileges=["global.view_secure_codes"]
    )["profile"]["profile_id"]
    service.store.assign_profile(
        tenant_id=TENANT,
        user_id=owner_user.user_id,
        scope=GLOBAL_SCOPE,
        project_id="",
        profile_id=narrow,
        actor_id=ADMIN.user_id,
        when="2026-12-04T00:00:00+00:00",
    )
    assert service.effective_privileges(owner_user, GLOBAL_SCOPE) == frozenset(
        d.key for d in catalogue(GLOBAL_SCOPE)
    )
    assert service.effective_privileges(owner_user, PROJECT_SCOPE, PROJECT) == frozenset(
        d.key for d in catalogue(PROJECT_SCOPE)
    )
    assert service.can(owner_user, "global.delete_resources") is True
    assert service.can(owner_user, "project.edit_eps_costs", PROJECT) is True


def test_no_actor_can_change_the_owner_security_state_from_this_surface(
    service: SecurityProfileService,
) -> None:
    owner_user = TargetUser("usr-owner", TENANT, frozenset({"global_admin"}))
    editable = service.create_profile(ADMIN, scope=GLOBAL_SCOPE, name="Editable")[
        "profile"
    ]["profile_id"]
    attempts = (
        lambda: service.assign_global_profile(ADMIN, owner_user, editable),
        lambda: service.assign_project_profile(
            ADMIN, owner_user, SUPERUSER_PROJECT_PROFILE_ID, project_id=PROJECT
        ),
        lambda: service.set_module_access(
            ADMIN, owner_user, module_key="engineering", granted=False
        ),
        lambda: service.unassign_project_profile(ADMIN, owner_user, project_id=PROJECT),
    )
    for attempt in attempts:
        with pytest.raises(SecurityProfileError) as raised:
            attempt()
        assert raised.value.code == GLOBAL_ADMIN_PROTECTED
    # Even the owner actor going through this surface cannot subtract the
    # owner's own grants.
    with pytest.raises(SecurityProfileError) as self_attempt:
        service.set_module_access(OWNER, owner_user, module_key="engineering", granted=False)
    assert self_attempt.value.code == GLOBAL_ADMIN_PROTECTED
    assert service.effective_module_access(owner_user) == {
        "engineering": True,
        "enterprise": True,
    }


def test_owner_keeps_module_access_after_every_write_is_attempted(
    service: SecurityProfileService,
) -> None:
    owner_user = TargetUser("usr-owner", TENANT, frozenset({"global_admin"}))
    for key in MODULE_KEYS:
        with pytest.raises(SecurityProfileError):
            service.set_module_access(OWNER, owner_user, module_key=key, granted=False)
    # The stored rows stay empty, and the effective view is all-open regardless.
    assert service.store.module_access(TENANT, owner_user.user_id) == {}
    assert all(service.effective_module_access(owner_user).values())
    view = service.user_security_view(owner_user, PROJECT)
    assert view["protected"] is True


def test_user_security_view_reports_the_effective_state(
    service: SecurityProfileService,
) -> None:
    target = TargetUser("usr-plain", TENANT, frozenset({"planner"}))
    service.set_module_access(ADMIN, target, module_key="engineering", granted=True)
    service.assign_global_profile(
        ADMIN,
        target,
        service.create_profile(
            ADMIN,
            scope=GLOBAL_SCOPE,
            name="Code Editor",
            privileges=["global.add_project_codes"],
        )["profile"]["profile_id"],
    )
    view = service.user_security_view(target, PROJECT)
    assert view["module_access"] == {"engineering": True, "enterprise": False}
    assert view["global_profile_assigned"] is True
    assert view["effective_privileges"][GLOBAL_SCOPE] == [
        "global.add_project_codes",
        "global.edit_project_codes",
    ]
    assert view["protected"] is False


# ---------------------------------------------------------- tenant isolation
def test_two_tenants_seed_and_edit_independently(tmp_path: Path) -> None:
    """Profile identity is (tenant, profile_id), not a global constant.

    The deployed Preview holds one database for every workspace, so a second
    tenant must be able to carry its own "Project Manager" without colliding
    with, or reading, the first tenant's rows.
    """
    connection = sqlite3.connect(tmp_path / "two-tenants.sqlite3")
    store = SecurityProfileStore(connection, dialect="sqlite")
    store.initialize()
    assert store.ensure_tenant(TENANT) is True
    assert store.ensure_tenant(TENANT) is False, "seeding is idempotent"
    other = "tenant-b"
    assert store.ensure_tenant(other) is True
    service = SecurityProfileService(store)

    tenant_a_admin = Actor("usr-a", TENANT, frozenset({"project_admin"}))
    tenant_b_admin = Actor("usr-b", other, frozenset({"project_admin"}))
    seeded = [p.name for p in store.list_profiles(TENANT, GLOBAL_SCOPE)]
    assert seeded == [
        "Admin Superuser",
        "Portfolio Manager",
        "Project Manager",
        "Read Only",
        "Resource Manager",
    ], f"locked profile first, then alphabetical (p. 61): {seeded}"
    assert [p.name for p in store.list_profiles(other, GLOBAL_SCOPE)] == seeded
    first = service.create_profile(
        tenant_a_admin, scope=GLOBAL_SCOPE, name="Shared Name", privileges=["global.add_project_codes"]
    )["profile"]
    # The same logical name is free in the other tenant.
    second = service.create_profile(
        tenant_b_admin, scope=GLOBAL_SCOPE, name="Shared Name", privileges=["global.view_secure_codes"]
    )["profile"]
    assert first["profile_id"] != second["profile_id"]
    # A tenant may not read, edit or delete another tenant's profile.
    with pytest.raises(SecurityProfileError) as read:
        service.profile(other, first["profile_id"])
    assert read.value.code == PROFILE_NOT_FOUND
    with pytest.raises(SecurityProfileError) as edit:
        service.update_profile(
            tenant_b_admin, first["profile_id"], expected_revision=first["revision"], name="Hijacked"
        )
    assert edit.value.code == PROFILE_NOT_FOUND
    with pytest.raises(SecurityProfileError) as drop:
        service.delete_profile(tenant_b_admin, first["profile_id"])
    assert drop.value.code == PROFILE_NOT_FOUND
    # ... and the original is untouched.
    assert service.profile(TENANT, first["profile_id"]).name == "Shared Name"
    assert [p["name"] for p in service.profiles(other, GLOBAL_SCOPE)["profiles"]] == [
        *seeded,
        "Shared Name",
    ]
