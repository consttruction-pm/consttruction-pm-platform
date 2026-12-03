from __future__ import annotations

"""Guarded SQLite storage and demo-session lifecycle for the local preview.

The preview database is deliberately identifiable. A reset never guesses: it
refuses unknown files, backs up a recognised preview database first, and then
atomically replaces it with a freshly seeded database.
"""

import json
import os
import secrets
import shutil
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping

from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    PROJECT_STATUSES,
    ProjectDefaultsApplicationEvent,
    ProjectStatusEvent,
    ProjectSummary,
)
from construction_pm.backend_p0.models import BackendScope

PREVIEW_APPLICATION_ID = 0x43554249  # "CUBI"
PREVIEW_SCHEMA_VERSION = 1
PREVIEW_SEED_VERSION = "cubi-preview-seed.v4"
PREVIEW_APPLICATION_MARKER = "cubi-local-preview"
PREVIEW_TENANT_ID = "cubi-preview-tenant"
PREVIEW_SESSION_TTL = timedelta(hours=8)


class PreviewDatabaseError(ValueError):
    """Raised when a preview database cannot be safely opened or reset."""

    def __init__(self, code: str, message: str = "") -> None:
        self.code = code
        super().__init__(message or code)


@dataclass(frozen=True)
class DemoUser:
    user_id: str
    label_en: str
    label_fa: str
    role: str
    roles: frozenset[str]


DEMO_USERS: tuple[DemoUser, ...] = (
    DemoUser(
        "preview-planner",
        "Planner",
        "برنامه‌ریز",
        "planner",
        frozenset({"planner"}),
    ),
    DemoUser(
        "preview-viewer",
        "Viewer",
        "بازبین",
        "viewer",
        frozenset({"viewer"}),
    ),
    DemoUser(
        "preview-admin",
        "Project administrator",
        "مدیر پروژه",
        "admin",
        frozenset({"project_admin"}),
    ),
    # Enterprise tier persona. The enterprise_admin role is separate from the
    # project role, exactly as the production Enterprise contract defines it.
    DemoUser(
        "preview-enterprise",
        "Enterprise administrator",
        "مدیر سازمانی",
        "enterprise",
        frozenset({"project_admin", "enterprise_admin"}),
    ),
    # A real account with no project membership. It exercises the first-run
    # creation path against the same authorization policy and project store;
    # it is never added to the seeded fixtures or to other users' projects.
    DemoUser(
        "preview-newcomer",
        "New account (no projects)",
        "حساب تازه (بدون پروژه)",
        "newcomer",
        frozenset({"project_admin"}),
    ),
)
DEMO_USERS_BY_ROLE: Mapping[str, DemoUser] = {
    user.role: user for user in DEMO_USERS
}
DEMO_USER_IDS: tuple[str, ...] = tuple(user.user_id for user in DEMO_USERS)
# Membership of the demo fixtures and of projects created by other demo roles.
# The newcomer stays outside so its first-run state is genuine.
DEMO_PROJECT_MEMBER_USER_IDS: tuple[str, ...] = tuple(
    user.user_id for user in DEMO_USERS if user.role != "newcomer"
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _project_summary(row: tuple[object, ...]) -> ProjectSummary:
    return ProjectSummary(
        project_id=str(row[0]),
        tenant_id=str(row[1]),
        name=str(row[2]),
        revision=int(row[3]),
        description=str(row[4] or ""),
        start_date=None if row[5] is None else str(row[5]),
        date_system=str(row[6] or "gregorian"),
        primary_calendar_id=None if row[7] is None else str(row[7]),
        settings_revision=int(row[8]) if len(row) > 8 else 0,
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
        checked_out_at=None if len(row) <= 21 or row[21] is None else str(row[21]),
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


def _connect(database: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(
        database,
        check_same_thread=False,
        timeout=10.0,
    )
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def _meta_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """CREATE TABLE IF NOT EXISTS preview_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )"""
    )


def _set_meta(connection: sqlite3.Connection, key: str, value: str) -> None:
    connection.execute(
        "INSERT INTO preview_meta(key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def _mark_seeded(connection: sqlite3.Connection) -> None:
    _meta_table(connection)
    _set_meta(connection, "application", PREVIEW_APPLICATION_MARKER)
    _set_meta(connection, "seed_version", PREVIEW_SEED_VERSION)
    _set_meta(connection, "schema_version", str(PREVIEW_SCHEMA_VERSION))
    _set_meta(connection, "seeded_at", utc_now().isoformat())
    connection.commit()


def _verify_owned_database(database: Path) -> None:
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(database)
        application_id = int(
            connection.execute("PRAGMA application_id").fetchone()[0]
        )
        if application_id != PREVIEW_APPLICATION_ID:
            raise PreviewDatabaseError(
                "PREVIEW_DATABASE_NOT_OWNED",
                "The selected database is not a CUBI preview database.",
            )
        row = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='preview_meta'"
        ).fetchone()
        if row is None:
            raise PreviewDatabaseError(
                "PREVIEW_DATABASE_NOT_OWNED",
                "The selected database has no CUBI preview marker.",
            )
        meta = {
            str(key): str(value)
            for key, value in connection.execute(
                "SELECT key, value FROM preview_meta"
            ).fetchall()
        }
        if meta.get("application") != PREVIEW_APPLICATION_MARKER:
            raise PreviewDatabaseError(
                "PREVIEW_DATABASE_NOT_OWNED",
                "The selected database belongs to another application.",
            )
        if meta.get("seed_version") != PREVIEW_SEED_VERSION:
            raise PreviewDatabaseError(
                "PREVIEW_DATABASE_STALE_SEED",
                "The preview seed version is stale; rerun with --reset to create "
                "a backed-up, freshly seeded demo database.",
            )
    except PreviewDatabaseError:
        raise
    except sqlite3.DatabaseError as exc:
        raise PreviewDatabaseError(
            "PREVIEW_DATABASE_UNREADABLE",
            "The selected database cannot be read as SQLite.",
        ) from exc
    finally:
        if connection is not None:
            connection.close()


def _backup_database(database: Path) -> Path:
    backups = database.parent / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    backup = backups / f"{database.stem}-{stamp}.sqlite3"
    suffix = 1
    while backup.exists():
        backup = backups / f"{database.stem}-{stamp}-{suffix}.sqlite3"
        suffix += 1
    source = sqlite3.connect(database)
    try:
        target = sqlite3.connect(backup)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    return backup


def _build_fresh_database(
    database: Path,
    *,
    seed: Callable[[sqlite3.Connection], None],
) -> None:
    database.parent.mkdir(parents=True, exist_ok=True)
    temporary = database.with_name(
        f".{database.name}.tmp-{secrets.token_hex(8)}"
    )
    connection: sqlite3.Connection | None = None
    try:
        connection = sqlite3.connect(temporary)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute(f"PRAGMA application_id = {PREVIEW_APPLICATION_ID}")
        connection.execute(f"PRAGMA user_version = {PREVIEW_SCHEMA_VERSION}")
        seed(connection)
        _mark_seeded(connection)
        connection.commit()
        connection.close()
        connection = None
        os.replace(temporary, database)
    except BaseException:
        if connection is not None:
            connection.close()
        for candidate in (temporary, Path(str(temporary) + "-journal")):
            try:
                candidate.unlink()
            except FileNotFoundError:
                pass
        raise


def open_preview_database(
    database: Path,
    *,
    seed: Callable[[sqlite3.Connection], None],
    reset: bool = False,
) -> sqlite3.Connection:
    """Open a guarded preview database, creating or resetting it safely."""

    database = Path(database).expanduser().resolve()
    if database.exists() and database.stat().st_size > 0:
        try:
            _verify_owned_database(database)
        except PreviewDatabaseError as exc:
            # --reset is the documented recovery from a stale seed, so a stale
            # seed must not block the very reset that replaces it. Ownership and
            # application markers are still verified above.
            if not (reset and exc.code == "PREVIEW_DATABASE_STALE_SEED"):
                raise
        if reset:
            _backup_database(database)
            _build_fresh_database(database, seed=seed)
    else:
        _build_fresh_database(database, seed=seed)
    connection = _connect(database)
    return connection


class PreviewSessionRepository:
    """In-memory opaque demo sessions; no password or production identity."""

    def __init__(self) -> None:
        self._sessions: dict[str, AuthenticatedSession] = {}
        self._lock = threading.RLock()

    def create(
        self,
        user: DemoUser,
        *,
        ttl: timedelta = PREVIEW_SESSION_TTL,
        now: datetime | None = None,
    ) -> AuthenticatedSession:
        created_at = now or utc_now()
        if created_at.tzinfo is None or created_at.utcoffset() is None:
            raise ValueError("SESSION_CLOCK_MUST_BE_TIMEZONE_AWARE")
        session = AuthenticatedSession(
            session_id=secrets.token_urlsafe(32),
            user_id=user.user_id,
            tenant_id=PREVIEW_TENANT_ID,
            roles=user.roles,
            expires_at=created_at + ttl,
        )
        with self._lock:
            self._sessions[session.session_id] = session
        return session

    def get(self, session_id: str) -> AuthenticatedSession | None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if session.expires_at <= utc_now():
                self._sessions.pop(session_id, None)
                return None
            return session

    def active_for_user(self, user_id: str) -> AuthenticatedSession | None:
        """Return a current server-held session for this exact demo user, if any."""
        if not isinstance(user_id, str) or not user_id.strip():
            return None
        now = utc_now()
        with self._lock:
            expired = [
                session_id for session_id, session in self._sessions.items()
                if session.expires_at <= now
            ]
            for session_id in expired:
                self._sessions.pop(session_id, None)
            candidates = [
                session for session in self._sessions.values()
                if session.user_id == user_id and session.expires_at > now
            ]
            return max(candidates, key=lambda session: session.expires_at, default=None)

    def revoke(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def count(self) -> int:
        with self._lock:
            return len(self._sessions)


class PreviewStore:
    """Demo project/membership persistence kept separate from domain records."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS preview_project (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                wbs_json TEXT NOT NULL,
                demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                start_date TEXT,
                date_system TEXT NOT NULL DEFAULT 'gregorian',
                primary_calendar_id TEXT,
                settings_revision INTEGER NOT NULL DEFAULT 0,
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
                increment_activity_id INTEGER NOT NULL DEFAULT 0,
                checkout_state TEXT NOT NULL DEFAULT 'checked_in',
                checked_out_by TEXT NOT NULL DEFAULT '',
                checked_out_at TEXT,
                PRIMARY KEY (tenant_id, project_id)
            );
            CREATE TABLE IF NOT EXISTS preview_project_status_event (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                from_status TEXT NOT NULL,
                to_status TEXT NOT NULL,
                actor_user_id TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                settings_revision INTEGER NOT NULL,
                PRIMARY KEY (tenant_id, project_id, event_id),
                FOREIGN KEY (tenant_id, project_id)
                    REFERENCES preview_project(tenant_id, project_id)
                    ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_preview_project_status_event
                ON preview_project_status_event(tenant_id, project_id, settings_revision);
            CREATE TABLE IF NOT EXISTS preview_project_defaults_event (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                event_id TEXT NOT NULL,
                activity_id TEXT NOT NULL,
                applied_activity_type TEXT NOT NULL DEFAULT '',
                applied_percent_complete_type TEXT NOT NULL DEFAULT '',
                applied_duration_type TEXT NOT NULL DEFAULT '',
                applied_cost_account_id TEXT NOT NULL DEFAULT '',
                actor_user_id TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, event_id),
                FOREIGN KEY (tenant_id, project_id)
                    REFERENCES preview_project(tenant_id, project_id)
                    ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_preview_project_defaults_event
                ON preview_project_defaults_event(tenant_id, project_id, recorded_at);
            CREATE TABLE IF NOT EXISTS preview_project_member (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                project_role TEXT NOT NULL DEFAULT 'viewer',
                PRIMARY KEY (tenant_id, project_id, user_id),
                FOREIGN KEY (tenant_id, project_id)
                    REFERENCES preview_project(tenant_id, project_id)
                    ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS preview_enterprise_team (
                tenant_id TEXT NOT NULL,
                team_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                PRIMARY KEY (tenant_id, team_id)
            );
            CREATE TABLE IF NOT EXISTS preview_enterprise_team_membership (
                tenant_id TEXT NOT NULL,
                team_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                project_role TEXT NOT NULL DEFAULT 'viewer'
                    CHECK (project_role IN ('viewer','planner','project_admin')),
                status TEXT NOT NULL DEFAULT 'active',
                scope_project_ids_json TEXT NOT NULL DEFAULT '[]',
                PRIMARY KEY (tenant_id, team_id, user_id),
                FOREIGN KEY (tenant_id, team_id)
                    REFERENCES preview_enterprise_team(tenant_id, team_id)
                    ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS enterprise_records (
                tenant_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                record_id TEXT NOT NULL,
                revision INTEGER NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT,
                created_by_user_id TEXT NOT NULL,
                deleted_at TEXT,
                PRIMARY KEY (tenant_id, kind, record_id)
            );
            CREATE TABLE IF NOT EXISTS cubi_reference_project (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                source_sha256 TEXT NOT NULL,
                project_revision INTEGER NOT NULL,
                registered_at TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id)
            );
            """
        )
        member_columns = {
            str(row[1])
            for row in self.connection.execute("PRAGMA table_info(preview_project_member)")
        }
        if "project_role" not in member_columns:
            self.connection.execute(
                "ALTER TABLE preview_project_member "
                "ADD COLUMN project_role TEXT NOT NULL DEFAULT 'viewer'"
            )
            # One-member projects are recoverable as personal projects only if
            # no active organization assignment explicitly scopes that project.
            self.connection.execute(
                """
                UPDATE preview_project_member AS m
                SET project_role='owner'
                WHERE (SELECT COUNT(*) FROM preview_project_member same
                       WHERE same.tenant_id=m.tenant_id AND same.project_id=m.project_id)=1
                  AND NOT EXISTS (
                      SELECT 1 FROM cubi_reference_project r
                      WHERE r.tenant_id=m.tenant_id AND r.project_id=m.project_id
                  )
                  AND NOT EXISTS (
                      SELECT 1 FROM preview_enterprise_team_membership tm
                      JOIN preview_enterprise_team t
                        ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id
                      JOIN json_each(tm.scope_project_ids_json) scoped
                        ON scoped.value=m.project_id
                      WHERE tm.tenant_id=m.tenant_id AND tm.status='active'
                        AND t.status='active'
                  )
                """
            )
        team_columns = {
            str(row[1])
            for row in self.connection.execute("PRAGMA table_info(preview_enterprise_team_membership)")
        }
        if "project_role" not in team_columns:
            self.connection.execute(
                "ALTER TABLE preview_enterprise_team_membership "
                "ADD COLUMN project_role TEXT NOT NULL DEFAULT 'viewer'"
            )
        # Older Preview deployments did not persist enterprise team rows.
        # These tables are the SQLite counterpart to the PostgreSQL membership
        # contract; account roles are never copied into project grants.
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS preview_enterprise_membership_user "
            "ON preview_enterprise_team_membership(tenant_id,user_id,status)"
        )
        self.connection.execute("DROP VIEW IF EXISTS preview_project_scoped_membership")
        self.connection.execute(
            """
            CREATE VIEW preview_project_scoped_membership AS
            SELECT
                er.tenant_id AS tenant_id,
                json_extract(er.payload_json, '$.user_id') AS user_id,
                COALESCE(json_extract(er.payload_json, '$.project_role'), 'viewer') AS project_role,
                COALESCE(json_extract(er.payload_json, '$.status'), 'active') AS status,
                scoped.value AS project_id
            FROM enterprise_records er,
                 json_each(COALESCE(json_extract(er.payload_json, '$.scope_project_ids'), '[]')) scoped
            WHERE er.kind='memberships' AND er.deleted_at IS NULL
            """
        )
        # Existing preview databases predate project metadata; add the columns in
        # place instead of discarding user-created projects.
        existing_columns = {
            str(row[1])
            for row in self.connection.execute("PRAGMA table_info(preview_project)")
        }
        for column, ddl in (
            (
                "description",
                "ALTER TABLE preview_project ADD COLUMN description TEXT NOT NULL DEFAULT ''",
            ),
            ("start_date", "ALTER TABLE preview_project ADD COLUMN start_date TEXT"),
            (
                "date_system",
                "ALTER TABLE preview_project ADD COLUMN date_system TEXT NOT NULL DEFAULT 'gregorian'",
            ),
            (
                "primary_calendar_id",
                "ALTER TABLE preview_project ADD COLUMN primary_calendar_id TEXT",
            ),
            (
                "settings_revision",
                "ALTER TABLE preview_project ADD COLUMN settings_revision INTEGER NOT NULL DEFAULT 0",
            ),
            (
                "status",
                "ALTER TABLE preview_project ADD COLUMN status TEXT NOT NULL DEFAULT 'active'",
            ),
            (
                "business_domain",
                "ALTER TABLE preview_project ADD COLUMN business_domain TEXT NOT NULL DEFAULT ''",
            ),
            (
                "obs_responsible_manager",
                "ALTER TABLE preview_project ADD COLUMN obs_responsible_manager TEXT NOT NULL DEFAULT ''",
            ),
            (
                "website_url",
                "ALTER TABLE preview_project ADD COLUMN website_url TEXT NOT NULL DEFAULT ''",
            ),
            (
                "default_activity_type",
                "ALTER TABLE preview_project ADD COLUMN default_activity_type TEXT NOT NULL DEFAULT 'Task Dependent'",
            ),
            (
                "default_percent_complete_type",
                "ALTER TABLE preview_project ADD COLUMN default_percent_complete_type TEXT NOT NULL DEFAULT 'DURATION'",
            ),
            (
                "default_duration_type",
                "ALTER TABLE preview_project ADD COLUMN default_duration_type TEXT NOT NULL DEFAULT 'Fixed Duration & Units'",
            ),
            (
                "default_cost_account_id",
                "ALTER TABLE preview_project ADD COLUMN default_cost_account_id TEXT NOT NULL DEFAULT ''",
            ),
            (
                "obs_id",
                "ALTER TABLE preview_project ADD COLUMN obs_id TEXT NOT NULL DEFAULT ''",
            ),
            (
                "activity_id_prefix",
                "ALTER TABLE preview_project ADD COLUMN activity_id_prefix TEXT NOT NULL DEFAULT ''",
            ),
            (
                "activity_id_suffix",
                "ALTER TABLE preview_project ADD COLUMN activity_id_suffix TEXT NOT NULL DEFAULT ''",
            ),
            (
                "activity_id_increment",
                "ALTER TABLE preview_project ADD COLUMN activity_id_increment INTEGER NOT NULL DEFAULT 10",
            ),
            (
                "increment_activity_id",
                "ALTER TABLE preview_project ADD COLUMN increment_activity_id INTEGER NOT NULL DEFAULT 0",
            ),
            (
                "checkout_state",
                "ALTER TABLE preview_project ADD COLUMN checkout_state TEXT NOT NULL DEFAULT 'checked_in'",
            ),
            (
                "checked_out_by",
                "ALTER TABLE preview_project ADD COLUMN checked_out_by TEXT NOT NULL DEFAULT ''",
            ),
            (
                "checked_out_at",
                "ALTER TABLE preview_project ADD COLUMN checked_out_at TEXT",
            ),
        ):
            if column not in existing_columns:
                self.connection.execute(ddl)
        self.connection.commit()

    def project_exists(self, tenant_id: str, project_id: str) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM preview_project WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        return row is not None

    def insert_project(
        self,
        *,
        tenant_id: str,
        project_id: str,
        name: str,
        revision: int,
        wbs_by_activity: Mapping[str, str],
        demo: bool,
        created_at: datetime,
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
        commit: bool = True,
    ) -> None:
        if not tenant_id.strip() or not project_id.strip() or not name.strip():
            raise ValueError("PREVIEW_PROJECT_IDENTITY_REQUIRED")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 0:
            raise ValueError("PREVIEW_PROJECT_REVISION_INVALID")
        if created_at.tzinfo is None or created_at.utcoffset() is None:
            raise ValueError("PREVIEW_PROJECT_CLOCK_MUST_BE_TIMEZONE_AWARE")
        wbs = {
            str(key): str(value)
            for key, value in wbs_by_activity.items()
            if isinstance(key, str) and key.strip() and isinstance(value, str)
        }
        owns_transaction = not self.connection.in_transaction
        self.connection.execute(
            "INSERT INTO preview_project "
            "(tenant_id, project_id, name, project_revision, wbs_json, demo, created_at, "
            "description, start_date, date_system, primary_calendar_id, settings_revision, "
            "business_domain, obs_responsible_manager, website_url, "
            "default_activity_type, default_percent_complete_type, "
            "default_duration_type, default_cost_account_id, obs_id, activity_id_prefix, "
            "activity_id_suffix, activity_id_increment, increment_activity_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                tenant_id,
                project_id,
                name,
                revision,
                json.dumps(wbs, ensure_ascii=False, sort_keys=True),
                1 if demo else 0,
                created_at.isoformat(),
                description,
                start_date,
                date_system,
                primary_calendar_id,
                0,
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
                1 if increment_activity_id else 0,
            ),
        )
        if owns_transaction:
            self.connection.commit()

    def add_members(
        self,
        tenant_id: str,
        project_id: str,
        user_ids: Iterable[str],
        *,
        project_roles: Mapping[str, str] | None = None,
        commit: bool = True,
    ) -> None:
        owns_transaction = not self.connection.in_transaction
        role_map = dict(project_roles or {})
        allowed_roles = {"owner", "project_admin", "planner", "viewer"}
        for user_id in sorted(set(user_ids)):
            if not isinstance(user_id, str) or not user_id.strip():
                continue
            role = role_map.get(user_id, "viewer")
            if role not in allowed_roles:
                raise ValueError("PROJECT_MEMBERSHIP_ROLE_INVALID")
            self.connection.execute(
                "INSERT INTO preview_project_member "
                "(tenant_id, project_id, user_id, project_role) VALUES (?,?,?,?) "
                "ON CONFLICT(tenant_id, project_id, user_id) DO UPDATE "
                "SET project_role=excluded.project_role",
                (tenant_id, project_id, user_id, role),
            )
        if owns_transaction and commit:
            self.connection.commit()

    def _organization_project_roles(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> frozenset[str]:
        rows = self.connection.execute(
            "SELECT project_role FROM preview_project_scoped_membership "
            "WHERE tenant_id=? AND user_id=? AND status='active' AND project_id=?",
            (tenant_id, user_id, project_id),
        ).fetchall()
        rows = tuple(rows) + tuple(self.connection.execute(
            "SELECT tm.project_role FROM preview_enterprise_team_membership tm "
            "JOIN preview_enterprise_team t "
            "ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
            "WHERE tm.tenant_id=? AND tm.user_id=? "
            "AND tm.status='active' AND t.status='active' "
            "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) "
            "WHERE value=?)",
            (tenant_id, user_id, project_id),
        ).fetchall())
        # Enterprise role and project role are distinct. Only the explicit
        # project_role field grants Engineering project capabilities.
        roles = {
            str(row[0] or "viewer")
            if str(row[0] or "viewer") in {"viewer", "planner", "project_admin"}
            else "viewer"
            for row in rows
        }
        if "project_admin" in roles:
            return frozenset({"project_admin"})
        if "planner" in roles:
            return frozenset({"planner"})
        return frozenset({"viewer"}) if roles else frozenset()

    def project_roles_for_user(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> frozenset[str]:
        if self.is_shared_reference_project(tenant_id, project_id):
            return frozenset({"viewer"})
        org_roles = self._organization_project_roles(tenant_id, project_id, user_id)
        if org_roles:
            return org_roles
        row = self.connection.execute(
            "SELECT project_role FROM preview_project_member "
            "WHERE tenant_id=? AND project_id=? AND user_id=?",
            (tenant_id, project_id, user_id),
        ).fetchone()
        return frozenset() if row is None else frozenset({str(row[0] or "viewer")})

    def is_personal_owner(self, tenant_id: str, project_id: str, user_id: str) -> bool:
        if self.is_shared_reference_project(tenant_id, project_id):
            return False
        return self.project_roles_for_user(tenant_id, project_id, user_id) == frozenset({"owner"})

    def member_ids(self, tenant_id: str, project_id: str) -> tuple[str, ...]:
        rows = self.connection.execute(
            "SELECT user_id FROM preview_project_member "
            "WHERE tenant_id=? AND project_id=? ORDER BY user_id",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(str(row[0]) for row in rows)

    def list_for_user(
        self, tenant_id: str, user_id: str
    ) -> tuple[ProjectSummary, ...]:
        rows = self.connection.execute(
            "SELECT p.project_id, p.tenant_id, p.name, p.project_revision, "
            "p.description, p.start_date, p.date_system, p.primary_calendar_id, "
            "p.settings_revision, p.status, p.business_domain, "
            "p.obs_responsible_manager, p.website_url, "
            "p.default_activity_type, p.default_percent_complete_type, "
            "p.activity_id_prefix, p.activity_id_suffix, p.activity_id_increment, "
            "p.increment_activity_id, p.checkout_state, "
            "p.checked_out_by, p.checked_out_at, p.default_duration_type, "
            "p.default_cost_account_id, p.obs_id "
            "FROM preview_project p "
            "WHERE p.tenant_id=? AND (EXISTS ("
            "SELECT 1 FROM preview_project_member m "
            "WHERE m.tenant_id=p.tenant_id AND m.project_id=p.project_id AND m.user_id=?) "
            "OR EXISTS ("
            "SELECT 1 FROM preview_enterprise_team_membership tm "
            "JOIN preview_enterprise_team t ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
            "WHERE tm.tenant_id=p.tenant_id AND tm.user_id=? "
            "AND tm.status='active' AND t.status='active' "
            "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) WHERE value=p.project_id)) "
            "OR EXISTS ("
            "SELECT 1 FROM preview_project_scoped_membership sm "
            "WHERE sm.tenant_id=p.tenant_id AND sm.user_id=? "
            "AND sm.status='active' AND sm.project_id=p.project_id) "
            "OR EXISTS ("
            "SELECT 1 FROM cubi_reference_project r "
            "WHERE r.tenant_id=p.tenant_id AND r.project_id=p.project_id "
            "AND r.project_id <> 'CUBI-DAM-001')) "
            "ORDER BY p.name COLLATE NOCASE, p.project_id",
            (tenant_id, user_id, user_id, user_id),
        ).fetchall()
        return tuple(_project_summary(row) for row in rows)

    def list_for_tenant(self, tenant_id: str) -> tuple[ProjectSummary, ...]:
        """List every tenant project for the platform owner (no membership)."""
        rows = self.connection.execute(
            "SELECT p.project_id, p.tenant_id, p.name, p.project_revision, "
            "p.description, p.start_date, p.date_system, p.primary_calendar_id, "
            "p.settings_revision, p.status, p.business_domain, "
            "p.obs_responsible_manager, p.website_url, "
            "p.default_activity_type, p.default_percent_complete_type, "
            "p.activity_id_prefix, p.activity_id_suffix, p.activity_id_increment, "
            "p.increment_activity_id, p.checkout_state, "
            "p.checked_out_by, p.checked_out_at, p.default_duration_type, "
            "p.default_cost_account_id, p.obs_id "
            "FROM preview_project p "
            "WHERE p.tenant_id=? AND NOT (p.project_id='CUBI-DAM-001' AND EXISTS ("
            "SELECT 1 FROM cubi_reference_project r "
            "WHERE r.tenant_id=p.tenant_id AND r.project_id=p.project_id)) "
            "ORDER BY p.name COLLATE NOCASE, p.project_id",
            (tenant_id,),
        ).fetchall()
        return tuple(_project_summary(row) for row in rows)

    def get_for_tenant(
        self, tenant_id: str, project_id: str
    ) -> ProjectSummary | None:
        """Resolve one tenant project for the platform owner (no membership)."""
        row = self.connection.execute(
            "SELECT p.project_id, p.tenant_id, p.name, p.project_revision, "
            "p.description, p.start_date, p.date_system, p.primary_calendar_id, "
            "p.settings_revision, p.status, p.business_domain, "
            "p.obs_responsible_manager, p.website_url, "
            "p.default_activity_type, p.default_percent_complete_type, "
            "p.activity_id_prefix, p.activity_id_suffix, p.activity_id_increment, "
            "p.increment_activity_id, p.checkout_state, "
            "p.checked_out_by, p.checked_out_at, p.default_duration_type, "
            "p.default_cost_account_id, p.obs_id "
            "FROM preview_project p "
            "WHERE p.tenant_id=? AND p.project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        return None if row is None else _project_summary(row)

    def list_shared_reference_for_user(self, tenant_id: str) -> tuple[ProjectSummary, ...]:
        rows = self.connection.execute(
            "SELECT p.project_id, p.tenant_id, p.name, p.project_revision, "
            "p.description, p.start_date, p.date_system, p.primary_calendar_id, "
            "p.settings_revision, p.status, p.business_domain, "
            "p.obs_responsible_manager, p.website_url, "
            "p.default_activity_type, p.default_percent_complete_type, "
            "p.activity_id_prefix, p.activity_id_suffix, p.activity_id_increment, "
            "p.increment_activity_id, p.checkout_state, "
            "p.checked_out_by, p.checked_out_at, p.default_duration_type, "
            "p.default_cost_account_id, p.obs_id "
            "FROM preview_project p WHERE p.tenant_id=? AND p.project_id='CUBI-DAM-001' AND EXISTS ("
            "SELECT 1 FROM cubi_reference_project r "
            "WHERE r.tenant_id=p.tenant_id AND r.project_id=p.project_id) "
            "ORDER BY p.name COLLATE NOCASE, p.project_id",
            (tenant_id,),
        ).fetchall()
        return tuple(_project_summary(row) for row in rows)

    def is_shared_reference_project(self, tenant_id: str, project_id: str) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM cubi_reference_project WHERE tenant_id=? AND project_id=? AND project_id='CUBI-DAM-001'",
            (tenant_id, project_id),
        ).fetchone()
        return row is not None

    def get_for_user(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> ProjectSummary | None:
        row = self.connection.execute(
            "SELECT p.project_id, p.tenant_id, p.name, p.project_revision, "
            "p.description, p.start_date, p.date_system, p.primary_calendar_id, "
            "p.settings_revision, p.status, p.business_domain, "
            "p.obs_responsible_manager, p.website_url, "
            "p.default_activity_type, p.default_percent_complete_type, "
            "p.activity_id_prefix, p.activity_id_suffix, p.activity_id_increment, "
            "p.increment_activity_id, p.checkout_state, "
            "p.checked_out_by, p.checked_out_at, p.default_duration_type, "
            "p.default_cost_account_id, p.obs_id "
            "FROM preview_project p "
            "WHERE p.tenant_id=? AND p.project_id=? AND (EXISTS ("
            "SELECT 1 FROM preview_project_member m "
            "WHERE m.tenant_id=p.tenant_id AND m.project_id=p.project_id AND m.user_id=?) "
            "OR EXISTS ("
            "SELECT 1 FROM preview_enterprise_team_membership tm "
            "JOIN preview_enterprise_team t ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
            "WHERE tm.tenant_id=p.tenant_id AND tm.user_id=? "
            "AND tm.status='active' AND t.status='active' "
            "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) WHERE value=p.project_id)) "
            "OR EXISTS ("
            "SELECT 1 FROM preview_project_scoped_membership sm "
            "WHERE sm.tenant_id=p.tenant_id AND sm.user_id=? "
            "AND sm.status='active' AND sm.project_id=p.project_id) "
            "OR EXISTS ("
            "SELECT 1 FROM cubi_reference_project r "
            "WHERE r.tenant_id=p.tenant_id AND r.project_id=p.project_id))",
            (tenant_id, project_id, user_id, user_id, user_id),
        ).fetchone()
        if row is None:
            return None
        return _project_summary(row)

    def checkout_holder(self, tenant_id: str, project_id: str) -> str | None:
        """Return the user holding the exclusive checkout lease, if any."""
        row = self.connection.execute(
            "SELECT checkout_state, checked_out_by FROM preview_project "
            "WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        if row is None or str(row[0]) != "checked_out":
            return None
        holder = str(row[1] or "").strip()
        return holder or None

    def update_project(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        expected_revision: int,
        name: str,
        description: str,
        start_date: str | None,
        date_system: str,
        primary_calendar_id: str | None,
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
    ) -> bool:
        """Apply a configuration-revision-guarded metadata update.

        ``expected_revision`` compares against ``settings_revision`` so that
        renaming a project never invalidates the workspace data revision that
        WBS, activity and relationship rows are stamped with.

        Returns ``False`` when the row is missing, the caller is not a member,
        or the stored configuration revision no longer matches
        ``expected_revision``. The caller distinguishes the cases by re-reading
        the project.
        """
        if not tenant_id.strip() or not project_id.strip() or not name.strip():
            raise ValueError("PREVIEW_PROJECT_IDENTITY_REQUIRED")
        if (
            isinstance(expected_revision, bool)
            or not isinstance(expected_revision, int)
            or expected_revision < 0
        ):
            raise ValueError("PREVIEW_PROJECT_REVISION_INVALID")
        owns_transaction = not self.connection.in_transaction
        cursor = self.connection.execute(
            "UPDATE preview_project SET name=?, description=?, start_date=?, "
            "date_system=?, primary_calendar_id=?, "
            "business_domain=COALESCE(?, business_domain), "
            "obs_responsible_manager=COALESCE(?, obs_responsible_manager), "
            "website_url=COALESCE(?, website_url), "
            "default_activity_type=COALESCE(?, default_activity_type), "
            "default_percent_complete_type=COALESCE(?, default_percent_complete_type), "
            "default_duration_type=COALESCE(?, default_duration_type), "
            "default_cost_account_id=COALESCE(?, default_cost_account_id), "
            "obs_id=COALESCE(?, obs_id), "
            "activity_id_prefix=COALESCE(?, activity_id_prefix), "
            "activity_id_suffix=COALESCE(?, activity_id_suffix), "
            "activity_id_increment=COALESCE(?, activity_id_increment), "
            "increment_activity_id=COALESCE(?, increment_activity_id), "
            "settings_revision=settings_revision+1 "
            "WHERE tenant_id=? AND project_id=? AND settings_revision=? "
            "AND (?=1 OR (EXISTS ("
            "SELECT 1 FROM preview_project_member m "
            "WHERE m.tenant_id=preview_project.tenant_id "
            "AND m.project_id=preview_project.project_id AND m.user_id=?) "
            "OR EXISTS ("
            "SELECT 1 FROM preview_enterprise_team_membership tm "
            "JOIN preview_enterprise_team t "
            "ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
            "WHERE tm.tenant_id=preview_project.tenant_id AND tm.user_id=? "
            "AND tm.status='active' AND t.status='active' "
            "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) "
            "WHERE value=preview_project.project_id)) OR EXISTS ("
            "SELECT 1 FROM preview_project_scoped_membership sm "
            "WHERE sm.tenant_id=preview_project.tenant_id AND sm.user_id=? "
            "AND sm.status='active' AND sm.project_id=preview_project.project_id)))",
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
                None if increment_activity_id is None else (1 if increment_activity_id else 0),
                tenant_id,
                project_id,
                expected_revision,
                1 if platform_owner else 0,
                user_id,
                user_id,
                user_id,
            ),
        )
        updated = cursor.rowcount == 1
        if owns_transaction:
            self.connection.commit()
        return updated

    def set_project_status(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        status: str,
        expected_revision: int,
        actor_user_id: str,
        recorded_at: datetime,
        platform_owner: bool = False,
    ) -> bool:
        """Apply a status change and append its event in one transaction.

        Returns ``False`` when the caller is not a member, the project is gone,
        or the stored configuration revision no longer matches. Setting the
        status a project already has returns ``True`` without a revision bump
        or a second event, so a retried request is idempotent.
        """
        if not tenant_id.strip() or not project_id.strip() or not user_id.strip():
            raise ValueError("PREVIEW_PROJECT_IDENTITY_REQUIRED")
        if status not in PROJECT_STATUSES:
            raise ValueError("PREVIEW_PROJECT_STATUS_INVALID")
        if not actor_user_id.strip():
            raise ValueError("PREVIEW_PROJECT_STATUS_ACTOR_REQUIRED")
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 0:
            raise ValueError("PREVIEW_PROJECT_REVISION_INVALID")
        if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
            raise ValueError("PREVIEW_PROJECT_CLOCK_MUST_BE_TIMEZONE_AWARE")
        owns_transaction = not self.connection.in_transaction
        if owns_transaction:
            self.connection.execute("BEGIN IMMEDIATE")
        try:
            row = self.connection.execute(
                "SELECT p.status, p.settings_revision FROM preview_project p "
                "WHERE p.tenant_id=? AND p.project_id=? AND (?=1 OR (EXISTS ("
                "SELECT 1 FROM preview_project_member m "
                "WHERE m.tenant_id=p.tenant_id AND m.project_id=p.project_id "
                "AND m.user_id=?) OR EXISTS ("
                "SELECT 1 FROM preview_enterprise_team_membership tm "
                "JOIN preview_enterprise_team t ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
                "WHERE tm.tenant_id=p.tenant_id AND tm.user_id=? "
                "AND tm.status='active' AND t.status='active' "
                "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) "
                "WHERE value=p.project_id)) OR EXISTS ("
                "SELECT 1 FROM preview_project_scoped_membership sm "
                "WHERE sm.tenant_id=p.tenant_id AND sm.user_id=? "
                "AND sm.status='active' AND sm.project_id=p.project_id)))",
                (tenant_id, project_id, 1 if platform_owner else 0, user_id, user_id, user_id),
            ).fetchone()
            if row is None:
                if owns_transaction:
                    self.connection.rollback()
                return False
            from_status = str(row[0] or "active")
            current_revision = int(row[1])
            if from_status == status:
                if owns_transaction:
                    self.connection.commit()
                return True
            if current_revision != expected_revision:
                if owns_transaction:
                    self.connection.rollback()
                return False
            cursor = self.connection.execute(
                "UPDATE preview_project SET status=?, settings_revision=settings_revision+1 "
                "WHERE tenant_id=? AND project_id=? AND settings_revision=? AND "
                "(?=1 OR (EXISTS (SELECT 1 FROM preview_project_member m "
                "WHERE m.tenant_id=preview_project.tenant_id "
                "AND m.project_id=preview_project.project_id AND m.user_id=?) "
                "OR EXISTS (SELECT 1 FROM preview_enterprise_team_membership tm "
                "JOIN preview_enterprise_team t ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
                "WHERE tm.tenant_id=preview_project.tenant_id AND tm.user_id=? "
                "AND tm.status='active' AND t.status='active' "
                "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) "
                "WHERE value=preview_project.project_id)) OR EXISTS ("
                "SELECT 1 FROM preview_project_scoped_membership sm "
                "WHERE sm.tenant_id=preview_project.tenant_id AND sm.user_id=? "
                "AND sm.status='active' AND sm.project_id=preview_project.project_id)))",
                (status, tenant_id, project_id, expected_revision, 1 if platform_owner else 0, user_id, user_id, user_id),
            )
            if cursor.rowcount != 1:
                if owns_transaction:
                    self.connection.rollback()
                return False
            new_revision = expected_revision + 1
            event_id = f"{project_id}@{new_revision}"
            self.connection.execute(
                "INSERT INTO preview_project_status_event "
                "(tenant_id, project_id, event_id, from_status, to_status, "
                "actor_user_id, recorded_at, settings_revision) "
                "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                (
                    tenant_id,
                    project_id,
                    event_id,
                    from_status,
                    status,
                    actor_user_id,
                    recorded_at.isoformat(),
                    new_revision,
                ),
            )
            stored = self.connection.execute(
                "SELECT from_status, to_status FROM preview_project_status_event "
                "WHERE tenant_id=? AND project_id=? AND event_id=?",
                (tenant_id, project_id, event_id),
            ).fetchone()
            if stored is None or str(stored[0]) != from_status or str(stored[1]) != status:
                raise ValueError("PREVIEW_PROJECT_STATUS_READBACK_MISMATCH")
            if owns_transaction:
                self.connection.commit()
            return True
        except Exception:
            if owns_transaction and self.connection.in_transaction:
                self.connection.rollback()
            raise

    def set_project_checkout(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        checked_out: bool,
        expected_revision: int,
        actor_user_id: str,
        changed_at: datetime,
        platform_owner: bool = False,
    ) -> bool:
        """Apply an exclusive checkout lease under the configuration revision.

        The conditional update makes the transition atomic: a second user can
        never overwrite an existing lease even when both requests read the same
        unlocked row first. Returns ``False`` when the row is missing, the
        caller is not a member, the revision is stale, or the lease belongs to
        another user.
        """
        if not tenant_id.strip() or not project_id.strip() or not user_id.strip():
            raise ValueError("PREVIEW_PROJECT_IDENTITY_REQUIRED")
        if not actor_user_id.strip():
            raise ValueError("PREVIEW_PROJECT_CHECKOUT_ACTOR_REQUIRED")
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 0:
            raise ValueError("PREVIEW_PROJECT_REVISION_INVALID")
        if changed_at.tzinfo is None or changed_at.utcoffset() is None:
            raise ValueError("PREVIEW_PROJECT_CLOCK_MUST_BE_TIMEZONE_AWARE")
        if checked_out:
            next_state = "checked_out"
            next_owner = actor_user_id
            next_at: str | None = changed_at.isoformat()
            lease_condition = "checkout_state='checked_in'"
            lease_values: tuple[object, ...] = ()
        else:
            next_state = "checked_in"
            next_owner = ""
            next_at = None
            lease_condition = "checkout_state='checked_out' AND checked_out_by=?"
            lease_values = (actor_user_id,)
        owns_transaction = not self.connection.in_transaction
        cursor = self.connection.execute(
            "UPDATE preview_project SET checkout_state=?, checked_out_by=?, "
            "checked_out_at=?, settings_revision=settings_revision+1 "
            "WHERE tenant_id=? AND project_id=? AND settings_revision=? "
            "AND " + lease_condition + " AND (?=1 OR (EXISTS ("
            "SELECT 1 FROM preview_project_member m "
            "WHERE m.tenant_id=preview_project.tenant_id "
            "AND m.project_id=preview_project.project_id AND m.user_id=?) "
            "OR EXISTS (SELECT 1 FROM preview_enterprise_team_membership tm "
            "JOIN preview_enterprise_team t ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
            "WHERE tm.tenant_id=preview_project.tenant_id AND tm.user_id=? "
            "AND tm.status='active' AND t.status='active' "
            "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) "
            "WHERE value=preview_project.project_id)) OR EXISTS ("
            "SELECT 1 FROM preview_project_scoped_membership sm "
            "WHERE sm.tenant_id=preview_project.tenant_id AND sm.user_id=? "
            "AND sm.status='active' AND sm.project_id=preview_project.project_id)))",
            (
                next_state,
                next_owner,
                next_at,
                tenant_id,
                project_id,
                expected_revision,
                *lease_values,
                1 if platform_owner else 0,
                user_id,
                user_id,
                user_id,
            ),
        )
        updated = cursor.rowcount == 1
        if owns_transaction:
            self.connection.commit()
        return updated

    def project_status_history(
        self, tenant_id: str, project_id: str, user_id: str, *, platform_owner: bool = False
    ) -> tuple[ProjectStatusEvent, ...]:
        rows = self.connection.execute(
            "SELECT e.event_id, e.from_status, e.to_status, e.actor_user_id, "
            "e.recorded_at, e.settings_revision "
            "FROM preview_project_status_event e "
            "WHERE e.tenant_id=? AND e.project_id=? AND (?=1 OR (EXISTS ("
            "SELECT 1 FROM preview_project_member m "
            "WHERE m.tenant_id=e.tenant_id AND m.project_id=e.project_id AND m.user_id=?) "
            "OR EXISTS (SELECT 1 FROM preview_enterprise_team_membership tm "
            "JOIN preview_enterprise_team t ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
            "WHERE tm.tenant_id=e.tenant_id AND tm.user_id=? "
            "AND tm.status='active' AND t.status='active' "
            "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) "
            "WHERE value=e.project_id)) OR EXISTS ("
            "SELECT 1 FROM preview_project_scoped_membership sm "
            "WHERE sm.tenant_id=e.tenant_id AND sm.user_id=? "
            "AND sm.status='active' AND sm.project_id=e.project_id))) "
            "ORDER BY e.settings_revision ASC, e.recorded_at ASC, e.event_id ASC",
            (tenant_id, project_id, 1 if platform_owner else 0, user_id, user_id, user_id),
        ).fetchall()
        return tuple(
            ProjectStatusEvent(
                tenant_id=tenant_id,
                project_id=project_id,
                event_id=str(row[0]),
                from_status=str(row[1]),
                to_status=str(row[2]),
                actor_user_id=str(row[3]),
                recorded_at=datetime.fromisoformat(str(row[4])),
                settings_revision=int(row[5]),
            )
            for row in rows
        )

    def record_project_defaults_application(
        self,
        tenant_id: str,
        project_id: str,
        user_id: str,
        *,
        activity_id: str,
        applied_activity_type: str,
        applied_percent_complete_type: str,
        applied_duration_type: str,
        applied_cost_account_id: str,
        actor_user_id: str,
        recorded_at: datetime,
    ) -> ProjectDefaultsApplicationEvent:
        """Append one defaults-application event; never updates an existing row."""
        if not tenant_id.strip() or not project_id.strip() or not user_id.strip():
            raise ValueError("PREVIEW_PROJECT_IDENTITY_REQUIRED")
        if not activity_id.strip() or not actor_user_id.strip():
            raise ValueError("PREVIEW_PROJECT_DEFAULTS_EVENT_REQUIRED")
        if recorded_at.tzinfo is None or recorded_at.utcoffset() is None:
            raise ValueError("PREVIEW_PROJECT_CLOCK_MUST_BE_TIMEZONE_AWARE")
        event = ProjectDefaultsApplicationEvent(
            tenant_id=tenant_id,
            project_id=project_id,
            event_id=f"{project_id}@{activity_id}",
            activity_id=activity_id,
            applied_activity_type=applied_activity_type,
            applied_percent_complete_type=applied_percent_complete_type,
            applied_duration_type=applied_duration_type,
            applied_cost_account_id=applied_cost_account_id,
            actor_user_id=actor_user_id,
            recorded_at=recorded_at,
        )
        event.validate()
        owns_transaction = not self.connection.in_transaction
        try:
            self.connection.execute(
                "INSERT INTO preview_project_defaults_event "
                "(tenant_id, project_id, event_id, activity_id, "
                "applied_activity_type, applied_percent_complete_type, "
                "applied_duration_type, applied_cost_account_id, "
                "actor_user_id, recorded_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT DO NOTHING",
                (
                    tenant_id,
                    project_id,
                    event.event_id,
                    activity_id,
                    applied_activity_type,
                    applied_percent_complete_type,
                    applied_duration_type,
                    applied_cost_account_id,
                    actor_user_id,
                    recorded_at.isoformat(),
                ),
            )
            row = self.connection.execute(
                "SELECT activity_id, applied_activity_type, "
                "applied_percent_complete_type, applied_duration_type, "
                "applied_cost_account_id, actor_user_id, recorded_at "
                "FROM preview_project_defaults_event "
                "WHERE tenant_id=? AND project_id=? AND event_id=?",
                (tenant_id, project_id, event.event_id),
            ).fetchone()
            if row is None:
                raise ValueError("PREVIEW_PROJECT_DEFAULTS_EVENT_MISSING")
            if owns_transaction:
                self.connection.commit()
        except Exception:
            if owns_transaction:
                self.connection.rollback()
            raise
        return ProjectDefaultsApplicationEvent(
            tenant_id=tenant_id,
            project_id=project_id,
            event_id=event.event_id,
            activity_id=str(row[0]),
            applied_activity_type=str(row[1]),
            applied_percent_complete_type=str(row[2]),
            applied_duration_type=str(row[3]),
            applied_cost_account_id=str(row[4]),
            actor_user_id=str(row[5]),
            recorded_at=datetime.fromisoformat(str(row[6])),
        )

    def project_defaults_history(
        self, tenant_id: str, project_id: str, user_id: str, *, platform_owner: bool = False
    ) -> tuple[ProjectDefaultsApplicationEvent, ...]:
        rows = self.connection.execute(
            "SELECT e.event_id, e.activity_id, e.applied_activity_type, "
            "e.applied_percent_complete_type, e.applied_duration_type, "
            "e.applied_cost_account_id, e.actor_user_id, e.recorded_at "
            "FROM preview_project_defaults_event e "
            "WHERE e.tenant_id=? AND e.project_id=? AND (?=1 OR (EXISTS ("
            "SELECT 1 FROM preview_project_member m "
            "WHERE m.tenant_id=e.tenant_id AND m.project_id=e.project_id AND m.user_id=?) "
            "OR EXISTS (SELECT 1 FROM preview_enterprise_team_membership tm "
            "JOIN preview_enterprise_team t ON t.tenant_id=tm.tenant_id AND t.team_id=tm.team_id "
            "WHERE tm.tenant_id=e.tenant_id AND tm.user_id=? "
            "AND tm.status='active' AND t.status='active' "
            "AND EXISTS (SELECT 1 FROM json_each(tm.scope_project_ids_json) "
            "WHERE value=e.project_id)) OR EXISTS ("
            "SELECT 1 FROM preview_project_scoped_membership sm "
            "WHERE sm.tenant_id=e.tenant_id AND sm.user_id=? "
            "AND sm.status='active' AND sm.project_id=e.project_id))) "
            "ORDER BY e.recorded_at ASC, e.event_id ASC",
            (tenant_id, project_id, 1 if platform_owner else 0, user_id, user_id, user_id),
        ).fetchall()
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
                recorded_at=datetime.fromisoformat(str(row[7])),
            )
            for row in rows
        )

    def project_rows(self) -> tuple[dict[str, object], ...]:
        rows = self.connection.execute(
            "SELECT tenant_id, project_id, name, project_revision, demo, created_at "
            "FROM preview_project ORDER BY name COLLATE NOCASE, project_id"
        ).fetchall()
        return tuple(
            {
                "tenant_id": str(row[0]),
                "project_id": str(row[1]),
                "name": str(row[2]),
                "revision": int(row[3]),
                "demo": bool(row[4]),
                "created_at": str(row[5]),
            }
            for row in rows
        )

    def wbs_for(self, tenant_id: str, project_id: str) -> dict[str, str]:
        row = self.connection.execute(
            "SELECT wbs_json FROM preview_project WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return {}
        try:
            parsed = json.loads(str(row[0]))
        except json.JSONDecodeError as exc:
            raise ValueError("PREVIEW_WBS_INVALID") from exc
        if not isinstance(parsed, dict):
            raise ValueError("PREVIEW_WBS_INVALID")
        result: dict[str, str] = {}
        for key, value in parsed.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise ValueError("PREVIEW_WBS_INVALID")
            result[key] = value
        return result

    def set_wbs_for(
        self,
        tenant_id: str,
        project_id: str,
        wbs_by_activity: Mapping[str, str],
    ) -> None:
        if not tenant_id.strip() or not project_id.strip():
            raise ValueError("PREVIEW_WBS_SCOPE_REQUIRED")
        if not isinstance(wbs_by_activity, Mapping):
            raise ValueError("PREVIEW_WBS_INVALID")
        normalized: dict[str, str] = {}
        for activity_id, wbs in wbs_by_activity.items():
            if (
                not isinstance(activity_id, str) or not activity_id.strip()
                or not isinstance(wbs, str) or not wbs.strip()
            ):
                raise ValueError("PREVIEW_WBS_INVALID")
            normalized[activity_id.strip()] = wbs.strip()
        encoded = json.dumps(normalized, ensure_ascii=False, sort_keys=True)
        owns_transaction = not self.connection.in_transaction
        cursor = self.connection.execute(
            "UPDATE preview_project SET wbs_json=? WHERE tenant_id=? AND project_id=?",
            (encoded, tenant_id, project_id),
        )
        if cursor.rowcount != 1:
            if owns_transaction:
                self.connection.rollback()
            raise ValueError("PREVIEW_PROJECT_NOT_FOUND")
        if owns_transaction:
            self.connection.commit()
        if self.wbs_for(tenant_id, project_id) != normalized:
            raise ValueError("PREVIEW_WBS_READBACK_MISMATCH")

    def counts(self, tenant_id: str, project_id: str) -> int:
        row = self.connection.execute(
            "SELECT COUNT(*) FROM activity_master "
            "WHERE tenant_id=? AND project_id=?",
            (tenant_id, project_id),
        ).fetchone()
        return 0 if row is None else int(row[0])


class PreviewProjectRepository:
    """Project lifecycle repository backed by preview demo metadata."""

    def __init__(
        self,
        store: PreviewStore,
        *,
        initializer: Callable[[BackendScope, str], None],
        member_user_ids: Iterable[str] = (),
    ) -> None:
        self.store = store
        self.initializer = initializer
        self.member_user_ids = tuple(member_user_ids)

    def list_for_user(
        self, tenant_id: str, user_id: str
    ) -> tuple[ProjectSummary, ...]:
        return self.store.list_for_user(tenant_id, user_id)

    def list_for_platform_owner(self, tenant_id: str) -> tuple[ProjectSummary, ...]:
        return self.store.list_for_tenant(tenant_id)

    def get_for_user(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> ProjectSummary | None:
        return self.store.get_for_user(tenant_id, project_id, user_id)

    def get_for_platform_owner(
        self, tenant_id: str, project_id: str
    ) -> ProjectSummary | None:
        return self.store.get_for_tenant(tenant_id, project_id)

    def list_shared_reference_for_user(self, tenant_id: str) -> tuple[ProjectSummary, ...]:
        return self.store.list_shared_reference_for_user(tenant_id)

    def is_shared_reference_project(self, tenant_id: str, project_id: str) -> bool:
        return self.store.is_shared_reference_project(tenant_id, project_id)

    def project_roles_for_user(
        self, tenant_id: str, project_id: str, user_id: str
    ) -> frozenset[str]:
        return self.store.project_roles_for_user(tenant_id, project_id, user_id)

    def is_personal_owner(self, tenant_id: str, project_id: str, user_id: str) -> bool:
        return self.store.is_personal_owner(tenant_id, project_id, user_id)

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
        if self.store.project_exists(tenant_id, project_id):
            raise ValueError("PROJECT_ALREADY_EXISTS")
        scope = BackendScope(tenant_id, project_id, 0)
        connection = self.store.connection
        # Initialise WBS root, presentation and calendar metadata before
        # publishing the project to the lifecycle boundary. One transaction
        # means a failure never exposes a half-created project or an orphan
        # WBS root in the browser.
        was_in_transaction = connection.in_transaction
        if not was_in_transaction:
            connection.execute("BEGIN IMMEDIATE")
        try:
            self.initializer(scope, name)
            created_at = utc_now()
            self.store.insert_project(
                tenant_id=tenant_id,
                project_id=project_id,
                name=name,
                revision=0,
                wbs_by_activity={},
                demo=False,
                created_at=created_at,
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
                commit=False,
            )
            self.store.add_members(
                tenant_id,
                project_id,
                (user_id, *self.member_user_ids),
                project_roles={user_id: "owner"},
                commit=False,
            )
            if not was_in_transaction:
                connection.commit()
        except Exception:
            if not was_in_transaction and connection.in_transaction:
                connection.rollback()
            raise
        return ProjectSummary(
            project_id=project_id,
            tenant_id=tenant_id,
            name=name,
            revision=0,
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
        updated = self.store.update_project(
            tenant_id,
            project_id,
            user_id,
            expected_revision=expected_revision,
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
            platform_owner=platform_owner,
        )
        if not updated:
            return None
        return (
            self.store.get_for_tenant(tenant_id, project_id)
            if platform_owner else self.store.get_for_user(tenant_id, project_id, user_id)
        )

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
        updated = self.store.set_project_status(
            tenant_id,
            project_id,
            user_id,
            status=status,
            expected_revision=expected_revision,
            actor_user_id=actor_user_id,
            recorded_at=recorded_at,
            platform_owner=platform_owner,
        )
        if not updated:
            return None
        return (
            self.store.get_for_tenant(tenant_id, project_id)
            if platform_owner else self.store.get_for_user(tenant_id, project_id, user_id)
        )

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
        updated = self.store.set_project_checkout(
            tenant_id,
            project_id,
            user_id,
            checked_out=checked_out,
            expected_revision=expected_revision,
            actor_user_id=actor_user_id,
            changed_at=changed_at,
            platform_owner=platform_owner,
        )
        if not updated:
            return None
        return (
            self.store.get_for_tenant(tenant_id, project_id)
            if platform_owner else self.store.get_for_user(tenant_id, project_id, user_id)
        )

    def status_history_for_user(
        self, tenant_id: str, project_id: str, user_id: str, *, platform_owner: bool = False
    ) -> tuple[ProjectStatusEvent, ...]:
        return self.store.project_status_history(
            tenant_id, project_id, user_id, platform_owner=platform_owner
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
        return self.store.record_project_defaults_application(
            tenant_id,
            project_id,
            user_id,
            activity_id=activity_id,
            applied_activity_type=applied_activity_type,
            applied_percent_complete_type=applied_percent_complete_type,
            applied_duration_type=applied_duration_type,
            applied_cost_account_id=applied_cost_account_id,
            actor_user_id=actor_user_id,
            recorded_at=recorded_at,
        )

    def defaults_history_for_user(
        self, tenant_id: str, project_id: str, user_id: str, *, platform_owner: bool = False
    ) -> tuple[ProjectDefaultsApplicationEvent, ...]:
        return self.store.project_defaults_history(
            tenant_id, project_id, user_id, platform_owner=platform_owner
        )


__all__ = [
    "DEMO_PROJECT_MEMBER_USER_IDS",
    "DEMO_USERS",
    "DEMO_USERS_BY_ROLE",
    "DEMO_USER_IDS",
    "DemoUser",
    "PREVIEW_APPLICATION_ID",
    "PREVIEW_SEED_VERSION",
    "PREVIEW_SESSION_TTL",
    "PREVIEW_TENANT_ID",
    "PreviewDatabaseError",
    "PreviewProjectRepository",
    "PreviewSessionRepository",
    "PreviewStore",
    "open_preview_database",
    "utc_now",
]
