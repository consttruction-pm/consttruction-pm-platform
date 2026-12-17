"""Which forms a Free User account is allowed to complete.

The owner's architecture decision gives exactly three account types. A Free User
is the limited one: it exists to fill in the forms its operator selected for it,
and it must not become a project team member, a project owner or an Engineering
user by that selection. So the selection cannot live in the project-membership
row that :mod:`construction_pm.project_collaboration` writes - that row *is*
membership - and it cannot live in a role, because account types are not roles.

It lives here instead: one table, one row per (account, project, form), written
by the platform owner's Users window and read on the way into the form surface.
The account type decides *that* a Free User may only complete forms
(:data:`construction_pm.application.authorization.FREE_USER_PERMISSIONS`); this
table decides *which ones*. Nothing here widens the account's authority, so the
model stays three account types plus one form selection rather than a second
permission matrix.

Like the collaboration store, the table is created additively and idempotently,
so a database that predates the decision gains it on boot and a migrated
database is left alone.
"""

from __future__ import annotations

from datetime import datetime
from typing import Callable, Iterable, Protocol, Sequence

FREE_USER_FORM_TABLE = "free_user_form_access"

# A form is addressed by the project that publishes it plus its template id. The
# library a template lives in is a presentation detail of the form surface, so it
# is not part of the grant key: selecting a form selects every library spelling
# of that same template.
_KEY_COLUMNS = ("tenant_id", "user_id", "project_id", "template_id")


def normalize_form_ids(values: object) -> tuple[str, ...]:
    """Clean a form selection: trimmed, de-duplicated, order preserved."""

    if values is None:
        return ()
    if isinstance(values, str):
        values = [part for part in values.replace(";", ",").split(",")]
    if not isinstance(values, (list, tuple, set, frozenset)):
        raise ValueError("FREE_USER_FORM_SELECTION_INVALID")
    cleaned: list[str] = []
    for value in values:
        if value is None:
            continue
        if not isinstance(value, str):
            raise ValueError("FREE_USER_FORM_SELECTION_INVALID")
        token = value.strip()
        if token and token not in cleaned:
            cleaned.append(token)
    return tuple(cleaned)


class FreeUserFormStore(Protocol):
    """Persistence of the per-account form selection."""

    def keys_for_user(self, tenant_id: str, user_id: str) -> Sequence[tuple[str, str]]: ...

    def template_ids(self, tenant_id: str, user_id: str, project_id: str) -> frozenset[str]: ...

    def set_forms(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        template_ids: Iterable[str],
        *,
        granted_by: str = "",
    ) -> tuple[str, ...]: ...

    def clear_forms(self, tenant_id: str, user_id: str, *, project_id: str | None = None) -> int: ...


class SqlFreeUserFormStore:
    """The selection table over the preview SQLite or the production PostgreSQL schema.

    The two dialects differ only in placeholder style, boolean-free rows and the
    upsert clause, exactly like the collaboration store, so one class answers both
    runtimes.
    """

    def __init__(
        self,
        connection: object,
        *,
        param: str = "?",
        commit: Callable[[], None] | None = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.connection = connection
        self.param = param
        self._commit = commit
        self._now = now or (lambda: datetime.now().astimezone())

    @classmethod
    def for_preview(cls, connection: object, **kwargs: object) -> "SqlFreeUserFormStore":
        return cls(connection, param="?", **kwargs)  # type: ignore[arg-type]

    @classmethod
    def for_postgres(cls, connection: object, **kwargs: object) -> "SqlFreeUserFormStore":
        return cls(connection, param="%s", **kwargs)  # type: ignore[arg-type]

    # --- schema ------------------------------------------------------------
    def ensure_schema(self) -> None:
        """Create the table if it is not there; never touch an existing one."""

        guard = " IF NOT EXISTS"
        statement = (
            f"CREATE TABLE{guard} {FREE_USER_FORM_TABLE} ("
            " tenant_id TEXT NOT NULL,"
            " user_id TEXT NOT NULL,"
            " project_id TEXT NOT NULL,"
            " template_id TEXT NOT NULL,"
            " granted_by TEXT NOT NULL DEFAULT '',"
            " granted_at TEXT NOT NULL DEFAULT ''"
            f", PRIMARY KEY ({', '.join(_KEY_COLUMNS)})"
            " )"
        )
        try:
            self.connection.execute(statement)
        except Exception as error:  # already created by the migration registry
            if not _is_duplicate_table(error):
                raise
        self._flush()

    # --- reads -------------------------------------------------------------
    def keys_for_user(self, tenant_id: str, user_id: str) -> Sequence[tuple[str, str]]:
        """Every ``(project_id, template_id)`` this account may complete."""

        rows = self.connection.execute(
            f"SELECT project_id, template_id FROM {FREE_USER_FORM_TABLE}"
            f" WHERE tenant_id={self.param} AND user_id={self.param}"
            " ORDER BY project_id, template_id",
            (tenant_id, user_id),
        ).fetchall()
        return tuple(
            (str(_field(row, "project_id", 0)), str(_field(row, "template_id", 1)))
            for row in rows
        )

    def template_ids(self, tenant_id: str, user_id: str, project_id: str) -> frozenset[str]:
        rows = self.connection.execute(
            f"SELECT template_id FROM {FREE_USER_FORM_TABLE}"
            f" WHERE tenant_id={self.param} AND user_id={self.param} AND project_id={self.param}",
            (tenant_id, user_id, project_id),
        ).fetchall()
        return frozenset(str(_field(row, "template_id", 0)) for row in rows)

    def allows(self, tenant_id: str, user_id: str, project_id: str, template_id: str) -> bool:
        """Whether this exact account may open this exact form.

        Absent means absent: an unmigrated database, a deleted account and a
        form nobody selected all answer ``False``, so the form surface fails
        closed instead of falling back to the wider project audience.
        """

        if not template_id or not project_id or not user_id:
            return False
        row = self.connection.execute(
            f"SELECT 1 FROM {FREE_USER_FORM_TABLE}"
            f" WHERE tenant_id={self.param} AND user_id={self.param}"
            f" AND project_id={self.param} AND template_id={self.param}",
            (tenant_id, user_id, project_id, template_id),
        ).fetchone()
        return row is not None

    def projects_for_user(self, tenant_id: str, user_id: str) -> frozenset[str]:
        return frozenset(project_id for project_id, _ in self.keys_for_user(tenant_id, user_id))

    # --- writes ------------------------------------------------------------
    def set_forms(
        self,
        tenant_id: str,
        user_id: str,
        project_id: str,
        template_ids: Iterable[str],
        *,
        granted_by: str = "",
    ) -> tuple[str, ...]:
        """Replace this account's selection for one project.

        Replacement rather than merge: the Users window shows the whole selection,
        so an edit that drops a form must actually drop it. The account keeps no
        other access from this table, which is why removing every form leaves a
        Free User with an empty surface instead of a partial one.
        """

        selected = normalize_form_ids(template_ids)
        when = self._stamp()
        self.connection.execute(
            f"DELETE FROM {FREE_USER_FORM_TABLE}"
            f" WHERE tenant_id={self.param} AND user_id={self.param} AND project_id={self.param}",
            (tenant_id, user_id, project_id),
        )
        for template_id in selected:
            try:
                self.connection.execute(
                    f"INSERT INTO {FREE_USER_FORM_TABLE}"
                    f" (tenant_id, user_id, project_id, template_id, granted_by, granted_at)"
                    f" VALUES ({self.param}, {self.param}, {self.param}, {self.param}, {self.param}, {self.param})",
                    (tenant_id, user_id, project_id, template_id, granted_by, when),
                )
            except Exception as error:  # a double submit of the same selection
                if not _is_duplicate_row(error):
                    raise
        self._flush()
        return selected

    def clear_forms(self, tenant_id: str, user_id: str, *, project_id: str | None = None) -> int:
        statement = (
            f"DELETE FROM {FREE_USER_FORM_TABLE}"
            f" WHERE tenant_id={self.param} AND user_id={self.param}"
        )
        arguments: list[object] = [tenant_id, user_id]
        if project_id:
            statement += f" AND project_id={self.param}"
            arguments.append(project_id)
        cursor = self.connection.execute(statement, tuple(arguments))
        self._flush()
        return int(getattr(cursor, "rowcount", 0) or 0)

    # --- plumbing ----------------------------------------------------------
    def _stamp(self) -> str:
        value = self._now()
        return value.isoformat(timespec="seconds") if isinstance(value, datetime) else str(value)

    def _flush(self) -> None:
        if self._commit is not None:
            self._commit()


def _is_duplicate_table(error: BaseException) -> bool:
    text = str(error).lower()
    return "already exists" in text or ("duplicate" in text and "table" in text)


def _is_duplicate_row(error: BaseException) -> bool:
    text = str(error).lower()
    return "unique" in text or "duplicate key" in text or "already exists" in text


def _field(row: object, name: str, index: int) -> object:
    """Read one column from a Mapping row, a named tuple or a plain tuple.

    The preview hands ``sqlite3.Row``, production hands a psycopg record and the
    test harness hands tuples; the selection must not depend on which.
    """

    if hasattr(row, "keys"):
        try:
            return row[name]  # type: ignore[index]
        except Exception:
            pass
    try:
        return row[index]  # type: ignore[index]
    except Exception:
        return None


__all__ = [
    "FREE_USER_FORM_TABLE",
    "FreeUserFormStore",
    "SqlFreeUserFormStore",
    "normalize_form_ids",
]
