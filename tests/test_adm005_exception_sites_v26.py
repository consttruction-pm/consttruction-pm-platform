"""ADM-005 - the Exception Site List served as its own surface (row 130, leg 1).

Authority, quoted from the corpus archived in this repository
(``docs/reference/help/engineering-v26/pages.txt``, split on newlines only):

* ch. 12 "Define Clickable Websites", printed p. 4 of 49 (corpus 24734-24788):
  "Click the Exception Site List tab." / "Click Add and enter the website." / "Mark the
  checkbox next to a website to make it clickable by users." / "Website paths cannot
  contain spaces. You can include %20 in a path to represent a space." / "The site
  templates must begin with one of the following: https:// http:// ftps:// ftp:// mailto:
  telnet://" / "A selected item with a wildcard in the site allow list overrides an
  unselected item if it matches the template specified with the wildcard."
* ch. 14 "Exception Site List tab - Admin Preferences dialog box (P6 Professional Only)",
  printed p. 62 of 187 (corpus 31243-31297): "Checkbox: Marked websites are launchable by
  users." and "Site list: Displays a sortable list of sites you want to allow users to be
  able to launch. You can edit a website in this list by double clicking on it."

What this file covers is the served half of the capability, which did not exist before
it: ``src/construction_pm/exception_sites.py`` already held the rule engine and
``AdministrationPreferences`` already stored the rows, but nothing asked the engine about
a real url and no surface other than the whole preferences body could edit the list. So
every scenario below drives the route family over the shipped preview composition:
``GET/PUT /administration/preferences/exception-sites`` for the tab, and
``GET/POST /administration/preferences/exception-sites/launchable`` for the decision a
record surface needs. A green run means the dialog and the launcher read the same answer
the administrator typed, not a browser-side copy of it.

The engine's own matching rules - scheme list, no space, wildcard stops at a separator -
are tested in ``tests/test_exception_sites_v26.py``; the storage of the rows through the
preferences body in ``tests/test_admin_general_options_v26.py``. This file deliberately
does not re-measure either, and tests what only the served surface can show: privilege,
revision, refusal without partial write, the fields a list save must leave alone, and the
decision the launcher consumes. Accounts and profiles created here are deleted and the
preferences row restored before each scenario returns; passwords are throwaway.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from construction_pm.exception_sites import (
    SITE_TEMPLATE_SCHEMES,
    parse_exception_sites,
    site_decision,
)
from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
    DemoUser,
)
from tests.test_p6_id_lengths_v26 import (
    PASSWORD,
    READ_ONLY_PROFILE,
    _request,
)

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
LIST_ROUTE = f"{ADMIN}/preferences/exception-sites"
DECISION_ROUTE = f"{LIST_ROUTE}/launchable"
PREFERENCES_PRIVILEGE = "global.edit_admin_preferences"

OWNER = DemoUser(
    "preview-admin",
    "Owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)

# The worked pair printed on ch. 12 p. 4: "Selected: https://*.magnacorp.com" beside an
# unselected "https://apps.magnacorp.com", which the selected wildcard is said to override.
_PRINTED_PAIR = [
    {"template": "https://*.magnacorp.com", "is_launchable": True},
    {"template": "https://apps.magnacorp.com", "is_launchable": False},
]

# The fields every whole-body preferences save needs, so a scenario that sets one Option
# or General field does not have to restate the rest of the row.
_BASE = {
    "currency": "USD",
    "unit_of_measure": "day",
    "date_display": "gregorian",
    "decimal_places": 2,
    "fiscal_year_start_month": 1,
    "wbs_category_name": "Project Phase",
}


def _json(body: bytes) -> dict:
    return json.loads(body)


def _code(body: bytes) -> str:
    return str(_json(body).get("code", ""))


def _admin(runtime) -> str:
    return runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id


def _list(runtime, cookie: str) -> dict:
    status, body = _request(runtime.app, "GET", LIST_ROUTE, cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


def _put_list(runtime, cookie: str, sites: object, revision: int) -> tuple[int, bytes]:
    return _request(
        runtime.app,
        "PUT",
        LIST_ROUTE,
        body={"sites": sites, "expected_revision": revision},
        cookie=cookie,
    )


def _decide(runtime, cookie: str, url: str) -> dict:
    status, body = _request(
        runtime.app, "GET", f"{DECISION_ROUTE}?url={url}", cookie=cookie
    )
    assert status == 200, body[:400]
    decisions = _json(body)["decisions"]
    assert len(decisions) == 1, decisions
    return decisions[0]


def _preferences(runtime, cookie: str) -> dict:
    status, body = _request(runtime.app, "GET", f"{ADMIN}/preferences", cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


# ------------------------------------------------------------------ the tab's read
def test_the_tab_reads_an_empty_list_and_the_printed_schemes(tmp_path: Path) -> None:
    """No printed page gives the tab a starting row, so the shipped state is empty.

    The six schemes ride with the answer because p. 4 prints them as the rule a typed
    template is refused against; the dialog shows them rather than rejecting in silence.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        read = _list(runtime, admin)
        assert read["sites"] == []
        assert read["revision"] == _preferences(runtime, admin)["revision"]
        assert read["site_schemes"] == list(SITE_TEMPLATE_SCHEMES)
        assert SITE_TEMPLATE_SCHEMES == (
            "https://",
            "http://",
            "ftps://",
            "ftp://",
            "mailto:",
            "telnet:",
        )
    finally:
        runtime.close()


def test_the_tab_writes_rows_and_reads_them_back_in_list_order(tmp_path: Path) -> None:
    """"Displays a sortable list" - the order the tab sends is the order it reads back.

    The same rows are still visible on the whole preferences body, so the two write paths
    cannot drift into two different lists.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        status, body = _put_list(runtime, admin, _PRINTED_PAIR, 0)
        assert status == 200, body[:400]
        written = _json(body)
        assert written["sites"] == _PRINTED_PAIR
        assert written["revision"] == 1
        assert _list(runtime, admin)["sites"] == _PRINTED_PAIR
        assert _preferences(runtime, admin)["exception_sites"] == _PRINTED_PAIR
    finally:
        runtime.close()


def test_a_bare_template_written_through_the_tab_is_an_unmarked_row(
    tmp_path: Path,
) -> None:
    """"Checkbox: Marked websites are launchable by users" - a row with no checkbox is a
    row that launches nothing, which is what Add produces before the box is marked."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        status, body = _put_list(
            runtime, admin, ["https://www.magnacorp.com/document"], 0
        )
        assert status == 200, body[:400]
        assert _json(body)["sites"] == [
            {"template": "https://www.magnacorp.com/document", "is_launchable": False}
        ]
    finally:
        runtime.close()


# ------------------------------------------------------------------ refusals
def test_a_stale_revision_is_refused_and_the_rows_stay(tmp_path: Path) -> None:
    """The tab writes through the same guarded preferences row, so a second dialog
    holding an older revision is refused instead of silently overwriting the first."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _put_list(runtime, admin, _PRINTED_PAIR, 0)[0] == 200
        status, body = _put_list(
            runtime, admin, [{"template": "http://*", "is_launchable": True}], 0
        )
        assert status == 409, body[:400]
        assert _code(body) == "ADMIN_PREFERENCES_REVISION_CONFLICT"
        assert _list(runtime, admin)["sites"] == _PRINTED_PAIR
    finally:
        runtime.close()


def test_a_body_that_names_no_list_is_refused_instead_of_clearing_it(
    tmp_path: Path,
) -> None:
    """An absent list is not an empty one.

    The tab always sends its rows, so a body with no ``sites`` key is a caller that never
    read the tab; the printed Delete step removes a *selected* row (p. 62), not the whole
    list, so nothing in Help allows an empty request to wipe the administrator's work.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _put_list(runtime, admin, _PRINTED_PAIR, 0)[0] == 200
        status, body = _request(
            runtime.app,
            "PUT",
            LIST_ROUTE,
            body={"expected_revision": 1},
            cookie=admin,
        )
        assert status == 400, body[:400]
        assert _code(body) == "ADMIN_REQUEST_INVALID"
        assert _list(runtime, admin)["sites"] == _PRINTED_PAIR
        # An explicit empty list *is* the administrator removing every row, so the same
        # route still accepts it.
        cleared = _put_list(runtime, admin, [], 1)
        assert cleared[0] == 200, cleared[1][:400]
        assert _list(runtime, admin)["sites"] == []
    finally:
        runtime.close()


@pytest.mark.parametrize(
    "template",
    [
        "www.magnacorp.com/document",  # no printed scheme
        "file:///share/documents",  # a scheme p. 4 does not list
        "https://www.magnacorp.com/Rice B/1MCSbdcXKQ",  # a path with a literal space
        "",  # nothing was typed
    ],
)
def test_a_template_that_breaks_a_printed_rule_refuses_the_whole_list(
    tmp_path: Path, template: str
) -> None:
    """p. 4 gives a template two hard rules - a printed scheme and no literal space - and
    a row that breaks one is refused on save rather than stored as a template that could
    never match a site. One bad row refuses the submission; no half-written list is kept."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _put_list(runtime, admin, _PRINTED_PAIR, 0)[0] == 200
        status, body = _put_list(
            runtime,
            admin,
            [{"template": template, "is_launchable": True}] + _PRINTED_PAIR,
            1,
        )
        assert status == 400, body[:400]
        assert _code(body) == "INVALID_ADMIN_SITE_TEMPLATE"
        assert _list(runtime, admin)["sites"] == _PRINTED_PAIR
        assert _preferences(runtime, admin)["revision"] == 1
    finally:
        runtime.close()


def test_a_payload_that_is_not_a_site_list_is_refused(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        for payload in (
            "https://www.magnacorp.com",  # a typed string where the tab keeps rows
            [{"template": "https://a.example", "is_launchable": "yes"}],  # not a checkbox
            [42],  # not a row at all
            {"template": "https://a.example"},  # one row where a list belongs
        ):
            status, body = _put_list(runtime, admin, payload, 0)
            assert status == 400, (payload, body[:300])
            assert _code(body) == "INVALID_ADMIN_SITE_TEMPLATE", (payload, body[:300])
        assert _list(runtime, admin)["sites"] == []
    finally:
        runtime.close()


# ---------------------------------------------------------- the served decision
def test_the_decision_answers_the_printed_override_pair(tmp_path: Path) -> None:
    """"A selected item with a wildcard ... overrides an unselected item if it matches the
    template specified with the wildcard." The served answer names both rows so the client
    can say why the site is launchable instead of guessing."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _put_list(runtime, admin, _PRINTED_PAIR, 0)[0] == 200
        decision = _decide(runtime, admin, "https://apps.magnacorp.com/development/projectnano")
        assert decision["launchable"] is True
        assert decision["decided_by"] == "https://*.magnacorp.com"
        assert decision["override_of"] == "https://apps.magnacorp.com"
    finally:
        runtime.close()


def test_an_unmarked_row_is_listed_but_not_launchable(tmp_path: Path) -> None:
    """A row the checkbox has not marked still decides the url - it decides it as refused.

    Reporting ``decided_by`` is what lets the dialog say "this site is in the list and
    unchecked" rather than "the list does not know this site", which are different states
    on a sortable list an administrator reads.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert (
            _put_list(
                runtime,
                admin,
                [{"template": "https://apps.magnacorp.com", "is_launchable": False}],
                0,
            )[0]
            == 200
        )
        decision = _decide(runtime, admin, "https://apps.magnacorp.com/development")
        assert decision["launchable"] is False
        assert decision["decided_by"] == "https://apps.magnacorp.com"
        assert decision["override_of"] is None
        # A site no row speaks about is refused with no row named.
        unknown = _decide(runtime, admin, "https://other.example/x")
        assert unknown["launchable"] is False
        assert unknown["decided_by"] is None
    finally:
        runtime.close()


def test_percent20_is_launchable_and_a_literal_space_never_is(tmp_path: Path) -> None:
    """"Website paths cannot contain spaces. You can include %20 in a path to represent a
    space." The served decision applies both halves: the encoded path matches, and a url
    that still carries a space matches nothing, so no row can be coaxed into launching it.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert (
            _put_list(
                runtime,
                admin,
                [
                    {
                        "template": "https://www.magnacorp.com/Rice%20B/1MCSbdcXKQ",
                        "is_launchable": True,
                    }
                ],
                0,
            )[0]
            == 200
        )
        assert (
            _decide(runtime, admin, "https://www.magnacorp.com/Rice%20B/1MCSbdcXKQ")[
                "launchable"
            ]
            is True
        )
        # The unencoded form is a different value from the one p. 4 says a path may hold,
        # and p. 4 offers no rule that would make it match.
        assert (
            _decide(runtime, admin, "https://www.magnacorp.com/Rice B/1MCSbdcXKQ")[
                "launchable"
            ]
            is False
        )
    finally:
        runtime.close()


def test_the_batch_decision_answers_one_verdict_per_url_in_order(
    tmp_path: Path,
) -> None:
    """A grid shows many websites at once (the Notebook topics of p. 4), so the batch shape
    has to keep the caller's order and answer every entry, including the blank."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _put_list(runtime, admin, _PRINTED_PAIR, 0)[0] == 200
        urls = [
            "https://www.magnacorp.com/document",
            "https://magnacorp.com",
            "",
            "https://apps.magnacorp.com",
        ]
        status, body = _request(
            runtime.app, "POST", DECISION_ROUTE, body={"urls": urls}, cookie=admin
        )
        assert status == 200, body[:400]
        decisions = _json(body)["decisions"]
        assert [decision["url"] for decision in decisions] == urls
        assert [decision["launchable"] for decision in decisions] == [True, False, False, True]
        # https://magnacorp.com is the printed refusal: "the template requires there to be
        # something between https:// and magnacorp.com".
        assert decisions[1]["decided_by"] is None
    finally:
        runtime.close()


def test_the_decision_reads_the_stored_list_and_not_the_request(tmp_path: Path) -> None:
    """A caller cannot bring its own allow list to the decision it is asking about."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _put_list(runtime, admin, [], 0)[0] == 200
        status, body = _request(
            runtime.app,
            "POST",
            DECISION_ROUTE,
            body={
                "urls": ["https://evil.example/anything"],
                "sites": [{"template": "https://*", "is_launchable": True}],
                "exception_sites": [{"template": "https://evil.example", "is_launchable": True}],
            },
            cookie=admin,
        )
        assert status == 200, body[:400]
        assert _json(body)["decisions"][0]["launchable"] is False
        assert _list(runtime, admin)["sites"] == []
    finally:
        runtime.close()


def test_the_served_verdict_equals_the_engine_verdict(tmp_path: Path) -> None:
    """The guard against two rules: for the rows the tab stored, the served decision is
    literally ``site_decision`` applied to the same rows, so the launcher and the dialog
    cannot disagree with the engine, and no future edit of one can drift from the other.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _put_list(
            runtime,
            admin,
            [
                {"template": "https://*.magnacorp.com", "is_launchable": True},
                {"template": "http://intranet.magnacorp.com/wiki", "is_launchable": False},
                {"template": "mailto:", "is_launchable": True},
                {"template": "ftp://ftp.magnacorp.com/pub", "is_launchable": True},
            ],
            0,
        )[0] == 200
        stored = parse_exception_sites(_list(runtime, admin)["sites"])
        assert stored is not None
        urls = [
            "https://www.magnacorp.com/document/RiceB",
            "http://intranet.magnacorp.com/wiki/page",
            "http://intranet.magnacorp.com",
            "mailto:desk@magnacorp.com",
            "ftp://ftp.magnacorp.com/pub/specs/a.pdf",
            "ftps://ftp.magnacorp.com/pub",
            "https://magnacorp.com",
            "telnet://host.example",
            "https://www.magnacorp.com/Rice B/x",
        ]
        status, body = _request(
            runtime.app, "POST", DECISION_ROUTE, body={"urls": urls}, cookie=admin
        )
        assert status == 200, body[:400]
        served = {
            decision["url"]: decision["launchable"]
            for decision in _json(body)["decisions"]
        }
        assert served == {url: site_decision(stored, url).launchable for url in urls}
    finally:
        runtime.close()


def test_a_decision_request_that_names_no_site_is_refused(tmp_path: Path) -> None:
    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        status, body = _request(runtime.app, "GET", DECISION_ROUTE, cookie=admin)
        assert status == 400, body[:300]
        assert _code(body) == "ADMIN_REQUEST_INVALID"
        status, body = _request(
            runtime.app, "POST", DECISION_ROUTE, body={"urls": "https://a.example/x"}, cookie=admin
        )
        assert status == 200, body[:300]  # one typed string is one url, the same shape Add takes
        assert len(_json(body)["decisions"]) == 1
        status, body = _request(
            runtime.app,
            "POST",
            DECISION_ROUTE,
            body={"urls": [f"https://h{i}.example" for i in range(201)]},
            cookie=admin,
        )
        assert status == 400, body[:300]
        assert _code(body) == "ADMIN_REQUEST_INVALID"
    finally:
        runtime.close()


# ------------------------------------------------------------ privilege (p. 3)
def test_viewing_stays_open_and_only_the_box_writes(tmp_path: Path) -> None:
    """G57530-01 p. 3, quoted at ch. 12 printed p. 3: "While all users can view these
    settings, a user must have special security privileges to edit them." Read and decision
    stay open to an account that holds no box; only the list write needs
    global.edit_admin_preferences, and granting the box is what changes the answer."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    owner = runtime.sessions.create(OWNER).session_id
    user_id = ""
    profile_ids: list[str] = []
    try:
        created = _json(
            _request(
                runtime.app,
                "POST",
                f"{ADMIN}/users",
                body={
                    "login_name": "adm005-gate",
                    "personal_name": "Adm005 Gate",
                    "password": PASSWORD,
                    "modules": ["engineering"],
                },
                cookie=owner,
            )[1]
        )["user"]
        user_id = str(created["user_id"])
        assert created["global_profile_id"] == READ_ONLY_PROFILE, created
        runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
        member = runtime.sessions.create(
            DemoUser(
                user_id, "Gate", "کاربر آزمون", "planner", frozenset({"project_admin"})
            )
        ).session_id

        assert _list(runtime, member)["sites"] == []
        assert (
            _put_list(runtime, owner, [{"template": "https://*", "is_launchable": True}], 0)[0]
            == 200
        )
        assert _decide(runtime, member, "https://anyone.example")["launchable"] is True
        status, body = _put_list(runtime, member, [], 1)
        assert status == 403, body[:300]
        assert _code(body) == "ADMIN_PERMISSION_DENIED"
        assert _list(runtime, owner)["sites"] == [
            {"template": "https://*", "is_launchable": True}
        ]

        profile_ids.append(
            str(
                _json(
                    _request(
                        runtime.app,
                        "POST",
                        f"{ADMIN}/security-profiles",
                        body={
                            "scope": "global",
                            "name": "Adm005 Site Editor",
                            "privileges": [PREFERENCES_PRIVILEGE],
                        },
                        cookie=owner,
                    )[1]
                )["profile"]["profile_id"]
            )
        )
        assert (
            _request(
                runtime.app,
                "PUT",
                f"{ADMIN}/users/{user_id}/profiles",
                body={"scope": "global", "profile_id": profile_ids[0]},
                cookie=owner,
            )[0]
            == 200
        )
        granted = _put_list(
            runtime, member, [{"template": "http://intranet.example", "is_launchable": True}], 1
        )
        assert granted[0] == 200, granted[1][:400]
        assert _json(granted[1])["sites"] == [
            {"template": "http://intranet.example", "is_launchable": True}
        ]
    finally:
        if user_id:
            status, body = _request(
                runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner
            )
            assert status == 200, (status, body[:300])
        for profile_id in profile_ids:
            status, body = _request(
                runtime.app,
                "DELETE",
                f"{ADMIN}/security-profiles/{profile_id}",
                cookie=owner,
            )
            assert status == 200, (status, body[:300])
        users = _json(_request(runtime.app, "GET", f"{ADMIN}/users", cookie=owner)[1])["users"]
        assert "adm005-gate" not in [user["login_name"] for user in users]
        profiles = _json(
            _request(
                runtime.app, "GET", f"{ADMIN}/security-profiles?scope=global", cookie=owner
            )[1]
        )["profiles"]
        assert "Adm005 Site Editor" not in [profile["name"] for profile in profiles]
        _put_list(runtime, owner, [], 2)
        runtime.close()


# ------------------------------------------------- the rest of the row survives
def test_a_list_save_leaves_every_other_preferences_field_alone(
    tmp_path: Path,
) -> None:
    """The tab is one tab of one dialog. Saving it must not touch the Options fields the
    same dialog keeps, the General tab, or the Online Help pair - the keep rule the whole-body
    write follows through ``_kept`` is what this route owes the other tabs."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        before = _request(
            runtime.app,
            "PUT",
            f"{ADMIN}/preferences",
            body={
                **_BASE,
                "expected_revision": 0,
                "invalid_document_types": ".exe, .bat",
                "online_help_url": "https://help.example/v26",
                "online_help_f1_enabled": True,
                "code_separator": "/",
                "week_start_day": "saturday",
                "industry_type": "engineering_construction",
            },
            cookie=admin,
        )
        assert before[0] == 200, before[1][:400]
        stored = _preferences(runtime, admin)
        status, body = _put_list(runtime, admin, _PRINTED_PAIR, stored["revision"])
        assert status == 200, body[:400]
        after = _preferences(runtime, admin)
        assert after["exception_sites"] == _PRINTED_PAIR
        assert after["revision"] == stored["revision"] + 1
        for field in (
            "currency",
            "unit_of_measure",
            "date_display",
            "decimal_places",
            "fiscal_year_start_month",
            "wbs_category_name",
            "invalid_document_types",
            "online_help_url",
            "online_help_f1_enabled",
            "online_help_enabled",
            "code_separator",
            "week_start_day",
            "industry_type",
            "id_lengths",
            "data_limits",
            "time_periods",
        ):
            assert after[field] == stored[field], field
    finally:
        runtime.close()


def test_a_preferences_save_that_names_no_list_keeps_the_tab_rows(tmp_path: Path) -> None:
    """The other direction of the same rule: a General-tab save comes from a dialog with no
    site control, so it keeps the list the Exception Site List tab wrote."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = _admin(runtime)
        assert _put_list(runtime, admin, _PRINTED_PAIR, 0)[0] == 200
        status, body = _request(
            runtime.app,
            "PUT",
            f"{ADMIN}/preferences",
            body={**_BASE, "expected_revision": 1, "week_start_day": "sunday"},
            cookie=admin,
        )
        assert status == 200, body[:400]
        assert _json(body)["exception_sites"] == _PRINTED_PAIR
        assert _list(runtime, admin)["sites"] == _PRINTED_PAIR
    finally:
        runtime.close()
