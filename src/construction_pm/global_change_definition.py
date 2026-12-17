"""Global Change **specifications**: the named, ordered statement list the dialog saves.

UTIL-001's preview/apply half is already on the wire (``p6-global-change-api.v1``:
``src/construction_pm/global_change_api.py`` plus
``src/construction_pm/http/global_change_routes.py``). What the Help family also
names -- and what CUBI had no place to put -- is the *specification*: the dialog
saves the change program under a name, opens it again later, edits one of its
statements, moves a statement up or down, and deletes it. That lifecycle needs a
store, and this module is its document and its validation.

Help basis (G57535-02 Ch.11 "Tools" >> "Global Change", and the Ch.14 dialog
reference, all ``docs/reference/help/engineering-v26/pages.txt``; ``chunk`` is the
``pages.txt`` page index, ``printed`` is the chapter-relative footer the guide
itself shows):

* chunk 437 (printed 14/31) "Global change" -- the tool "enables you to make
  changes to all activities, resource assignments, or project expenses, or a
  selected group of these items, at one time".
* chunk 438 (printed 15/31) "Global change conditions" -- "If statements control
  which project data changes. Then statements and Else statements specify the
  changes."
* chunk 439 (printed 16/31) "Change data globally" -- "Choose Tools, Global
  Change", "Click New", "Select a Subject Area", and "Type a name to identify the
  global change specification". This is why the stored object is a *specification*
  with a *subject* and an ordered statement list.
* chunk 440-441 (printed 17-18/31) "Add an If statement", "Add Then and Else
  statements", "Edit a statement" -- "Double-click the parameter, criteria,
  parameter/value, or operator you want to change".
* chunk 442 (printed 19/31) "Rearrange Global change statements" -- "Global change
  statements run in the order they are presented in the Global Change dialog
  box", so position is semantics, not cosmetics.
* chunk 443 (printed 20/31) "Delete a specification"; chunk 602 + 621-622
  (Ch.14 "Global Change dialog box", "Modify Global Change dialog box") -- the
  dialog's own Change / Add / Delete / Cut / Copy / Paste / arrow-key entries, and
  "Available To: All Users / Current User / Another User" with "New global changes
  are automatically assigned to Current User".
* chunk 621-622 also records "Multiple instances of global change specifications
  are not stored" -- saving a specification again replaces it; this store keeps no
  version rows (``revision`` is an optimistic-lock token, not a history).

Authorization is not decided here. ``privilege_gates.py`` owns the two boxes:
``project.run_global_change`` (chunk 491, under "Project Privilege Definitions":
"enables users to run Global Change to update activity detail information") and
``global.edit_global_change_definitions`` (chunk 482, under "Global Privilege
Definitions": "create, modify, and remove Global Change specifications available
to all users in P6 Professional"). The distinction the pages draw -- your own
specification versus one made *available to all users* -- is a data rule this
module represents (:data:`AVAILABLE_TO`) but does not enforce.

What this module is: the document, its validation, and its stored form. It
computes nothing. It never evaluates a condition against an activity, never writes
an activity row, and holds no preview or run state -- those stay in the v1 engine,
byte-identical.

Boundary with the v1 engine, kept deliberately:

* Every statement is validated by handing it back to ``validate_plan`` as the
  v1 plan body it is (``filter`` + ``action``), so a stored statement is accepted
  by exactly the same whitelist, operator table, type coercion and expression
  rejection as a statement posted straight to ``/preview``. There is no second
  validator to drift out of sync, and nothing this store accepted can later be
  refused by the engine for being malformed.
* ``subject``, ``expected_revision`` and ``preview_limit`` are *not* stored per
  statement beyond the subject the document names: revision and limit belong to
  the request that runs the change, not to the saved document. The synthesised
  values used for validation are discarded, so a specification never carries a
  revision that would be stale the moment it is opened.

Four things the Help names that this document deliberately cannot hold. Each is
stated here instead of being papered over with a field that does nothing:

* **Else assignments.** chunk 438 makes "Then statements and Else statements" the
  two change-holding sections, but ``p6-global-change-api.v1`` has one ``action``
  per statement and no else branch, and this line does not rewrite the engine's
  evaluator. A specification here is a list of If/Then statements, and the window
  says so.
* **A statement with no If.** chunk 438: "If statements are optional", and "A Then
  statement with no If statement is applied to all activities in the current
  filter". The v1 contract refuses an unfiltered plan on purpose
  (``GLOBAL_CHANGE_FILTER_REQUIRED``, "An unfiltered bulk change is exactly what
  the contract refuses"). So a specification here requires at least one condition
  per statement, and CUBI's safety rule wins over the reference product's default.
* **Operators and functions outside the frozen whitelist.** "Search for blank
  fields" (chunk 442: type ``" "`` -- two quotation marks separated by a space --
  in the Value field), "Combine text fields" (chunk 443: "linking two text fields
  using the ampersand (&) operator. This is called concatenation"), and the
  functions of chunk 444 -- ``SubString``, ``RightString``, ``LeftString``,
  ``DayOfWeek`` (chunk 445: "The DayOfWeek function returns the day of the week
  ... to the specified date field") -- have no operator in the v1 tables. A
  statement naming them is refused with the engine's own
  ``GLOBAL_CHANGE_OPERATOR_UNSUPPORTED`` rather than stored as a promise nothing
  can keep. A literal blank *is* expressible today, as ``equals ""``.
* **Subject areas other than activities.** chunk 439/602 list exactly three
  ("Activities", "Activity Resource Assignments", "Project Expenses"); the v1
  engine supports one (``SUPPORTED_SUBJECTS``). The other two are refused, not
  greyed out in the data.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping, Sequence

from .global_change_api import (
    CONTRACT_VERSION,
    SUPPORTED_SUBJECTS,
    GlobalChangeError,
    ValidatedPlan,
    validate_plan,
)
from .global_change_persistence import canonical_json

DEFINITIONS_CONTRACT_VERSION = "p6-global-change-definitions.v1"

DEFINITION_ID_PREFIX = "gcd-"
DEFINITION_ID_BYTES = 8

MAX_STATEMENTS = 20
MAX_NAME_CHARS = 64

# chunk 602/621: the dialog's "Available To" box. The three values are the
# reference product's own, and a new specification defaults to Current User
# ("New global changes are automatically assigned to Current User").
AVAILABLE_TO = ("current-user", "all-users", "another-user")
DEFAULT_AVAILABILITY = "current-user"

# ``list`` shares the paging vocabulary of the run register: a caller asking for
# more is capped, never answered with an error.
DEFAULT_LIST_LIMIT = 50
MAX_LIST_LIMIT = 200

# The only parts of a plan body a specification stores. Anything else in the
# document is rejected as unknown input rather than ignored, the same way
# ``validate_plan`` refuses an unexpected ``action.kind``.
STATEMENT_BLOCKS = ("filter", "action")

SUBJECT_DEFAULT = "activities"


def _require_mapping(value: object, code: str, detail: str = "") -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise GlobalChangeError(code, 400, detail)
    return value


def _digest(statement: Mapping[str, Any]) -> str:
    """Identity of one statement, independent of the run that later executes it.

    The v1 ``plan_sha256`` binds ``expected_revision`` and ``preview_limit`` too,
    so it changes every time a user re-previews after an edit. A specification
    needs the opposite: a digest that says *this statement, these conditions,
    these assignments*, so the window can tie a preview's rows back to the
    statement that produced them and a stored document survives the project
    revision moving.
    """

    return hashlib.sha256(canonical_json(statement).encode("utf-8")).hexdigest()


def normalise_name(name: str) -> str:
    """Collapse runs of whitespace, the way the dialog's name field is read back."""

    return " ".join(name.split())


@dataclass(frozen=True)
class DefinitionStatement:
    """One saved If/Then statement, already normalised by the v1 validator."""

    position: int
    subject: str
    match: str
    conditions: tuple[dict[str, Any], ...]
    assignments: tuple[dict[str, Any], ...]
    sha256: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "position": self.position,
            "subject": self.subject,
            "digest": self.sha256,
            "filter": {"match": self.match, "conditions": [dict(item) for item in self.conditions]},
            "action": {"kind": "assign", "assignments": [dict(item) for item in self.assignments]},
        }

    def plan_body(self, *, expected_revision: int, preview_limit: int) -> dict[str, Any]:
        """The v1 request body for this statement, as ``/preview`` expects it.

        Rebuilt from the normalised halves, so what runs is byte-for-byte what was
        validated at save time -- the stored document cannot smuggle an edit past
        the engine.
        """

        return {
            "contract_version": CONTRACT_VERSION,
            "subject": self.subject,
            "filter": {
                "match": self.match,
                "conditions": [dict(item) for item in self.conditions],
            },
            "action": {
                "kind": "assign",
                "assignments": [dict(item) for item in self.assignments],
            },
            "expected_revision": expected_revision,
            "preview_limit": preview_limit,
        }


def _plan_of(block: Mapping[str, Any], *, subject: str, where: str) -> ValidatedPlan:
    """Validate one stored block through the engine's own validator.

    ``expected_revision`` and ``preview_limit`` are the smallest legal values and
    are dropped with the rest of the synthesised envelope: they describe a run,
    not a document. Nothing here widens a whitelist -- an unknown field, an
    operator the kind does not carry, or an expression marker raises the engine's
    own ``GlobalChangeError`` with the engine's own code.
    """

    body = {
        "contract_version": CONTRACT_VERSION,
        "subject": subject,
        "filter": block.get("filter"),
        "action": block.get("action"),
        "expected_revision": 1,
        "preview_limit": 1,
    }
    try:
        return validate_plan(body)
    except GlobalChangeError as exc:
        # Keep the code, add the position: a specification with three statements
        # must say *which* one the client has to fix.
        detail = f"{where}.{exc.detail}" if exc.detail else where
        raise GlobalChangeError(exc.code, exc.status, detail) from exc


def statement_from_mapping(raw: object, *, subject: str, position: int) -> DefinitionStatement:
    block = _require_mapping(raw, "GLOBAL_CHANGE_DEFINITION_STATEMENT_INVALID", f"statements[{position}]")
    unknown = sorted(key for key in block if key not in {*STATEMENT_BLOCKS, "position", "digest", "subject"})
    if unknown:
        raise GlobalChangeError(
            "GLOBAL_CHANGE_DEFINITION_STATEMENT_UNKNOWN_FIELD", 400, f"statements[{position}].{unknown[0]}"
        )
    plan = _plan_of(block, subject=subject, where=f"statements[{position}]")
    payload = plan.as_payload()
    statement = {
        "filter": {
            "match": payload["filter"]["match"],
            "conditions": list(payload["filter"]["conditions"]),
        },
        "action": {
            "kind": "assign",
            "assignments": list(payload["action"]["assignments"]),
        },
    }
    return DefinitionStatement(
        position=position,
        subject=plan.subject,
        match=str(statement["filter"]["match"]),
        conditions=tuple(statement["filter"]["conditions"]),
        assignments=tuple(statement["action"]["assignments"]),
        sha256=_digest(statement),
    )


def statements_from_payload(payload: object, *, subject: str) -> tuple[DefinitionStatement, ...]:
    """Re-validate stored rows into ordered statements.

    Position comes from the array order, never from a stored ``position`` field:
    chunk 442 makes run order the order the dialog presents, and the reorder
    command rewrites the list. A row whose recorded digest no longer matches its
    own bytes is a corrupted document, not a stale one, so it is refused rather
    than run.
    """

    if not isinstance(payload, Sequence) or isinstance(payload, (str, bytes)):
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_STATEMENTS_REQUIRED", 400)
    if not payload:
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_STATEMENTS_REQUIRED", 400)
    if len(payload) > MAX_STATEMENTS:
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_TOO_MANY_STATEMENTS", 400, str(MAX_STATEMENTS))
    statements: list[DefinitionStatement] = []
    for index, raw in enumerate(payload):
        statement = statement_from_mapping(raw, subject=subject, position=index)
        block = _require_mapping(raw, "GLOBAL_CHANGE_DEFINITION_STATEMENT_INVALID", f"statements[{index}]")
        stored_digest = block.get("digest")
        if isinstance(stored_digest, str) and stored_digest and stored_digest != statement.sha256:
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_DIGEST_MISMATCH", 409, f"statements[{index}]")
        statements.append(statement)
    return tuple(statements)


def validate_statements(raw_statements: object, *, subject: str) -> tuple[DefinitionStatement, ...]:
    if not isinstance(raw_statements, Sequence) or isinstance(raw_statements, (str, bytes)):
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_STATEMENTS_REQUIRED", 400)
    if not raw_statements:
        # An empty specification is exactly what the dialog cannot apply, so it is
        # refused here instead of stored for a later surprise.
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_STATEMENTS_REQUIRED", 400)
    if len(raw_statements) > MAX_STATEMENTS:
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_TOO_MANY_STATEMENTS", 400, str(MAX_STATEMENTS))
    return statements_from_payload(raw_statements, subject=subject)


def validate_name(name: object) -> str:
    if not isinstance(name, str) or not name.strip():
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED", 400, "name")
    cleaned = normalise_name(name)
    if len(cleaned) > MAX_NAME_CHARS:
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NAME_TOO_LONG", 400, "name")
    if any(ord(char) < 32 for char in cleaned):
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_NAME_INVALID", 400, "name")
    return cleaned


def validate_availability(value: object) -> str:
    if value is None:
        return DEFAULT_AVAILABILITY
    if not isinstance(value, str) or value not in AVAILABLE_TO:
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_AVAILABILITY_UNSUPPORTED", 400, "available_to")
    return value


def definition_document_from_request(payload: object) -> dict[str, Any]:
    """Validate a create/save body into the fields a store row needs."""

    body = _require_mapping(payload, "GLOBAL_CHANGE_DEFINITION_REQUIRED")
    # ``contract_version`` and ``kind`` are the envelope every v1 document carries
    # (a plan body holds them too), so they are part of the document rather than
    # unknown input. A wrong version is refused here, the same way ``validate_plan``
    # refuses one, so a stale client cannot write a row the register cannot read.
    unknown = sorted(
        key
        for key in body
        if key not in {"name", "subject", "statements", "available_to", "shared_with", "contract_version", "kind"}
    )
    if unknown:
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_UNKNOWN_FIELD", 400, unknown[0])
    version = body.get("contract_version")
    if version is not None and version != DEFINITIONS_CONTRACT_VERSION:
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_CONTRACT_VERSION_UNSUPPORTED", 400, str(version))

    name = validate_name(body.get("name"))
    subject = body.get("subject", SUBJECT_DEFAULT)
    if not isinstance(subject, str) or subject not in SUPPORTED_SUBJECTS:
        raise GlobalChangeError("GLOBAL_CHANGE_SUBJECT_UNSUPPORTED", 400, "subject")
    available_to = validate_availability(body.get("available_to"))
    shared_with = body.get("shared_with")
    if available_to == "another-user":
        if not isinstance(shared_with, str) or not shared_with.strip():
            # The box names a user; a specification addressed to nobody is not
            # stored with a blank addressee.
            raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED", 400, "shared_with")
        shared_with = shared_with.strip()
    elif shared_with not in (None, ""):
        raise GlobalChangeError("GLOBAL_CHANGE_DEFINITION_SHARED_WITH_UNEXPECTED", 400, "shared_with")
    else:
        shared_with = ""
    statements = validate_statements(body.get("statements"), subject=subject)
    return {
        "name": name,
        "subject": subject,
        "available_to": available_to,
        "shared_with": shared_with,
        "statements": statements,
    }


@dataclass(frozen=True)
class GlobalChangeDefinition:
    """One saved specification, owned by the tenant and by the user who made it."""

    tenant_id: str
    definition_id: str
    name: str
    subject: str
    statements: tuple[DefinitionStatement, ...]
    created_at: datetime
    updated_at: datetime
    created_by: str
    revision: int
    available_to: str = DEFAULT_AVAILABILITY
    shared_with: str = ""
    updated_by: str = ""

    def visible_to(self, user_id: str) -> bool:
        """chunk 602's "Available To" box, applied as a read rule."""

        if self.available_to == "all-users":
            return True
        if self.available_to == "another-user":
            return user_id in {self.created_by, self.shared_with}
        return user_id == self.created_by

    def writable_by(self, user_id: str) -> bool:
        """Only the maker edits or destroys a specification; being on the "Another
        User" list makes it openable, not modifiable."""

        return user_id == self.created_by

    def as_dict(self, *, actor_id: str = "") -> dict[str, Any]:
        return {
            "contract_version": DEFINITIONS_CONTRACT_VERSION,
            "kind": "global_change_definition",
            "definition_id": self.definition_id,
            "name": self.name,
            "subject": self.subject,
            "revision": self.revision,
            "available_to": self.available_to,
            "shared_with": self.shared_with or None,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "created_by": self.created_by,
            "updated_by": self.updated_by or self.created_by,
            "statement_count": len(self.statements),
            "statements": [statement.as_dict() for statement in self.statements],
            "can_edit": self.writable_by(actor_id) if actor_id else None,
        }

    def summary(self, *, actor_id: str = "") -> dict[str, Any]:
        """Register row: enough to choose a specification, never the whole body."""

        return {
            "definition_id": self.definition_id,
            "name": self.name,
            "subject": self.subject,
            "revision": self.revision,
            "available_to": self.available_to,
            "statement_count": len(self.statements),
            "updated_at": self.updated_at.isoformat(),
            "updated_by": self.updated_by or self.created_by,
            "owned": self.writable_by(actor_id) if actor_id else None,
        }


def definition_from_row(row: Mapping[str, Any]) -> GlobalChangeDefinition:
    """Rebuild a stored row, validating its statements as it comes back.

    A row is never trusted into a plan body unchecked: this is the same
    ``statements_from_payload`` the write path uses, so a hand-edited or partially
    migrated row is refused at read time instead of surprising the engine later.
    """

    subject = str(row.get("subject") or SUBJECT_DEFAULT)
    statements = statements_from_payload(jsonable(row.get("statements_json")), subject=subject)
    return GlobalChangeDefinition(
        tenant_id=str(row["tenant_id"]),
        definition_id=str(row["definition_id"]),
        name=str(row["name"]),
        subject=subject,
        statements=statements,
        created_at=datetime.fromisoformat(str(row["created_at"])),
        updated_at=datetime.fromisoformat(str(row["updated_at"])),
        created_by=str(row["created_by"]),
        revision=int(row["revision"]),
        available_to=str(row.get("available_to") or DEFAULT_AVAILABILITY),
        shared_with=str(row.get("shared_with") or ""),
        updated_by=str(row.get("updated_by") or ""),
    )


def jsonable(text: object) -> Any:
    import json

    if isinstance(text, (list, tuple, Mapping)):
        return text
    return json.loads(str(text or "[]"))
