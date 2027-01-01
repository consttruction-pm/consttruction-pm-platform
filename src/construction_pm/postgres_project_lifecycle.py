from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Protocol

from .application.project_lifecycle import (
    AuthenticatedSession,
    PROJECT_STATUSES,
    ProjectDefaultsApplicationEvent,
    ProjectRepository,
    ProjectStatusEvent,
    ProjectSummary,
    SessionRepository,
)


class ProjectLifecyclePostgresConnection(Protocol):
    def execute(self, sql: str, params: tuple[Any, ...] = ()): ...


PROJECT_LIFECYCLE_SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS project_lifecycle_projects (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        name TEXT NOT NULL,
        revision BIGINT NOT NULL DEFAULT 0,
        description TEXT NOT NULL DEFAULT '',
        start_date TEXT,
        date_system TEXT NOT NULL DEFAULT 'gregorian',
        primary_calendar_id TEXT,
        settings_revision BIGINT NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'active',
        business_domain TEXT NOT NULL DEFAULT '',
        obs_responsible_manager TEXT NOT NULL DEFAULT '',
        website_url TEXT NOT NULL DEFAULT '',
        default_activity_type TEXT NOT NULL DEFAULT 'Task Dependent',
        default_percent_complete_type TEXT NOT NULL DEFAULT 'DURATION',
        default_duration_type TEXT NOT NULL DEFAULT 'Fixed Duration & Units',
        default_cost_account_id TEXT NOT NULL DEFAULT '',
        obs_id TEXT NOT NULL DEFAULT '',
        activity_id_prefix TEXT NOT NULL DEFAULT '',
        activity_id_suffix TEXT NOT NULL DEFAULT '',
        activity_id_increment INTEGER NOT NULL DEFAULT 10,
        increment_activity_id BOOLEAN NOT NULL DEFAULT FALSE,
        checkout_state TEXT NOT NULL DEFAULT 'checked_in',
        checked_out_by TEXT NOT NULL DEFAULT '',
        checked_out_at TIMESTAMPTZ,
        PRIMARY KEY (tenant_id, project_id)
    )
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS obs_responsible_manager TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS website_url TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS default_activity_type TEXT NOT NULL DEFAULT 'Task Dependent'
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS default_percent_complete_type TEXT NOT NULL DEFAULT 'DURATION'
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS default_duration_type TEXT NOT NULL DEFAULT 'Fixed Duration & Units'
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS default_cost_account_id TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS obs_id TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS activity_id_prefix TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS activity_id_suffix TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS activity_id_increment INTEGER NOT NULL DEFAULT 10
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS increment_activity_id BOOLEAN NOT NULL DEFAULT FALSE
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS checkout_state TEXT NOT NULL DEFAULT 'checked_in'
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS checked_out_by TEXT NOT NULL DEFAULT ''
    """,
    """
    ALTER TABLE project_lifecycle_projects
        ADD COLUMN IF NOT EXISTS checked_out_at TIMESTAMPTZ
    """,
    """
    CREATE TABLE IF NOT EXISTS project_lifecycle_memberships (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        user_id TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id, user_id)
    )
    """,
    # Registry of shared reference projects. The project list/get queries
    # union this table in, so it must exist wherever the lifecycle schema is
    # created, not only after the reference-engineering migration runs.
    """
    CREATE TABLE IF NOT EXISTS cubi_reference_project (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        source_sha256 TEXT NOT NULL,
        project_revision BIGINT NOT NULL,
        registered_at TEXT NOT NULL,
        PRIMARY KEY (tenant_id, project_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS project_lifecycle_status_event (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        event_id TEXT NOT NULL,
        from_status TEXT NOT NULL,
        to_status TEXT NOT NULL,
        actor_user_id TEXT NOT NULL,
        recorded_at TIMESTAMPTZ NOT NULL,
        settings_revision BIGINT NOT NULL,
        PRIMARY KEY (tenant_id, project_id, event_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS project_lifecycle_defaults_event (
        tenant_id TEXT NOT NULL,
        project_id TEXT NOT NULL,
        event_id TEXT NOT NULL,
        activity_id TEXT NOT NULL,
        applied_activity_type TEXT NOT NULL DEFAULT '',
        applied_percent_complete_type TEXT NOT NULL DEFAULT '',
        applied_duration_type TEXT NOT NULL DEFAULT '',
        applied_cost_account_id TEXT NOT NULL DEFAULT '',
        actor_user_id TEXT NOT NULL,
        recorded_at TIMESTAMPTZ NOT NULL,
        PRIMARY KEY (tenant_id, project_id, event_id)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_project_lifecycle_defaults_event
        ON project_lifecycle_defaults_event (tenant_id, project_id, recorded_at)
    """,
)


def initialize_project_lifecycle_schema(
    connection: ProjectLifecyclePostgresConnection,
) -> None:
    """Create the lifecycle tables when absent. Never drops or rewrites a row."""
    for statement in PROJECT_LIFECYCLE_SCHEMA_STATEMENTS:
        connection.execute(statement)


class PostgresSessionRepository(SessionRepository):
    """PostgreSQL adapter for opaque authenticated sessions.

    Authentication/credential issuance is intentionally outside this adapter. A
    trusted authentication boundary creates the session row; this adapter only
    resolves the opaque session id used by the HTTP layer.
    """

    def __init__(self, connection: ProjectLifecyclePostgresConnection) -> None:
        self._connection = connection

    def get(self, session_id: str) -> AuthenticatedSession | None:
        row = self._connection.execute(
            "SELECT session_id, user_id, tenant_id, roles_json, expires_at "
            "FROM project_lifecycle_sessions WHERE session_id=%s",
            (session_id,),
        ).fetchone()
        if row is None:
            return None
        roles = json.loads(row[3])
        if not isinstance(roles, list):
            raise ValueError("INVALID_SESSION_ROLES_JSON")
        # The session row cannot say whether the account registered itself, so the
        # personal-space fact stays absent here and the account is judged by the
        # profile stored on its session. Only the identity resolver, which reads the
        # authoritative user row, can establish it.
        return AuthenticatedSession(
            session_id=row[0],
            user_id=row[1],
            tenant_id=row[2],
            roles=frozenset(roles),
            expires_at=_as_datetime(row[4]),
        )


class PostgresProjectRepository(ProjectRepository):
    """Tenant- and membership-scoped project persistence adapter."""

    _SELECT = (
        "SELECT p.project_id, p.tenant_id, p.name, p.revision, p.description, "
        "p.start_date, p.date_system, p.primary_calendar_id, p.settings_revision, "
        "p.status, p.business_domain, p.obs_responsible_manager, p.website_url, "
        "p.default_activity_type, p.default_percent_complete_type, "
        "p.activity_id_prefix, p.activity_id_suffix, p.activity_id_increment, "
        "p.increment_activity_id, p.checkout_state, p.checked_out_by, p.checked_out_at, "
        "p.default_duration_type, p.default_cost_account_id, p.obs_id "
        "FROM project_lifecycle_projects p "
    )

    def __init__(self, connection: ProjectLifecyclePostgresConnection) -> None:
        self._connection = connection

    def list_for_user(self, tenant_id: str, user_id: str) -> tuple[ProjectSummary, ...]:
        rows = self._connection.execute(
            self._SELECT
            + "WHERE p.tenant_id=%s AND (EXISTS ("
            "SELECT 1 FROM project_lifecycle_memberships m "
            "WHERE m.tenant_id=p.tenant_id AND m.project_id=p.project_id AND m.user_id=%s) "
            "OR EXISTS ("
            "SELECT 1 FROM cubi_reference_project r "
            "WHERE r.tenant_id=p.tenant_id AND r.project_id=p.project_id "
            "AND r.project_id <> 'CUBI-DAM-001')) "
            "ORDER BY p.project_id",
            (tenant_id, user_id),
        ).fetchall()
        return tuple(_summary(r) for r in rows)

    def get_for_user(self, tenant_id: str, project_id: str, user_id: str) -> ProjectSummary | None:
        row = self._connection.execute(
            self._SELECT
            + "WHERE p.tenant_id=%s AND p.project_id=%s AND (EXISTS ("
            "SELECT 1 FROM project_lifecycle_memberships m "
            "WHERE m.tenant_id=p.tenant_id AND m.project_id=p.project_id AND m.user_id=%s) "
            "OR EXISTS ("
            "SELECT 1 FROM cubi_reference_project r "
            "WHERE r.tenant_id=p.tenant_id AND r.project_id=p.project_id))",
            (tenant_id, project_id, user_id),
        ).fetchone()
        return None if row is None else _summary(row)

    def get_for_platform_owner(
        self, tenant_id: str, project_id: str
    ) -> ProjectSummary | None:
        """Resolve a project for the tenant's platform owner.

        The owner holds the project administrator role in every project of its
        tenant, so the membership row is not the authorization source here; the
        tenant filter still is.
        """
        row = self._connection.execute(
            self._SELECT + "WHERE p.tenant_id=%s AND p.project_id=%s",
            (tenant_id, project_id),
        ).fetchone()
        return None if row is None else _summary(row)

    def list_for_platform_owner(self, tenant_id: str) -> tuple[ProjectSummary, ...]:
        """List the tenant's projects for the platform owner.

        The shared DAM reference project keeps its own picker entry, mirroring
        the membership-scoped list.
        """
        rows = self._connection.execute(
            self._SELECT
            + "WHERE p.tenant_id=%s AND NOT (p.project_id='CUBI-DAM-001' AND EXISTS ("
            "SELECT 1 FROM cubi_reference_project r "
            "WHERE r.tenant_id=p.tenant_id AND r.project_id=p.project_id)) "
            "ORDER BY p.project_id",
            (tenant_id,),
        ).fetchall()
        return tuple(_summary(r) for r in rows)

    def list_shared_reference_for_user(self, tenant_id: str) -> tuple[ProjectSummary, ...]:
        rows = self._connection.execute(
            self._SELECT
            + "WHERE p.tenant_id=%s AND p.project_id='CUBI-DAM-001' AND EXISTS ("
            "SELECT 1 FROM cubi_reference_project r "
            "WHERE r.tenant_id=p.tenant_id AND r.project_id=p.project_id) "
            "ORDER BY p.project_id",
            (tenant_id,),
        ).fetchall()
        return tuple(_summary(row) for row in rows)

    def is_shared_reference_project(self, tenant_id: str, project_id: str) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM cubi_reference_project "
            "WHERE tenant_id=%s AND project_id=%s AND project_id='CUBI-DAM-001'",
            (tenant_id, project_id),
        ).fetchone()
        return row is not None

    def project_exists(self, tenant_id: str, project_id: str) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM project_lifecycle_projects "
            "WHERE tenant_id=%s AND project_id=%s",
            (tenant_id, project_id),
        ).fetchone()
        return row is not None

    def add_members(
        self, tenant_id: str, project_id: str, user_ids: tuple[str, ...]
    ) -> int:
        """Grant Project Access rows, the way the tab's Assign button does.

        ``ON CONFLICT DO NOTHING`` keeps a repeat Assign idempotent: the printed
        procedure adds one row per element, and re-assigning the same account is
        not an error and must not double the list (G57530-01 printed p. 77).
        """

        added = 0
        for user_id in sorted(set(user_ids)):
            if not user_id or not user_id.strip():
                continue
            cursor = self._connection.execute(
                "INSERT INTO project_lifecycle_memberships "
                "(tenant_id, project_id, user_id) VALUES (%s,%s,%s) "
                "ON CONFLICT DO NOTHING",
                (tenant_id, project_id, user_id),
            )
            added += max(0, int(getattr(cursor, "rowcount", 0) or 0))
        return added

    def remove_members(
        self, tenant_id: str, project_id: str, user_ids: tuple[str, ...]
    ) -> int:
        removed = 0
        for user_id in sorted(set(user_ids)):
            if not user_id or not user_id.strip():
                continue
            cursor = self._connection.execute(
                "DELETE FROM project_lifecycle_memberships "
                "WHERE tenant_id=%s AND project_id=%s AND user_id=%s",
                (tenant_id, project_id, user_id),
            )
            removed += max(0, int(getattr(cursor, "rowcount", 0) or 0))
        return removed

    def delete_for_user(
        self, tenant_id: str, user_id: str | None, project_id: str
    ) -> dict[str, int]:
        """Delete the project and every project-scoped row it owns (DEC-023).

        Tables are discovered from the live schema rather than listed by hand, so a
        store added later cannot leave an orphan; foreign keys are honoured by deleting
        referencing tables first (a self-reference is satisfied by deleting the table's
        rows in one statement). The lifecycle service has already authorized the call.
        """

        del user_id
        schema_filter = "table_schema = ANY (current_schemas(false))"
        project_rows = self._connection.execute(
            "SELECT c1.table_name "
            "FROM information_schema.columns c1 "
            "JOIN information_schema.columns c2 "
            "  ON c1.table_schema = c2.table_schema AND c1.table_name = c2.table_name "
            f"WHERE {schema_filter.replace('table_schema', 'c1.table_schema')} "
            "  AND c1.column_name = 'tenant_id' AND c2.column_name = 'project_id' "
            "ORDER BY c1.table_name"
        ).fetchall()
        scenario_rows = self._connection.execute(
            "SELECT c1.table_name "
            "FROM information_schema.columns c1 "
            "JOIN information_schema.columns c2 "
            "  ON c1.table_schema = c2.table_schema AND c1.table_name = c2.table_name "
            f"WHERE {schema_filter.replace('table_schema', 'c1.table_schema')} "
            "  AND c1.column_name = 'tenant_id' AND c2.column_name = 'scenario_project_id' "
            "ORDER BY c1.table_name"
        ).fetchall()
        project_tables = {str(row[0]) for row in project_rows}
        scenario_tables = {
            str(row[0]) for row in scenario_rows
            if str(row[0]) not in project_tables and str(row[0]) != "scenario_merge"
        }
        all_tables = sorted(project_tables | scenario_tables)
        if not all_tables:
            return {}
        dependency_rows = self._connection.execute(
            "SELECT DISTINCT child.relname, parent.relname "
            "FROM pg_constraint c "
            "JOIN pg_class child ON child.oid = c.conrelid "
            "JOIN pg_class parent ON parent.oid = c.confrelid "
            "JOIN pg_namespace n ON n.oid = child.relnamespace "
            "WHERE c.contype = 'f' AND n.nspname = ANY (current_schemas(false))"
        ).fetchall()
        children: dict[str, set[str]] = {table: set() for table in all_tables}
        for child_row in dependency_rows:
            child, parent = str(child_row[0]), str(child_row[1])
            if child != parent and child in children and parent in children:
                children[parent].add(child)
        ordered: list[str] = []
        remaining = set(all_tables)
        while remaining:
            ready = sorted(
                table for table in remaining if not (children.get(table, set()) & remaining)
            )
            if not ready:
                # A reference cycle cannot be ordered; let the database judge the set.
                ready = sorted(remaining)
            for table in ready:
                ordered.append(table)
                remaining.remove(table)
        removed: dict[str, int] = {}
        for table in ordered:
            quoted = '"' + table.replace('"', '""') + '"'
            column = "scenario_project_id" if table in scenario_tables else "project_id"
            cursor = self._connection.execute(
                f"DELETE FROM {quoted} WHERE tenant_id=%s AND {column}=%s",
                (tenant_id, project_id),
            )
            count = int(getattr(cursor, "rowcount", 0) or 0)
            if count:
                removed[table] = count
        if "scenario_reflection" in project_tables:
            cursor = self._connection.execute(
                "DELETE FROM scenario_reflection WHERE tenant_id=%s AND source_project_id=%s",
                (tenant_id, project_id),
            )
            count = int(getattr(cursor, "rowcount", 0) or 0)
            if count:
                removed["scenario_reflection"] = removed.get("scenario_reflection", 0) + count
        return removed

    def member_ids(self, tenant_id: str, project_id: str) -> tuple[str, ...]:
        rows = self._connection.execute(
            "SELECT user_id FROM project_lifecycle_memberships "
            "WHERE tenant_id=%s AND project_id=%s ORDER BY user_id",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(str(row[0]) for row in rows)

    def create_for_user(
        self,
        tenant_id: str,
        user_id: str,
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
    ) -> ProjectSummary:
        # The project id arrives from the request, so reusing one is a normal user
        # error and the primary key is the only thing that stops it. Refusing here is
        # what the preview repository already does (preview/storage.py:1559): one
        # tenant-scoped read, then a labelled refusal that writes nothing. Without it
        # the INSERT raises a driver-level unique violation instead, which is not a
        # ValueError the route can name, so the request ended as a retryable-looking
        # 503 while the same action in the demo composition answered 400.
        if self.project_exists(tenant_id, project_id):
            raise ValueError("PROJECT_ALREADY_EXISTS")
        self._connection.execute(
            "INSERT INTO project_lifecycle_projects "
            "(tenant_id, project_id, name, revision, description, start_date, date_system, "
            "primary_calendar_id, settings_revision, business_domain, "
            "obs_responsible_manager, website_url, default_activity_type, "
            "default_percent_complete_type, default_duration_type, "
            "default_cost_account_id, obs_id, activity_id_prefix, activity_id_suffix, "
            "activity_id_increment, increment_activity_id) "
            "VALUES (%s,%s,%s,0,%s,%s,%s,%s,0,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                tenant_id,
                project_id,
                name,
                description,
                start_date,
                date_system,
                primary_calendar_id,
                business_domain,
                obs_responsible_manager,
                website_url,
                default_activity_type,
                default_percent_complete_type,
                default_duration_type,
                default_cost_account_id,
                obs_id,
                activity_id_prefix,
                activity_id_suffix,
                activity_id_increment,
                increment_activity_id,
            ),
        )
        self._connection.execute(
            "INSERT INTO project_lifecycle_memberships (tenant_id, project_id, user_id) "
            "VALUES (%s,%s,%s)",
            (tenant_id, project_id, user_id),
        )
        return ProjectSummary(
            project_id,
            tenant_id,
            name,
            0,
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
        )

    def update_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        *,
        expected_revision: int,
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
        platform_owner: bool = False,
    ) -> ProjectSummary | None:
        membership_clause = (
            "TRUE"
            if platform_owner
            else "EXISTS ("
            "SELECT 1 FROM project_lifecycle_memberships m "
            "WHERE m.tenant_id=project_lifecycle_projects.tenant_id "
            "AND m.project_id=project_lifecycle_projects.project_id "
            "AND m.user_id=%s)"
        )
        row = self._connection.execute(
            "UPDATE project_lifecycle_projects SET name=%s, description=%s, "
            "start_date=%s, date_system=%s, primary_calendar_id=%s, "
            "business_domain=COALESCE(%s, business_domain), "
            "obs_responsible_manager=COALESCE(%s, obs_responsible_manager), "
            "website_url=COALESCE(%s, website_url), "
            "default_activity_type=COALESCE(%s, default_activity_type), "
            "default_percent_complete_type=COALESCE(%s, default_percent_complete_type), "
            "default_duration_type=COALESCE(%s, default_duration_type), "
            "default_cost_account_id=COALESCE(%s, default_cost_account_id), "
            "obs_id=COALESCE(%s, obs_id), "
            "activity_id_prefix=COALESCE(%s, activity_id_prefix), "
            "activity_id_suffix=COALESCE(%s, activity_id_suffix), "
            "activity_id_increment=COALESCE(%s, activity_id_increment), "
            "increment_activity_id=COALESCE(%s, increment_activity_id), "
            "settings_revision=settings_revision+1 "
            "WHERE tenant_id=%s AND project_id=%s AND settings_revision=%s AND "
            + membership_clause
            + " RETURNING project_id, tenant_id, name, revision, description, "
            "start_date, date_system, primary_calendar_id, settings_revision, status, "
            "business_domain, obs_responsible_manager, website_url, "
            "default_activity_type, default_percent_complete_type, "
            "activity_id_prefix, activity_id_suffix, activity_id_increment, "
            "increment_activity_id, checkout_state, checked_out_by, checked_out_at, "
            "default_duration_type, default_cost_account_id, obs_id",
            (
                name,
                description,
                start_date,
                date_system,
                primary_calendar_id,
                business_domain,
                obs_responsible_manager,
                website_url,
                default_activity_type,
                default_percent_complete_type,
                default_duration_type,
                default_cost_account_id,
                obs_id,
                activity_id_prefix,
                activity_id_suffix,
                activity_id_increment,
                increment_activity_id,
                tenant_id,
                project_id,
                expected_revision,
            )
            + (() if platform_owner else (user_id,))
        ).fetchone()
        return None if row is None else _summary(row)

    def set_status_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        *,
        status: str,
        expected_revision: int,
        actor_user_id: str,
        recorded_at: datetime,
        platform_owner: bool = False,
    ) -> ProjectSummary | None:
        """Change status and append its event; the caller owns the transaction."""
        if status not in PROJECT_STATUSES:
            raise ValueError("PROJECT_STATUS_INVALID")
        membership_clause = (
            "TRUE"
            if platform_owner
            else "EXISTS ("
            "SELECT 1 FROM project_lifecycle_memberships m "
            "WHERE m.tenant_id=p.tenant_id AND m.project_id=p.project_id "
            "AND m.user_id=%s)"
        )
        current = self._connection.execute(
            "SELECT p.status, p.settings_revision FROM project_lifecycle_projects p "
            "WHERE p.tenant_id=%s AND p.project_id=%s AND " + membership_clause,
            (tenant_id, project_id) + (() if platform_owner else (user_id,)),
        ).fetchone()
        if current is None:
            return None
        from_status = str(current[0] or "active")
        current_revision = int(current[1])
        if from_status == status:
            if platform_owner:
                return self.get_for_platform_owner(tenant_id, project_id)
            return self.get_for_user(tenant_id, project_id, user_id)
        if current_revision != expected_revision:
            return None
        write_membership_clause = (
            "TRUE"
            if platform_owner
            else "EXISTS ("
            "SELECT 1 FROM project_lifecycle_memberships m "
            "WHERE m.tenant_id=project_lifecycle_projects.tenant_id "
            "AND m.project_id=project_lifecycle_projects.project_id "
            "AND m.user_id=%s)"
        )
        row = self._connection.execute(
            "UPDATE project_lifecycle_projects SET status=%s, "
            "settings_revision=settings_revision+1 "
            "WHERE tenant_id=%s AND project_id=%s AND settings_revision=%s AND "
            + write_membership_clause
            + " RETURNING project_id, tenant_id, name, revision, description, "
            "start_date, date_system, primary_calendar_id, settings_revision, status, "
            "business_domain, obs_responsible_manager, website_url, "
            "default_activity_type, default_percent_complete_type, "
            "activity_id_prefix, activity_id_suffix, activity_id_increment, "
            "increment_activity_id, checkout_state, checked_out_by, checked_out_at, "
            "default_duration_type, default_cost_account_id, obs_id",
            (
                status,
                tenant_id,
                project_id,
                expected_revision,
            )
            + (() if platform_owner else (user_id,)),
        ).fetchone()
        if row is None:
            return None
        new_revision = expected_revision + 1
        event_id = f"{project_id}@{new_revision}"
        self._connection.execute(
            "INSERT INTO project_lifecycle_status_event "
            "(tenant_id, project_id, event_id, from_status, to_status, "
            "actor_user_id, recorded_at, settings_revision) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            (
                tenant_id,
                project_id,
                event_id,
                from_status,
                status,
                actor_user_id,
                recorded_at,
                new_revision,
            ),
        )
        stored = self._connection.execute(
            "SELECT from_status, to_status FROM project_lifecycle_status_event "
            "WHERE tenant_id=%s AND project_id=%s AND event_id=%s",
            (tenant_id, project_id, event_id),
        ).fetchone()
        if stored is None or str(stored[0]) != from_status or str(stored[1]) != status:
            raise ValueError("PROJECT_STATUS_READBACK_MISMATCH")
        return _summary(row)

    def set_checkout_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        *,
        checked_out: bool,
        expected_revision: int,
        actor_user_id: str,
        changed_at: datetime,
        platform_owner: bool = False,
    ) -> ProjectSummary | None:
        """Atomically acquire or release the exclusive checkout lease."""
        if checked_out:
            next_state, next_owner, next_at = "checked_out", actor_user_id, changed_at
            lease_condition = "checkout_state='checked_in'"
            lease_values: tuple[object, ...] = ()
        else:
            next_state, next_owner, next_at = "checked_in", "", None
            lease_condition = "checkout_state='checked_out' AND checked_out_by=%s"
            lease_values = (actor_user_id,)
        membership_clause = (
            "TRUE"
            if platform_owner
            else "EXISTS ("
            "SELECT 1 FROM project_lifecycle_memberships m "
            "WHERE m.tenant_id=project_lifecycle_projects.tenant_id "
            "AND m.project_id=project_lifecycle_projects.project_id "
            "AND m.user_id=%s)"
        )
        row = self._connection.execute(
            "UPDATE project_lifecycle_projects SET checkout_state=%s, "
            "checked_out_by=%s, checked_out_at=%s, "
            "settings_revision=settings_revision+1 "
            "WHERE tenant_id=%s AND project_id=%s AND settings_revision=%s "
            "AND " + lease_condition + " AND " + membership_clause + " "
            "RETURNING project_id, tenant_id, name, revision, description, "
            "start_date, date_system, primary_calendar_id, settings_revision, status, "
            "business_domain, obs_responsible_manager, website_url, "
            "default_activity_type, default_percent_complete_type, "
            "activity_id_prefix, activity_id_suffix, activity_id_increment, "
            "increment_activity_id, checkout_state, checked_out_by, checked_out_at, "
            "default_duration_type, default_cost_account_id, obs_id",
            (
                next_state,
                next_owner,
                next_at,
                tenant_id,
                project_id,
                expected_revision,
                *lease_values,
            )
            + (() if platform_owner else (user_id,)),
        ).fetchone()
        return None if row is None else _summary(row)

    def status_history_for_user(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        platform_owner: bool = False,
    ) -> tuple[ProjectStatusEvent, ...]:
        if platform_owner:
            sql = (
                "SELECT e.event_id, e.from_status, e.to_status, e.actor_user_id, "
                "e.recorded_at, e.settings_revision "
                "FROM project_lifecycle_status_event e "
                "WHERE e.tenant_id=%s AND e.project_id=%s "
                "ORDER BY e.settings_revision ASC, e.recorded_at ASC, e.event_id ASC"
            )
            params: tuple[object, ...] = (tenant_id, project_id)
        else:
            sql = (
                "SELECT e.event_id, e.from_status, e.to_status, e.actor_user_id, "
                "e.recorded_at, e.settings_revision "
                "FROM project_lifecycle_status_event e "
                "JOIN project_lifecycle_memberships m "
                "ON m.tenant_id=e.tenant_id AND m.project_id=e.project_id "
                "WHERE e.tenant_id=%s AND e.project_id=%s AND m.user_id=%s "
                "ORDER BY e.settings_revision ASC, e.recorded_at ASC, e.event_id ASC"
            )
            params = (tenant_id, project_id, user_id)
        rows = self._connection.execute(sql, params).fetchall()
        return tuple(
            ProjectStatusEvent(
                tenant_id=tenant_id,
                project_id=project_id,
                event_id=str(row[0]),
                from_status=str(row[1]),
                to_status=str(row[2]),
                actor_user_id=str(row[3]),
                recorded_at=_as_datetime(row[4]),
                settings_revision=int(row[5]),
            )
            for row in rows
        )

    def record_defaults_application_for_user(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        *,
        activity_id: str,
        applied_activity_type: str,
        applied_percent_complete_type: str,
        applied_duration_type: str,
        applied_cost_account_id: str,
        actor_user_id: str,
        recorded_at: datetime,
    ) -> ProjectDefaultsApplicationEvent:
        """Append one defaults-application row; a repeated event is a no-op."""
        event_id = f"{project_id}@{activity_id}"
        self._connection.execute(
            "INSERT INTO project_lifecycle_defaults_event "
            "(tenant_id, project_id, event_id, activity_id, "
            "applied_activity_type, applied_percent_complete_type, "
            "applied_duration_type, applied_cost_account_id, "
            "actor_user_id, recorded_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT DO NOTHING",
            (
                tenant_id,
                project_id,
                event_id,
                activity_id,
                applied_activity_type,
                applied_percent_complete_type,
                applied_duration_type,
                applied_cost_account_id,
                actor_user_id,
                recorded_at,
            ),
        )
        row = self._connection.execute(
            "SELECT activity_id, applied_activity_type, "
            "applied_percent_complete_type, applied_duration_type, "
            "applied_cost_account_id, actor_user_id, recorded_at "
            "FROM project_lifecycle_defaults_event "
            "WHERE tenant_id=%s AND project_id=%s AND event_id=%s",
            (tenant_id, project_id, event_id),
        ).fetchone()
        if row is None:
            raise ValueError("PROJECT_DEFAULTS_EVENT_MISSING")
        return ProjectDefaultsApplicationEvent(
            tenant_id=tenant_id,
            project_id=project_id,
            event_id=event_id,
            activity_id=str(row[0]),
            applied_activity_type=str(row[1]),
            applied_percent_complete_type=str(row[2]),
            applied_duration_type=str(row[3]),
            applied_cost_account_id=str(row[4]),
            actor_user_id=str(row[5]),
            recorded_at=_as_datetime(row[6]),
        )

    def defaults_history_for_user(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        platform_owner: bool = False,
    ) -> tuple[ProjectDefaultsApplicationEvent, ...]:
        if platform_owner:
            sql = (
                "SELECT e.event_id, e.activity_id, e.applied_activity_type, "
                "e.applied_percent_complete_type, e.applied_duration_type, "
                "e.applied_cost_account_id, e.actor_user_id, e.recorded_at "
                "FROM project_lifecycle_defaults_event e "
                "WHERE e.tenant_id=%s AND e.project_id=%s "
                "ORDER BY e.recorded_at ASC, e.event_id ASC"
            )
            params: tuple[object, ...] = (tenant_id, project_id)
        else:
            sql = (
                "SELECT e.event_id, e.activity_id, e.applied_activity_type, "
                "e.applied_percent_complete_type, e.applied_duration_type, "
                "e.applied_cost_account_id, e.actor_user_id, e.recorded_at "
                "FROM project_lifecycle_defaults_event e "
                "JOIN project_lifecycle_memberships m "
                "ON m.tenant_id=e.tenant_id AND m.project_id=e.project_id "
                "WHERE e.tenant_id=%s AND e.project_id=%s AND m.user_id=%s "
                "ORDER BY e.recorded_at ASC, e.event_id ASC"
            )
            params = (tenant_id, project_id, user_id)
        rows = self._connection.execute(sql, params).fetchall()
        return tuple(
            ProjectDefaultsApplicationEvent(
                tenant_id=tenant_id,
                project_id=project_id,
                event_id=str(row[0]),
                activity_id=str(row[1]),
                applied_activity_type=str(row[2]),
                applied_percent_complete_type=str(row[3]),
                applied_duration_type=str(row[4]),
                applied_cost_account_id=str(row[5]),
                actor_user_id=str(row[6]),
                recorded_at=_as_datetime(row[7]),
            )
            for row in rows
        )


def _summary(row: Any) -> ProjectSummary:
    start_date = row[5]
    if start_date is not None and not isinstance(start_date, str):
        # psycopg returns ``date`` for a DATE column; the API contract is ISO.
        start_date = start_date.isoformat()
    return ProjectSummary(
        project_id=str(row[0]),
        tenant_id=str(row[1]),
        name=str(row[2]),
        revision=int(row[3]),
        description=str(row[4] or ""),
        start_date=start_date,
        date_system=str(row[6] or "gregorian"),
        primary_calendar_id=None if row[7] is None else str(row[7]),
        settings_revision=int(row[8]) if len(row) > 8 and row[8] is not None else 0,
        status=str(row[9]) if len(row) > 9 and row[9] else "active",
        business_domain=str(row[10]) if len(row) > 10 and row[10] else "",
        obs_responsible_manager=str(row[11]) if len(row) > 11 and row[11] else "",
        website_url=str(row[12]) if len(row) > 12 and row[12] else "",
        default_activity_type=(
            str(row[13]) if len(row) > 13 and row[13] else "Task Dependent"
        ),
        default_percent_complete_type=(
            str(row[14]) if len(row) > 14 and row[14] else "DURATION"
        ),
        activity_id_prefix=str(row[15]) if len(row) > 15 and row[15] else "",
        activity_id_suffix=str(row[16]) if len(row) > 16 and row[16] else "",
        activity_id_increment=(
            int(row[17]) if len(row) > 17 and row[17] is not None else 10
        ),
        increment_activity_id=bool(row[18]) if len(row) > 18 else False,
        checkout_state=(
            str(row[19]) if len(row) > 19 and row[19] else "checked_in"
        ),
        checked_out_by=str(row[20]) if len(row) > 20 and row[20] else "",
        checked_out_at=(
            None
            if len(row) <= 21 or row[21] is None
            else _as_datetime(row[21]).isoformat()
        ),
        default_duration_type=(
            str(row[22])
            if len(row) > 22 and row[22]
            else "Fixed Duration & Units"
        ),
        default_cost_account_id=(
            str(row[23]) if len(row) > 23 and row[23] else ""
        ),
        obs_id=str(row[24]) if len(row) > 24 and row[24] else "",
    )


def _as_datetime(value: Any) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("INVALID_SESSION_EXPIRY")
    return value
