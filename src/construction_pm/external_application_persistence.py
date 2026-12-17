"""The administrator-defined external-application dictionary (Help v26 Ch.11).

Authority: *P6 Professional Help*, G57535-02, Chapter 11 "Launching External
Applications", printed "Page 1 of 31" and "Page 2 of 31" of that section —
committed corpus lines 22973-23101 of ``docs/reference/help/engineering-v26/pages.txt``
(blob ``45e98cc3780cbdbad0fecc60bac248b62b20b128``). The reference product keeps the
dictionary in ``Primavera.Config.xml``: "You can add menu items for other applications to
the Tools menu in P6 Professional" (22976), one node per application, and "Each node must
have a unique name" (22999). This module is that dictionary moved into the register, which
is the divergence the unit records up front (audit section 5, D2): the browser deployment
has no ``%APPDATA%`` file to edit, so the entries become rows.

Field names and value domains are Help's own, read out of the tag table at 23041-23096 —
``Menu_Name``, ``APIApplication``, ``Application``, ``EnableIfNoProjects``, ``Parameters``,
``VisibleInMenu``, ``Working_Dir`` — including Help's Y/N spelling, so one record maps 1:1
onto one ``<External_Applications>`` node. Two additions are CUBI's and are named as such:
``scope`` (the two privilege boxes of Ch.14, 26202-26204 and 26415-26417, are two lists, not
one) and ``sort_order`` ("defined order"; the XML file's document order has no equivalent in
a table).

Deliberate limits, stated rather than hidden:

* No process is started here, or anywhere in this unit. Help's ``<Application>`` is a
  workstation path (``C:\\windows\\system32\\calc.exe`` at 22991) and a browser cannot
  execute it; the unit delivers the *resolved launch payload* and stops. That is decision D1
  in the audit, the owner's, not this module's.
* ``$ENC_PASSWORD`` and ``$AESPASSWORD`` (23068, 23078) are storable and never resolvable.
  A credential is not this register's to mint, so resolution reports them as withheld.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Protocol

from .document_persistence import MAX_SAFE_REVISION, _coerce_datetime

EXTERNAL_APPLICATION_API_VERSION = "1.0"

GLOBAL_SCOPE = "global"
PROJECT_SCOPE = "project"
EXTERNAL_APPLICATION_SCOPES = (GLOBAL_SCOPE, PROJECT_SCOPE)

# Help's own value domain for the three flags: "Possible values are Y and N" (23044-23045, 23093).
YES = "Y"
NO = "N"
EXTERNAL_APPLICATION_FLAGS = (YES, NO)

ENTRY_NAME_MAX_CHARS = 120
MENU_NAME_MAX_CHARS = 200
APPLICATION_MAX_CHARS = 512
WORKING_DIR_MAX_CHARS = 512
PARAMETERS_MAX_CHARS = 4_096
AUDIT_REASON_MAX_CHARS = 512

DEFAULT_EXTERNAL_APPLICATION_PAGE_SIZE = 100
MAX_EXTERNAL_APPLICATION_PAGE_SIZE = 500

# The parameter placeholders Help lists at 23067-23088, verbatim. An entry that names a
# token outside this list is refused rather than passed through: the launcher's contract is
# "substitute what the operator defined", and an undefined token is where inventing starts.
EXTERNAL_APPLICATION_PLACEHOLDERS = frozenset(
    {
        "$USER",
        "$ENC_PASSWORD",
        "$PROJECT_IDS",
        "$CURRENT_DBNAME",
        "$PROJECT_CODES",
        "$LANGUAGE",
        "$COUNTRY",
        "$APPNAME",
        "$CALLING_APP",
        "$BREBOOTSTRAPFILEPATH",
        "$SCHEDCOMPAREBRAND",
        "$AESPASSWORD",
        "$ALIASNAME",
        "$TSLDSELECTEDPROJECTS",
        "$BRE_CONNECTION_PARAMS",
        "$COOKIELOCATION",
        "$RUNDIR",
        "$TEMPDIR",
        "$SELECTED_PROJECT_ID",
        "$SELECTED_BASELINE_ID",
        "$PRODUCT_CODE",
        "$UPDATE_BASELINE_OPTION_FILE",
    }
)

# Two of Help's listed parameters (23065-23066 "You can pass any of the following
# parameters:") carry a credential: $ENC_PASSWORD at 23068 and $AESPASSWORD at 23078.
# They stay in the stored definition — a workstation export would lose them otherwise —
# but resolution never produces a value.
EXTERNAL_APPLICATION_SECRET_PLACEHOLDERS = frozenset({"$ENC_PASSWORD", "$AESPASSWORD"})

# Help 23089-23091: "If you specify the $PROJECT_CODES or $PROJECT_IDS parameters, the menu
# item will be disabled on the Tools menu when you do not have any projects open." So these
# two override EnableIfNoProjects=Y — the rule is Help's, not a CUBI restriction.
EXTERNAL_APPLICATION_PROJECT_BOUND_PLACEHOLDERS = frozenset(
    {"$PROJECT_CODES", "$PROJECT_IDS", "$TSLDSELECTEDPROJECTS", "$SELECTED_PROJECT_ID"}
)

ENTRY_NAME_CHARS = frozenset(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-"
)

# The entry name is a URL segment (``/external-applications/<entry>/resolve``), so four names
# would let a definition impersonate a route: "project" is where the project-scope list lives,
# "menu" is the Tools read, and "resolve" / "history" are the terminal segments any entry can be
# asked for. Nothing wider is refused — the tenant list answers at the bare path, so an admin who
# names an entry "Global Settings" or "Status Report" means it and loses nothing. Comparison is
# case-folded because uniqueness here is case-folded: a name that differs only in capitalisation
# must not be able to smuggle the segment past the matcher.
RESERVED_EXTERNAL_APPLICATION_ENTRY_NAMES = frozenset({"project", "menu", "resolve", "history"})

CREATE_EVENT = "created"
UPDATE_EVENT = "updated"
DELETE_EVENT = "deleted"
EXTERNAL_APPLICATION_EVENT_TYPES = (CREATE_EVENT, UPDATE_EVENT, DELETE_EVENT)


class ExternalApplicationRevisionConflict(ValueError):
    """``expected_revision`` no longer matches the stored row."""


class ExternalApplicationIdempotencyReuse(ValueError):
    """An idempotency key was reused for a different payload."""


class ExternalApplicationNameNotUnique(ValueError):
    """Help 22999: "Each node must have a unique name"."""


@dataclass(frozen=True)
class ExternalApplicationRecord:
    """One ``<External_Applications>`` node, stored.

    ``entry_name`` is the node's tag — the name Help requires to be unique — while
    ``menu_name`` is the text the Tools menu shows, which may repeat across entries.
    """

    tenant_id: str
    scope: str
    project_id: str
    entry_name: str
    menu_name: str
    api_application: str
    application: str
    enable_if_no_projects: str
    parameters: str
    visible_in_menu: str
    working_dir: str
    sort_order: int = 0

    def validate(self) -> None:
        _require_text(self.tenant_id, "TENANT", 120)
        if self.scope not in EXTERNAL_APPLICATION_SCOPES:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_SCOPE")
        _require_text(self.project_id, "PROJECT_ID", 120, allow_blank=True)
        if self.scope == GLOBAL_SCOPE and self.project_id:
            # A global entry belongs to the tenant, not to a window; storing the open
            # project's id beside it would make two "global" lists.
            raise ValueError("EXTERNAL_APPLICATION_GLOBAL_SCOPE_HAS_PROJECT")
        if self.scope == PROJECT_SCOPE and not self.project_id:
            raise ValueError("EXTERNAL_APPLICATION_PROJECT_SCOPE_NEEDS_PROJECT")
        if not isinstance(self.entry_name, str) or not self.entry_name:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_ENTRY_NAME")
        if len(self.entry_name) > ENTRY_NAME_MAX_CHARS:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_ENTRY_NAME")
        if not set(self.entry_name) <= ENTRY_NAME_CHARS:
            # The name becomes the route segment and the menu row id, so it is limited to
            # characters that survive both. XML name characters are the narrower set Help's
            # own node tags use.
            raise ValueError("INVALID_EXTERNAL_APPLICATION_ENTRY_NAME")
        if _normalized_entry_name(self.entry_name) in RESERVED_EXTERNAL_APPLICATION_ENTRY_NAMES:
            raise ValueError("EXTERNAL_APPLICATION_ENTRY_NAME_RESERVED")
        _require_text(self.menu_name, "MENU_NAME", MENU_NAME_MAX_CHARS)
        _require_flag(self.api_application, "API_APPLICATION")
        _require_flag(self.enable_if_no_projects, "ENABLE_IF_NO_PROJECTS")
        _require_flag(self.visible_in_menu, "VISIBLE_IN_MENU")
        _require_text(self.application, "APPLICATION", APPLICATION_MAX_CHARS)
        _require_text(self.working_dir, "WORKING_DIR", WORKING_DIR_MAX_CHARS)
        # <Parameters> is the one tag Help marks "Optional." (23064), unlike the six above.
        if not isinstance(self.parameters, str):
            raise ValueError("INVALID_EXTERNAL_APPLICATION_PARAMETERS")
        if len(self.parameters) > PARAMETERS_MAX_CHARS:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_PARAMETERS")
        unknown = external_application_unknown_placeholders(self.parameters)
        if unknown:
            raise ValueError(
                "EXTERNAL_APPLICATION_PARAMETER_UNKNOWN:" + ",".join(sorted(unknown))
            )
        if isinstance(self.sort_order, bool) or not isinstance(self.sort_order, int):
            raise ValueError("INVALID_EXTERNAL_APPLICATION_SORT_ORDER")
        if self.sort_order < 0 or self.sort_order > MAX_SAFE_REVISION:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_SORT_ORDER")

    def as_dict(self) -> dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "scope": self.scope,
            "project_id": self.project_id,
            "entry_name": self.entry_name,
            "menu_name": self.menu_name,
            "api_application": self.api_application,
            "application": self.application,
            "enable_if_no_projects": self.enable_if_no_projects,
            "parameters": self.parameters,
            "visible_in_menu": self.visible_in_menu,
            "working_dir": self.working_dir,
            "sort_order": self.sort_order,
        }

    @property
    def is_visible(self) -> bool:
        return self.visible_in_menu == YES

    def with_overrides(self, payload: dict[str, Any]) -> "ExternalApplicationRecord":
        """The record a PUT/PATCH body describes, leaving untouched fields as stored.

        ``entry_name``, ``scope`` and ``project_id`` are identity, not content: they decide
        which row and which privilege box applies, so a body cannot move a project entry
        into the global list by naming it.
        """

        updates: dict[str, Any] = {}
        for field in (
            "menu_name",
            "api_application",
            "application",
            "enable_if_no_projects",
            "parameters",
            "visible_in_menu",
            "working_dir",
        ):
            if field in payload:
                updates[field] = payload[field]
        if "sort_order" in payload:
            raw = payload["sort_order"]
            if isinstance(raw, bool) or not isinstance(raw, int):
                raise ValueError("INVALID_EXTERNAL_APPLICATION_SORT_ORDER")
            updates["sort_order"] = raw
        return replace(self, **updates)


@dataclass(frozen=True)
class StoredExternalApplication:
    application: ExternalApplicationRecord
    revision: int


@dataclass(frozen=True)
class ExternalApplicationAuditEvent:
    entry_name: str
    revision: int
    event_type: str
    actor_id: str
    occurred_at: datetime
    reason: str = ""


def external_application_placeholders(parameters: str) -> tuple[str, ...]:
    """The ``$TOKEN`` names an entry asks for, in the order Help separates them.

    The separator rule is Help's note at 23101: "If using multiple parameters, you must use
    a semicolon as the separator." Within one segment the tokens are whitespace-separated,
    as in the sample ``/username="$USER" /password=$AESPASSWORD`` (22993).
    """

    if not isinstance(parameters, str) or not parameters.strip():
        return ()
    found: list[str] = []
    for segment in parameters.split(";"):
        for token in segment.replace("=", " ").replace('"', " ").split():
            if token.startswith("$") and token not in found:
                found.append(token)
    return tuple(found)


def external_application_unknown_placeholders(parameters: str) -> tuple[str, ...]:
    return tuple(
        token
        for token in external_application_placeholders(parameters)
        if token not in EXTERNAL_APPLICATION_PLACEHOLDERS
    )


def external_application_needs_open_projects(record: ExternalApplicationRecord) -> bool:
    """Help's two rules for an entry being usable with nothing open, combined.

    ``EnableIfNoProjects=N`` (23048) disables it, and 23089-23091 disables it for the
    project-bound placeholders even when the flag says ``Y``.
    """

    if record.enable_if_no_projects == NO:
        return True
    return bool(
        set(external_application_placeholders(record.parameters))
        & EXTERNAL_APPLICATION_PROJECT_BOUND_PLACEHOLDERS
    )


def _require_text(value: object, field: str, max_chars: int, *, allow_blank: bool = False) -> None:
    if not isinstance(value, str):
        raise ValueError(f"INVALID_EXTERNAL_APPLICATION_{field}")
    if not allow_blank and not value.strip():
        raise ValueError(f"INVALID_EXTERNAL_APPLICATION_{field}")
    if len(value) > max_chars:
        raise ValueError(f"INVALID_EXTERNAL_APPLICATION_{field}")


def _require_flag(value: object, field: str) -> None:
    if value not in EXTERNAL_APPLICATION_FLAGS:
        raise ValueError(f"INVALID_EXTERNAL_APPLICATION_{field}")


def _validate_audit_metadata(actor_id: str, occurred_at: datetime) -> None:
    if not isinstance(actor_id, str) or not actor_id.strip():
        raise ValueError("INVALID_EXTERNAL_APPLICATION_ACTOR")
    if not isinstance(occurred_at, datetime) or occurred_at.tzinfo is None or occurred_at.utcoffset() is None:
        raise ValueError("INVALID_EXTERNAL_APPLICATION_AUDIT_TIMESTAMP")


def _validate_idempotency_key(idempotency_key: str) -> None:
    if not isinstance(idempotency_key, str) or not idempotency_key.strip():
        raise ValueError("INVALID_EXTERNAL_APPLICATION_IDEMPOTENCY_KEY")
    if len(idempotency_key) > 200:
        raise ValueError("INVALID_EXTERNAL_APPLICATION_IDEMPOTENCY_KEY")


def _validate_page_limit(limit: int) -> None:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("INVALID_EXTERNAL_APPLICATION_PAGE_SIZE")
    if limit < 1 or limit > MAX_EXTERNAL_APPLICATION_PAGE_SIZE:
        raise ValueError("INVALID_EXTERNAL_APPLICATION_PAGE_SIZE")


def _normalized_entry_name(entry_name: str) -> str:
    """Case-folded key for the uniqueness rule.

    Help's node names live in an XML file whose element names are case-sensitive, but two
    entries that differ only in case would render two indistinguishable Tools rows, and the
    route segment is lower-cased by the shell's own matching. Refusing them is the narrower,
    reversible reading; the audit records it rather than relying on it.
    """

    return entry_name.casefold()


def _fingerprint(record: ExternalApplicationRecord) -> str:
    return hashlib.sha256(
        json.dumps(
            record.as_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()


def _from_json(payload: str) -> ExternalApplicationRecord:
    """Read a stored row.

    A key that a later field added is read as the dataclass default, exactly as the
    document register reads a pre-Deliverable row (DOC-002 precedent, ``_from_json`` at
    ``document_persistence.py:545-558``): an old row is not an error.
    """

    data = json.loads(payload)
    return ExternalApplicationRecord(
        tenant_id=data["tenant_id"],
        scope=data["scope"],
        project_id=data.get("project_id", ""),
        entry_name=data["entry_name"],
        menu_name=data["menu_name"],
        api_application=data["api_application"],
        application=data["application"],
        enable_if_no_projects=data["enable_if_no_projects"],
        parameters=data.get("parameters", ""),
        visible_in_menu=data.get("visible_in_menu", YES),
        working_dir=data.get("working_dir", ""),
        sort_order=int(data.get("sort_order", 0)),
    )


class ExternalApplicationStore(Protocol):
    """Persistence boundary for the external-application dictionary."""

    def initialize(self) -> None: ...

    def persist(
        self,
        record: ExternalApplicationRecord,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredExternalApplication: ...

    def get(
        self, tenant_id: str, scope: str, project_id: str, entry_name: str
    ) -> StoredExternalApplication: ...

    def list(
        self,
        tenant_id: str,
        scope: str,
        project_id: str,
        *,
        visible_only: bool = False,
        search: str | None = None,
        limit: int = DEFAULT_EXTERNAL_APPLICATION_PAGE_SIZE,
    ) -> tuple[StoredExternalApplication, ...]: ...

    def update(
        self,
        record: ExternalApplicationRecord,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        event_type: str = UPDATE_EVENT,
        audit_reason: str = "",
    ) -> StoredExternalApplication: ...

    def delete(
        self,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> None: ...

    def history(
        self, tenant_id: str, scope: str, project_id: str, entry_name: str
    ) -> tuple[ExternalApplicationAuditEvent, ...]: ...


_SHARED_DDL = (
    """CREATE TABLE IF NOT EXISTS {dialect_prefix}external_applications (
    tenant_id {text} NOT NULL,
    scope {text} NOT NULL,
    project_id {text} NOT NULL DEFAULT '',
    entry_name {text} NOT NULL,
    idempotency_key {text},
    fingerprint {text} NOT NULL,
    revision {rev} NOT NULL DEFAULT 1,
    record_json {text} NOT NULL,
    sort_order {int} NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, scope, project_id, entry_name)
)""",
    """CREATE TABLE IF NOT EXISTS {dialect_prefix}external_application_audit (
    tenant_id {text} NOT NULL,
    scope {text} NOT NULL,
    project_id {text} NOT NULL DEFAULT '',
    entry_name {text} NOT NULL,
    revision {rev} NOT NULL,
    event_type {text} NOT NULL,
    actor_id {text} NOT NULL,
    occurred_at {when} NOT NULL,
    reason {text} NOT NULL{reason_default},
    PRIMARY KEY (tenant_id, scope, project_id, entry_name, revision)
)""",
)


class _ExternalApplicationStoreBase:
    """Shared validation, fingerprinting and legacy reading for both backends.

    ``%s``/``?`` differ, and so does the timestamp column, so each backend owns its own SQL;
    everything that is not dialect — the record's own validity, the audit metadata, the
    fingerprint, the name normalisation — is decided once, here.
    """

    def __init__(self, connection) -> None:
        self.connection = connection

    @staticmethod
    def fingerprint(record: ExternalApplicationRecord) -> str:
        return _fingerprint(record)

    @staticmethod
    def from_json(payload: str) -> ExternalApplicationRecord:
        return _from_json(payload)

    @staticmethod
    def dumps(record: ExternalApplicationRecord) -> str:
        return json.dumps(
            record.as_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":")
        )

    @staticmethod
    def normalize(record: ExternalApplicationRecord) -> tuple[str, str]:
        """Validate, then hand back ``(key, as_typed)``.

        The key is what the primary-key column holds; ``record_json`` keeps the spelling the
        admin typed, so the register shows "Calculator" while "CALCULATOR" cannot open a second
        row over the same entry.
        """

        record.validate()
        return _normalized_entry_name(record.entry_name), record.entry_name

    def initialize(self) -> None:
        for ddl in self._ddl():
            self.connection.execute(ddl)
        self._after_initialize()

    def _ddl(self) -> tuple[str, ...]:  # pragma: no cover - overridden
        raise NotImplementedError

    def _after_initialize(self) -> None:
        return None


class SQLiteExternalApplicationStore(_ExternalApplicationStoreBase):
    """SQLite mirror of the dictionary, used by the local preview runtime."""

    def _ddl(self) -> tuple[str, ...]:
        return tuple(
            statement.format(
                dialect_prefix="", text="TEXT", rev="INTEGER", int="INTEGER",
                when="TEXT", reason_default=" DEFAULT ''",
            )
            for statement in _SHARED_DDL
        )

    def initialize(self) -> None:
        self.connection.execute("PRAGMA busy_timeout = 5000")
        super().initialize()
        self.connection.commit()

    def _after_initialize(self) -> None:
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS external_application_scope "
            "ON external_applications (tenant_id, scope, project_id, sort_order, entry_name)"
        )

    def persist(
        self,
        record: ExternalApplicationRecord,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredExternalApplication:
        name, _ = self.normalize(record)
        _validate_idempotency_key(idempotency_key)
        _validate_audit_metadata(actor_id, occurred_at)
        fingerprint = self.fingerprint(record)
        existing = self._find_by_idempotency(record.tenant_id, record.scope, record.project_id, idempotency_key)
        if existing is not None:
            if existing[1] != fingerprint:
                raise ExternalApplicationIdempotencyReuse("EXTERNAL_APPLICATION_IDEMPOTENCY_KEY_REUSE")
            return self.get(record.tenant_id, record.scope, record.project_id, existing[0])
        if self._entry_exists(record.tenant_id, record.scope, record.project_id, name):
            raise ExternalApplicationNameNotUnique("EXTERNAL_APPLICATION_NAME_NOT_UNIQUE")
        try:
            self.connection.execute(
                "INSERT INTO external_applications "
                "(tenant_id, scope, project_id, entry_name, idempotency_key, fingerprint, "
                "revision, record_json, sort_order) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    record.tenant_id, record.scope, record.project_id, name, idempotency_key,
                    fingerprint, 1, self.dumps(record), record.sort_order,
                ),
            )
        except Exception as exc:  # noqa: BLE001 - dialect-specific integrity error
            if "UNIQUE" in str(exc) or "PRIMARY KEY" in str(exc):
                raise ExternalApplicationNameNotUnique(
                    "EXTERNAL_APPLICATION_NAME_NOT_UNIQUE"
                ) from exc
            raise
        self._audit(
            record.tenant_id, record.scope, record.project_id, name, 1,
            CREATE_EVENT, actor_id, occurred_at, "",
        )
        return StoredExternalApplication(record, 1)

    def get(
        self, tenant_id: str, scope: str, project_id: str, entry_name: str
    ) -> StoredExternalApplication:
        row = self.connection.execute(
            "SELECT record_json, revision FROM external_applications "
            "WHERE tenant_id=? AND scope=? AND project_id=? AND entry_name=?",
            (tenant_id, scope, project_id, _normalized_entry_name(entry_name)),
        ).fetchone()
        if row is None:
            raise KeyError("EXTERNAL_APPLICATION_NOT_FOUND")
        return StoredExternalApplication(self.from_json(row[0]), int(row[1]))

    def list(
        self,
        tenant_id: str,
        scope: str,
        project_id: str,
        *,
        visible_only: bool = False,
        search: str | None = None,
        limit: int = DEFAULT_EXTERNAL_APPLICATION_PAGE_SIZE,
    ) -> tuple[StoredExternalApplication, ...]:
        if scope not in EXTERNAL_APPLICATION_SCOPES:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_SCOPE")
        _validate_page_limit(limit)
        query = (
            "SELECT record_json, revision FROM external_applications "
            "WHERE tenant_id=? AND scope=? AND project_id=?"
        )
        params: list[object] = [tenant_id, scope, project_id]
        if visible_only:
            query += " AND COALESCE(json_extract(record_json, '$.visible_in_menu'), ?)=?"
            params.extend([YES, YES])
        if search:
            query += (
                " AND (entry_name LIKE ? ESCAPE '\\' OR "
                "LOWER(json_extract(record_json, '$.menu_name')) LIKE ? ESCAPE '\\')"
            )
            needle = "%" + _escape_like(search) + "%"
            params.extend([needle, needle.lower()])
        query += " ORDER BY sort_order, entry_name LIMIT ?"
        params.append(limit)
        rows = self.connection.execute(query, tuple(params)).fetchall()
        return tuple(StoredExternalApplication(self.from_json(r[0]), int(r[1])) for r in rows)

    def update(
        self,
        record: ExternalApplicationRecord,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        event_type: str = UPDATE_EVENT,
        audit_reason: str = "",
    ) -> StoredExternalApplication:
        name, _ = self.normalize(record)
        _validate_audit_metadata(actor_id, occurred_at)
        if event_type not in EXTERNAL_APPLICATION_EVENT_TYPES:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_EVENT_TYPE")
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
            raise ValueError("INVALID_EXPECTED_EXTERNAL_APPLICATION_REVISION")
        if expected_revision < 1 or expected_revision > MAX_SAFE_REVISION:
            raise ValueError("INVALID_EXPECTED_EXTERNAL_APPLICATION_REVISION")
        current = self.get(record.tenant_id, record.scope, record.project_id, name)
        if current.revision != expected_revision:
            raise ExternalApplicationRevisionConflict("EXTERNAL_APPLICATION_REVISION_CONFLICT")
        if current.revision >= MAX_SAFE_REVISION:
            raise ValueError("EXTERNAL_APPLICATION_REVISION_EXHAUSTED")
        next_revision = current.revision + 1
        self.connection.execute(
            "UPDATE external_applications SET revision=?, record_json=?, sort_order=?, "
            "fingerprint=? WHERE tenant_id=? AND scope=? AND project_id=? AND entry_name=?",
            (
                next_revision, self.dumps(record), record.sort_order, self.fingerprint(record),
                record.tenant_id, record.scope, record.project_id, name,
            ),
        )
        self._audit(
            record.tenant_id, record.scope, record.project_id, name, next_revision,
            event_type, actor_id, occurred_at, audit_reason,
        )
        return StoredExternalApplication(record, next_revision)

    def delete(
        self,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> None:
        _validate_audit_metadata(actor_id, occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
            raise ValueError("INVALID_EXPECTED_EXTERNAL_APPLICATION_REVISION")
        name = _normalized_entry_name(entry_name)
        current = self.get(tenant_id, scope, project_id, name)
        if current.revision != expected_revision:
            raise ExternalApplicationRevisionConflict("EXTERNAL_APPLICATION_REVISION_CONFLICT")
        self.connection.execute(
            "DELETE FROM external_applications "
            "WHERE tenant_id=? AND scope=? AND project_id=? AND entry_name=?",
            (tenant_id, scope, project_id, name),
        )
        # The delete keeps its own audit revision so the trail names the entry afterwards;
        # the row it describes is gone, the fact that it was removed is not.
        self._audit(
            tenant_id, scope, project_id, name, current.revision + 1,
            DELETE_EVENT, actor_id, occurred_at, audit_reason,
        )

    def history(
        self, tenant_id: str, scope: str, project_id: str, entry_name: str
    ) -> tuple[ExternalApplicationAuditEvent, ...]:
        rows = self.connection.execute(
            "SELECT revision, event_type, actor_id, occurred_at, reason "
            "FROM external_application_audit "
            "WHERE tenant_id=? AND scope=? AND project_id=? AND entry_name=? ORDER BY revision",
            (tenant_id, scope, project_id, _normalized_entry_name(entry_name)),
        ).fetchall()
        return tuple(
            ExternalApplicationAuditEvent(
                _normalized_entry_name(entry_name), int(row[0]), row[1], row[2],
                _coerce_datetime(row[3]), row[4],
            )
            for row in rows
        )

    def _entry_exists(
        self, tenant_id: str, scope: str, project_id: str, name: str
    ) -> bool:
        row = self.connection.execute(
            "SELECT 1 FROM external_applications "
            "WHERE tenant_id=? AND scope=? AND project_id=? AND entry_name=?",
            (tenant_id, scope, project_id, name),
        ).fetchone()
        return row is not None

    def _find_by_idempotency(
        self, tenant_id: str, scope: str, project_id: str, key: str
    ) -> tuple[str, str, int] | None:
        row = self.connection.execute(
            "SELECT entry_name, fingerprint, revision FROM external_applications "
            "WHERE tenant_id=? AND scope=? AND project_id=? AND idempotency_key=?",
            (tenant_id, scope, project_id, key),
        ).fetchone()
        return None if row is None else (row[0], row[1], int(row[2]))

    def _audit(
        self,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        revision: int,
        event_type: str,
        actor_id: str,
        occurred_at: datetime,
        reason: str,
    ) -> None:
        self.connection.execute(
            "INSERT INTO external_application_audit "
            "(tenant_id, scope, project_id, entry_name, revision, event_type, actor_id, "
            "occurred_at, reason) VALUES (?,?,?,?,?,?,?,?,?)",
            (
                tenant_id, scope, project_id, entry_name, revision, event_type, actor_id,
                occurred_at.astimezone(timezone.utc).isoformat(), reason,
            ),
        )


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class PostgresExternalApplicationStore(_ExternalApplicationStoreBase):
    """Postgres mirror of the dictionary, for the deployed runtime.

    Same columns, same rules, same error codes; the dialect differs. ``FOR UPDATE`` on the
    write paths is what the SQLite side gets from the preview runtime's ``BEGIN IMMEDIATE``,
    so a stale revision cannot win between the read and the write on either backend.
    """

    def _ddl(self) -> tuple[str, ...]:
        return tuple(
            statement.format(
                dialect_prefix="", text="TEXT", rev="BIGINT", int="INTEGER",
                when="TIMESTAMPTZ", reason_default=" DEFAULT ''",
            )
            for statement in _SHARED_DDL
        ) + (
            "CREATE INDEX IF NOT EXISTS external_application_scope "
            "ON external_applications (tenant_id, scope, project_id, sort_order, entry_name)",
        )

    def persist(
        self,
        record: ExternalApplicationRecord,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> StoredExternalApplication:
        name, _ = self.normalize(record)
        _validate_idempotency_key(idempotency_key)
        _validate_audit_metadata(actor_id, occurred_at)
        fingerprint = self.fingerprint(record)
        existing = self._find_by_idempotency(record.tenant_id, record.scope, record.project_id, idempotency_key)
        if existing is not None:
            if existing[1] != fingerprint:
                raise ExternalApplicationIdempotencyReuse("EXTERNAL_APPLICATION_IDEMPOTENCY_KEY_REUSE")
            return self.get(record.tenant_id, record.scope, record.project_id, existing[0])
        try:
            self.connection.execute(
                "INSERT INTO external_applications "
                "(tenant_id, scope, project_id, entry_name, idempotency_key, fingerprint, "
                "revision, record_json, sort_order) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    record.tenant_id, record.scope, record.project_id, name, idempotency_key,
                    fingerprint, 1, self.dumps(record), record.sort_order,
                ),
            )
        except Exception as exc:  # noqa: BLE001 - dialect-specific integrity error
            if "duplicate key" in str(exc) or "UNIQUE" in str(exc):
                raise ExternalApplicationNameNotUnique(
                    "EXTERNAL_APPLICATION_NAME_NOT_UNIQUE"
                ) from exc
            raise
        self._audit(
            record.tenant_id, record.scope, record.project_id, name, 1,
            CREATE_EVENT, actor_id, occurred_at, "",
        )
        return StoredExternalApplication(record, 1)

    def get(
        self, tenant_id: str, scope: str, project_id: str, entry_name: str
    ) -> StoredExternalApplication:
        row = self.connection.execute(
            "SELECT record_json, revision FROM external_applications "
            "WHERE tenant_id=%s AND scope=%s AND project_id=%s AND entry_name=%s",
            (tenant_id, scope, project_id, _normalized_entry_name(entry_name)),
        ).fetchone()
        if row is None:
            raise KeyError("EXTERNAL_APPLICATION_NOT_FOUND")
        return StoredExternalApplication(self.from_json(row[0]), int(row[1]))

    def list(
        self,
        tenant_id: str,
        scope: str,
        project_id: str,
        *,
        visible_only: bool = False,
        search: str | None = None,
        limit: int = DEFAULT_EXTERNAL_APPLICATION_PAGE_SIZE,
    ) -> tuple[StoredExternalApplication, ...]:
        if scope not in EXTERNAL_APPLICATION_SCOPES:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_SCOPE")
        _validate_page_limit(limit)
        query = (
            "SELECT record_json, revision FROM external_applications "
            "WHERE tenant_id=%s AND scope=%s AND project_id=%s"
        )
        params: list[object] = [tenant_id, scope, project_id]
        if visible_only:
            query += " AND COALESCE(record_json::json->>'visible_in_menu', %s)=%s"
            params.extend([YES, YES])
        if search:
            query += (
                " AND (entry_name LIKE %s ESCAPE '\\' OR "
                "LOWER(record_json::json->>'menu_name') LIKE %s ESCAPE '\\')"
            )
            # Postgres LIKE is case-sensitive, unlike SQLite's, and the entry_name column holds
            # the case-folded key, so that half takes a folded needle. Without it the same search
            # string ("Calc") would hit on the preview database and miss on the deployed one.
            needle = "%" + _escape_like(search) + "%"
            params.extend([needle.lower(), needle.lower()])
        query += " ORDER BY sort_order, entry_name LIMIT %s"
        params.append(limit)
        rows = self.connection.execute(query, tuple(params)).fetchall()
        return tuple(StoredExternalApplication(self.from_json(r[0]), int(r[1])) for r in rows)

    def update(
        self,
        record: ExternalApplicationRecord,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        event_type: str = UPDATE_EVENT,
        audit_reason: str = "",
    ) -> StoredExternalApplication:
        name, _ = self.normalize(record)
        _validate_audit_metadata(actor_id, occurred_at)
        if event_type not in EXTERNAL_APPLICATION_EVENT_TYPES:
            raise ValueError("INVALID_EXTERNAL_APPLICATION_EVENT_TYPE")
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
            raise ValueError("INVALID_EXPECTED_EXTERNAL_APPLICATION_REVISION")
        if expected_revision < 1 or expected_revision > MAX_SAFE_REVISION:
            raise ValueError("INVALID_EXPECTED_EXTERNAL_APPLICATION_REVISION")
        row = self.connection.execute(
            "SELECT revision FROM external_applications "
            "WHERE tenant_id=%s AND scope=%s AND project_id=%s AND entry_name=%s FOR UPDATE",
            (record.tenant_id, record.scope, record.project_id, name),
        ).fetchone()
        if row is None:
            raise KeyError("EXTERNAL_APPLICATION_NOT_FOUND")
        current = int(row[0])
        if current != expected_revision:
            raise ExternalApplicationRevisionConflict("EXTERNAL_APPLICATION_REVISION_CONFLICT")
        if current >= MAX_SAFE_REVISION:
            raise ValueError("EXTERNAL_APPLICATION_REVISION_EXHAUSTED")
        next_revision = current + 1
        self.connection.execute(
            "UPDATE external_applications SET revision=%s, record_json=%s, sort_order=%s, "
            "fingerprint=%s WHERE tenant_id=%s AND scope=%s AND project_id=%s AND entry_name=%s",
            (
                next_revision, self.dumps(record), record.sort_order, self.fingerprint(record),
                record.tenant_id, record.scope, record.project_id, name,
            ),
        )
        self._audit(
            record.tenant_id, record.scope, record.project_id, name, next_revision,
            event_type, actor_id, occurred_at, audit_reason,
        )
        return StoredExternalApplication(record, next_revision)

    def delete(
        self,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
        audit_reason: str = "",
    ) -> None:
        _validate_audit_metadata(actor_id, occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
            raise ValueError("INVALID_EXPECTED_EXTERNAL_APPLICATION_REVISION")
        name = _normalized_entry_name(entry_name)
        row = self.connection.execute(
            "SELECT revision FROM external_applications "
            "WHERE tenant_id=%s AND scope=%s AND project_id=%s AND entry_name=%s FOR UPDATE",
            (tenant_id, scope, project_id, name),
        ).fetchone()
        if row is None:
            raise KeyError("EXTERNAL_APPLICATION_NOT_FOUND")
        current = int(row[0])
        if current != expected_revision:
            raise ExternalApplicationRevisionConflict("EXTERNAL_APPLICATION_REVISION_CONFLICT")
        self.connection.execute(
            "DELETE FROM external_applications "
            "WHERE tenant_id=%s AND scope=%s AND project_id=%s AND entry_name=%s",
            (tenant_id, scope, project_id, name),
        )
        self._audit(
            tenant_id, scope, project_id, name, current + 1,
            DELETE_EVENT, actor_id, occurred_at, audit_reason,
        )

    def history(
        self, tenant_id: str, scope: str, project_id: str, entry_name: str
    ) -> tuple[ExternalApplicationAuditEvent, ...]:
        rows = self.connection.execute(
            "SELECT revision, event_type, actor_id, occurred_at, reason "
            "FROM external_application_audit "
            "WHERE tenant_id=%s AND scope=%s AND project_id=%s AND entry_name=%s ORDER BY revision",
            (tenant_id, scope, project_id, _normalized_entry_name(entry_name)),
        ).fetchall()
        return tuple(
            ExternalApplicationAuditEvent(
                _normalized_entry_name(entry_name), int(row[0]), row[1], row[2],
                _coerce_datetime(row[3]), row[4],
            )
            for row in rows
        )

    def _find_by_idempotency(
        self, tenant_id: str, scope: str, project_id: str, key: str
    ) -> tuple[str, str, int] | None:
        row = self.connection.execute(
            "SELECT entry_name, fingerprint, revision FROM external_applications "
            "WHERE tenant_id=%s AND scope=%s AND project_id=%s AND idempotency_key=%s",
            (tenant_id, scope, project_id, key),
        ).fetchone()
        return None if row is None else (row[0], row[1], int(row[2]))

    def _audit(
        self,
        tenant_id: str,
        scope: str,
        project_id: str,
        entry_name: str,
        revision: int,
        event_type: str,
        actor_id: str,
        occurred_at: datetime,
        reason: str,
    ) -> None:
        self.connection.execute(
            "INSERT INTO external_application_audit "
            "(tenant_id, scope, project_id, entry_name, revision, event_type, actor_id, "
            "occurred_at, reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                tenant_id, scope, project_id, entry_name, revision, event_type, actor_id,
                occurred_at.astimezone(timezone.utc), reason,
            ),
        )
