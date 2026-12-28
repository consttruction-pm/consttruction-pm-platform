"""ADM-004p / D-731: "Global" on an activity code is a tenancy, not a caption.

G57535-02 pp. 145-148 put "Create global activity codes" and "Create global activity code
values" under Enterprise > Activity Codes, and G57530-01 p. 63 gives that window three boxes
of its own. Before this unit the label travelled into the row and stopped there: the payload
was filed at the opened project's key, so a code named Global in project A was simply absent
from project B (``project_lifecycle_routes.py:11082``, the before-state recorded in D-731 §1).

These are the legs that decide the unit is real, in the order the decision register states it:

  §2 the route answers to a different box - gate-level in ``test_privilege_gates_v26.py``, and
     here the same diversion seen through the shipped request pipeline, including the refusal
     that names the missing box and the grant that has to be worth something;
  §3 one tenant-wide row, addressed on the catalogue key, with no schema change;
  §4 the two refusals that only exist because the tenancy does - CROSS_SCOPE_ACCESS and the
     immutability guard a catalogue row keeps;
  §5 the per-project ceiling counting the codes a project actually carries.

Guide basis: Administration Guide G57530-01 ch. 8 pp. 61-73 (the boxes) and Professional Help
G57535-02 pp. 145-148 (the window), Data Limits ch. 4 p. 39 / v26 p. 566 (the 0-500 ceiling).
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    AuthenticatedSession,
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.http.project_lifecycle_routes import ProjectLifecycleHttpRoutes
from construction_pm.p6_code_api import P6CodeAPI
from construction_pm.p6_code_repository import (
    GLOBAL_CATALOGUE_PROJECT_ID,
    GLOBAL_CATALOGUE_REVISION,
    GLOBAL_SCOPE_KIND,
    P6CodeApplicationService,
    P6CodeDefinition,
    P6CodePersistenceError,
    P6CodeValue,
    SQLiteP6CodeRepository,
    global_catalogue_scope,
)
from construction_pm.p6_data_limits import DataLimits, P6DataLimitPolicy
from construction_pm.privilege_gates import (
    PRIVILEGE_DENIED,
    GateDecision,
    route_privilege,
)
from construction_pm.p6_code_assignment_repository import (
    P6CodeAssignmentApplicationService,
    SQLiteP6CodeAssignmentRepository,
)
from construction_pm.p6_code_api import P6CodeAssignmentAPI

# The fixtures of the project lifecycle route suite, reused rather than re-invented: the same
# Sessions/Projects fakes the code routes have always been tested with, so a second project here
# is a second row of the same dictionary and not a parallel world.
from test_project_lifecycle_http_routes import Projects, Sessions

NOW = datetime(2026, 9, 30, tzinfo=timezone.utc)


class _StubAdministration:
    """The matrix the router consults, with a scripted answer and a call log."""

    def __init__(self, *, mutation: GateDecision | None = None) -> None:
        self.mutation = mutation
        self.route_keys: list[str | None] = []
        self.module_calls: list[dict] = []

    def module_gate(self, *, user_id: str, tenant_id: str, roles) -> GateDecision:
        self.module_calls.append({"user_id": user_id, "tenant_id": tenant_id})
        return GateDecision(allowed=True, reason="allowed")

    def mutation_gate(self, auth, *, route) -> GateDecision:
        self.route_keys.append(None if route is None else route.key)
        if self.mutation is not None:
            return self.mutation
        return GateDecision(allowed=True, reason="allowed", route=route)

    def project_access_gate(self, auth, *, route) -> GateDecision:
        """Chapter 10's read rule (G57530-01 p. 84) is not this unit's subject.

        The read that proves a row is tenant-wide has to run on the same routes object that
        wrote it, and that object carries the administration surface the write is tested
        against; answering anything but ``no-assigned-row`` leaves the read alone.
        """

        return GateDecision(allowed=True, reason="allowed")


def _routes(
    *,
    roles=frozenset({"project_admin"}),
    administration: _StubAdministration | None = None,
    limits: DataLimits | None = None,
):
    """Two projects of one tenant, one code dictionary, and the route in front of them.

    ``p2`` exists so the unit's headline is testable at all: before D-731 there was nothing to
    see from the second project, and a fixture with one project could not tell a tenant-wide row
    from a project row that happened to be read back.
    """

    session = AuthenticatedSession("s1", "u1", "t1", roles, NOW + timedelta(hours=1))
    projects = Projects()
    projects.items["p2"] = ProjectSummary("p2", "t1", "Project Two", 5)
    service = ProjectLifecycleService(Sessions(session), projects, default_project_policy())
    connection = sqlite3.connect(":memory:")
    manager = SQLiteTransactionManager(connection)
    code_api = P6CodeAPI(
        P6CodeApplicationService(SQLiteP6CodeRepository(connection), manager),
        default_project_policy(),
        data_limits=None if limits is None else P6DataLimitPolicy(
            lambda tenant_id, project_id: limits
        ),
    )
    routes = ProjectLifecycleHttpRoutes(
        ProjectLifecycleAPI(service),
        clock=type("Clock", (), {"now": lambda self: NOW})(),
        p6_code_api=code_api,
        p6_code_assignment_api=P6CodeAssignmentAPI(
            P6CodeAssignmentApplicationService(
                SQLiteP6CodeAssignmentRepository(connection), manager
            ),
            default_project_policy(),
        ),
        administration_api=administration,
    )
    return routes, connection, code_api


def _call(routes, method, path, body=None):
    payload = b"" if body is None else json.dumps(body).encode("utf-8")
    status, _, raw = routes.handle(
        method, path, cookies={"cp_session": "s1"}, body=payload
    )
    return status, (json.loads(raw) if raw else {})


def _global_body(code_id="PHASE", **over):
    body = {
        "code_id": code_id,
        "name": code_id.title(),
        "subject_area": "Activity",
        "scope_kind": GLOBAL_SCOPE_KIND,
        "scope_key": "GLOBAL",
        # No description key at all: P6CodeValue treats an absent description as "not
        # supplied" and an empty one as INVALID_DESCRIPTION (p6_code_repository.py:76-77),
        # and the window's own picker sends the field only when the operator typed one.
        "values": [{"value_id": "DES", "value": "Design"}],
    }
    body.update(over)
    return body


def _rows(connection, code_id):
    return connection.execute(
        "SELECT tenant_id, project_id, project_revision, scope_kind FROM p6_code_definition"
        " WHERE code_id = ?",
        (code_id,),
    ).fetchall()


# ------------------------------------------------------- §3 the row is the tenant's


def test_a_global_code_written_from_one_project_reads_from_another():
    """The before-state was absence: this is the sentence the whole unit exists for."""

    routes, connection, _ = _routes()
    status, created = _call(routes, "POST", "/api/projects/p1/p6/codes", _global_body())
    assert status == 200, created
    # The DTO reports the catalogue's own scope, not the project that asked (D-731 §3).
    assert created["scope"]["project_id"] == GLOBAL_CATALOGUE_PROJECT_ID
    assert created["scope"]["project_revision"] == GLOBAL_CATALOGUE_REVISION
    assert created["code"]["scope_kind"] == GLOBAL_SCOPE_KIND

    status, listing = _call(routes, "GET", "/api/projects/p2/p6/codes")
    assert status == 200
    assert [item["code"]["code_id"] for item in listing["codes"]] == ["PHASE"]

    status, single = _call(routes, "GET", "/api/projects/p2/p6/codes/PHASE")
    assert status == 200, single
    assert single["scope"]["project_id"] == GLOBAL_CATALOGUE_PROJECT_ID

    # And it is one row for the tenant, not one row per project that happened to look.
    assert _rows(connection, "PHASE") == [
        ("t1", GLOBAL_CATALOGUE_PROJECT_ID, GLOBAL_CATALOGUE_REVISION, GLOBAL_SCOPE_KIND)
    ]


def test_a_project_code_is_still_only_its_own():
    """The pre-fix shape, kept as a named negative control: the diversion moves Global rows and
    nothing else, so an unlabelled row must remain invisible across the tenant."""

    routes, connection, _ = _routes()
    status, created = _call(
        routes, "POST", "/api/projects/p1/p6/codes",
        {**_global_body("OWN"), "scope_kind": "PROJECT", "scope_key": "p1"},
    )
    assert status == 200, created
    assert created["scope"]["project_id"] == "p1"
    assert _rows(connection, "OWN") == [("t1", "p1", 2, "PROJECT")]

    _, mine = _call(routes, "GET", "/api/projects/p1/p6/codes")
    _, theirs = _call(routes, "GET", "/api/projects/p2/p6/codes")
    assert [item["code"]["code_id"] for item in mine["codes"]] == ["OWN"]
    assert [item["code"]["code_id"] for item in theirs["codes"]] == []
    assert _call(routes, "GET", "/api/projects/p2/p6/codes/OWN")[0] == 404


def test_a_shadowed_catalogue_row_is_read_as_the_projects_own():
    """Help gives the project's own dictionary the row in its own window, so a project that
    owns a code_id answers from its own row while the rest of the tenant still sees the
    catalogue's."""

    routes, connection, _ = _routes()
    _call(routes, "POST", "/api/projects/p1/p6/codes", _global_body("PHASE"))
    _call(
        routes, "POST", "/api/projects/p1/p6/codes",
        {**_global_body("PHASE"), "scope_kind": "PROJECT", "scope_key": "p1"},
    )
    _, mine = _call(routes, "GET", "/api/projects/p1/p6/codes")
    _, theirs = _call(routes, "GET", "/api/projects/p2/p6/codes")
    assert [item["code"]["code_id"] for item in mine["codes"]] == ["PHASE"]
    assert mine["codes"][0]["scope"]["project_id"] == "p1"
    assert theirs["codes"][0]["scope"]["project_id"] == GLOBAL_CATALOGUE_PROJECT_ID
    assert len(_rows(connection, "PHASE")) == 2


def test_the_catalogue_key_collides_with_no_project_and_the_schema_did_not_move():
    """D-731 §3's two conditions for reusing the primary key instead of migrating it: the
    sentinel cannot be a real project id, and the table is exactly the table it was - the
    unit's whole claim is that a tenant row is an ordinary row at an address nothing else uses."""

    _, connection, _ = _routes()
    assert [row[1] for row in connection.execute("PRAGMA table_info(p6_code_definition)")] == [
        "tenant_id", "project_id", "project_revision", "code_id", "name", "subject_area",
        "scope_kind", "scope_key", "values_json",
    ]
    schema = connection.execute(
        "SELECT sql FROM sqlite_master WHERE name = 'p6_code_definition'"
    ).fetchone()[0]
    assert "PRIMARY KEY (tenant_id, project_id, code_id)" in " ".join(schema.split())
    # CUBI project ids are allocated by the lifecycle service, and the catalogue's address is
    # not a shape that service produces, so the sentinel is unambiguous rather than merely
    # unlikely. The guard that keeps a labelled row off it is the repository's own.
    assert GLOBAL_CATALOGUE_PROJECT_ID not in ("p1", "p2", "")
    assert global_catalogue_scope("t1") == BackendScope(
        "t1", GLOBAL_CATALOGUE_PROJECT_ID, GLOBAL_CATALOGUE_REVISION
    )
    repo = SQLiteP6CodeRepository(connection)
    with pytest.raises(P6CodePersistenceError, match="GLOBAL_CATALOGUE_SCOPE_MISMATCH"):
        repo.upsert(
            P6CodeDefinition(
                global_catalogue_scope("t1"), "GHOST", "Ghost", "Activity", "PROJECT", "p1", ()
            )
        )
    with pytest.raises(P6CodePersistenceError, match="GLOBAL_CATALOGUE_SCOPE_MISMATCH"):
        repo.upsert(
            P6CodeDefinition(
                BackendScope("t1", "p1", 2), "GHOST", "Ghost", "Activity",
                GLOBAL_SCOPE_KIND, "GLOBAL", (),
            )
        )
    assert _rows(connection, "GHOST") == []


# ------------------------------------------------------- §2 the box that answers


def test_the_route_asks_the_global_box_for_a_global_write_and_the_project_box_otherwise():
    """The gate runs on the request pipeline, not only in the matcher table: this is the same
    diversion ``test_privilege_gates_v26.py`` pins, seen through ``handle()``."""

    administration = _StubAdministration()
    routes, _, _ = _routes(administration=administration)
    status, _ = _call(routes, "POST", "/api/projects/p1/p6/codes", _global_body())
    assert status == 200
    assert administration.route_keys == ["global.add_global_activity_codes"] * 2

    administration.route_keys.clear()
    status, _ = _call(
        routes, "POST", "/api/projects/p1/p6/codes",
        {**_global_body("OWN"), "scope_kind": "PROJECT", "scope_key": "p1"},
    )
    assert status == 200
    assert administration.route_keys == ["project.add_project_activity_codes"] * 2


def test_a_global_row_of_another_dictionary_family_is_tenant_wide_but_keeps_the_routes_box():
    """The two halves of D-731 answer to different fields, and this leg pins that split.

    ``scope_kind`` is what makes the row the tenant's, so a Global *resource* code is filed at
    the catalogue exactly like a Global activity code. ``subject_area`` is what decides which
    Chapter 12 box is named if the write is refused: the p.63 boxes are worded for activity
    codes, and the four dictionaries on p.64 keep the box this route has always cost until the
    booking that measures their pages. Without the split, ``sp-resource-manager`` - seeded
    ``global.edit_resource_codes`` and no activity-code box at all
    (security_profiles.py:315) - would be refused a resource code for "Add Global Activity
    Codes", a box that does not govern it.
    """

    administration = _StubAdministration()
    routes, connection, _ = _routes(administration=administration)
    body = {
        **_global_body("RESP"),
        "subject_area": "Resource",
        "name": "Responsibility",
        "values": [{"value_id": "PRIM", "value": "Prime contractor"}],
    }
    status, payload = _call(routes, "POST", "/api/projects/p1/p6/codes", body)
    assert status == 200, payload
    assert administration.route_keys == ["project.add_project_activity_codes"] * 2
    # Tenant-wide: the row sits on the catalogue key, and the other project reads it back.
    assert _rows(connection, "RESP") == [("t1", GLOBAL_CATALOGUE_PROJECT_ID, GLOBAL_CATALOGUE_REVISION, "GLOBAL")]
    status, listed = _call(routes, "GET", "/api/projects/p2/p6/codes")
    assert status == 200
    assert "RESP" in [entry["code"]["code_id"] for entry in listed["codes"]]


def test_a_profile_without_the_global_box_is_refused_and_names_it():
    """Chapter 8's precedence, and the reason the diversion matters at all: an account whose
    profiles hold the project box but not the global one cannot write a tenant-wide row."""

    route = route_privilege(
        "POST", "/api/projects/p1/p6/codes", b'{"scope_kind": "GLOBAL"}', project_id="p1"
    )
    administration = _StubAdministration(
        mutation=GateDecision(allowed=False, reason="profile-denied", route=route)
    )
    routes, connection, _ = _routes(administration=administration)
    status, payload = _call(routes, "POST", "/api/projects/p1/p6/codes", _global_body())
    assert status == 403, payload
    assert payload["code"] == PRIVILEGE_DENIED
    assert payload["message_key"] == "error.privilege.denied"
    assert payload["details"]["privilege"] == "global.add_global_activity_codes"
    assert payload["details"]["help_page"] == 63
    assert payload["details"]["v26_page"] == 483
    assert _rows(connection, "PHASE") == []


def test_a_granted_global_box_is_worth_the_write_it_names():
    """The grant has to be as real as the refusal. ``sp-project-manager`` seeds Edit Global
    Activity Codes (security_profiles.py:325) and an account created in the Users window carries
    nothing but ``viewer``, so without the matrix bridge the box is subtracted a few lines after
    it is checked - the failure :918-930 of the router already documents for baseline capture."""

    administration = _StubAdministration(
        mutation=GateDecision(allowed=True, reason="profile-granted")
    )
    routes, connection, _ = _roles_routes(roles=frozenset({"viewer"}), administration=administration)
    status, payload = _call(routes, "POST", "/api/projects/p1/p6/codes", _global_body())
    assert status == 200, payload
    assert _rows(connection, "PHASE")
    assert administration.route_keys == ["global.add_global_activity_codes"] * 2

    # And the same viewer, with no matrix saying anything about it, keeps the refusal it always
    # had: the bridge moves only a command the profile store has actually granted.
    plain, _, _ = _roles_routes(roles=frozenset({"viewer"}))
    status, payload = _call(plain, "POST", "/api/projects/p1/p6/codes", _global_body())
    assert status == 403, payload
    assert payload["code"] != PRIVILEGE_DENIED


def _roles_routes(*, roles, administration=None):
    return _routes(roles=roles, administration=administration)


# ---------------------------------------------------- §4/§5 the API's own refusals


def _api(limits: DataLimits | None = None):
    connection = sqlite3.connect(":memory:")
    manager = SQLiteTransactionManager(connection)
    api = P6CodeAPI(
        P6CodeApplicationService(SQLiteP6CodeRepository(connection), manager),
        default_project_policy(),
        data_limits=None if limits is None else P6DataLimitPolicy(
            lambda tenant_id, project_id: limits
        ),
    )
    return api, connection


def _auth(tenant="t1", project="p1", roles=frozenset({"project_admin"})):
    return AuthorizationContext(tenant, project, "u1", roles)


def _definition(scope, code_id, *, name=None, values=(), kind=None):
    return P6CodeDefinition(
        scope,
        code_id,
        name or code_id.title(),
        "Activity",
        kind or (GLOBAL_SCOPE_KIND if is_catalogue(scope) else "PROJECT"),
        "GLOBAL" if kind == GLOBAL_SCOPE_KIND or (kind is None and is_catalogue(scope)) else scope.project_id,
        tuple(P6CodeValue(v, v) for v in values),
    )


def is_catalogue(scope: BackendScope) -> bool:
    return scope.project_id == GLOBAL_CATALOGUE_PROJECT_ID


def test_another_tenants_catalogue_is_not_reachable_through_the_global_write():
    """D-731 §4: the sentinel is exempted in a separate check rather than inside
    ``_require_scope``, so CROSS_SCOPE_ACCESS stays a refusal the unit can prove instead of a
    behaviour that depends on every caller remembering to ask."""

    api, connection = _api()
    with pytest.raises(AuthorizationError, match="CROSS_SCOPE_ACCESS"):
        api.create_global(
            _definition(global_catalogue_scope("t1"), "PHASE"),
            project_scope=BackendScope("t1", "p1", 2),
            auth_context=_auth(tenant="t2", project="p1"),
        )
    assert _rows(connection, "PHASE") == []


def test_a_catalogue_row_keeps_the_immutability_guard_a_project_row_has():
    """The other half of why this unit's row stayed PARTIAL: a tenant-wide code had no edit window -
    that is D-742's `update`. Re-stating it with a different name is refused here, and re-saving the
    same definition is idempotent."""

    api, connection = _api()
    api.create_global(
        _definition(global_catalogue_scope("t1"), "PHASE", values=("x", "y")),
        project_scope=BackendScope("t1", "p1", 2),
        auth_context=_auth(),
    )
    with pytest.raises(P6CodePersistenceError, match="IMMUTABLE_CODE_DEFINITION"):
        api.create_global(
            _definition(global_catalogue_scope("t1"), "PHASE", name="Renamed", values=("x", "y")),
            project_scope=BackendScope("t1", "p1", 2),
            auth_context=_auth(),
        )
    again = api.create_global(
        _definition(global_catalogue_scope("t1"), "PHASE", values=("x", "y")),
        project_scope=BackendScope("t1", "p1", 2),
        auth_context=_auth(),
    )
    assert again["code"]["code_id"] == "PHASE"
    assert len(_rows(connection, "PHASE")) == 1


def test_the_per_project_ceiling_counts_the_codes_a_project_actually_carries():
    """G57535-02 p. 566: "Maximum activity codes per project ... Valid values are 0-500". A
    tenant-wide code appears in the opened project's picker, so D-731 §5 counts it inside the
    same ceiling - and the platform-owner exemption (D-44) still applies to that number
    unchanged, because the bound is checked inside DataLimits either way."""

    limits = DataLimits(activity_codes_per_project=2)
    api, _ = _api(limits)
    api.create(
        _definition(BackendScope("t1", "p1", 2), "OWN"), auth_context=_auth()
    )
    api.create_global(
        _definition(global_catalogue_scope("t1"), "PHASE"),
        project_scope=BackendScope("t1", "p1", 2),
        auth_context=_auth(),
    )
    with pytest.raises(ValueError, match="ACTIVITY_CODE_COUNT_LIMIT_REACHED"):
        api.create_global(
            _definition(global_catalogue_scope("t1"), "DISC"),
            project_scope=BackendScope("t1", "p1", 2),
            auth_context=_auth(),
        )
    # The project that does not carry PHASE is not bound by it.
    api.create_global(
        _definition(global_catalogue_scope("t1"), "DISC"),
        project_scope=BackendScope("t1", "p2", 5),
        auth_context=_auth(project="p2"),
    )
    owner, _ = _api(limits)
    owner.create_global(
        _definition(global_catalogue_scope("t1"), "PHASE"),
        project_scope=BackendScope("t1", "p1", 2),
        auth_context=_auth(roles=frozenset({"global_admin", "project_admin"})),
    )
    owner.create_global(
        _definition(global_catalogue_scope("t1"), "DISC"),
        project_scope=BackendScope("t1", "p1", 2),
        auth_context=_auth(roles=frozenset({"global_admin", "project_admin"})),
    )


def test_a_global_write_over_the_ceiling_reports_the_limit_and_not_a_bad_request():
    """The ceiling is an administrative bound, so the route keeps its own code for it -
    including when the row being refused belongs to the tenant rather than the project."""

    routes, _, _ = _routes(limits=DataLimits(activity_codes_per_project=0))
    status, payload = _call(routes, "POST", "/api/projects/p1/p6/codes", _global_body())
    assert status == 400, payload
    assert payload["code"] == "ACTIVITY_CODE_COUNT_LIMIT_REACHED"
    assert payload["details"]["kind"] == "activity_codes_per_project"


def test_a_malformed_global_label_is_not_a_secret_way_to_write_the_catalogue():
    """The handler normalises only the label it recognises; anything else keeps its own text and
    is refused by the definition's validation, so an unrecognised scope_kind can neither take
    the catalogue key nor ride the project box unnoticed."""

    routes, connection, _ = _routes()
    for label in ("Global ", "GLOBALIZE", ""):
        status, payload = _call(
            routes, "POST", "/api/projects/p1/p6/codes",
            {**_global_body("ODD"), "scope_kind": label, "scope_key": "p1"},
        )
        if label == "Global ":
            # The one spelling that means the tenant: whitespace is the label's, not a new word.
            assert status == 200, payload
            assert payload["scope"]["project_id"] == GLOBAL_CATALOGUE_PROJECT_ID
        else:
            assert status == 400, (label, payload)
            assert payload["code"] == "P6_CODE_REQUEST_INVALID"
    assert [r[1] for r in _rows(connection, "ODD")] == [GLOBAL_CATALOGUE_PROJECT_ID]
