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
    "backend_p0_api": "legacy backend P0 surface; production serves the P6 routes",
    "backup_api": "project backup/restore is preview-only",
    "p6_activity_step_api": "activity step templates are preview-only",
    "p6_baseline_assignment_api": "baseline assignment inspection is preview-only",
    "p6_baseline_conversion_api": "baseline conversion is preview-only",
    "p6_baseline_update_api": "baseline update workbook is preview-only",
    "p6_calendar_usage_api": "calendar usage report is preview-only",
    "p6_code_api": "activity-code dictionary maintenance is preview-only",
    "p6_code_assignment_api": "activity-code assignment sync is preview-only",
    "p6_interchange_api": "P6 interchange import/export is preview-only",
    "p6_role_api": "role register maintenance is preview-only",
    "p6_role_details_api": "role details/rate maintenance is preview-only",
    "p6_udf_value_api": "user-defined-field values are preview-only",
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
