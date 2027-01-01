"""Routes a window calls must be composed into the production runtime.

The deployment composes its own narrower object graph in
``deployment/production_runtime.py`` instead of reusing the preview runtime.
When a persisted product surface is built in the preview but its API is not
passed to ``build_project_lifecycle_wsgi_app``, the deployed Preview answers
``ROUTE_NOT_FOUND`` even though the handler and repositories exist. These tests
pin the keyword seam so a new surface cannot ship half-wired again.

The completeness test does not trust a hand-maintained required list. It derives
the surfaces from the router itself: every optional API the router mounts behind
``self._<name> is (not) None`` is a route that exists only when the matching
keyword reaches ``build_project_lifecycle_wsgi_app``. A surface the production
runtime deliberately does not offer must be declared in
``KNOWN_UNMOUNTED_SURFACES`` with a reason, so an omission can never be silent.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).parents[2]
RUNTIME = ROOT / "src" / "construction_pm" / "deployment" / "production_runtime.py"
COMPOSITION = ROOT / "src" / "construction_pm" / "http" / "production_composition.py"
ROUTES = ROOT / "src" / "construction_pm" / "http" / "project_lifecycle_routes.py"
WEB = ROOT / "src" / "construction_pm" / "deployment" / "production_web.py"

# Every optional surface the router mounts behind a ``not None`` guard and the
# keyword that enables it. A new admin or product surface belongs here in the
# same change that adds its router branch.
REQUIRED_COMPOSITION_KEYWORDS = {
    "administration_api": "project Administration (matrix, preferences, dictionary, audit)",
    "p6_financial_period_api": "financial-period register (Administration Periods tab)",
    # Printed p.21 of G57535-02 gives the Financial Period Calendars register its
    # own dialog box and Ch.14 assigns one to a project. Both were composed only
    # in the preview runtime, so the deployed app answered ROUTE_NOT_FOUND for
    # every /p6/financial-period-calendar* route while the Administration window
    # showed the tab.
    "p6_financial_period_calendar_api": (
        "financial period calendar register (Administration Calendars tab)"
    ),
    "p6_formula_authority_api": "Formula editor validation authority",
    "p6_formula_column_api": "persisted formula columns",
    # Project exchange is a persisted product surface: its catalogue, CSV/xlsx
    # export, import preview/apply and run history are reachable only when the
    # Exchange API reaches the router. Before this was required the deployed app
    # answered ROUTE_NOT_FOUND for every /exchange route.
    "exchange_api": "project exchange (dataset catalogue, export, import, run history)",
    "p6_activity_period_actual_api": "activity period actuals (Progress entry / EVM source)",
    # G57535-02 prints the Assign Baselines dialog box (p.535) with the project,
    # primary, secondary and tertiary roles, the Maintain Baselines dialog with its
    # copy/restore path (pp.266-269) and the Baseline Update procedures with their own
    # privilege (p.490). All three APIs were composed only in the preview runtime, so
    # the deployed app answered ROUTE_NOT_FOUND for /p6/baselines/summary, the
    # assign/history routes, /p6/baselines/convert and the update
    # preview/compare/apply trio even for an account holding those privileges.
    "p6_baseline_assignment_api": (
        "baseline role assignment (Assign Baselines dialog, summary and history)"
    ),
    "p6_baseline_conversion_api": "baseline copy/convert (Maintain Baselines dialog)",
    "p6_baseline_update_api": "baseline update workbook (preview, compare, apply)",
    # The Roles window (Help G57535-02 pp. 182-186) keeps four kinds of facts:
    # the role definition, resource-proficiency assignments, effective-dated
    # price/unit rates and effective-dated role limits. Both APIs were composed
    # only in the preview runtime, so the deployed app answered ROUTE_NOT_FOUND
    # for every /p6/roles route even though the handler and repositories exist.
    "p6_role_api": "role register maintenance (Help G57535-02 pp. 182-186)",
    "p6_role_details_api": "role details (rates, limits, resource assignments)",
    # UDF values are typed activity-level facts validated against the stored
    # definition. The Postgres repository, application service and API all
    # existed but the API was never passed to the composition, so every
    # /p6/udf-values route answered ROUTE_NOT_FOUND in the deployed app.
    "p6_udf_value_api": "user-defined-field value read/write (activity UDF tab)",
    # Activity codes and code assignments are persisted product surfaces
    # (Help G57535-02 pp. 566-567). Both APIs were composed only in the
    # preview runtime, so the deployed app answered ROUTE_NOT_FOUND for
    # every /p6/codes and /p6/code-assignments route.
    "p6_code_api": "activity-code dictionary (Help G57535-02 pp. 566-567)",
    "p6_code_assignment_api": "activity-code assignment sync",
    # Activity steps are persisted facts attached to activities (Help
    # G57535-02 Ch. 6 user guide, Ch. 5 engineering guide). The Postgres
    # repository, application service and API all exist but the API was
    # never passed to the composition, so the activity steps route
    # answered ROUTE_NOT_FOUND in the deployed app.
    "p6_activity_step_api": "activity step read (Help G57535-02 Ch. 6)",
    # Calendar usage aggregates four reference kinds to report which
    # activities, relationships, resources and resource assignments use
    # one exact calendar version. The Postgres repositories all existed
    # but the API was never passed to the composition.
    "p6_calendar_usage_api": "calendar usage report (calendar uses route)",
    # Interchange import/export is documented in Help G57535-02 (XER/XML/MPX
    # formats). The Postgres mapping registry repository, application service
    # and API all existed but the API was never passed to the composition.
    "p6_interchange_api": "interchange import/export (Help G57535-02 XER/XML/MPX)",
    # Help G57535-02 gives every relationship lag one of four calendars to run
    # against (Schedule Options, "Calendar for scheduling Relationship Lag";
    # engineering pages.txt:32043-32048) and the platform has persisted a
    # per-relationship override since SCH-002. Until the editor API reached the
    # router the rows were only writable in the preview runtime, so the deployed
    # app answered ROUTE_NOT_FOUND for the whole lag-calendar sub-route.
    "p6_relationship_lag_api": (
        "per-relationship lag-calendar override (Help Schedule Options)"
    ),
}

# Router guard attribute -> composition keyword when the two names differ.
KEYWORD_ALIASES = {
    "_p6_resource_read_api": "resource_read_api",
    "_p6_resource_write_api": "resource_write_api",
}

# Guard attributes the composition function builds itself from repositories or
# other arguments; the deployment does not pass them as keywords and they are
# mounted whenever their source dependency is present.
DERIVED_IN_COMPOSITION = frozenset(
    {
        "_ai_assistant_orchestrator",  # built from ai_assistant_provider
        "_form_builder_routes",  # built from form_builder_api
        "_p6_activity_master_api",  # built from activity_master_repository
        "_p6_activity_operation_api",  # passed through activity_operation_api
        "_p6_activity_progress_api",  # built from the progress repositories
        "_p6_constraint_api",  # built from constraint_master_repository
        "_p6_relationship_api",  # built from relationship_master_repository
        "_p6_schedule_snapshot_api",  # passed through schedule_snapshot_publication_api
        "_p6_wbs_master_api",  # built from wbs_master_repository
        "_schedule_query_api",  # built from the authoritative snapshot provider
        "_scheduling_job_api",  # built from scheduling_job_repository
        "_tracking_read_api",  # built from activity_master_repository in composition
        "_resource_explorer_api",  # built from the tracking repositories below
    }
)

# Router guards the production composition cannot enable because it exposes no
# keyword for them at all (preview-only wiring, e.g. Change Claims and the code
# dictionary sync endpoint). They are listed so a new guard cannot be confused
# with one of these.
NO_COMPOSITION_KEYWORD = frozenset(
    {
        "_change_claim_api",
        "_dependency_graph_api",
        "_p6_mapping_api",
        "_sync_endpoint_factory",
    }
)

# Optional product surfaces that exist in the router and in the preview runtime
# but that the deployed production runtime does not compose today. Each entry is
# a documented gap, not an accident: mounting one of these is a product change
# and must remove its entry here in the same PR.
KNOWN_UNMOUNTED_SURFACES = {
    # BackendP0API has no Postgres repository (only InMemory and SQLite).
    # Help v26 search (2026-12-09): "backend" → 0 hits across all 6 bundles;
    # "control room" / "controlroom" → 0 hits; "workspace" appears only in
    # the generic P6 sense (workspace layout), not as a CUBI API surface.
    # The v2 workspace route uses a separate service; only the v1
    # control-room read hangs off this API.
    "backend_p0_api": "no Postgres repo; Help v26: 'backend'=0 hits, 'control room'=0 hits",
    # BackupAPI has no Postgres repository (only SQLiteBackupStore).
    # Help v26 search (2026-12-09): "backup" → 10 hits, all generic
    # (legal disclaimers, "Create a backup file (.xer)" during export,
    # config file backup); "restore" → 20+ hits, all about baseline
    # restore, toolbar restore, layout restore. Zero hits for CUBI's
    # project snapshot/restore endpoints.
    "backup_api": "no Postgres repo; Help v26: 'backup'=10 generic hits, 'restore'=20+ baseline hits, 0 CUBI snapshot/restore",
}

def _called_keywords(path: Path, function: str) -> dict[str, ast.expr]:
    """Return {keyword: value expression} for the call to ``function``."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func
        called = name.attr if isinstance(name, ast.Attribute) else getattr(name, "id", "")
        if called == function:
            return {kw.arg: kw.value for kw in node.keywords if kw.arg}
    raise AssertionError(f"{path.name} does not call {function}")


def _composition_keywords() -> set[str]:
    return set(_called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app"))


def _assigned_call(path: Path, name: str, constructor: str) -> ast.Call:
    """Return the ``name = constructor(...)`` assignment inside ``path``."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        targets = [
            target.id for target in node.targets if isinstance(target, ast.Name)
        ]
        if name not in targets or not isinstance(node.value, ast.Call):
            continue
        func = node.value.func
        called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if called == constructor:
            return node.value
    raise AssertionError(f"{path.name} never builds {constructor} into {name}")


def _composition_parameters() -> set[str]:
    tree = ast.parse(COMPOSITION.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "build_project_lifecycle_wsgi_app":
            return {
                argument.arg
                for argument in (*node.args.args, *node.args.kwonlyargs)
            }
    raise AssertionError("production_composition does not define the builder")


def _router_guards() -> set[str]:
    """Optional router attributes that gate a route branch on being present."""

    text = ROUTES.read_text(encoding="utf-8")
    return set(
        re.findall(r"self\.(_[a-z0-9_]+)\s+is\s+(?:not\s+)?None", text)
    )


def _surface_keywords() -> dict[str, str]:
    """Map each guarded router attribute to the keyword that enables it."""

    parameters = _composition_parameters()
    mapped: dict[str, str] = {}
    for attribute in _router_guards():
        if attribute in DERIVED_IN_COMPOSITION or attribute in NO_COMPOSITION_KEYWORD:
            continue
        keyword = KEYWORD_ALIASES.get(attribute, attribute[1:])
        if keyword in parameters:
            mapped[attribute] = keyword
    return mapped


def test_required_surfaces_pass_a_real_object() -> None:
    """A required keyword must carry a built API, never ``None``."""

    keywords = _called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app")
    missing = sorted(set(REQUIRED_COMPOSITION_KEYWORDS) - set(keywords))
    assert not missing, (
        "production_runtime leaves these surfaces half-wired (ROUTE_NOT_FOUND): "
        + ", ".join(
            f"{keyword} ({REQUIRED_COMPOSITION_KEYWORDS[keyword]})"
            for keyword in missing
        )
    )
    for keyword in REQUIRED_COMPOSITION_KEYWORDS:
        value = keywords[keyword]
        assert not (
            isinstance(value, ast.Constant) and value.value is None
        ), f"production_runtime passes {keyword}=None"


def test_every_guarded_router_surface_is_mounted_or_declared() -> None:
    """Every optional route branch is reachable in production or explicitly off."""

    passed = _composition_keywords()
    surfaces = _surface_keywords()
    # The derived mapping must stay meaningful: a guard that matches no
    # composition parameter is a preview-only seam and must be declared.
    unmounted = {
        keyword: attribute
        for attribute, keyword in surfaces.items()
        if keyword not in passed
    }
    undeclared = sorted(set(unmounted) - set(KNOWN_UNMOUNTED_SURFACES))
    assert not undeclared, (
        "these router surfaces are guarded but never mounted by the production "
        "runtime, so their routes answer ROUTE_NOT_FOUND in the deployed app: "
        + ", ".join(
            f"{keyword} (router guard {unmounted[keyword]})"
            for keyword in undeclared
        )
    )
    # Declared gaps must still exist; a stale entry hides a real change.
    stale = sorted(set(KNOWN_UNMOUNTED_SURFACES) - set(unmounted))
    assert not stale, (
        "KNOWN_UNMOUNTED_SURFACES lists surfaces that are now mounted (remove "
        "them) or that no longer exist: " + ", ".join(stale)
    )


def test_formula_column_routes_are_wired_in_production() -> None:
    keywords = _composition_keywords()
    # The saved formula-column list and the shared validation authority back
    # the Formula editor; without both kwargs the routes are ROUTE_NOT_FOUND.
    assert "p6_formula_column_api" in keywords
    assert "p6_formula_authority_api" in keywords


def test_administration_routes_are_wired_in_production() -> None:
    keywords = _composition_keywords()
    assert "administration_api" in keywords


def test_financial_period_routes_are_wired_in_production() -> None:
    keywords = _composition_keywords()
    assert "p6_financial_period_api" in keywords


def test_financial_period_calendar_routes_are_wired_with_the_named_privilege() -> None:
    """The deployed Calendars tab reads the Postgres register and gates writes by p.24.

    Two halves, both of which a keyword check alone cannot see: the API must be
    built over the Postgres repository (a SQLite register in the deployed app would
    answer an empty table), and the third positional argument must be the security-
    profile question printed p.24 names, not ``None``. With ``privilege_check``
    omitted any project writer could delete the organization's calendar register.
    """

    keywords = _called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app")
    value = keywords["p6_financial_period_calendar_api"]
    assert isinstance(value, ast.Name), "the calendar API is not a built object"
    built = _assigned_call(RUNTIME, value.id, "P6FinancialPeriodCalendarAPI")
    assert len(built.args) == 3, (
        "the calendar API is composed without the p.24 privilege check: "
        f"{ast.dump(built)}"
    )
    source = ast.dump(built.args[2])
    assert "security_write_allowed" in source, source
    assert "Actor" in source, source
    repository = ast.dump(built)
    assert "PostgresP6FinancialPeriodCalendarRepository" in repository, (
        "the deployed calendar register must be the Postgres one, not the preview's"
    )


def test_exchange_routes_are_wired_in_production() -> None:
    # The dataset catalogue, CSV/xlsx export, import preview/apply and run
    # history all hang off this single keyword. Without it the deployed app
    # answers ROUTE_NOT_FOUND for every /exchange route despite the handlers
    # and repositories existing.
    keywords = _called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app")
    assert "exchange_api" in keywords
    value = keywords["exchange_api"]
    assert not (
        isinstance(value, ast.Constant) and value.value is None
    ), "production_runtime passes exchange_api=None"


def test_activity_period_actual_routes_are_wired_in_production() -> None:
    # Period actuals are a first-class stored fact, not a preview-only surface.
    # Without this keyword POST/GET /p6/activity-period-actuals answer
    # ROUTE_NOT_FOUND even though the handler and repository exist.
    keywords = _composition_keywords()
    assert "p6_activity_period_actual_api" in keywords


def test_resource_explorer_routes_are_wired_in_production() -> None:
    """The deployed Resource Explorer reads the same Postgres tracking stores.

    ``resource_explorer_api`` is deliberately not a deployment keyword: the builder
    composes the API itself (production_composition.py:970-989) as soon as any
    tracking repository reaches it, which is why the router guard is listed in
    DERIVED_IN_COMPOSITION. That makes the repositories the thing to pin. Leave them
    out and ``resource_explorer_api`` stays None, the branch at
    project_lifecycle_routes.py:4400 is skipped, and the deployed app answers
    ROUTE_NOT_FOUND for /p6/tracking/resource-explorer while the identical build
    serves the tracking page and the pane's witness goes green against the preview.
    Each keyword is pinned to the Postgres object the Resources and Roles windows
    already use, so the explorer cannot read a second store, and the security grant
    is pinned to the single object shared with the resource register.
    """

    keywords = _called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app")
    expected = {
        "tracking_resource_repository": "PostgresP6ResourceRepository",
        "tracking_resource_assignment_repository": "PostgresP6ResourceAssignmentRepository",
        "tracking_resource_period_repository": "PostgresP6ResourceAssignmentPeriodRepository",
        "tracking_role_repository": "PostgresP6RoleRepository",
        "tracking_role_dictionary_repository": "PostgresP6RoleDictionaryRepository",
    }
    for keyword, constructor in expected.items():
        value = keywords.get(keyword)
        assert isinstance(value, ast.Name), (
            f"production_runtime does not pass {keyword} from a named repository"
        )
        _assigned_call(RUNTIME, value.id, constructor)

    security = keywords.get("tracking_resource_security")
    assert isinstance(security, ast.Name), "tracking_resource_security is not a built object"
    security_call = _assigned_call(
        RUNTIME, security.id, "resource_security_from_connection"
    )
    assert "postgres" in ast.dump(security_call), (
        "the deployed explorer must read the Postgres grant: " + ast.dump(security_call)
    )

    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", getattr(node.func, "attr", ""))
        == "resource_security_from_connection"
    ]
    assert len(calls) == 1, (
        "production_runtime builds the resource-security grant more than once, so the "
        "explorer and the resource register can report different modes"
    )


def test_baseline_maintain_assign_update_routes_are_wired_in_production() -> None:
    """The deployed Baselines window reads the Postgres registers, over one current source.

    A keyword check alone cannot see the two ways this was broken before: an API
    composed over the preview's SQLite register answers an empty list in the
    deployed app, and an update or conversion service without a ``current_source``
    answers BASELINE_UPDATE_CURRENT_SOURCE_REQUIRED (503) for every preview. Both
    halves are pinned here, along with the requirement that the current state come
    from the same capture service the stored window was written from, so the
    comparison cannot disagree with the baseline it was captured against.
    """

    passed = _called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app")
    for keyword in (
        "p6_baseline_assignment_api",
        "p6_baseline_conversion_api",
        "p6_baseline_update_api",
    ):
        value = passed[keyword]
        assert isinstance(value, ast.Name), f"{keyword} is not a built object"
        assert value.id == keyword, f"{keyword} is passed from {value.id}"

    assignment_call = _assigned_call(
        RUNTIME, "p6_baseline_assignment_api", "P6BaselineAssignmentAPI"
    )
    assignment_dump = ast.dump(assignment_call)
    assert "P6BaselineAssignmentService" in assignment_dump, assignment_dump
    service = assignment_call.args[0]
    assert isinstance(service, ast.Call), "the assignment API has no built service"
    bound = {kw.arg: kw.value for kw in service.keywords if kw.arg}
    role_repository = bound.get("repository")
    assert isinstance(role_repository, ast.Name), (
        "the deployed role register is not a named repository: "
        f"{ast.dump(service)}"
    )
    # Raises unless the bound name is assigned from the Postgres role register.
    try:
        _assigned_call(
            RUNTIME, role_repository.id, "PostgresP6BaselineRoleAssignmentRepository"
        )
    except AssertionError as error:
        raise AssertionError(
            "the deployed role register must be the Postgres one, not the preview's "
            f"SQLite table (bound name: {role_repository.id})"
        ) from error

    for name in ("baseline_repository", "baseline_activity_repository"):
        assert isinstance(bound.get(name), ast.Name) and bound[name].id == name, (
            f"the assignment service does not reuse the stored-baseline register: {name}"
        )

    capture_service = _assigned_call(
        RUNTIME, "baseline_capture_service", "P6BaselineCaptureService"
    )
    assert capture_service.args, "the capture service is built without its repositories"
    capture_api = ast.dump(
        _assigned_call(RUNTIME, "baseline_capture_api", "P6BaselineCaptureAPI")
    )
    assert "baseline_capture_service" in capture_api, (
        "the capture route must serve the same service the current source reads"
    )
    current_source = _assigned_call(
        RUNTIME, "baseline_current_source", "CapturedStateBaselineCurrentSource"
    )
    assert [arg.id for arg in current_source.args] == ["baseline_capture_service"], (
        "the current-state source must wrap the very capture service that stores "
        "the baseline it is compared against"
    )

    for keyword, constructor in (
        ("p6_baseline_update_api", "P6BaselineUpdateAPI"),
        ("p6_baseline_conversion_api", "P6BaselineConversionAPI"),
    ):
        call = _assigned_call(RUNTIME, keyword, constructor)
        service = call.args[0]
        assert isinstance(service, ast.Call), f"{keyword} has no built service"
        kwargs = {kw.arg: kw.value for kw in service.keywords if kw.arg}
        current = kwargs.get("current_source")
        assert isinstance(current, ast.Name) and current.id == "baseline_current_source", (
            f"{keyword} composes without the captured-state current source: "
            f"{ast.dump(service)}"
        )
        dumped = ast.dump(service)
        assert "baseline_activity_repository" in dumped, dumped
        assert "transaction_manager" in dumped, dumped


def _constructor_keywords(path: Path, constructor: str) -> dict[str, ast.expr]:
    """Keywords of the first ``Constructor(...)`` call, however its result is bound."""

    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if called == constructor:
            return {kw.arg: kw.value for kw in node.keywords if kw.arg}
    raise AssertionError(f"{path.name} never builds {constructor}")


def test_the_oauth_authorization_server_is_composed_in_production() -> None:
    """§9 must not ship as a family nobody mounts.

    The authorization server reaches the deployment through two keywords on the same
    composition call every other surface uses. Half-wired, ``/api/oauth/*`` answers
    ``ROUTE_NOT_FOUND`` while the plugin advertises a CUBI connection, which is the
    failure this file exists to catch.
    """

    keywords = _called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app")
    for keyword in ("identity_service", "oauth_service"):
        assert keyword in keywords, f"production_runtime does not pass {keyword}"
        value = keywords[keyword]
        assert not (
            isinstance(value, ast.Constant) and value.value is None
        ), f"production_runtime passes {keyword}=None"

    built = _assigned_call(RUNTIME, "oauth_service", "OAuthAuthorizationService")
    dumped = ast.dump(built)
    # The deployed grant store, not the preview's SQLite table: a connector's code has
    # to survive the process that issued it.
    assert "PostgresOAuthStore" in dumped, dumped
    # The authority is the very service the session cookie is verified against, so a
    # logout or a deactivation ends a live bearer on the next call.
    assert "attr='identity'" in dumped, dumped
    # The issuer is the deployment's own origin, so the metadata document and every
    # endpoint it advertises are addresses the connector can actually reach.
    assert "public_origin" in dumped, dumped


def test_the_hosted_surface_opens_only_the_authorization_namespace() -> None:
    """The browser Origin gate cannot apply to a native connector.

    ``ProductionWebApp`` refuses a state-changing ``/api`` call with no matching
    Origin, and a desktop connector sends neither Origin nor Referer. The exception is
    pinned structurally here rather than trusted to a passing request: the OAuth
    namespace takes a gate-free branch, the gate itself stays in place for every other
    ``/api`` path, and the branch is switched off unless the runtime says the surface
    was wired.
    """

    web = _constructor_keywords(RUNTIME, "ProductionWebApp")
    assert isinstance(web.get("oauth_enabled"), ast.Constant), "oauth_enabled is not literal"
    assert web["oauth_enabled"].value is True, "the deployed app leaves the surface off"

    tree = ast.parse(WEB.read_text(encoding="utf-8"))
    functions = {
        node.name: node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name in {"_api", "_dispatch"}
    }
    assert {"_api", "_dispatch"} <= set(functions), sorted(functions)

    dispatch = ast.dump(functions["_dispatch"])
    assert "OAUTH_API_PREFIX" in dispatch, "the namespace is not branched"
    assert "OAUTH_METADATA_PATH" in dispatch, "the metadata document is not routed"
    assert "OAUTH_SURFACE_DISABLED" in dispatch, "an unwired deployment is not refused by name"
    assert (
        "arg='browser_gate', value=Constant(value=False)" in dispatch
    ), "the OAuth branch does not disable the browser gate"

    api = ast.dump(functions["_api"])
    assert "'browser_gate'" in api, "the origin gate no longer consults its own flag"
    assert "CSRF_ORIGIN_MISMATCH" in api, "the origin gate was dropped entirely"




def test_the_mcp_gateway_the_hosted_transport_needs_is_composed() -> None:
    """A mounted transport with no gateway behind it is a surface that answers nothing.

    The ``/api/mcp`` endpoint reaches the deployment through the same composition call
    every other surface uses, and the gateway must be the platform's own: the
    Engineering authorizer over the real membership rows, the durable audit table, and
    the write-idempotency journal. Without the journal the Gateway refuses every
    capability whose contract carries a side effect, so a connector could list the
    twenty form tools and run none of them.
    """

    for keyword in ("mcp_gateway", "mcp_project_access"):
        assert keyword in _composition_parameters(), f"the builder takes no {keyword}"

    passed = _called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app")
    for keyword in ("mcp_gateway", "mcp_project_access"):
        assert keyword in passed, f"production_runtime does not pass {keyword}"
        value = passed[keyword]
        assert not (
            isinstance(value, ast.Constant) and value.value is None
        ), f"production_runtime passes {keyword}=None"
        assert isinstance(value, ast.Name), f"{keyword} is not a built object"

    gateway = _assigned_call(RUNTIME, "mcp_gateway", "UniversalCapabilityGateway")
    bound = {kw.arg: kw.value for kw in gateway.keywords if kw.arg}
    assert "EngineeringGatewayAuthorizer" in ast.dump(bound.get("authorizer", ast.Constant(0)))
    assert "project_access" in ast.dump(bound.get("authorizer", ast.Constant(0))), (
        "the connector must consult the same membership rows the windows do"
    )
    # One store, both durable halves, over the deployment connection. A second sink
    # would mean a trail nobody reads.
    assert isinstance(bound.get("audit_sink"), ast.Name), "audit_sink is not the built store"
    assert isinstance(bound.get("invocation_journal"), ast.Name), (
        "the deployed gateway has no write journal, so every side-effect tool is refused"
    )
    assert bound["audit_sink"].id == bound["invocation_journal"].id, (
        "audit and journal must be the same store, or a write can be recorded without "
        "being replay-protected"
    )
    store = _assigned_call(RUNTIME, bound["audit_sink"].id, "PostgresAIGatewayStore")
    assert [arg.id for arg in store.args] == ["connection"], ast.dump(store)
    assert isinstance(gateway.args[0], ast.Name) and gateway.args[0].id == "capability_registry"


def test_the_gateway_serves_the_runtime_tools_not_a_second_registry() -> None:
    """§11 forbids a parallel tool surface: the contracts come from the AI runtime."""

    gateway = _assigned_call(RUNTIME, "mcp_gateway", "UniversalCapabilityGateway")
    registry = _assigned_call(RUNTIME, "capability_registry", "CapabilityRegistry")
    assert registry.args == [], "a second registry was built for the connector"

    source = RUNTIME.read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", "") == "register_tools_as_capabilities"
    ]
    assert len(calls) == 1, "the connector registers tools more than once"
    dumped = ast.dump(calls[0])
    assert "capability_registry" in dumped, dumped
    assert "ai_action_runtime" in dumped, (
        "the connector must serve the very tools the AI action runtime registered"
    )


def test_the_form_tools_reach_the_tool_builder_in_production() -> None:
    """Part I's twenty tools are form tools; without the dependency they are absent.

    ``build_ai_action_tools`` registers the form family only when handed a
    ``FormToolDependencies``, so the deployed connector would discover the other tools
    and answer tool-not-found for every form call.
    """

    keywords = _called_keywords(RUNTIME, "build_ai_action_tools")
    form_tools = keywords.get("form_tools")
    assert isinstance(form_tools, ast.Call), "production_runtime passes no form_tools"
    assert getattr(form_tools.func, "id", "") == "FormToolDependencies"
    bound = {kw.arg: kw.value for kw in form_tools.keywords if kw.arg}
    for keyword in ("form_api", "authorization_policy", "project_access"):
        assert isinstance(bound.get(keyword), ast.Name), f"{keyword} is not a built object"
    # The very FormBuilderAPI the form window is composed over: no second form service.
    assert bound["form_api"].id == "form_builder_api", ast.dump(form_tools)
    _assigned_call(RUNTIME, "form_builder_api", "FormBuilderAPI")


def test_the_hosted_mcp_transport_is_mounted_additively() -> None:
    """The endpoint is a family on the same mount list, gated on an authorization server.

    Unconditional mounting would hand a ``/api/mcp`` route to a deployment with no
    OAuth server, where nothing could ever authenticate; shadowing the lifecycle
    router would take the product window away.
    """

    routes = _constructor_keywords(COMPOSITION, "ProjectLifecycleWsgiApp")
    assert "mcp_routes" in ast.dump(routes["extra_routes"]), (
        "the hosted MCP family is not on the mount list"
    )
    built = _assigned_call(COMPOSITION, "mcp_routes", "build_mcp_http_routes")
    bound = {kw.arg: kw.value for kw in built.keywords if kw.arg}
    assert ast.dump(bound["gateway"]).count("mcp_gateway") == 1, (
        "the transport must serve the gateway the runtime composed"
    )
    authenticator = bound.get("authenticator")
    assert isinstance(authenticator, ast.Call), "the transport has no authenticator"
    assert getattr(authenticator.func, "id", "") == "MCPAuthenticator"
    dumped = ast.dump(authenticator)
    assert "identity_service" in dumped and "oauth_service" in dumped, dumped
    assert "project_access" in ast.dump(built), (
        "without the membership service every project pin is refused"
    )
    # The other half of the zero-tools fix: a transport with a membership reader can resolve an
    # unpinned session from the account's own project. Without it the only honest answer is a
    # refusal, and every connector that predates a selection discovers an empty catalog.
    assert bound.get("project_reader") is not None, (
        "the hosted transport composes no project membership reader"
    )
    assert ast.dump(bound["project_reader"]).count("mcp_project_reader") == 1, (
        "the transport must serve the reader the runtime composed, not one it builds itself"
    )
    # An operator pin mounted here would serve every session from one project, which is the
    # opposite of resolving the authenticated caller's own context.
    assert bound.get("config") is None, "the hosted transport was mounted with a config pin"

    tree = ast.parse(COMPOSITION.read_text(encoding="utf-8"))
    guards = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If)
        and "mcp_gateway" in ast.dump(node.test)
    ]
    assert guards, "the MCP mount is not conditional on a gateway"
    test = ast.dump(guards[0].test)
    assert "oauth_service" in test and "identity_service" in test, test


def test_the_hosted_transport_reads_the_projects_the_product_window_lists() -> None:
    """The connector's membership read is the repository the project list itself uses.

    A hosted session with no selection is resolved from ``ProjectRepository.list_for_user``, so the
    answer has to come from the same rows the product's own project window reads. A second
    repository would let the two disagree about which projects an account belongs to - and the
    connector would then serve a catalog for a project the window cannot even open.
    """

    assert "mcp_project_reader" in _composition_parameters(), "the builder takes no reader"

    passed = _called_keywords(RUNTIME, "build_project_lifecycle_wsgi_app")
    reader = passed.get("mcp_project_reader")
    assert isinstance(reader, ast.Name), "production_runtime passes no built reader"
    assert reader.id == "project_repository", ast.dump(reader)

    repo = _assigned_call(RUNTIME, "project_repository", "PostgresProjectRepository")
    assert [arg.id for arg in repo.args] == ["connection"], ast.dump(repo)

    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))
    services = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", "") == "ProjectLifecycleService"
    ]
    assert services, "the deployed composition builds no project lifecycle service"
    assert any(
        any(isinstance(arg, ast.Name) and arg.id == "project_repository" for arg in svc.args)
        for svc in services
    ), "the connector reads a repository the project window does not list from"


def test_the_drift_settlement_family_is_mounted_additively() -> None:
    """Row 68: the settlement register gets an operator door on the same mount list.

    The family rides ``extra_routes`` rather than a branch of the lifecycle router because the register is
    deployment-scoped: there is no project to open, so there is no ``/api/projects`` privilege to ask the
    matrix about. Being on the list is additive - the adapter consults the families before the router - so a
    mount cannot take a product window away. And the mount must be the composition's own engine decision, so a
    preview slice that has no ``cubi_drift_settlement`` table mounts nothing instead of opening a door onto a
    database error.
    """

    routes = _constructor_keywords(COMPOSITION, "ProjectLifecycleWsgiApp")
    mounted = ast.dump(routes["extra_routes"])
    assert mounted.count("Name(id='drift_settlement_routes'") == 1, (
        "the drift-settlement family must be on the mount list exactly once: " + mounted
    )

    built = _assigned_call(
        COMPOSITION, "drift_settlement_routes", "_build_drift_settlement_routes"
    )
    bound = {kw.arg: kw.value for kw in built.keywords if kw.arg}
    # The repository that decides the engine and the central audit register that records the signature: the
    # family gets no second database connection and no private audit sink.
    assert set(bound) == {"activities", "lifecycle_api", "audit_recorder", "clock"}, sorted(bound)
    assert {key: getattr(bound[key], "id", None) for key in bound} == {
        "activities": "activity_master_repository",
        "lifecycle_api": "lifecycle_api",
        "audit_recorder": "central_audit_recorder",
        "clock": "clock",
    }, ast.dump(built)

    tree = ast.parse(COMPOSITION.read_text(encoding="utf-8"))
    builder = next(
        (
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef)
            and node.name == "_build_drift_settlement_routes"
        ),
        None,
    )
    assert builder is not None, "the composition does not build the settlement family"
    body = ast.dump(ast.Module(body=builder.body, type_ignores=[]))
    assert "_register_backend" in body, (
        "the mount decision must be the register's own engine decision, not a fourth opinion"
    )
    assert "'postgres'" in body, "the family does not gate on the Postgres backend"
    bare_returns = [
        node
        for node in ast.walk(builder)
        if isinstance(node, ast.Return)
        and isinstance(node.value, ast.Constant)
        and node.value.value is None
    ]
    assert bare_returns, "the SQLite answer must be to mount nothing, not to mount a broken family"

    # The family writes through the request proxy and must not manage the transaction: the request wrapper
    # owns the commit, which is what keeps a settlement and the rest of the request on one connection.
    family = ROOT / "src" / "construction_pm" / "http" / "drift_settlement_routes.py"
    methods = {
        node.name
        for node in ast.walk(ast.parse(family.read_text(encoding="utf-8")))
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert {"owns", "handle", "_read", "_write"} <= methods, sorted(methods)
    assert not {"commit", "rollback", "connect"} & methods, sorted(methods)
    # Row 70 added its door to this family rather than beside it: the catalog read lives here, and the file a
    # sibling module would have needed does not exist. Both halves matter - a `_catalog` method with a second
    # mounted family would reintroduce the duplicate gate the row was written to avoid.
    assert "_catalog" in methods, sorted(methods)
    assert not (
        ROOT / "src" / "construction_pm" / "http" / "schema_catalog_routes.py"
    ).exists(), "the schema catalog must ride the settlement family, not a module of its own"
    family_text = family.read_text(encoding="utf-8")
    assert '"/api/deployment/catalog"' in family_text, "the catalog path is not a constant of this family"
    assert family_text.count("is_platform_owner(") == 1, (
        "one owner gate must serve both doors: %d calls" % family_text.count("is_platform_owner(")
    )


def test_the_relationship_lag_calendar_editor_is_composed_in_both_runtimes() -> None:
    """SCH-003: Help's lag policy is editable in the deployed app and in the preview.

    Two halves matter. The keyword must reach the router or the sub-route answers
    ``ROUTE_NOT_FOUND``, and each editor must be handed the relationship, calendar
    and schedule-settings repositories: an editor composed without them happily
    stores a calendar reference that the snapshot composer later refuses at
    schedule time, which turns an edit into a failed run.
    """

    preview = ROOT / "src" / "construction_pm" / "preview" / "runtime.py"
    for source, name in ((RUNTIME, "p6_relationship_lag_api"), (preview, "relationship_lag_api")):
        built = _assigned_call(source, name, "P6RelationshipLagAPI")
        arguments = {keyword.arg for keyword in built.keywords if keyword.arg}
        for dependency in (
            "assignment_repository",
            "authorization_policy",
            "relationship_repository",
            "calendar_repository",
            "calendar_snapshot_repository",
            "settings_repository",
        ):
            assert dependency in arguments, f"{source.name} builds the editor without {dependency}"
    for source, name in ((RUNTIME, "p6_relationship_lag_api"), (preview, "relationship_lag_api")):
        passed = _called_keywords(source, "build_project_lifecycle_wsgi_app")
        assert "p6_relationship_lag_api" in passed, f"{source.name} does not mount the editor"
        value = passed["p6_relationship_lag_api"]
        assert isinstance(value, ast.Name) and value.id == name, ast.dump(value)
    composition = _called_keywords(COMPOSITION, "ProjectLifecycleHttpRoutes")
    assert isinstance(composition.get("p6_relationship_lag_api"), ast.Name), (
        "the builder must forward the editor to the router, not drop it"
    )


def test_the_reflection_dialogs_are_mounted_in_the_deployed_runtime() -> None:
    """Help G57535-02's two reflection dialogs must be reachable over HTTP in production.

    Printed p.19-20 of 61 gives Create Reflection and its Copy Baselines sheet, printed
    p.21-22 of 61 and p.112-114 of 187 give Merge Reflection into Source Project behind the
    Preview Changes to Project dialog, and printed p.24 of 61 gives the Projects register's
    read-only Source Project column. The shipped client calls all of them
    (``apps/web/src/scenario-api.ts``), yet ``ScenarioHttpMiddleware`` was wrapped only around
    the preview app, so each path fell through to the lifecycle router and answered
    ROUTE_NOT_FOUND on the deployment.

    Three halves matter, none of which a keyword check can see. The family must be composed
    from the deployment's own Postgres registers (a SQLite register here would read an empty
    journal); the middleware must be fed *that* family rather than a second build of it; and
    the Comparisons window must receive the same differences service and store, because a
    reflection the merge writes and the window reads from another instance is two authorities
    over one append-only journal.
    """

    runtime_text = RUNTIME.read_text(encoding="utf-8")
    assert "ScenarioHttpMiddleware(" in runtime_text, (
        "the deployed app wraps no scenario middleware, so every /api/scenario* route is "
        "unreachable there while the preview serves it"
    )

    built = _assigned_call(RUNTIME, "scenario_family", "compose_scenario_services")
    arguments = {keyword.arg: keyword.value for keyword in built.keywords if keyword.arg}
    for dependency, expected in (
        ("activities", "activity_repository"),
        ("wbs", "wbs_repository"),
        ("relationships", "relationship_repository"),
        ("baselines", "baseline_repository"),
        ("baseline_activities", "baseline_activity_repository"),
        ("baseline_role_assignments", "baseline_role_assignment_repository"),
        ("transactions", "transaction_manager"),
        ("policy", "policy"),
        ("lifecycle_api", "lifecycle_api"),
    ):
        value = arguments.get(dependency)
        assert isinstance(value, ast.Name) and value.id == expected, (
            f"the hosted scenario family is not wired to {expected} ({dependency})"
        )

    mounted = next(
        node
        for node in ast.walk(ast.parse(runtime_text))
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", "") == "ScenarioHttpMiddleware"
    )
    for keyword, index in (("scenarios", 0), ("merge", 2)):
        value = next(
            (kw.value for kw in mounted.keywords if kw.arg == keyword), None
        )
        assert (
            isinstance(value, ast.Subscript)
            and isinstance(value.value, ast.Name)
            and value.value.id == "scenario_family"
            and ast.unparse(value.slice) == str(index)
        ), f"the middleware is not fed the composed family's {keyword}"

    # The transport takes no tenant from the request: it reads the ``cp_session`` cookie and
    # hands the session id to the service, which resolves tenant and actor through
    # ``session_of`` -> the lifecycle boundary's own ``get_session``. Mounting the dialogs on a
    # different boundary than the product's would put the reflection journal outside the
    # isolation rule, so the identity path is pinned as firmly as the stores are.
    identity = next(
        (kw.value for kw in mounted.keywords if kw.arg == "lifecycle_api"), None
    )
    assert isinstance(identity, ast.Name) and identity.id == "lifecycle_api", (
        "the reflection dialogs are mounted on something other than the product's lifecycle"
    )

    # And the mount is conditional: a deployment whose family refused must keep answering
    # ROUTE_NOT_FOUND for /api/scenario* rather than serve a dialog whose merge writes nothing.
    guarded = [
        node
        for node in ast.walk(ast.parse(runtime_text))
        if isinstance(node, ast.If)
        and "scenario_family" in ast.unparse(node.test)
        and any(
            isinstance(stmt, ast.Assign)
            and isinstance(stmt.value, ast.Call)
            and getattr(stmt.value.func, "id", "") == "ScenarioHttpMiddleware"
            for stmt in node.body
        )
    ]
    assert guarded, "the scenario mount is unconditional, so a refused family still mounts"

    comparisons = _called_keywords(RUNTIME, "compose_comparisons_service")
    for shared in ("differences", "runs"):
        value = comparisons.get(shared)
        assert value is not None, f"the window builds its own {shared} again"
        assert "scenario_family" in ast.unparse(value), ast.unparse(value)


def test_the_deployed_assistant_and_studio_follow_the_scenario_mount() -> None:
    """``scenario.read_reflection`` and the What-If studio status come from the mounted family.

    Two halves of one decision, neither visible to a route check. ``ai_workbench/studios.py``
    states that its scenario flag "tracks the scenario service the runtime actually composed",
    so mounting the dialogs while leaving the flag at its default would print "No revision-bound
    scenario service is mounted" above routes that answer. And ``build_ai_action_tools`` builds
    one tool per dependency it is handed, so a runtime that mounts the middleware but passes no
    ``scenario_read`` gives the assistant no reflection read while the register has one -- the
    same preview/production split this unit exists to end.

    Both are pinned to the composed object rather than to a second build of it, because a
    reflection the assistant reads from another store is a second authority over one journal.
    """

    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))

    registry = _called_keywords(RUNTIME, "build_ai_action_tools")
    handed = registry.get("scenario_read")
    assert isinstance(handed, ast.Name) and handed.id == "ai_scenario_read_dependencies", (
        "the deployed assistant is handed no reflection read, so the id is absent on the "
        "deployment and present in Preview"
    )

    built = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", "") == "ScenarioReadDependencies"
    )
    arguments = {keyword.arg: keyword.value for keyword in built.keywords if keyword.arg}
    for dependency, index in (
        ("scenario_service", 0),
        ("merge", 2),
        ("difference", 1),
    ):
        value = arguments.get(dependency)
        assert (
            isinstance(value, ast.Subscript)
            and isinstance(value.value, ast.Name)
            and value.value.id == "scenario_family"
            and ast.unparse(value.slice) == str(index)
        ), f"the assistant's {dependency} is not the family the dialog mounts"

    workbench = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", "") == "WorkbenchCapabilities"
    )
    flags = {keyword.arg: keyword.value for keyword in workbench.keywords if keyword.arg}
    assert "proposal_execution" in flags, flags
    scenario_flag = flags.get("scenario_service")
    assert scenario_flag is not None, (
        "the What-If studio still reports BLOCKED on a deployment that mounts the dialogs"
    )
    assert "scenario_family" in ast.unparse(scenario_flag), ast.unparse(scenario_flag)


def test_the_deployed_simulation_is_built_from_the_mounted_family() -> None:
    """``scenario.simulate_impact`` is handed the deployment's own services, not a second build.

    The tool is the assistant's half of the What-If dialog: it creates a reflection, applies the
    proposed changes to that copy, publishes a real snapshot and answers with the difference. Because
    ``build_ai_action_tools`` publishes one tool per dependency handed, the id was present in Preview
    and absent here -- a hosted assistant that could read a reflection and compare a schedule but
    could not produce one.

    Each keyword is pinned to an object the deployment already routes through rather than to a fresh
    store: a simulation that published snapshots through a second publication API would report an
    impact the ``/p6/comparisons`` journal never saw. The assignment service is pinned to
    ``transaction_manager=None`` for the reason the ``calendar_assignment`` dependency states -- the
    AI runtime owns the execution transaction, so a repository that committed on its own would split
    the reflection's calendar copy from its activity writes -- and the whole construction sits inside
    the same ``scenario_family`` guard as the mount, so a deployment whose family refused publishes
    neither the routes nor the tool.
    """

    tree = ast.parse(RUNTIME.read_text(encoding="utf-8"))

    registry = _called_keywords(RUNTIME, "build_ai_action_tools")
    handed = registry.get("scenario_simulation")
    assert isinstance(handed, ast.Name) and handed.id == (
        "ai_scenario_simulation_dependencies"
    ), "the deployed assistant is handed no simulation, so the id is absent here and present in Preview"

    built = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and getattr(node.func, "id", "") == "ScenarioSimulationDependencies"
    )
    arguments = {keyword.arg: keyword.value for keyword in built.keywords if keyword.arg}
    assert set(arguments) == {
        "scenario_service",
        "difference",
        "lifecycle",
        "publication_api",
        "schedule_facts_provider",
        "activity_api",
        "calendar_api",
        "settings_repository",
        "relationship_api",
        "calendar_assignment",
    }, sorted(arguments)

    for dependency, index in (("scenario_service", 0), ("difference", 1)):
        value = arguments[dependency]
        assert (
            isinstance(value, ast.Subscript)
            and isinstance(value.value, ast.Name)
            and value.value.id == "scenario_family"
            and ast.unparse(value.slice) == str(index)
        ), f"the simulation's {dependency} is not the family the dialog mounts"

    for dependency, expected in (
        ("lifecycle", "lifecycle_api"),
        ("publication_api", "schedule_snapshot_publication_api"),
        ("schedule_facts_provider", "published_schedule_facts"),
        ("activity_api", "activity_api"),
        ("settings_repository", "schedule_settings_repository"),
    ):
        value = arguments[dependency]
        assert isinstance(value, ast.Name) and value.id == expected, (
            f"the simulation's {dependency} is {ast.unparse(value)!r}, not the deployed "
            f"{expected!r} the routes serve from"
        )

    assignment = arguments["calendar_assignment"]
    assert isinstance(assignment, ast.Call), ast.unparse(assignment)
    assignment_keywords = {
        keyword.arg: ast.unparse(keyword.value) for keyword in assignment.keywords
    }
    assert assignment_keywords.get("transaction_manager") == "None", assignment_keywords

    guarded = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If)
        and "scenario_family" in ast.unparse(node.test)
        and any(
            "ScenarioSimulationDependencies" in ast.unparse(statement)
            for statement in node.body
        )
    ]
    assert len(guarded) == 1, "the simulation is built unconditionally, or not guarded by the family"

