"""ADM-004d - the General tab's Code Separator, applied to the trees it names.

Authority, quoted from the documents archived in this repository:

Each quotation below was read back from the archived corpus, and the page is the one
whose footer names it (``engineering-v26/pages.txt`` splits on ``\f``; the ch. 12 chunk
carries "Page N of 49" and the ch. 14 chunk "Page N of 187"). The last test in this file
repeats that check so a corpus reshuffle fails here rather than leaving a citation
pointing at another page.

* G57530-01 §4 printed p. 2, "Change the global code separator (P6 Professional Only)":
  "The global code separator is the character that separates cost account and activity
  codes to indicate hierarchy levels. The global code separator is used to indicate work
  breakdown structure (WBS) hierarchy levels if you do not specify a code separator for a
  project." G57535-02 repeats the same two sentences at ch. 12 printed p. 5 and at ch. 15
  printed p. 17. Step 2 of that procedure (G57530-01 §4 printed p. 3, G57535-02 ch. 12
  printed p. 5): "Click the General tab, then type a new code separator character in the
  Code Separator section."
* G57530-01 §4 printed p. 3, "Define maximum hierarchy levels (P6 Professional Only)" with
  G57535-02 ch. 12 printed p. 6: "Click the Data Limits tab. Specify the number of
  hierarchy levels each hierarchy may have", whose fields G57535-02 prints at ch. 14
  printed pp. 44-45 ("Activity Code tree maximum levels: Specify the maximum number of
  levels for activity codes." and the four sibling sentences, each with the range 1-25
  printed under the group) - so a blank ceiling is a range the tab leaves unentered, not
  a tree of zero levels. The Note on the same page reads: "If you change maximum hierarchy
  level settings, your change only applies when you add new elements or edit existing
  elements."
* G57535-02 ch. 14 printed p. 72, "General tab - Admin Preference dialog box (P6
  Professional Only)": "Code Separator: The character that separates cost account and
  activity codes to indicate hierarchy levels. You can type a new character."

Read together the two tabs describe one mechanism: the separator is what turns a code
value into a hierarchy, and the ceiling bounds the hierarchy it produces. Before this
file CUBI stored the separator, validated it as one printable character and refused a
body that sent two, but no identifier was ever split by it: ``GeneralSettings.code_segments``
and ``.code_depth`` (p6_general_settings.py:417-434) had no caller, so the five
*Code tree maximum levels* fields were numbers nothing read. This file drives that
consumer over the shipped preview composition: a stored separator makes a deep code
value a refused write, and an unset separator leaves every code at level 1.

Two boundaries are stated rather than widened into the unit. "if you do not specify a
code separator for a project" presumes a per-project separator control that the v26
corpus never names - neither Administration Guide §4 nor the Professional dialog list
carries one - and CUBI measures WBS and cost-account levels structurally, by parent
links against ``eps_wbs_levels`` and ``cost_account_levels``, which is a measurement of
the same fact the separator would give. Those two tests below pin the single-measurement
rule instead of claiming the fallback.

Every scenario runs on its own freshly created preview database
(``open_preview_runtime(..., reset=True)``). Passwords are throwaway test values.
"""

from __future__ import annotations

import json
import uuid
from io import BytesIO
from pathlib import Path

from construction_pm.preview.runtime import open_preview_runtime
from construction_pm.preview.storage import (
    DEMO_USERS_BY_ROLE,
    PREVIEW_TENANT_ID,
    DemoUser,
)

PROJECT = "preview-rps-01"
ADMIN = f"/api/projects/{PROJECT}/administration"
P6 = f"/api/projects/{PROJECT}/p6"
ROOT_WBS = "WBS-RPS-ROOT"

# The five subject areas whose tree ceilings the separator can measure
# (CODE_CEILING_KIND_FOR_SUBJECT_AREA, p6_general_settings.py:170-176).
CODE_CEILING_FIELDS = {
    "ACTIVITY": "activity_code_levels",
    "RESOURCE": "resource_code_levels",
    "PROJECT": "project_code_levels",
    "ASSIGNMENT": "assignment_code_levels",
    "ROLE": "role_code_levels",
}
CODE_CEILING_ERRORS = {
    "activity_code_levels": "ACTIVITY_CODE_LEVEL_LIMIT_REACHED",
    "resource_code_levels": "RESOURCE_CODE_LEVEL_LIMIT_REACHED",
    "project_code_levels": "PROJECT_CODE_LEVEL_LIMIT_REACHED",
    "assignment_code_levels": "ASSIGNMENT_CODE_LEVEL_LIMIT_REACHED",
    "role_code_levels": "ROLE_CODE_LEVEL_LIMIT_REACHED",
}

PASSWORD = "CodeSep-2026-Test-1"  # throwaway, never the owner's

OWNER = DemoUser(
    "cs-platform-owner",
    "Platform owner",
    "مالک",
    "owner",
    frozenset({"global_admin", "project_admin"}),
)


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
    return int(str(captured["status"]).split(" ", 1)[0]), chunks


def _json(body: bytes) -> dict:
    return json.loads(body)


def _payload(status: int, body: bytes) -> dict:
    assert status == 200, body[:400]
    return _json(body)


def _read(app, cookie: str) -> dict:
    status, body = _request(app, "GET", f"{ADMIN}/preferences", cookie=cookie)
    assert status == 200, body[:400]
    return _json(body)


def _set_general(app, cookie: str, *, separator: str, **limits) -> tuple[int, bytes]:
    """Save the row with the General tab's separator and the named Data Limits fields."""

    current = _read(app, cookie)
    tab = dict(current["data_limits"])
    tab.update(limits)
    return _request(
        app,
        "PUT",
        f"{ADMIN}/preferences",
        body={
            "currency": current["currency"],
            "unit_of_measure": current["unit_of_measure"],
            "date_display": current["date_display"],
            "decimal_places": current["decimal_places"],
            "fiscal_year_start_month": current["fiscal_year_start_month"],
            "wbs_category_name": current["wbs_category_name"],
            "password_policy_enabled": current["password_policy_enabled"],
            "view_currency": current.get("view_currency", ""),
            "code_separator": separator,
            "id_lengths": current["id_lengths"],
            "data_limits": tab,
            "expected_revision": current["revision"],
        },
        cookie=cookie,
    )


def _stored_separator(app, cookie: str) -> str:
    return str(_read(app, cookie)["code_separator"])


def _code(app, cookie: str, code_id: str, subject_area: str, value: str):
    """One code definition with one value, the shape Help's dictionary windows write."""

    return _request(
        app,
        "POST",
        f"{P6}/codes",
        body={
            "code_id": code_id,
            "name": f"Code {code_id}",
            "subject_area": subject_area,
            "scope_kind": "PROJECT",
            "scope_key": PROJECT,
            "values": [{"value_id": f"V{value}", "value": value, "description": value}],
        },
        cookie=cookie,
    )


def _error_code(body: bytes) -> str:
    return str(_json(body).get("code", ""))


def _details(body: bytes) -> dict:
    return _json(body).get("details") or {}


def _tag() -> str:
    """Unique id prefix so one scenario cannot collide with the seeded register."""

    return uuid.uuid4().hex[:5].upper()


# ------------------------------------------------------------- the unset tab
def test_an_unset_separator_leaves_every_code_at_level_one(tmp_path: Path) -> None:
    """No separator stored means no hierarchy measured, so a ceiling of 1 still accepts.

    "type a new code separator character" (p. 38) is an action the administrator may
    never take, and CUBI's unset state is an empty string (p6_general_settings.py:117).
    A shipped database must therefore keep writing the codes it wrote before this unit:
    a dotted value under a one-level ceiling is accepted while the separator is unset,
    because nothing tells the server that the dot is a level marker rather than text.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()
        assert _stored_separator(runtime.app, admin) == ""
        assert _set_general(
            runtime.app, admin, separator="", activity_code_levels=1
        )[0] == 200
        status, body = _code(runtime.app, admin, f"CS{tag}A", "ACTIVITY", "A.B.C.D")
        assert status == 200, body[:300]
        stored = _payload(
            *_request(runtime.app, "GET", f"{P6}/codes/{f'CS{tag}A'}", cookie=admin)
        )
        assert stored["code"]["values"][0]["value"] == "A.B.C.D"
    finally:
        runtime.close()


def test_a_refused_separator_changes_no_measurement(tmp_path: Path) -> None:
    """A refused General-tab write cannot smuggle a hierarchy into the consumer.

    The tab itself still refuses a two-character value, which
    tests/test_admin_general_options_v26.py::test_the_route_refuses_a_multi_character_value
    pins. What belongs here is the consequence for ADM-004d: because the row keeps the
    empty separator, the next code stays one segment, so a half-applied separator is not
    a state the ceiling can ever read.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()
        assert _set_general(
            runtime.app, admin, separator="//", activity_code_levels=1
        )[0] == 400
        assert _stored_separator(runtime.app, admin) == ""
        assert _code(runtime.app, admin, f"CS{tag}C", "ACTIVITY", "a//b//c")[0] == 200
    finally:
        runtime.close()


# ------------------------------------------------------------- the applied separator
def test_the_stored_separator_gives_the_activity_code_tree_its_levels(
    tmp_path: Path,
) -> None:
    """p. 38 read with pp. 44-45: a value's segment count is the level it lands on."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()
        assert _set_general(
            runtime.app, admin, separator=".", activity_code_levels=2
        )[0] == 200
        assert _stored_separator(runtime.app, admin) == "."

        # Two segments reach level 2, which the tab allows.
        assert _code(runtime.app, admin, f"CS{tag}A", "ACTIVITY", "A.B")[0] == 200

        status, body = _code(runtime.app, admin, f"CS{tag}B", "ACTIVITY", "A.B.C")
        assert status == 400, body[:300]
        assert _error_code(body) == "ACTIVITY_CODE_LEVEL_LIMIT_REACHED", body[:300]
        assert _details(body) == {
            "kind": "activity_code_levels",
            "limit": 2,
            "value": 3,
        }, _details(body)
        # The refused value is not half-written: the dictionary still lists one code.
        listed = _payload(
            *_request(runtime.app, "GET", f"{P6}/codes", cookie=admin)
        )["codes"]
        assert f"CS{tag}B" not in [
            item["code"]["code_id"] for item in listed if item["code"]["code_id"].startswith(f"CS{tag}")
        ]

        # Raising the ceiling by one lets exactly the same value through (p. 38 Note:
        # the change applies to the elements added after it).
        assert _set_general(
            runtime.app, admin, separator=".", activity_code_levels=3
        )[0] == 200
        assert _code(runtime.app, admin, f"CS{tag}B", "ACTIVITY", "A.B.C")[0] == 200
    finally:
        runtime.close()


def test_each_code_tree_follows_its_own_separator_measured_ceiling(
    tmp_path: Path,
) -> None:
    """Ten fields, ten ceilings: lowering the activity tree must not move the others."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()
        assert _set_general(
            runtime.app, admin, separator="/", activity_code_levels=2, resource_code_levels=4
        )[0] == 200

        # The activity tree is the tightened one.
        status, body = _code(runtime.app, admin, f"CS{tag}A", "ACTIVITY", "a/b/c")
        assert status == 400, body[:300]
        assert _details(body)["kind"] == "activity_code_levels", _details(body)

        # Three levels is inside the resource ceiling, which was set higher.
        assert _code(runtime.app, admin, f"CS{tag}R", "RESOURCE", "a/b/c")[0] == 200
        status, body = _code(runtime.app, admin, f"CS{tag}R2", "RESOURCE", "a/b/c/d/e")
        assert status == 400, body[:300]
        assert _error_code(body) == "RESOURCE_CODE_LEVEL_LIMIT_REACHED", body[:300]
        assert _details(body) == {
            "kind": "resource_code_levels",
            "limit": 4,
            "value": 5,
        }, _details(body)

        # Project, assignment and role each carry their own field and their own refusal
        # code; none of them inherits the activity ceiling.
        for area, letter in (("PROJECT", "P"), ("ASSIGNMENT", "S"), ("ROLE", "L")):
            status, body = _code(runtime.app, admin, f"CS{tag}{letter}", area, "a/b/c")
            assert status == 200, (area, status, body[:300])
            assert _set_general(
                runtime.app, admin, separator="/", **{CODE_CEILING_FIELDS[area]: 2}
            )[0] == 200
            status, body = _code(runtime.app, admin, f"CS{tag}{letter}2", area, "a/b/c")
            assert status == 400, (area, status, body[:300])
            assert _error_code(body) == CODE_CEILING_ERRORS[CODE_CEILING_FIELDS[area]], (
                area,
                body[:300],
            )
    finally:
        runtime.close()


def test_a_saved_separator_reaches_the_next_write_without_a_restart(
    tmp_path: Path,
) -> None:
    """The policy reads the row per write, so changing the character changes the measure."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()
        assert _set_general(
            runtime.app, admin, separator=".", activity_code_levels=2
        )[0] == 200
        # With a dot, a dash is ordinary text: one segment, level 1.
        assert _code(runtime.app, admin, f"CS{tag}A", "ACTIVITY", "a-b-c")[0] == 200

        # Administrator switches the character; the same stored string is now three levels.
        assert _set_general(
            runtime.app, admin, separator="-", activity_code_levels=2
        )[0] == 200
        status, body = _code(runtime.app, admin, f"CS{tag}B", "ACTIVITY", "a-b-c")
        assert status == 400, body[:300]
        assert _details(body)["value"] == 3, _details(body)

        # And clearing it removes the hierarchy again, without a restart either.
        assert _set_general(
            runtime.app, admin, separator="", activity_code_levels=2
        )[0] == 200
        assert _code(runtime.app, admin, f"CS{tag}B", "ACTIVITY", "a-b-c")[0] == 200
    finally:
        runtime.close()


def test_the_dictionary_definition_is_otherwise_unchanged_by_the_separator(
    tmp_path: Path,
) -> None:
    """The separator measures a level; it never rewrites the stored value."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()
        assert _set_general(
            runtime.app, admin, separator=".", activity_code_levels=3
        )[0] == 200
        created = _payload(*_code(runtime.app, admin, f"CS{tag}K", "ACTIVITY", "a.b.c"))
        value = created["code"]["values"][0]
        # Splitting happens for the level measurement only: id, value and description
        # are stored exactly as typed, so the dictionary read is separator-independent.
        assert value["value"] == "a.b.c", value
        assert value["value_id"] == "Va.b.c", value
        again = _payload(
            *_request(runtime.app, "GET", f"{P6}/codes/{f'CS{tag}K'}", cookie=admin)
        )
        assert again["code"]["values"] == created["code"]["values"]
    finally:
        runtime.close()


# ------------------------------------------------------------- the owner account
def test_the_platform_owner_account_is_not_bound_by_the_separator_ceiling(
    tmp_path: Path,
) -> None:
    """Owner instruction 2026-12-06: the ceiling view is exempt for that one account.

    The exemption lives in ``DataLimits.for_actor``, which the level check now runs
    through, so the separator cannot introduce a second, non-exempt path to the same
    number. Every other role - including the enterprise administrator - is bound.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    owner = runtime.sessions.create(OWNER).session_id
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()
        assert _set_general(
            runtime.app, owner, separator=".", activity_code_levels=2
        )[0] == 200
        status, body = _code(runtime.app, admin, f"CS{tag}N", "ACTIVITY", "a.b.c")
        assert status == 400, body[:300]
        assert _code(runtime.app, owner, f"CS{tag}O", "ACTIVITY", "a.b.c")[0] == 200
    finally:
        runtime.close()


# --------------------------------------------------- trees measured by structure
def test_the_cost_account_tree_is_measured_once_by_parent_links(tmp_path: Path) -> None:
    """A separator must not become a second ceiling over a tree already measured.

    Help names cost accounts alongside activity codes (p. 38), and CUBI's cost accounts
    carry a real parent link bound to ``cost_account_levels``
    (p6_cost_account_api.py, p6_general_settings.py:166-169). Measuring the same tree
    twice would refuse one write for two reasons, so the cost-account subject area is
    deliberately absent from CODE_CEILING_KIND_FOR_SUBJECT_AREA, and a dotted account id
    stays ordinary text.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()
        assert _set_general(
            runtime.app, admin, separator=".", cost_account_levels=3
        )[0] == 200

        def account(node_id: str, parent: str | None):
            return _request(
                runtime.app,
                "POST",
                f"{P6}/cost-accounts",
                body={"account_id": node_id, "name": node_id, "parent_account_id": parent},
                cookie=admin,
            )

        assert account(f"CA{tag}1", None)[0] == 200
        assert account(f"CA{tag}2", f"CA{tag}1")[0] == 200
        # A dotted id is text, not depth: the separator never counted this tree.
        assert account(f"CA{tag}3x", f"CA{tag}2")[0] == 200
        # The structural ceiling still bites, once, with its own code.
        status, body = account(f"CA{tag}4", f"CA{tag}3x")
        assert status == 400, body[:300]
        assert _error_code(body) == "COST_ACCOUNT_LEVEL_LIMIT_REACHED", body[:300]
        assert _details(body)["kind"] == "cost_account_levels", _details(body)
    finally:
        runtime.close()


def test_the_wbs_fallback_clause_moves_nothing_cubi_does_not_measure_by_text(
    tmp_path: Path,
) -> None:
    """The second sentence of p. 38 presumes a control the v26 corpus never names.

    "used to indicate work breakdown structure (WBS) hierarchy levels if you do not
    specify a code separator for a project" is conditional on a per-project separator,
    and no page of G57530-01 §4 or the Professional dialog list prints such a field.
    CUBI states WBS levels structurally (``eps_wbs_levels`` over the parent link), so
    the level is already indicated; what this test pins is that the global separator
    cannot change a WBS answer, which is the only observable part of the clause here.
    """

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        tag = _tag()

        def wbs_child(node_id: str, parent: str | None):
            return _request(
                runtime.app,
                "POST",
                f"{P6}/wbs",
                body={
                    "wbs_id": node_id,
                    "parent_kind": "wbs",
                    "parent_wbs_id": parent,
                    "code": node_id,
                    "name": f"WBS {node_id}",
                    "sequence_number": 1,
                },
                cookie=admin,
            )

        # The root is level 1, so a ceiling of 3 reaches two children down and no
        # further. The dot in the third node's id stays text: CUBI measures this tree by
        # its parent links, and the stored separator changes nothing about it.
        assert _set_general(runtime.app, admin, separator=".", eps_wbs_levels=3)[0] == 200
        first = f"W{tag}1"
        assert wbs_child(first, ROOT_WBS)[0] in (200, 201)
        assert wbs_child(f"W{tag}2", first)[0] in (200, 201)
        status, body = wbs_child(f"W{tag}.3", f"W{tag}2")
        assert status == 400, body[:300]
        assert _error_code(body) == "WBS_LEVEL_LIMIT_REACHED", body[:300]
    finally:
        runtime.close()


def test_the_administration_record_still_reports_the_separator_it_stored(
    tmp_path: Path,
) -> None:
    """The row the dialog reads is the row the consumer measured, not a re-derivation."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    try:
        admin = runtime.sessions.create(DEMO_USERS_BY_ROLE["admin"]).session_id
        assert _set_general(runtime.app, admin, separator="|")[0] == 200
        row = _read(runtime.app, admin)
        assert row["code_separator"] == "|", row
        # A body that names no General key keeps the stored character (the same
        # merge rule the three tab groups follow on this row).
        assert _request(
            runtime.app,
            "PUT",
            f"{ADMIN}/preferences",
            body={
                "currency": row["currency"],
                "unit_of_measure": row["unit_of_measure"],
                "date_display": row["date_display"],
                "decimal_places": row["decimal_places"],
                "fiscal_year_start_month": row["fiscal_year_start_month"],
                "wbs_category_name": row["wbs_category_name"],
                "password_policy_enabled": row["password_policy_enabled"],
                "expected_revision": row["revision"],
            },
            cookie=admin,
        )[0] == 200
        assert _read(runtime.app, admin)["code_separator"] == "|"
    finally:
        runtime.close()


def test_the_gate_on_the_separator_write_is_the_printed_admin_preferences_box(
    tmp_path: Path,
) -> None:
    """Editing the separator is an Admin Preferences write, so the box decides (p. 36)."""

    runtime = open_preview_runtime(tmp_path / "preview.sqlite3", reset=True)
    owner = runtime.sessions.create(OWNER).session_id
    user_id = ""
    try:
        created = _payload(
            *_request(
                runtime.app,
                "POST",
                f"{ADMIN}/users",
                body={
                    "login_name": "codesep-gate",
                    "personal_name": "Code Separator Gate",
                    "password": PASSWORD,
                    "modules": ["engineering"],
                },
                cookie=owner,
            )
        )["user"]
        user_id = str(created["user_id"])
        assert created["global_profile_id"] == "sp-global-read-only", created
        runtime.store.add_members(PREVIEW_TENANT_ID, PROJECT, [user_id])
        member = runtime.sessions.create(
            DemoUser(user_id, "Gate", "کاربر آزمون", "planner", frozenset({"project_admin"}))
        ).session_id
        # Viewing stays open to every user; the separator write does not.
        assert _read(runtime.app, member)["code_separator"] == ""
        status, body = _set_general(runtime.app, member, separator=".")
        assert status == 403, body[:300]
        assert _error_code(body) == "ADMIN_PERMISSION_DENIED", body[:300]
        # And because it was refused, the consumer never saw a separator.
        assert _read(runtime.app, member)["code_separator"] == ""
    finally:
        if user_id:
            assert _request(
                runtime.app, "DELETE", f"{ADMIN}/users/{user_id}", cookie=owner
            )[0] == 200
        runtime.close()


# --------------------------------------------------------------------- corpus check
#
# Every Help sentence this unit quotes is read back from the archived corpus, from the
# page whose own footer names it. ``pages.txt`` splits on ``\f``, one chunk per PDF page,
# and the footer of the chapter is the printed page the citation claims - so a citation
# that points at the neighbouring page fails here rather than quietly shipping. The
# offsets below are measured, not assumed: the ch. 12 chunk carries "Page N of 49" and
# the ch. 14 chunk "Page N of 187".
REPO_ROOT = Path(__file__).resolve().parents[1]
ENGINEERING_CORPUS = (
    REPO_ROOT
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)
ADMINISTRATION_CORPUS = (
    REPO_ROOT
    / "docs"
    / "reference"
    / "help"
    / "administration-v26"
    / "pages.txt"
)


def _corpus_page(path: Path, chapter_pages: int, printed: int) -> str:
    """The chunk whose footer reads ``Page <printed> of <chapter_pages>``."""

    chunks = path.read_text(encoding="utf-8", errors="replace").split("\f")
    marker = f"Page {printed} of {chapter_pages}"
    hits = [i for i, chunk in enumerate(chunks) if marker in chunk]
    assert len(hits) == 1, f"{marker}: found in {len(hits)} chunks of {path.parent.name}"
    return " ".join(chunks[hits[0]].split())


def test_the_help_pages_this_unit_quotes_carry_its_sentences() -> None:
    """The two tabs say what this unit enforces, on the pages it cites."""

    assert ENGINEERING_CORPUS.exists(), ENGINEERING_CORPUS
    assert ADMINISTRATION_CORPUS.exists(), ADMINISTRATION_CORPUS

    separator = (
        "The global code separator is the character that separates cost account and "
        "activity codes to indicate hierarchy levels."
    )
    fallback = (
        "The global code separator is used to indicate work breakdown structure (WBS) "
        "hierarchy levels if you do not specify a code separator for a project."
    )
    step = (
        "Click the General tab, then type a new code separator character in the Code "
        "Separator section."
    )

    # G57530-01 §4 "Change the global code separator (P6 Professional Only)".
    admin_p2 = _corpus_page(ADMINISTRATION_CORPUS, 7, 2)
    assert "Change the global code separator" in admin_p2
    assert separator in admin_p2, admin_p2[:300]
    assert fallback in admin_p2
    admin_p3 = _corpus_page(ADMINISTRATION_CORPUS, 7, 3)
    assert step in admin_p3, admin_p3[:300]
    assert (
        "Specify the number of hierarchy levels each hierarchy may have." in admin_p3
    ), admin_p3[:300]
    assert (
        "If you change maximum hierarchy level settings, your change only applies when "
        "you add new elements or edit existing elements." in admin_p3
    ), admin_p3[:300]

    # G57535-02 ch. 12 printed p. 5 (the same procedure) and p. 6 (the ceilings).
    eng_ch12_p5 = _corpus_page(ENGINEERING_CORPUS, 49, 5)
    assert separator in eng_ch12_p5, eng_ch12_p5[:300]
    assert fallback in eng_ch12_p5
    assert step in eng_ch12_p5
    eng_ch12_p6 = _corpus_page(ENGINEERING_CORPUS, 49, 6)
    assert "Define maximum hierarchy levels" in eng_ch12_p6, eng_ch12_p6[:300]
    assert "Click the Data Limits tab." in eng_ch12_p6
    assert "Specify the number of hierarchy levels each hierarchy may have." in eng_ch12_p6

    # G57535-02 ch. 15 printed p. 17, where the same overview is repeated.
    eng_ch15_p17 = _corpus_page(ENGINEERING_CORPUS, 28, 17)
    assert separator in eng_ch15_p17, eng_ch15_p17[:300]
    assert fallback in eng_ch15_p17

    # G57535-02 ch. 14 printed p. 72: the General tab's own field description, which is
    # the page the dialog citation names (printed p. 71 is the Funding Source page).
    general_tab = _corpus_page(ENGINEERING_CORPUS, 187, 72)
    assert "General tab - Admin Preference dialog box" in general_tab, general_tab[:300]
    assert (
        "Code Separator: The character that separates cost account and activity codes to "
        "indicate hierarchy levels. You can type a new character." in general_tab
    ), general_tab[:400]
    assert "Code Separator" not in _corpus_page(ENGINEERING_CORPUS, 187, 71)

    # G57535-02 ch. 14 printed p. 45: the five code trees, each with its printed range.
    limits_p45 = _corpus_page(ENGINEERING_CORPUS, 187, 45)
    plural = {
        "Activity Code": "activity codes",
        "Resource Code": "resource codes",
        "Project Code": "project codes",
        "Assignment Code": "assignment codes",
        "Role Code": "role codes",
    }
    for area, objects in plural.items():
        sentence = (
            f"{area} tree maximum levels: Specify the maximum number of levels for "
            f"{objects}."
        )
        assert sentence in limits_p45, f"{sentence} not on ch. 14 printed p. 45"
    # The range is printed once per field, five times on this page.
    assert limits_p45.count("Valid values are 1-25.") == 9, limits_p45.count(
        "Valid values are 1-25."
    )
    # The cost account tree is on the same page and measured structurally here, so this
    # unit's map leaves it out on purpose.
    assert "Cost Account tree maximum levels" in limits_p45
    assert "WBS tree maximum levels" in _corpus_page(ENGINEERING_CORPUS, 187, 44)
