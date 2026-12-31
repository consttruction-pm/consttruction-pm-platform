"""Three Engineering registers mount on the deployment engine now, not only on SQLite.

``_build_apply_actuals_routes``, ``compose_update_progress_service`` and
``compose_comparisons_service`` each tested their connection with
``isinstance(connection, sqlite3.Connection)`` and returned ``None`` for anything
else. The deployment hands every repository a request-scoped PostgreSQL proxy,
so on the engine that serves the product the Apply Actuals dialog, the Update
Progress dialog and the Comparisons window were not mounted at all -- the same
shape as the portfolio picker that step 76 fixed, and the reason those families
read as preview-only while their stores and migration steps already existed.

The engine answer now comes from :func:`_register_backend`, the composition's
one engine decision (``production_runtime`` supplies the request proxy, so
``sqlite3.Connection`` names no hosted engine). These legs pin the three
decisions that used to be missing, and the two rules the fix must not break:

* **mounting runs no DDL and issues no statement** on the deployment
  connection -- the relations arrive with migration steps 77, 78 and 79 (and the
  scenario journal with 63), the way step 50 carries the leveling log; a store
  that created its table while the WSGI app is being assembled is the CB-15
  failure shape, which aborts the whole boot on a real server while every
  in-process leg stays green.
* **``None`` stays a real answer** for an unrecognised repository, and the
  SQLite branch is untouched down to the schema it creates at composition.

The Project Checker deliberately stays SQLite-bound here: Help G57535-02 Ch.11
(printed p. 29) narrows the tool to Admin/Project Superuser on every non-SQLite
backend, so mounting the dialog on PostgreSQL without that gate would ship
wider access than the documented rule. It lands with its own gate.
"""

from __future__ import annotations

import sqlite3

from construction_pm.activity_master_repository import PostgresActivityMasterRepository
from construction_pm.apply_actuals_persistence import (
    PostgresApplyActualsRunStore,
    SQLiteApplyActualsRunStore,
)
from construction_pm.http.production_composition import (
    _build_apply_actuals_routes,
    _register_backend,
    compose_comparisons_service,
    compose_update_progress_service,
)
from construction_pm.project_checker_persistence import PostgresProjectCheckerRunStore
from construction_pm.scenario_repository import (
    PostgresScenarioRepository,
    SQLiteScenarioRepository,
)
from construction_pm.update_progress_persistence import (
    PostgresUpdateProgressRunStore,
    SQLiteUpdateProgressRunStore,
)
from tests.test_portfolio_selection_postgres_composition import _FakeRequestConnection


def _sqlite_holder(connection: sqlite3.Connection):
    return type("Repo", (), {"connection": connection})()


def _hosted(**_kwargs):
    """The deployment shape: a Postgres repository over the request-scoped proxy."""

    connection = _FakeRequestConnection()
    return PostgresActivityMasterRepository(connection), connection


# ------------------------------------------------------- the deployment mounts

def test_apply_actuals_mounts_on_the_deployment_engine() -> None:
    activities, connection = _hosted()
    routes = _build_apply_actuals_routes(
        activities=activities,
        settings_repository=object(),
        financial_periods=object(),
        period_actuals=object(),
        assignments=None,
        calendar_registry_factory=None,
        lifecycle_api=object(),
        administration_api=None,
        audit_recorder=None,
        clock=None,
    )
    assert routes is not None, "the hosted engine used to answer None and 404 the namespace"
    assert isinstance(routes._service.runs, PostgresApplyActualsRunStore)
    assert routes._service.runs.connection is connection
    assert connection.statements == [], "boot must stay DDL-free"
    assert (connection.commits, connection.rollbacks) == (0, 0)


def test_update_progress_mounts_on_the_deployment_engine() -> None:
    activities, connection = _hosted()
    service = compose_update_progress_service(
        activities=activities,
        settings_repository=object(),
        assignments=None,
        progress_api=None,
        schedule_facts_provider=lambda *_a: {},
        calendar_registry_factory=None,
        authorization_policy=object(),
        clock=None,
    )
    assert service is not None, "the hosted engine used to answer None and 404 the dialog"
    assert isinstance(service.runs, PostgresUpdateProgressRunStore)
    assert service.runs.connection is connection
    assert connection.statements == []
    assert connection.transactions_opened == 0, "mounting must not open a transaction"


def test_the_comparisons_window_mounts_on_the_deployment_engine() -> None:
    activities, connection = _hosted()
    service = compose_comparisons_service(
        activities=activities,
        wbs=object(),
        relationships=object(),
        lifecycle_api=object(),
        audit_recorder=None,
        clock=None,
    )
    assert service is not None, "the hosted engine used to answer None and 404 the window"
    assert isinstance(service._runs, PostgresScenarioRepository)
    assert connection.statements == []


# --------------------------------------------------- the SQLite branch unchanged

def test_the_sqlite_branch_still_builds_its_own_schema() -> None:
    raw = sqlite3.connect(":memory:")
    try:
        holder = _sqlite_holder(raw)
        routes = _build_apply_actuals_routes(
            activities=holder,
            settings_repository=object(),
            financial_periods=object(),
            period_actuals=object(),
            assignments=None,
            calendar_registry_factory=None,
            lifecycle_api=object(),
            administration_api=None,
            audit_recorder=None,
            clock=None,
        )
        assert routes is not None
        assert isinstance(routes._service.runs, SQLiteApplyActualsRunStore)
        service = compose_update_progress_service(
            activities=holder,
            settings_repository=object(),
            assignments=None,
            progress_api=None,
            schedule_facts_provider=lambda *_a: {},
            calendar_registry_factory=None,
            authorization_policy=object(),
            clock=None,
        )
        assert isinstance(service.runs, SQLiteUpdateProgressRunStore)
        comparisons = compose_comparisons_service(
            activities=holder,
            wbs=object(),
            relationships=object(),
            lifecycle_api=object(),
            audit_recorder=None,
            clock=None,
        )
        assert isinstance(comparisons._runs, SQLiteScenarioRepository)
        tables = {
            row[0]
            for row in raw.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        assert {"apply_actuals_runs", "update_progress_runs", "scenario_reflection"} <= tables
    finally:
        raw.close()


# --------------------------------------------- None stays a real, honest answer

def test_an_unrecognised_repository_still_mounts_nothing() -> None:
    opaque = type("Repo", (), {"connection": object()})()
    assert _register_backend(opaque) is None
    for builder, kwargs in (
        (
            _build_apply_actuals_routes,
            dict(
                activities=opaque,
                settings_repository=object(),
                financial_periods=object(),
                period_actuals=object(),
                assignments=None,
                calendar_registry_factory=None,
                lifecycle_api=object(),
                administration_api=None,
                audit_recorder=None,
                clock=None,
            ),
        ),
        (
            compose_update_progress_service,
            dict(
                activities=opaque,
                settings_repository=object(),
                assignments=None,
                progress_api=None,
                schedule_facts_provider=lambda *_a: {},
                calendar_registry_factory=None,
                authorization_policy=object(),
                clock=None,
            ),
        ),
        (
            compose_comparisons_service,
            dict(
                activities=opaque,
                wbs=object(),
                relationships=object(),
                lifecycle_api=object(),
                audit_recorder=None,
                clock=None,
            ),
        ),
    ):
        assert builder(**kwargs) is None, builder.__name__


def test_the_hosted_checker_mounts_with_the_gate_help_requires() -> None:
    """Help G57535-02 Ch.11 (printed p. 29) is why the dialog can mount on Postgres at all.

    "If P6 Professional is using Oracle, Microsoft SQL, or using Cloud Connect, only users with
    Admin Superuser or Project Superuser rights can access the Project Checker ... If P6
    Professional is using SQLite, any user can access the Project Checker." So the hosted mount
    carries the backend answer (``superuser_only``) and the platform's own profile reader, while
    the SQLite branch keeps the tool open to any account that can read the project.
    """

    from construction_pm.http.production_composition import _build_project_checker_routes

    activities, connection = _hosted()
    administration = type("Admin", (), {"security_profiles": object()})()
    routes = _build_project_checker_routes(
        activities=activities,
        lifecycle_api=object(),
        administration_api=administration,
        audit_recorder=None,
        clock=None,
    )
    assert routes is not None, "the hosted engine used to answer None and 404 the dialog"
    assert routes._superuser_only is True
    assert callable(routes._profile_reader)
    assert isinstance(routes._service.store, PostgresProjectCheckerRunStore)
    assert connection.statements == [], "mounting must stay DDL-free"

    raw = sqlite3.connect(":memory:")
    try:
        preview = _build_project_checker_routes(
            activities=_sqlite_holder(raw),
            lifecycle_api=object(),
            administration_api=None,
            audit_recorder=None,
            clock=None,
        )
        assert preview is not None
        assert preview._superuser_only is False, "SQLite is the backend Help opens to any user"
    finally:
        raw.close()
