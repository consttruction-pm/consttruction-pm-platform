"""The Chapter 8 privilege matrix, applied to the routes that own each command.

Three things are pinned here, in increasing distance from the reference product:

1. :class:`construction_pm.privilege_gates.GATE_RULES` — which mutation route is
   the one each privilege box governs, and that the citation on each rule is the
   page of the committed help text that actually carries that box;
2. ``evaluate_gate`` — the precedence Chapter 8 sets (owner, superuser profile,
   assigned profiles, and only then the legacy coarse role);
3. the boundary of the change: a write the guide does not pair with a box, and any
   read outside chapter 10's activity-code namespace, is left to the coarse policy.

Chapter 10 (p. 84) is the exception the last line used to cover: "The EPS-level
activity codes that a user has access to is based on their project access", which is
a rule about a read, so ``project_access_route`` and ``evaluate_project_access_gate``
below carry it. The same paragraph is committed at G57535-02 p. 503.

Runtime behaviour against the real WSGI app is covered by
``tests/test_privilege_gates_http.py``.

Guide basis: Administration Guide G57530-01, Chapter 8, PDF pp. 58-78; the same
chapter is committed as P6 Professional Help G57535-02, Chapter 12, PDF
pp. 481-495.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from construction_pm.application.authorization import (
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
)
from construction_pm.privilege_gates import (
    BRIDGE_PERMISSION,
    ENGINEERING_MODULE,
    ENGINEERING_PATH_PREFIXES,
    GATE_RULES,
    MATRIX_ADMIN_ROLE,
    MATRIX_WRITE_ROLE,
    MODULE_DENIED,
    MODULE_HELP_PAGE,
    MODULE_UNLISTED,
    MODULE_V26_PAGE,
    PRIVILEGE_DENIED,
    PROJECT_ACCESS_HELP_PAGE,
    PROJECT_ACCESS_KEY,
    PROJECT_ACCESS_LABEL,
    PROJECT_ACCESS_V26_PAGE,
    RoutePrivilege,
    _V26_PAGES,
    denial_detail,
    evaluate_gate,
    evaluate_module_gate,
    evaluate_project_access_gate,
    is_engineering_path,
    matrix_role_tokens,
    module_denial_detail,
    project_access_route,
    route_privilege,
)
from construction_pm.security_privileges import (
    GLOBAL_SCOPE,
    MODULE_KEYS,
    MODULES,
    PRIVILEGE_BY_KEY,
    PROJECT_SCOPE,
)
from construction_pm.security_profiles import TargetUser

HELP_TEXT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "reference"
    / "help"
    / "engineering-v26"
    / "pages.txt"
)

# The chapter-12 sections, verified by reading the headings out of the committed
# text. Everything a gate cites must fall inside them.
GLOBAL_DEFINITIONS_START = 482
PROJECT_DEFINITIONS_START = 488
CHAPTER_END = 495


class _FakeProfiles:
    """The three answers ``evaluate_gate`` asks of the profile service."""

    def __init__(
        self,
        granted: frozenset[str] = frozenset(),
        assigned: tuple[str, ...] = (),
    ) -> None:
        self.granted = granted
        self.assigned = assigned
        self.asked: list[tuple[str, str]] = []

    def can(self, target: TargetUser, key: str, project_id: str = "") -> bool:
        self.asked.append((key, project_id))
        return key in self.granted

    def assigned_profile_ids(
        self, target: TargetUser, scope: str, project_id: str = ""
    ) -> tuple[str, ...]:
        return self.assigned if scope == GLOBAL_SCOPE else ()


def _route(key: str, project_id: str = "p1") -> RoutePrivilege:
    definition = PRIVILEGE_BY_KEY[key]
    return RoutePrivilege(
        key=key,
        route=f"POST /api/projects/<id>/p6/{key.rsplit('.', 1)[-1]}",
        help_page=definition.page,
        v26_page=_V26_PAGES[key],
    )


def _target(*, owner: bool = False) -> TargetUser:
    roles = frozenset({"global_admin", "project_admin"}) if owner else frozenset({"planner"})
    return TargetUser("u-1" if owner else "u-2", "t-1", roles)


# ---------------------------------------------------------------- the table


@pytest.mark.parametrize(
    "method, path, body, expected",
    [
        ("POST", "/api/projects/p1/p6/activities", b"", "project.add_edit_activities_except_relationships"),
        ("PATCH", "/api/projects/p1/p6/activities/A-100", b"", "project.add_edit_activities_except_relationships"),
        ("DELETE", "/api/projects/p1/p6/activities/A-100", b"", "project.delete_activities"),
        ("POST", "/api/projects/p1/p6/relationships", b"", "project.add_edit_delete_activity_relationships"),
        ("DELETE", "/api/projects/p1/p6/relationships/r-1", b"", "project.add_edit_delete_activity_relationships"),
        ("POST", "/api/projects/p1/p6/wbs", b"", "project.add_edit_delete_wbs_except_costs"),
        ("PUT", "/api/projects/p1/p6/wbs/w-1", b"", "project.add_edit_delete_wbs_except_costs"),
        ("POST", "/api/projects/p1/p6/issues", b"", "project.add_edit_delete_issues"),
        ("POST", "/api/projects/p1/p6/expenses", b"", "project.add_edit_delete_expenses"),
        ("POST", "/api/projects/p1/p6/baselines", b"", "project.add_edit_delete_project_baselines"),
        ("POST", "/api/projects/p1/p6/baselines/capture", b"", "project.add_edit_delete_project_baselines"),
        ("POST", "/api/projects/p1/p6/baselines/bl-1/update/apply", b"", "project.run_baseline_update"),
        # p. 70 gives the Update Baselines wizard one box, so its preview step is
        # inside that box too rather than free.
        ("POST", "/api/projects/p1/p6/baselines/bl-1/update/preview", b"", "project.run_baseline_update"),
        ("POST", "/api/projects/p1/p6/codes", b"", "project.add_project_activity_codes"),
        ("POST", "/api/projects/p1/p6/code-assignments", b"", "project.edit_project_activity_codes"),
        ("DELETE", "/api/projects/p1/p6/code-assignments", b"", "project.edit_project_activity_codes"),
        ("POST", "/api/projects/p1/p6/layouts", b"", "project.add_edit_delete_project_level_layouts"),
        ("PATCH", "/api/projects/p1", b"", "project.edit_project_details_except_costs"),
        # SC-41: the register's own row delete. Chapter 8 gives it a box of its own on the
        # same page as Add Projects ("Delete Projects option", pages.txt:26363).
        ("DELETE", "/api/projects/p1", b"", "project.delete_projects"),
        ("POST", "/api/projects/p1/p6/resources", b"", "global.add_resources"),
        ("PATCH", "/api/projects/p1/p6/resources/r-1", b"", "global.edit_resources"),
        ("DELETE", "/api/projects/p1/p6/resources/r-1", b"", "global.delete_resources"),
        ("POST", "/api/projects/p1/p6/roles", b"", "global.add_edit_delete_roles"),
        ("POST", "/api/projects/p1/p6/cost-accounts", b"", "global.add_edit_delete_cost_accounts"),
        ("POST", "/api/projects/p1/p6/obs-nodes", b"", "global.add_edit_delete_obs"),
        ("POST", "/api/projects/p1/p6/udfs", b"", "global.add_edit_delete_user_defined_fields"),
        # Families beside /p6 (p. 68 risks and thresholds, p. 69 documents).
        ("POST", "/api/projects/p1/risks", b"", "project.add_edit_delete_risks"),
        ("DELETE", "/api/projects/p1/risks/r-1", b"", "project.add_edit_delete_risks"),
        ("POST", "/api/projects/p1/thresholds", b"", "project.add_edit_delete_issues"),
        ("POST", "/api/projects/p1/documents", b"", "project.add_edit_delete_documents"),
        ("POST", "/api/projects/p1/documents/d-1/content", b"", "project.add_edit_delete_documents"),
        # Ch.14 gives the external-application dictionary two owners: the tenant-wide list
        # is administered by "Administer Global External Applications" (v26 p.485) and the
        # rows under the literal /project segment by "Administer Project External
        # Applications" (p.489). The first segment decides, so a global entry whose *name*
        # merely begins with "project" stays in the global box.
        ("POST", "/api/projects/p1/external-applications", b"", "global.administer_global_external_applications"),
        ("PUT", "/api/projects/p1/external-applications/Calculator", b"", "global.administer_global_external_applications"),
        ("DELETE", "/api/projects/p1/external-applications/Calculator?expected_revision=2", b"", "global.administer_global_external_applications"),
        ("POST", "/api/projects/p1/external-applications/project", b"", "project.administer_project_external_applications"),
        ("PATCH", "/api/projects/p1/external-applications/project/Scheduler", b"", "project.administer_project_external_applications"),
        ("POST", "/api/projects/p1/external-applications/project-sync", b"", "global.administer_global_external_applications"),
        # Under /p6: project calendars (p. 68) and the financial-period register
        # whose box is global (p. 67).
        ("POST", "/api/projects/p1/p6/calendars", b"", "project.add_edit_delete_project_calendars"),
        ("DELETE", "/api/projects/p1/p6/calendars/c-1", b"", "project.add_edit_delete_project_calendars"),
        ("POST", "/api/projects/p1/p6/financial-periods", b"", "global.add_edit_delete_financial_period_calendars"),
        # TOOLS-006: Ch.11's procedure names the box for this window -- "To apply top-down
        # estimations to a project, you must have the "Add/Edit Activities Except Relationships"
        # privilege, which is set in the Security Profiles dialog box." (printed "Page 29 of 31").
        # Writing the estimated weights is the first step of that same procedure, so it is gated
        # with the apply rather than left free.
        ("PUT", "/api/projects/p1/p6/top-down-estimation/weights", b"", "project.add_edit_activities_except_relationships"),
        # The namespace is gated as one window, so its Function Point calculator travels with the
        # apply: a POST there is a step of the procedure the box governs, not a browsing read.
        ("POST", "/api/projects/p1/p6/top-down-estimation/function-points", b"", "project.add_edit_activities_except_relationships"),
        ("POST", "/api/projects/p1/p6/top-down-estimation/plan", b"", "project.add_edit_activities_except_relationships"),
        ("POST", "/api/projects/p1/p6/top-down-estimation/save", b"", "project.add_edit_activities_except_relationships"),
        ("POST", "/api/projects/p1/p6/top-down-estimation/apply", b"", "project.add_edit_activities_except_relationships"),
        ("POST", "/api/projects/p1/p6/top-down-estimation/history/td-1/apply", b"", "project.add_edit_activities_except_relationships"),
        ("DELETE", "/api/projects/p1/p6/top-down-estimation/weights?scope_kind=activity&scope_id=A-1", b"", "project.add_edit_activities_except_relationships"),
    ],
)
def test_each_command_route_names_its_privilege(
    method: str, path: str, body: bytes, expected: str
) -> None:
    route = route_privilege(method, path, body)
    assert route is not None, (method, path)
    assert route.key == expected


def test_the_journal_route_follows_the_operation_it_carries() -> None:
    """One route, three of the guide's boxes (p. 72).

    ``POST /p6/activity-operations`` is the durable journal behind Activity
    create, edit and Delete; the guide gives Delete Activities its own box, so
    the body decides which box the request needs.
    """

    path = "/api/projects/p1/p6/activity-operations"
    assert route_privilege("POST", path, b'{"operation": "delete"}').key == (
        "project.delete_activities"
    )
    assert route_privilege("POST", path, b'{"operation": "update"}').key == (
        "project.add_edit_activities_except_relationships"
    )
    assert route_privilege("POST", path, b'{"operation": ["create", "delete"]}').key == (
        "project.delete_activities"
    )
    # A body that is not JSON, or that names nothing, stays on the edit box: the
    # route's own parser reports the malformed request.
    assert route_privilege("POST", path, b"not json").key == (
        "project.add_edit_activities_except_relationships"
    )
    assert route_privilege("POST", path, b"").key == (
        "project.add_edit_activities_except_relationships"
    )


def test_the_code_route_follows_the_scope_and_subject_area_the_body_carries() -> None:
    """D-727 / ADM-004p: one route, five of the guide's boxes (p. 63).

    Help puts "Create global activity codes" under Enterprise > Activity Codes
    (engineering-v26 pp. 145-148) and Chapter 8 gives that window Add, Edit and
    Delete Global Activity Codes (p. 63), while "Add Activity Codes" (p. 70) owns
    the project dictionary. CUBI has no tenant-shaped route family, so the record's
    own ``scope_kind`` decides which family answers the write - the same shape
    ``_requests_all_users`` already ships for global change definitions.
    """

    for verb, body, expected in (
        ("POST", b"", "project.add_project_activity_codes"),
        ("POST", b'{"scope_kind": "PROJECT"}', "project.add_project_activity_codes"),
        ("POST", b'{"scope_kind": "EPS"}', "project.add_project_activity_codes"),
        ("POST", b'{"scope_kind": "GLOBAL"}', "global.add_global_activity_codes"),
        ("POST", b'{"scope_kind": " global "}', "global.add_global_activity_codes"),
        # The activity family is what the p.63 boxes are worded for, and a body that names no
        # subject area is the Codes tab's own create (createActivityCodeDefinition sends
        # "ACTIVITY", workspace-codes.ts:318), so an absent area belongs to it too.
        ("POST", b'{"scope_kind": "GLOBAL", "subject_area": "ACTIVITY"}', "global.add_global_activity_codes"),
        ("POST", b'{"scope_kind": "GLOBAL", "subject_area": " activity "}', "global.add_global_activity_codes"),
        ("PATCH", b'{"scope_kind": "GLOBAL"}', "global.edit_global_activity_codes"),
        ("PUT", b'{"scope_kind": "GLOBAL"}', "global.edit_global_activity_codes"),
        ("DELETE", b'{"scope_kind": "GLOBAL", "subject_area": "Activity"}', "global.delete_global_activity_codes"),
        # A body that names the project, or names nothing, keeps the project box the
        # route has always cost - including for the verbs CUBI has no handler for yet.
        ("PATCH", b'{"scope_kind": "PROJECT"}', "project.add_project_activity_codes"),
        ("DELETE", b"", "project.add_project_activity_codes"),
        ("POST", b"{not json", "project.add_project_activity_codes"),
        ("POST", b"[1,2]", "project.add_project_activity_codes"),
        # The other four dictionaries Ch.12 puts on p.64 (Add Project Codes, Add Assignment
        # Codes, Add Resource Codes, Add Role Codes) reach the tenant catalogue through the same
        # body field, and their v26 pages are unmeasured here. Refusing one of those writes for
        # a Global Activity Codes box would name a box that does not govern it -
        # sp-resource-manager is seeded global.edit_resource_codes and holds no activity-code
        # box (security_profiles.py:315) - so the subject area holds them on the route's own box
        # until the booking that re-binds the Dictionaries windows measures them.
        ("POST", b'{"scope_kind": "GLOBAL", "subject_area": "RESOURCE"}', "project.add_project_activity_codes"),
        ("POST", b'{"scope_kind": "GLOBAL", "subject_area": "project"}', "project.add_project_activity_codes"),
        ("DELETE", b'{"scope_kind": "GLOBAL", "subject_area": "assignment"}', "project.add_project_activity_codes"),
        ("POST", b'{"scope_kind": "GLOBAL", "subject_area": ""}', "global.add_global_activity_codes"),
        ("POST", b'{"subject_area": "RESOURCE"}', "project.add_project_activity_codes"),
    ):
        route = route_privilege(verb, "/api/projects/p1/p6/codes/PHASE", body)
        assert route is not None, (verb, body)
        assert route.key == expected, (verb, body)

    glob = route_privilege("POST", "/api/projects/p1/p6/codes", b'{"scope_kind": "GLOBAL"}')
    assert (glob.help_page, glob.v26_page) == (63, 483)
    assert glob.scope == GLOBAL_SCOPE
    # The bridge that carries the box into the application service asks the
    # administration family for a global box, which is what the write enforces.
    assert matrix_role_tokens(glob) == frozenset({MATRIX_ADMIN_ROLE})
    assert glob.as_dict()["privilege_label"] == "Add Global Activity Codes"
    project = route_privilege("POST", "/api/projects/p1/p6/codes", b"")
    assert (project.help_page, project.v26_page) == (70, 490)
    assert project.scope == PROJECT_SCOPE
    assert matrix_role_tokens(project) == frozenset({MATRIX_WRITE_ROLE})
    # A Global resource code is a tenant row (the route files it there either way) but is
    # gated by the box the route has always cost, so its citation stays on p. 70.
    resource = route_privilege(
        "POST", "/api/projects/p1/p6/codes", b'{"scope_kind": "GLOBAL", "subject_area": "RESOURCE"}'
    )
    assert (resource.help_page, resource.v26_page) == (70, 490)
    assert resource.scope == PROJECT_SCOPE
    # Reads keep to chapter 10's access rule; the diversion says nothing about them.
    assert route_privilege("GET", "/api/projects/p1/p6/codes", b"") is None
    assert route_privilege("GET", "/api/projects/p1/p6/codes/PHASE", b"") is None


@pytest.mark.parametrize(
    "method, path",
    [
        # Reads are not what a privilege box describes (pp. 61-73 list commands).
        ("GET", "/api/projects/p1/p6/activities"),
        ("GET", "/api/projects/p1/p6/wbs"),
        ("GET", "/api/projects/p1/p6/baselines"),
        ("GET", "/api/projects/p1/risks"),
        ("GET", "/api/projects/p1/documents"),
        ("GET", "/api/projects/p1/p6/financial-periods"),
        # Ch.11 gates the apply of a top-down estimate, not the dialog: browsing the WBS, the
        # current units and the stored estimates stays on the ordinary project read.
        ("GET", "/api/projects/p1/p6/top-down-estimation"),
        ("GET", "/api/projects/p1/p6/top-down-estimation/catalogue"),
        ("GET", "/api/projects/p1/p6/top-down-estimation/weights"),
        ("GET", "/api/projects/p1/p6/top-down-estimation/history"),
        # Ch.11 lets any user open Tools and launch what the administrator defined, so the
        # menu and the launch payload are reads; only the dictionary writes cost a box.
        ("GET", "/api/projects/p1/external-applications"),
        ("GET", "/api/projects/p1/external-applications/menu"),
        ("GET", "/api/projects/p1/external-applications/Calculator/resolve"),
        # Routes the guide gives no distinct box, or whose CUBI shape is wider
        # than the box, stay on the coarse policy. See the module docstring.
        ("POST", "/api/projects/p1/p6/resource-assignments"),
        ("POST", "/api/projects/p1/p6/constraints"),
        ("POST", "/api/projects/p1/p6/interchange/xml/import"),
        ("POST", "/api/projects/p1/administration/users"),
        ("POST", "/api/other"),
        ("PATCH", "/api/projects/p1/status"),
    ],
)
def test_routes_the_guide_does_not_name_are_left_alone(method: str, path: str) -> None:
    assert route_privilege(method, path, b"") is None


def test_a_path_without_a_project_or_an_unknown_shape_never_matches() -> None:
    assert route_privilege("POST", "/api/projects/", b"") is None
    assert route_privilege("POST", "/health", b"") is None
    assert route_privilege("", "/api/projects/p1/p6/wbs", b"") is None


def test_every_rule_cites_a_real_privilege_of_the_catalogue() -> None:
    """No gate may invent a box the guide does not have."""

    assert len(GATE_RULES) >= 18
    for rule in GATE_RULES:
        definition = PRIVILEGE_BY_KEY.get(rule.key)
        assert definition is not None, rule.key
        assert rule.help_page == definition.page, rule.key
        assert rule.v26_page == _V26_PAGES[rule.key], rule.key
        assert GLOBAL_DEFINITIONS_START <= rule.v26_page <= CHAPTER_END, rule.key
        # A global box cannot be cited from the project section and back.
        section = (
            GLOBAL_DEFINITIONS_START
            if definition.scope == GLOBAL_SCOPE
            else PROJECT_DEFINITIONS_START
        )
        assert rule.v26_page >= section, rule.key
        assert rule.methods <= {"POST", "PUT", "PATCH", "DELETE"}, rule.key


def test_the_cited_page_of_the_committed_help_carries_the_box() -> None:
    """Every citation in the table is re-read from the reference text.

    The guide writes each box as "<name> option" followed by "Determines whether
    …", so the check looks for that heading on the recorded page and fails if the
    page ever moves.
    """

    pages = io.open(HELP_TEXT, encoding="utf-8", errors="replace").read().split("\f")
    assert len(pages) > CHAPTER_END
    headings = {
        GLOBAL_DEFINITIONS_START: "Global Privilege Definitions (P6 Professional Only)",
        PROJECT_DEFINITIONS_START: "Project Privilege Definitions (P6 Professional Only)",
    }
    for page, heading in headings.items():
        assert heading in pages[page - 1], heading

    for rule in GATE_RULES:
        definition = PRIVILEGE_BY_KEY[rule.key]
        body = pages[rule.v26_page - 1].lower()
        assert definition.label_en.lower() in body, (
            rule.key,
            rule.v26_page,
            definition.label_en,
        )


def test_the_project_row_branches_cite_the_page_that_actually_carries_their_boxes() -> None:
    """The two project-row verbs are matched before ``GATE_RULES`` is read.

    Both live in :func:`route_privilege` directly, so neither is covered by the loop
    above. SC-41 adds the second of them, and the pair is re-read from the committed
    text here: the recorded page must carry the box heading the gate reports, and the
    pages either side of it must not, so a citation cannot drift onto a neighbour.
    """

    pages = io.open(HELP_TEXT, encoding="utf-8", errors="replace").read().split("\f")
    for method, key in (
        ("PATCH", "project.edit_project_details_except_costs"),
        ("DELETE", "project.delete_projects"),
    ):
        route = route_privilege(method, "/api/projects/p1", b"")
        assert route is not None, method
        assert route.key == key, (method, route.key)
        definition = PRIVILEGE_BY_KEY[key]
        assert route.help_page == definition.page, key
        assert route.v26_page == _V26_PAGES[key], key
        assert GLOBAL_DEFINITIONS_START <= route.v26_page <= CHAPTER_END, key
        body = pages[route.v26_page - 1].lower()
        assert f"{definition.label_en.lower()} option" in body, (
            key,
            route.v26_page,
            definition.label_en,
        )
        assert f"{definition.label_en.lower()} option" not in pages[
            route.v26_page - 2
        ].lower(), key
        assert f"{definition.label_en.lower()} option" not in pages[
            route.v26_page
        ].lower(), key


def test_the_derived_project_box_route_cites_the_page_that_actually_carries_it() -> None:
    """The /project half of the dictionary is decided at match time, not in the table.

    Because no :class:`_Rule` carries its key, the paired page check above never sees it, so
    this reads the citation back out of the committed text directly: the box, its sentence,
    and the section it belongs to.
    """

    pages = io.open(HELP_TEXT, encoding="utf-8", errors="replace").read().split("\f")

    def flatten(page: int) -> str:
        return " ".join(pages[page - 1].split())

    project = route_privilege("POST", "/api/projects/p1/external-applications/project", b"")
    assert project.key == "project.administer_project_external_applications"
    assert project.scope == PROJECT_SCOPE
    assert project.v26_page == 489
    assert project.v26_page >= PROJECT_DEFINITIONS_START
    assert "Administer Project External Applications option" in flatten(project.v26_page)
    assert "enable users to modify entries in the External Applications" in flatten(
        project.v26_page
    )

    glob = route_privilege("POST", "/api/projects/p1/external-applications", b"")
    assert glob.key == "global.administer_global_external_applications"
    assert glob.scope == GLOBAL_SCOPE
    assert glob.v26_page == 485
    assert glob.help_page == PRIVILEGE_BY_KEY[glob.key].page
    assert "Administer Global External Applications option" in flatten(glob.v26_page)
    assert "create, modify, and remove entries in the" in flatten(glob.v26_page)


def test_the_administration_boxes_the_other_units_gate_are_the_guide_pages() -> None:
    """pp. 63-64 own the security area; the gate table cites the same pages."""

    assert PRIVILEGE_BY_KEY["global.add_edit_delete_security_profiles"].page == 63
    assert PRIVILEGE_BY_KEY["global.add_edit_delete_users"].page == 63
    assert PRIVILEGE_BY_KEY["global.add_edit_delete_roles"].page == 63
    assert PRIVILEGE_BY_KEY["global.add_edit_delete_obs"].page == 64


# ------------------------------------------------------------- the precedence


def test_the_platform_owner_passes_even_a_profile_that_denies_everything() -> None:
    """Invariant 1: nothing stored in the matrix can subtract the owner's access.

    p. 60: "Only a user with the Admin Superuser global profile can manage
    Admin Superuser profiles", so the owner has to stay able to repair the
    profiles that lock everyone else out.
    """

    service = _FakeProfiles(granted=frozenset(), assigned=("sp-project-read-only",))
    decision = evaluate_gate(
        route=_route("project.add_edit_delete_wbs_except_costs"),
        target=_target(owner=True),
        project_id="p1",
        service=service,
        coarse_allowed=False,
    )
    assert decision.allowed is True
    assert decision.reason == "platform-owner"
    # The owner is answered before the matrix is even consulted.
    assert service.asked == []


def test_an_unassigned_account_keeps_the_coarse_role_answer() -> None:
    """No profile has been assigned, so Chapter 8 has not been switched on yet."""

    route = _route("project.add_edit_delete_issues")
    allowed = evaluate_gate(
        route=route,
        target=_target(),
        project_id="p1",
        service=_FakeProfiles(granted=frozenset(), assigned=()),
        coarse_allowed=True,
    )
    assert (allowed.allowed, allowed.reason) == (True, "legacy-role-bridge")
    denied = evaluate_gate(
        route=route,
        target=_target(),
        project_id="p1",
        service=_FakeProfiles(granted=frozenset(), assigned=()),
        coarse_allowed=False,
    )
    assert (denied.allowed, denied.reason) == (False, "legacy-role-bridge")


def test_an_assigned_profile_takes_the_command_away_and_gives_it_back() -> None:
    """The reason the matrix exists: assigning a profile changes behaviour."""

    route = _route("project.add_edit_delete_wbs_except_costs")
    restricted = evaluate_gate(
        route=route,
        target=_target(),
        project_id="p1",
        service=_FakeProfiles(granted=frozenset(), assigned=("sp-project-read-only",)),
        coarse_allowed=True,
    )
    assert (restricted.allowed, restricted.reason) == (False, "profile-denied")
    granted = evaluate_gate(
        route=route,
        target=_target(),
        project_id="p1",
        service=_FakeProfiles(
            granted=frozenset({route.key}), assigned=("sp-project-planner",)
        ),
        coarse_allowed=False,
    )
    # The profile is the answer even where the coarse role would have refused.
    assert (granted.allowed, granted.reason) == (True, "profile-granted")


def test_a_project_box_is_asked_for_the_project_it_targets() -> None:
    service = _FakeProfiles(granted=frozenset(), assigned=("sp-project-read-only",))
    evaluate_gate(
        route=_route("project.add_edit_delete_wbs_except_costs"),
        target=_target(),
        project_id="p-42",
        service=service,
        coarse_allowed=True,
    )
    assert service.asked == [("project.add_edit_delete_wbs_except_costs", "p-42")]


def test_a_global_box_is_asked_without_a_project_scope() -> None:
    """Global profiles are tenant-wide; passing a project would narrow them."""

    service = _FakeProfiles(granted=frozenset(), assigned=("sp-global-read-only",))
    evaluate_gate(
        route=_route("global.add_resources"),
        target=_target(),
        project_id="p-42",
        service=service,
        coarse_allowed=True,
    )
    assert service.asked == [("global.add_resources", "")]


def test_without_a_profile_store_the_coarse_policy_is_the_whole_answer() -> None:
    route = _route("project.add_edit_delete_expenses")
    assert evaluate_gate(
        route=route, target=_target(), project_id="p1", service=None, coarse_allowed=True
    ).reason == "no-profile-store"
    denied = evaluate_gate(
        route=route, target=_target(), project_id="p1", service=None, coarse_allowed=False
    )
    assert (denied.allowed, denied.reason) == (False, "no-profile-store")


def test_the_bridge_uses_the_same_permission_the_routes_enforce() -> None:
    """A planner already writes, so the bridge must not narrow that."""

    policy = RoleBasedAuthorizationPolicy(default_role_permissions())
    from construction_pm.application.authorization import AuthorizationContext

    def allowed(role: str) -> bool:
        return policy.is_allowed(
            AuthorizationContext("t", "p", "u", frozenset({role})), BRIDGE_PERMISSION
        )

    assert allowed("planner") is True
    assert allowed("project_admin") is True
    assert allowed("viewer") is False


# ---------------------------------------------------------------- the refusal


def test_the_denial_says_which_box_is_missing_and_where_it_is_documented() -> None:
    decision = evaluate_gate(
        route=_route("project.delete_activities"),
        target=_target(),
        project_id="p1",
        service=_FakeProfiles(granted=frozenset(), assigned=("sp-project-read-only",)),
        coarse_allowed=True,
    )
    detail = denial_detail(decision)
    assert detail["privilege"] == "project.delete_activities"
    assert detail["privilege_label"] == "Delete Activities"
    assert detail["scope"] == PROJECT_SCOPE
    assert detail["help_document"] == "G57530-01"
    assert detail["help_page"] == 72
    assert detail["v26_help_document"] == "G57535-02"
    assert detail["v26_page"] == 492
    assert detail["reason"] == "profile-denied"
    assert PRIVILEGE_DENIED == "PRIVILEGE_DENIED"


# ---------------------------------------------------- module access (p. 60)

CHAPTER_START = 478


class _FakeModules:
    """The one answer the module gate asks of the profile service."""

    def __init__(self, stored: dict[str, bool] | None = None) -> None:
        self.stored = {} if stored is None else stored
        self.asked: list[str] = []

    def stored_module_access(self, target: TargetUser) -> dict[str, bool]:
        self.asked.append(target.user_id)
        return dict(self.stored)


def _module_gate(stored: dict[str, bool] | None, *, owner: bool = False):
    return evaluate_module_gate(
        module_key=ENGINEERING_MODULE,
        target=_target(owner=owner),
        service=_FakeModules(stored),
    )


def test_the_owner_enters_even_when_the_tab_cleared_every_module() -> None:
    """Invariant 1 again: no row this surface writes can lock the owner out."""

    decision = _module_gate({"engineering": False, "enterprise": False}, owner=True)
    assert (decision.allowed, decision.reason) == (True, "platform-owner")


def test_an_account_the_module_tab_never_touched_keeps_entering() -> None:
    """Rows only appear once Admin > Users writes them; a seated identity has none.

    Without this bridge the change would turn every pre-existing login into a
    refusal the moment the gate ships.
    """

    assert _module_gate({}).reason == "legacy-module-bridge"
    assert _module_gate({}).allowed is True


def test_a_cleared_checkbox_is_a_refusal_and_a_ticked_one_is_not() -> None:
    denied = _module_gate({"engineering": False})
    assert (denied.allowed, denied.reason) == (False, "module-denied")
    # Enterprise being ticked does not open Engineering.
    other = _module_gate({"engineering": False, "enterprise": True})
    assert other.allowed is False
    granted = _module_gate({"engineering": True})
    assert (granted.allowed, granted.reason) == (True, "module-granted")


def test_without_a_module_store_nothing_is_enforced() -> None:
    decision = evaluate_module_gate(
        module_key=ENGINEERING_MODULE, target=_target(), service=None
    )
    assert (decision.allowed, decision.reason) == (True, "no-profile-store")


def test_the_module_gate_cites_the_page_that_carries_the_checkbox() -> None:
    """p. 480 of the committed help: "mark the checkbox … enables the user to
    access the application", which is what MODULE_V26_PAGE records."""

    pages = io.open(HELP_TEXT, encoding="utf-8", errors="replace").read().split("\f")
    body = pages[MODULE_V26_PAGE - 1]
    assert "Module Access tab" in body
    assert "mark the checkbox" in body
    assert "enables the user" in body
    assert "Managing User Security (P6 Professional Only)" in body
    assert CHAPTER_START <= MODULE_V26_PAGE <= CHAPTER_END
    assert MODULE_HELP_PAGE == 60
    assert MODULE_DENIED == "MODULE_ACCESS_DENIED"


def test_the_module_denial_names_the_module_and_where_to_change_it() -> None:
    service = _FakeModules({"engineering": False})
    decision = evaluate_module_gate(
        module_key=ENGINEERING_MODULE, target=_target(), service=service
    )
    detail = module_denial_detail(ENGINEERING_MODULE, decision)
    assert detail["module"] == "engineering"
    assert detail["module_label"] == "Engineering"
    assert detail["route"] == "/app"
    assert detail["help_document"] == "G57530-01"
    assert detail["help_page"] == 60
    assert detail["v26_help_document"] == "G57535-02"
    assert detail["v26_page"] == 480
    assert detail["reason"] == "module-denied"
    assert service.asked == ["u-2"]


def test_the_module_catalogue_and_the_gate_agree_on_keys() -> None:
    assert ENGINEERING_MODULE in {module.key for module in MODULES}
    assert {module.key for module in MODULES} == {"engineering", "enterprise"}


def test_a_key_the_module_tab_cannot_tick_refuses_instead_of_bridging() -> None:
    """The TOOLS-007 finding, generalised: an unlisted key has no checkbox.

    p. 60 / p. 480 make entry a checkbox on a closed list, and the store refuses
    to write a row for anything outside it
    (:meth:`SecurityProfileService.set_module_access`,
    ``security_profiles.py:1590``; Admin > Users answers ``MODULE_UNKNOWN`` at
    ``user_directory.py:868`` and ``:1078``). So ``module_key not in stored`` is
    true by construction for such a key — which is the very shape the legacy
    bridge reads as "the tab never spoke about this account". The bridge is about
    accounts, not about keys: D-50 keeps Visualizer out of ``MODULES`` on purpose,
    and a gate that granted it entry would undo that ruling silently.
    """

    decision = evaluate_module_gate(
        module_key="visualizer", target=_target(), service=_FakeModules({})
    )
    assert (decision.allowed, decision.reason) == (False, MODULE_UNLISTED)
    # Every other account's rows being ticked changes nothing for a key the tab
    # does not list: the refusal is about the key, not about the account.
    for stored in ({"engineering": True}, {"engineering": True, "enterprise": True}):
        other = evaluate_module_gate(
            module_key="visualizer", target=_target(), service=_FakeModules(stored)
        )
        assert other.allowed is False


def test_the_legacy_bridge_still_answers_for_a_listed_module_with_no_rows() -> None:
    """The refusal above must not reach accounts, only keys.

    An ``engineering`` row that Admin > Users never wrote stays a grant (see
    :func:`test_an_account_the_module_tab_never_touched_keeps_entering`), so every
    key in the catalogue has to bypass the unlisted branch.
    """

    for module_key in sorted(key for key in MODULE_KEYS):
        decision = evaluate_module_gate(
            module_key=module_key, target=_target(), service=_FakeModules({})
        )
        assert (decision.allowed, decision.reason) == (True, "legacy-module-bridge")


def test_an_unlisted_key_refuses_even_without_a_profile_store() -> None:
    """No store means no checkboxes at all, which cannot imply a grant."""

    decision = evaluate_module_gate(
        module_key="visualizer", target=_target(), service=None
    )
    assert (decision.allowed, decision.reason) == (False, MODULE_UNLISTED)


def test_the_owner_still_enters_an_unlisted_module_key() -> None:
    """Invariant 1 is unconditional, so it stays checked before the key is."""

    decision = evaluate_module_gate(
        module_key="visualizer", target=_target(owner=True), service=_FakeModules({})
    )
    assert (decision.allowed, decision.reason) == (True, "platform-owner")


def test_the_unlisted_denial_detail_names_the_key_and_invents_no_route() -> None:
    """``module_denial_detail`` has no ModuleDefinition to look up for this key."""

    decision = evaluate_module_gate(
        module_key="visualizer", target=_target(), service=_FakeModules({})
    )
    detail = module_denial_detail("visualizer", decision)
    assert detail["module"] == "visualizer"
    assert detail["module_label"] == "visualizer"
    assert detail["route"] == ""
    assert detail["reason"] == MODULE_UNLISTED
    assert detail["help_document"] == "G57530-01"
    assert detail["v26_page"] == MODULE_V26_PAGE


def test_the_unlisted_branch_is_reachable_only_through_the_catalogue() -> None:
    """Guard against a future key being refused while the tab still lists it.

    The gate and the store must read the same list, or a module that becomes
    real would be locked out by :data:`MODULE_KEYS` on one side and accepted on
    the other.
    """

    for module in MODULES:
        assert module.key in MODULE_KEYS
        decision = evaluate_module_gate(
            module_key=module.key, target=_target(), service=_FakeModules({module.key: True})
        )
        assert (decision.allowed, decision.reason) == (True, "module-granted"), module.key


@pytest.mark.parametrize(
    "path, engineering",
    [
        ("/api/projects", True),
        ("/api/projects/p1/p6/activities", True),
        ("/api/projects/p1/administration/users", True),
        # The Issue Navigator aggregates across projects, so it lives outside the
        # /api/projects/{id} prefix — and still inside the Engineering environment.
        ("/api/p6/issue-navigator", True),
        ("/api/shared-projects", True),
        ("/api/organization/forms", True),
        ("/api/audit", True),
        ("/api/v1/schedule/query", True),
        ("/api/v1/sync/mutations", True),
        ("/api/v2/workspace/control-room/read", True),
        # Sign-in state stays reachable: an account that may not enter must still
        # be able to see who it is and to sign out.
        ("/api/session", False),
        ("/api/session/logout", False),
        ("/health", False),
        ("/api/projects-archive/p1/p6/wbs", False),
        ("/app", False),
    ],
)
def test_the_gate_covers_the_environment_and_not_the_sign_in_state(
    path: str, engineering: bool
) -> None:
    assert is_engineering_path(path) is engineering
    if path != "/api/projects":
        assert any(path.startswith(prefix) for prefix in ENGINEERING_PATH_PREFIXES) is engineering


# --------------------------------------------- chapter 10: access as a read rule
class _FakeAccess:
    """The two answers ``evaluate_project_access_gate`` asks of the profile service."""

    def __init__(self, *, granted: bool, reason: str, assigned: bool = True) -> None:
        self.granted = granted
        self.reason = reason
        self.assigned = assigned
        self.asked: list[tuple[str, str]] = []

    def has_assigned_profiles(self, target: TargetUser) -> bool:
        return self.assigned

    def project_access_for(self, target: TargetUser, project_id: str) -> dict:
        self.asked.append((target.user_id, project_id))
        return {"granted": self.granted, "reason": self.reason, "project_id": project_id}


def _access_route() -> RoutePrivilege:
    route = project_access_route("GET", "/api/projects/p1/p6/codes")
    assert route is not None
    return route


@pytest.mark.parametrize(
    "method, path, expected",
    [
        ("GET", "/api/projects/p1/p6/codes", True),
        ("GET", "/api/projects/p1/p6/codes/ACT-PHASE", True),
        ("GET", "/api/projects/p1/p6/code-assignments?owner_type=ACTIVITY", True),
        # A write of the same namespace belongs to its own box (pp. 70-71), not here.
        ("POST", "/api/projects/p1/p6/codes", False),
        ("DELETE", "/api/projects/p1/p6/code-assignments", False),
        # Chapter 10 names the code dictionary; nothing else is swept into the rule.
        ("GET", "/api/projects/p1/p6/activities", False),
        ("GET", "/api/projects/p1/p6/wbs", False),
        ("GET", "/api/projects/p1", False),
        ("GET", "/api/projects/p1/administration/users", False),
        ("GET", "/api/organization/forms", False),
        ("GET", "/api/projects/p1/p6", False),
    ],
)
def test_chapter_10_governs_the_code_reads_and_nothing_else(
    method: str, path: str, expected: bool
) -> None:
    route = project_access_route(method, path)
    assert (route is not None) is expected, path
    if expected:
        assert route.key == PROJECT_ACCESS_KEY
        assert route.help_page == 84
        assert route.v26_page == 503
        assert route.scope == PROJECT_SCOPE
        # Not a box of the catalogue, so the detail has to name the rule itself.
        assert route.label == PROJECT_ACCESS_LABEL
        assert route.key not in PRIVILEGE_BY_KEY


def test_the_read_gate_cites_the_pages_that_actually_carry_the_rule() -> None:
    """The numbers above are read out of the committed text, not asserted blind."""

    pages = io.open(HELP_TEXT, encoding="utf-8", errors="replace").read().split("\f")
    body = pages[PROJECT_ACCESS_V26_PAGE - 1]
    assert "Managing EPS-level Activity Code Security" in body
    assert (
        "The EPS-level activity codes that a user has access to is based on their "
        "project access" in body
    )
    assert "Assign a project profile to the user" in body
    # The dialog page that makes it a read rule, and the one that shows the rows
    # arrive through the Project Access list.
    assert "The list includes the EPS levels the user has" in pages[523 - 1]
    assert "Assigns the selected OBS element to the Project Access list" in pages[534 - 1]
    assert PROJECT_ACCESS_HELP_PAGE == 84


def test_the_read_gate_keeps_the_precedence_chapter_8_sets() -> None:
    route = _access_route()

    # No matrix to consult: the coarse answer stands, as it does for a mutation.
    uncomposed = evaluate_project_access_gate(
        route=route, target=_target(), project_id="p1", service=None, coarse_allowed=True
    )
    assert (uncomposed.allowed, uncomposed.reason) == (True, "no-profile-store")

    # An account the Administration window never assigned a profile to keeps the
    # behaviour it had before this rule existed, even when the coarse policy says no.
    legacy = _FakeAccess(granted=False, reason="no-assigned-row", assigned=False)
    bridged = evaluate_project_access_gate(
        route=route, target=_target(), project_id="p1", service=legacy, coarse_allowed=False
    )
    assert (bridged.allowed, bridged.reason) == (False, "legacy-profile-bridge")
    assert legacy.asked == []

    # Once the window has spoken, the assigned project profile answers - in both
    # directions, and it is the project the request named that gets asked about.
    granted = _FakeAccess(granted=True, reason="assigned-rows")
    allowed = evaluate_project_access_gate(
        route=route, target=_target(), project_id="p7", service=granted, coarse_allowed=False
    )
    assert (allowed.allowed, allowed.reason) == (True, "assigned-rows")
    assert granted.asked == [("u-2", "p7")]

    refused = _FakeAccess(granted=False, reason="no-assigned-row")
    denied = evaluate_project_access_gate(
        route=route, target=_target(), project_id="p7", service=refused, coarse_allowed=True
    )
    assert (denied.allowed, denied.reason) == (False, "no-assigned-row")


def test_the_read_denial_names_the_rule_and_where_it_comes_from() -> None:
    service = _FakeAccess(granted=False, reason="no-assigned-row")
    decision = evaluate_project_access_gate(
        route=_access_route(),
        target=_target(),
        project_id="p1",
        service=service,
        coarse_allowed=True,
    )
    detail = denial_detail(decision)
    assert detail["privilege"] == "project.access"
    assert detail["privilege_label"] == "Project access (project profile)"
    assert detail["scope"] == "project"
    assert detail["reason"] == "no-assigned-row"
    assert detail["help_document"] == "G57530-01"
    assert detail["help_page"] == 84
    assert detail["v26_help_document"] == "G57535-02"
    assert detail["v26_page"] == 503
    assert detail["route"] == (
        "GET /api/projects/<id>/p6/codes[/<code_id>] and /p6/code-assignments"
    )
    # And a mutation route is still reported the way it always was: no override.
    mutation = _route("project.add_project_activity_codes")
    assert mutation.label == PRIVILEGE_BY_KEY["project.add_project_activity_codes"].label_en
    assert mutation.label_override == ""
