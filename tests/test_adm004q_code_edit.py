"""ADM-004q / D-745: a stored code can be edited, and its values have a colour.

G57535-02 pp. 146-147 (the corpus is `docs/reference/help/engineering-v26/pages.txt`, and the
ledger prints the PDF's own page numbers) gives this unit four rows of the parity table, and all
four read GAP before it. Two are about colour: "The color for each new activity code value defaults
to blue" (:8092) and "To remove color from an activity code value, launch the Color dialog box and
assign the color white" (:8158-8159). Two are about a verb that did not exist: "Edit global activity
codes" (:8102-8113) and "Edit global activity code values" (:8117-8128). ADM-004p had to record rows
131/132/133 as GAP because the only write path was an upsert that answers
IMMUTABLE_CODE_DEFINITION to any difference, and `project_lifecycle_routes.py` had no handler for
PUT on a code path at all - the walk in that unit's own test file got ROUTE_NOT_FOUND.

Rows 134/135 (delete a code, delete a value) stay GAP: they belong to the delete unit, and nothing
here opens a door they could walk through - PATCH is still unimplemented and DELETE still has no
branch.

The legs below are ordered by what they decide:

  §1 colour is a field of the record, so both read directions and both engines agree on it;
  §2 the edit verb, and the refusals that keep an edit inside one stored row;
  §3 which of create()'s ceilings an edit carries over and which one it must not;
  §4 the tenant catalogue's own edit, which is the half Help's page titles are actually about;
  §5 the route: the verb, the refusals by name, and the box Chapter 8 costs it.

Guide basis: Professional Help G57535-02 pp. 146-147; Administration Guide G57530-01 ch. 8 p. 63
(Add/Edit Global Activity Codes) and ch. 14 pp. 44-45 (the code tree ceilings).
"""

from __future__ import annotations

import json
import sqlite3

import pytest

from construction_pm.application.authorization import (
    AuthorizationError,
    default_project_policy,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.p6_code_api import P6CodeAPI
from construction_pm.p6_code_repository import (
    CODE_VALUE_COLOUR_DEFAULT,
    CODE_VALUE_COLOUR_REMOVED,
    GLOBAL_CATALOGUE_PROJECT_ID,
    GLOBAL_CATALOGUE_REVISION,
    GLOBAL_SCOPE_KIND,
    P6CodeApplicationService,
    P6CodeDefinition,
    P6CodePersistenceError,
    P6CodeValue,
    SQLiteP6CodeRepository,
    global_catalogue_scope,
    normalise_value_colour,
)
from construction_pm.p6_data_limits import DataLimits, P6DataLimitError, P6DataLimitPolicy
from construction_pm.p6_general_settings import GeneralSettings, P6GeneralSettingsPolicy
from construction_pm.privilege_gates import PRIVILEGE_DENIED, GateDecision, route_privilege

# The fixtures of ADM-004p, reused rather than copied: the same two projects, the same stub matrix
# and the same body builder, so a difference between the create that unit proved and the edit this
# one adds cannot be an artefact of two different worlds.
from test_adm004p_global_codes_wire import (
    _StubAdministration,
    _auth,
    _call,
    _global_body,
    _rows,
    _routes,
)

PROJECT = BackendScope("t1", "p1", 7)
CATALOGUE = global_catalogue_scope("t1")


def _api(*, limits: DataLimits | None = None, settings: GeneralSettings | None = None):
    """The API over one in-memory dictionary, with the two tabs a code write is measured against.

    ADM-004p's `_api` wires the Data Limits tab only. This unit needs the General tab too, because
    the ceiling it re-measures is a *tree maximum levels* field and Help says the separator is what
    makes a value a tree (G57530-01 p. 38) - with no separator every value is one segment at level 1
    and no ceiling can bite, which would make the depth legs below vacuous.
    """

    connection = sqlite3.connect(":memory:")
    manager = SQLiteTransactionManager(connection)
    api = P6CodeAPI(
        P6CodeApplicationService(SQLiteP6CodeRepository(connection), manager),
        default_project_policy(),
        data_limits=None if limits is None else P6DataLimitPolicy(
            lambda tenant_id, project_id: limits
        ),
        general_settings=None if settings is None else P6GeneralSettingsPolicy(
            lambda tenant_id, project_id: settings
        ),
    )
    return api, connection


def _value(value_id: str, value: str, *, description: str | None = None, colour=None) -> P6CodeValue:
    return P6CodeValue(value_id, value, description, colour)


def _code(scope, code_id="PHASE", *, name=None, values=None, kind=None, scope_key=None, area="Activity"):
    """One definition, with the identity fields an edit is not allowed to move left alone."""

    catalogue = scope.project_id == GLOBAL_CATALOGUE_PROJECT_ID
    return P6CodeDefinition(
        scope,
        code_id,
        name or code_id.title(),
        area,
        kind or (GLOBAL_SCOPE_KIND if catalogue else "PROJECT"),
        scope_key or ("GLOBAL" if catalogue else scope.project_id),
        tuple(values if values is not None else (_value("x", "X"), _value("y", "Y"))),
    )


def _payload_rows(connection, code_id, *, project_id="p1") -> list:
    raw = connection.execute(
        "SELECT values_json FROM p6_code_definition WHERE tenant_id=? AND project_id=? AND code_id=?",
        ("t1", project_id, code_id),
    ).fetchone()[0]
    return json.loads(raw)


def _stored_name(connection, code_id, *, project_id="p1") -> str:
    return connection.execute(
        "SELECT name FROM p6_code_definition WHERE tenant_id=? AND project_id=? AND code_id=?",
        ("t1", project_id, code_id),
    ).fetchone()[0]


# ---------------------------------------------------- §1 the colour the Color column paints from


def test_a_value_created_without_a_colour_carries_the_blue_help_prints():
    """p. 146: "The color for each new activity code value defaults to blue."

    The default is a property of the record rather than of one write path, which is what makes the
    two read directions agree: a value built with no colour, and a value read back from a row that
    predates the field, answer the same hex.
    """

    assert _value("x", "X").colour == CODE_VALUE_COLOUR_DEFAULT
    api, connection = _api()
    created = api.create(_code(PROJECT, values=[_value("x", "X")]), auth_context=_auth())
    assert created["code"]["values"][0]["colour"] == "#0000FF"
    assert _payload_rows(connection, "PHASE")[0][3] == "#0000FF"


def test_a_value_created_with_a_colour_keeps_it_through_every_read():
    """Row 130 (p. 146, assign a colour) has to survive the reload, not just the response.

    The read paths differ on purpose - `get` re-checks the revision, `list` filters and orders - so
    the colour is checked on each of them, and in the bytes the window reads tomorrow.
    """

    api, connection = _api()
    created = api.create(
        _code(PROJECT, values=[_value("x", "X", colour=" #ff8800 "), _value("y", "Y")]),
        auth_context=_auth(),
    )
    assert created["code"]["values"][0]["colour"] == "#FF8800"
    assert api.get(PROJECT, "PHASE", auth_context=_auth())["code"]["values"][0]["colour"] == "#FF8800"
    listed = api.list(PROJECT, auth_context=_auth())
    assert listed[0]["code"]["values"][0]["colour"] == "#FF8800"
    # The untouched sibling still answers the default, so a partly-filled list cannot be mistaken
    # for a partly-stored record.
    assert listed[0]["code"]["values"][1]["colour"] == "#0000FF"
    assert _payload_rows(connection, "PHASE")[0][:2] == ["x", "X"]


def test_white_is_a_stored_colour_because_a_removal_is_an_answer():
    """p. 147: "To remove color from an activity code value ... assign the color white."

    White is not absence. An operator who took the colour off has to see it still off after a
    reload, and whoever reads the row next has to be able to tell "removed" from "never set" - which
    the record cannot do if the removal is stored as a missing field.
    """

    api, connection = _api()
    api.create(_code(PROJECT, values=[_value("x", "X", colour="#FF8800")]), auth_context=_auth())
    edited = api.update(
        _code(PROJECT, values=[_value("x", "X", colour=CODE_VALUE_COLOUR_REMOVED)]),
        auth_context=_auth(),
    )
    assert edited["code"]["values"][0]["colour"] == "#FFFFFF"
    assert _payload_rows(connection, "PHASE")[0][3] == "#FFFFFF"
    # And it stays white through a read, which is the part an absence model gets wrong.
    assert api.get(PROJECT, "PHASE", auth_context=_auth())["code"]["values"][0]["colour"] == "#FFFFFF"


def test_a_colour_that_is_not_a_hex_triplet_is_refused_at_the_record():
    """Help's Color dialog box returns a colour, so a word is not a value the record may hold.

    The refusal happens when the value is built, before any SQL: a window that painted "blue" from a
    stored "blue" would show the right thing and hold the wrong one, and a three-digit short form
    would read back as a different colour depending on who parsed it.
    """

    for rejected in ("blue", "#FFF", "12345", "#GGGGGG", 5, ("x",)):
        with pytest.raises(P6CodePersistenceError, match="INVALID_COLOUR"):
            _value("x", "X", colour=rejected)
    api, connection = _api()
    with pytest.raises(P6CodePersistenceError, match="INVALID_COLOUR"):
        api.create(_code(PROJECT, values=[_value("x", "X", colour="magenta")]), auth_context=_auth())
    assert _rows(connection, "PHASE") == []


def test_normalise_value_colour_answers_a_colour_for_everything_it_accepts():
    """The one function three write paths and one read path share, pinned input by input."""

    assert normalise_value_colour(None) == CODE_VALUE_COLOUR_DEFAULT
    assert normalise_value_colour("") == CODE_VALUE_COLOUR_DEFAULT
    assert normalise_value_colour("   ") == CODE_VALUE_COLOUR_DEFAULT
    assert normalise_value_colour("#0a1B2c") == "#0A1B2C"
    assert normalise_value_colour("#FFFFFF") == CODE_VALUE_COLOUR_REMOVED


def test_a_row_written_before_the_field_existed_reads_blue_and_stays_idempotent():
    """The legacy row is the reason the default sits on the field rather than in a write path.

    Rows written by ADM-004p and earlier hold three-item values. Read them back with no colour and
    the same row re-saved through `create` answers IMMUTABLE_CODE_DEFINITION, because the payload
    gains a fourth item: an untouched re-save of an untouched row refuses. That is the failure the
    first draft of this unit hit inside ADM-004p's own suite. Reading the default instead makes the
    re-save agree with the record, and `_same_record` compares fields rather than bytes.
    """

    connection = sqlite3.connect(":memory:")
    repo = SQLiteP6CodeRepository(connection)
    connection.execute(
        "INSERT INTO p6_code_definition VALUES (?,?,?,?,?,?,?,?,?)",
        ("t1", "p1", 7, "PHASE", "Phase", "Activity", "PROJECT", "p1",
         json.dumps([["x", "X", None]], separators=(",", ":"))),
    )
    connection.commit()
    legacy = repo.get(PROJECT, "PHASE")
    assert legacy.values[0].colour == "#0000FF"
    api = P6CodeAPI(
        P6CodeApplicationService(repo, SQLiteTransactionManager(connection)), default_project_policy()
    )
    again = api.create(legacy, auth_context=_auth())
    assert again["code"]["values"][0]["colour"] == "#0000FF"
    assert len(_rows(connection, "PHASE")) == 1
    # An idempotent re-save changes no bytes: the refusal above was about identity, not about format.
    assert _payload_rows(connection, "PHASE") == [["x", "X", None]]
    # The first real edit is what rewrites the row into the field's own shape.
    api.update(_code(PROJECT, name="Phase Renamed", values=[_value("x", "X")]), auth_context=_auth())
    assert _payload_rows(connection, "PHASE") == [["x", "X", None, "#0000FF"]]


# ------------------------------------------------------- §2 the verb Help's Modify procedures need


def test_an_edit_renames_a_stored_code_without_adding_a_row():
    """p. 147 "Edit global activity codes" (:8102-8113), parity row 131.

    This is the sentence the unit exists for, and it carries a consequence the create path never had
    to face: "If you change an activity code, your changes apply to all activity assignments." An
    edit rewrites the one row every assignment reads, so it moves the name and leaves the row count
    alone.
    """

    api, connection = _api()
    api.create(_code(PROJECT, values=[_value("x", "X", colour="#FF8800")]), auth_context=_auth())
    edited = api.update(
        _code(PROJECT, name="Project Phase", values=[_value("x", "X", colour="#FF8800")]),
        auth_context=_auth(),
    )
    assert edited["code"]["name"] == "Project Phase"
    assert len(_rows(connection, "PHASE")) == 1
    read = api.get(PROJECT, "PHASE", auth_context=_auth())
    assert read["code"]["name"] == "Project Phase"
    # The name moved; the colour the operator had already chosen did not.
    assert read["code"]["values"][0]["colour"] == "#FF8800"


def test_an_edit_replaces_the_value_list_of_a_stored_code():
    """p. 147 "Edit global activity code values" (:8117-8128), parity row 132."""

    api, connection = _api()
    api.create(_code(PROJECT), auth_context=_auth())
    api.update(
        _code(PROJECT, values=[_value("x", "X", description="first"),
                               _value("z", "Z", colour="#00FF00")]),
        auth_context=_auth(),
    )
    stored = _payload_rows(connection, "PHASE")
    assert [item[1] for item in stored] == ["X", "Z"]
    assert stored[0][2] == "first"
    assert stored[1][3] == "#00FF00"
    # An edit is not an append: a re-statement that drops a value drops it, which is what happens
    # when a row is deleted from the window's own grid.
    assert len(api.get(PROJECT, "PHASE", auth_context=_auth())["code"]["values"]) == 2


def test_an_edit_cannot_move_a_code_between_the_fields_that_decide_where_it_lives():
    """Three of the record's fields are not editable, and the refusal names the rule by itself.

    Subject area, scope kind and scope key decide which window lists the row and whose catalogue owns
    it. No procedure in ch. 14 moves a stored code between them, and an edit that overwrote one
    quietly would move a row out of the picker that asked for it. `code_id` cannot move either - it
    is half of the key every UPDATE binds on, so the verb edits the row the path named or nothing.
    """

    api, connection = _api()
    api.create(_code(PROJECT), auth_context=_auth())
    with pytest.raises(P6CodePersistenceError, match="IMMUTABLE_CODE_IDENTITY"):
        api.update(_code(PROJECT, area="Resource"), auth_context=_auth())
    with pytest.raises(P6CodePersistenceError, match="IMMUTABLE_CODE_IDENTITY"):
        api.update(_code(PROJECT, kind="EPS", scope_key="e1"), auth_context=_auth())
    with pytest.raises(P6CodePersistenceError, match="IMMUTABLE_CODE_IDENTITY"):
        api.update(_code(PROJECT, scope_key="another-project"), auth_context=_auth())
    # Refused before the write: the row is exactly what the create left it.
    assert _payload_rows(connection, "PHASE") == [
        ["x", "X", None, "#0000FF"], ["y", "Y", None, "#0000FF"]
    ]
    assert api.get(PROJECT, "PHASE", auth_context=_auth())["code"]["subject_area"] == "Activity"


def test_an_edit_of_a_row_that_is_not_there_says_so_instead_of_creating_it():
    """The refusal that keeps PUT from being a second, quieter create."""

    api, connection = _api()
    with pytest.raises(P6CodePersistenceError, match="CODE_DEFINITION_NOT_FOUND"):
        api.update(_code(PROJECT), auth_context=_auth())
    assert _rows(connection, "PHASE") == []


def test_an_edit_at_a_revision_that_is_no_longer_current_refuses_before_writing():
    """A row two windows have open: the second answer must not overwrite the first.

    The revision is compared and never written, so the edited row still belongs to the revision that
    owns it. It is the same rule `upsert` applies, reached through the read that precedes the UPDATE
    instead of the one that follows an INSERT.
    """

    api, connection = _api()
    api.create(_code(PROJECT), auth_context=_auth())
    with pytest.raises(P6CodePersistenceError, match="REVISION_CONFLICT"):
        api.update(_code(BackendScope("t1", "p1", 8), name="Overwritten"), auth_context=_auth())
    assert api.get(PROJECT, "PHASE", auth_context=_auth())["code"]["name"] == "Phase"
    assert _rows(connection, "PHASE") == [("t1", "p1", 7, "PROJECT")]


def test_an_edit_is_a_write_and_a_read_only_role_cannot_do_it():
    """The same PROJECT_WRITE a create asks for: an edit is a write to the same record."""

    api, connection = _api()
    api.create(_code(PROJECT), auth_context=_auth())
    with pytest.raises(AuthorizationError, match="authorization denied"):
        api.update(_code(PROJECT, name="Renamed"), auth_context=_auth(roles=frozenset({"viewer"})))
    assert _stored_name(connection, "PHASE") == "Phase"


# --------------------------------------------- §3 which of create()'s ceilings an edit carries over


def test_editing_a_code_does_not_consume_a_second_place_under_the_count_ceiling():
    """G57535-02 p. 566: "Maximum activity codes per project ... Valid values are 0-500."

    The tab counts codes, and an edit changes one that exists. Carrying create()'s count check over
    would make the last permitted code uneditable - a sentence Help does not write and a measurement
    the field does not take.
    """

    api, connection = _api(limits=DataLimits(activity_codes_per_project=1))
    api.create(_code(PROJECT, "ONE"), auth_context=_auth())
    with pytest.raises(P6DataLimitError, match="ACTIVITY_CODE_COUNT_LIMIT_REACHED"):
        api.create(_code(PROJECT, "TWO"), auth_context=_auth())
    edited = api.update(_code(PROJECT, "ONE", name="Renamed"), auth_context=_auth())
    assert edited["code"]["name"] == "Renamed"
    assert _rows(connection, "ONE") == [("t1", "p1", 7, "PROJECT")]


def test_an_edit_measures_the_tree_ceiling_on_the_values_it_writes():
    """G57530-01 ch. 14 pp. 44-45 bounds the levels an activity code tree may reach.

    The bound runs again on the values being written rather than being skipped because the row
    already exists: a code that starts flat and gains "a-b-c" has grown past the stored field, and it
    is the same field a create is measured against. The General tab is given a separator because
    without one every value is level 1 - the same "an unset tab moves nothing" reading ADM-004d
    documented.
    """

    limits = DataLimits(activity_code_levels=2)
    settings = GeneralSettings(code_separator="-")
    api, connection = _api(limits=limits, settings=settings)
    flat = [_value("a", "a"), _value("a-b", "a-b")]
    api.create(_code(PROJECT, values=flat), auth_context=_auth())
    with pytest.raises(P6DataLimitError, match="ACTIVITY_CODE_LEVEL_LIMIT_REACHED"):
        api.update(_code(PROJECT, values=[*flat, _value("a-b-c", "a-b-c")]), auth_context=_auth())
    assert [item[1] for item in _payload_rows(connection, "PHASE")] == ["a", "a-b"]
    # A list that still fits writes, so the refusal above is the ceiling and not the verb.
    ok = api.update(_code(PROJECT, values=flat), auth_context=_auth())
    assert [item["value"] for item in ok["code"]["values"]] == ["a", "a-b"]


def test_the_platform_owner_exemption_covers_an_edit_as_it_covers_a_create():
    """D-44: the owner account is exempt from the tab's ceilings, on every path that reads them.

    The exemption lives inside DataLimits, so an edit inherits it by asking the same question. A
    second copy of the rule next to the check is how an exemption ends up applying to one verb and
    not another.
    """

    limits = DataLimits(activity_code_levels=1)
    settings = GeneralSettings(code_separator="-")
    api, connection = _api(limits=limits, settings=settings)
    api.create(_code(PROJECT, values=[_value("a", "a")]), auth_context=_auth())
    edited = api.update(
        _code(PROJECT, values=[_value("a", "a"), _value("a-b", "a-b")]),
        auth_context=_auth(roles=frozenset({"global_admin"})),
    )
    assert [item["value"] for item in edited["code"]["values"]] == ["a", "a-b"]
    assert [item[1] for item in _payload_rows(connection, "PHASE")] == ["a", "a-b"]


# -------------------------------------------------- §4 the catalogue row Help's page titles are about


def test_an_edited_catalogue_row_is_the_row_another_project_reads():
    """Parity rows 131/132/133 for a Global code: the edit lands on the tenant's row, not a copy.

    The window is Enterprise > Activity Codes, so there is one record to edit. Project p2 never
    appears in the write; it is the evidence that the write went to the catalogue.
    """

    api, connection = _api()
    api.create_global(
        _code(CATALOGUE, values=[_value("x", "X", colour="#FF8800")]),
        project_scope=BackendScope("t1", "p1", 2), auth_context=_auth(),
    )
    edited = api.update_global(
        _code(CATALOGUE, name="Project Phase",
              values=[_value("x", "X", colour=CODE_VALUE_COLOUR_REMOVED)]),
        project_scope=BackendScope("t1", "p2", 5), auth_context=_auth(),
    )
    assert edited["code"]["name"] == "Project Phase"
    assert edited["code"]["values"][0]["colour"] == "#FFFFFF"
    assert edited["scope"]["project_id"] == GLOBAL_CATALOGUE_PROJECT_ID
    assert _rows(connection, "PHASE") == [
        ("t1", GLOBAL_CATALOGUE_PROJECT_ID, GLOBAL_CATALOGUE_REVISION, GLOBAL_SCOPE_KIND)
    ]
    listed = api.list(BackendScope("t1", "p2", 5), auth_context=_auth(project="p2"))
    assert listed[0]["code"]["name"] == "Project Phase"
    assert listed[0]["code"]["values"][0]["colour"] == "#FFFFFF"
    # The shared row keeps the revision the catalogue is filed at: an edit does not move it.
    assert listed[0]["scope"]["project_revision"] == GLOBAL_CATALOGUE_REVISION


def test_a_catalogue_edit_refuses_a_project_row_and_another_tenants_catalogue():
    """The two scope refusals ADM-004p lists for the create, repeated for the edit.

    A row is either the tenant's or the project's, and which one decides whose revision, whose
    ceiling and whose privilege box apply. The sentinel is exempted in a separate check rather than
    inside `_require_scope`, so an edit cannot reach across a tenant by forgetting to ask.
    """

    api, connection = _api()
    with pytest.raises(P6CodePersistenceError, match="GLOBAL_CATALOGUE_SCOPE_MISMATCH"):
        api.update_global(
            _code(PROJECT), project_scope=BackendScope("t1", "p1", 2), auth_context=_auth()
        )
    api.create_global(_code(CATALOGUE), project_scope=BackendScope("t1", "p1", 2), auth_context=_auth())
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        api.update_global(
            _code(CATALOGUE, name="Stolen"),
            project_scope=BackendScope("t2", "p1", 2), auth_context=_auth(tenant="t2"),
        )
    assert api.service.read_global("t1", "PHASE").name == "Phase"
    assert len(_rows(connection, "PHASE")) == 1


# ------------------------------------------------------- §5 the route: the verb and the refusals


def _put_body(code_id="PHASE", **over):
    body = {
        "code_id": code_id,
        "name": code_id.title(),
        "subject_area": "Activity",
        "scope_kind": "PROJECT",
        "scope_key": "p1",
        "values": [{"value_id": "x", "value": "X", "colour": "#FF8800"}],
    }
    body.update(over)
    return body


def _project_body(code_id="OWN", **over):
    body = _global_body(code_id, scope_kind="PROJECT", scope_key="p1")
    body.update(over)
    return body


class _DenyGlobalEdit(_StubAdministration):
    """The matrix a real profile is: it grants the create and refuses only the box this unit costs."""

    def mutation_gate(self, auth, *, route):
        self.route_keys.append(None if route is None else route.key)
        if route is not None and route.key == "global.edit_global_activity_codes":
            return GateDecision(allowed=False, reason="profile-denied", route=route)
        return GateDecision(allowed=True, reason="allowed", route=route)


def test_the_route_answers_a_put_on_a_code_path_with_the_edited_row():
    """The before-state this branch removes: ADM-004p's walk got 404 ROUTE_NOT_FOUND for PUT."""

    routes, connection, _ = _routes()
    status, created = _call(routes, "POST", "/api/projects/p1/p6/codes", _project_body())
    assert status == 200, created
    status, edited = _call(
        routes, "PUT", "/api/projects/p1/p6/codes/OWN", _put_body("OWN", name="Owned Phase")
    )
    assert status == 200, edited
    assert edited["code"]["name"] == "Owned Phase"
    assert edited["code"]["values"][0]["colour"] == "#FF8800"
    assert len(_rows(connection, "OWN")) == 1
    status, read = _call(routes, "GET", "/api/projects/p1/p6/codes/OWN")
    assert status == 200, read
    assert read["code"]["values"][0]["colour"] == "#FF8800"


def test_the_route_refuses_a_body_that_names_another_row_than_the_path_does():
    """The path already chose the record; picking between two answers writes the wrong one."""

    routes, connection, _ = _routes()
    _call(routes, "POST", "/api/projects/p1/p6/codes", _project_body())
    status, payload = _call(
        routes, "PUT", "/api/projects/p1/p6/codes/OWN", _put_body("OTHER", name="Misplaced")
    )
    assert status == 400, payload
    assert payload["code"] == "P6_CODE_REQUEST_INVALID"
    assert len(_rows(connection, "OWN")) == 1
    assert _stored_name(connection, "OWN") == "Own"


def test_the_route_keeps_the_name_of_the_refusal_it_received():
    """A 404, a 409 and a 400, each answerable from the code the window got back.

    An edit refused because the operator moved a code between subject areas and an edit refused
    because a colour is not a colour are different sentences, and a window that reads "invalid
    request" for both cannot say which one happened. A REVISION_CONFLICT is proven at the API level
    above: this route builds its scope from the opened project's current revision, so a stale edit
    is not reachable through HTTP without a second session, and this unit does not invent a way to
    fake one.
    """

    routes, connection, _ = _routes()
    _call(routes, "POST", "/api/projects/p1/p6/codes", _project_body())

    status, payload = _call(routes, "PUT", "/api/projects/p1/p6/codes/MISSING", _put_body("MISSING"))
    assert status == 404, payload
    assert payload["code"] == "P6_CODE_NOT_FOUND"
    assert payload["message_key"] == "error.p6.code.not_found"

    status, payload = _call(
        routes, "PUT", "/api/projects/p1/p6/codes/OWN", _put_body("OWN", subject_area="Resource")
    )
    assert status == 409, payload
    assert payload["code"] == "IMMUTABLE_CODE_IDENTITY"
    assert payload["message_key"] == "error.p6.code.edit_conflict"
    assert payload["details"]["reason"] == "IMMUTABLE_CODE_IDENTITY"

    status, payload = _call(
        routes, "PUT", "/api/projects/p1/p6/codes/OWN",
        _put_body("OWN", values=[{"value_id": "x", "value": "X", "colour": "magenta"}]),
    )
    assert status == 400, payload
    assert payload["code"] == "INVALID_COLOUR"
    assert _stored_name(connection, "OWN") == "Own"
    assert _payload_rows(connection, "OWN")[0][3] == "#0000FF"


def test_a_global_put_is_costed_at_the_edit_global_activity_codes_box():
    """G57530-01 ch. 8 p. 63 names the box, and the new verb has to be asked of it.

    The gate-level fact is booked in test_privilege_gates_v26.py:259-260; what these legs add is the
    shipped pipeline, which is where a PUT that skipped the diversion would lose the box for a
    profile that holds it. An unlabelled PUT keeps the project box, so the diversion moves Global
    rows and nothing else, and a profile without the box is refused before the row is read.
    """

    path = "/api/projects/p1/p6/codes/PHASE"
    route = route_privilege("PUT", path, b'{"scope_kind": "GLOBAL"}', project_id="p1")
    assert route is not None and route.key == "global.edit_global_activity_codes"
    project_route = route_privilege("PUT", path, b'{"scope_kind": "PROJECT"}', project_id="p1")
    assert project_route is not None and project_route.key == "project.add_project_activity_codes"

    denied = _DenyGlobalEdit()
    routes, connection, _ = _routes(administration=denied)
    status, created = _call(routes, "POST", "/api/projects/p1/p6/codes", _global_body())
    assert status == 200, created
    status, payload = _call(routes, "PUT", path, _global_body(name="Renamed"))
    assert status == 403, payload
    assert payload["code"] == PRIVILEGE_DENIED
    assert payload["details"]["privilege"] == "global.edit_global_activity_codes"
    assert payload["details"]["help_page"] == 63
    assert _stored_name(connection, "PHASE", project_id=GLOBAL_CATALOGUE_PROJECT_ID) == "Phase"
    # A mutation asks the matrix twice - once at the gate, once where the bridge builds the context -
    # and a refused PUT asks once, because the gate answers before that context is ever built.
    assert denied.route_keys == [
        "global.add_global_activity_codes"] * 2 + ["global.edit_global_activity_codes"]

    granted = _StubAdministration(mutation=GateDecision(allowed=True, reason="profile-granted"))
    routes, connection, _ = _routes(roles=frozenset({"viewer"}), administration=granted)
    status, created = _call(routes, "POST", "/api/projects/p1/p6/codes", _global_body())
    assert status == 200, created
    status, payload = _call(routes, "PUT", path, _global_body(name="Renamed"))
    assert status == 200, payload
    assert payload["code"]["name"] == "Renamed"
    assert granted.route_keys == [
        "global.add_global_activity_codes"] * 2 + ["global.edit_global_activity_codes"] * 2
    assert _stored_name(connection, "PHASE", project_id=GLOBAL_CATALOGUE_PROJECT_ID) == "Renamed"
