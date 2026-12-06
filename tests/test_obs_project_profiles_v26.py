"""Project profiles keyed on the OBS element (Administration Guide G57530-01 §8).

Guide basis, quoted verbatim.

PDF p. 60, "Security profiles":

    "When connected to a P6 EPPM database: When you assign a project profile to a
     user as defined in P6, you also associate the project profile with an OBS
     element/responsible manager."

    "The user's access privileges, as defined in the project profile, will then
     apply only to those elements of the EPS that are assigned to the OBS
     element/responsible manager you selected."

PDF p. 77, "Assign project profiles (P6 Professional Only)", steps 3-5:

    "Click Assign. Double-click the OBS element/responsible manager whose project
     information you want to allow the user to access, then click Close. Double-click
     the Security Profile field, then select a profile."

PDF p. 78, Note under the same procedure:

    "A user is not required to have a profile for every OBS element. However, unless
     a user's global profile is Admin Superuser, a user cannot access project
     information without a project profile."

G57535-02 pp. 487-488 is the same rule in the product's own words: "Project profiles
are assigned to users based on the OBS hierarchy", "The assigned OBS element determines
the EPS and WBS elements for which the user can access project information", and "Each
project profile is associated with an organizational breakdown structure (OBS) element to
determine which EPS structure elements an individual user can access."

CUBI stored only ``(user, project, profile)``. This suite is the ``(user, OBS element,
profile)`` fact, the access it governs, and the two sentences that bound it - including
the one that keeps an ancestor's row from reaching a child element, recorded as D-49 in
docs/branding/design-system/11-decision-log.md.

Owner invariant (D-44): the platform owner is never restricted by an element ceiling,
and the owner's own row stays untouchable from this window.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.preview.storage import PreviewStore
from construction_pm.p6_obs_repository import (
    P6OBSApplicationService,
    P6OBSNode,
    SQLiteP6OBSRepository,
)
from construction_pm.security_privileges import GLOBAL_SCOPE, PROJECT_SCOPE
from construction_pm.security_profiles import (
    OBS_ELEMENT_NOT_FOUND,
    PROFILE_SCOPE_MISMATCH,
    ERROR_CATEGORY_BY_CODE,
    SUPERUSER_GLOBAL_PROFILE_ID,
    SUPERUSER_PROJECT_PROFILE_ID,
    SUPERUSER_PROFILE_REQUIRES_OWNER,
    GLOBAL_ADMIN_PROTECTED,
    Actor,
    SecurityProfileError,
    SecurityProfileService,
    SecurityProfileStore,
    TargetUser,
)

TENANT = "cubi-preview"
OWNER_ID = "usr-platform-owner"
OWNER = Actor(OWNER_ID, TENANT, frozenset({"global_admin", "project_admin"}))
ADMIN = Actor("usr-plain-admin", TENANT, frozenset({"project_admin"}))
MANAGER_PROFILE = "sp-project-manager-project"
TEAM_PROFILE = "sp-team-member-project"
SCHEDULE_KEY = "project.schedule_projects"
LEVEL_KEY = "project.level_resources"


class Fixture:
    """A preview-shaped database: OBS nodes, projects, profiles, assignments."""

    def __init__(self) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        self.connection = connection
        self.store = SecurityProfileStore(connection, dialect="sqlite")
        self.store.initialize(TENANT)
        PreviewStore(connection)
        self.obs = P6OBSApplicationService(SQLiteP6OBSRepository(connection))
        self.profiles = SecurityProfileService(self.store)

    def element(
        self,
        obs_id: str,
        *,
        name: str,
        parent: str | None = None,
        manager: str = "",
    ) -> None:
        self.obs.save(
            P6OBSNode(
                tenant_id=TENANT,
                obs_id=obs_id,
                parent_obs_id=parent,
                code=obs_id.upper(),
                name=name,
                manager_user_id=manager,
            )
        )

    def project(self, project_id: str, *, obs_id: str = "") -> None:
        self.connection.execute(
            "INSERT INTO preview_project (tenant_id, project_id, name, project_revision,"
            " wbs_json, created_at, obs_id) VALUES (?, ?, ?, 1, '{}', ?, ?)",
            (
                TENANT,
                project_id,
                project_id.title(),
                datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
                obs_id,
            ),
        )
        self.connection.commit()

    def user(self, user_id: str, *, roles=(), global_profile: str | None = None) -> TargetUser:
        if global_profile:
            self.store.assign_profile(
                tenant_id=TENANT,
                user_id=user_id,
                scope=GLOBAL_SCOPE,
                project_id="",
                profile_id=global_profile,
                actor_id=OWNER_ID,
                when="2026-01-01T00:00:00+00:00",
            )
            self.store.commit()
        return TargetUser(user_id, TENANT, frozenset(roles))

    def assign(
        self,
        target: TargetUser,
        profile_id: str,
        *,
        actor: Actor = OWNER,
        project_id: str = "",
        obs_id: str = "",
    ) -> dict:
        return self.profiles.assign_project_profile(
            actor, target, profile_id, project_id=project_id, obs_id=obs_id
        )

    def rows(self, user_id: str) -> list[tuple[str, str, str, str]]:
        return sorted(
            (str(row[0]), str(row[1] or ""), str(row[2] or ""), str(row[3]))
            for row in self.connection.execute(
                "SELECT scope, project_id, obs_id, profile_id FROM user_security_profiles"
                " WHERE user_id = ? AND scope = 'project'",
                (user_id,),
            )
        )

    def at(self, user_id: str) -> list[tuple[str, str]]:
        return sorted(self.store.obs_assignments(TENANT, user_id))


@pytest.fixture()
def world() -> Fixture:
    fixture = Fixture()
    fixture.element("obs-alpha", name="Engineering", manager="usr-alpha-manager")
    fixture.element("obs-beta", name="Construction", manager="usr-beta-manager")
    fixture.element("obs-alpha-child", name="Engineering Field", parent="obs-alpha")
    fixture.project("prj-alpha", obs_id="obs-alpha")
    fixture.project("prj-beta", obs_id="obs-beta")
    fixture.project("prj-child", obs_id="obs-alpha-child")
    fixture.project("prj-loose", obs_id="")
    return fixture


# ---------------------------------------------------------------- the key
def test_a_project_profile_is_keyed_on_the_obs_element(world: Fixture) -> None:
    """p. 60: the profile applies to the elements assigned to that element."""

    target = world.user("usr-planner")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    assert SCHEDULE_KEY in world.profiles.effective_privileges(
        target, PROJECT_SCOPE, "prj-alpha"
    )
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-alpha") is True
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-beta") is False
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-loose") is False


def test_two_elements_for_one_user_are_two_rows(world: Fixture) -> None:
    """p. 78: "A user is not required to have a profile for every OBS element"."""

    target = world.user("usr-multi")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")
    world.assign(target, TEAM_PROFILE, obs_id="obs-beta")

    assert world.at("usr-multi") == [("obs-alpha", MANAGER_PROFILE), ("obs-beta", TEAM_PROFILE)]
    assert len(world.rows("usr-multi")) == 2
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-alpha") is True
    # Team Member holds no project-scheduling privilege, so the second element is
    # genuinely a different grant rather than a wider one.
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-beta") is False


def test_an_ancestors_row_does_not_reach_a_child_element(world: Fixture) -> None:
    """p. 60 "assigned to the OBS element ... you selected", p. 487 "includes".

    The Help states no downward grant, so the assignment governs the element it
    names and not its subtree; this is the boundary D-49 records.
    """

    target = world.user("usr-parent-only")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    assert world.profiles.can(target, SCHEDULE_KEY, "prj-alpha") is True
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-child") is False


def test_the_assignment_reports_the_element_and_the_projects_it_governs(
    world: Fixture,
) -> None:
    """p. 77 steps 4-5: the tab row is the element, then the profile."""

    target = world.user("usr-report")
    payload = world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    assert payload["obs_id"] == "obs-alpha"
    assert payload["obs_element"] == {
        "obs_id": "obs-alpha",
        "name": "Engineering",
        "manager_user_id": "usr-alpha-manager",
        "code": "OBS-ALPHA",
    }
    assert payload["governs_projects"] == ["prj-alpha"]
    assert SCHEDULE_KEY in payload["effective_privileges"]


def test_an_unknown_element_is_refused_and_writes_nothing(world: Fixture) -> None:
    target = world.user("usr-ghost")
    before = world.rows("usr-ghost")

    with pytest.raises(SecurityProfileError) as refused:
        world.assign(target, MANAGER_PROFILE, obs_id="obs-nowhere")

    assert refused.value.code == OBS_ELEMENT_NOT_FOUND
    assert refused.value.detail["obs_id"] == "obs-nowhere"
    assert ERROR_CATEGORY_BY_CODE[OBS_ELEMENT_NOT_FOUND] == "not_found"
    assert world.rows("usr-ghost") == before


def test_exactly_one_key_names_one_row(world: Fixture) -> None:
    """An assignment is either a project row or an element row, never both."""

    target = world.user("usr-two-keys")
    with pytest.raises(SecurityProfileError) as both:
        world.assign(
            target, MANAGER_PROFILE, project_id="prj-alpha", obs_id="obs-alpha"
        )
    with pytest.raises(SecurityProfileError) as neither:
        world.assign(target, MANAGER_PROFILE)

    assert both.value.code == PROFILE_SCOPE_MISMATCH
    assert neither.value.code == PROFILE_SCOPE_MISMATCH
    assert world.rows("usr-two-keys") == []


def test_a_project_row_and_an_element_row_coexist(world: Fixture) -> None:
    """CUBI's narrower per-project grant keeps working beside the Help's key."""

    target = world.user("usr-both-ways")
    world.assign(target, TEAM_PROFILE, project_id="prj-beta")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    assert world.profiles.can(target, SCHEDULE_KEY, "prj-alpha") is True
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-beta") is False
    assert world.rows("usr-both-ways") == [
        ("project", "", "obs-alpha", MANAGER_PROFILE),
        ("project", "prj-beta", "", TEAM_PROFILE),
    ]


def test_removing_one_element_leaves_the_other(world: Fixture) -> None:
    target = world.user("usr-remove")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")
    world.assign(target, TEAM_PROFILE, obs_id="obs-beta")

    world.profiles.unassign_project_profile(
        OWNER, target, project_id="prj-alpha"
    )  # a project row was never the key here, so nothing of the element rows moves
    assert world.at("usr-remove") == [
        ("obs-alpha", MANAGER_PROFILE),
        ("obs-beta", TEAM_PROFILE),
    ]

    world.profiles.unassign_project_profile(OWNER, target, obs_id="obs-alpha")
    assert world.at("usr-remove") == [("obs-beta", TEAM_PROFILE)]
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-alpha") is False


def test_an_admin_superuser_needs_no_project_profile(world: Fixture) -> None:
    """p. 78: "unless a user's global profile is Admin Superuser, a user cannot
    access project information without a project profile"."""

    target = world.user("usr-super", global_profile=SUPERUSER_GLOBAL_PROFILE_ID)

    assert world.rows("usr-super") == []
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-beta") is True
    assert world.profiles.can(target, LEVEL_KEY, "prj-child") is True


def test_applying_project_superuser_through_an_element_follows_d48(
    world: Fixture,
) -> None:
    """The element form changes the key, not the actor rule (p. 60, D-48)."""

    plain = world.user("usr-target-one")
    with pytest.raises(SecurityProfileError) as refused:
        world.assign(plain, SUPERUSER_PROJECT_PROFILE_ID, obs_id="obs-alpha", actor=ADMIN)
    assert refused.value.code == SUPERUSER_PROFILE_REQUIRES_OWNER
    assert world.rows("usr-target-one") == []

    superuser = world.user(
        "usr-admin-superuser",
        roles=("project_admin",),
        global_profile=SUPERUSER_GLOBAL_PROFILE_ID,
    )
    super_actor = Actor("usr-admin-superuser", TENANT, frozenset({"project_admin"}))
    assert world.profiles.actor_is_admin_superuser(super_actor) is True
    target = world.user("usr-target-two")
    payload = world.assign(
        target, SUPERUSER_PROJECT_PROFILE_ID, obs_id="obs-alpha", actor=super_actor
    )
    assert payload["profile"]["profile_id"] == SUPERUSER_PROJECT_PROFILE_ID
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-alpha") is True


def test_the_owner_is_not_restricted_by_an_element_ceiling(world: Fixture) -> None:
    """D-44: no OBS row, ceiling or profile can subtract the owner's access."""

    owner = TargetUser(OWNER_ID, TENANT, frozenset({"global_admin", "project_admin"}))
    assert world.profiles.can(owner, SCHEDULE_KEY, "prj-loose") is True
    assert world.profiles.can(owner, SCHEDULE_KEY, "prj-child") is True

    # And the owner's own row is still untouchable from this window.
    with pytest.raises(SecurityProfileError) as protected:
        world.assign(owner, MANAGER_PROFILE, obs_id="obs-alpha")
    assert protected.value.code == GLOBAL_ADMIN_PROTECTED


def test_a_database_without_the_obs_key_converges_and_keeps_its_rows() -> None:
    """The shipped key cannot hold two elements, so a repair is part of the rule."""

    connection = sqlite3.connect(":memory:")
    connection.executescript(
        """
        CREATE TABLE user_security_profiles (
            tenant_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            scope TEXT NOT NULL,
            project_id TEXT NOT NULL DEFAULT '',
            profile_id TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            updated_by TEXT NOT NULL,
            PRIMARY KEY (tenant_id, user_id, scope, project_id)
        );
        INSERT INTO user_security_profiles (tenant_id, user_id, scope, project_id,
            profile_id, updated_at, updated_by)
            VALUES ('cubi-preview', 'usr-legacy', 'project', 'prj-alpha',
                'sp-project-manager-project', '2026-01-01', 'usr-legacy');
        """
    )
    connection.commit()
    store = SecurityProfileStore(connection, dialect="sqlite")
    store.initialize(TENANT)

    keyed = [
        column[1]
        for column in connection.execute("PRAGMA table_info(user_security_profiles)")
        if int(column[5] or 0)
    ]
    assert keyed == ["tenant_id", "user_id", "scope", "project_id", "obs_id"]
    assert store.assignments(TENANT, "usr-legacy") == [
        ("project", "prj-alpha", MANAGER_PROFILE)
    ]
    # The row that used to be the only project-scoped one no longer blocks a
    # second, element-keyed assignment for the same user.
    store.assign_profile(
        tenant_id=TENANT,
        user_id="usr-legacy",
        scope=PROJECT_SCOPE,
        project_id="",
        profile_id=TEAM_PROFILE,
        actor_id=OWNER_ID,
        when="2026-01-02T00:00:00+00:00",
        obs_id="obs-beta",
    )
    connection.commit()
    assert store.obs_profile(TENANT, "usr-legacy", "obs-beta") == TEAM_PROFILE
    assert len(store.assignments(TENANT, "usr-legacy")) == 1

    # And initialize is idempotent: a second pass repairs nothing.
    store.initialize(TENANT)
    assert store.assignments(TENANT, "usr-legacy") == [
        ("project", "prj-alpha", MANAGER_PROFILE)
    ]
    assert store.obs_profile(TENANT, "usr-legacy", "obs-beta") == TEAM_PROFILE


def test_the_view_lists_the_element_rows_of_the_project_access_tab(
    world: Fixture,
) -> None:
    target = world.user("usr-view")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    view = world.profiles.user_security_view(target, "prj-alpha")
    assert [row["obs_id"] for row in view["obs_project_profiles"]] == ["obs-alpha"]
    assert view["obs_project_profiles"][0]["obs_element"]["name"] == "Engineering"
    assert SCHEDULE_KEY in view["effective_privileges"][PROJECT_SCOPE]
