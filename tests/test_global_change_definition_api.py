"""The Global Change **specifications** register, tested below the transport.

Help authority: Oracle P6 Professional v26 (G57535-02), Ch.11 "Tools" >> "Global Change"
and the Ch.14 dialog reference: chunk 439 (New, "Select a Subject Area", "Type a name to
identify the global change specification"), 442 (statements "run in the order they are
presented"; the ``" "`` blank search), 443 ("Delete a specification", ``&``
concatenation), 444-445 (``SubString``, ``RightString``, ``LeftString``, ``DayOfWeek``),
482 ("create, modify, and remove Global Change specifications available to all users"),
602 + 621-622 (the "Available To" box, new changes are "automatically assigned to Current
User", "Multiple instances of global change specifications are not stored"), 491
(``project.run_global_change``). One in-memory SQLite register per test, a clock the test
owns, and an audit recorder that keeps the kwargs it is handed; evaluating and applying
stay with the v1 engine.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest

from construction_pm.global_change_api import (
    ASSIGNABLE_FIELDS, ASSIGNMENT_OPERATORS, CONTRACT_VERSION, FIELD_ENUMS, FILTERABLE_FIELDS,
    FILTER_OPERATORS, PREVIEW_LIMIT_MAX, SUPPORTED_SUBJECTS, GlobalChangeError, validate_plan,
)
from construction_pm.global_change_definition import (
    AVAILABLE_TO, DEFAULT_AVAILABILITY, DEFINITION_ID_BYTES, DEFINITION_ID_PREFIX, MAX_LIST_LIMIT,
    MAX_NAME_CHARS, MAX_STATEMENTS,
)
from construction_pm.global_change_definition_api import (
    PLAN_ID_BYTES, PLAN_ID_PREFIX, RECEIPT_RUN_IDS_MAX, GlobalChangeDefinitionService, new_plan_id,
)
from construction_pm.global_change_definition_persistence import (
    TABLE_DEFINITION, SQLiteGlobalChangeDefinitionStore,
)

TENANT, OWNER, OTHER = "tnt-register", "u-owner", "u-other"
NOW = datetime(2026, 12, 8, 9, 30, 0, tzinfo=timezone.utc)
HEX, CONTRACT = set("0123456789abcdef"), "p6-global-change-definitions.v1"
# CB-68 retired "row_selection_in_apply": apply takes the rows Help p.19 step 5 selects, so the
# catalogue may not keep claiming that ceiling. The exact-set assert below turns a re-addition red.
GAPS = {"else_assignments", "text_concatenation", "functions", "blank_field_search"}
NOT_FOUND, NOT_OWNED, DENIED = ("GLOBAL_CHANGE_DEFINITION_NOT_FOUND", "GLOBAL_CHANGE_DEFINITION_NOT_OWNED",
                                "GLOBAL_CHANGE_DEFINITION_GLOBAL_NOT_AUTHORIZED")
NAME_TAKEN, CONFLICT = "GLOBAL_CHANGE_DEFINITION_NAME_TAKEN", "GLOBAL_CHANGE_DEFINITION_REVISION_CONFLICT"
REVISION_REQUIRED, UNKNOWN_FIELD, SHARED_WITH_REQUIRED = ("GLOBAL_CHANGE_DEFINITION_REVISION_REQUIRED",
                                                           "GLOBAL_CHANGE_DEFINITION_UNKNOWN_FIELD",
                                                           "GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED")
NAME_REQUIRED, PLAN_ID_REQUIRED = "GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED", "GLOBAL_CHANGE_DEFINITION_PLAN_ID_REQUIRED"
# The codes the register raises with the status ``GlobalChangeError`` carries -- the
# table the route layer turns into an HTTP response, pinned here from the source.
STATUS = {NOT_FOUND: 404, NOT_OWNED: 403, DENIED: 403, NAME_TAKEN: 409, CONFLICT: 409,
          REVISION_REQUIRED: 400, UNKNOWN_FIELD: 400, SHARED_WITH_REQUIRED: 400, NAME_REQUIRED: 400,
          PLAN_ID_REQUIRED: 400, "GLOBAL_CHANGE_OPERATOR_UNSUPPORTED": 400}
# Verbatim from ``GlobalChangeDefinitionService.run_plan``: the honesty list the
# envelope carries, transcribed so no caveat can be dropped or reworded unnoticed.
SOURCE_CAVEATS = (
    "applies one statement at a time; the v1 contract has no whole-program transaction",
    "expected_revision is the project revision the plan was issued against: applying a statement moves each "
    "touched activity's record revision, not the project revision, so one plan can be driven statement by "
    "statement",
    "if the project revision moves between a preview and its apply, v1 answers GLOBAL_CHANGE_PREVIEW_STALE "
    "rather than writing a row nobody previewed",
    "a failure midway leaves earlier statements applied; see the run register for their before/after rows",
    "no Else section: p6-global-change-api.v1 carries one action per statement",
    "every statement needs at least one condition: the v1 contract refuses an unfiltered plan",
    "a statement whose filter matches nothing is refused with GLOBAL_CHANGE_NO_MATCHES, so replaying a drive is "
    "not a no-op: the second pass changes what the later filters see",
)
# Each pair is one engine-valid If/Then: ``ActivityStatus`` really spells its values
# "Not Started" / "In Progress", so a stored statement is one ``/preview`` accepts.
IF_THEN = (
    ({"field": "status", "operator": "equals", "value": "Not Started"},
     {"field": "status", "operator": "set", "value": "In Progress"}),
    ({"field": "duration_value", "operator": "greater_than", "value": "2"},
     {"field": "duration_value", "operator": "add", "value": 1.5}),
    ({"field": "name", "operator": "equals", "value": "Wall"},
     {"field": "name", "operator": "set", "value": "Renamed"}),
)


def statement(index: int = 0) -> dict:
    condition, assignment = IF_THEN[index]
    return {"position": index, "filter": {"match": "all", "conditions": [condition]},
            "action": {"kind": "assign", "assignments": [assignment]}}


class FixedClock:  # the service calls ``clock.now()`` and then ``.isoformat()`` on it
    def now(self) -> datetime:
        return NOW


class RecordingAudit:
    def __init__(self) -> None:
        self.events, self.explodes = [], False

    def record(self, **event) -> None:
        if self.explodes:
            raise RuntimeError("central audit is down")
        self.events.append(event)

    def by_action(self, action: str) -> list[dict]:
        return [event for event in self.events if event["action"] == action]


class Harness:
    def __init__(self, connection, service, audit) -> None:
        self.connection, self.service, self.audit = connection, service, audit

    def document(self, name: str, *indexes: int, **extra) -> dict:
        return {"name": name, "subject": "activities", "statements": [statement(i) for i in indexes or (0,)],
                **extra}

    def save(self, name: str, *indexes: int, actor: str = OWNER, allow=None, **extra) -> dict:
        return self.service.save_definition(tenant_id=TENANT, actor_id=actor, all_users_allowed=allow,
                                           document=self.document(name, *indexes, **extra))

    def edit(self, definition_id: str, revision: int, name: str, *indexes: int,
             actor: str = OWNER, allow=None, **extra) -> dict:
        return self.service.update_definition(tenant_id=TENANT, actor_id=actor, all_users_allowed=allow,
                                              definition_id=definition_id, expected_revision=revision,
                                              document=self.document(name, *indexes, **extra))

    def set_availability(self, definition_id: str, value: str, revision: int, allow=None, **extra) -> dict:
        return self.service.set_availability(tenant_id=TENANT, actor_id=OWNER, definition_id=definition_id,
                                             available_to=value, expected_revision=revision,
                                             all_users_allowed=allow, **extra)

    def delete(self, definition_id: str, revision: int, allow=None, **extra) -> dict:
        return self.service.delete_definition(tenant_id=TENANT, actor_id=OWNER, definition_id=definition_id,
                                              expected_revision=revision, all_users_allowed=allow, **extra)

    def copy(self, definition_id: str, name: str, actor: str = OWNER) -> dict:
        return self.service.copy_definition(tenant_id=TENANT, actor_id=actor,
                                           definition_id=definition_id, name=name)

    def open(self, definition_id: str, actor: str = OWNER) -> dict:
        return self.service.open_definition(tenant_id=TENANT, actor_id=actor, definition_id=definition_id)

    def listed(self, actor: str = OWNER, **kwargs) -> dict:
        return self.service.list_definitions(tenant_id=TENANT, actor_id=actor, **kwargs)

    def run_plan(self, definition_id: str, revision: int = 1, **kwargs) -> dict:
        kwargs.setdefault("project_id", "P-1")
        return self.service.run_plan(tenant_id=TENANT, actor_id=kwargs.pop("actor", OWNER),
                                     definition_id=definition_id, expected_revision=revision, **kwargs)

    def record_run(self, definition_id: str, plan_id, results, **kwargs) -> dict:
        return self.service.record_run(tenant_id=TENANT, actor_id=OWNER, definition_id=definition_id,
                                       plan_id=plan_id, results=results,
                                       project_id=kwargs.pop("project_id", "P-1"), **kwargs)

    def tables(self) -> list[str]:
        rows = self.connection.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return sorted(row[0] for row in rows)


@pytest.fixture
def register() -> Harness:
    connection = sqlite3.connect(":memory:")
    store = SQLiteGlobalChangeDefinitionStore(connection)
    store.initialize()
    audit = RecordingAudit()
    yield Harness(connection, GlobalChangeDefinitionService(
        store=store, clock=FixedClock(), audit_recorder=audit), audit)
    connection.close()


@pytest.fixture
def published(register) -> dict:  # one row per audience, all three owned by OWNER
    return {"mine": register.save("Private draft"),
            "public": register.save("Everyone sees this", available_to="all-users"),
            "shared": register.save("Addressed to you", available_to="another-user", shared_with=OTHER)}


def refuse(action, *args, code: str, detail: str | None = None, **kwargs) -> None:
    """Call ``action`` and pin the contract failure it must raise (code + status)."""
    with pytest.raises(GlobalChangeError) as exc:
        action(*args, **kwargs)
    assert (exc.value.code, exc.value.status) == (code, STATUS[code])
    if detail is not None:
        assert exc.value.detail == detail


# -- catalogue: the Change area may offer only what the server accepts, so every entry
# is read out of the engine's tables instead of being written a second time by hand.
def test_catalogue_field_surface_is_the_engines_own_table(register):
    catalogue = register.service.catalogue()
    assert (catalogue["kind"], catalogue["contract_version"]) == ("global_change_definitions_catalogue", CONTRACT)
    assert {field["name"] for field in catalogue["fields"]} == set(FILTERABLE_FIELDS)
    assert [field["name"] for field in catalogue["fields"]] == sorted(FILTERABLE_FIELDS)
    assert catalogue["assignment_fields"] == sorted(ASSIGNABLE_FIELDS)
    assert catalogue["enum_backed_fields"] == sorted(FIELD_ENUMS)
    for field in catalogue["fields"]:
        spec = FILTERABLE_FIELDS[field["name"]]
        assert field["kind"] == spec.kind and field["filterable"] is True
        assert field["assignable"] == (field["name"] in ASSIGNABLE_FIELDS)
        assert field["filter_operators"] == sorted(FILTER_OPERATORS[spec.kind])
        assert field["assignment_operators"] == sorted(ASSIGNMENT_OPERATORS[spec.kind])
        assert field["enum_values"] == (sorted(spec.enum_values) if spec.enum_values else None)
    read_only = {field["name"] for field in catalogue["fields"] if not field["assignable"]}
    assert read_only == set(FILTERABLE_FIELDS) - set(ASSIGNABLE_FIELDS) == {"activity_id", "record_revision"}
    assert next(f for f in catalogue["fields"] if f["name"] == "status")["enum_values"] == [
        "Completed", "In Progress", "Not Started"]


def test_catalogue_names_the_help_subjects_the_vocabulary_and_the_gaps(register):
    catalogue = register.service.catalogue()
    assert catalogue["subjects"] == sorted(SUPPORTED_SUBJECTS) == ["activities"]
    assert catalogue["subjects_named_in_help"] == ["activities", "activity-resource-assignments", "project-expenses"]
    # The honest deviation: two of the three subject areas of chunk 439/602 exist in the
    # reference product and nowhere in CUBI's engine, and the window has to say so.
    assert set(catalogue["subjects_named_in_help"]) - set(catalogue["subjects"]) == {
        "activity-resource-assignments", "project-expenses"}
    assert catalogue["available_to"] == list(AVAILABLE_TO)
    assert catalogue["default_available_to"] == DEFAULT_AVAILABILITY == "current-user"
    assert catalogue["max_statements"] == MAX_STATEMENTS and catalogue["max_name_chars"] == MAX_NAME_CHARS
    gaps = catalogue["not_supported"]
    assert set(gaps) == GAPS
    assert all(isinstance(value, (str, list)) and value for value in gaps.values())
    assert set(gaps["functions"]) == {"SubString", "RightString", "LeftString", "DayOfWeek"}
    assert "&" in gaps["text_concatenation"]
    # The unfiltered-If gap is stated in the run-plan caveats pinned below.


# -- save: chunk 439 is a save -- a named document at its first revision, one audit
# line, and (chunk 621) a name the tenant answers to only once.
def test_save_stores_the_document_at_revision_one_and_audits_once(register):
    saved = register.save("Facade pack", 0, 1, 2)
    assert saved["definition_id"].startswith(DEFINITION_ID_PREFIX) and len(saved["definition_id"]) == len(DEFINITION_ID_PREFIX) + DEFINITION_ID_BYTES * 2
    assert saved["revision"] == 1 and saved["statement_count"] == 3 and saved["can_edit"] is True
    assert (saved["kind"], saved["contract_version"]) == ("global_change_definition", CONTRACT)
    assert (saved["available_to"], saved["shared_with"]) == (DEFAULT_AVAILABILITY, None)
    assert (saved["created_by"], saved["updated_by"]) == (OWNER, OWNER) and saved["created_at"] == NOW.isoformat()
    assert [item["position"] for item in saved["statements"]] == [0, 1, 2]
    assert register.open(saved["definition_id"])["name"] == "Facade pack"
    created = register.audit.by_action("global_change.definition.save")
    assert len(created) == 1, "one audit line per saved specification, not one per statement"
    assert (created[0]["action"], created[0]["entity_kind"], created[0]["entity_id"]) == (
        "global_change.definition.save", "global_change_definition", saved["definition_id"])
    assert (created[0]["tenant_id"], created[0]["actor_user_id"], created[0]["project_id"]) == (
        TENANT, OWNER, None)
    assert created[0]["detail"] == {"name": "Facade pack", "statement_count": 3, "available_to": "current-user"}


def test_the_name_is_unique_per_tenant_on_save_and_on_update(register):
    first, second = register.save("Rebar schedule"), register.save("Curtain wall")
    # Whitespace is collapsed and uniqueness is case-insensitive: two rows answering to
    # one name would make chunk 439's "Open" ambiguous, so a second save replaces.
    refuse(register.save, "rebar  schedule", code=NAME_TAKEN, detail="rebar schedule")
    refuse(register.edit, second["definition_id"], 1, "Rebar Schedule", code=NAME_TAKEN, detail="Rebar Schedule")
    assert register.edit(second["definition_id"], 1, "Curtain  wall", 0, 1)["name"] == "Curtain wall"
    assert register.open(first["definition_id"])["name"] == "Rebar schedule" and len(register.listed()["definitions"]) == 2


def test_save_refuses_a_document_id_smuggled_into_the_body(register):
    # The id is an argument, never a document field, so no body can name a row the
    # caller is writing over: unknown input is refused rather than ignored.
    body = register.document("Smuggled")
    body["definition_id"] = "gcd-0000000000000000"
    refuse(register.service.save_definition, tenant_id=TENANT, actor_id=OWNER, document=body,
           code=UNKNOWN_FIELD, detail="definition_id")


# -- update: ``revision`` is an optimistic-lock token, not a history (chunk 621), so a
# save again replaces the same row and a token that moved changes zero rows.
def test_update_moves_the_revision_by_exactly_one_on_the_same_row(register):
    saved = register.save("Site prep")
    edited = register.edit(saved["definition_id"], 1, "Site prep", 0, 1)
    assert edited["definition_id"] == saved["definition_id"] and edited["revision"] == 2
    assert edited["statement_count"] == 2 and edited["updated_at"] == NOW.isoformat()
    assert register.audit.by_action("global_change.definition.update")[0]["detail"] == {
        "name": "Site prep", "statement_count": 2, "revision_before": 1, "available_to": "current-user"}


def test_update_with_a_stale_revision_conflicts_and_changes_nothing(register):
    saved = register.save("Slab pour")
    register.edit(saved["definition_id"], 1, "Slab pour", 0, 1)
    refuse(register.edit, saved["definition_id"], 1, "Renamed behind the lock", 0, 1, 2,
           code=CONFLICT, detail="stored=2 sent=1")
    reopened = register.open(saved["definition_id"])
    assert reopened["revision"] == 2 and reopened["name"] == "Slab pour" and [i["position"] for i in reopened["statements"]] == [0, 1]
    assert len(register.audit.by_action("global_change.definition.update")) == 1


def test_update_refuses_a_statement_the_engine_would_not_run_and_names_its_position(register):
    saved = register.save("Typed document")
    bad = {"filter": {"match": "all", "conditions": [{**IF_THEN[1][0], "operator": "like"}]},
           "action": {"kind": "assign", "assignments": [IF_THEN[0][1]]}}
    refuse(register.service.update_definition, tenant_id=TENANT, actor_id=OWNER,
           definition_id=saved["definition_id"], expected_revision=1,
           document={**register.document("Typed document"), "statements": [statement(0), bad]},
           code="GLOBAL_CHANGE_OPERATOR_UNSUPPORTED",
           detail="statements[1].condition[duration_value].like")
    assert register.open(saved["definition_id"])["statement_count"] == 1


# -- visibility: chunk 602's "Available To" box is a read rule, and the register never
# confirms that a specification somebody else owns exists.
def test_the_register_lists_only_rows_the_caller_may_see(register, published):
    listed = register.listed(actor=OTHER)
    assert listed["kind"] == "global_change_definition_list"
    assert sorted(row["name"] for row in listed["definitions"]) == ["Addressed to you", "Everyone sees this"]
    assert published["mine"]["definition_id"] not in [row["definition_id"] for row in listed["definitions"]]
    assert all(row["owned"] is False for row in listed["definitions"])
    assert sorted(row["name"] for row in register.listed()["definitions"]) == [
        "Addressed to you", "Everyone sees this", "Private draft"]
    assert register.listed(limit=10_000)["limit"] == MAX_LIST_LIMIT
    assert len(register.listed(limit=0)["definitions"]) == 1, "a limit is capped, never refused"


def test_a_hidden_row_answers_not_found_on_every_read(register, published):
    hidden, absent = published["mine"]["definition_id"], "gcd-0000000000000000"
    refuse(register.open, hidden, actor=OTHER, code=NOT_FOUND, detail=hidden)
    refuse(register.open, absent, actor=OTHER, code=NOT_FOUND, detail=absent)
    refuse(register.run_plan, hidden, actor=OTHER, code=NOT_FOUND, detail=hidden)


def test_an_addressee_may_open_another_user_row_but_not_edit_it(register, published):
    shared = published["shared"]["definition_id"]
    assert register.open(shared, actor=OTHER)["can_edit"] is False
    refuse(register.edit, shared, 1, "Hijacked", actor=OTHER, code=NOT_OWNED, detail=shared)
    assert register.open(shared)["name"] == "Addressed to you"


# -- the all-users gate: chunk 482 gives the audience to the global privilege, so the
# register asks its hook whenever a write is or becomes everybody's specification.
def test_the_gate_is_asked_whenever_a_write_is_or_becomes_public(register):
    refuse(register.save, "Broadcast", available_to="all-users", allow=lambda: False,
           code=DENIED, detail="global.edit_global_change_definitions")
    assert register.listed()["definitions"] == [], "a refused publish writes no row"
    publication = register.save("Broadcast", available_to="all-users", allow=lambda: True)
    refuse(register.edit, publication["definition_id"], 1, "Broadcast", available_to="all-users",
           allow=lambda: False, code=DENIED)
    # An unwired hook leaves the question to ``privilege_gates.py`` at the route.
    assert register.save("Transport decides", available_to="all-users")["available_to"] == "all-users"


def test_withdrawing_an_audience_never_needs_the_privilege(register):
    """CRITICAL: refusing this would trap a publication behind the very privilege it is
    undoing, so a write that reduces reach always goes through -- both paths."""
    publication = register.save("Broadcast", available_to="all-users")
    withdrawn = register.edit(publication["definition_id"], 1, "Broadcast", available_to="current-user",
                              allow=lambda: False)
    assert withdrawn["available_to"] == "current-user" and withdrawn["revision"] == 2
    retracted = register.set_availability(publication["definition_id"], "another-user", 2,
                                          allow=lambda: False, shared_with=OTHER)
    assert retracted["available_to"] == "another-user" and retracted["shared_with"] == OTHER
    assert register.audit.by_action("global_change.definition.availability")[-1]["detail"] == {
        "available_to": "another-user", "revision_before": 2}


def test_deleting_an_all_users_row_belongs_to_the_same_gate(register):
    # The DELETE body names no audience, so the row itself says which box the request is
    # in, and withdrawing first is the way out.
    publication, deny = register.save("Broadcast", available_to="all-users"), (lambda: False)
    refuse(register.delete, publication["definition_id"], 1, allow=deny, code=DENIED)
    register.set_availability(publication["definition_id"], "current-user", 1, allow=deny)
    assert register.delete(publication["definition_id"], 2, allow=deny)["deleted"] is True


def test_the_write_paths_guard_their_own_arguments(register):
    saved = register.save("Named")
    refuse(register.set_availability, saved["definition_id"], "another-user", 1,
           code=SHARED_WITH_REQUIRED, detail="shared_with")
    refuse(register.edit, saved["definition_id"], True, "Named", code=REVISION_REQUIRED,
           detail="expected_revision")
    refuse(register.run_plan, saved["definition_id"], 0, code=REVISION_REQUIRED, detail="expected_revision")
    refuse(register.record_run, saved["definition_id"], "  ", [], code=PLAN_ID_REQUIRED, detail="plan_id")


# -- copy and delete: a copy is a new document with the safe audience, and destroying
# one needs the live lock token because the write cannot be replayed (chunk 443).
def test_copy_makes_a_new_current_user_document_and_refuses_a_taken_name(register):
    """Chunk 621 assigns new global changes to Current User, so the copy of a
    publication is not itself a publication -- and its name has to be free."""
    source = register.save("Facade pack", 0, 1, 2, available_to="all-users")
    copy = register.copy(source["definition_id"], "Facade pack v2", actor=OTHER)
    assert copy["definition_id"].startswith(DEFINITION_ID_PREFIX) and copy["definition_id"] != source["definition_id"]
    assert copy["revision"] == 1
    assert copy["available_to"] == DEFAULT_AVAILABILITY == "current-user" and copy["shared_with"] is None
    assert copy["created_by"] == OTHER and copy["can_edit"] is True
    assert [i["digest"] for i in copy["statements"]] == [i["digest"] for i in source["statements"]]
    copied = register.audit.by_action("global_change.definition.copy")
    assert len(copied) == 1 and copied[0]["entity_id"] == copy["definition_id"]
    assert copied[0]["detail"] == {"name": "Facade pack v2", "copied_from": source["definition_id"]}
    refuse(register.copy, source["definition_id"], "Facade pack", code=NAME_TAKEN, detail="Facade pack")
    refuse(register.copy, source["definition_id"], "  ", code=NAME_REQUIRED, detail="name")


def test_delete_is_compare_and_set_and_keeps_the_name_in_the_trail(register):
    saved, stale = register.save("Temporary", 0, 1), register.save("Keep")
    refuse(register.delete, stale["definition_id"], 7, code=CONFLICT, detail="stored=1 sent=7")
    assert register.open(stale["definition_id"])["revision"] == 1
    result = register.delete(saved["definition_id"], 1, project_id="P-9")
    assert result == {"contract_version": CONTRACT, "kind": "global_change_definition_deleted",
                      "definition_id": saved["definition_id"], "deleted": True}
    refuse(register.open, saved["definition_id"], code=NOT_FOUND, detail=saved["definition_id"])
    deleted = register.audit.by_action("global_change.definition.delete")
    # A deleted row cannot be joined back to, so the trail has to carry its name.
    assert len(deleted) == 1 and deleted[0]["project_id"] == "P-9"
    assert deleted[0]["detail"] == {"name": "Temporary", "statement_count": 2}


# -- the run plan envelope: chunk 442 makes order semantics -- three statements are
# three preview/apply pairs the caller issues in the listed order, because the v1
# contract has no whole-program transaction.
def test_plan_bodies_are_the_ordered_preview_requests(register):
    saved = register.save("Facade pack", 0, 1, 2)
    bodies = register.service.plan_bodies(tenant_id=TENANT, actor_id=OWNER,
                                         definition_id=saved["definition_id"], expected_revision=1,
                                         preview_limit=7)
    assert [item["position"] for item in bodies] == [0, 1, 2]
    assert all(len(item["digest"]) == 64 and set(item["digest"]) <= HEX for item in bodies)
    assert len({item["digest"] for item in bodies}) == 3, "each statement is its own digest"
    assert bodies[0]["body"]["preview_limit"] == 7 and bodies[0]["body"]["expected_revision"] == 1
    assert bodies[0]["body"]["contract_version"] == CONTRACT_VERSION == "p6-global-change-api.v1"


def test_run_plan_is_one_addressed_plan_per_statement_in_order(register):
    saved = register.save("Facade pack", 0, 1, 2)
    plan = register.run_plan(saved["definition_id"], 1, preview_limit=9)
    assert (plan["kind"], plan["contract_version"]) == ("global_change_definition_run_plan", CONTRACT)
    assert PLAN_ID_PREFIX == "gcp-" and plan["plan_id"].startswith(PLAN_ID_PREFIX)
    assert len(plan["plan_id"]) - len(PLAN_ID_PREFIX) == PLAN_ID_BYTES * 2
    assert set(plan["plan_id"][len(PLAN_ID_PREFIX):]) <= HEX
    assert len({new_plan_id() for _ in range(50)}) == 50, "plan ids are fresh per drive"
    assert plan["definition"]["definition_id"] == saved["definition_id"]
    assert plan["project_id"] == "P-1" and plan["project_scoped"] is True
    assert plan["expected_revision"] == 1 and plan["preview_limit"] == 9
    assert [(e["position"], len(e["digest"])) for e in plan["statements"]] == [(0, 64), (1, 64), (2, 64)]
    assert plan["statements"][0]["preview"]["path"] == "/api/projects/P-1/p6/global-changes/preview"
    assert plan["statements"][0]["apply"]["path"] == "/api/projects/P-1/p6/global-changes"
    assert all(e["preview"]["method"] == e["apply"]["method"] == "POST" for e in plan["statements"])
    unscoped = register.run_plan(saved["definition_id"], 1, project_id="")
    assert (unscoped["project_id"], unscoped["project_scoped"], unscoped["preview_limit"]) == (None, False, PREVIEW_LIMIT_MAX)
    assert unscoped["statements"][0]["preview"]["path"] == "/api/projects/<project-id>/p6/global-changes/preview"
    assert unscoped["statements"][0]["apply"]["path"] == "/api/projects/<project-id>/p6/global-changes"


def test_run_plan_bodies_are_what_the_engine_wants(register):
    """No stored statement may yield a body ``/preview`` would refuse, and the apply
    body stays a placeholder until a real preview token comes back."""
    plan = register.run_plan(register.save("Facade pack", 0, 1, 2)["definition_id"], 1)
    for entry in plan["statements"]:
        validated = validate_plan(entry["preview"]["body"])
        posted = entry["preview"]["body"]["filter"]["conditions"]
        assert [(c.field, c.operator) for c in validated.conditions] == [
            (item["field"], item["operator"]) for item in posted]
        assert validated.subject == "activities"
        assert entry["apply"]["body"] == {
            "contract_version": CONTRACT_VERSION, "kind": "global_change_apply",
            "preview_token": "<from the preview response>",
            "idempotency_key": f"{plan['plan_id']}:{entry['position']}"}


def test_run_plan_caveats_state_the_sequential_and_revision_consequences(register):
    caveats = register.run_plan(register.save("Facade pack", 0, 1, 2)["definition_id"], 1)["caveats"]
    assert caveats == list(SOURCE_CAVEATS), "one caveat per documented consequence, none invented"
    assert len(caveats) == len(SOURCE_CAVEATS), "the caveat list is the documented consequence list"
    assert "applies one statement at a time" in caveats[0] and "no whole-program transaction" in caveats[0]
    assert "applying a statement moves each touched activity's record revision" in caveats[1]
    assert "GLOBAL_CHANGE_PREVIEW_STALE" in caveats[2]
    assert "GLOBAL_CHANGE_NO_MATCHES" in caveats[-1] and "replaying a drive is not a no-op" in caveats[-1]


# -- the run receipt: chunk 621 ("Multiple instances of global change specifications
# are not stored") means a drive lands in the audit trail, never in a shadow history.
def test_record_run_writes_only_an_audit_entry(register):
    saved = register.save("Facade pack", 0, 1)
    plan_id = register.run_plan(saved["definition_id"], 1)["plan_id"]
    before = register.audit.events[:]
    receipt = register.record_run(saved["definition_id"], plan_id, [
        {"status": "applied", "run_id": "run-1"}, {"status": "skipped", "run_id": "run-2"}, "junk"])
    assert receipt["kind"] == "global_change_definition_run_receipt"
    assert receipt["plan_id"] == plan_id and receipt["definition_id"] == saved["definition_id"]
    assert (receipt["applied"], receipt["failed"], receipt["skipped"], receipt["reported"]) == (1, 1, 1, 3)
    assert receipt["run_ids"] == ["run-1", "run-2"], "an unrecognised item is a failure, not nothing"
    assert "statement_count" not in receipt, "the count is audit detail, not part of the receipt"
    assert register.audit.events == before + [{
        "tenant_id": TENANT, "project_id": "P-1", "actor_user_id": OWNER,
        "action": "global_change.definition.run_recorded", "entity_kind": "global_change_definition",
        "entity_id": saved["definition_id"],
        "detail": {"name": "Facade pack", "plan_id": plan_id, "statement_count": 2, "applied": 1,
                   "failed": 1, "skipped": 1, "run_ids": ["run-1", "run-2"]}}]
    assert register.tables() == [TABLE_DEFINITION] == ["global_change_definition"]


def test_record_run_folds_an_over_reported_receipt_rather_than_refusing_it(register):
    """The source caps ``run_ids`` at ``RECEIPT_RUN_IDS_MAX`` inside
    ``_summarise_results`` and raises no error at all, so a receipt that reports more
    runs than it planned is truncated rather than refused."""
    saved = register.save("Facade pack")
    overs = [{"status": "applied", "run_id": f"run-{index}"} for index in range(RECEIPT_RUN_IDS_MAX + 5)]
    receipt = register.record_run(saved["definition_id"], "gcp-feed", overs, statement_count=1)
    assert RECEIPT_RUN_IDS_MAX == MAX_STATEMENTS
    assert len(receipt["run_ids"]) == RECEIPT_RUN_IDS_MAX and receipt["run_ids"][0] == "run-0"
    assert receipt["reported"] == len(overs) and receipt["applied"] == len(overs)
    assert register.audit.by_action("global_change.definition.run_recorded")[0]["detail"]["statement_count"] == 1


# -- the audit hook is best effort: an audit failure must never fail the write.
def test_an_audit_recorder_that_raises_does_not_lose_the_save(register):
    register.audit.explodes = True
    saved = register.save("Saved anyway", 0, 1)
    assert saved["revision"] == 1 and register.open(saved["definition_id"])["statement_count"] == 2
    assert register.audit.events == [], "the recorder swallowed its own failure"
