"""Project administration preferences, dictionaries and their audit trail.

Administration facts are project-scoped: one revision-guarded preference record
per project and a code-namespaced dictionary whose entries carry their own
revision. Every accepted write appends an immutable audit event and creates are
idempotent. Role grants are not stored here; they are read from the single
authorization policy so the administration screen cannot drift from enforcement.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

# G57530-01 §5 p.45: the WBS category has one administrative name and the
# guide's default is "Project Phase".
WBS_CATEGORY_DEFAULT_NAME = "Project Phase"

PREFERENCE_DEFAULTS = {
    "currency": "USD",
    "unit_of_measure": "day",
    "date_display": "gregorian",
    "decimal_places": 2,
    "fiscal_year_start_month": 1,
    "wbs_category_name": WBS_CATEGORY_DEFAULT_NAME,
    # G57530-01 p. 59: the Admin Preferences "Enable Password Policy" checkbox is
    # what decides whether a password must be at least 8 characters with one alpha
    # and one numeric, or simply 1-20 characters.
    "password_policy_enabled": False,
}

DATE_DISPLAY_VALUES = ("gregorian", "jalali")

DICTIONARY_CODES = (
    "baseline_type",
    "cost_category",
    "risk_category",
    "issue_type",
    "document_type",
    "document_status",
    "expense_category",
    "notebook_topic",
    "unit_of_measure",
    "wbs_category",
)

# G57530-01 §5 (printed pp.43-51) enumerates the tabs of the Admin Categories
# dialog and the commands each tab offers. ``ordering`` is Shift Up/Down,
# ``hierarchy`` adds Shift Right (demote) and Shift Left (promote), and
# ``renameable_category`` marks the WBS Category tab, whose own name is editable
# while its values and their assignments stay unchanged (p.45). ``cost_category``
# and ``issue_type`` are CUBI dictionaries that predate this crosswalk; they stay
# available and follow the guide's tabs.
ADMIN_CATEGORY_TABS: tuple[dict[str, object], ...] = (
    {
        "code": "baseline_type",
        "en": "Baseline Types",
        "fa": "انواع خط‌مبنا",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "expense_category",
        "en": "Expense Categories",
        "fa": "دسته‌های هزینه",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "wbs_category",
        "en": "WBS Category",
        "fa": "دستهٔ WBS",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
        "renameable_category": True,
    },
    {
        "code": "document_type",
        "en": "Document Categories",
        "fa": "دسته‌های سند",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "document_status",
        "en": "Document Status",
        "fa": "وضعیت سند",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "risk_category",
        "en": "Risk Categories",
        "fa": "دسته‌های ریسک",
        "ordering": True,
        "hierarchy": True,
        "create": True,
        "rename": True,
        "delete": True,
        "cascade_delete": True,
    },
    {
        "code": "notebook_topic",
        "en": "Notebook Topics",
        "fa": "موضوعات دفترچه",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
        "attributes": ("eps", "project", "wbs", "activity"),
    },
    {
        "code": "unit_of_measure",
        "en": "Units of Measure",
        "fa": "واحدهای اندازه‌گیری",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
        "in_use_confirm": True,
    },
    {
        "code": "cost_category",
        "en": "Cost Categories",
        "fa": "دسته‌های هزینه ساخت",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
    {
        "code": "issue_type",
        "en": "Issue Types",
        "fa": "انواع مسئله",
        "ordering": True,
        "create": True,
        "rename": True,
        "delete": True,
    },
)

CATEGORY_TAB_CODES = tuple(str(tab["code"]) for tab in ADMIN_CATEGORY_TABS)

CATEGORY_TAB_BY_CODE: dict[str, dict[str, object]] = {
    str(tab["code"]): tab for tab in ADMIN_CATEGORY_TABS
}

HIERARCHICAL_DICTIONARY_CODES = tuple(
    str(code) for code in CATEGORY_TAB_CODES
    if CATEGORY_TAB_BY_CODE[str(code)].get("hierarchy")
)

# Notebook Topics carry one boolean per view the guide lists (p.50: "Mark the
# checkbox in the appropriate column to make the new notebook available in EPS,
# Project, WBS, or Activity views").
ENTRY_ATTRIBUTE_SCHEMA: dict[str, tuple[str, ...]] = {
    "notebook_topic": ("eps", "project", "wbs", "activity"),
}

CATEGORY_MOVE_DIRECTIONS = ("up", "down", "right", "left")

MAX_CATEGORY_DEPTH = 8


def _check_parent(
    entries: "tuple[DictionaryEntry, ...]",
    dictionary_code: str,
    entry_id: str,
    parent_entry_id: str | None,
) -> None:
    """Enforce the Admin Categories hierarchy rules for one parent change.

    ``entries`` is the current sibling set of the same dictionary. A parent must
    exist, the dictionary must be one the guide gives hierarchy to, the chain
    must stay acyclic and within ``MAX_CATEGORY_DEPTH``.
    """
    if parent_entry_id is None:
        return
    if dictionary_code not in HIERARCHICAL_DICTIONARY_CODES:
        raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_HIERARCHICAL")
    by_id = {entry.entry_id: entry for entry in entries}
    if parent_entry_id not in by_id:
        raise AdministrationPersistenceError("ADMIN_DICTIONARY_PARENT_NOT_FOUND")
    if parent_entry_id == entry_id:
        raise AdministrationPersistenceError("ADMIN_DICTIONARY_PARENT_IS_SELF")
    depth = 1
    cursor: str | None = parent_entry_id
    seen: set[str] = set()
    while cursor is not None:
        if cursor == entry_id or cursor in seen:
            raise AdministrationPersistenceError("ADMIN_DICTIONARY_CYCLE")
        seen.add(cursor)
        parent = by_id.get(cursor)
        cursor = parent.parent_entry_id if parent is not None else None
        depth += 1
    if depth > MAX_CATEGORY_DEPTH:
        raise AdministrationPersistenceError("ADMIN_DICTIONARY_TOO_DEEP")


def _attribute_names(dictionary_code: str) -> tuple[str, ...]:
    return ENTRY_ATTRIBUTE_SCHEMA.get(dictionary_code, ())


def _dump_attributes(attributes: object) -> str:
    return json.dumps(dict(attributes or {}), sort_keys=True)


def _load_attributes(raw: object) -> dict[str, Any]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return dict(raw)
    try:
        decoded = json.loads(str(raw))
    except (TypeError, ValueError):
        return {}
    return decoded if isinstance(decoded, dict) else {}



def _normalize_attributes(
    dictionary_code: str, attributes: object
) -> dict[str, bool]:
    """Validate per-code attributes into a complete ``{name: bool}`` mapping."""
    names = _attribute_names(dictionary_code)
    if attributes is None:
        return {name: False for name in names}
    if not isinstance(attributes, dict):
        raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_ATTRIBUTES")
    unknown = set(attributes) - set(names)
    if unknown:
        raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_ATTRIBUTES")
    resolved: dict[str, bool] = {}
    for name in names:
        value = attributes.get(name, False)
        if not isinstance(value, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_ATTRIBUTES")
        resolved[name] = value
    return resolved



class AdministrationPersistenceError(ValueError):
    """Raised when an administration fact violates its contract."""


class AdministrationRevisionConflict(AdministrationPersistenceError):
    """Raised when a write carries a stale record revision."""


class AdministrationIdempotencyReuse(AdministrationPersistenceError):
    """Raised when an idempotency key is reused for different content."""


def _required_text(value: object, code: str, maximum: int = 120) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AdministrationPersistenceError(code)
    if len(value) > maximum:
        raise AdministrationPersistenceError(code)
    return value.strip()


def _iso(occurred_at: datetime) -> str:
    if not isinstance(occurred_at, datetime) or occurred_at.tzinfo is None:
        raise AdministrationPersistenceError("INVALID_ADMIN_OCCURRED_AT")
    return occurred_at.isoformat()


def _actor(actor_id: str) -> str:
    return _required_text(actor_id, "INVALID_ADMIN_ACTOR")


@dataclass(frozen=True)
class AdministrationPreferences:
    tenant_id: str
    project_id: str
    currency: str = PREFERENCE_DEFAULTS["currency"]
    unit_of_measure: str = PREFERENCE_DEFAULTS["unit_of_measure"]
    date_display: str = PREFERENCE_DEFAULTS["date_display"]
    decimal_places: int = PREFERENCE_DEFAULTS["decimal_places"]
    fiscal_year_start_month: int = PREFERENCE_DEFAULTS["fiscal_year_start_month"]
    wbs_category_name: str = PREFERENCE_DEFAULTS["wbs_category_name"]
    password_policy_enabled: bool = PREFERENCE_DEFAULTS["password_policy_enabled"]
    revision: int = 0
    updated_at: str | None = None
    updated_by: str | None = None

    def validate(self) -> None:
        _required_text(self.tenant_id, "INVALID_ADMIN_TENANT")
        _required_text(self.project_id, "INVALID_ADMIN_PROJECT")
        currency = _required_text(self.currency, "INVALID_ADMIN_CURRENCY", 3)
        if len(currency) != 3 or not currency.isalpha() or not currency.isupper():
            raise AdministrationPersistenceError("INVALID_ADMIN_CURRENCY")
        _required_text(self.unit_of_measure, "INVALID_ADMIN_UNIT", 20)
        if self.date_display not in DATE_DISPLAY_VALUES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DATE_DISPLAY")
        if isinstance(self.decimal_places, bool) or not isinstance(
            self.decimal_places, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_DECIMAL_PLACES")
        if not 0 <= self.decimal_places <= 4:
            raise AdministrationPersistenceError("INVALID_ADMIN_DECIMAL_PLACES")
        if isinstance(self.fiscal_year_start_month, bool) or not isinstance(
            self.fiscal_year_start_month, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_FISCAL_MONTH")
        if not 1 <= self.fiscal_year_start_month <= 12:
            raise AdministrationPersistenceError("INVALID_ADMIN_FISCAL_MONTH")
        _required_text(self.wbs_category_name, "INVALID_ADMIN_WBS_CATEGORY", 80)
        # Stored as 0/1 in both engines and accepted as a real boolean here, so a
        # payload cannot smuggle a truthy string into the policy flag (p. 59).
        if not isinstance(self.password_policy_enabled, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_PASSWORD_POLICY")
        if not isinstance(self.revision, int) or self.revision < 0:
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")

    def as_dict(self) -> dict[str, Any]:
        return {
            "currency": self.currency,
            "unit_of_measure": self.unit_of_measure,
            "date_display": self.date_display,
            "decimal_places": self.decimal_places,
            "fiscal_year_start_month": self.fiscal_year_start_month,
            "wbs_category_name": self.wbs_category_name,
            "password_policy_enabled": self.password_policy_enabled,
            "revision": self.revision,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
        }


@dataclass(frozen=True)
class DictionaryEntry:
    tenant_id: str
    project_id: str
    dictionary_code: str
    entry_id: str
    label: str
    sequence: int = 0
    is_active: bool = True
    revision: int = 1
    updated_at: str | None = None
    updated_by: str | None = None
    parent_entry_id: str | None = None
    attributes: dict[str, bool] = field(default_factory=dict)

    def validate(self) -> None:
        _required_text(self.tenant_id, "INVALID_ADMIN_TENANT")
        _required_text(self.project_id, "INVALID_ADMIN_PROJECT")
        if self.dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        entry_id = _required_text(
            self.entry_id, "INVALID_ADMIN_DICTIONARY_ENTRY", 32
        )
        if not all(
            character.isalnum() or character in "_-" for character in entry_id
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_ENTRY")
        _required_text(self.label, "INVALID_ADMIN_DICTIONARY_LABEL", 80)
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int):
            raise AdministrationPersistenceError("INVALID_ADMIN_SEQUENCE")
        if not 0 <= self.sequence <= 9999:
            raise AdministrationPersistenceError("INVALID_ADMIN_SEQUENCE")
        if not isinstance(self.is_active, bool):
            raise AdministrationPersistenceError("INVALID_ADMIN_ACTIVE")
        if not isinstance(self.revision, int) or self.revision < 1:
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        if self.parent_entry_id is not None:
            parent = _required_text(
                self.parent_entry_id, "INVALID_ADMIN_DICTIONARY_PARENT", 32
            )
            if parent == self.entry_id:
                raise AdministrationPersistenceError("ADMIN_DICTIONARY_PARENT_IS_SELF")
            if self.dictionary_code not in HIERARCHICAL_DICTIONARY_CODES:
                raise AdministrationPersistenceError(
                    "ADMIN_DICTIONARY_NOT_HIERARCHICAL"
                )
        normalized = _normalize_attributes(
            self.dictionary_code, self.attributes
        )
        if normalized != self.attributes:
            # The entry is frozen, so the completed attribute set is written
            # back through the dataclass escape hatch rather than a new object.
            object.__setattr__(self, "attributes", normalized)

    def as_dict(self) -> dict[str, Any]:
        return {
            "dictionary_code": self.dictionary_code,
            "entry_id": self.entry_id,
            "label": self.label,
            "sequence": self.sequence,
            "is_active": self.is_active,
            "parent_entry_id": self.parent_entry_id,
            "attributes": dict(self.attributes),
            "revision": self.revision,
            "updated_at": self.updated_at,
            "updated_by": self.updated_by,
        }

    def sibling_key(self) -> str | None:
        """Entries sharing a parent share one ordering group (Shift Up/Down)."""
        return self.parent_entry_id


@dataclass(frozen=True)
class AdministrationAuditEvent:
    tenant_id: str
    project_id: str
    entity_kind: str
    entity_id: str
    action: str
    actor_id: str
    occurred_at: str
    revision: int
    details: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "entity_kind": self.entity_kind,
            "entity_id": self.entity_id,
            "action": self.action,
            "actor_id": self.actor_id,
            "occurred_at": self.occurred_at,
            "revision": self.revision,
            "details": self.details,
        }


@dataclass(frozen=True)
class ReferenceSource:
    """One place where a dictionary entry id is assigned to project data.

    ``column`` names a plain code column; when ``json_field`` is set the column
    holds the record's JSON blob and the assignment lives inside it.
    """

    table: str
    column: str
    label: str
    json_field: str | None = None


# G57530-01 §5 p.51 prompts when a unit of measure "is still in use", and the
# risk/document sections assign these codes, so the Admin Categories grid has to
# count the real assignments instead of guessing. Codes without a stored
# assignment column in this build (cost_category, notebook_topic, wbs_category)
# are intentionally absent: their count is unknown, never zero.
REFERENCE_SOURCES: dict[str, tuple[ReferenceSource, ...]] = {
    "unit_of_measure": (
        ReferenceSource("p6_resource_master", "unit_of_measure", "resources"),
    ),
    "expense_category": (
        ReferenceSource("p6_expense", "category", "expenses"),
    ),
    "baseline_type": (
        ReferenceSource("p6_baseline", "baseline_type", "baselines"),
    ),
    "issue_type": (
        ReferenceSource("p6_issue", "issue_type", "issues"),
    ),
    "risk_category": (
        ReferenceSource("project_risk", "risk_json", "risks", json_field="category"),
    ),
    "document_type": (
        ReferenceSource(
            "project_documents",
            "document_json",
            "documents",
            json_field="resource_type",
        ),
    ),
    "document_status": (
        ReferenceSource(
            "project_documents",
            "document_json",
            "documents",
            json_field="status",
        ),
    ),
}


def _table_present(
    connection: object, *, postgres: bool, table: str
) -> bool:
    """Whether an assignment table exists in this database."""
    if postgres:
        present = connection.execute("SELECT to_regclass(%s)", (table,)).fetchone()
        return present is not None and present[0] is not None
    return (
        connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = ? AND name = ?",
            ("table", table),
        ).fetchone()
        is not None
    )


def _validate_entry_parent(store: object, entry: "DictionaryEntry") -> None:
    """Guard the hierarchy before a dictionary write reaches the database.

    G57530-01 §5 p.49 lets only the risk categories nest, so the read runs on
    the requests that actually name a parent and leaves the flat tabs alone.
    """
    if entry.parent_entry_id is None:
        return
    _check_parent(
        store.list_dictionary(
            entry.tenant_id,
            entry.project_id,
            dictionary_code=entry.dictionary_code,
        ),
        entry.dictionary_code,
        entry.entry_id,
        entry.parent_entry_id,
    )


def _count_entry_references(
    connection: object,
    *,
    postgres: bool,
    tenant_id: str,
    project_id: str,
    dictionary_code: str,
    entry_ids: tuple[str, ...],
) -> dict[str, int]:
    """Count live assignments for ``entry_ids`` across the project database."""
    sources = REFERENCE_SOURCES.get(dictionary_code, ())
    wanted = tuple(
        entry_id for entry_id in entry_ids if isinstance(entry_id, str) and entry_id
    )
    if not sources or not wanted:
        return {}
    placeholder = "%s" if postgres else "?"
    counts: dict[str, int] = {}
    for source in sources:
        if not _table_present(connection, postgres=postgres, table=source.table):
            continue
        if source.json_field:
            expression = (
                f"({source.column}::json ->> '{source.json_field}')"
                if postgres
                else f"json_extract({source.column}, '$.{source.json_field}')"
            )
        else:
            expression = source.column
        markers = ", ".join([placeholder] * len(wanted))
        rows = connection.execute(
            f"SELECT {expression}, COUNT(*) FROM {source.table} "
            f"WHERE tenant_id={placeholder} AND project_id={placeholder} "
            f"AND {expression} IN ({markers}) GROUP BY {expression}",
            (tenant_id, project_id, *wanted),
        ).fetchall()
        for row in rows:
            key = str(row[0])
            counts[key] = counts.get(key, 0) + int(row[1])
    return counts


# G57530-01 §5 p.51 spells out one detach rule: "The unit of measure is deleted
# from the resource, but the resource remains."  Other dictionaries keep their
# historic value, so their assignments are only counted, never rewritten.
DETACHABLE_SOURCES: dict[str, tuple[ReferenceSource, ...]] = {
    "unit_of_measure": REFERENCE_SOURCES["unit_of_measure"],
}


def _detach_entry_assignments(
    connection: object,
    *,
    postgres: bool,
    tenant_id: str,
    project_id: str,
    dictionary_code: str,
    entry_ids: tuple[str, ...],
) -> dict[str, int]:
    """Blank the plain-column assignments of ``entry_ids``, per source label."""
    sources = DETACHABLE_SOURCES.get(dictionary_code, ())
    wanted = tuple(
        entry_id for entry_id in entry_ids if isinstance(entry_id, str) and entry_id
    )
    if not sources or not wanted:
        return {}
    placeholder = "%s" if postgres else "?"
    detached: dict[str, int] = {}
    for source in sources:
        if source.json_field:
            continue
        if not _table_present(connection, postgres=postgres, table=source.table):
            continue
        markers = ", ".join([placeholder] * len(wanted))
        result = connection.execute(
            f"UPDATE {source.table} SET {source.column} = NULL "
            f"WHERE tenant_id={placeholder} AND project_id={placeholder} "
            f"AND {source.column} IN ({markers})",
            (tenant_id, project_id, *wanted),
        )
        detached[source.label] = detached.get(source.label, 0) + int(
            getattr(result, "rowcount", 0) or 0
        )
    return detached


class AdministrationStore(Protocol):
    def read_preferences(
        self, tenant_id: str, project_id: str
    ) -> AdministrationPreferences: ...

    def write_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences: ...

    def list_dictionary(
        self,
        tenant_id: str,
        project_id: str,
        *,
        dictionary_code: str | None = None,
        search: str | None = None,
        include_inactive: bool = True,
    ) -> tuple[DictionaryEntry, ...]: ...

    def read_dictionary_entry(
        self, tenant_id: str, project_id: str, dictionary_code: str, entry_id: str
    ) -> DictionaryEntry: ...

    def create_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry: ...

    def update_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry: ...

    def delete_dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None: ...

    def audit_history(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdministrationAuditEvent, ...]: ...

    def count_entry_references(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]: ...

    def detach_entry_assignments(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]: ...


class SQLiteAdministrationStore:
    """SQLite implementation shared by the preview runtime and API tests."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")

    def initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS project_administration_preferences (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                currency TEXT NOT NULL,
                unit_of_measure TEXT NOT NULL,
                date_display TEXT NOT NULL,
                decimal_places INTEGER NOT NULL,
                fiscal_year_start_month INTEGER NOT NULL,
                wbs_category_name TEXT NOT NULL DEFAULT 'Project Phase',
                password_policy_enabled INTEGER NOT NULL DEFAULT 0,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id)
            );
            CREATE TABLE IF NOT EXISTS project_administration_dictionary (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                dictionary_code TEXT NOT NULL,
                entry_id TEXT NOT NULL,
                label TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                is_active INTEGER NOT NULL,
                parent_entry_id TEXT,
                attributes TEXT NOT NULL DEFAULT '{}',
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, dictionary_code, entry_id)
            );
            CREATE TABLE IF NOT EXISTS project_administration_audit (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                entity_kind TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                action TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                revision INTEGER NOT NULL,
                details TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_administration_idempotency (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                response_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, idempotency_key)
            );
            """
        )
        # Databases created before the Admin Categories work carry neither the
        # WBS category name nor the hierarchy/attribute columns. Add them
        # in place so an existing project keeps its stored entries.
        preference_columns = {
            str(row[1])
            for row in self.connection.execute(
                "PRAGMA table_info(project_administration_preferences)"
            ).fetchall()
        }
        if "wbs_category_name" not in preference_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_preferences"
                " ADD COLUMN wbs_category_name TEXT NOT NULL"
                " DEFAULT 'Project Phase'"
            )
        dictionary_columns = {
            str(row[1])
            for row in self.connection.execute(
                "PRAGMA table_info(project_administration_dictionary)"
            ).fetchall()
        }
        if "parent_entry_id" not in dictionary_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_dictionary"
                " ADD COLUMN parent_entry_id TEXT"
            )
        if "attributes" not in dictionary_columns:
            self.connection.execute(
                "ALTER TABLE project_administration_dictionary"
                " ADD COLUMN attributes TEXT NOT NULL DEFAULT '{}'"
            )
        self.connection.commit()

    def read_preferences(
        self, tenant_id: str, project_id: str
    ) -> AdministrationPreferences:
        row = self.connection.execute(
            """SELECT currency, unit_of_measure, date_display, decimal_places,
                      fiscal_year_start_month, wbs_category_name,
                      password_policy_enabled, revision, updated_at, updated_by
               FROM project_administration_preferences
               WHERE tenant_id = ? AND project_id = ?""",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return AdministrationPreferences(
                tenant_id=tenant_id, project_id=project_id
            )
        return AdministrationPreferences(
            tenant_id=tenant_id,
            project_id=project_id,
            currency=row[0],
            unit_of_measure=row[1],
            date_display=row[2],
            decimal_places=row[3],
            fiscal_year_start_month=row[4],
            wbs_category_name=row[5],
            password_policy_enabled=bool(row[6]),
            revision=row[7],
            updated_at=row[8],
            updated_by=row[9],
        )

    def write_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences:
        preferences.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_preferences(
                preferences.tenant_id, preferences.project_id
            )
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict(
                    "ADMIN_PREFERENCES_REVISION_CONFLICT"
                )
            revision = current.revision + 1
            self.connection.execute(
                """INSERT INTO project_administration_preferences
                       (tenant_id, project_id, currency, unit_of_measure,
                        date_display, decimal_places, fiscal_year_start_month,
                        wbs_category_name, password_policy_enabled,
                        revision, updated_at, updated_by)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (tenant_id, project_id) DO UPDATE SET
                       currency = excluded.currency,
                       unit_of_measure = excluded.unit_of_measure,
                       date_display = excluded.date_display,
                       decimal_places = excluded.decimal_places,
                       fiscal_year_start_month = excluded.fiscal_year_start_month,
                       wbs_category_name = excluded.wbs_category_name,
                       password_policy_enabled = excluded.password_policy_enabled,
                       revision = excluded.revision,
                       updated_at = excluded.updated_at,
                       updated_by = excluded.updated_by""",
                (
                    preferences.tenant_id,
                    preferences.project_id,
                    preferences.currency,
                    preferences.unit_of_measure,
                    preferences.date_display,
                    preferences.decimal_places,
                    preferences.fiscal_year_start_month,
                    preferences.wbs_category_name,
                    1 if preferences.password_policy_enabled else 0,
                    revision,
                    stamp,
                    actor,
                ),
            )
            self._append_audit(
                preferences.tenant_id,
                preferences.project_id,
                "preferences",
                "project-preferences",
                "updated",
                actor,
                stamp,
                revision,
                "",
            )
        return AdministrationPreferences(
            tenant_id=preferences.tenant_id,
            project_id=preferences.project_id,
            currency=preferences.currency,
            unit_of_measure=preferences.unit_of_measure,
            date_display=preferences.date_display,
            decimal_places=preferences.decimal_places,
            fiscal_year_start_month=preferences.fiscal_year_start_month,
            wbs_category_name=preferences.wbs_category_name,
            password_policy_enabled=preferences.password_policy_enabled,
            revision=revision,
            updated_at=stamp,
            updated_by=actor,
        )

    def list_dictionary(
        self,
        tenant_id: str,
        project_id: str,
        *,
        dictionary_code: str | None = None,
        search: str | None = None,
        include_inactive: bool = True,
    ) -> tuple[DictionaryEntry, ...]:
        if dictionary_code is not None and dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        query = (
            """SELECT dictionary_code, entry_id, label, sequence, is_active,
                      revision, updated_at, updated_by, parent_entry_id,
                      attributes
               FROM project_administration_dictionary
               WHERE tenant_id = ? AND project_id = ?"""
        )
        params: list[object] = [tenant_id, project_id]
        if dictionary_code:
            query += " AND dictionary_code = ?"
            params.append(dictionary_code)
        if not include_inactive:
            query += " AND is_active = 1"
        if search:
            pattern = f"%{search}%"
            query += " AND (entry_id LIKE ? OR label LIKE ?)"
            params.extend([pattern, pattern])
        query += " ORDER BY dictionary_code, sequence, entry_id"
        return tuple(
            DictionaryEntry(
                tenant_id=tenant_id,
                project_id=project_id,
                dictionary_code=row[0],
                entry_id=row[1],
                label=row[2],
                sequence=row[3],
                is_active=bool(row[4]),
                revision=row[5],
                updated_at=row[6],
                updated_by=row[7],
                parent_entry_id=row[8],
                attributes=_normalize_attributes(row[0], _load_attributes(row[9])),
            )
            for row in self.connection.execute(query, tuple(params)).fetchall()
        )

    def read_dictionary_entry(
        self, tenant_id: str, project_id: str, dictionary_code: str, entry_id: str
    ) -> DictionaryEntry:
        row = self.connection.execute(
            """SELECT label, sequence, is_active, revision, updated_at, updated_by,
                      parent_entry_id, attributes
               FROM project_administration_dictionary
               WHERE tenant_id = ? AND project_id = ?
                 AND dictionary_code = ? AND entry_id = ?""",
            (tenant_id, project_id, dictionary_code, entry_id),
        ).fetchone()
        if row is None:
            raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_FOUND")
        return DictionaryEntry(
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_id=entry_id,
            label=row[0],
            sequence=row[1],
            is_active=bool(row[2]),
            revision=row[3],
            updated_at=row[4],
            updated_by=row[5],
            parent_entry_id=row[6],
            attributes=_normalize_attributes(
                dictionary_code, _load_attributes(row[7])
            ),
        )

    def create_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        entry.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        key = _required_text(
            idempotency_key, "ADMIN_IDEMPOTENCY_KEY_REQUIRED", 120
        )
        request_hash = hashlib.sha256(
            json.dumps(
                {
                    "dictionary_code": entry.dictionary_code,
                    "entry_id": entry.entry_id,
                    "label": entry.label,
                    "sequence": entry.sequence,
                    "is_active": entry.is_active,
                    "parent_entry_id": entry.parent_entry_id,
                    "attributes": dict(entry.attributes),
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        with self.connection:
            cached = self.connection.execute(
                """SELECT request_hash, response_json
                   FROM project_administration_idempotency
                   WHERE tenant_id = ? AND project_id = ?
                     AND idempotency_key = ?""",
                (entry.tenant_id, entry.project_id, key),
            ).fetchone()
            if cached is not None:
                if cached[0] != request_hash:
                    raise AdministrationIdempotencyReuse(
                        "ADMIN_IDEMPOTENCY_KEY_REUSE"
                    )
                payload = json.loads(cached[1])
                return DictionaryEntry(
                    tenant_id=entry.tenant_id,
                    project_id=entry.project_id,
                    dictionary_code=payload["dictionary_code"],
                    entry_id=payload["entry_id"],
                    label=payload["label"],
                    sequence=payload["sequence"],
                    is_active=payload["is_active"],
                    revision=payload["revision"],
                    updated_at=payload["updated_at"],
                    updated_by=payload["updated_by"],
                    parent_entry_id=payload.get("parent_entry_id"),
                    attributes=_normalize_attributes(
                        payload["dictionary_code"],
                        _load_attributes(payload.get("attributes")),
                    ),
                )
            existing = self.connection.execute(
                """SELECT 1 FROM project_administration_dictionary
                   WHERE tenant_id = ? AND project_id = ?
                     AND dictionary_code = ? AND entry_id = ?""",
                (
                    entry.tenant_id,
                    entry.project_id,
                    entry.dictionary_code,
                    entry.entry_id,
                ),
            ).fetchone()
            if existing is not None:
                raise AdministrationPersistenceError(
                    "ADMIN_DICTIONARY_ID_ALREADY_EXISTS"
                )
            _validate_entry_parent(self, entry)
            revision = 1
            self.connection.execute(
                """INSERT INTO project_administration_dictionary
                       (tenant_id, project_id, dictionary_code, entry_id, label,
                        sequence, is_active, revision, updated_at, updated_by,
                        parent_entry_id, attributes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    entry.tenant_id,
                    entry.project_id,
                    entry.dictionary_code,
                    entry.entry_id,
                    entry.label,
                    entry.sequence,
                    1 if entry.is_active else 0,
                    revision,
                    stamp,
                    actor,
                    entry.parent_entry_id,
                    _dump_attributes(entry.attributes),
                ),
            )
            stored = DictionaryEntry(
                tenant_id=entry.tenant_id,
                project_id=entry.project_id,
                dictionary_code=entry.dictionary_code,
                entry_id=entry.entry_id,
                label=entry.label,
                sequence=entry.sequence,
                is_active=entry.is_active,
                revision=revision,
                updated_at=stamp,
                updated_by=actor,
                parent_entry_id=entry.parent_entry_id,
                attributes=dict(entry.attributes),
            )
            self.connection.execute(
                """INSERT INTO project_administration_idempotency
                       (tenant_id, project_id, idempotency_key, request_hash,
                        response_json)
                   VALUES (?, ?, ?, ?, ?)""",
                (
                    entry.tenant_id,
                    entry.project_id,
                    key,
                    request_hash,
                    json.dumps(stored.as_dict(), sort_keys=True),
                ),
            )
            self._append_audit(
                entry.tenant_id,
                entry.project_id,
                "dictionary",
                f"{entry.dictionary_code}/{entry.entry_id}",
                "created",
                actor,
                stamp,
                revision,
                stored.label,
            )
        return stored

    def update_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        entry.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_dictionary_entry(
                entry.tenant_id,
                entry.project_id,
                entry.dictionary_code,
                entry.entry_id,
            )
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict(
                    "ADMIN_DICTIONARY_REVISION_CONFLICT"
                )
            _validate_entry_parent(self, entry)
            revision = current.revision + 1
            self.connection.execute(
                """UPDATE project_administration_dictionary
                   SET label = ?, sequence = ?, is_active = ?, revision = ?,
                       updated_at = ?, updated_by = ?, parent_entry_id = ?,
                       attributes = ?
                   WHERE tenant_id = ? AND project_id = ?
                     AND dictionary_code = ? AND entry_id = ?""",
                (
                    entry.label,
                    entry.sequence,
                    1 if entry.is_active else 0,
                    revision,
                    stamp,
                    actor,
                    entry.parent_entry_id,
                    _dump_attributes(entry.attributes),
                    entry.tenant_id,
                    entry.project_id,
                    entry.dictionary_code,
                    entry.entry_id,
                ),
            )
            stored = DictionaryEntry(
                tenant_id=entry.tenant_id,
                project_id=entry.project_id,
                dictionary_code=entry.dictionary_code,
                entry_id=entry.entry_id,
                label=entry.label,
                sequence=entry.sequence,
                is_active=entry.is_active,
                revision=revision,
                updated_at=stamp,
                updated_by=actor,
                parent_entry_id=entry.parent_entry_id,
                attributes=dict(entry.attributes),
            )
            self._append_audit(
                entry.tenant_id,
                entry.project_id,
                "dictionary",
                f"{entry.dictionary_code}/{entry.entry_id}",
                "updated",
                actor,
                stamp,
                revision,
                stored.label,
            )
        return stored

    def delete_dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        with self.connection:
            current = self.read_dictionary_entry(
                tenant_id, project_id, dictionary_code, entry_id
            )
            if current.revision != expected_revision:
                raise AdministrationRevisionConflict(
                    "ADMIN_DICTIONARY_REVISION_CONFLICT"
                )
            self.connection.execute(
                """DELETE FROM project_administration_dictionary
                   WHERE tenant_id = ? AND project_id = ?
                     AND dictionary_code = ? AND entry_id = ?""",
                (tenant_id, project_id, dictionary_code, entry_id),
            )
            self._append_audit(
                tenant_id,
                project_id,
                "dictionary",
                f"{dictionary_code}/{entry_id}",
                "deleted",
                actor,
                stamp,
                current.revision + 1,
                current.label,
            )

    def audit_history(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdministrationAuditEvent, ...]:
        rows = self.connection.execute(
            """SELECT entity_kind, entity_id, action, actor_id, occurred_at,
                      revision, details
               FROM project_administration_audit
               WHERE tenant_id = ? AND project_id = ?
               ORDER BY occurred_at DESC, revision DESC""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(
            AdministrationAuditEvent(
                tenant_id=tenant_id,
                project_id=project_id,
                entity_kind=row[0],
                entity_id=row[1],
                action=row[2],
                actor_id=row[3],
                occurred_at=row[4],
                revision=row[5],
                details=row[6],
            )
            for row in rows
        )

    def count_entry_references(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]:
        if dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        return _count_entry_references(
            self.connection,
            postgres=False,
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_ids=tuple(entry_ids),
        )

    def detach_entry_assignments(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]:
        if dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        return _detach_entry_assignments(
            self.connection,
            postgres=False,
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_ids=tuple(entry_ids),
        )

    def _append_audit(
        self,
        tenant_id: str,
        project_id: str,
        entity_kind: str,
        entity_id: str,
        action: str,
        actor_id: str,
        occurred_at: str,
        revision: int,
        details: str,
    ) -> None:
        self.connection.execute(
            """INSERT INTO project_administration_audit
                   (tenant_id, project_id, entity_kind, entity_id, action,
                    actor_id, occurred_at, revision, details)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                tenant_id,
                project_id,
                entity_kind,
                entity_id,
                action,
                actor_id,
                occurred_at,
                revision,
                details,
            ),
        )


class PostgresAdministrationStore:
    """PostgreSQL twin of :class:`SQLiteAdministrationStore`.

    The store uses ``%s`` placeholders and never commits implicitly: the
    application's transaction manager owns the transaction, so a preference or
    dictionary change, its idempotency record and its audit row either all
    become visible or all roll back together. Writes carry their expected
    revision into the statement so a stale editor cannot overwrite a newer
    record.
    """

    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_preferences (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                currency TEXT NOT NULL,
                unit_of_measure TEXT NOT NULL,
                date_display TEXT NOT NULL,
                decimal_places INTEGER NOT NULL,
                fiscal_year_start_month INTEGER NOT NULL,
                wbs_category_name TEXT NOT NULL DEFAULT 'Project Phase',
                password_policy_enabled INTEGER NOT NULL DEFAULT 0,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_dictionary (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                dictionary_code TEXT NOT NULL,
                entry_id TEXT NOT NULL,
                label TEXT NOT NULL,
                sequence INTEGER NOT NULL,
                is_active INTEGER NOT NULL,
                revision INTEGER NOT NULL,
                updated_at TEXT NOT NULL,
                updated_by TEXT NOT NULL,
                parent_entry_id TEXT,
                attributes TEXT NOT NULL DEFAULT '{}',
                PRIMARY KEY (tenant_id, project_id, dictionary_code, entry_id)
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_audit (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                entity_kind TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                action TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                revision INTEGER NOT NULL,
                details TEXT NOT NULL
            )"""
        )
        self.connection.execute(
            """CREATE TABLE IF NOT EXISTS project_administration_idempotency (
                tenant_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                request_hash TEXT NOT NULL,
                response_json TEXT NOT NULL,
                PRIMARY KEY (tenant_id, project_id, idempotency_key)
            )"""
        )
        self.connection.execute(
            """CREATE INDEX IF NOT EXISTS idx_admin_audit_scope
               ON project_administration_audit
                  (tenant_id, project_id, occurred_at DESC)"""
        )
        # Databases created before the Admin Categories work get the new columns
        # in place; G57530-01 §5 keeps the WBS category name and the hierarchy
        # beside the existing rows rather than requiring a rebuild.
        for statement in (
            "ALTER TABLE project_administration_preferences ADD COLUMN IF NOT"
            " EXISTS wbs_category_name TEXT NOT NULL DEFAULT 'Project Phase'",
            "ALTER TABLE project_administration_dictionary ADD COLUMN IF NOT"
            " EXISTS parent_entry_id TEXT",
            "ALTER TABLE project_administration_dictionary ADD COLUMN IF NOT"
            " EXISTS attributes TEXT NOT NULL DEFAULT '{}'",
        ):
            self.connection.execute(statement)

    def read_preferences(
        self, tenant_id: str, project_id: str
    ) -> AdministrationPreferences:
        row = self.connection.execute(
            """SELECT currency, unit_of_measure, date_display, decimal_places,
                      fiscal_year_start_month, wbs_category_name,
                      password_policy_enabled, revision, updated_at, updated_by
               FROM project_administration_preferences
               WHERE tenant_id = %s AND project_id = %s""",
            (tenant_id, project_id),
        ).fetchone()
        if row is None:
            return AdministrationPreferences(
                tenant_id=tenant_id, project_id=project_id
            )
        return AdministrationPreferences(
            tenant_id=tenant_id,
            project_id=project_id,
            currency=row[0],
            unit_of_measure=row[1],
            date_display=row[2],
            decimal_places=row[3],
            fiscal_year_start_month=row[4],
            wbs_category_name=row[5],
            password_policy_enabled=bool(row[6]),
            revision=row[7],
            updated_at=row[8],
            updated_by=row[9],
        )

    def write_preferences(
        self,
        preferences: AdministrationPreferences,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> AdministrationPreferences:
        preferences.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        revision = expected_revision + 1
        result = self.connection.execute(
            """INSERT INTO project_administration_preferences
                   (tenant_id, project_id, currency, unit_of_measure,
                    date_display, decimal_places, fiscal_year_start_month,
                    wbs_category_name, password_policy_enabled,
                    revision, updated_at, updated_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id) DO UPDATE SET
                   currency = EXCLUDED.currency,
                   unit_of_measure = EXCLUDED.unit_of_measure,
                   date_display = EXCLUDED.date_display,
                   decimal_places = EXCLUDED.decimal_places,
                   fiscal_year_start_month = EXCLUDED.fiscal_year_start_month,
                   wbs_category_name = EXCLUDED.wbs_category_name,
                   password_policy_enabled = EXCLUDED.password_policy_enabled,
                   revision = EXCLUDED.revision,
                   updated_at = EXCLUDED.updated_at,
                   updated_by = EXCLUDED.updated_by
               WHERE project_administration_preferences.revision = %s""",
            (
                preferences.tenant_id,
                preferences.project_id,
                preferences.currency,
                preferences.unit_of_measure,
                preferences.date_display,
                preferences.decimal_places,
                preferences.fiscal_year_start_month,
                preferences.wbs_category_name,
                1 if preferences.password_policy_enabled else 0,
                revision,
                stamp,
                actor,
                expected_revision,
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict(
                "ADMIN_PREFERENCES_REVISION_CONFLICT"
            )
        self._append_audit(
            preferences.tenant_id,
            preferences.project_id,
            "preferences",
            "project-preferences",
            "updated",
            actor,
            stamp,
            revision,
            "",
        )
        return AdministrationPreferences(
            tenant_id=preferences.tenant_id,
            project_id=preferences.project_id,
            currency=preferences.currency,
            unit_of_measure=preferences.unit_of_measure,
            date_display=preferences.date_display,
            decimal_places=preferences.decimal_places,
            fiscal_year_start_month=preferences.fiscal_year_start_month,
            wbs_category_name=preferences.wbs_category_name,
            password_policy_enabled=preferences.password_policy_enabled,
            revision=revision,
            updated_at=stamp,
            updated_by=actor,
        )

    def list_dictionary(
        self,
        tenant_id: str,
        project_id: str,
        *,
        dictionary_code: str | None = None,
        search: str | None = None,
        include_inactive: bool = True,
    ) -> tuple[DictionaryEntry, ...]:
        if dictionary_code is not None and dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        query = (
            """SELECT dictionary_code, entry_id, label, sequence, is_active,
                      revision, updated_at, updated_by, parent_entry_id,
                      attributes
               FROM project_administration_dictionary
               WHERE tenant_id = %s AND project_id = %s"""
        )
        params: list[object] = [tenant_id, project_id]
        if dictionary_code:
            query += " AND dictionary_code = %s"
            params.append(dictionary_code)
        if not include_inactive:
            query += " AND is_active = 1"
        if search:
            pattern = f"%{search}%"
            query += " AND (entry_id LIKE %s OR label LIKE %s)"
            params.extend([pattern, pattern])
        query += " ORDER BY dictionary_code, sequence, entry_id"
        return tuple(
            DictionaryEntry(
                tenant_id=tenant_id,
                project_id=project_id,
                dictionary_code=row[0],
                entry_id=row[1],
                label=row[2],
                sequence=row[3],
                is_active=bool(row[4]),
                revision=row[5],
                updated_at=row[6],
                updated_by=row[7],
                parent_entry_id=row[8],
                attributes=_normalize_attributes(row[0], _load_attributes(row[9])),
            )
            for row in self.connection.execute(query, tuple(params)).fetchall()
        )

    def read_dictionary_entry(
        self, tenant_id: str, project_id: str, dictionary_code: str, entry_id: str
    ) -> DictionaryEntry:
        row = self.connection.execute(
            """SELECT label, sequence, is_active, revision, updated_at, updated_by,
                      parent_entry_id, attributes
               FROM project_administration_dictionary
               WHERE tenant_id = %s AND project_id = %s
                 AND dictionary_code = %s AND entry_id = %s""",
            (tenant_id, project_id, dictionary_code, entry_id),
        ).fetchone()
        if row is None:
            raise AdministrationPersistenceError("ADMIN_DICTIONARY_NOT_FOUND")
        return DictionaryEntry(
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_id=entry_id,
            label=row[0],
            sequence=row[1],
            is_active=bool(row[2]),
            revision=row[3],
            updated_at=row[4],
            updated_by=row[5],
            parent_entry_id=row[6],
            attributes=_normalize_attributes(
                dictionary_code, _load_attributes(row[7])
            ),
        )

    def create_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        idempotency_key: str,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        entry.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        key = _required_text(
            idempotency_key, "ADMIN_IDEMPOTENCY_KEY_REQUIRED", 120
        )
        request_hash = hashlib.sha256(
            json.dumps(
                {
                    "dictionary_code": entry.dictionary_code,
                    "entry_id": entry.entry_id,
                    "label": entry.label,
                    "sequence": entry.sequence,
                    "is_active": entry.is_active,
                    "parent_entry_id": entry.parent_entry_id,
                    "attributes": dict(entry.attributes),
                },
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()
        cached = self.connection.execute(
            """SELECT request_hash, response_json
               FROM project_administration_idempotency
               WHERE tenant_id = %s AND project_id = %s
                 AND idempotency_key = %s""",
            (entry.tenant_id, entry.project_id, key),
        ).fetchone()
        if cached is not None:
            if cached[0] != request_hash:
                raise AdministrationIdempotencyReuse("ADMIN_IDEMPOTENCY_KEY_REUSE")
            payload = json.loads(cached[1])
            return DictionaryEntry(
                tenant_id=entry.tenant_id,
                project_id=entry.project_id,
                dictionary_code=payload["dictionary_code"],
                entry_id=payload["entry_id"],
                label=payload["label"],
                sequence=payload["sequence"],
                is_active=payload["is_active"],
                revision=payload["revision"],
                updated_at=payload["updated_at"],
                updated_by=payload["updated_by"],
                parent_entry_id=payload.get("parent_entry_id"),
                attributes=_normalize_attributes(
                    payload["dictionary_code"],
                    _load_attributes(payload.get("attributes")),
                ),
            )
        _validate_entry_parent(self, entry)
        revision = 1
        result = self.connection.execute(
            """INSERT INTO project_administration_dictionary
                   (tenant_id, project_id, dictionary_code, entry_id, label,
                    sequence, is_active, revision, updated_at, updated_by,
                    parent_entry_id, attributes)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id, dictionary_code, entry_id)
               DO NOTHING""",
            (
                entry.tenant_id,
                entry.project_id,
                entry.dictionary_code,
                entry.entry_id,
                entry.label,
                entry.sequence,
                1 if entry.is_active else 0,
                revision,
                stamp,
                actor,
                entry.parent_entry_id,
                _dump_attributes(entry.attributes),
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationPersistenceError(
                "ADMIN_DICTIONARY_ID_ALREADY_EXISTS"
            )
        stored = DictionaryEntry(
            tenant_id=entry.tenant_id,
            project_id=entry.project_id,
            dictionary_code=entry.dictionary_code,
            entry_id=entry.entry_id,
            label=entry.label,
            sequence=entry.sequence,
            is_active=entry.is_active,
            revision=revision,
            updated_at=stamp,
            updated_by=actor,
            parent_entry_id=entry.parent_entry_id,
            attributes=dict(entry.attributes),
        )
        self.connection.execute(
            """INSERT INTO project_administration_idempotency
                   (tenant_id, project_id, idempotency_key, request_hash,
                    response_json)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (tenant_id, project_id, idempotency_key) DO NOTHING""",
            (
                entry.tenant_id,
                entry.project_id,
                key,
                request_hash,
                json.dumps(stored.as_dict(), sort_keys=True),
            ),
        )
        self._append_audit(
            entry.tenant_id,
            entry.project_id,
            "dictionary",
            f"{entry.dictionary_code}/{entry.entry_id}",
            "created",
            actor,
            stamp,
            revision,
            stored.label,
        )
        return stored

    def update_dictionary_entry(
        self,
        entry: DictionaryEntry,
        *,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> DictionaryEntry:
        entry.validate()
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_dictionary_entry(
            entry.tenant_id,
            entry.project_id,
            entry.dictionary_code,
            entry.entry_id,
        )
        if current.revision != expected_revision:
            raise AdministrationRevisionConflict(
                "ADMIN_DICTIONARY_REVISION_CONFLICT"
            )
        _validate_entry_parent(self, entry)
        revision = current.revision + 1
        result = self.connection.execute(
            """UPDATE project_administration_dictionary
               SET label = %s, sequence = %s, is_active = %s, revision = %s,
                   updated_at = %s, updated_by = %s, parent_entry_id = %s,
                   attributes = %s
               WHERE tenant_id = %s AND project_id = %s
                 AND dictionary_code = %s AND entry_id = %s
                 AND revision = %s""",
            (
                entry.label,
                entry.sequence,
                1 if entry.is_active else 0,
                revision,
                stamp,
                actor,
                entry.parent_entry_id,
                _dump_attributes(entry.attributes),
                entry.tenant_id,
                entry.project_id,
                entry.dictionary_code,
                entry.entry_id,
                expected_revision,
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict(
                "ADMIN_DICTIONARY_REVISION_CONFLICT"
            )
        stored = DictionaryEntry(
            tenant_id=entry.tenant_id,
            project_id=entry.project_id,
            dictionary_code=entry.dictionary_code,
            entry_id=entry.entry_id,
            label=entry.label,
            sequence=entry.sequence,
            is_active=entry.is_active,
            revision=revision,
            updated_at=stamp,
            updated_by=actor,
            parent_entry_id=entry.parent_entry_id,
            attributes=dict(entry.attributes),
        )
        self._append_audit(
            entry.tenant_id,
            entry.project_id,
            "dictionary",
            f"{entry.dictionary_code}/{entry.entry_id}",
            "updated",
            actor,
            stamp,
            revision,
            stored.label,
        )
        return stored

    def delete_dictionary_entry(
        self,
        *,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_id: str,
        expected_revision: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> None:
        actor = _actor(actor_id)
        stamp = _iso(occurred_at)
        if isinstance(expected_revision, bool) or not isinstance(
            expected_revision, int
        ):
            raise AdministrationPersistenceError("INVALID_ADMIN_REVISION")
        current = self.read_dictionary_entry(
            tenant_id, project_id, dictionary_code, entry_id
        )
        if current.revision != expected_revision:
            raise AdministrationRevisionConflict(
                "ADMIN_DICTIONARY_REVISION_CONFLICT"
            )
        result = self.connection.execute(
            """DELETE FROM project_administration_dictionary
               WHERE tenant_id = %s AND project_id = %s
                 AND dictionary_code = %s AND entry_id = %s
                 AND revision = %s""",
            (
                tenant_id,
                project_id,
                dictionary_code,
                entry_id,
                expected_revision,
            ),
        )
        if getattr(result, "rowcount", 1) != 1:
            raise AdministrationRevisionConflict(
                "ADMIN_DICTIONARY_REVISION_CONFLICT"
            )
        self._append_audit(
            tenant_id,
            project_id,
            "dictionary",
            f"{dictionary_code}/{entry_id}",
            "deleted",
            actor,
            stamp,
            current.revision + 1,
            current.label,
        )

    def audit_history(
        self, tenant_id: str, project_id: str
    ) -> tuple[AdministrationAuditEvent, ...]:
        rows = self.connection.execute(
            """SELECT entity_kind, entity_id, action, actor_id, occurred_at,
                      revision, details
               FROM project_administration_audit
               WHERE tenant_id = %s AND project_id = %s
               ORDER BY occurred_at DESC, revision DESC""",
            (tenant_id, project_id),
        ).fetchall()
        return tuple(
            AdministrationAuditEvent(
                tenant_id=tenant_id,
                project_id=project_id,
                entity_kind=row[0],
                entity_id=row[1],
                action=row[2],
                actor_id=row[3],
                occurred_at=row[4],
                revision=row[5],
                details=row[6],
            )
            for row in rows
        )

    def count_entry_references(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]:
        if dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        return _count_entry_references(
            self.connection,
            postgres=True,
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_ids=tuple(entry_ids),
        )

    def detach_entry_assignments(
        self,
        tenant_id: str,
        project_id: str,
        dictionary_code: str,
        entry_ids: tuple[str, ...],
    ) -> dict[str, int]:
        if dictionary_code not in DICTIONARY_CODES:
            raise AdministrationPersistenceError("INVALID_ADMIN_DICTIONARY_CODE")
        return _detach_entry_assignments(
            self.connection,
            postgres=True,
            tenant_id=tenant_id,
            project_id=project_id,
            dictionary_code=dictionary_code,
            entry_ids=tuple(entry_ids),
        )

    def _append_audit(
        self,
        tenant_id: str,
        project_id: str,
        entity_kind: str,
        entity_id: str,
        action: str,
        actor_id: str,
        occurred_at: str,
        revision: int,
        details: str,
    ) -> None:
        self.connection.execute(
            """INSERT INTO project_administration_audit
                   (tenant_id, project_id, entity_kind, entity_id, action,
                    actor_id, occurred_at, revision, details)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (
                tenant_id,
                project_id,
                entity_kind,
                entity_id,
                action,
                actor_id,
                occurred_at,
                revision,
                details,
            ),
        )
