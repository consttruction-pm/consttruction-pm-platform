"""The platform owner holds the project administrator role in every project.

The session service issues ``global_admin`` to the account owner. The owner is
not a project membership, but the authorization policy and the project
lifecycle repository together give it the effective ``planner`` +
``project_admin`` roles of every project in its tenant. Ordinary sessions keep
their issued roles and their membership scope unchanged.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    Permission,
    default_project_policy,
    effective_project_roles,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleError,
    ProjectLifecycleService,
    ProjectSummary,
)

NOW = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
TENANT = "tenant-a"
PROJECT = "project-a"


class SessionRepository:
    def __init__(self, session: AuthenticatedSession) -> None:
        self.session = session

    def get(self, session_id: str):
        return self.session if session_id == self.session.session_id else None


class ProjectRepository:
    """Membership-scoped repository with the platform-owner read bypass."""

    def __init__(self) -> None:
        self.projects = {
            (TENANT, PROJECT): ProjectSummary(PROJECT, TENANT, "Project A", 7),
            (TENANT, "project-b"): ProjectSummary("project-b", TENANT, "Project B", 0),
        }
        self.memberships: dict[tuple[str, str], set[str]] = {}

    def add_member(self, project_id: str, user_id: str) -> None:
        self.memberships.setdefault((TENANT, project_id), set()).add(user_id)

    def is_member(self, project_id: str, user_id: str) -> bool:
        return user_id in self.memberships.get((TENANT, project_id), set())

    def list_for_user(self, tenant_id, user_id):
        return tuple(
            project
            for (tenant, project_id), project in self.projects.items()
            if tenant == tenant_id and self.is_member(project_id, user_id)
        )

    def get_for_user(self, tenant_id, project_id, user_id):
        if not self.is_member(project_id, user_id):
            return None
        return self.projects.get((tenant_id, project_id))

    def list_for_platform_owner(self, tenant_id):
        return tuple(
            project
            for (tenant, _), project in self.projects.items()
            if tenant == tenant_id
        )

    def get_for_platform_owner(self, tenant_id, project_id):
        return self.projects.get((tenant_id, project_id))

    def list_shared_reference_for_user(self, tenant_id):
        return ()

    def is_shared_reference_project(self, tenant_id, project_id):
        return False

    def _replace(self, project_id: str, **changes) -> ProjectSummary:
        current = self.projects[(TENANT, project_id)]
        updated = ProjectSummary(
            current.project_id,
            current.tenant_id,
            changes.get("name", current.name),
            current.revision,
            description=changes.get("description", current.description),
            start_date=changes.get("start_date", current.start_date),
            date_system=changes.get("date_system", current.date_system),
            primary_calendar_id=changes.get(
                "primary_calendar_id", current.primary_calendar_id
            ),
            settings_revision=current.settings_revision + 1,
            status=changes.get("status", current.status),
            checkout_state=changes.get("checkout_state", current.checkout_state),
            checked_out_by=changes.get("checked_out_by", current.checked_out_by),
        )
        self.projects[(TENANT, project_id)] = updated
        return updated

    def update_for_user(
        self, tenant_id, user_id, project_id, *, expected_revision, name,
        description="", start_date=None, date_system="gregorian",
        primary_calendar_id=None, business_domain=None, obs_responsible_manager=None,
        website_url=None, default_activity_type=None, default_percent_complete_type=None,
        default_duration_type=None, default_cost_account_id=None, obs_id=None,
        activity_id_prefix=None, activity_id_suffix=None, activity_id_increment=None,
        increment_activity_id=None, platform_owner=False,
    ):
        if not platform_owner and not self.is_member(project_id, user_id):
            return None
        current = self.projects[(tenant_id, project_id)]
        if current.settings_revision != expected_revision:
            return None
        return self._replace(project_id, name=name, description=description,
                             start_date=start_date, date_system=date_system,
                             primary_calendar_id=primary_calendar_id)

    def set_status_for_user(
        self, tenant_id, user_id, project_id, *, status, expected_revision,
        actor_user_id, recorded_at, platform_owner=False,
    ):
        if not platform_owner and not self.is_member(project_id, user_id):
            return None
        current = self.projects[(tenant_id, project_id)]
        if current.settings_revision != expected_revision:
            return None
        return self._replace(project_id, status=status)

    def set_checkout_for_user(
        self, tenant_id, user_id, project_id, *, checked_out, expected_revision,
        actor_user_id, changed_at, platform_owner=False,
    ):
        if not platform_owner and not self.is_member(project_id, user_id):
            return None
        current = self.projects[(tenant_id, project_id)]
        if current.settings_revision != expected_revision:
            return None
        return self._replace(
            project_id,
            checkout_state="checked_out" if checked_out else "checked_in",
            checked_out_by=actor_user_id if checked_out else "",
        )

    def status_history_for_user(self, tenant_id, project_id, user_id, *, platform_owner=False):
        if not platform_owner and not self.is_member(project_id, user_id):
            return ()
        return ()

    def defaults_history_for_user(self, tenant_id, project_id, user_id, *, platform_owner=False):
        if not platform_owner and not self.is_member(project_id, user_id):
            return ()
        return ()


def _session(roles: set[str], user_id: str = "user-1") -> AuthenticatedSession:
    return AuthenticatedSession(
        session_id="session-1",
        user_id=user_id,
        tenant_id=TENANT,
        roles=frozenset(roles),
        expires_at=NOW + timedelta(hours=1),
    )


def _service(session: AuthenticatedSession):
    repo = ProjectRepository()
    service = ProjectLifecycleService(
        SessionRepository(session), repo, default_project_policy()
    )
    return service, repo


def test_platform_owner_roles_are_the_project_admin_pair() -> None:
    assert effective_project_roles(frozenset({"global_admin"})) == frozenset(
        {"global_admin", "planner", "project_admin"}
    )
    assert effective_project_roles(frozenset({"viewer"})) == frozenset({"viewer"})


def test_policy_grants_the_owner_every_permission_without_widening_other_roles() -> None:
    policy = default_project_policy()

    def allowed(roles: set[str], permission: Permission) -> bool:
        return policy.is_allowed(
            AuthorizationContext(
                tenant_id=TENANT,
                project_id=PROJECT,
                user_id="user-1",
                roles=frozenset(roles),
            ),
            permission,
        )

    for permission in Permission:
        assert allowed({"global_admin"}, permission) is True
    assert allowed({"planner"}, Permission.PROJECT_WRITE) is True
    assert allowed({"planner"}, Permission.PROJECT_ADMIN) is False
    assert allowed({"viewer"}, Permission.PROJECT_WRITE) is False
    assert allowed(set(), Permission.PROJECT_READ) is False


def test_owner_opens_and_writes_a_project_without_a_membership_row() -> None:
    service, repo = _service(_session({"global_admin"}))

    context = service.open_project("session-1", PROJECT, now=NOW)
    assert context.project_id == PROJECT

    authorized = service.authorize_project(
        "session-1", PROJECT, Permission.PROJECT_WRITE, now=NOW
    )
    assert authorized.project_id == PROJECT
    assert repo.is_member(PROJECT, "user-1") is False

    updated = service.update_project(
        "session-1", PROJECT, name="Renamed by owner", expected_revision=0, now=NOW
    )
    assert updated.name == "Renamed by owner"

    status = service.set_project_status(
        "session-1", PROJECT, status="planned", expected_revision=1, now=NOW
    )
    assert status.status == "planned"

    checkout = service.set_project_checkout(
        "session-1", PROJECT, checked_out=True, expected_revision=2, now=NOW
    )
    assert checkout.checkout_state == "checked_out"

    assert service.project_status_history("session-1", PROJECT, now=NOW) == ()
    assert service.project_defaults_history("session-1", PROJECT, now=NOW) == ()


def test_owner_lists_every_project_of_the_tenant() -> None:
    service, _ = _service(_session({"global_admin"}))
    assert [project.project_id for project in service.list_projects("session-1", now=NOW)] == [
        "project-a",
        "project-b",
    ]


def test_member_without_a_writing_role_cannot_write() -> None:
    service, repo = _service(_session({"viewer"}))
    repo.add_member(PROJECT, "user-1")

    assert service.open_project("session-1", PROJECT, now=NOW).project_id == PROJECT
    with pytest.raises(AuthorizationError):
        service.authorize_project("session-1", PROJECT, Permission.PROJECT_WRITE, now=NOW)
    with pytest.raises(AuthorizationError):
        service.update_project(
            "session-1", PROJECT, name="Denied", expected_revision=0, now=NOW
        )


def test_non_member_without_the_owner_role_cannot_open_or_write() -> None:
    for roles in ({"planner"}, {"project_admin"}, set()):
        service, _ = _service(_session(roles))
        with pytest.raises(ProjectLifecycleError):
            service.open_project("session-1", PROJECT, now=NOW)
        with pytest.raises(ProjectLifecycleError):
            service.update_project(
                "session-1", PROJECT, name="Denied", expected_revision=0, now=NOW
            )


def test_existing_planner_and_project_admin_members_keep_their_scope() -> None:
    planner, repo = _service(_session({"planner"}))
    repo.add_member(PROJECT, "user-1")
    assert planner.authorize_project(
        "session-1", PROJECT, Permission.PROJECT_WRITE, now=NOW
    ).project_id == PROJECT
    with pytest.raises(AuthorizationError):
        planner.update_project(
            "session-1", PROJECT, name="Planner edit", expected_revision=0, now=NOW
        )

    admin, admin_repo = _service(_session({"project_admin"}))
    admin_repo.add_member(PROJECT, "user-1")
    renamed = admin.update_project(
        "session-1", PROJECT, name="Admin edit", expected_revision=0, now=NOW
    )
    assert renamed.name == "Admin edit"
    assert admin.set_project_status(
        "session-1", PROJECT, status="planned", expected_revision=1, now=NOW
    ).status == "planned"
