"""HTTP surface for the *Preview Changes to Project* dialog (Line 2, P4).

Help G57535-02 gives the merge one entry point: the Projects view command *Merge
Reflection into Source Project*, which opens the dialog (printed p.21-22 of 61, “If there
are any changes to merge, the system responds by displaying the Preview Changes to Project
dialog box.”, and p.112-114 of 187, “Use the Preview Changes to Project dialog box to choose
which changes made to a reflection should be merged into the source project.”). Those are the
routes under test here, served by
:class:`~construction_pm.http.scenario_routes.ScenarioHttpMiddleware` as it is mounted
by the *deployed* preview composition (:func:`open_preview_runtime`), so a pass means
the routes exist in the application the product actually runs, not only in a hand-built
stack.

What travels over HTTP in every case: the session cookie, the create/list reflection
routes (printed p.19-20 of 61 — the Create Reflection command and the source's
reflection list), the preview/apply/history call, and the refusal. The one fixture step
with no route in this package is the reflection edit — it goes through the canonical
activity repository, which is the same call the dialog's page makes on the reflection.

Invariant 1 is asserted here rather than assumed: the same merge request that a planner
is refused (403 ``SCENARIO_SUPERUSER_REQUIRED``) is granted to the platform owner
(``global_admin``) on the same reflection.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO

import pytest

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository
from construction_pm.application.authorization import AuthorizationError
from construction_pm.backend_p0.models import BackendScope
from construction_pm.importing.reference_journal import SQLiteReferenceJournal
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS,
    PREVIEW_TENANT_ID,
    DemoUser,
)

SOURCE = "preview-rps-01"

# The shared reference identity the register and the storage queries both name; the
# preview seeds the three CUBI-REF builds but never this one, so the tests below stage
# it the way the reference importer leaves it (project rows plus the registry row).
SHARED = "CUBI-DAM-001"

# The preview has no global_admin persona; the platform owner is composed here the way
# the other owner-level tests do it, because Invariant 1 is about that account.
OWNER = DemoUser(
    "scenario-owner",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)

PLANNER = next(user for user in DEMO_USERS if user.user_id == "preview-planner")


def _request(
    app,
    method: str,
    path: str,
    *,
    body: dict | None = None,
    cookie: str | None = None,
):
    raw = b"" if body is None else json.dumps(body).encode()
    route, marker, query = path.partition("?")
    environ: dict[str, object] = {
        "REQUEST_METHOD": method,
        "PATH_INFO": route,
        "QUERY_STRING": query if marker else "",
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": BytesIO(raw),
        "SERVER_NAME": "preview",
        "SERVER_PORT": "80",
        "HTTP_HOST": "preview",
        "wsgi.url_scheme": "http",
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers, exc_info=None) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), json.loads(chunks or b"{}")


@pytest.fixture(scope="module")
def runtime(tmp_path_factory: pytest.TempPathFactory):
    stack = open_preview_runtime(
        tmp_path_factory.mktemp("scenario-http") / "preview.sqlite3", reset=True
    )
    try:
        yield stack
    finally:
        stack.connection.close()


def _session(runtime, user: DemoUser) -> str:
    return runtime.sessions.create(user).session_id


def _scenario_path(reflection_id: str, tail: str = "") -> str:
    path = f"/api/projects/{reflection_id}/scenario"
    return f"{path}/{tail}" if tail else path


def _edit_activity(runtime, session_id: str, project_id: str, *, duration: str = "8") -> str:
    """One real schedule edit through the canonical activity repository.

    The scope revision comes from the project record rather than a constant: the
    preview seeds ``preview-rps-01`` at revision 7, while a reflection is written at
    whatever revision its creation produced, and the repository keys rows by it.
    """

    summary = runtime.lifecycle_api.get_project(
        session_id, project_id, now=datetime.now(timezone.utc)
    )
    activities = SQLiteActivityMasterRepository(runtime.connection)
    scope = BackendScope(PREVIEW_TENANT_ID, project_id, summary.revision)
    record = sorted(activities.list(scope), key=lambda item: item.activity_id)[0]
    activities.save(
        replace(record, duration_value=Decimal(duration)),
        expected_revision=record.record_revision,
    )
    return record.activity_id


def _reflection(
    runtime, session_id: str, *, source: str = "21", edited: str = "8"
) -> tuple[str, str]:
    """A reflection whose first activity really differs from the source.

    The source is normalised before the copy is taken, so every test sees the same
    difference whatever an earlier test merged: without this, one apply would leave the
    source at the reflection's value and the next preview would honestly report
    ``SCENARIO_NOTHING_TO_MERGE`` for reasons that have nothing to do with the route.

    Returns ``(reflection_id, activity_id)``.
    """

    activity_id = _edit_activity(runtime, session_id, SOURCE, duration=source)
    # Creation travels over the real route (p.19-20), so every merge test below also
    # exercises the create route's 201 on the deployed composition.
    status, created = _request(
        runtime.app, "POST", _scenario_path(SOURCE, "reflections"), body={}, cookie=session_id
    )
    assert status == 201, created
    reflection_id = created["scenario"]["project_id"]
    _edit_activity(runtime, session_id, reflection_id, duration=edited)
    return reflection_id, activity_id


def _seed_cost_currency(runtime, session_id: str, project_id: str) -> None:
    """Give the source one cost row so the baseline capture can detect a currency.

    The capture boundary takes its currency from the project's own cost rows and refuses
    ``BASELINE_CAPTURE_CURRENCY_REQUIRED`` when there are none (that module's documented
    rule), and the preview's seeded project carries no assignments. Seeding one through
    :class:`~construction_pm.p6_resource_assignment_repository.SQLiteP6ResourceAssignmentRepository`
    is what the product's Costs page would have written, so the *Prior to merging* copy is
    proven against the real capture service instead of a stand-in.
    """

    summary = runtime.lifecycle_api.get_project(
        session_id, project_id, now=datetime.now(timezone.utc)
    )
    scope = BackendScope(PREVIEW_TENANT_ID, project_id, summary.revision)
    activity_id = sorted(
        SQLiteActivityMasterRepository(runtime.connection).list(scope),
        key=lambda item: item.activity_id,
    )[0].activity_id
    SQLiteP6ResourceAssignmentRepository(runtime.connection).upsert(
        P6ResourceAssignment(
            scope=scope,
            assignment_id="SCO-MERGE-COST",
            activity_id=activity_id,
            resource_id="RPS-CIVIL-CREW",
            planned_cost=Decimal("1200.00"),
            currency="USD",
            unit="crew-day",
        )
    )


def _duration(runtime, project_id: str, activity_id: str) -> Decimal:
    row = runtime.connection.execute(
        "SELECT duration_value FROM activity_master WHERE tenant_id=? AND project_id=?"
        " AND activity_id=?",
        (PREVIEW_TENANT_ID, project_id, activity_id),
    ).fetchone()
    return Decimal(str(row[0]))


def _baseline_names(runtime, project_id: str) -> list[str]:
    return [
        str(row[0])
        for row in runtime.connection.execute(
            "SELECT name FROM p6_baseline WHERE tenant_id=? AND project_id=?",
            (PREVIEW_TENANT_ID, project_id),
        ).fetchall()
    ]


def test_the_scenario_read_route_names_the_source_link(runtime) -> None:
    """The dialog labels two projects; p.24 hides the command unless the link exists."""

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)
    status, body = _request(
        runtime.app, "GET", _scenario_path(reflection_id), cookie=owner
    )
    assert status == 200, body
    assert body["kind"] == "scenario_reflection", body
    assert body["scenario"]["source_project_id"] == SOURCE, body
    assert body["scenario"]["status"] == "open", body

    status, body = _request(runtime.app, "GET", _scenario_path(SOURCE), cookie=owner)
    assert status == 404, body
    assert body["code"] == "SCENARIO_NOT_A_REFLECTION", body


def test_the_workbench_studio_table_agrees_with_the_served_scenario_route(runtime) -> None:
    """The studio tab may only claim a scenario service this same app answers.

    The table drives what the Workbench renders, so a status that does not follow
    the composed ``ScenarioService`` either hides a capability the deployment has or
    advertises one it cannot serve. Both halves are read from one runtime here.
    """

    owner = _session(runtime, OWNER)
    status, context = _request(
        runtime.app, "GET", f"/api/projects/{SOURCE}/workbench/context", cookie=owner
    )
    assert status == 200, context
    studio = next(
        item for item in context["studios"] if item["id"] == "schedule-scenario"
    )
    assert studio["status"] == "PARTIAL", studio
    assert studio["can_open"] is True, studio
    # PARTIAL is the honest ceiling: the reflection and merge controls belong to the
    # schedule view's dialog, so this studio registers no execution of its own.
    assert studio["can_execute"] is False, studio
    assert "Preview Changes to Project" in studio["blocked_reason"], studio

    listed_status, listed = _request(
        runtime.app, "GET", _scenario_path(SOURCE, "reflections"), cookie=owner
    )
    assert listed_status == 200, listed


def test_the_menu_state_route_answers_both_rows_and_writes_nothing(runtime) -> None:
    """pp.24-25 (corpus 15651-15671) are about the right-click, so the register asks the
    service, not a guess.

    The route is a read: it must answer both row shapes p.25 describes, change nothing,
    and give the same bytes twice, because a menu that journalled its own refusals would
    turn opening a right-click into an event nobody asked for.
    """

    owner = _session(runtime, OWNER)
    reflection_id, activity_id = _reflection(runtime, owner)

    status, menu = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "menu-state"), cookie=owner
    )
    assert status == 200, menu
    assert menu["contract_version"] == "cubi-scenario-menu-state.v1", menu
    assert menu["kind"] == "scenario_menu_state", menu
    assert menu["project_id"] == reflection_id, menu
    assert menu["what_if_status"] is True, menu
    assert menu["has_source_link"] is True, menu
    assert menu["source_project_id"] == SOURCE, menu
    assert menu["link_status"] == "open", menu
    merge_entry = menu["merge_reflection"]
    assert merge_entry["visible"] is True and merge_entry["enabled"] is True, merge_entry
    assert merge_entry["hidden_reason"] == "", merge_entry
    assert merge_entry["blockers"] == [], merge_entry
    # The source half of the answer is the row the merge will write, named as the
    # register sees it, so a checked-out source is visible before the dialog opens.
    assert merge_entry["source"]["project_id"] == SOURCE, merge_entry
    assert merge_entry["source"]["status"] != "what_if", merge_entry
    assert "checkout_state" in merge_entry["source"], merge_entry
    assert menu["create_reflection"]["visible"] is True, menu
    assert {item["code"] for item in menu["divergences"]} == {
        "MENU_HIDE_GROUP_BAND_NODE",
        "MENU_HIDE_MULTI_PROJECT_SELECTION",
        "MENU_CREATE_EPS_NODE_SCOPE",
        "MENU_DISABLE_EXCLUSIVE_OPEN",
    }, menu["divergences"]

    # The source row's own answer: the entry is hidden there, and hidden with the reason
    # p.25 gives for a row that is not a reflection.
    status, source_menu = _request(
        runtime.app, "GET", _scenario_path(SOURCE, "menu-state"), cookie=owner
    )
    assert status == 200, source_menu
    assert source_menu["what_if_status"] is False, source_menu
    assert source_menu["has_source_link"] is False, source_menu
    assert source_menu["merge_reflection"]["visible"] is False, source_menu["merge_reflection"]
    assert (
        source_menu["merge_reflection"]["hidden_reason"] == "MENU_MERGE_HIDDEN_NOT_REFLECTION"
    ), source_menu["merge_reflection"]

    # Read-only in every sense the routes can measure: no merge was journaled, the source
    # value the reflection differs on is still the source's own, and a second call repeats
    # the first byte for byte.
    status, history = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "merge/history"), cookie=owner
    )
    assert status == 200, history
    assert history["merges"] == [], history
    assert _duration(runtime, SOURCE, activity_id) == Decimal("21"), activity_id
    status, again = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "menu-state"), cookie=owner
    )
    assert status == 200, again
    assert again == menu, "the menu answer moved between two reads, so it is not a pure read"

    # A GET-only route, and no session never reaches the service.
    status, body = _request(
        runtime.app, "POST", _scenario_path(reflection_id, "menu-state"), body={}, cookie=owner
    )
    assert status == 405, body
    assert body["code"] == "METHOD_NOT_ALLOWED", body
    status, body = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "menu-state"), cookie="not-a-session"
    )
    assert status == 401, body


def test_the_menu_state_route_agrees_with_what_the_routes_actually_do(runtime) -> None:
    """The menu may never be more permissive than the merge itself (DEC-014).

    Each claim below is checked against the write it predicts rather than against a second
    copy of the rule: the planner is told the entry is disabled and really is refused, and
    the create entry is compared with what the create route does for that same session.
    """

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)
    planner_id = f"scenario-menu-planner-{reflection_id}"
    planner_user = DemoUser(
        planner_id, PLANNER.label_en, PLANNER.label_fa, "planner", PLANNER.roles
    )
    runtime.store.add_members(PREVIEW_TENANT_ID, SOURCE, [planner_id])
    runtime.store.add_members(PREVIEW_TENANT_ID, reflection_id, [planner_id])
    planner = _session(runtime, planner_user)

    status, menu = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "menu-state"), cookie=planner
    )
    assert status == 200, menu
    entry = menu["merge_reflection"]
    assert entry["visible"] is True, entry
    assert entry["enabled"] is False, entry
    codes = {blocker["code"] for blocker in entry["blockers"]}
    assert "SCENARIO_SUPERUSER_REQUIRED" in codes, entry["blockers"]

    # The write the menu just described: refused, with the same code.
    status, refused = _request(
        runtime.app, "POST", _scenario_path(reflection_id, "merge/preview"), body={}, cookie=planner
    )
    assert status == 403, refused
    assert refused["code"] == "SCENARIO_SUPERUSER_REQUIRED", refused

    # And the create entry agrees with the create route, whichever way that goes: the menu
    # is read on the row the register would create from, and the write is attempted there.
    status, planner_source_menu = _request(
        runtime.app, "GET", _scenario_path(SOURCE, "menu-state"), cookie=planner
    )
    assert status == 200, planner_source_menu
    status, created = _request(
        runtime.app,
        "POST",
        _scenario_path(SOURCE, "reflections"),
        body={},
        cookie=planner,
    )
    assert (status == 201) is planner_source_menu["create_reflection"]["enabled"], (
        status,
        created,
        planner_source_menu["create_reflection"],
    )
    if not planner_source_menu["create_reflection"]["enabled"]:
        assert planner_source_menu["create_reflection"]["reason_code"] in {
            "MENU_CREATE_DENIED_ACCOUNT",
            "MENU_CREATE_DENIED_PRIVILEGE",
        }, planner_source_menu["create_reflection"]

    # A reflection whose merge already landed is disabled for the owner too, naming the
    # journal: measured where a merge can be taken without disturbing the source's other
    # reflections (the service suite, on a real apply) and on screen by S15, because this
    # module-scoped runtime is shared with the list-route assertions above.
    status, merged_menu = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "menu-state"), cookie=owner
    )
    assert status == 200, merged_menu
    assert merged_menu["link_status"] == "open", merged_menu
    assert merged_menu["merge_reflection"]["enabled"] is True, merged_menu["merge_reflection"]


def test_the_create_route_copies_the_source_and_the_list_route_names_it(runtime) -> None:
    """p.19-20: Create Reflection copies the schedule — “In the context menu, click
    Create Reflection.” is step 2 of it — and the source lists its reflections.

    The FAQ allows several reflections per source (p.24, “Can I have multiple reflections
    pointing to the same source project?”), so the list names every reflection the source
    still has, and the create answer reports what the copy moved.
    """

    owner = _session(runtime, OWNER)
    status, created = _request(
        runtime.app,
        "POST",
        _scenario_path(SOURCE, "reflections"),
        body={"name": "What-if North", "options": {"copy_baselines": True}},
        cookie=owner,
    )
    assert status == 201, created
    assert created["kind"] == "scenario_reflection", created
    assert created["scenario"]["source_project_id"] == SOURCE, created
    assert created["scenario"]["status"] == "open", created
    assert created["reflection"]["name"] == "What-if North", created
    # The copy report is the dialog's evidence that the schedule really moved.
    assert created["copy"]["activities"] >= 1, created["copy"]

    status, listed = _request(
        runtime.app, "GET", _scenario_path(SOURCE, "reflections"), cookie=owner
    )
    assert status == 200, listed
    assert listed["kind"] == "scenario_reflection_list", listed
    assert listed["source"]["project_id"] == SOURCE, listed
    assert all(record["status"] == "open" for record in listed["reflections"]), listed
    assert created["scenario"]["project_id"] in [
        record["project_id"] for record in listed["reflections"]
    ], listed


def test_the_copy_baselines_route_answers_the_dialog_and_writes_nothing(runtime) -> None:
    """The Copy Baselines dialog's content, served by the deployed composition.

    Help puts this dialog on the Create Reflection command (p.20 of 61, corpus 15420-15424),
    and its definition (corpus 30097-30107) is what the rows carry: the available baselines
    with the project they belong to, and the read-only Project Baseline marker. The rows are
    checked against the store the dialog reads from, so the
    route cannot answer from a second copy of the data, and the call is checked to leave
    the register alone -- a read, like menu-state and source-links.
    """

    owner = _session(runtime, OWNER)
    before = _request(runtime.app, "GET", _scenario_path(SOURCE, "reflections"), cookie=owner)

    status, body = _request(
        runtime.app, "GET", _scenario_path(SOURCE, "copy-baselines"), cookie=owner
    )
    assert status == 200, body
    assert body["contract_version"] == "cubi-scenario-copy-baselines.v1", body
    assert body["kind"] == "scenario_copy_baselines", body
    assert body["source"]["project_id"] == SOURCE, body
    assert {row["name"] for row in body["baselines"]} == set(
        _baseline_names(runtime, SOURCE)
    ), body
    assert all(row["project_name"] == body["source"]["name"] for row in body["baselines"]), body
    assert all("is_project_baseline" in row and "baseline_id" in row for row in body["baselines"])
    # The platform owner is exempt from the tab's ceiling (p6_data_limits.for_actor), so the
    # dialog the owner is shown does not bound what the owner may mark.
    assert body["max_copy"] is None, body

    after = _request(runtime.app, "GET", _scenario_path(SOURCE, "reflections"), cookie=owner)
    assert after[1]["reflections"] == before[1]["reflections"], (before, after)

    # A non-owner reads the same rows under the number the tab holds.
    planner = _session(runtime, PLANNER)
    status, planner_body = _request(
        runtime.app, "GET", _scenario_path(SOURCE, "copy-baselines"), cookie=planner
    )
    if status == 200:
        assert isinstance(planner_body["max_copy"], int) and planner_body["max_copy"] >= 1, (
            planner_body
        )
    else:
        assert status in (403, 404), status

    # The tail is a read: it is not created by POST, and it never answers without a session.
    status, refused = _request(
        runtime.app, "POST", _scenario_path(SOURCE, "copy-baselines"), body={}, cookie=owner
    )
    assert status == 405, refused
    assert refused["code"] == "METHOD_NOT_ALLOWED", refused
    status, anon = _request(runtime.app, "GET", _scenario_path(SOURCE, "copy-baselines"))
    assert status == 401, anon
    assert anon["code"] == "SESSION_REQUIRED", anon


def test_the_create_route_refuses_a_taken_id_a_bad_field_and_a_missing_project(runtime) -> None:
    """The create dialog's failure paths: a taken id, a malformed field, a foreign project."""

    owner = _session(runtime, OWNER)
    status, created = _request(
        runtime.app,
        "POST",
        _scenario_path(SOURCE, "reflections"),
        body={"reflection_project_id": "preview-rps-01-R-taken"},
        cookie=owner,
    )
    assert status == 201, created
    taken = created["scenario"]["project_id"]

    # The same explicit id cannot be taken twice: the second create collides with the
    # project the first one made.
    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(SOURCE, "reflections"),
        body={"reflection_project_id": taken},
        cookie=owner,
    )
    assert status == 409, body
    assert body["code"] == "SCENARIO_REFLECTION_ALREADY_EXISTS", body

    # The source itself can never become its own reflection (p.19: it is a copy).
    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(SOURCE, "reflections"),
        body={"reflection_project_id": SOURCE},
        cookie=owner,
    )
    assert status == 409, body
    assert body["code"] == "SCENARIO_SELF_REFERENCE", body

    # A malformed dialog field is a request problem, not a silent rename.
    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(SOURCE, "reflections"),
        body={"name": 7},
        cookie=owner,
    )
    assert status == 400, body
    assert body["code"] == "REQUEST_BODY_FIELD_INVALID", body

    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(SOURCE, "reflections"),
        body={"observer": True},
        cookie=owner,
    )
    assert status == 400, body
    assert body["code"] == "REQUEST_BODY_FIELD_UNKNOWN", body

    # An unknown project keeps the product's no-existence-leak answer (403), the same
    # code and status project_lifecycle_routes answers the lifecycle refusal with.
    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path("no-such-project", "reflections"),
        body={},
        cookie=owner,
    )
    assert status == 403, body
    assert body["code"] == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", body


def test_the_preview_route_returns_the_grid_and_writes_nothing(runtime) -> None:
    """p.21 previews before it merges: the grid, the plan, and no source change."""

    owner = _session(runtime, OWNER)
    reflection_id, activity_id = _reflection(runtime, owner)
    assert _duration(runtime, SOURCE, activity_id) == Decimal("21"), activity_id
    assert _duration(runtime, reflection_id, activity_id) == Decimal("8")

    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge/preview"),
        body={"options": {"baseline_copy": True}},
        cookie=owner,
    )
    assert status == 200, body
    assert body["outcome"] == "preview", body
    assert body["dry_run"] is True and body["applied"] is False, body
    assert body["writes"] == 0 and body["records"] == [], body
    assert body["counts"]["operations"] == 0, body
    assert body["selection"]["selection_mode"] == "default", body
    # The baseline is named, not captured (DEC-010).
    assert body["baseline"]["requested"] is True, body["baseline"]
    assert body["baseline"]["created"] is False, body["baseline"]
    assert body["baseline"]["would_create"] is True, body["baseline"]
    assert body["baseline"]["baseline_id"] == "B1", body["baseline"]
    assert body["baseline"]["name"].endswith(" - B1"), body["baseline"]
    assert "preview only" in body["baseline"]["reason"], body["baseline"]
    assert _baseline_names(runtime, SOURCE) == [], _baseline_names(runtime, SOURCE)

    lines = body["grid"]
    assert lines, body
    edited = [item for item in lines if item["field"] == "duration_value"]
    assert edited, [item["field"] for item in lines]
    line = edited[0]
    # Help's four dialog columns, named as the reference names them (p.112-113).
    assert {"status", "field", "value_before_merging", "value_after_merging"} <= set(line)
    assert line["status"] in {"Added", "Updated", "Not in Reflection", "Duplicate Record"}, line
    assert line["marked"] is True and line["will_apply"] is True, line
    assert line["value_after_merging"] == "8", line
    assert line["value_before_merging"] == "21", line
    assert all(
        item["marked"] is False for item in lines if not item["merge_selectable"]
    ), lines
    # p.25: scheduling date fields stay out of the grid; the apply lists them by name.
    applied_dates = {item.split(".", 1)[1] for item in body["scheduling_fields_applied"]}
    assert not ({item["field"] for item in lines} & applied_dates), lines

    # Nothing moved in the source: the preview is read-only (CMP-01 §217).
    assert _duration(runtime, SOURCE, activity_id) == Decimal("21"), activity_id
    status, history = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "merge/history"), cookie=owner
    )
    assert status == 200, history
    assert history["merges"] == [], history


def test_the_served_preview_answers_the_risk_question_from_printed_p23(runtime) -> None:
    """G57535-02 printed p.23 says why the Keep reflection box matters for risk data, and the
    preview payload is where that answer has to be readable, not only storable: the bullet at
    corpus 15563-15566 sits above the footer that closes the sheet (line 15610 reads
    `Page 23 of 61`), and it is the sentence the engine's own risks note now cites.
    """

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)

    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge/preview"),
        body={"options": {}},
        cookie=owner,
    )
    assert status == 200, body

    note = body["coverage"]["not_compared"]["risks"]
    assert "p.23" in note, note
    assert "not merged" in note, note
    assert "kept" in note, note


def test_the_apply_route_merges_and_the_history_route_logs_it(runtime) -> None:
    """Apply writes through the P6 boundaries; the journal is the merge log (p.25)."""

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)
    _seed_cost_currency(runtime, owner, SOURCE)

    status, preview = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge/preview"),
        body={"options": {"baseline_copy": True}},
        cookie=owner,
    )
    assert status == 200, preview
    activity_id = preview["grid"][0]["activity_id"]

    status, applied = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge"),
        body={"run_id": preview["run_id"], "options": {"baseline_copy": True}},
        cookie=owner,
    )
    assert status == 200, applied
    assert applied["outcome"] == "applied" and applied["dry_run"] is False, applied
    assert applied["atomic"] is True, applied
    assert applied["writes"] == len(applied["records"]), applied
    assert applied["run_id"] == preview["run_id"], applied
    assert applied["merge_id"], applied
    assert applied["baseline"]["created"] is True, applied["baseline"]
    assert applied["baseline"]["name"] in _baseline_names(runtime, SOURCE), (
        _baseline_names(runtime, SOURCE)
    )
    assert _duration(runtime, SOURCE, activity_id) == Decimal("8"), (
        activity_id,
        _duration(runtime, SOURCE, activity_id),
    )

    status, history = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "merge/history"), cookie=owner
    )
    assert status == 200, history
    assert [item["outcome"] for item in history["merges"]] == ["applied"], history
    logged = history["merges"][0]
    assert logged["run_id"] == preview["run_id"], logged
    assert logged["detail"]["atomic"] is True, logged
    assert logged["detail"]["records"], logged
    assert logged["source_project_id"] == SOURCE, logged

    # SC-18: the apply route answers with p.23's instruction (corpus 15576-15577,
    # sheet footer `Page 23 of 61` at 15610) and the id the interface localizes from, and
    # the journal row it wrote carries the same pair. A citation that drifts back to p.22
    # now fails a served route rather than only a unit call.
    assert applied["next_action_keys"][0] == "open_and_schedule_source", applied
    assert any("G57535-02 p.23" in note for note in applied["next_actions"]), applied
    assert all("p.22" not in note for note in applied["next_actions"]), applied
    assert logged["detail"]["next_action_keys"] == applied["next_action_keys"], logged
    assert logged["detail"]["next_actions"] == applied["next_actions"], logged

    # A second merge of the same reflection is refused, not re-derived (DEC-008).
    status, body = _request(
        runtime.app, "POST", _scenario_path(reflection_id, "merge"), body={}, cookie=owner
    )
    assert status == 409, body
    assert body["code"] == "SCENARIO_ALREADY_MERGED", body
    status, history = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "merge/history"), cookie=owner
    )
    assert [item["outcome"] for item in history["merges"]] == ["applied"], history


def test_a_planner_is_refused_and_the_platform_owner_is_not(runtime) -> None:
    """p.21/p.25 need a project superuser; Invariant 1 keeps the owner un-narrowed."""

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)
    planner_id = f"scenario-planner-{reflection_id}"
    planner_user = DemoUser(
        planner_id, PLANNER.label_en, PLANNER.label_fa, "planner", PLANNER.roles
    )
    runtime.store.add_members(PREVIEW_TENANT_ID, SOURCE, [planner_id])
    runtime.store.add_members(PREVIEW_TENANT_ID, reflection_id, [planner_id])
    planner = _session(runtime, planner_user)

    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge/preview"),
        body={},
        cookie=planner,
    )
    assert status == 403, body
    assert body["code"] == "SCENARIO_SUPERUSER_REQUIRED", body
    assert "superuser" in body["message"], body

    # Reading the link is not the gated step, so the same session still sees the row.
    status, read = _request(
        runtime.app, "GET", _scenario_path(reflection_id), cookie=planner
    )
    assert status == 200, read

    # And the owner — who holds no project grant beyond what the model already expands
    # for global_admin — gets the grid (Invariant 1).
    status, preview = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge/preview"),
        body={},
        cookie=owner,
    )
    assert status == 200, preview
    assert preview["grid"], preview


def test_a_stale_run_id_is_refused_and_the_recomputed_one_accepted(runtime) -> None:
    """The dialog sends the run it showed; a moved grid must not be applied blind."""

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)
    status, preview = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge/preview"),
        body={},
        cookie=owner,
    )
    assert status == 200, preview

    # The reflection moves again after the grid was shown.
    _edit_activity(runtime, owner, reflection_id, duration="13")

    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge"),
        body={"run_id": preview["run_id"]},
        cookie=owner,
    )
    assert status == 409, body
    assert body["code"] == "SCENARIO_RUN_STALE", body
    assert body["detail"]["run_id"] == preview["run_id"], body
    recomputed = body["detail"]["recomputed_run_id"]
    assert recomputed, body

    status, applied = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge"),
        body={"run_id": recomputed},
        cookie=owner,
    )
    assert status == 200, applied
    assert applied["outcome"] == "applied", applied


def test_an_unauthenticated_call_never_reaches_the_merge_service(runtime) -> None:
    """No cookie is 401, an unknown cookie is 401; neither can plan a write."""

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)

    status, body = _request(
        runtime.app, "POST", _scenario_path(reflection_id, "merge"), body={}
    )
    assert status == 401, body
    assert body["code"] == "SESSION_REQUIRED", body

    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge/preview"),
        body={},
        cookie="not-a-session",
    )
    assert status == 401, body
    assert body["code"] == "SESSION_INVALID", body

    status, body = _request(runtime.app, "GET", _scenario_path(reflection_id))
    assert status == 401, body


def test_an_unsupported_dialog_option_is_refused_with_its_reason(runtime) -> None:
    """DEC-003: Delete and the wrong replace flag are refused; the .xer backup and
    Replace are the dialog's supported answers and preview without writing."""

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)

    for option in ("delete_reflection", "replace_reflection"):
        status, body = _request(
            runtime.app,
            "POST",
            _scenario_path(reflection_id, "merge/preview"),
            body={"options": {option: True}},
            cookie=owner,
        )
        assert status == 400, (option, body)
        assert body["code"] == "SCENARIO_OPTION_UNSUPPORTED", (option, body)
        assert body["detail"]["reason"], body

    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge/preview"),
        body={"options": {"xer_backup": True}},
        cookie=owner,
    )
    assert status == 200, body
    assert body["dry_run"] is True, body
    assert body["xer_backup"]["requested"] is True, body
    assert body["xer_backup"]["would_create"] is True, body
    assert body["xer_backup"]["name"].endswith(".xer"), body
    assert body["xer_backup"]["tables"]["TASK"] >= 1, body
    assert "content" not in body["xer_backup"], body
    assert body["writes"] == 0, body
    for value in ("delete", "replace"):
        status, body = _request(
            runtime.app,
            "POST",
            _scenario_path(reflection_id, "merge/preview"),
            body={"options": {"after_merging": value}},
            cookie=owner,
        )
        if value == "delete":
            assert status == 400, body
            assert body["code"] == "SCENARIO_OPTION_UNSUPPORTED", body
            assert "DEC-003" in body["detail"]["reason"], body
        else:
            # Replace is the dialog's supported answer: the preview reports it and
            # writes nothing (a preview never changes the reflection or its link).
            assert status == 200, body
            assert body["dry_run"] is True, body
            assert body["after_merging"] == {
                "requested": "replace",
                "applied": "none",
            }, body
            assert body["writes"] == 0, body

    status, body = _request(
        runtime.app,
        "POST",
        _scenario_path(reflection_id, "merge"),
        body={"options": {"nonsense": True}},
        cookie=owner,
    )
    assert status == 400, body
    assert body["code"] == "SCENARIO_OPTION_UNKNOWN", body


def test_the_dialogs_currency_option_reaches_the_preview_and_a_refused_capture_is_409(
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """DEC-012 over HTTP, on a runtime of its own so the shared state cannot leak.

    The preview echoes the offered currency; the apply on a source whose cost rows hold
    none is refused with the capture boundary's own code at 409 — a precondition the user
    can act on — and leaves no baseline, no journal entry and no source write behind.
    """

    stack = open_preview_runtime(
        tmp_path_factory.mktemp("scenario-currency") / "preview.sqlite3", reset=True
    )
    try:
        owner = _session(stack, OWNER)
        reflection_id, _ = _reflection(stack, owner)

        status, body = _request(
            stack.app,
            "POST",
            _scenario_path(reflection_id, "merge/preview"),
            body={"options": {"baseline_copy": True, "baseline_currency": "USD"}},
            cookie=owner,
        )
        assert status == 200, body
        assert body["baseline"]["currency"] == "USD", body["baseline"]

        status, body = _request(
            stack.app,
            "POST",
            _scenario_path(reflection_id, "merge/preview"),
            body={"options": {"baseline_copy": True, "baseline_currency": "usd"}},
            cookie=owner,
        )
        assert status == 400, body
        assert body["code"] == "SCENARIO_OPTION_INVALID", body
        assert body["detail"]["option"] == "baseline_currency", body

        status, body = _request(
            stack.app,
            "POST",
            _scenario_path(reflection_id, "merge"),
            body={"options": {"baseline_copy": True}},
            cookie=owner,
        )
        assert status == 409, body
        assert body["code"] == "SCENARIO_BASELINE_COPY_REFUSED", body
        assert body["detail"]["capture_code"] == "BASELINE_CAPTURE_CURRENCY_REQUIRED", body
        assert _baseline_names(stack, SOURCE) == [], _baseline_names(stack, SOURCE)
        status, history = _request(
            stack.app, "GET", _scenario_path(reflection_id, "merge/history"), cookie=owner
        )
        assert status == 200, history
        assert history["merges"] == [], history
    finally:
        stack.connection.close()


def test_the_middleware_leaves_every_other_route_untouched(runtime) -> None:
    """Mounting in front must not disturb the lifecycle or knowledge surfaces."""

    owner = _session(runtime, OWNER)

    status, body = _request(runtime.app, "GET", f"/api/projects/{SOURCE}", cookie=owner)
    assert status == 200, body
    assert body["project"]["project_id"] == SOURCE, body

    status, body = _request(
        runtime.app, "GET", f"/api/projects/{SOURCE}/knowledge", cookie=owner
    )
    assert status == 200, body

    reflection_id, _ = _reflection(runtime, owner)
    status, body = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "merge"), cookie=owner
    )
    assert status == 405, body
    assert body["code"] == "METHOD_NOT_ALLOWED", body

    status, body = _request(
        runtime.app, "GET", _scenario_path(reflection_id, "merge/history/extra"),
        cookie=owner,
    )
    assert status == 404, body
    assert body["code"] == "ROUTE_NOT_FOUND", body


def _stage_shared_reference(runtime) -> str:
    """Leave a shared reference build in the preview database, idempotently.

    Created through the lifecycle so it holds a real WBS root like an imported
    build, then stripped of membership rows and registered in
    ``cubi_reference_project`` through the product's own SQLite journal. The result
    is the shape the Projects register renders with the *Shared* badge.
    """

    owner = _session(runtime, OWNER)
    registered = runtime.connection.execute(
        "SELECT 1 FROM cubi_reference_project WHERE tenant_id=? AND project_id=?",
        (PREVIEW_TENANT_ID, SHARED),
    ).fetchone()
    if registered is None:
        try:
            runtime.lifecycle_api.create_project(
                owner, SHARED, "Dam Reference Build", now=datetime.now(timezone.utc)
            )
        except Exception:  # already staged by another test in this module
            pass
        runtime.connection.execute(
            "DELETE FROM preview_project_member WHERE tenant_id=? AND project_id=?",
            (PREVIEW_TENANT_ID, SHARED),
        )
        journal = SQLiteReferenceJournal(runtime.connection)
        journal.prepare()
        journal.register_reference(PREVIEW_TENANT_ID, SHARED, "0" * 64, 3)
        journal.commit()
    return owner


def test_a_shared_reference_source_is_refused_with_the_read_only_code(runtime) -> None:
    """The register disables *Create Reflection* on that row; the route says the same.

    Before DEC-013 the answer was whichever membership accident produced it: 400
    ``authorization denied for permission=project.admin`` for the planner and a
    created reflection for the project admin. Both are now one capability refusal
    that no grant unlocks, and the platform owner's reach is untouched (Invariant 1).
    """

    _stage_shared_reference(runtime)
    planner = _session(runtime, PLANNER)
    admin = _session(runtime, next(user for user in DEMO_USERS if user.user_id == "preview-admin"))

    # The shared list is the read model both the menu and this gate consult.
    status, body = _request(runtime.app, "GET", "/api/shared-projects", cookie=planner)
    assert status == 200, body
    assert SHARED in [project["project_id"] for project in body["projects"]], body
    status, body = _request(runtime.app, "GET", "/api/projects", cookie=planner)
    assert SHARED not in [project["project_id"] for project in body["projects"]], body

    for session_id in (planner, admin):
        status, body = _request(
            runtime.app, "POST", _scenario_path(SHARED, "reflections"),
            body={}, cookie=session_id,
        )
        assert status == 403, body
        assert body["code"] == "SCENARIO_SHARED_REFERENCE_READ_ONLY", body
        assert body["message_key"] == "error.scenario_shared_reference_read_only", body
        assert body["detail"]["source_project_id"] == SHARED, body

    # Nothing was written for either refusal.
    status, body = _request(
        runtime.app, "GET", _scenario_path(SHARED, "reflections"), cookie=planner
    )
    assert status == 200, body
    assert body["reflections"] == [], body

    # Invariant 1: the global administrator is not capped by the read-only gate.
    owner = _session(runtime, OWNER)
    status, body = _request(
        runtime.app, "POST", _scenario_path(SHARED, "reflections"), body={}, cookie=owner
    )
    assert body.get("code") != "SCENARIO_SHARED_REFERENCE_READ_ONLY", body
    assert status == 201, body
    assert body["scenario"]["source_project_id"] == SHARED, body


# ------------------------------------------------------- SC-13: Source Project column
# G57535-02 p.24 (printed) ends the "Can I view the link in the reflection to the source
# project?" answer with "The system responds by displaying the name of the Project ID in
# the Source Project field of reflection projects. Note that this field is read-only."
# The register paints a page of rows, so the column is served in batch. The route owns no
# rules: it hands the requested ids to ScenarioService.source_links and returns the answer
# (DEC-014 keeps the repository the single authority for the link).


def _source_links_path(*project_ids: str) -> str:
    joined = ",".join(project_ids)
    return f"/api/scenario/source-links?projects={joined}"


def test_the_source_links_route_answers_a_page_of_rows(runtime) -> None:
    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)

    status, body = _request(
        runtime.app, "GET", _source_links_path(SOURCE, reflection_id), cookie=owner
    )

    assert status == 200, body
    assert body["contract_version"] == "cubi-scenario-source-links.v1", body
    assert body["kind"] == "scenario_source_links", body
    assert body["requested"] == 2, body
    assert body["links"][reflection_id]["source_project_id"] == SOURCE, body
    # The source row itself is readable but not a reflection: the field is empty there,
    # and the payload says so instead of leaving the client to guess.
    assert body["unlinked"] == [SOURCE], body
    assert body["orphaned"] == [], body


def test_the_source_links_route_agrees_with_the_per_row_reflection_read(runtime) -> None:
    """One link, two shapes: the page and the row must never disagree."""

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)

    status, page = _request(
        runtime.app, "GET", _source_links_path(reflection_id), cookie=owner
    )
    assert status == 200, page
    status, row = _request(runtime.app, "GET", _scenario_path(reflection_id), cookie=owner)
    assert status == 200, row

    assert page["links"][reflection_id] == row["scenario"], (page["links"], row["scenario"])


def test_the_source_links_route_applies_the_row_authority_to_the_page(runtime) -> None:
    """The page never answers a row the per-row read refuses, for either session.

    Membership decides, not the link row (the preview's own identity rule), so the batch
    route is checked against the single-project route for a member and an outsider in the
    same assertion instead of against a second copy of the rule.
    """

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)
    outsider_user = DemoUser(
        f"scenario-links-outsider-{reflection_id}",
        "Outsider",
        "بی‌عضویت",
        "viewer",
        frozenset({"viewer"}),
    )
    outsider = _session(runtime, outsider_user)

    for session_id in (owner, outsider):
        status, page = _request(
            runtime.app, "GET", _source_links_path(SOURCE, reflection_id), cookie=session_id
        )
        assert status == 200, page
        row_status, row = _request(
            runtime.app, "GET", _scenario_path(reflection_id), cookie=session_id
        )
        # A row this session may not read is simply not on the page: no link, and not
        # even an "unlinked" entry that would confirm the id exists.
        assert (reflection_id in page["links"]) is (row_status == 200), (
            session_id,
            page,
            row_status,
            row,
        )
        if row_status == 200:
            assert page["links"][reflection_id] == row["scenario"], page


def test_the_source_links_route_needs_a_session(runtime) -> None:
    status, body = _request(
        runtime.app, "GET", _source_links_path(SOURCE)
    )
    assert status == 401, body
    assert body["code"] == "SESSION_REQUIRED", body

    status, body = _request(
        runtime.app, "GET", _source_links_path(SOURCE), cookie="not-a-session"
    )
    assert status == 401, body


def test_the_source_links_route_is_read_only(runtime) -> None:
    """The column cannot be written through this route, and it is not a merge surface."""

    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)

    status, body = _request(
        runtime.app,
        "POST",
        _source_links_path(reflection_id),
        body={"source_project_id": SOURCE},
        cookie=owner,
    )
    assert status == 405, body
    assert body["code"] == "METHOD_NOT_ALLOWED", body

    # Only this one batch path is owned; an invented sibling must not be answered here.
    status, body = _request(runtime.app, "GET", "/api/scenario/source-flags", cookie=owner)
    assert status == 404, body


def test_a_denied_what_if_mark_answers_the_create_route_with_403(runtime) -> None:
    """p.88's Note over the deployed composition: a grant refusal, in words, at 403.

    The transport table is what makes the split visible outside Python. An unlisted code
    answers 400 (a request the caller can edit), the write failure answers 500 (a broken
    deployment), and only a listed grant refusal answers 403 -- the status that tells a
    client to go and ask for the access right instead of retrying the same call. The
    refusal is staged on the composition's own lifecycle object because the real policy
    cannot refuse it for the creator of the project (see
    ``test_a_denied_what_if_mark_is_answered_as_a_grant_refusal`` for the reasoning, and
    ``test_status_event_is_recorded_for_the_what_if_change`` for the ordinary mark).

    The reflection id is supplied rather than auto-named: the refusal leaves a real project
    behind, and a ``-R1`` leftover would collide with every later ``_reflection`` call in
    this module.
    """

    owner = _session(runtime, OWNER)
    lifecycle = runtime.lifecycle_api
    original = lifecycle.set_project_status

    def refuse(*args, **kwargs):
        raise AuthorizationError("authorization denied for permission=project.admin")

    lifecycle.set_project_status = refuse
    try:
        status, body = _request(
            runtime.app,
            "POST",
            _scenario_path(SOURCE, "reflections"),
            body={"reflection_project_id": "preview-rps-01-sc17-denied"},
            cookie=owner,
        )
    finally:
        lifecycle.set_project_status = original

    assert status == 403, body
    assert body["code"] == "SCENARIO_STATUS_WRITE_DENIED", body
    assert body["message_key"] == "error.scenario_status_write_denied", body
    assert "access rights" in body["message"], body
    assert body["details"]["access_rights_required"] is True, body
    assert body["detail"]["reflection_project_id"] == "preview-rps-01-sc17-denied", body
    assert "authorization denied" in body["details"]["reason"], body

    # The sentence the client will show promises two things; both are read back here from
    # the product rather than asserted only inside one layer: the project exists, and it is
    # not a reflection.
    read_status, read = _request(
        runtime.app, "GET", _scenario_path("preview-rps-01-sc17-denied"), cookie=owner
    )
    assert (read_status, read["code"]) == (404, "SCENARIO_NOT_A_REFLECTION"), read

    # And the ordinary create on the same composition still answers 201, so the staged
    # refusal above cannot be an artefact of a broken fixture.
    restored = _request(
        runtime.app,
        "POST",
        _scenario_path(SOURCE, "reflections"),
        body={"reflection_project_id": "preview-rps-01-sc17-granted"},
        cookie=owner,
    )
    assert restored[0] == 201, restored[1]


def test_the_source_links_route_answers_the_same_twice_and_writes_nothing(runtime) -> None:
    owner = _session(runtime, OWNER)
    reflection_id, _ = _reflection(runtime, owner)
    path = _source_links_path(SOURCE, reflection_id)

    first_status, first = _request(runtime.app, "GET", path, cookie=owner)
    revision_after_first = _request(
        runtime.app, "GET", _scenario_path(reflection_id), cookie=owner
    )[1]["scenario"]
    second_status, second = _request(runtime.app, "GET", path, cookie=owner)

    assert (first_status, second_status) == (200, 200), (first, second)
    assert first == second, (first, second)
    assert revision_after_first["source_project_id"] == SOURCE, revision_after_first
