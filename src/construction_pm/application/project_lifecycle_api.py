from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from .authorization import Permission

from .project_lifecycle import (
    ProjectContext,
    ProjectDefaultsApplicationEvent,
    ProjectLifecycleService,
    ProjectStatusEvent,
    ProjectSummary,
)


@dataclass(frozen=True)
class SessionResponse:
    session_id: str
    user_id: str
    tenant_id: str
    roles: frozenset[str]
    expires_at: datetime
    # The account type is reported so the client can render the right surface; it is
    # never the control. Every Engineering route re-reads it with the project grant.
    account_type: str = ""


@dataclass(frozen=True)
class ProjectListResponse:
    projects: tuple[ProjectSummary, ...]


@dataclass(frozen=True)
class ProjectContextResponse:
    context: ProjectContext


class ProjectLifecycleAPI:
    """Transport-neutral API adapter for authenticated Web lifecycle calls."""

    def __init__(self, service: ProjectLifecycleService) -> None:
        self._service = service

    def get_session(self, session_id: str, *, now: datetime) -> SessionResponse:
        session = self._service.session(session_id, now=now)
        return SessionResponse(
            session_id=session.session_id,
            user_id=session.user_id,
            tenant_id=session.tenant_id,
            roles=session.roles,
            expires_at=session.expires_at,
            account_type=session.effective_account_type,
        )

    def list_projects(self, session_id: str, *, now: datetime) -> ProjectListResponse:
        return ProjectListResponse(self._service.list_projects(session_id, now=now))

    def list_shared_reference_projects(self, session_id: str, *, now: datetime) -> ProjectListResponse:
        return ProjectListResponse(
            self._service.list_shared_reference_projects(session_id, now=now)
        )

    def open_project(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> ProjectContextResponse:
        return ProjectContextResponse(
            self._service.open_project(session_id, project_id, now=now)
        )

    def authorize_project(
        self,
        session_id: str,
        project_id: str,
        permission: Permission,
        *,
        now: datetime,
    ) -> ProjectContextResponse:
        return ProjectContextResponse(
            self._service.authorize_project(
                session_id, project_id, permission, now=now
            )
        )

    def create_project(
        self,
        session_id: str,
        project_id: str,
        name: str,
        *,
        description: str = "",
        start_date: str | None = None,
        date_system: str = "gregorian",
        primary_calendar_id: str | None = None,
        business_domain: str = "",
        obs_responsible_manager: str = "",
        website_url: str = "",
        default_activity_type: str = "Task Dependent",
        default_percent_complete_type: str = "DURATION",
        default_duration_type: str = "Fixed Duration & Units",
        default_cost_account_id: str = "",
        obs_id: str = "",
        activity_id_prefix: str = "",
        activity_id_suffix: str = "",
        activity_id_increment: int = 10,
        increment_activity_id: bool = False,
        now: datetime,
    ) -> ProjectContextResponse:
        return ProjectContextResponse(
            self._service.create_project(
                session_id,
                project_id,
                name,
                description=description,
                start_date=start_date,
                date_system=date_system,
                primary_calendar_id=primary_calendar_id,
                business_domain=business_domain,
                obs_responsible_manager=obs_responsible_manager,
                website_url=website_url,
                default_activity_type=default_activity_type,
                default_percent_complete_type=default_percent_complete_type,
                default_duration_type=default_duration_type,
                default_cost_account_id=default_cost_account_id,
                obs_id=obs_id,
                activity_id_prefix=activity_id_prefix,
                activity_id_suffix=activity_id_suffix,
                activity_id_increment=activity_id_increment,
                increment_activity_id=increment_activity_id,
                now=now,
            )
        )

    def get_project(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> ProjectSummary:
        return self._service.get_project(session_id, project_id, now=now)

    def supports_project_delete(self) -> bool:
        return self._service.supports_project_delete()

    def delete_project(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> dict[str, object]:
        return self._service.delete_project(session_id, project_id, now=now)

    def update_project(
        self,
        session_id: str,
        project_id: str,
        *,
        name: str,
        description: str = "",
        start_date: str | None = None,
        date_system: str = "gregorian",
        primary_calendar_id: str | None = None,
        business_domain: str | None = None,
        obs_responsible_manager: str | None = None,
        website_url: str | None = None,
        default_activity_type: str | None = None,
        default_percent_complete_type: str | None = None,
        default_duration_type: str | None = None,
        default_cost_account_id: str | None = None,
        obs_id: str | None = None,
        activity_id_prefix: str | None = None,
        activity_id_suffix: str | None = None,
        activity_id_increment: int | None = None,
        increment_activity_id: bool | None = None,
        expected_revision: int,
        now: datetime,
    ) -> ProjectSummary:
        return self._service.update_project(
            session_id,
            project_id,
            name=name,
            description=description,
            start_date=start_date,
            date_system=date_system,
            primary_calendar_id=primary_calendar_id,
            business_domain=business_domain,
            obs_responsible_manager=obs_responsible_manager,
            website_url=website_url,
            default_activity_type=default_activity_type,
            default_percent_complete_type=default_percent_complete_type,
            default_duration_type=default_duration_type,
            default_cost_account_id=default_cost_account_id,
            obs_id=obs_id,
            activity_id_prefix=activity_id_prefix,
            activity_id_suffix=activity_id_suffix,
            activity_id_increment=activity_id_increment,
            increment_activity_id=increment_activity_id,
            expected_revision=expected_revision,
            now=now,
        )

    def set_project_status(
        self,
        session_id: str,
        project_id: str,
        *,
        status: str,
        expected_revision: int,
        now: datetime,
    ) -> ProjectSummary:
        return self._service.set_project_status(
            session_id,
            project_id,
            status=status,
            expected_revision=expected_revision,
            now=now,
        )

    def set_project_checkout(
        self,
        session_id: str,
        project_id: str,
        *,
        checked_out: bool,
        expected_revision: int,
        now: datetime,
    ) -> ProjectSummary:
        return self._service.set_project_checkout(
            session_id,
            project_id,
            checked_out=checked_out,
            expected_revision=expected_revision,
            now=now,
        )

    def project_status_history(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> tuple[ProjectStatusEvent, ...]:
        return self._service.project_status_history(session_id, project_id, now=now)

    def record_defaults_application(
        self,
        session_id: str,
        project_id: str,
        *,
        activity_id: str,
        applied_activity_type: str = "",
        applied_percent_complete_type: str = "",
        applied_duration_type: str = "",
        applied_cost_account_id: str = "",
        now: datetime,
    ) -> ProjectDefaultsApplicationEvent:
        return self._service.record_defaults_application(
            session_id,
            project_id,
            activity_id=activity_id,
            applied_activity_type=applied_activity_type,
            applied_percent_complete_type=applied_percent_complete_type,
            applied_duration_type=applied_duration_type,
            applied_cost_account_id=applied_cost_account_id,
            now=now,
        )

    def project_defaults_history(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> tuple[ProjectDefaultsApplicationEvent, ...]:
        return self._service.project_defaults_history(session_id, project_id, now=now)

    # --- project collaboration --------------------------------------------
    # The project owner's own surface: who is on this project, at which level, and
    # which WBS branches a Limited WBS Read collaborator may see. Answers are
    # plain dicts because the grant is data, not a domain event, and the HTTP layer
    # is the only consumer.
    def list_project_members(
        self, session_id: str, project_id: str, *, now: datetime
    ) -> tuple[dict, ...]:
        return self._service.project_members(session_id, project_id, now=now)

    def invite_project_member(
        self,
        session_id: str,
        project_id: str,
        *,
        target_user_id: str,
        level: str,
        can_manage_members: bool = False,
        can_manage_settings: bool = False,
        wbs_roots: tuple[str, ...] = (),
        now: datetime,
    ) -> dict:
        return self._service.invite_project_member(
            session_id,
            project_id,
            target_user_id=target_user_id,
            level=level,
            can_manage_members=can_manage_members,
            can_manage_settings=can_manage_settings,
            wbs_roots=wbs_roots,
            now=now,
        )

    def revoke_project_member(
        self, session_id: str, project_id: str, *, target_user_id: str, now: datetime
    ) -> dict:
        return self._service.revoke_project_member(
            session_id, project_id, target_user_id=target_user_id, now=now
        )

    def set_project_member_wbs_scope(
        self,
        session_id: str,
        project_id: str,
        *,
        target_user_id: str,
        wbs_roots: tuple[str, ...],
        now: datetime,
    ) -> dict:
        return self._service.set_project_member_wbs_scope(
            session_id,
            project_id,
            target_user_id=target_user_id,
            wbs_roots=wbs_roots,
            now=now,
        )
