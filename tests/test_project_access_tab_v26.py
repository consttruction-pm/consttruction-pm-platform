"""The Project Access tab of the Users window (Administration Guide G57530-01 pp. 73-78).

Guide basis, quoted verbatim.

PDF p. 59, "Setting up user security", step 5:

    "On the Project Access tab, click Assign to assign the user to an OBS element
     (responsible manager), then select an existing project security profile."

PDF p. 75, "Users window - Project Access tab", step 4:

    "To change a project profile, click the Project Access tab. To remove the user's
     current access to project information associated with a specific responsible
     manager, select the manager, then click Remove. To grant the user access to
     project information associated with a specific responsible manager, click
     Assign. Double-click the OBS element to which you want to grant access, then
     click Close. To change the user's security profile for a project, double-click
     the security profile you want to change, then select a new project profile."

PDF p. 77, "Assign project profiles (P6 Professional Only)", steps 3-5:

    "Click Assign. Double-click the OBS element/responsible manager whose project
     information you want to allow the user to access, then click Close. Double-click
     the Security Profile field, then select a profile."

PDF p. 78, Note under the same procedure:

    "A user is not required to have a profile for every OBS element. However, unless
     a user's global profile is Admin Superuser, a user cannot access project
     information without a project profile."

PDF p. 73, Tip:

    "To allow read-write privileges for all aspects of a project, you can assign a
     user to a project's root OBS element and then apply the Project Superuser
     profile to the project/OBS assignment." ... "A project profile, Project
     Superuser, automatically gives a user all of the above privileges for each
     project, according to the specified OBS element."

PDF p. 61: assigning the Admin Superuser global profile gives "complete access to all
global information and all projects".

PDF p. 84, Chapter 10, is the downstream consequence the tab exists for: "The
EPS-level activity codes that a user has access to is based on their project access",
"The EPS levels the user can access is based on the OBS selected", and "Activity access
is based on the OBS security settings."

So the tab is a set of ``(OBS element, project profile)`` rows labelled by that
element's responsible manager, and this suite fixes what CUBI answers for it: the row
key, the manager, the profile, the projects the element governs (D-49's exact-element
boundary), the access conclusion p. 78 states, and the elements still free for the
Assign button. Two divergences are recorded rather than invented: the guide never says
what a row whose element was deleted should show (D-52), and CUBI also carries narrower
per-project grants beside the element rows (:file:`tests/test_obs_project_profiles_v26.py`).

Owner invariant (D-44): the platform owner is never restricted by a missing row.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.identity_session import SQLiteIdentityStore
from construction_pm.p6_obs_repository import (
    P6OBSApplicationService,
    P6OBSNode,
    SQLiteP6OBSRepository,
)
from construction_pm.preview.storage import PreviewStore
from construction_pm.security_privileges import GLOBAL_SCOPE
from construction_pm.security_profiles import (
    SUPERUSER_GLOBAL_PROFILE_ID,
    SUPERUSER_PROJECT_PROFILE_ID,
    Actor,
    SecurityProfileService,
    SecurityProfileStore,
    TargetUser,
)

TENANT = "cubi-preview"
OWNER_ID = "usr-platform-owner"
OWNER = Actor(OWNER_ID, TENANT, frozenset({"global_admin", "project_admin"}))
MANAGER_PROFILE = "sp-project-manager-project"
TEAM_PROFILE = "sp-team-member-project"
SCHEDULE_KEY = "project.schedule_projects"
LEVEL_KEY = "project.level_resources"

# Three elements, one of them a child, and four projects: one per element, one with
# no element at all. The child is what tells "the element you selected" (p. 60) apart
# from its subtree, which is the boundary D-49 records.
ELEMENTS = (
    ("obs-alpha", "Engineering", None, "usr-alpha-manager"),
    ("obs-beta", "Construction", None, "usr-beta-manager"),
    ("obs-alpha-child", "Engineering Field", "obs-alpha", ""),
)
PROJECTS = (
    ("prj-alpha", "obs-alpha"),
    ("prj-beta", "obs-beta"),
    ("prj-child", "obs-alpha-child"),
    ("prj-loose", ""),
)


class Fixture:
    """A preview-shaped database: OBS elements, projects, accounts, profiles."""

    def __init__(self, *, with_obs: bool = True, with_accounts: bool = True) -> None:
        connection = sqlite3.connect(":memory:")
        connection.row_factory = sqlite3.Row
        self.connection = connection
        if with_accounts:
            SQLiteIdentityStore(connection).initialize()
            for user_id, personal in (
                ("usr-alpha-manager", "Ali Rezaei"),
                ("usr-beta-manager", "Sara Haddad"),
            ):
                self.account(user_id, personal_name=personal)
        self.store = SecurityProfileStore(connection, dialect="sqlite")
        self.store.initialize(TENANT)
        PreviewStore(connection)
        self.obs = (
            P6OBSApplicationService(SQLiteP6OBSRepository(connection))
            if with_obs
            else None
        )
        self.profiles = SecurityProfileService(self.store)

    def account(self, user_id: str, *, personal_name: str) -> None:
        self.connection.execute(
            "INSERT INTO identity_users (user_id, tenant_id, email, display_name,"
            " roles_json, password_hash, created_at, password_changed_at)"
            " VALUES (?, ?, ?, ?, '[]', 'never-used',"
            " '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')",
            (user_id, TENANT, f"{user_id}@example.com", personal_name),
        )
        self.connection.commit()

    def element(
        self,
        obs_id: str,
        *,
        name: str,
        parent: str | None = None,
        manager: str = "",
    ) -> None:
        assert self.obs is not None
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

    def project(
        self, project_id: str, *, obs_id: str = "", manager_label: str = ""
    ) -> None:
        self.connection.execute(
            "INSERT INTO preview_project (tenant_id, project_id, name, project_revision,"
            " wbs_json, created_at, obs_id, obs_responsible_manager)"
            " VALUES (?, ?, ?, 1, '{}', ?, ?, ?)",
            (
                TENANT,
                project_id,
                project_id.title(),
                datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat(),
                obs_id,
                manager_label,
            ),
        )
        self.connection.commit()

    def user(
        self, user_id: str, *, roles=(), global_profile: str | None = None
    ) -> TargetUser:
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
            self.connection.commit()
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

    def tab(self, target: TargetUser) -> dict:
        return self.profiles.project_access(target)


@pytest.fixture()
def world() -> Fixture:
    fixture = Fixture()
    for obs_id, name, parent, manager in ELEMENTS:
        fixture.element(obs_id, name=name, parent=parent, manager=manager)
    for project_id, obs_id in PROJECTS:
        fixture.project(project_id, obs_id=obs_id)
    return fixture


# ------------------------------------------------------------------ the row
def test_a_row_is_the_element_its_manager_and_its_profile(world: Fixture) -> None:
    """p. 59 step 5 / p. 75 step 4: assign the element, then the profile."""

    target = world.user("usr-planner")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    tab = world.tab(target)
    assert [row["obs_id"] for row in tab["rows"]] == ["obs-alpha"]
    row = tab["rows"][0]
    assert row["element"]["name"] == "Engineering"
    assert row["page"] == 75
    assert row["element_missing"] is False
    # The tab labels the row with the responsible manager (p. 75: "select the
    # manager, then click Remove"), which is the element's own manager.
    assert row["responsible_manager"] == {
        "user_id": "usr-alpha-manager",
        "personal_name": "Ali Rezaei",
    }
    assert row["profile"]["profile_id"] == MANAGER_PROFILE
    assert row["profile"]["name"]
    # Only the two Superuser profiles are built in ("You cannot edit the Admin
    # Superuser security profile", p. 61); an ordinary matrix is an editable row, and
    # the tab says so rather than implying it is fixed.
    assert row["profile"]["is_builtin"] is False
    assert row["profile"]["is_project_superuser"] is False
    assert tab["global_profile_id"]


def test_the_row_carries_the_projects_the_element_governs_by_name(
    world: Fixture,
) -> None:
    """p. 60: the privileges apply to the elements "assigned to the OBS element".

    The projects ride along because the tab is read as a scope, not as a pair of
    ids, and p. 75 shows them as the thing the user opens.
    """

    target = world.user("usr-scope")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-beta")

    row = world.tab(target)["rows"][0]
    assert row["governs_projects"] == [{"project_id": "prj-beta", "name": "Prj-Beta"}]


def test_an_ancestors_row_governs_its_own_element_only(world: Fixture) -> None:
    """D-49: p. 60 names "the OBS element/responsible manager you selected"."""

    target = world.user("usr-parent-only")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    tab = world.tab(target)
    row = tab["rows"][0]
    assert [item["project_id"] for item in row["governs_projects"]] == ["prj-alpha"]
    assert "prj-child" not in tab["access"]["accessible_projects"]


def test_two_elements_are_two_rows_each_with_its_own_profile(world: Fixture) -> None:
    """p. 78: "A user is not required to have a profile for every OBS element"."""

    target = world.user("usr-multi")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")
    world.assign(target, TEAM_PROFILE, obs_id="obs-beta")

    tab = world.tab(target)
    assert [(row["obs_id"], row["profile"]["profile_id"]) for row in tab["rows"]] == [
        ("obs-alpha", MANAGER_PROFILE),
        ("obs-beta", TEAM_PROFILE),
    ]
    assert tab["access"]["mode"] == "project-profiles"
    assert tab["access"]["accessible_projects"] == ["prj-alpha", "prj-beta"]


def test_the_manager_is_the_element_reference_not_the_project_label(
    world: Fixture,
) -> None:
    """CUBI keeps two OBS fields: the element reference and a free-text label.

    ``preview_project.obs_responsible_manager`` is a label the project stores while no
    element reference exists (application/project_lifecycle.py,
    ``normalize_project_obs_responsible_manager``); ``obs_id`` is the element. p. 60
    keys the grant on the element, so the row is keyed there and the manager is the
    element's manager, whatever the label says.
    """

    world.connection.execute(
        "UPDATE preview_project SET obs_responsible_manager = 'Someone Else'"
        " WHERE project_id = 'prj-alpha'"
    )
    world.connection.commit()
    target = world.user("usr-labels")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    row = world.tab(target)["rows"][0]
    # The label the project carries is not the manager the tab prints: p. 60 keys the
    # grant on the element, so the row is labelled by that element's manager account.
    assert row["responsible_manager"] == {
        "user_id": "usr-alpha-manager",
        "personal_name": "Ali Rezaei",
    }
    assert "Someone Else" not in str(row)
    assert row["governs_projects"][0]["project_id"] == "prj-alpha"


# ------------------------------------------------------------------- access
def test_cubis_per_project_rows_are_listed_beside_the_element_rows(
    world: Fixture,
) -> None:
    """The narrower grant is the same tab answer, kept visible, not merged."""

    target = world.user("usr-both-ways")
    world.assign(target, TEAM_PROFILE, project_id="prj-beta")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    tab = world.tab(target)
    assert tab["project_rows"] == [
        {"project_id": "prj-beta", "name": "Prj-Beta", "profile_id": TEAM_PROFILE}
    ]
    assert [row["obs_id"] for row in tab["rows"]] == ["obs-alpha"]
    assert tab["access"]["accessible_projects"] == ["prj-alpha", "prj-beta"]


def test_no_row_means_no_project_information(world: Fixture) -> None:
    """p. 78: "a user cannot access project information without a project profile"."""

    target = world.user("usr-unassigned")

    tab = world.tab(target)
    assert tab["rows"] == []
    assert tab["project_rows"] == []
    assert tab["access"] == {
        "mode": "no-project-profile",
        "reason": "no-assigned-row",
        "help_page": 78,
        "decision": "",
        "all_projects": False,
        "accessible_projects": [],
        "project_count": 0,
    }
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-alpha") is False


def test_an_admin_superuser_needs_no_row_at_all(world: Fixture) -> None:
    """p. 78's exception, and p. 61: "complete access to ... all projects"."""

    target = world.user("usr-super", global_profile=SUPERUSER_GLOBAL_PROFILE_ID)

    tab = world.tab(target)
    assert tab["rows"] == []
    assert tab["access"]["mode"] == "all-projects"
    assert tab["access"]["reason"] == "admin-superuser"
    assert tab["access"]["help_page"] == 78
    assert tab["access"]["accessible_projects"] == [
        "prj-alpha",
        "prj-beta",
        "prj-child",
        "prj-loose",
    ]
    assert tab["access"]["project_count"] == len(PROJECTS)
    # The conclusion matches what the gate actually grants.
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-loose") is True
    assert world.profiles.can(target, LEVEL_KEY, "prj-child") is True


def test_the_owner_is_not_restricted_by_a_missing_row(world: Fixture) -> None:
    """D-44: no stored ceiling or empty tab subtracts the platform owner."""

    owner = TargetUser(OWNER_ID, TENANT, frozenset({"global_admin", "project_admin"}))

    tab = world.tab(owner)
    assert tab["access"]["mode"] == "all-projects"
    assert tab["access"]["reason"] == "platform-owner"
    assert tab["access"]["accessible_projects"] == [
        project_id for project_id, _obs in PROJECTS
    ]
    # And the owner outranks an account that does hold a partial row.
    partial = world.user("usr-partial")
    world.assign(partial, MANAGER_PROFILE, obs_id="obs-alpha")
    assert len(world.tab(partial)["access"]["accessible_projects"]) < len(
        tab["access"]["accessible_projects"]
    )


def test_a_project_superuser_row_is_recognised_as_such(world: Fixture) -> None:
    """p. 73: the Project Superuser profile is applied to the project/OBS assignment."""

    target = world.user("usr-root-admin")
    world.assign(target, SUPERUSER_PROJECT_PROFILE_ID, obs_id="obs-alpha")

    row = world.tab(target)["rows"][0]
    assert row["profile"]["is_project_superuser"] is True
    assert row["profile"]["is_builtin"] is True
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-alpha") is True
    assert world.profiles.can(target, LEVEL_KEY, "prj-alpha") is True


# ------------------------------------------------------- the Assign button
def test_the_assign_list_offers_the_elements_without_a_row(world: Fixture) -> None:
    """p. 77 step 4 opens the element structure; p. 78 leaves elements unfilled."""

    target = world.user("usr-picker")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    tab = world.tab(target)
    assert tab["elements_without_a_row"] == [
        {"obs_id": "obs-alpha-child", "name": "Engineering Field"},
        {"obs_id": "obs-beta", "name": "Construction"},
    ]

    world.assign(target, TEAM_PROFILE, obs_id="obs-beta")
    assert [
        item["obs_id"] for item in world.tab(target)["elements_without_a_row"]
    ] == ["obs-alpha-child"]

    for obs_id in ("obs-alpha-child",):
        world.assign(target, TEAM_PROFILE, obs_id=obs_id)
    assert world.tab(target)["elements_without_a_row"] == []


def test_a_row_outlives_a_deleted_element_and_is_flagged(world: Fixture) -> None:
    """pp. 59/75/77 never say what the tab shows once the element is deleted (D-52).

    CUBI reports the stored row and flags it, and keeps the projects that still name
    the id, because that is what the gate itself grants - the tab would otherwise
    contradict :meth:`SecurityProfileService.can`. Remove still acts on the key, so the
    row is escapable rather than stuck.
    """

    target = world.user("usr-stale")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-beta")
    world.connection.execute(
        "DELETE FROM p6_obs_node WHERE tenant_id = ? AND obs_id = 'obs-beta'", (TENANT,)
    )
    world.connection.commit()

    tab = world.tab(target)
    row = tab["rows"][0]
    assert row["element_missing"] is True
    assert row["element"] == {
        "obs_id": "obs-beta",
        "name": "",
        "manager_user_id": "",
        "code": "",
    }
    assert row["responsible_manager"] == {"user_id": "", "personal_name": ""}
    assert [item["project_id"] for item in row["governs_projects"]] == ["prj-beta"]
    assert tab["access"]["mode"] == "project-profiles"
    assert tab["access"]["accessible_projects"] == ["prj-beta"]
    # The tab and the gate agree on the stale row.
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-beta") is True

    world.profiles.unassign_project_profile(OWNER, target, obs_id="obs-beta")
    after = world.tab(target)
    assert after["rows"] == []
    assert after["access"]["mode"] == "no-project-profile"
    assert world.profiles.can(target, SCHEDULE_KEY, "prj-beta") is False


def test_assigning_an_unknown_element_writes_no_row(world: Fixture) -> None:
    """The Assign dialog can only double-click a real element (p. 77 step 4)."""

    target = world.user("usr-ghost")
    with pytest.raises(Exception) as refused:
        world.assign(target, MANAGER_PROFILE, obs_id="obs-never-created")

    assert getattr(refused.value, "code", "") == "OBS_ELEMENT_NOT_FOUND"
    tab = world.tab(target)
    assert tab["rows"] == []
    assert tab["access"]["mode"] == "no-project-profile"


# ------------------------------------------------------- tolerance
def test_a_database_without_accounts_or_an_obs_table_still_answers_the_tab() -> None:
    """Preview and older deployments may hold neither ``identity_users`` nor OBS."""

    fixture = Fixture(with_obs=False, with_accounts=False)
    target = fixture.user("usr-legacy")
    fixture.store.assign_profile(
        tenant_id=TENANT,
        user_id="usr-legacy",
        scope="project",
        project_id="",
        profile_id=MANAGER_PROFILE,
        actor_id=OWNER_ID,
        when="2026-01-01T00:00:00+00:00",
        obs_id="obs-legacy",
    )
    fixture.connection.commit()

    tab = fixture.tab(target)
    row = tab["rows"][0]
    assert row["obs_id"] == "obs-legacy"
    assert row["element_missing"] is False
    assert row["responsible_manager"] == {"user_id": "", "personal_name": ""}
    assert row["profile"]["profile_id"] == MANAGER_PROFILE
    assert tab["elements_without_a_row"] == []
    assert tab["access"]["mode"] == "project-profiles"


def test_a_projectless_tenant_reports_no_accessible_projects_but_keeps_rows(
    world: Fixture,
) -> None:
    world.connection.execute("DELETE FROM preview_project")
    world.connection.commit()
    target = world.user("usr-no-projects")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")

    tab = world.tab(target)
    assert [row["obs_id"] for row in tab["rows"]] == ["obs-alpha"]
    assert tab["rows"][0]["governs_projects"] == []
    assert tab["access"]["mode"] == "project-profiles"
    assert tab["access"]["accessible_projects"] == []

    superuser = world.user("usr-super-empty", global_profile=SUPERUSER_GLOBAL_PROFILE_ID)
    assert world.tab(superuser)["access"]["accessible_projects"] == []


# --------------------------- the same answer, asked one project at a time (p. 84)
def test_the_per_project_answer_agrees_with_the_tabs_summary(world: Fixture) -> None:
    """p. 84: "... is based on their project access", so one question, not two.

    The tab lists the accessible projects; a request asks about one of them. Both go
    through :meth:`SecurityProfileService.assigned_profile_ids`, and this is the test
    that keeps them saying the same thing - if the summary ever counts a project the
    single answer refuses, the Administration window would be advertising access the
    gate withholds.
    """

    target = world.user("usr-agree")
    world.assign(target, MANAGER_PROFILE, obs_id="obs-alpha")
    tab = world.tab(target)
    accessible = tab["access"]["accessible_projects"]

    answers = {
        project_id: world.profiles.project_access_for(target, project_id)
        for project_id, _obs in PROJECTS
    }
    assert [pid for pid, answer in answers.items() if answer["granted"]] == accessible
    assert answers["prj-alpha"]["reason"] == "assigned-rows"
    assert answers["prj-alpha"]["help_page"] == 60
    assert answers["prj-alpha"]["profile_ids"] == [MANAGER_PROFILE]
    for project_id in ("prj-beta", "prj-child", "prj-loose"):
        assert answers[project_id] == {
            "granted": False,
            "project_id": project_id,
            "mode": "no-project-profile",
            "reason": "no-assigned-row",
            "help_page": 78,
            "decision": "",
            "profile_ids": [],
        }, project_id


def test_an_admin_superuser_is_granted_every_project_without_a_row(world: Fixture) -> None:
    """p. 78: "unless a user's global profile is Admin Superuser ..."; p. 61: "all projects"."""

    target = world.user("usr-super-tab", global_profile=SUPERUSER_GLOBAL_PROFILE_ID)
    assert world.tab(target)["rows"] == []
    for project_id, _obs in PROJECTS:
        answer = world.profiles.project_access_for(target, project_id)
        assert answer["granted"] is True, project_id
        assert answer["reason"] == "admin-superuser"
        assert answer["mode"] == "all-projects"
        assert answer["help_page"] == 78


def test_the_owner_is_granted_a_project_no_row_covers(world: Fixture) -> None:
    """D-44, and the reason it carries no page: no page states the exemption."""

    owner = TargetUser(OWNER_ID, TENANT, frozenset({"global_admin", "project_admin"}))
    answer = world.profiles.project_access_for(owner, "prj-loose")
    assert answer == {
        "granted": True,
        "project_id": "prj-loose",
        "mode": "all-projects",
        "reason": "platform-owner",
        "help_page": 0,
        "decision": "D-44",
        "profile_ids": [],
    }
    assert world.tab(owner)["access"]["decision"] == "D-44"


def test_a_project_row_is_enough_and_a_row_for_another_element_is_not(
    world: Fixture,
) -> None:
    """CUBI's narrower grant keeps working; an unrelated element row opens nothing."""

    narrow = world.user("usr-narrow")
    world.profiles.assign_project_profile(
        OWNER, narrow, TEAM_PROFILE, project_id="prj-beta"
    )
    assert world.profiles.project_access_for(narrow, "prj-beta")["granted"] is True
    assert world.profiles.project_access_for(narrow, "prj-alpha")["granted"] is False

    other = world.user("usr-other-element")
    world.assign(other, MANAGER_PROFILE, obs_id="obs-beta")
    assert world.profiles.project_access_for(other, "prj-beta")["granted"] is True
    assert world.profiles.project_access_for(other, "prj-alpha")["granted"] is False
    # The exact-element boundary of D-49 holds on this answer too.
    assert world.profiles.project_access_for(other, "prj-child")["granted"] is False


def test_an_account_the_window_never_touched_has_no_rows_to_answer(world: Fixture) -> None:
    """What the gate's legacy bridge turns on: a row in any shape counts (p. 74)."""

    fresh = world.user("usr-untouched")
    assert world.profiles.has_assigned_profiles(fresh) is False

    global_only = world.user("usr-default", global_profile=SUPERUSER_GLOBAL_PROFILE_ID)
    assert world.profiles.has_assigned_profiles(global_only) is True

    element_only = world.user("usr-element-only")
    world.assign(element_only, TEAM_PROFILE, obs_id="obs-alpha")
    assert world.profiles.has_assigned_profiles(element_only) is True
    assert world.store.assignments(TENANT, "usr-element-only") == []
