from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from typing import Protocol

from .backend_p0.models import BackendScope, MAX_SAFE_REVISION


class P6CodePersistenceError(ValueError):
    """Raised when a P6 code definition/value is invalid or conflicts."""


# Help G57535-02 pp. 145-148 puts "Create global activity codes" and "Create global
# activity code values" under Enterprise > Activity Codes with a Global scope selector, and
# the platform already files tenant-wide records on project-shaped routes - the reasoning is
# written out at privilege_gates.py:426-427 for the resources family. So a global code is an
# ordinary p6_code_definition row whose key simply names the tenant catalogue instead of a
# project: the table's PRIMARY KEY (tenant_id, project_id, code_id) is unchanged, no second
# table is added, and no migration runs. The fixed revision is what makes the row readable at
# all, because get() raises REVISION_CONFLICT on a mismatch and list() filters on the same
# column, and a tenant-wide catalogue cannot move with one project's revision history.
GLOBAL_CATALOGUE_PROJECT_ID = "__global_catalogue__"
GLOBAL_CATALOGUE_REVISION = 0
# D-731: the reason this unit exists. Before it, POST /p6/codes passed the body's scope_kind
# straight onto the record while the BackendScope stayed the opened project's, so a code
# labelled Global in project A was absent from project B - a label, not a tenancy. A GLOBAL
# row is now filed at the sentinel below, and no other row may be.
GLOBAL_SCOPE_KIND = "GLOBAL"


def global_catalogue_scope(tenant_id: str) -> BackendScope:
    """The scope a tenant-wide code definition is filed at, and the only way to name it.

    The sentinel lives here so no route, test or client has to repeat it; a second spelling
    of the same project id is how a shared catalogue turns into two catalogues.
    """

    return BackendScope(tenant_id, GLOBAL_CATALOGUE_PROJECT_ID, GLOBAL_CATALOGUE_REVISION)


def is_global_catalogue_scope(scope: BackendScope) -> bool:
    """Whether this scope *is* the tenant catalogue's, not merely a project's."""

    return scope.project_id == GLOBAL_CATALOGUE_PROJECT_ID


def _require_consistent_tenancy(definition: P6CodeDefinition) -> None:
    """Keep the sentinel key and the record's own label in step.

    A row filed at the catalogue key that does not say Global would be served to every
    project as though it were shared, and a Global row filed at a project key is exactly the
    before-state this unit exists to end - a label no other project can see. The fixed
    revision is checked in the same place because it is what the cross-project read depends
    on. Both engines call this before they write, so the rule is not caller discipline.
    """

    shared = is_global_catalogue_scope(definition.scope)
    labelled = definition.scope_kind == GLOBAL_SCOPE_KIND
    if shared != labelled:
        raise P6CodePersistenceError("GLOBAL_CATALOGUE_SCOPE_MISMATCH")
    if shared and definition.scope.project_revision != GLOBAL_CATALOGUE_REVISION:
        raise P6CodePersistenceError("GLOBAL_CATALOGUE_REVISION_IMMUTABLE")


# The two colours Help names as values of its own rule rather than of the drawing. They are
# declared here because P6CodeValue's field default is one of them.
CODE_VALUE_COLOUR_DEFAULT = "#0000FF"
CODE_VALUE_COLOUR_REMOVED = "#FFFFFF"
_VALUE_COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")


@dataclass(frozen=True)
class P6CodeValue:
    value_id: str
    value: str
    description: str | None = None
    # D-746. Help G57535-02 prints a Color column for code values and gives it three rules, each
    # cited in the book that carries it: "The color for each new activity code value defaults to
    # blue" (engineering-v26 pages.txt:8092), "To remove color from an activity code value, launch
    # the Color dialog box and assign the color white" (engineering-v26 pages.txt:8158-8159), and
    # "Colors assigned to activity code values are used only in Visualizer drawings"
    # (engineering-v26 pages.txt:8070). Before this unit the record was id, value and description
    # only, so parity rows 130 and 133 could only read GAP - nothing to paint, no verb to change
    # it. The colour rides inside values_json, which is why no table and no migration moves.
    #
    # The default sits on the field rather than in a write path because that is the one place both
    # engines and both read directions agree on it: a value stored before this field existed has no
    # fourth item in its entry, and reading it back has to answer the colour the window shows for
    # it. Absence is therefore not a state a record holds, and white stays "#FFFFFF" rather than
    # being folded into it, because a p. 147 removal is a decision an operator made that has to
    # survive a reload.
    colour: str = CODE_VALUE_COLOUR_DEFAULT

    def __post_init__(self) -> None:
        object.__setattr__(self, "colour", normalise_value_colour(self.colour))

    def validate(self) -> None:
        for value, name in ((self.value_id, "VALUE_ID"), (self.value, "VALUE")):
            if not isinstance(value, str) or not value.strip():
                raise P6CodePersistenceError(f"INVALID_{name}")
        if self.description is not None and (not isinstance(self.description, str) or not self.description.strip()):
            raise P6CodePersistenceError("INVALID_DESCRIPTION")
        if not _VALUE_COLOUR.fullmatch(self.colour):
            raise P6CodePersistenceError("INVALID_COLOUR")


def normalise_value_colour(colour: str | None) -> str:
    """One spelling in, the stored colour out - or a refusal that says so.

    A named colour is not accepted: Help describes a Color dialog box that returns a colour, and a
    stored value that answers "blue" today answers "#0000FF" tomorrow depending on who typed it. An
    absent or blank colour is Help's default rather than an error, because that is what the p. 146
    note says a new value carries; white is a colour the operator chose and stays white. Anything
    that is not a six-digit hex triplet is refused rather than rounded.
    """

    if colour is None:
        return CODE_VALUE_COLOUR_DEFAULT
    if not isinstance(colour, str):
        raise P6CodePersistenceError("INVALID_COLOUR")
    text = colour.strip()
    if not text:
        return CODE_VALUE_COLOUR_DEFAULT
    if not _VALUE_COLOUR.fullmatch(text):
        raise P6CodePersistenceError("INVALID_COLOUR")
    return text.upper()


@dataclass(frozen=True)
class P6CodeDefinition:
    scope: BackendScope
    code_id: str
    name: str
    subject_area: str
    scope_kind: str
    scope_key: str
    values: tuple[P6CodeValue, ...] = ()

    def validate(self) -> None:
        self.scope.validate()
        if not 0 <= self.scope.project_revision <= MAX_SAFE_REVISION:
            raise P6CodePersistenceError("INVALID_PROJECT_REVISION")
        for value, name in (
            (self.code_id, "CODE_ID"), (self.name, "NAME"), (self.subject_area, "SUBJECT_AREA"),
            (self.scope_kind, "SCOPE_KIND"), (self.scope_key, "SCOPE_KEY"),
        ):
            if not isinstance(value, str) or not value.strip():
                raise P6CodePersistenceError(f"INVALID_{name}")
        if self.scope_kind not in {"GLOBAL", "PROJECT", "EPS"}:
            raise P6CodePersistenceError("INVALID_SCOPE_KIND")
        ids: set[str] = set()
        values: set[str] = set()
        for item in self.values:
            item.validate()
            if item.value_id in ids or item.value in values:
                raise P6CodePersistenceError("DUPLICATE_CODE_VALUE")
            ids.add(item.value_id)
            values.add(item.value)


class P6CodeRepository(Protocol):
    def upsert(self, definition: P6CodeDefinition) -> P6CodeDefinition: ...
    def update(self, definition: P6CodeDefinition) -> P6CodeDefinition: ...
    def get(self, scope: BackendScope, code_id: str) -> P6CodeDefinition | None: ...
    def list(self, scope: BackendScope, subject_area: str | None = None) -> tuple[P6CodeDefinition, ...]: ...
    def get_global(self, tenant_id: str, code_id: str) -> P6CodeDefinition | None: ...
    def list_global(self, tenant_id: str, subject_area: str | None = None) -> tuple[P6CodeDefinition, ...]: ...


def _payload(definition: P6CodeDefinition) -> tuple[object, ...]:
    return tuple((v.value_id, v.value, v.description, v.colour) for v in definition.values)


def _values_from_json(values_json: object) -> tuple["P6CodeValue", ...]:
    """Read a stored values_json, whether or not it predates the colour field.

    A three-item entry is a value written before D-746. It reads back with Help's default rather
    than with an invented absence, because the default is what the window paints for it, and a
    read has to agree with the re-save that follows it.
    """

    import json
    return tuple(
        P6CodeValue(str(v[0]), str(v[1]), None if v[2] is None else str(v[2]),
                    CODE_VALUE_COLOUR_DEFAULT if len(v) < 4 or v[3] is None else str(v[3]))
        for v in json.loads(values_json)
    )


def _same_record(stored: tuple[object, ...], definition: P6CodeDefinition) -> bool:
    """Whether re-saving this definition would change the record, as opposed to its bytes.

    The comparison used to be against the serialised payload, and that was fine while one
    spelling of a record existed. Colour added a second: a row written before this unit holds
    three-item values and the identical value read back through P6CodeValue now writes four,
    so a byte test answers IMMUTABLE_CODE_DEFINITION to an untouched re-save of a legacy row.
    The fields as the record has them are what a re-save may not disagree about - colour included,
    which is why _values_from_json gives a legacy entry the same default the field declares.
    """

    name, subject_area, scope_kind, scope_key, values_json = stored
    return (
        (name, subject_area, scope_kind, scope_key)
        == (definition.name, definition.subject_area, definition.scope_kind, definition.scope_key)
        and _values_from_json(values_json) == definition.values
    )


class SQLiteP6CodeRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.execute("PRAGMA busy_timeout = 5000")
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS p6_code_definition (
          tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision INTEGER NOT NULL,
          code_id TEXT NOT NULL, name TEXT NOT NULL, subject_area TEXT NOT NULL,
          scope_kind TEXT NOT NULL, scope_key TEXT NOT NULL, values_json TEXT NOT NULL,
          PRIMARY KEY (tenant_id, project_id, code_id)
        );
        CREATE INDEX IF NOT EXISTS idx_p6_code_scope
          ON p6_code_definition(tenant_id, project_id, subject_area, scope_kind, code_id);
        """)
        self.connection.commit()

    def upsert(self, definition: P6CodeDefinition) -> P6CodeDefinition:
        import json
        definition.validate()
        _require_consistent_tenancy(definition)
        payload = json.dumps(_payload(definition), sort_keys=True, separators=(",", ":"))
        row = self.connection.execute(
            "SELECT project_revision,name,subject_area,scope_kind,scope_key,values_json "
            "FROM p6_code_definition WHERE tenant_id=? AND project_id=? AND code_id=?",
            (definition.scope.tenant_id, definition.scope.project_id, definition.code_id),
        ).fetchone()
        if row is not None:
            if int(row[0]) != definition.scope.project_revision:
                raise P6CodePersistenceError("REVISION_CONFLICT")
            if not _same_record(tuple(row[1:]), definition):
                raise P6CodePersistenceError("IMMUTABLE_CODE_DEFINITION")
            return definition
        self.connection.execute(
            "INSERT INTO p6_code_definition VALUES (?,?,?,?,?,?,?,?,?)",
            (definition.scope.tenant_id, definition.scope.project_id, definition.scope.project_revision,
             definition.code_id, definition.name, definition.subject_area, definition.scope_kind,
             definition.scope_key, payload),
        )
        return definition

    def update(self, definition: P6CodeDefinition) -> P6CodeDefinition:
        """Write an edited definition over the stored row, under the rules in _update_guard."""

        definition.validate()
        _require_consistent_tenancy(definition)
        row = self.connection.execute(
            "SELECT project_revision,name,subject_area,scope_kind,scope_key,values_json "
            "FROM p6_code_definition WHERE tenant_id=? AND project_id=? AND code_id=?",
            (definition.scope.tenant_id, definition.scope.project_id, definition.code_id),
        ).fetchone()
        if row is None:
            raise P6CodePersistenceError("CODE_DEFINITION_NOT_FOUND")
        payload = _update_guard(tuple(row), definition)
        self.connection.execute(
            "UPDATE p6_code_definition SET name=?, values_json=? "
            "WHERE tenant_id=? AND project_id=? AND code_id=?",
            (definition.name, payload,
             definition.scope.tenant_id, definition.scope.project_id, definition.code_id),
        )
        return definition

    def get(self, scope: BackendScope, code_id: str) -> P6CodeDefinition | None:
        scope.validate()
        if not isinstance(code_id, str) or not code_id.strip():
            raise P6CodePersistenceError("INVALID_CODE_ID")
        row = self.connection.execute(
            "SELECT project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json "
            "FROM p6_code_definition WHERE tenant_id=? AND project_id=? AND code_id=?",
            (scope.tenant_id, scope.project_id, code_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6CodePersistenceError("REVISION_CONFLICT")
        return _from_row(scope, row)

    def list(self, scope: BackendScope, subject_area: str | None = None) -> tuple[P6CodeDefinition, ...]:
        scope.validate()
        query = ("SELECT project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json "
                 "FROM p6_code_definition WHERE tenant_id=? AND project_id=? AND project_revision=?")
        params: tuple[object, ...] = (scope.tenant_id, scope.project_id, scope.project_revision)
        if subject_area is not None:
            if not isinstance(subject_area, str) or not subject_area.strip():
                raise P6CodePersistenceError("INVALID_SUBJECT_AREA")
            query += " AND subject_area=?"; params += (subject_area,)
        rows = self.connection.execute(query + " ORDER BY code_id", params).fetchall()
        return tuple(_from_row(scope, row) for row in rows)

    def get_global(self, tenant_id: str, code_id: str) -> P6CodeDefinition | None:
        """One tenant-catalogue definition, read without the caller's revision.

        get() above cannot serve this: it compares the stored revision to the caller's and
        raises REVISION_CONFLICT, which is the right rule for a project's own row and the
        wrong one for a record every project reads. The key is the sentinel, so the row is
        found whichever project asked for it.
        """

        scope = global_catalogue_scope(tenant_id)
        if not isinstance(code_id, str) or not code_id.strip():
            raise P6CodePersistenceError("INVALID_CODE_ID")
        row = self.connection.execute(
            "SELECT project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json "
            "FROM p6_code_definition WHERE tenant_id=? AND project_id=? AND code_id=?",
            (scope.tenant_id, scope.project_id, code_id),
        ).fetchone()
        return None if row is None else _from_row(scope, row)

    def list_global(self, tenant_id: str, subject_area: str | None = None) -> tuple[P6CodeDefinition, ...]:
        """Every tenant-catalogue definition, ordered by code_id like list() above.

        list() filters on project_revision, which a shared row deliberately does not carry;
        this reads the same table on the sentinel key and no revision at all.
        """

        scope = global_catalogue_scope(tenant_id)
        query = ("SELECT project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json "
                 "FROM p6_code_definition WHERE tenant_id=? AND project_id=?")
        params: tuple[object, ...] = (scope.tenant_id, scope.project_id)
        if subject_area is not None:
            if not isinstance(subject_area, str) or not subject_area.strip():
                raise P6CodePersistenceError("INVALID_SUBJECT_AREA")
            query += " AND subject_area=?"; params += (subject_area,)
        rows = self.connection.execute(query + " ORDER BY code_id", params).fetchall()
        return tuple(_from_row(scope, row) for row in rows)


def _from_row(scope: BackendScope, row: tuple[object, ...]) -> P6CodeDefinition:
    import json
    try:
        result = P6CodeDefinition(scope, str(row[1]), str(row[2]), str(row[3]), str(row[4]), str(row[5]),
                                  _values_from_json(row[6]))
        result.validate()
        return result
    except (TypeError, ValueError, KeyError, json.JSONDecodeError) as exc:
        raise P6CodePersistenceError("INVALID_STORED_CODE_DEFINITION") from exc


@dataclass(frozen=True)
class P6CodeApplicationService:
    repository: P6CodeRepository
    transaction_manager: object

    def save(self, definition: P6CodeDefinition) -> P6CodeDefinition:
        definition.validate()
        with self.transaction_manager.transaction():
            return self.repository.upsert(definition)

    def edit(self, definition: P6CodeDefinition) -> P6CodeDefinition:
        """Replace a stored definition with the edited one, inside the same transaction wrapper.

        Named edit rather than update so a caller cannot reach for it by reflex where it meant
        save(): the two answer differently to a row that has changed, and only one of them is
        what Help's Modify window does.
        """

        definition.validate()
        with self.transaction_manager.transaction():
            return self.repository.update(definition)

    def read(self, scope: BackendScope, code_id: str) -> P6CodeDefinition | None:
        with self.transaction_manager.transaction():
            return self.repository.get(scope, code_id)

    def list(self, scope: BackendScope, subject_area: str | None = None) -> tuple[P6CodeDefinition, ...]:
        with self.transaction_manager.transaction():
            return self.repository.list(scope, subject_area)

    def read_global(self, tenant_id: str, code_id: str) -> P6CodeDefinition | None:
        """One catalogue definition, inside the same transaction wrapper as the project read.

        save() needs no global sibling: a Global row is an ordinary upsert whose scope is
        global_catalogue_scope(tenant_id), which is what keeps the immutability guard on the
        shared record rather than quietly dropping it.
        """

        with self.transaction_manager.transaction():
            return self.repository.get_global(tenant_id, code_id)

    def list_global(self, tenant_id: str, subject_area: str | None = None) -> tuple[P6CodeDefinition, ...]:
        with self.transaction_manager.transaction():
            return self.repository.list_global(tenant_id, subject_area=subject_area)


def _update_guard(stored: tuple[object, ...], definition: P6CodeDefinition) -> str:
    """The three refusals an edit answers to, written once for both engines.

    The engines already differ in their placeholders and in how they insert; they must not also
    differ in what an edit is allowed to do. Duplicating this rule per class is how the file
    arrived at a `list()` that answered None on one engine and a tuple on the other (D-746).

    upsert() answers IMMUTABLE_CODE_DEFINITION to any difference, which is the right answer to
    the same create arriving twice and is the reason parity rows 131/132 could only read GAP.
    Help's Modify really does rewrite a stored code - "If you change an activity code, your
    changes apply to all activity assignments" (G57535-02 p. 147) - so this is the other half of
    the record's life. Subject area, scope kind and scope key are refused by name instead of
    overwritten: they decide which window lists the row and whose catalogue it belongs to, and no
    procedure in this chapter moves a stored code between them. code_id cannot move at all - it
    is half of the primary key each UPDATE binds on. The revision is compared, never written, so
    a project row still belongs to the revision it was read at and the catalogue row keeps 0.
    """

    revision, _name, subject_area, scope_kind, scope_key, _values_json = stored
    if int(revision) != definition.scope.project_revision:
        raise P6CodePersistenceError("REVISION_CONFLICT")
    if (subject_area, scope_kind, scope_key) != (definition.subject_area, definition.scope_kind, definition.scope_key):
        raise P6CodePersistenceError("IMMUTABLE_CODE_IDENTITY")
    import json
    return json.dumps(_payload(definition), sort_keys=True, separators=(",", ":"))


class PostgresP6CodeRepository:
    def __init__(self, connection: object) -> None:
        self.connection = connection

    def initialize(self) -> None:
        self.connection.execute(
            "CREATE TABLE IF NOT EXISTS p6_code_definition ("
            "tenant_id TEXT NOT NULL, project_id TEXT NOT NULL, project_revision BIGINT NOT NULL, "
            "code_id TEXT NOT NULL, name TEXT NOT NULL, subject_area TEXT NOT NULL, scope_kind TEXT NOT NULL, "
            "scope_key TEXT NOT NULL, values_json TEXT NOT NULL, PRIMARY KEY (tenant_id, project_id, code_id))"
        )
        self.connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_p6_code_scope "
            "ON p6_code_definition(tenant_id, project_id, subject_area, scope_kind, code_id)"
        )

    def upsert(self, definition: P6CodeDefinition) -> P6CodeDefinition:
        import json
        definition.validate()
        _require_consistent_tenancy(definition)
        payload = json.dumps(_payload(definition), sort_keys=True, separators=(",", ":"))
        self.connection.execute(
            "INSERT INTO p6_code_definition "
            "(tenant_id,project_id,project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (tenant_id,project_id,code_id) DO NOTHING",
            (definition.scope.tenant_id,definition.scope.project_id,definition.scope.project_revision,
             definition.code_id,definition.name,definition.subject_area,definition.scope_kind,
             definition.scope_key,payload),
        )
        row = self.connection.execute(
            "SELECT project_revision,name,subject_area,scope_kind,scope_key,values_json "
            "FROM p6_code_definition WHERE tenant_id=%s AND project_id=%s AND code_id=%s",
            (definition.scope.tenant_id, definition.scope.project_id, definition.code_id),
        ).fetchone()
        if row is None:
            raise P6CodePersistenceError("CODE_DEFINITION_INSERT_FAILED")
        if int(row[0]) != definition.scope.project_revision:
            raise P6CodePersistenceError("REVISION_CONFLICT")
        if not _same_record(tuple(row[1:]), definition):
            raise P6CodePersistenceError("IMMUTABLE_CODE_DEFINITION")
        return definition

    def update(self, definition: P6CodeDefinition) -> P6CodeDefinition:
        """The same edit the SQLite class answers, with this engine's placeholders."""

        definition.validate()
        _require_consistent_tenancy(definition)
        row = self.connection.execute(
            "SELECT project_revision,name,subject_area,scope_kind,scope_key,values_json "
            "FROM p6_code_definition WHERE tenant_id=%s AND project_id=%s AND code_id=%s",
            (definition.scope.tenant_id, definition.scope.project_id, definition.code_id),
        ).fetchone()
        if row is None:
            raise P6CodePersistenceError("CODE_DEFINITION_NOT_FOUND")
        payload = _update_guard(tuple(row), definition)
        self.connection.execute(
            "UPDATE p6_code_definition SET name=%s, values_json=%s "
            "WHERE tenant_id=%s AND project_id=%s AND code_id=%s",
            (definition.name, payload,
             definition.scope.tenant_id, definition.scope.project_id, definition.code_id),
        )
        return definition

    def get(self, scope: BackendScope, code_id: str) -> P6CodeDefinition | None:
        scope.validate()
        row = self.connection.execute(
            "SELECT project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json "
            "FROM p6_code_definition WHERE tenant_id=%s AND project_id=%s AND code_id=%s",
            (scope.tenant_id,scope.project_id,code_id),
        ).fetchone()
        if row is None:
            return None
        if int(row[0]) != scope.project_revision:
            raise P6CodePersistenceError("REVISION_CONFLICT")
        return _from_row(scope, row)

    def list(self, scope: BackendScope, subject_area: str | None = None) -> tuple[P6CodeDefinition, ...]:
        # D-746: this body ended at the `if` for three months, so the method returned None on
        # Postgres while the SQLite class above returned a tuple. Nothing caught it because no
        # leg called this method on this engine - the sibling Postgres assignment repository
        # does (tests/test_p6_code_assignment_postgres.py:72,84), and the shape difference was
        # only visible next to it. It is not a read-only hole: P6CodeAPI unpacks both lists in
        # _activity_code_count, so every activity-code create and every merged read raised
        # TypeError on the engine the deployment actually runs (production_runtime.py).
        scope.validate()
        query = ("SELECT project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json "
                 "FROM p6_code_definition WHERE tenant_id=%s AND project_id=%s AND project_revision=%s")
        params: tuple[object, ...] = (scope.tenant_id,scope.project_id,scope.project_revision)
        if subject_area is not None:
            # The same refusal the SQLite list() makes: an engine that accepted a blank
            # subject area would answer a filter the caller never asked for.
            if not isinstance(subject_area, str) or not subject_area.strip():
                raise P6CodePersistenceError("INVALID_SUBJECT_AREA")
            query += " AND subject_area=%s"; params += (subject_area,)
        rows = self.connection.execute(query + " ORDER BY code_id", params).fetchall()
        return tuple(_from_row(scope, row) for row in rows)

    def get_global(self, tenant_id: str, code_id: str) -> P6CodeDefinition | None:
        """The Postgres mirror of the SQLite catalogue read, same sentinel and no revision
        comparison, so the shared row answers the same way on both engines."""

        scope = global_catalogue_scope(tenant_id)
        if not isinstance(code_id, str) or not code_id.strip():
            raise P6CodePersistenceError("INVALID_CODE_ID")
        row = self.connection.execute(
            "SELECT project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json "
            "FROM p6_code_definition WHERE tenant_id=%s AND project_id=%s AND code_id=%s",
            (scope.tenant_id, scope.project_id, code_id),
        ).fetchone()
        return None if row is None else _from_row(scope, row)

    def list_global(self, tenant_id: str, subject_area: str | None = None) -> tuple[P6CodeDefinition, ...]:
        """Every tenant-catalogue definition on Postgres, ordered by code_id."""

        scope = global_catalogue_scope(tenant_id)
        query = ("SELECT project_revision,code_id,name,subject_area,scope_kind,scope_key,values_json "
                 "FROM p6_code_definition WHERE tenant_id=%s AND project_id=%s")
        params: tuple[object, ...] = (scope.tenant_id, scope.project_id)
        if subject_area is not None:
            if not isinstance(subject_area, str) or not subject_area.strip():
                raise P6CodePersistenceError("INVALID_SUBJECT_AREA")
            query += " AND subject_area=%s"; params += (subject_area,)
        rows = self.connection.execute(query + " ORDER BY code_id", params).fetchall()
        return tuple(_from_row(scope, row) for row in rows)


__all__ = ["P6CodeValue","P6CodeDefinition","P6CodePersistenceError","P6CodeRepository",
           "SQLiteP6CodeRepository","PostgresP6CodeRepository","P6CodeApplicationService",
           "GLOBAL_CATALOGUE_PROJECT_ID","GLOBAL_CATALOGUE_REVISION","GLOBAL_SCOPE_KIND",
           "CODE_VALUE_COLOUR_DEFAULT","CODE_VALUE_COLOUR_REMOVED",
           "global_catalogue_scope","is_global_catalogue_scope",
           "normalise_value_colour"]
