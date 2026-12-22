"""ADM-004m: the Admin Preferences row that is application-wide, not project-wide.

Authority, quoted from the guides archived in this repository and read from the chunk
whose own footer prints the page - not from a chunk index:

* ``docs/reference/help/administration-v26/pages.txt``, ch. 4, chunk 36, whose footer
  prints "Page 1 of 7" (line 1848): "Your organization can define a series of
  application-wide parameters and values that apply to all projects."
* ``docs/reference/help/engineering-v26/pages.txt``, ch. 12 "Administration", printed
  p. 3 of 49 (line 24699): the same paragraph, then "While all users can view these
  settings, only [a user with] special security privileges [can] edit them" and
  "Application administrators use the Admin Preferences dialog box to establish default
  settings. You can use this dialog box to check the defaults that have been defined."

CUBI keys Admin Preferences on (tenant, project). The row that carries the application-wide
values is therefore one more row of the same table under the reserved project id of
``src/construction_pm/administration_scope.py`` - ``project_administration_preferences`` has
no foreign key on project_id, so this costs no migration, no second table and no second
engine; the same twenty-four columns, the same revision lock and the same audit action
answer for it.

Every scenario runs over the served preview routes on a fresh sqlite file, the way
``tests/test_admin_preferences_v26.py`` does: no product module is imported by name to
short-circuit a route, and each refusal is asked of the HTTP surface that a dialog would
ask it of.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

from construction_pm.administration_api import (
    APPLICATION_PREFERENCE_FIELDS,
    application_record_from_changes,
)
from construction_pm.administration_persistence import AdministrationPreferences
from construction_pm.administration_scope import (
    APPLICATION_SCOPE_PROJECT_ID,
    SCOPE_APPLICATION,
    SCOPE_DEFAULTS,
    SCOPE_PROJECT,
    resolve_preferences,
)
from construction_pm.p6_id_lengths import IdLengths
from construction_pm.p6_time_periods import TimePeriods
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
    DemoUser,
)

PROJECT = "preview-rps-01"
BASE = f"/api/projects/{PROJECT}/administration"
APP_PATH = f"{BASE}/application-preferences"

PASSWORD = "AppPref-2026-Test-1"  # a throwaway test password, never the owner's
PREFERENCES_PRIVILEGE = "global.edit_admin_preferences"
READ_ONLY_PROFILE = "sp-global-read-only"

OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)

#: The row's own fields, as the API module declares them. Anything else a read returns
#: (``revision``, ``scope``, ``view_currency``, ``earned_value_labels``,
#: ``summarize_periods_modes``, ``online_help_enabled``) is derived or envelope, and the
#: application route refuses it by name.
ROW_FIELDS = tuple(sorted(APPLICATION_PREFERENCE_FIELDS))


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
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(raw)),
        "wsgi.input": io.BytesIO(raw),
    }
    if raw:
        environ["CONTENT_TYPE"] = "application/json"
    if cookie is not None:
        environ["HTTP_COOKIE"] = f"cp_session={cookie}"
    captured: dict[str, object] = {}

    def start_response(status, response_headers) -> None:
        captured["status"] = status

    chunks = b"".join(app(environ, start_response))
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(status: int, body: bytes):
    assert status == 200, (status, body[:400])
    return json.loads(body)


def _code(body: bytes) -> str:
    return str(json.loads(body).get("code", ""))


def _project_preferences(app, cookie: str) -> dict:
    return _json(*_request(app, "GET", f"{BASE}/preferences", cookie=cookie))


def _application(app, cookie: str) -> dict:
    return _json(*_request(app, "GET", APP_PATH, cookie=cookie))


def _save_application(app, cookie: str, **changes) -> tuple[int, bytes]:
    """PUT one tab of the application-wide row, patching over what the row holds."""

    stored = _application(app, cookie)
    payload = dict(changes)
    payload["expected_revision"] = stored["revision"]
    return _request(app, "PUT", APP_PATH, body=payload, cookie=cookie)


def _new_project(app, cookie: str, project_id: str) -> tuple[int, bytes]:
    return _request(
        app, "POST", "/api/projects", body={"project_id": project_id, "name": project_id},
        cookie=cookie,
    )


def _assert_refused(status: int, body: bytes, code: str, label: str) -> None:
    assert status == 400, (label, status, body[:300])
    assert _code(body) == code, (label, body[:300])


def test_a_project_without_a_row_follows_the_application_row_then_its_own(
    tmp_path: Path,
) -> None:
    """The printed order: the project's row, else the application-wide row, else defaults."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        app = runtime.app

        before = _project_preferences(app, admin)
        assert before["scope"] == SCOPE_DEFAULTS, before["scope"]
        assert before["decimal_places"] == 2, before
        assert "row_present" not in before, "the presence flag stays out of the DTO"
        assert _application(app, admin)["scope"] == SCOPE_DEFAULTS

        status, body = _save_application(app, admin, decimal_places=3, fiscal_year_start_month=7)
        assert status == 200, body[:300]
        written = json.loads(body)
        assert written["scope"] == SCOPE_APPLICATION, written["scope"]
        assert written["decimal_places"] == 3 and written["revision"] == 1, written

        inherited = _project_preferences(app, admin)
        assert inherited["scope"] == SCOPE_APPLICATION, inherited["scope"]
        assert inherited["decimal_places"] == 3, inherited
        assert inherited["fiscal_year_start_month"] == 7, inherited
        # The revision a project save must name is the project's own lock, not the row the
        # values came from: ``write_preferences`` compares against the (tenant, project) row,
        # and before this tier existed a project with no row always read 0 here. Reporting the
        # application row's 1 would leave the dialog unable to make its first own save.
        assert inherited["revision"] == 0, inherited
        assert _application(app, admin)["revision"] == 1

        # "apply to all projects" - a second project, created after the row was written,
        # reads the same values with nothing saved for it.
        assert _new_project(app, admin, "adm004m-child")[0] == 201
        child = _json(
            *_request(
                app,
                "GET",
                "/api/projects/adm004m-child/administration/preferences",
                cookie=admin,
            )
        )
        assert child["scope"] == SCOPE_APPLICATION, child["scope"]
        assert child["decimal_places"] == 3, child

        # A project row wins over the application row, and writing it leaves the
        # application row alone: two keys of one table, not one row rewritten.
        saved = _json(
            *_request(
                app, "PUT", f"{BASE}/preferences",
                body={**{k: inherited[k] for k in ROW_FIELDS if k in inherited},
                      "decimal_places": 4, "expected_revision": inherited["revision"]},
                cookie=admin,
            )
        )
        assert saved["scope"] == SCOPE_PROJECT, saved["scope"]
        assert saved["decimal_places"] == 4, saved
        assert _project_preferences(app, admin)["scope"] == SCOPE_PROJECT
        after = _application(app, admin)
        assert after["scope"] == SCOPE_APPLICATION, after["scope"]
        assert after["decimal_places"] == 3, after
        assert after["revision"] == 1, after
        assert _json(
            *_request(app, "GET", "/api/projects/adm004m-child/administration/preferences",
                      cookie=admin)
        )["scope"] == SCOPE_APPLICATION
    finally:
        runtime.close()


def test_a_row_saved_at_the_shipped_values_is_not_an_unset_tab(tmp_path: Path) -> None:
    """D-711's blocker, closed: "saved as defaults" and "nobody chose" read differently.

    ``read_preferences`` answers an absent row with a defaults record, so the values alone
    cannot tell an administrator whether a choice was made. The record carries
    ``row_present`` for that, and the DTO carries ``scope``, which is what the dialog shows.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        app = runtime.app

        unset = _application(app, admin)
        assert unset["scope"] == SCOPE_DEFAULTS, unset["scope"]
        # Echo the row's own fields back unchanged, plus the envelope keys a read returned.
        body = {key: unset[key] for key in ROW_FIELDS if key in unset}
        body["contract_version"] = unset["contract_version"]
        body["expected_revision"] = unset["revision"]
        status, reply = _request(app, "PUT", APP_PATH, body=body, cookie=admin)
        assert status == 200, reply[:400]
        stored = json.loads(reply)
        assert stored["scope"] == SCOPE_APPLICATION, stored["scope"]
        for key in ROW_FIELDS:
            if key in body and isinstance(body[key], (int, str, bool)):
                assert stored[key] == body[key], key
        assert _project_preferences(app, admin)["scope"] == SCOPE_APPLICATION

        # A derived key is refused by name, so an echo of a whole read cannot pass as a save.
        _assert_refused(
            *_request(
                app, "PUT", APP_PATH,
                body={"earned_value_labels": {}, "expected_revision": stored["revision"]},
                cookie=admin,
            ),
            "INVALID_ADMIN_APPLICATION_FIELD",
            "derived-key",
        )
        assert _application(app, admin)["revision"] == stored["revision"], "refused write stored nothing"
    finally:
        runtime.close()


def test_the_register_create_is_bounded_by_the_application_row(tmp_path: Path) -> None:
    """ch. 14 printed p. 87 of 187 lists six codes; the register create is the sixth's write.

    A project being created has no preferences row of its own, so the ceiling comes from
    the tenant's application-wide row - the tier ch. 12 printed p. 3 of 49 describes. The
    half D-711 left open was that no CUBI surface could answer for a new project; this leg
    is the difference between a guard that reads a stored number and a guard that can only
    ever read 40.
    """

    runtime = open_preview_runtime(tmp_path / "bounded.sqlite3", reset=True)
    control = open_preview_runtime(tmp_path / "unbounded.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        owner = runtime.sessions.create(OWNER).session_id
        app = runtime.app

        # The ceiling is 40 until someone sets it: a seven-character ID goes through.
        assert _new_project(app, admin, "ABCDEFG")[0] == 201

        status, body = _save_application(app, admin, id_lengths={"project_id": 6})
        assert status == 200, body[:300]
        assert json.loads(body)["id_lengths"]["project_id"] == 6

        over = _new_project(app, admin, "HHHHHHH")
        _assert_refused(*over, "PROJECT_ID_TOO_LONG", "register-create-over-long")
        assert _request(app, "GET", "/api/projects/HHHHHHH", cookie=admin)[0] in (403, 404)
        assert _new_project(app, admin, "ABCDEF")[0] == 201

        # Negative control A: on a runtime where nobody wrote the row, the same
        # seven-character ID is accepted - the refusal above is the row's, not a constant.
        control_admin = control.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        assert _application(control.app, control_admin)["scope"] == SCOPE_DEFAULTS
        assert _application(control.app, control_admin)["id_lengths"]["project_id"] == 40
        assert _new_project(control.app, control_admin, "IIIIIII")[0] == 201

        # Negative control B: the platform-owner account is exempt, the same predicate the
        # other five codes use.
        assert _new_project(app, owner, "JJJJJJJJJ")[0] == 201
        assert _application(app, admin)["id_lengths"]["project_id"] == 6

        # The Note beside the procedure: "your change only applies when you add new codes
        # or edit existing codes" - so a project already created at 40 is neither shortened
        # nor unreadable once the tab says 6.
        assert _request(app, "GET", "/api/projects/ABCDEFG", cookie=admin)[0] == 200
        assert _json(
            *_request(app, "GET", "/api/projects/ABCDEFG", cookie=admin)
        )["project"]["project_id"] == "ABCDEFG"

        # And the ceiling is read per request: raising it lets the long ID through without
        # a restart, which is what proves the policy is live rather than frozen at start-up.
        assert _save_application(app, admin, id_lengths={"project_id": 40})[0] == 200
        assert _new_project(app, admin, "KKKKKKK")[0] == 201
    finally:
        runtime.close()
        control.close()


def test_the_application_row_refuses_the_values_its_tabs_refuse(tmp_path: Path) -> None:
    """Each tab keeps its own guard; the application row reaches it through the same record."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        app = runtime.app
        assert _save_application(app, admin, decimal_places=3)[0] == 200
        baseline = _application(app, admin)

        for label, changes, code in (
            ("unknown-field", {"no_such_field": 1}, "INVALID_ADMIN_APPLICATION_FIELD"),
            ("view-currency", {"view_currency": "EUR"}, "ADMIN_APPLICATION_VIEW_CURRENCY_UNSUPPORTED"),
            ("id-length-range", {"id_lengths": {"project_id": 99}}, "ADMIN_ID_LENGTH_OUT_OF_RANGE"),
            ("id-length-kind", {"id_lengths": {"task_id": 5}}, "UNKNOWN_ADMIN_ID_LENGTH_FIELD"),
            ("id-length-type", {"id_lengths": {"project_id": "12"}}, "INVALID_ADMIN_ID_LENGTH"),
        ):
            status, body = _save_application(app, admin, **changes)
            _assert_refused(status, body, code, label)
            still = _application(app, admin)
            assert still["revision"] == baseline["revision"], label
            assert still["decimal_places"] == 3, label

        # The refusal names the field it refused, in the body the project path already sends,
        # so one stored number cannot refuse twice with two different answers.
        refusal = _save_application(app, admin, id_lengths={"activity_id": 99})
        assert refusal[0] == 400, refusal[1][:300]
        payload = json.loads(refusal[1])
        assert payload["code"] == "ADMIN_ID_LENGTH_OUT_OF_RANGE", payload
        assert payload["details"] == {"kind": "activity_id", "limit": 0, "length": 0}, payload
        assert _application(app, admin)["revision"] == baseline["revision"]

        # A revision the row does not hold answers as a conflict, the same lock the project
        # path keeps, and a body without one is the transport's invalid request.
        conflict = _request(
            app, "PUT", APP_PATH, body={"decimal_places": 1, "expected_revision": 99},
            cookie=admin,
        )
        assert conflict[0] == 409, conflict[1][:300]
        assert _code(conflict[1]) == "ADMIN_PREFERENCES_REVISION_CONFLICT", conflict[1][:300]
        missing = _request(app, "PUT", APP_PATH, body={"decimal_places": 1}, cookie=admin)
        assert missing[0] == 400, missing[1][:300]
        assert _application(app, admin)["decimal_places"] == 3
        # PATCH is the same contract as PUT: this surface patches named keys over stored ones.
        patched = _json(
            *_request(
                app, "PATCH", APP_PATH,
                body={
                    "week_start_day": "monday",
                    "expected_revision": _application(app, admin)["revision"],
                },
                cookie=admin,
            )
        )
        assert patched["week_start_day"] == "monday", patched
        assert patched["decimal_places"] == 3, patched
        assert patched["currency"] == baseline["currency"], patched
    finally:
        runtime.close()


def test_viewing_the_application_row_is_open_and_editing_it_needs_the_box(
    tmp_path: Path,
) -> None:
    """§4 p. 1 of 7 and ch. 12 printed p. 3 of 49: all users view, the named box edits."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        app = runtime.app
        owner = runtime.sessions.create(OWNER).session_id
        profiles_before = sorted(
            profile["profile_id"]
            for profile in _json(
                *_request(app, "GET", f"{BASE}/security-profiles?scope=global", cookie=owner)
            )["profiles"]
        )

        # A read-only account inside the project can view the row at its full shape.
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        assert _application(app, viewer)["scope"] == SCOPE_DEFAULTS
        assert _request(app, "PUT", APP_PATH, body={"decimal_places": 1, "expected_revision": 0},
                        cookie=viewer)[0] == 403

        # An administrator account whose profile has no boxes: view yes, save no.
        created = _json(
            *_request(
                app, "POST", f"{BASE}/users",
                body={
                    "login_name": "app-prefs-gate",
                    "personal_name": "Application Preferences Gate",
                    "password": PASSWORD,
                    "modules": ["engineering"],
                },
                cookie=owner,
            )
        )["user"]
        user_id = str(created["user_id"])
        assert created["global_profile_id"] == READ_ONLY_PROFILE, created
        runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
        client = runtime.sessions.create(
            DemoUser(user_id, "Gate", "کاربر آزمون", "planner", frozenset({"project_admin"}))
        ).session_id

        readable = _application(app, client)
        assert readable["wbs_category_name"] == "Project Phase", readable
        denied = _save_application(app, client, decimal_places=2)
        assert denied[0] == 403, denied[1][:300]
        assert _code(denied[1]) == "ADMIN_PERMISSION_DENIED", denied[1][:300]
        assert _application(app, client)["revision"] == 0, "a refused save wrote no row"

        granted = str(
            _json(
                *_request(
                    app, "POST", f"{BASE}/security-profiles",
                    body={"scope": "global", "name": "App Prefs Writer",
                          "privileges": [PREFERENCES_PRIVILEGE]},
                    cookie=owner,
                )
            )["profile"]["profile_id"]
        )
        assert (
            _request(app, "PUT", f"{BASE}/users/{user_id}/profiles",
                     body={"scope": "global", "profile_id": granted}, cookie=owner)[0] == 200
        )
        saved = _json(*_save_application(app, client, decimal_places=2))
        assert saved["decimal_places"] == 2 and saved["revision"] == 1, saved

        # Clear the box and the same account is locked out again, with the row kept.
        assert (
            _request(app, "PUT", f"{BASE}/users/{user_id}/profiles",
                     body={"scope": "global", "profile_id": READ_ONLY_PROFILE},
                     cookie=owner)[0] == 200
        )
        assert _save_application(app, client, decimal_places=1)[0] == 403
        assert _application(app, client)["decimal_places"] == 2

        assert _request(app, "DELETE", f"{BASE}/users/{user_id}", cookie=owner)[0] == 200
        assert (
            _request(app, "DELETE", f"{BASE}/security-profiles/{granted}", cookie=owner)[0]
            == 200
        )
        assert sorted(
            profile["profile_id"]
            for profile in _json(
                *_request(app, "GET", f"{BASE}/security-profiles?scope=global", cookie=owner)
            )["profiles"]
        ) == profiles_before
    finally:
        runtime.close()


def test_one_resolution_rule_answers_the_service_and_the_five_tabs() -> None:
    """The resolver is the rule, so the tab shown and the tab enforced cannot disagree.

    This leg is a unit control on the resolver itself, not evidence that the product works:
    what the product does is measured over the routes above. It pins the two properties the
    five ``policy_from_administration_store`` builders depend on and that a rewrite of the
    resolver could silently drop - the order of the tiers, and that a record carrying no
    ``row_present`` at all is treated as absent rather than raising.
    """

    class _Store:
        def __init__(self, rows):
            self.rows = dict(rows)
            self.reads: list[tuple[str, str]] = []

        def read_preferences(self, tenant_id, project_id):
            self.reads.append((tenant_id, project_id))
            return self.rows.get((tenant_id, project_id)) or AdministrationPreferences(
                tenant_id=tenant_id, project_id=project_id
            )

    project_key = ("t1", "p1")
    application_key = ("t1", APPLICATION_SCOPE_PROJECT_ID)
    present = AdministrationPreferences(
        tenant_id="t1", project_id="p1", decimal_places=1, row_present=True
    )
    app_present = AdministrationPreferences(
        tenant_id="t1", project_id=APPLICATION_SCOPE_PROJECT_ID, decimal_places=3,
        row_present=True,
    )

    empty = _Store({})
    record, scope = resolve_preferences(empty, "t1", "p1")
    assert scope == SCOPE_DEFAULTS and record.decimal_places == 2, (scope, record.decimal_places)
    # A project with no row of its own costs two reads, because the application row is the tier
    # it inherits from; a project that has one stops at the first.
    assert empty.reads == [("t1", "p1"), ("t1", APPLICATION_SCOPE_PROJECT_ID)], empty.reads

    only_app = _Store({application_key: app_present})
    record, scope = resolve_preferences(only_app, "t1", "p1")
    assert scope == SCOPE_APPLICATION and record.decimal_places == 3, (scope, record)

    both = _Store({project_key: present, application_key: app_present})
    record, scope = resolve_preferences(both, "t1", "p1")
    assert scope == SCOPE_PROJECT and record.decimal_places == 1, (scope, record)
    assert both.reads == [("t1", "p1")], "a project row short-circuits the application read"

    # The application scope resolves against the reserved key and never reads a project row.
    as_app = _Store({application_key: app_present})
    record, scope = resolve_preferences(as_app, "t1", APPLICATION_SCOPE_PROJECT_ID)
    assert scope == SCOPE_APPLICATION, scope
    assert as_app.reads == [("t1", APPLICATION_SCOPE_PROJECT_ID)], as_app.reads

    # Fail-safe direction: a store that hands back a record carrying no ``row_present`` at
    # all - a hand-built record, or a fake from an older test - is read as an absent row, so
    # turning the flag on cannot change what any caller that never sets it observed.
    class _NoFlag:
        @staticmethod
        def read_preferences(tenant_id, project_id):
            return _BareRecord()

    record, scope = resolve_preferences(_NoFlag(), "t1", "p1")
    assert scope == SCOPE_DEFAULTS, scope
    assert record.decimal_places == 2, record.decimal_places


class _BareRecord:
    """A preferences-shaped object with no ``row_present`` attribute at all."""

    decimal_places = 2


def test_a_patch_body_merges_over_the_stored_row_and_never_leaves_its_scope(tmp_path: Path) -> None:
    """``application_record_from_changes`` is reachable without HTTP, so the rule is testable."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        app = runtime.app
        stored = _json(
            *_save_application(
                app, admin,
                id_lengths={"project_id": 12, "wbs_code": 9},
                time_periods={"hours_per_day": 22},
                decimal_places=3,
            )
        )
        assert stored["id_lengths"] == {
            "project_id": 12, "wbs_code": 9, "resource_id": 40, "activity_id": 40,
            "cost_account_id": 40, "role_id": 40,
        }, stored["id_lengths"]
        assert stored["time_periods"]["hours_per_day"] == 22, stored["time_periods"]

        # The record the served row now holds, rebuilt as the store rebuilds it.
        current = AdministrationPreferences(
            tenant_id=PREVIEW_TENANT_ID,
            project_id=APPLICATION_SCOPE_PROJECT_ID,
            currency=stored["currency"],
            unit_of_measure=stored["unit_of_measure"],
            date_display=stored["date_display"],
            decimal_places=stored["decimal_places"],
            fiscal_year_start_month=stored["fiscal_year_start_month"],
            wbs_category_name=stored["wbs_category_name"],
            week_start_day=stored["week_start_day"],
            online_help_url=stored["online_help_url"],
            industry_type=stored["industry_type"],
            id_lengths=IdLengths(project_id=12, wbs_code=9),
            time_periods=TimePeriods(hours_per_day=22),
            revision=stored["revision"],
            row_present=True,
        )

        # One named field of one tab changes; the sibling it never names keeps the stored
        # number, not the module default. That is the difference D-716 recorded for the
        # project path, and this surface does not repeat it.
        patched = application_record_from_changes(
            current, {"id_lengths": {"project_id": 20}},
            tenant_id=PREVIEW_TENANT_ID, expected_revision=stored["revision"],
        )
        assert patched.project_id == APPLICATION_SCOPE_PROJECT_ID
        assert patched.tenant_id == PREVIEW_TENANT_ID
        assert patched.revision == stored["revision"]
        assert patched.id_lengths.project_id == 20
        assert patched.id_lengths.wbs_code == 9, patched.id_lengths
        assert patched.time_periods.hours_per_day == 22, patched.time_periods
        assert patched.decimal_places == 3, patched

        # A key the row cannot carry is refused by name rather than dropped, so a dialog
        # that outlives the field cannot silently lose its own answer.
        for changes, code in (
            ({"data_limits": {"no_such_limit": 5}}, "UNKNOWN_ADMIN_DATA_LIMIT_FIELD"),
            ({"summarize_periods": {"bogus": True}}, "UNKNOWN_ADMIN_SUMMARIZE_PERIOD_FIELD"),
            ({"time_periods": {"hours_per_day": 0}}, "ADMIN_TIME_PERIOD_HOURS_OUT_OF_RANGE"),
        ):
            try:
                application_record_from_changes(
                    current, changes, tenant_id=PREVIEW_TENANT_ID,
                    expected_revision=stored["revision"],
                )
            except ValueError as exc:
                # The tab's own error propagates unwrapped, which is what lets the route keep
                # the code and the field instead of a form-level refusal.
                assert getattr(exc, "code", None) == code, (changes, str(exc))
            else:
                raise AssertionError(f"no refusal for {changes}")
    finally:
        runtime.close()

def test_the_reserved_key_is_not_a_project_the_register_can_open(tmp_path: Path) -> None:
    """The row is reached *through* a session's project, never typed as one.

    ``administration_scope.py`` states the reserved id is not a project, and the route surface is what
    makes that true rather than a guard added beside it: the administration preamble opens the path's
    project before it dispatches (``http/project_lifecycle_routes.py:7700-7707``), so a client that puts
    ``__application__`` where a project belongs is answered by the register's own authorization refusal on
    both verbs, while the untouched row is still readable through the project the session really has.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        app = runtime.app
        owner = runtime.sessions.create(OWNER).session_id
        viewer = runtime.sessions.create(DEMO_USERS_BY_ROLE["viewer"]).session_id
        reserved = f"/api/projects/{APPLICATION_SCOPE_PROJECT_ID}/administration"

        for cookie, label in ((owner, "owner"), (viewer, "viewer")):
            for tail in ("preferences", "application-preferences"):
                status, body = _request(app, "GET", f"{reserved}/{tail}", cookie=cookie)
                assert status == 403, (label, tail, status, body[:300])
                assert _code(body) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", (label, tail, body[:300])
            status, body = _request(
                app, "PUT", f"{reserved}/application-preferences",
                body={"decimal_places": 3, "expected_revision": 0}, cookie=cookie,
            )
            assert status == 403, (label, "PUT", status, body[:300])
            assert _code(body) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED", (label, "PUT", body[:300])

        # Nothing was created or written under the reserved key: the same table read through the
        # session's real project is still the untouched defaults.
        fresh = _application(app, viewer)
        assert fresh["revision"] == 0 and fresh["scope"] == SCOPE_DEFAULTS, fresh
        assert fresh["decimal_places"] != 3, fresh
    finally:
        runtime.close()

