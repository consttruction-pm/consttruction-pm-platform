"""The durable half of «which project is this connector session allowed to act in».

§11 of the Qoder integration decision makes a hosted MCP connector resolve to one project
before it serves any engineering tool. That answer was held in a plain dictionary on the
server object, keyed by the *access token hash* the request arrived with
(``mcp_server.MCPServer._project_scope`` / ``mcp_authentication.MCPAuthenticatedIdentity.scope_key``).
Two properties of the OAuth transport made that storage lose the answer rather than keep it:

* An access token lives ``ACCESS_TOKEN_TTL`` seconds (15 minutes) and a refresh rotates it.
  The key therefore changed under a session that had not changed owner, and the pin written
  by ``cubi/project_select`` was simply gone on the next request - the connector fell back to
  ``MCP_PROJECT_MEMBERSHIP_AMBIGUOUS`` and published one tool again.
* A serverless deployment runs many independent processes. The dictionary lives in one of
  them, so a request routed to another instance sees an empty store even inside the TTL.

Both failures are the same design error: a fact about a *grant* was stored against a
credential that is designed to be short-lived. This module stores the selection against the
OAuth token **family** instead - ``oauth_token.family_id``, the identifier that survives
access-token rotation and refresh (``oauth_authorization.OAuthAuthorizationService.refresh``
passes the presenting row's family into ``_mint``), that is the unit of revocation
(``revoke_family``), and that is minted per consent, so two connectors on one account still
cannot see each other's choice.

Three rules hold the store honest:

* A row is only ever read back by the full triple ``(tenant_id, user_id, grant_id)``. A
  guessed or replayed family id from another account or tenant matches no row, because the
  triple is the primary key rather than a column checked afterwards.
* Nothing here decides whether the selection is *still allowed*. Authorization is re-read on
  every request by :mod:`construction_pm.mcp_project_context`; this store only remembers what
  the caller chose. A revoked grant stops resolving long before a stale row could be honored.
* No credential material is stored. ``grant_id`` is the family identifier the grant table
  already carries, never a token, a hash of a presented token, or a client secret.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat()


@dataclass(frozen=True)
class ProjectSelection:
    """One account's chosen project, bound to the grant that chose it.

    ``revision_id`` is nullable on purpose: an omitted revision means "the project's current
    one, read afresh each request", which is the common case and must not be frozen into the
    row at selection time.
    """

    tenant_id: str
    user_id: str
    grant_id: str
    project_id: str
    revision_id: str | None = None
    updated_at: str = ""


class MCPProjectSelectionStore(Protocol):
    """The durable read/write surface :class:`~construction_pm.mcp_server.MCPServer` needs.

    Implementations must be safe to call from a request thread with no other state, and must
    never return a row to a caller whose triple does not match it exactly.
    """

    def load(self, *, tenant_id: str, user_id: str, grant_id: str) -> ProjectSelection | None: ...

    def save(self, selection: ProjectSelection) -> None: ...

    def forget(self, *, tenant_id: str, user_id: str, grant_id: str) -> None: ...


class InMemoryMCPProjectSelectionStore:
    """The same triple-keyed contract without a database, for stdio and for tests.

    This is the behaviour the connector had before the durable store existed - and it stays
    correct for a single-process transport such as stdio, where one credential is one process
    for its whole life. It is *not* correct for a hosted transport with rotating credentials,
    which is why a production composition replaces it.
    """

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str, str], ProjectSelection] = {}

    def load(self, *, tenant_id: str, user_id: str, grant_id: str) -> ProjectSelection | None:
        return self._rows.get((tenant_id, user_id, grant_id))

    def save(self, selection: ProjectSelection) -> None:
        self._rows[(selection.tenant_id, selection.user_id, selection.grant_id)] = selection

    def forget(self, *, tenant_id: str, user_id: str, grant_id: str) -> None:
        self._rows.pop((tenant_id, user_id, grant_id), None)


_TABLE = "mcp_project_selection"

# One statement pair shared by both dialects, in the house style of ``oauth_store``: ``?``
# placeholders rewritten to ``%s`` for psycopg. ``ON CONFLICT`` needs no dialect branch
# because both engines support the target-column form (SQLite since 3.24), and ``updated_at``
# is TEXT rather than TIMESTAMPTZ so one ISO bind cannot hit the type mismatch that made the
# OAuth client registration answer 500 on Postgres (see tests/test_oauth_store_postgres_types.py).
_DDL = f"""
CREATE TABLE IF NOT EXISTS {_TABLE} (
    tenant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    grant_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    revision_id TEXT,
    updated_at TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (tenant_id, user_id, grant_id)
)
"""

_UPSERT = f"""
INSERT INTO {_TABLE}
    (tenant_id, user_id, grant_id, project_id, revision_id, updated_at)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT (tenant_id, user_id, grant_id) DO UPDATE SET
    project_id = EXCLUDED.project_id,
    revision_id = EXCLUDED.revision_id,
    updated_at = EXCLUDED.updated_at
"""

_SELECT = (
    f"SELECT project_id, revision_id, updated_at FROM {_TABLE} "
    "WHERE tenant_id=? AND user_id=? AND grant_id=?"
)

_DELETE = f"DELETE FROM {_TABLE} WHERE tenant_id=? AND user_id=? AND grant_id=?"

# The other direction of the same isolation promise: when an account leaves a project, the
# selection row must be findable in order to go. Cheap index, and the read path above never
# needs it - the primary key serves that.
_INDEX = f"CREATE INDEX IF NOT EXISTS mcp_project_selection_project ON {_TABLE} (tenant_id, project_id)"


class _SqlMCPProjectSelectionStore:
    """Shared SQL body for the two dialects, following ``_SqlOAuthStore``."""

    placeholder = "?"
    initialize_ddl: tuple[str, ...] = (_DDL, _INDEX)

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def _sql(self, statement: str) -> str:
        if self.placeholder == "?":
            return statement
        return statement.replace("?", self.placeholder)

    def initialize_schema(self) -> None:
        """Emit the relation and its index, and commit nothing.

        This is the half a migration step may call. ``_step_scope`` runs every step inside a
        transaction it owns — a savepoint for an ``autocommit=False`` pool, psycopg's
        ``transaction()`` block for the autocommit connections the integration suites use — and a
        ``commit()`` from inside either is a ``ProgrammingError``, not a persistence. A step that
        delegated to :meth:`initialize` therefore failed its whole boot on a real server while every
        in-process test stayed green; the schema text is shared, the transaction ownership is not.
        """

        for statement in self.initialize_ddl:
            self.connection.execute(self._sql(statement))

    def initialize(self) -> None:
        """Create the relation for a composition that owns its connection (the stdio launcher)."""

        self.initialize_schema()
        commit = getattr(self.connection, "commit", None)
        if callable(commit):
            commit()

    def load(self, *, tenant_id: str, user_id: str, grant_id: str) -> ProjectSelection | None:
        row = self.connection.execute(
            self._sql(_SELECT), (tenant_id, user_id, grant_id)
        ).fetchone()
        if row is None:
            return None
        return ProjectSelection(
            tenant_id=tenant_id,
            user_id=user_id,
            grant_id=grant_id,
            project_id=str(row[0]),
            revision_id=(str(row[1]) if row[1] else None),
            updated_at=str(row[2] or ""),
        )

    def save(self, selection: ProjectSelection) -> None:
        updated_at = selection.updated_at or _iso(datetime.now(timezone.utc))
        self.connection.execute(
            self._sql(_UPSERT),
            (
                selection.tenant_id,
                selection.user_id,
                selection.grant_id,
                selection.project_id,
                selection.revision_id,
                updated_at,
            ),
        )
        commit = getattr(self.connection, "commit", None)
        if callable(commit):
            commit()

    def forget(self, *, tenant_id: str, user_id: str, grant_id: str) -> None:
        self.connection.execute(self._sql(_DELETE), (tenant_id, user_id, grant_id))
        commit = getattr(self.connection, "commit", None)
        if callable(commit):
            commit()


class SQLiteMCPProjectSelectionStore(_SqlMCPProjectSelectionStore):
    """File or memory SQLite variant, the dialect the desktop connector and unit tests use."""

    placeholder = "?"


class PostgresMCPProjectSelectionStore(_SqlMCPProjectSelectionStore):
    """The hosted variant: the same relation PostgreSQL serves the grant table from."""

    placeholder = "%s"

    def initialize(self) -> None:
        super().initialize()
        # Every table created after migration step 16 carries the direct-API lock, or the
        # Supabase client roles could read which project an account works in. The lock lives in
        # the migration registry (``_harden_tables``) because it needs ``pg_roles``; the store
        # only creates the relation.


__all__ = [
    "InMemoryMCPProjectSelectionStore",
    "MCPProjectSelectionStore",
    "PostgresMCPProjectSelectionStore",
    "ProjectSelection",
    "SQLiteMCPProjectSelectionStore",
]
