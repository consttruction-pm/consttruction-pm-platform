"""The Global Change *specification* document: its name, its order, its refusals.

Authority is Oracle P6 Professional Help v26 (G57535-02), as committed in
``docs/reference/help/engineering-v26/pages.txt``; ``chunk`` is that file's page index,
the numbering ``src/construction_pm/global_change_definition.py`` cites -- not a printed
page. Why each group of assertions exists:

* chunk 439 ("Type a name to identify the global change specification"): the name is
  part of the document, hence the read-back collapse and the three unusable names.
* chunk 438 + 440-441 (conditions, "Add an If statement", "Add Then and Else
  statements"): a statement is an If/Then pair and nothing more, so the normalisation
  tests prove the stored halves are the halves ``validate_plan`` returned rather than a
  second copy of the rules.
* chunk 442: "Global change statements run in the order they are presented", so
  identity is tied to a position and reordering changes the document.
* chunk 602 + 621-622: the "Available To: All Users / Current User / Another User" box
  and "New global changes are automatically assigned to Current User" -- availability,
  and the read/write rule.
* chunk 621-622: "Multiple instances of global change specifications are not stored",
  so a document carries no history and a row whose digest no longer matches its bytes is
  corruption: refused with 409, never run.

Nothing here evaluates a condition against an activity, so every failure is a code the
client can act on and no partially accepted document survives.
"""

from __future__ import annotations

import json
import re

import pytest

from construction_pm.global_change_api import GlobalChangeError, validate_plan
from construction_pm.global_change_definition import (
    AVAILABLE_TO, DEFINITIONS_CONTRACT_VERSION, MAX_NAME_CHARS, MAX_STATEMENTS, SUBJECT_DEFAULT,
    DefinitionStatement, _digest, definition_document_from_request, definition_from_row,
    statement_from_mapping, statements_from_payload, validate_name,
)
from construction_pm.global_change_persistence import canonical_json, plan_fingerprint

# STMT is the payload this file posts as a valid statement: a whitelisted field, an operator that field's
# kind carries, values inside the engine's enum domains. OTHER is a second, distinguishable statement --
# chunk 442 cannot be shown with one entry, and two copies of STMT share a digest by construction.
STMT = {
    "filter": {"match": "all", "conditions": [{"field": "status", "operator": "equals", "value": "Not Started"}]},
    "action": {"kind": "assign", "assignments": [{"field": "status", "operator": "set", "value": "In Progress"}]},
}
OTHER = {
    "filter": {"match": "all", "conditions": [{"field": "short_name", "operator": "equals", "value": "A1"}]},
    "action": {"kind": "assign", "assignments": [{"field": "name", "operator": "set", "value": "Resumed"}]},
}
UNFILTERED = {"filter": {"match": "all", "conditions": []}, "action": dict(STMT["action"])}


def document(**overrides) -> dict:
    body = {"name": "Delay sweep", "statements": [dict(STMT)]}
    body.update(overrides)
    return definition_document_from_request(body)


def failure(call) -> GlobalChangeError:
    try:
        call()
    except GlobalChangeError as exc:
        return exc
    pytest.fail("expected a GlobalChangeError")


def refused(call) -> tuple:
    """(code, status, detail): the whole contract answer, not only its name."""

    error = failure(call)
    return (error.code, error.status, error.detail)


def stored_row(statements, **overrides) -> dict:
    """A row in the shape the ``global_change_definition`` table stores."""

    row = {
        "tenant_id": "t-1", "definition_id": "gcd-0000000000000001", "name": "Delay sweep",
        "subject": SUBJECT_DEFAULT, "available_to": "current-user", "shared_with": "", "revision": 1,
        "created_by": "u-1", "updated_by": "u-1", "created_at": "2026-12-01T08:00:00",
        "updated_at": "2026-12-08T09:30:00", "statements_json": canonical_json([i.as_dict() for i in statements]),
    }
    row.update(overrides)
    return row


def test_the_name_is_read_back_the_way_the_dialog_types_it() -> None:
    """chunk 439 names the specification; chunk 621 assigns it to its author."""

    saved = definition_document_from_request({"name": "  Delay   sweep  ", "statements": [dict(STMT)]})
    assert saved["name"] == "Delay sweep"
    assert saved["subject"] == SUBJECT_DEFAULT, "the default subject area is Activities"
    assert saved["available_to"] == "current-user", "chunk 621: new ones are automatically Current User"
    assert saved["shared_with"] == "", "an unaddressed specification stores no addressee"
    assert isinstance(saved["statements"], tuple) and len(saved["statements"]) == 1


def test_a_name_is_required_bounded_and_printable() -> None:
    """The three name codes: nothing to open, too long to read, unprintable to log."""

    assert failure(lambda: validate_name("   ")).code == "GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED"
    assert failure(lambda: validate_name(None)).code == "GLOBAL_CHANGE_DEFINITION_NAME_REQUIRED"
    assert failure(lambda: validate_name("y" * (MAX_NAME_CHARS + 1))).code == "GLOBAL_CHANGE_DEFINITION_NAME_TOO_LONG"
    assert len(validate_name("y" * MAX_NAME_CHARS)) == MAX_NAME_CHARS, "the bound is inclusive"
    assert refused(lambda: validate_name("Delay\t sweep\x07")) == ("GLOBAL_CHANGE_DEFINITION_NAME_INVALID", 400, "name")


def test_the_available_to_box_holds_exactly_the_dialogs_three_values() -> None:
    for value in AVAILABLE_TO:
        body = {"name": "n", "statements": [dict(STMT)], "available_to": value}
        if value == "another-user":
            body["shared_with"] = "u-2"
        assert definition_document_from_request(body)["available_to"] == value
    assert AVAILABLE_TO == ("current-user", "all-users", "another-user")
    assert refused(lambda: document(available_to="everyone")) == (
        "GLOBAL_CHANGE_DEFINITION_AVAILABILITY_UNSUPPORTED", 400, "available_to")


def test_an_addressee_only_exists_for_the_another_user_case() -> None:
    """chunk 602: "Another User" names somebody; the other two boxes name nobody."""

    addressed = definition_document_from_request({"name": "n", "statements": [dict(STMT)],
                                                "available_to": "another-user", "shared_with": "  u-2  "})
    assert addressed["shared_with"] == "u-2", "the box holds a user, not a sentence"
    for overrides in ({"available_to": "another-user"}, {"available_to": "another-user", "shared_with": "   "}):
        assert failure(lambda overrides=overrides: document(**overrides)).code == (
            "GLOBAL_CHANGE_DEFINITION_SHARED_WITH_REQUIRED")
    assert refused(lambda: document(available_to="all-users", shared_with="u-2")) == (
        "GLOBAL_CHANGE_DEFINITION_SHARED_WITH_UNEXPECTED", 400, "shared_with")
    assert document(shared_with="")["shared_with"] == "", "an empty box is no box"


def test_the_engine_normalises_the_statement_the_document_keeps() -> None:
    """No second validator: the stored halves are the halves the engine returned.

    The mandated payload is the base; the extra pairs only exist so the engine has
    something to normalise -- an omitted ``match``, a padded integer, a datetime for a
    date field.
    """

    body = {"filter": {"conditions": [
                {"field": "status", "operator": "equals", "value": "Not Started"},
                {"field": "remaining_duration", "operator": "equals", "value": " 8 "},
                {"field": "actual_start", "operator": "on_or_before", "value": "2026-12-08T05:00:00"}]},
            "action": {"kind": "assign", "assignments": [
                {"field": "status", "operator": "set", "value": "In Progress"}]}}
    statement = statements_from_payload([body], subject=SUBJECT_DEFAULT)[0]
    assert isinstance(statement, DefinitionStatement)
    assert statement.match == "all", "the engine's default, not a stored guess"
    assert statement.conditions[1] == {"field": "remaining_duration", "operator": "equals", "value": "8"}
    assert statement.conditions[2] == {"field": "actual_start", "operator": "on_or_before", "value": "2026-12-08"}
    assert statement.position == 0 and statement.subject == SUBJECT_DEFAULT
    assert re.fullmatch(r"[0-9a-f]{64}", statement.sha256), statement.sha256
    stored = statement.as_dict()
    assert stored["digest"] == statement.sha256 and stored["position"] == 0 and stored["action"]["kind"] == "assign"
    assert statements_from_payload([body], subject=SUBJECT_DEFAULT)[0].sha256 == statement.sha256


def test_position_comes_from_the_array_and_not_from_a_stored_field() -> None:
    """chunk 442: a reorder rewrites the list, so the array order is the run order."""

    listed = statements_from_payload([{**OTHER, "position": 7, "digest": None}, {**STMT, "position": 0}],
                                    subject=SUBJECT_DEFAULT)
    assert [item.position for item in listed] == [0, 1]
    assert listed[0].subject == SUBJECT_DEFAULT and listed[0].sha256 != listed[1].sha256


def test_statements_run_in_the_order_they_are_presented() -> None:
    """chunk 442: reordering is a semantic change, so the two orders are one document each."""

    forward = statements_from_payload([dict(STMT), dict(OTHER)], subject=SUBJECT_DEFAULT)
    swapped = statements_from_payload([dict(OTHER), dict(STMT)], subject=SUBJECT_DEFAULT)
    assert [item.sha256 for item in forward] != [item.sha256 for item in swapped]
    assert forward[0].sha256 != swapped[0].sha256, "position 0 answers to another statement"
    assert forward[1].sha256 != swapped[1].sha256
    assert forward[0].sha256 == swapped[1].sha256, "the statement moved, its identity did not"


def test_the_statement_digest_is_not_the_plan_fingerprint() -> None:
    """Identity must outlive the run: ``plan_fingerprint`` binds the request's revision and
    preview limit, so it moves on every re-preview after an edit, and a saved specification
    would be stale the moment it is opened."""

    statement = statements_from_payload([dict(STMT)], subject=SUBJECT_DEFAULT)[0]
    first = statement.plan_body(expected_revision=1, preview_limit=1)
    second = statement.plan_body(expected_revision=99, preview_limit=100)
    assert _digest({"filter": first["filter"], "action": first["action"]}) == statement.sha256
    assert _digest({"filter": second["filter"], "action": second["action"]}) == statement.sha256
    assert sorted(first) == sorted(second)
    assert {key for key in first if first[key] != second[key]} == {"expected_revision", "preview_limit"}
    assert plan_fingerprint(first) != plan_fingerprint(second)


def test_a_stored_statement_is_a_plan_body_the_v1_engine_accepts() -> None:
    """A saved statement posts to ``/preview`` unchanged -- the delegation is real."""

    statement = document()["statements"][0]
    plan = validate_plan(statement.plan_body(expected_revision=7, preview_limit=25))
    payload = plan.as_payload()
    assert (plan.subject, plan.match, plan.expected_revision, plan.preview_limit) == (SUBJECT_DEFAULT, "all", 7, 25)
    assert payload["filter"]["conditions"] == [dict(item) for item in statement.conditions]
    assert payload["action"]["assignments"] == [dict(item) for item in statement.assignments]


def test_an_unfiltered_statement_keeps_the_engines_own_code() -> None:
    """CUBI's safety rule, the engine's code, the document's position.

    chunk 438 lets a Then statement run with no If; the v1 contract refuses an unfiltered
    bulk change and the specification defers to it with the same code, adding only which
    statement the client has to fix.
    """

    error = failure(lambda: statements_from_payload([UNFILTERED], subject=SUBJECT_DEFAULT))
    assert error.code == "GLOBAL_CHANGE_FILTER_REQUIRED" and not error.code.startswith("GLOBAL_CHANGE_DEFINITION_")
    assert error.status == 400 and "statements[0]" in error.detail


def test_a_field_the_whitelist_does_not_name_blames_the_statement_holding_it() -> None:
    bad = {"filter": {"match": "all", "conditions": [{"field": "gravity", "operator": "equals", "value": "x"}]},
           "action": dict(STMT["action"])}
    error = failure(lambda: statements_from_payload([dict(STMT), dict(STMT), bad], subject=SUBJECT_DEFAULT))
    assert error.code == "GLOBAL_CHANGE_FIELD_UNSUPPORTED" and "statements[2]" in error.detail, error.detail
    operator = {"filter": dict(STMT["filter"]), "action": {"kind": "assign", "assignments": [
        {"field": "status", "operator": "multiply", "value": "In Progress"}]}}
    assert failure(lambda: statements_from_payload([operator], subject=SUBJECT_DEFAULT)).code == (
        "GLOBAL_CHANGE_OPERATOR_UNSUPPORTED")


def test_a_statement_holding_keys_outside_the_contract_is_refused() -> None:
    """Only ``filter``/``action``, plus the row's own position, digest and subject."""

    extra = refused(lambda: statement_from_mapping({**STMT, "else_action": {}}, subject=SUBJECT_DEFAULT, position=0))
    assert extra == ("GLOBAL_CHANGE_DEFINITION_STATEMENT_UNKNOWN_FIELD", 400, "statements[0].else_action")
    assert failure(lambda: statements_from_payload(["Delay sweep"], subject=SUBJECT_DEFAULT)).code == (
        "GLOBAL_CHANGE_DEFINITION_STATEMENT_INVALID")


def test_a_stored_digest_that_no_longer_matches_its_bytes_is_corruption() -> None:
    """409, not 400: the row was written whole and edited behind the register's back."""

    statement = document()["statements"][0]
    tampered = statement.as_dict()
    tampered["action"]["assignments"][0]["value"] = "Completed"
    assert tampered["digest"] == statement.sha256, "the recorded digest stayed put"
    assert refused(lambda: statements_from_payload([tampered], subject=SUBJECT_DEFAULT)) == (
        "GLOBAL_CHANGE_DEFINITION_DIGEST_MISMATCH", 409, "statements[0]")
    assert statements_from_payload([statement.as_dict()], subject=SUBJECT_DEFAULT)[0].sha256 == statement.sha256


def test_the_envelope_accepts_its_own_keys_and_refuses_everything_else() -> None:
    accepted = definition_document_from_request({"contract_version": DEFINITIONS_CONTRACT_VERSION,
                                                "kind": "global_change_definition", "name": "n",
                                                "statements": [dict(STMT)]})
    assert sorted(accepted) == ["available_to", "name", "shared_with", "statements", "subject"]
    assert refused(lambda: document(delete_all=True)) == ("GLOBAL_CHANGE_DEFINITION_UNKNOWN_FIELD", 400, "delete_all")
    assert failure(lambda: definition_document_from_request([])).code == "GLOBAL_CHANGE_DEFINITION_REQUIRED"


def test_a_stale_definitions_contract_is_refused_before_the_body_is_read() -> None:
    assert refused(lambda: document(contract_version="p6-global-change-api.v1")) == (
        "GLOBAL_CHANGE_DEFINITION_CONTRACT_VERSION_UNSUPPORTED", 400, "p6-global-change-api.v1")


def test_an_empty_or_impossible_statement_list_is_not_a_specification() -> None:
    for statements in ([], "none", None):
        assert failure(lambda statements=statements: document(statements=statements)).code == (
            "GLOBAL_CHANGE_DEFINITION_STATEMENTS_REQUIRED")
    assert refused(lambda: document(statements=[dict(STMT)] * (MAX_STATEMENTS + 1))) == (
        "GLOBAL_CHANGE_DEFINITION_TOO_MANY_STATEMENTS", 400, str(MAX_STATEMENTS))
    assert len(document(statements=[dict(STMT)] * MAX_STATEMENTS)["statements"]) == MAX_STATEMENTS


def test_a_subject_area_the_engine_does_not_have_is_refused_not_greyed_out() -> None:
    """chunk 439/602 list three subject areas; the v1 engine runs exactly one of them."""

    for subject in ("activity-resource-assignments", "project-expenses", "activities ", 7):
        assert refused(lambda subject=subject: document(subject=subject)) == (
            "GLOBAL_CHANGE_SUBJECT_UNSUPPORTED", 400, "subject")


def test_visibility_and_rights_follow_the_available_to_box() -> None:
    """chunk 602/621 as a read rule: being addressed opens a document, being the maker edits it."""

    made = {value: definition_from_row(stored_row(document()["statements"], definition_id="gcd-" + value,
                                                available_to=value,
                                                shared_with="u-2" if value == "another-user" else ""))
            for value in AVAILABLE_TO}
    mine, everyones, addressed = made["current-user"], made["all-users"], made["another-user"]
    assert all(item.visible_to("u-1") and item.writable_by("u-1") for item in made.values())
    assert everyones.visible_to("u-3") and everyones.visible_to("u-9")
    assert not mine.visible_to("u-2") and not mine.writable_by("u-2")
    assert addressed.visible_to("u-2") and not addressed.writable_by("u-2"), "the addressee may open, not edit"
    assert not everyones.writable_by("u-9"), "all-users is an audience, not an editor list"
    assert not addressed.visible_to("u-3") and not addressed.writable_by("u-3"), "an unrelated user can neither"
    assert mine.summary(actor_id="u-1")["owned"] is True and addressed.summary(actor_id="u-2")["owned"] is False
    assert addressed.as_dict(actor_id="u-2")["can_edit"] is False and mine.summary()["owned"] is None


def test_a_stored_row_reads_back_as_the_document_that_was_saved() -> None:
    statements = document(statements=[dict(STMT), dict(OTHER)])["statements"]
    row = stored_row(statements, available_to="another-user", shared_with="u-2")
    definition, payload = definition_from_row(row), definition_from_row(row).as_dict()
    assert payload["contract_version"] == DEFINITIONS_CONTRACT_VERSION
    assert payload["kind"] == "global_change_definition"
    assert payload["definition_id"] == row["definition_id"] and payload["revision"] == row["revision"] == 1
    assert (payload["name"], payload["subject"], payload["available_to"], payload["shared_with"]) == (
        row["name"], row["subject"], row["available_to"], row["shared_with"])
    assert (payload["created_at"], payload["updated_at"]) == (row["created_at"], row["updated_at"])
    assert (payload["created_by"], payload["updated_by"]) == (row["created_by"], row["updated_by"])
    assert payload["statement_count"] == len(statements) == 2 and definition.revision == row["revision"]
    assert payload["statements"] == [item.as_dict() for item in statements]
    assert [item.position for item in definition.statements] == [0, 1]


def test_a_row_is_never_trusted_into_a_plan_body_unchecked() -> None:
    """The read path runs the write path's validator, so a hand-edit surfaces at read time."""

    row = stored_row(document()["statements"])
    smuggled = json.loads(row["statements_json"])
    smuggled[0]["priority"] = 1
    assert failure(lambda: definition_from_row({**row, "statements_json": canonical_json(smuggled)})).code == (
        "GLOBAL_CHANGE_DEFINITION_STATEMENT_UNKNOWN_FIELD")
    assert failure(lambda: definition_from_row({**row, "statements_json": canonical_json([UNFILTERED])})).code == (
        "GLOBAL_CHANGE_FILTER_REQUIRED")
    moved = json.loads(row["statements_json"])
    moved[0]["action"]["assignments"][0]["value"] = "Completed"
    assert failure(lambda: definition_from_row({**row, "statements_json": canonical_json(moved)})).code == (
        "GLOBAL_CHANGE_DEFINITION_DIGEST_MISMATCH")
    assert definition_from_row(row).as_dict()["statement_count"] == 1
