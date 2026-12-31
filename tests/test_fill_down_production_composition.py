"""Fill Down over the *composed* production application - the seam the 501 never reached.

K033's referral is Help's own sentence for the command: "To copy text from one row to successive rows
within a column, select the row containing the text you want to copy and the rows you want to copy the
text to, then choose Edit, Fill Down"
(``docs/reference/help/engineering-v26/pages.txt:1849-1851``, restated at 1875-1876 and worked as one
name copied from A1350 to A1840/A1850 at 1863-1864). On main the row menu's command could not be
served at all: ``tests/test_fill_down_routes.py`` records what the old family measured -
``owns`` required a prefix the dispatcher never hands an additively mounted family, so the canonical
path fell through and line 4 logged the served answer as ``404`` with a non-house envelope (F-14) -
against a scope invented as ``("default", "default", 1)`` and a ``return 501`` placed where no
``except`` could reach it.

This file is the composition half of that repair, and it borrows the harness
``tests/test_dissolve_production_composition.py`` already builds rather than restating it: the same
single-connection stores (activity master, WBS, relationship register, operation store, progress
history), the same two tenants each holding a project ``P-1`` with an identical ``A``/``B``/``C``
chain, the same ``_DenyBoxes`` standing in for the Admin > Project matrix, and
``build_project_lifecycle_wsgi_app`` itself. Cross-importing a composed harness is this suite's habit
for a second family on one app (``test_drift_settlement_routes_composition.py:42``,
``test_project_checker_production_composition.py:34``), and here it is also the point: dissolve and
fill down are mounted by the same lines of the same composition, on one connection, and the row that
survives one is the row the other fills.

A pass means:

* a served POST to ``/api/projects/P-1/p6/fill-down`` reaches the engine and the filled names are in
  the store when the receipt is read, in the client's own order, with the revision the store gave;
* the write lands in the session's partition and in no other tenant's identically-named rows, and a
  body naming another tenant, project or revision does not move it;
* the Engineering module switch refuses before the project is opened, and a profile without
  "Add/Edit Activities Except Relationships" (G57530-01 Ch.8, v26 p.492) refuses before a row is read
  for writing - with the table itself naming no box for this route, so the companion ask is the only
  gate;
* a read-only role, a stale row, a missing target row and a column outside the documented set each
  leave every name exactly as they found it;
* the family is absent - not half-wired, and not a 501 - when the boundary provably sits on a second
  connection, and a row literally named ``fill-down`` is still a row.
"""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from decimal import Decimal

from construction_pm.application.project_lifecycle import AuthenticatedSession
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.privilege_gates import MODULE_DENIED, PRIVILEGE_DENIED

# The composed app, its stores and its two mirrored tenants - the dissolve unit's harness, reused so
# the two families are measured against one application rather than two look-alikes.
from test_dissolve_production_composition import (
    FOREIGN,
    FOREIGN_TENANT,
    NOW,
    PROJECT,
    REVISION,
    SCOPE,
    TENANT,
    _DenyBoxes,
    _app,
    _call,
    _fixture,
)

#: The path line 4 measured as a 404, now the command's own. Deliberately not
#: ``/p6/activities/fill-down``: that shape is also a read of one activity whose id is literally
#: ``fill-down``, and a family consulted before the lifecycle router must not shadow a row.
FILL_DOWN_PATH = f"/api/projects/{PROJECT}/p6/fill-down"
BOX_EDIT = "project.add_edit_activities_except_relationships"
NAMES = {"A": "activity A", "B": "activity B", "C": "activity C"}


def _names(fixture, scope=SCOPE) -> dict[str, str]:
    return {row.activity_id: row.name for row in fixture["activities"].list(scope)}


def _fill(app, *, cookies="cp_session=s1", query="", **body):
    payload = {
        "source_activity_id": body.pop("source", "A"),
        "field": body.pop("field", "name"),
        "targets": [
            {"activity_id": activity_id, "expected_revision": revision}
            for activity_id, revision in body.pop("targets", (("B", 1), ("C", 1)))
        ],
        **body,
    }
    return _call(
        app, "POST", FILL_DOWN_PATH, body=payload, query=query, cookies=cookies
    )


# ---------------------------------------------------------------- the command


def test_a_served_post_fills_the_column_and_the_store_holds_the_written_names():
    """Help's acceptance leg: the first selected row's value reaches the rows listed after it."""

    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, receipt = _fill(app)
        assert status == "200 OK", receipt
        assert receipt["kind"] == "activity_fill_down"
        assert receipt["contract_version"] == "p6-activity-fill-down.v1"
        assert receipt["source_activity_id"] == "A"
        assert receipt["field"] == "name"
        # The client's order is the fill's order, and the source is never reported as written.
        assert receipt["target_activity_ids"] == ["B", "C"]
        assert receipt["cells"] == [
            {"activity_id": "B", "record_revision": 2},
            {"activity_id": "C", "record_revision": 2},
        ]
        # The revision the receipt reports is the partition the write ran at, which the next request
        # can reproduce - not an increment no reader can re-derive.
        assert receipt["project_revision"] == REVISION

        assert _names(fixture) == {"A": "activity A", "B": "activity A", "C": "activity A"}
        written = fixture["activities"].get(SCOPE, "B")
        assert written is not None and written.record_revision == 2
        # Only the named column moved: the fill is a copy, not a re-create of the row.
        assert written.duration_value == Decimal("5")
        assert written.wbs_id == "W-ROOT"
        assert fixture["activities"].get(SCOPE, "A").record_revision == 1

        assert [event["action"] for event in audits] == ["activity.fill_down"]
        assert audits[0]["tenant_id"] == TENANT
        assert audits[0]["project_id"] == PROJECT
        assert audits[0]["actor_user_id"] == "witness"
        assert audits[0]["entity_kind"] == "activity_fill_down"
        assert audits[0]["entity_id"] == "A"
        assert audits[0]["detail"] == {
            "field": "name",
            "targets": 2,
            "project_revision": REVISION,
        }
    finally:
        fixture["connection"].close()


def test_the_fill_moves_the_session_s_partition_and_no_other_tenant_s_rows():
    """T-2 holds the same project id and the same three ids, so a wrong scope would still find rows.

    The old route could not fail this leg by accident: it wrote to ``("default", "default", 1)``, a
    tenant this store has never heard of. Taking the scope from the session is what makes the mirror
    worth having.
    """

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        before_foreign = _names(fixture, FOREIGN)
        status, receipt = _fill(app)
        assert status == "200 OK", receipt
        assert before_foreign == NAMES
        assert _names(fixture, FOREIGN) == NAMES, "a fill on one tenant rewrote another's rows"
        for activity_id in ("B", "C"):
            assert fixture["activities"].get(SCOPE, activity_id).scope.tenant_id == TENANT
            assert fixture["activities"].get(FOREIGN, activity_id).record_revision == 1
    finally:
        fixture["connection"].close()


def test_a_session_of_another_tenant_fills_that_tenant_s_rows_and_not_this_one_s():
    fixture = _fixture()
    app, _ = _app(
        fixture,
        session=AuthenticatedSession(
            "s2", "intruder", FOREIGN_TENANT, frozenset({"project_admin"}), NOW + timedelta(hours=1)
        ),
    )
    try:
        status, receipt = _fill(app, cookies="cp_session=s2")
        assert status == "200 OK", receipt
        assert _names(fixture, FOREIGN) == {
            "A": "activity A",
            "B": "activity A",
            "C": "activity A",
        }
        assert _names(fixture, SCOPE) == NAMES
    finally:
        fixture["connection"].close()


def test_a_body_that_names_another_tenant_or_revision_cannot_move_the_fill():
    """Scope comes from the cookie; the body's opinions about it are not read at all."""

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, receipt = _fill(
            app,
            tenant_id=FOREIGN_TENANT,
            project_id="OTHER",
            project_revision=99,
            source="A",
        )
        assert status == "200 OK", receipt
        assert receipt["project_revision"] == REVISION
        assert _names(fixture) == {"A": "activity A", "B": "activity A", "C": "activity A"}
        assert _names(fixture, FOREIGN) == NAMES
    finally:
        fixture["connection"].close()


# ------------------------------------------------------- refusals write nothing


def test_a_stale_row_refuses_the_whole_fill_and_leaves_every_name_as_it_was():
    """The atomicity the builder insists on, measured on the composed app.

    ``B`` moved while the dialog was open. A fill that wrote ``C`` on the way to discovering that
    would leave a half-filled column and a 409 nobody can repair, so the engine checks every listed
    row before the first write and the boundary would undo it anyway.
    """

    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        row = fixture["activities"].get(SCOPE, "B")
        fixture["activities"].save(row, expected_revision=1)
        status, refusal = _fill(app)
        assert status == "409 Conflict", refusal
        assert refusal["code"] == "P6_ACTIVITY_FILL_DOWN_REVISION_CONFLICT"
        assert refusal["message_key"] == "error.fill_down.revision_conflict"
        assert refusal["retryable"] is False
        assert refusal["details"]["detail"]["activity_id"] == "B"
        assert _names(fixture) == NAMES
        assert [event["action"] for event in audits] == ["activity.fill_down.refused"]
        assert audits[0]["detail"] == {
            "detail": {"activity_id": "B", "expected": 1, "stored": 2}
        }
    finally:
        fixture["connection"].close()


def test_a_replayed_fill_is_refused_by_the_revisions_it_states():
    """No idempotency key is consulted because nothing in the store could hold one.

    The guard is the per-row revision: the second request states revisions the first superseded, so
    it cannot fill the column twice, and the names the first fill wrote survive untouched.
    """

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, receipt = _fill(app)
        assert status == "200 OK", receipt
        status, replay = _fill(app)
        assert status == "409 Conflict", replay
        assert replay["code"] == "P6_ACTIVITY_FILL_DOWN_REVISION_CONFLICT"
        assert _names(fixture) == {"A": "activity A", "B": "activity A", "C": "activity A"}
        assert fixture["activities"].get(SCOPE, "B").record_revision == 2
    finally:
        fixture["connection"].close()


def test_a_column_outside_the_documented_set_writes_nothing_and_needs_no_security_row():
    """Help limits the command to table display columns; a column outside them is refused by code."""

    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, refusal = _fill(app, field="activity_id")
        assert status == "422 Unprocessable Entity", refusal
        assert refusal["code"] == "P6_ACTIVITY_FILL_DOWN_FIELD_NOT_WRITABLE"
        assert refusal["details"]["detail"]["field"] == "activity_id"
        assert "name" in refusal["details"]["detail"]["fillable"]
        assert _names(fixture) == NAMES
        # A request-shape refusal is not an attempt on the schedule, so it earns no security row.
        assert audits == []
    finally:
        fixture["connection"].close()


def test_a_target_that_is_not_in_the_table_refuses_the_fill_and_names_the_row():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, refusal = _fill(app, targets=(("B", 1), ("GHOST", 1)))
        assert status == "404 Not Found", refusal
        assert refusal["code"] == "P6_ACTIVITY_NOT_FOUND"
        assert refusal["message_key"] == "error.p6.activity_not_found"
        assert refusal["details"]["detail"] == {"activity_id": "GHOST", "role": "target"}
        assert _names(fixture) == NAMES
        # Unlike a dissolve of one named row, an id that does not exist gets a trail: the request
        # claims it just read N rows, so a phantom is either a stale grid or somebody enumerating.
        assert [event["action"] for event in audits] == ["activity.fill_down.refused"]
    finally:
        fixture["connection"].close()


def test_a_source_that_is_not_in_the_table_is_a_404_and_says_nothing_about_the_project():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, refusal = _fill(app, source="NOPE")
        assert status == "404 Not Found", refusal
        assert refusal["code"] == "P6_ACTIVITY_NOT_FOUND"
        assert refusal["details"]["detail"]["role"] == "source"
        assert PROJECT not in refusal["message_key"]
        assert _names(fixture) == NAMES
    finally:
        fixture["connection"].close()


def test_a_query_string_on_the_command_does_not_move_it_out_of_the_family():
    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, receipt = _fill(app, query="confirm=1")
        assert status == "200 OK", receipt
        assert _names(fixture) == {"A": "activity A", "B": "activity A", "C": "activity A"}
    finally:
        fixture["connection"].close()


# ------------------------------------------------------------------- the gates


def test_the_module_switch_off_refuses_before_the_project_is_opened():
    """No Engineering module means no read of the schedule at all, and a security row with no project.

    This is the leg the dissolve review asked for (line 6, ``module_gate``): a route that answers the
    gate after opening the project would leak that the project exists to an account the administrator
    switched out of the module.
    """

    fixture = _fixture()
    administration = _DenyBoxes(deny=(), module_allowed=False)
    app, audits = _app(fixture, administration_api=administration)
    try:
        status, refusal = _fill(app)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == MODULE_DENIED  # the platform's wire string, privilege_gates.py:112
        assert refusal["message_key"] == "error.module.denied"
        assert administration.routes == [], "the privilege matrix was asked after the module door"
        assert _names(fixture) == NAMES
        assert [event["action"] for event in audits] == ["module.denied"]
        assert audits[0]["project_id"] is None
        assert audits[0]["entity_kind"] == "security"
    finally:
        fixture["connection"].close()


def test_the_edit_box_decides_inside_the_composed_application():
    """The route table names no box for this command, so the companion ask is the whole gate.

    :func``route_privilege`` matches a namespace and no ``GATE_RULES`` rule carries ``fill-down``; the
    family therefore asks the catalogue for "Add/Edit Activities Except Relationships", the box the
    reference product charges for editing activity table cells. The exact one-route list is what says
    so: an entry added to the table later would show up in front of it.
    """

    fixture = _fixture()
    administration = _DenyBoxes(deny=(BOX_EDIT,))
    app, audits = _app(fixture, administration_api=administration)
    try:
        status, refusal = _fill(app)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == PRIVILEGE_DENIED
        assert refusal["details"]["privilege"] == BOX_EDIT
        assert refusal["details"]["privilege_label"] == "Add/Edit Activities Except Relationships"
        assert refusal["details"]["route"] == "POST /api/projects/<id>/p6/fill-down"
        assert [route.key for route in administration.routes] == [BOX_EDIT]
        assert _names(fixture) == NAMES
        assert [event["action"] for event in audits] == ["privilege.denied"]
        assert audits[0]["entity_kind"] == "security"
        assert audits[0]["entity_id"] == BOX_EDIT
    finally:
        fixture["connection"].close()


def test_the_box_is_asked_after_the_project_and_before_the_first_read():
    """The gate's order, stated as a fact the route holds rather than as a hope.

    A profile that is granted the box gets its fill; the same matrix with the box off gets the 403
    above. Nothing about the schedule is examined on the refusing side, which is why the rows are
    still named the way the seed named them.
    """

    fixture = _fixture()
    administration = _DenyBoxes(deny=())
    app, audits = _app(fixture, administration_api=administration)
    try:
        status, receipt = _fill(app)
        assert status == "200 OK", receipt
        assert [route.key for route in administration.routes] == [BOX_EDIT]
        assert _names(fixture) == {"A": "activity A", "B": "activity A", "C": "activity A"}
        assert [event["action"] for event in audits] == ["activity.fill_down"]
    finally:
        fixture["connection"].close()


def test_a_reader_cannot_fill_and_nothing_is_written():
    """The deployment's own role policy answers here: no administration matrix involved."""

    fixture = _fixture()
    app, audits = _app(fixture, roles=frozenset({"viewer"}))
    try:
        status, refusal = _fill(app)
        assert status == "403 Forbidden", refusal
        assert refusal["code"] == "FILL_DOWN_NOT_AUTHORIZED"
        assert refusal["message_key"] == "error.fill_down.not_authorized"
        assert _names(fixture) == NAMES
        assert [event["action"] for event in audits] == ["activity.fill_down.denied"]
    finally:
        fixture["connection"].close()


def test_an_anonymous_request_is_answered_before_the_schedule_is_read():
    fixture = _fixture()
    app, audits = _app(fixture)
    try:
        status, refusal = _fill(app, cookies="")
        assert status == "401 Unauthorized", refusal
        assert refusal["code"] == "SESSION_REQUIRED"
        assert refusal["contract_version"] == "p6-activity-fill-down.v1"
        assert audits == []
        assert _names(fixture) == NAMES
    finally:
        fixture["connection"].close()


# ------------------------------------------------------------------ the mount


def test_the_command_path_is_not_a_resource_and_a_get_answers_405():
    """The family owns the path, so a read of it is refused rather than lost.

    Before the repair nothing here could be served on any method, because nothing owned the path the
    dispatcher hands out; 405 with the house envelope is the proof that it does now.
    """

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        for method in ("GET", "PUT", "PATCH", "DELETE"):
            status, payload = _call(app, method, FILL_DOWN_PATH)
            assert status == "405 Method Not Allowed", (method, payload)
            assert payload["code"] == "METHOD_NOT_ALLOWED", method
            assert payload["retryable"] is False
            assert payload["contract_version"] == "p6-activity-fill-down.v1"
        assert _names(fixture) == NAMES
    finally:
        fixture["connection"].close()


def test_an_activity_named_fill_down_is_still_a_row_and_not_the_command():
    """Why the path is ``/p6/fill-down`` and not ``/p6/activities/fill-down``.

    The second shape is also a read of one activity whose id is literally ``fill-down``. A family
    consulted before the lifecycle router must not swallow it, so it does not claim that path: the
    request is answered by whatever owns activities, and never with this family's contract.
    """

    fixture = _fixture()
    app, _ = _app(fixture)
    try:
        status, payload = _call(
            app,
            "POST",
            f"/api/projects/{PROJECT}/p6/activities/fill-down",
            body={"source_activity_id": "A", "field": "name", "targets": [{"activity_id": "B", "expected_revision": 1}]},
        )
        assert payload.get("contract_version") != "p6-activity-fill-down.v1", payload
        assert payload.get("code") != "NOT_IMPLEMENTED", payload
        assert _names(fixture) == NAMES
    finally:
        fixture["connection"].close()


def test_a_transaction_boundary_on_a_second_connection_mounts_no_family():
    """No route is better than a fill whose halves commit separately.

    ``build_fill_down_routes`` refuses a *proven* mismatch (``fill_down_routes.py:676-679``), mirroring
    ``dissolve_routes.py:606-609``; the deployment's own runtimes hand both stores one connection
    (``preview/runtime.py:675-676``), so this leg only has to show the refusal is a missing family and
    not the 501 this unit exists to remove.
    """

    other = sqlite3.connect(":memory:")
    fixture = _fixture()
    try:
        app, _ = _app(fixture, activity_progress_transaction_manager=SQLiteTransactionManager(other))
        status, payload = _fill(app)
        assert status == "404 Not Found", payload
        assert payload.get("code") != "NOT_IMPLEMENTED"
        assert payload.get("contract_version") != "p6-activity-fill-down.v1"
        assert _names(fixture) == NAMES
    finally:
        other.close()
        fixture["connection"].close()


def test_a_composition_without_the_activity_master_mounts_no_family():
    """The same fail-closed answer when the write door itself is absent."""

    fixture = _fixture()
    app, _ = _app(
        fixture,
        activity_master_repository=None,
        activity_progress_history_repository=None,
        activity_progress_transaction_manager=None,
    )
    try:
        status, payload = _fill(app)
        assert status == "404 Not Found", payload
        assert payload.get("code") != "NOT_IMPLEMENTED"
    finally:
        fixture["connection"].close()
