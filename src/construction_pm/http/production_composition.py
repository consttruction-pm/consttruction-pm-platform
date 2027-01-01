from __future__ import annotations

import os
import sqlite3
from dataclasses import replace
from typing import Any, Callable, Mapping

from construction_pm.application.authorization import (
    AuthorizationContext,
    AuthorizationPolicy,
    RoleBasedAuthorizationPolicy,
)
from construction_pm.calendar_exception_repository import CalendarExceptionRepository
from construction_pm.calendar_master_repository import CalendarMasterRepository
from construction_pm.calendar_snapshot_repository import CalendarSnapshotRepository
from construction_pm.calendar_work_hours_repository import CalendarWorkHourRepository
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.ai_action_boundary import AIToolPermissionAdapter
from construction_pm.ai_action_activity_tools import build_activity_create_runtime
from construction_pm.backend_p0.api import BackendP0API
from construction_pm.backend_p0.authoritative_schedule_query import AuthoritativeScheduleQueryProvider
from construction_pm.backend_p0.schedule_query import ScheduleQueryAPI, ScheduleQueryApplicationService
from construction_pm.activity_master_repository import (
    ActivityMasterRepository,
    PostgresActivityMasterRepository,
    persisted_activity_count,
)
from construction_pm.activity_progress_history import ActivityProgressHistoryRepository
from construction_pm.backend_p0.transactions import TransactionManager
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import P6ActivityOperationAPI
from construction_pm.p6_activity_progress_api import P6ActivityProgressAPI
from construction_pm.p6_wbs_master_api import P6WBSMasterAPI
from construction_pm.p6_calendar_api import P6CalendarAPI
from construction_pm.p6_calendar_day_facts_api import P6CalendarDayFactsAPI
from construction_pm.p6_calendar_read_api import P6CalendarReadAPI
from construction_pm.p6_calendar_usage_api import P6CalendarUsageAPI
from construction_pm.p6_baseline_activity_api import P6BaselineActivityAPI
from construction_pm.p6_baseline_api import P6BaselineAPI
from construction_pm.p6_baseline_update_api import P6BaselineUpdateAPI
from construction_pm.p6_baseline_assignment_api import P6BaselineAssignmentAPI
from construction_pm.p6_baseline_conversion_api import P6BaselineConversionAPI
from construction_pm.p6_baseline_capture_api import P6BaselineCaptureAPI
from construction_pm.p6_baseline_delete import P6BaselineDeleteAPI
from construction_pm.p6_baseline_update import BaselineCurrentActivitySource
from construction_pm.p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from construction_pm.p6_earned_value_period_series_api import (
    P6EarnedValuePeriodSeriesAPI,
)
from construction_pm.p6_cash_flow_api import P6CashFlowAPI
from construction_pm.p6_field_registry_api import P6FieldRegistryAPI
from construction_pm.p6_udf_value_api import P6UserDefinedFieldValueAPI
from construction_pm.p6_formula_authority_api import P6FormulaAuthorityAPI
from construction_pm.p6_formula_column import P6FormulaColumnAPI
from construction_pm.p6_interchange_api import P6InterchangeAPI
from construction_pm.p6_layout_definition_api import P6LayoutDefinitionAPI
from construction_pm.p6_code_api import P6CodeAPI, P6CodeAssignmentAPI
from construction_pm.p6_persisted_resource_leveling_resolver import build_persisted_resource_leveling_input_resolver
from construction_pm.p6_resource_capacity_read_api import P6ResourceCapacityReadAPI
from construction_pm.p6_resource_capacity_write_api import P6ResourceCapacityWriteAPI
from construction_pm.p6_resource_rate_read_api import P6ResourceRateReadAPI
from construction_pm.p6_resource_rate_write_api import P6ResourceRateWriteAPI
from construction_pm.p6_resource_read_api import P6ResourceReadAPI
from construction_pm.p6_resource_spread_api import P6ResourceSpreadAPI
from construction_pm.p6_resource_write_api import P6ResourceWriteAPI
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.p6_relationship_lag_api import P6RelationshipLagAPI
from construction_pm.p6_constraint_api import P6ConstraintAPI
from construction_pm.constraint_master_repository import ConstraintMasterRepository
from construction_pm.p6_role_api import P6RoleAPI
from construction_pm.p6_role_details_api import P6RoleDetailsAPI
from construction_pm.p6_resource_master_api import P6ResourceAPI
from construction_pm.p6_expense_api import P6ExpenseAPI
from construction_pm.p6_cost_account_api import P6CostAccountAPI
from construction_pm.project_checkout import ProjectCheckoutLease
from construction_pm.p6_obs_api import P6OBSNodeAPI
from construction_pm.p6_financial_period_api import P6FinancialPeriodAPI
from construction_pm.p6_financial_period_calendar_api import (
    P6FinancialPeriodCalendarAPI,
)
from construction_pm.p6_issue_api import P6IssueAPI
from construction_pm.p6_activity_step_api import P6ActivityStepReadAPI
from construction_pm.document_api import DocumentAPI
from construction_pm.external_application_api import ExternalApplicationAPI
from construction_pm.budget_api import BudgetAPI
from construction_pm.cost_api import CostAPI
from construction_pm.risk_api import RiskAPI
from construction_pm.report_api import ReportAPI
from construction_pm.project_closeout import ProjectCloseoutAPI
from construction_pm.administration_api import AdministrationAPI
from construction_pm.p6_id_lengths import P6IdLengthPolicy
from construction_pm.p6_data_limits import P6DataLimitPolicy
from construction_pm.p6_time_periods import P6TimePeriodPolicy
from construction_pm.p6_general_settings import P6GeneralSettingsPolicy
from construction_pm.backup_api import BackupAPI
from construction_pm.exchange_api import ExchangeAPI
from construction_pm.central_audit import CentralAuditAPI, CentralAuditRecorder
from construction_pm.threshold_api import ThresholdAPI
from construction_pm.p6_activity_period_actual_api import P6ActivityPeriodActualAPI
from construction_pm.p6_schedule_snapshot_publication_api import P6ScheduleSnapshotPublicationAPI
from construction_pm.relationship_master_repository import RelationshipMasterRepository
from construction_pm.wbs_master_repository import WBSMasterRepository
from construction_pm.http.project_lifecycle_routes import Clock, ProjectLifecycleHttpRoutes
from construction_pm.form_builder_api import FormBuilderAPI
from construction_pm.ai_action_runtime import (
    AIActionRuntime,
    AIActionRuntimeError,
    AIActionTransactionManager,
)
from construction_pm.ai_assistant_orchestration import (
    AIAssistantTurnOrchestrator,
)
from construction_pm.ai_providers.registry import (
    build_adapters as build_ai_provider_adapters,
    default_provider_id_for as ai_provider_default_id,
    provider_environment_status,
    rate_windows_for as ai_provider_rate_windows,
)
from construction_pm.ai_providers.router import ModelRouter as AIProviderModelRouter
from construction_pm.ai_providers.turn import ProviderTurnService as AIProviderTurnService
from construction_pm.ai_usage_ledger import InMemoryUsageLedger
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.http.operational import OperationalMiddleware
from construction_pm.metrics_export import MetricsExportService, MetricsExportSettings
from construction_pm.observability import OperationalMetrics
from construction_pm.production_readiness import (
    ReadinessService,
    StructuredEventLogger,
    build_readiness_service,
)
from construction_pm.backend_p0.workspace_read import WorkspaceControlRoomReadService
from construction_pm.backend_p0.workspace_read_provider import PersistedWorkspaceReadProvider
from construction_pm.backend_p0.authoritative_schedule_facts import PublishedScheduleFactsProvider
from construction_pm.tracking_read_model import (
    TrackingReadAPI,
    TrackingReadModelService,
    TrackingSources,
)
from construction_pm.p6_resource_assignment_repository import P6ResourceAssignmentRepository
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignmentPeriodRepository,
)
from construction_pm.p6_role_repository import P6RoleRepository
from construction_pm.p6_role_dictionary_repository import P6RoleDictionaryRepository
from construction_pm.resource_explorer import (
    ResourceExplorerAPI,
    ResourceExplorerService,
    ResourceExplorerSources,
)
from construction_pm.p6_resource_master_repository import P6ResourceRepository
from construction_pm.schedule_calculation_context_repository import CalculationContextRepository
from construction_pm.schedule_input_snapshot_repository import ScheduleInputSnapshot, ScheduleInputSnapshotRepository
from construction_pm.scheduling.calendar_context import CalendarResolverRegistry
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.leveling_boundary import SchedulerLevelingInput
from construction_pm.scheduling.leveling_cost_recalculation import LevelingCostInputs
from construction_pm.scheduling_job_api import SchedulingJobAPI
from construction_pm.scheduling_job_lifecycle import (
    SchedulingJobRepository,
    SchedulingJobService,
)
from construction_pm.scheduling_job_runner import SchedulingEngineJobRunner
from construction_pm.global_change_api import GlobalChangeService
from construction_pm.global_change_persistence import (
    ActivityMasterProjectRevisionSource,
    PostgresActivityMasterProjectRevisionSource,
    PostgresGlobalChangeStore,
    SQLiteGlobalChangeStore,
)
from construction_pm.http.global_change_routes import GlobalChangeHttpRoutes
from construction_pm.global_change_definition_api import GlobalChangeDefinitionService
from construction_pm.global_change_definition_persistence import (
    PostgresGlobalChangeDefinitionStore,
    SQLiteGlobalChangeDefinitionStore,
)
from construction_pm.http.global_change_definition_routes import (
    GlobalChangeDefinitionHttpRoutes,
)
from construction_pm.tracking_layout import LAYOUT_KINDS
from construction_pm.tracking_layout_api import TrackingLayoutService
from construction_pm.tracking_layout_persistence import (
    PostgresTrackingLayoutStore,
    SQLiteTrackingLayoutStore,
)
from construction_pm.p6_layout_defaults import default_activity_columns
from construction_pm.http.tracking_layout_routes import TrackingLayoutHttpRoutes
from construction_pm.http.project_remote_exchange_routes import RemoteExchangeHttpRoutes
from construction_pm.leveling_log_api import LevelingLogService
from construction_pm.leveling_log_persistence import (
    PostgresLevelingLogStore,
    SQLiteLevelingLogStore,
)
from construction_pm.portfolio_selection_persistence import (
    PostgresPortfolioSelectionStore,
    SQLitePortfolioSelectionStore,
)
from construction_pm.summarize_persistence import SQLiteProjectSummaryStore
from construction_pm.summarize_postgres import PostgresProjectSummaryStore
from construction_pm.http.leveling_log_routes import LevelingLogHttpRoutes
from construction_pm.apply_actuals_api import ApplyActualsService
from construction_pm.apply_actuals_persistence import (
    PostgresApplyActualsRunStore,
    SQLiteApplyActualsRunStore,
)
from construction_pm.http.apply_actuals_routes import ApplyActualsHttpRoutes
from construction_pm.project_checker_api import ProjectCheckerService
from construction_pm.project_checker_persistence import (
    PostgresProjectCheckerRunStore,
    SQLiteProjectCheckerRunStore,
)
from construction_pm.http.project_checker_routes import ProjectCheckerHttpRoutes
from construction_pm.http.drift_settlement_routes import DriftSettlementHttpRoutes
from construction_pm.http.update_progress_routes import UpdateProgressHttpRoutes
from construction_pm.update_progress_api import UpdateProgressService, facts_from_schedule_data
from construction_pm.update_progress_persistence import (
    PostgresUpdateProgressRunStore,
    SQLiteUpdateProgressRunStore,
)
# TOOLS-006: the window, its service, and the register behind it on both engines. The Postgres
# store arrives through migrations.py step 62, so only the SQLite side is initialize()d here.
from construction_pm.http.top_down_estimation_routes import TopDownEstimationHttpRoutes
from construction_pm.top_down_estimation_application import TopDownEstimationService
from construction_pm.top_down_estimation_persistence import (
    PostgresTopDownEstimationRegister,
    SQLiteTopDownEstimationRegister,
    TopDownEstimationRegister,
)
# PCT-001: the Status Updates window, its service and its register on both engines. The Postgres
# relations arrive through migrations.py step 66, so only the SQLite branch creates anything here.
from construction_pm.backend_p0.models import BackendScope
from construction_pm.http.status_update_routes import StatusUpdateHttpRoutes
from construction_pm.p6_udf_value_api import (
    P6_UDF_VALUE_OBJECT_TYPE,
    P6_UDF_VALUE_REGISTRY_VERSION,
)
from construction_pm.security_privileges import GLOBAL_SCOPE, PROJECT_SCOPE
from construction_pm.security_profiles import TargetUser
from construction_pm.status_update import (
    LeaseReviewReadiness,
    StatusUpdateRegister,
    StatusUpdateService,
)
from construction_pm.status_update_persistence import (
    PostgresStatusUpdateRegister,
    SQLiteStatusUpdateRegister,
)
from construction_pm.project_schedule_settings_repository import (
    ProjectScheduleSettingsRepository,
)
from construction_pm.p6_activity_period_actual_repository import (
    P6ActivityPeriodActualRepository,
)
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriodRepository,
)
# TOOLS-004: Tools ▸ Job Services. The dictionary, its service and its register on both engines;
# the Postgres relation arrives through migrations.py step 67, so only the SQLite branch creates it.
from construction_pm.http.job_service_legs import build_job_service_dispatcher
from construction_pm.http.job_services_routes import JobServicesHttpRoutes
from construction_pm.job_services import JobServiceService
from construction_pm.job_services_persistence import (
    PostgresJobServiceRegister,
    SqliteJobServiceRegister,
)
# PUB-001: Tools ▸ Publish ▸ Project Web Site. The publisher, its registers on both engines and
# the snapshot of the project's stored records its renderer reads; the Postgres relations arrive
# through migrations.py step 68.
from construction_pm.http.project_website_routes import ProjectWebsiteHttpRoutes
from construction_pm.project_website import (
    ProjectWebsiteService,
    WebsiteActivity,
    WebsiteLayout,
    WebsiteLayouts,
    WebsiteReport,
    WebsiteDocument,
    WebsiteIssue,
    WebsiteResource,
    WebsiteRole,
    WebsiteSnapshot,
    WebsiteWbs,
)
from construction_pm.project_website_persistence import (
    PostgresProjectWebsiteRegister,
    SqliteProjectWebsiteRegister,
)


def _register_backend(
    activities: ActivityMasterRepository | None,
) -> tuple[str, object] | None:
    """Which engine can carry a persisted document register, and on which connection.

    ``("sqlite", connection)`` for the preview slice, ``("postgres", connection)`` for
    the deployment, ``None`` for anything else. A window that can list activities but
    cannot write them inside one transaction is worse than no window: the caller would
    get a preview count and then an apply that silently skipped rows, so an unrecognised
    repository still has to answer ``ROUTE_NOT_FOUND`` rather than half-work.

    The PostgreSQL case is keyed on the repository class rather than on the connection
    because the deployment hands repositories a request-scoped proxy whose target is
    bound per request, so no ``isinstance`` test on the connection can tell a database
    dialect at composition time.

    This is one rule for four families -- the Global Change engine and its saved
    specifications, the tracking-layout register (TRK-002) and the leveling-log
    register (SCH-005) -- because all four store documents on the connection the
    authoritative Activity Master already uses, and a register that cannot write inside
    the request transaction is worse than an unmounted one.
    """

    if activities is None:
        return None
    connection = getattr(activities, "connection", None)
    if connection is None:
        return None
    if isinstance(connection, sqlite3.Connection):
        return ("sqlite", connection)
    if isinstance(activities, PostgresActivityMasterRepository):
        return ("postgres", connection)
    return None


def _global_change_backend(
    activities: ActivityMasterRepository | None,
) -> tuple[str, object] | None:
    """The Global Change family's engine decision; the rule is :func:`_register_backend`.

    Kept as the name UTIL-001's composition tests import, and as the place that
    family's reasoning is documented. It delegates: no second copy of the decision
    exists, so a window cannot disagree with the register beside it about which
    engines are mountable.
    """

    return _register_backend(activities)


def _build_global_change_routes(
    *,
    activities: ActivityMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> GlobalChangeHttpRoutes | None:
    """Mount the Global Change window on whichever authoritative store is wired.

    The preview/apply service needs the authoritative Activity Master store and a
    transactional preview/run store on the same connection, which is what
    :func:`_global_change_backend` decides. Both engines now satisfy it: the SQLite
    repository of the preview slice, and ``PostgresActivityMasterRepository`` on the
    deployment, where the store joins the request transaction
    (``global_change_persistence.transaction_scope``) and the request boundary remains
    the only committer.

    Unlike the SQLite branch, the PostgreSQL branch creates no table here. Boot has to
    stay DDL-free, and the request connection is not even bound until a request arrives,
    so the register arrives through ``deployment/migrations.py`` step 48 instead.
    """

    backend = _global_change_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLiteGlobalChangeStore | PostgresGlobalChangeStore = SQLiteGlobalChangeStore(connection)  # type: ignore[arg-type]
        store.initialize()
        revisions: ActivityMasterProjectRevisionSource | PostgresActivityMasterProjectRevisionSource = (
            ActivityMasterProjectRevisionSource(connection)  # type: ignore[arg-type]
        )
    else:
        store = PostgresGlobalChangeStore(connection)
        revisions = PostgresActivityMasterProjectRevisionSource(connection)
    service = GlobalChangeService(
        activities=activities,
        store=store,
        revisions=revisions,
        clock=clock,
    )
    return GlobalChangeHttpRoutes(
        service=service,
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _build_global_change_definition_routes(
    *,
    activities: ActivityMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> GlobalChangeDefinitionHttpRoutes | None:
    """Mount the saved-specification register beside the engine it expands into.

    A specification is a persisted document, so it joins the same connection the activity
    master and the v1 preview/run tables use -- one connection, so a run-plan and the
    rows it later touches cannot disagree about which tenant they belong to. The engine
    decision is :func:`_global_change_backend`'s, shared with the v1 family for exactly
    that reason; an unsupported repository still answers 404 rather than letting a Tools
    window save a specification it then forgets. SQLite creates its table here; the
    PostgreSQL table arrives with migration step 48.
    """

    backend = _global_change_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLiteGlobalChangeDefinitionStore | PostgresGlobalChangeDefinitionStore = (
            SQLiteGlobalChangeDefinitionStore(connection)  # type: ignore[arg-type]
        )
        store.initialize()
    else:
        store = PostgresGlobalChangeDefinitionStore(connection)
    return GlobalChangeDefinitionHttpRoutes(
        service=GlobalChangeDefinitionService(
            store=store, clock=clock, audit_recorder=audit_recorder
        ),
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _build_tracking_layout_routes(
    *,
    activities: ActivityMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> TrackingLayoutHttpRoutes | None:
    """Mount the tracking-layout register on whichever engine the deployment runs.

    A saved layout is a persisted document, so the family needs the same transactional
    connection the activity master uses -- which is what :func:`_register_backend`
    decides. Both engines now satisfy it: the SQLite repository of the preview slice,
    and ``PostgresActivityMasterRepository`` on the deployment, where the store joins
    the request transaction through ``register_transaction.transaction_scope`` and the
    request boundary stays the only committer.

    A deployment wired with some other activity repository still gets ``None``: the
    routes are absent and answer 404 through the lifecycle router, rather than
    pretending a layout was saved. Only the SQLite branch calls ``initialize`` here --
    boot has to stay DDL-free and the request connection is not even bound at
    composition time, so the PostgreSQL relations arrive with ``deployment/migrations``
    step 49.
    """

    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLiteTrackingLayoutStore | PostgresTrackingLayoutStore = (
            SQLiteTrackingLayoutStore(connection)  # type: ignore[arg-type]
        )
        store.initialize()
    else:
        store = PostgresTrackingLayoutStore(connection)
    return TrackingLayoutHttpRoutes(
        service=TrackingLayoutService(
            store=store, clock=clock, audit_recorder=audit_recorder
        ),
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _build_remote_exchange_routes(
    *,
    lifecycle_api: ProjectLifecycleAPI,
    p6_interchange_api: P6InterchangeAPI | None,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    authorization_policy: RoleBasedAuthorizationPolicy | None,
    clock: Clock | None,
) -> RemoteExchangeHttpRoutes | None:
    """The Ch.13 check-out / check-in wizard, on the two authorities it already owes.

    UTIL-002c adds no store, so unlike the tracking-layout register there is no engine question
    here: the wizard reads its open-project answer and its exclusive lease from the lifecycle API,
    and serialises the payload through the interchange API that File > Import/Export already uses.
    Without that API there is nothing for Finish to do, so the family is absent rather than mounted
    half way -- the same posture as every other optional family, and the routes keep their own
    ``INTERCHANGE_UNAVAILABLE`` answer for a deployment that loses the seam later.
    """

    if p6_interchange_api is None:
        return None
    return RemoteExchangeHttpRoutes(
        sessions=lifecycle_api,
        interchange_api=p6_interchange_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _build_portfolio_selection_store(
    *, activities: ActivityMasterRepository | None
) -> SQLitePortfolioSelectionStore | PostgresPortfolioSelectionStore | None:
    """Where a session's current portfolio is remembered, or ``None`` without a known engine.

    ENG-KEY-K013 (File > Select Project Portfolio) stores one preference row per session, so
    it joins the same transactional connection the activity master uses; a portfolio that one
    worker remembers and the next forgets would narrow ``GET /api/projects`` unpredictably.

    The engine answer is :func:`_register_backend`'s, shared with the global-change engine and
    the tracking-layout and leveling-log registers, because the deployment hands repositories a
    request-scoped proxy whose target is bound per request. Testing the connection for
    ``sqlite3.Connection`` here -- which is all this builder used to do -- therefore named no
    hosted engine at all, and ``PUT /api/session/portfolio`` answered
    ``PORTFOLIO_STORE_UNAVAILABLE`` on every deployment while working in the preview slice.
    ``None`` stays a real answer for an unrecognised repository: the picker still lists the
    derived portfolios, the read says ``persisted=false``, and the write refuses rather than
    pretending.
    """

    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLitePortfolioSelectionStore | PostgresPortfolioSelectionStore = (
            SQLitePortfolioSelectionStore(connection)  # type: ignore[arg-type]
        )
        store.initialize()
        return store
    # The relation arrives with migration step 76 rather than from composition, because a
    # deployed connection is pooled and request-scoped: the same split step 50 documents for
    # the leveling register. The store's own ``initialize_schema`` stays available for a
    # caller that holds its own connection, which is what the live legs use.
    return PostgresPortfolioSelectionStore(connection)


def _build_leveling_log_service(
    *,
    activities: ActivityMasterRepository | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> LevelingLogService | None:
    """The leveling register's service on either engine, or ``None`` when neither is wired.

    Like the tracking-layout register, a recorded leveling run is a persisted document,
    so it joins the same transactional connection the activity master uses --
    :func:`_register_backend`'s decision, shared so the two registers cannot disagree
    about which deployment they mount on. Returning ``None`` is still a real answer for
    an unrecognised repository: the provider then runs with no recorder, the schedule
    behaves exactly as it did before SCH-005, and the log routes are absent rather than
    accepting a record nothing saved.
    """

    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLiteLevelingLogStore | PostgresLevelingLogStore = (
            SQLiteLevelingLogStore(connection)  # type: ignore[arg-type]
        )
        store.initialize()
    else:
        store = PostgresLevelingLogStore(connection)
    return LevelingLogService(
        store=store, clock=clock, audit_recorder=audit_recorder
    )


def _build_project_summary_store(
    *,
    activities: ActivityMasterRepository | None,
    wbs: WBSMasterRepository | None,
) -> SQLiteProjectSummaryStore | PostgresProjectSummaryStore | None:
    """Tools > Summarize's register on either engine, or ``None`` when neither is wired.

    The summary rollup is stored data, so it joins the transactional connection the masters already
    use — the activity master's, because that is the one the leveling register documents, with the
    WBS master's as the fallback for a composition that wires the tree without the activity
    repository. ``None`` is a real answer for an unrecognised repository: the route then refuses a
    run with ``SUMMARIZE_STORE_UNAVAILABLE`` instead of showing values nothing saved.

    The PostgreSQL half is what retires the 503. Help's whole sentence for the command is that it
    "saves the new summary values to the project database", and the deployment runs on PostgreSQL,
    so the register needs a PostgreSQL twin (``summarize_postgres``); its tables arrive through
    migration step 57 rather than through composition, exactly as the tracking-layout and
    leveling-log registers' did, which is why only the SQLite store is ``initialize()``d here.
    """

    backend = _register_backend(activities) or _register_backend(wbs)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLiteProjectSummaryStore | PostgresProjectSummaryStore = (
            SQLiteProjectSummaryStore(connection)  # type: ignore[arg-type]
        )
        store.initialize()
    else:
        store = PostgresProjectSummaryStore(connection)
    return store


def _build_leveling_log_routes(
    *,
    service: LevelingLogService | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> LevelingLogHttpRoutes | None:
    if service is None:
        return None
    return LevelingLogHttpRoutes(
        service=service,
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _build_apply_actuals_routes(
    *,
    activities: ActivityMasterRepository | None,
    settings_repository: ProjectScheduleSettingsRepository | None,
    financial_periods: P6FinancialPeriodRepository | None,
    period_actuals: P6ActivityPeriodActualRepository | None,
    assignments: P6ResourceAssignmentRepository | None,
    calendar_registry_factory: Callable[[], CalendarResolverRegistry] | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> ApplyActualsHttpRoutes | None:
    """Mount Apply Actuals, or not at all.

    A run writes activity rows, moves the data date and records an immutable receipt on
    one transaction, so the family binds to the same connection the Activity Master uses
    -- like the tracking-layout and leveling-log registers. Anything missing returns
    ``None`` and the namespace answers 404 through the lifecycle router rather than
    reporting a plan nobody can apply.

    The engine answer is :func:`_register_backend`'s, shared with the portfolio selection
    and drift-settlement registers, because the deployment hands the repositories a
    request-scoped proxy whose target is bound per request: testing this connection for
    ``sqlite3.Connection`` named no hosted engine at all, so Apply Actuals was a preview
    family on a product whose deployment engine is PostgreSQL. The hosted register arrives
    with migration step 78 (``apply-actuals-registers``) rather than from composition, the
    way step 50 carries the leveling log and step 76 the portfolio selection.

    The calendar is resolved per request through ``calendar_registry_factory``, the way
    the earned-value surface resolves it: a project whose persisted calendar cannot be
    built yields ``None`` here and every affected row then carries
    APPLY_ACTUALS_WORKING_DAY_CALENDAR_UNBOUND, which is the honest answer instead of a
    silent seven-day week.
    """

    if activities is None or settings_repository is None:
        return None
    if financial_periods is None or period_actuals is None:
        return None
    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLiteApplyActualsRunStore | PostgresApplyActualsRunStore = (
            SQLiteApplyActualsRunStore(connection)  # type: ignore[arg-type]
        )
        store.initialize()
    else:
        store = PostgresApplyActualsRunStore(connection)

    def _day_resolver(scope, settings):  # type: ignore[no-untyped-def]
        if calendar_registry_factory is None:
            return None
        try:
            return calendar_registry_factory().resolve(settings.project_calendar)
        except Exception:  # noqa: BLE001 - an unbound calendar is a stated limitation
            return None

    return ApplyActualsHttpRoutes(
        service=ApplyActualsService(
            settings=settings_repository,
            activities=activities,
            periods=financial_periods,
            actuals=period_actuals,
            assignments=assignments,
            runs=store,
            clock=None if clock is None else clock.now,
            connection=connection,
            day_resolver=_day_resolver,
        ),
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def compose_update_progress_service(
    *,
    activities: ActivityMasterRepository | None,
    settings_repository: ProjectScheduleSettingsRepository | None,
    assignments: P6ResourceAssignmentRepository | None,
    progress_api: P6ActivityProgressAPI | None,
    schedule_facts_provider: Callable[[Any, Any], Any] | None,
    calendar_registry_factory: Callable[[], CalendarResolverRegistry] | None,
    authorization_policy: Any | None = None,
    clock: Clock | None = None,
) -> UpdateProgressService | None:
    """Build the one Update Progress service this deployment can back, or say it cannot.

    This is the family's only construction site: :func:`_build_update_progress_routes` mounts the
    dialog over it, and a runtime that wants the assistant to answer from the same object calls the
    same function and hands the result to both. The guard rails are the route's own, unchanged --
    Apply writes activity rows, may write assignment unit rows, moves the data date and records an
    immutable receipt on one connection, so the family binds to the same connection the Activity
    Master uses whichever engine that is (on the deployment the register arrives with migration step
    79, ``update-progress-register``), and it reads the *early dates* from the published schedule
    FACT projection because
    :class:`ActivityMaster` carries no ``planned_start`` or ``early_finish`` column. Without that
    provider every candidate row is refused with UPDATE_PROGRESS_SCHEDULE_FACTS_MISSING, which is the
    honest answer -- the alternative is a dialog, or an assistant, that invents a CPM result.

    ``progress_api`` is optional on purpose: a composition without the progress-history stores still
    has an Activity Master, and the family then writes the rows directly instead of claiming events
    it cannot append.
    """

    if activities is None or settings_repository is None:
        return None
    if schedule_facts_provider is None:
        return None
    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLiteUpdateProgressRunStore | PostgresUpdateProgressRunStore = (
            SQLiteUpdateProgressRunStore(connection)  # type: ignore[arg-type]
        )
        store.initialize()
    else:
        store = PostgresUpdateProgressRunStore(connection)

    def _day_resolver(scope, settings):  # type: ignore[no-untyped-def]
        if calendar_registry_factory is None:
            return None
        try:
            return calendar_registry_factory().resolve(settings.project_calendar)
        except Exception:  # noqa: BLE001 - an unbound calendar is a stated limitation
            return None

    def _facts(scope, auth_context):  # type: ignore[no-untyped-def]
        try:
            data = schedule_facts_provider(scope, auth_context)
        except Exception:  # noqa: BLE001 - an unreadable projection is a stated refusal
            return {}
        return facts_from_schedule_data(data)

    return UpdateProgressService(
        settings=settings_repository,
        activities=activities,
        assignments=assignments,
        progress_api=progress_api,
        runs=store,
        facts=_facts,
        authorization_policy=authorization_policy,
        clock=None if clock is None else clock.now,
        connection=connection,
        day_resolver=_day_resolver,
    )


def _build_update_progress_routes(
    *,
    activities: ActivityMasterRepository | None,
    settings_repository: ProjectScheduleSettingsRepository | None,
    assignments: P6ResourceAssignmentRepository | None,
    progress_api: P6ActivityProgressAPI | None,
    schedule_facts_provider: Callable[[Any, Any], Any] | None,
    calendar_registry_factory: Callable[[], CalendarResolverRegistry] | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
    authorization_policy: Any | None = None,
) -> UpdateProgressHttpRoutes | None:
    """Mount Update Progress, or not at all.

    The service comes from :func:`compose_update_progress_service`, the family's only construction
    site -- the same function a runtime calls when it wants the assistant to read the dialog's own
    stores. The route needs the service *with* its ``progress_api``, because an Apply appends
    progress events, so the two are separate instances over one register rather than one shared
    object: the assistant hands the write-only collaborator away and every read it performs is the
    same read the dialog answers with. Everything else is the function's own long-standing contract,
    documented on that helper.
    """

    service = compose_update_progress_service(
        activities=activities,
        settings_repository=settings_repository,
        assignments=assignments,
        progress_api=progress_api,
        schedule_facts_provider=schedule_facts_provider,
        calendar_registry_factory=calendar_registry_factory,
        authorization_policy=authorization_policy,
        clock=clock,
    )
    if service is None:
        return None
    return UpdateProgressHttpRoutes(
        service=service,
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _build_top_down_estimation_routes(
    *,
    activities: ActivityMasterRepository | None,
    wbs: WBSMasterRepository | None,
    assignments: P6ResourceAssignmentRepository | None,
    resources: P6ResourceRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> TopDownEstimationHttpRoutes | None:
    """Mount Tools > Top Down Estimation on whichever authoritative store is wired.

    An Apply reads the WBS subtree, the activity statuses and the assignment rows, then writes
    the remaining units and the history row inside one transaction, so the family needs the same
    connection the Activity Master uses -- which is what :func:`_register_backend` decides. The
    SQLite branch creates its two tables; the PostgreSQL branch creates nothing, because boot has
    to stay DDL-free and migrations.py step 62 owns those relations.

    ``resources`` is optional: without the resource master no assignment can be placed in a
    labour, nonlabour or material class, so the window would answer every Apply with
    TOP_DOWN_NO_ELIGIBLE_ACTIVITIES. The reads still work -- Ch.14's dialog lists the WBS
    elements it can see -- so the family mounts and says so rather than vanishing.
    """

    if activities is None or wbs is None or assignments is None:
        return None
    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    register: TopDownEstimationRegister
    if engine == "sqlite":
        # The SQLite register creates its two relations in its constructor, like the other
        # preview-slice stores; only the Postgres side defers DDL to the migration step.
        register = SQLiteTopDownEstimationRegister(connection)  # type: ignore[arg-type]
    else:
        register = PostgresTopDownEstimationRegister(connection)
    return TopDownEstimationHttpRoutes(
        service=TopDownEstimationService(
            activities=activities,
            wbs=wbs,
            assignments=assignments,
            resources=resources,
            register=register,
            connection=connection,
            clock=None if clock is None else clock.now,
        ),
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


class _StatusUpdateCodeReader:
    """Ch.14's More… code column, read from the registers that actually own codes.

    "Activity codes and their values" (printed "Page 170 of 187") is not a field of the activity
    master: a code is a ``P6CodeAssignmentAPI`` row whose owner is the activity, and the readable
    type and value labels live on the ``P6CodeAPI`` definitions. Both reads run behind the request's
    own auth context, because both APIs refuse a call that cannot answer for a tenant and project --
    and a refusal there is this window's ``code-assignments:unavailable`` answer, not an empty column.
    """

    def __init__(self, assignments: Any, codes: Any) -> None:
        self._assignments = assignments
        self._codes = codes

    def activity_codes(
        self, scope: BackendScope, activity_id: str, *, auth_context: Any
    ) -> list[dict[str, Any]]:
        if auth_context is None:
            raise LookupError("status-update code reads need the request's auth context")
        definitions: dict[str, Mapping[str, Any]] = {}
        for item in self._codes.list(scope, auth_context=auth_context):
            code = item.get("code") or {}
            definitions[str(code.get("code_id", ""))] = code
        rows: list[dict[str, Any]] = []
        for item in self._assignments.list(
            scope, owner_type="ACTIVITY", owner_id=activity_id, auth_context=auth_context
        ):
            assignment = item.get("assignment") or {}
            code_id = str(assignment.get("code_id", ""))
            value_id = str(assignment.get("value_id", ""))
            definition = definitions.get(code_id, {})
            label = next(
                (
                    str(value.get("value") or "")
                    for value in definition.get("values", ())
                    if str(value.get("value_id", "")) == value_id
                ),
                "",
            )
            rows.append(
                {
                    # ``code_type`` and ``value`` are the keys the activity-master fallback prints, so
                    # the client renders one shape whichever register answered.
                    "code_type": str(definition.get("name") or code_id),
                    "code_id": code_id,
                    "value": label or value_id,
                }
            )
        return rows


class _StatusUpdateUdfReader:
    """The "UDFs and their values" half of the same dialog, over ``P6UserDefinedFieldValueAPI``.

    ``read_values`` answers every defined activity UDF, stored or not, and P6's dialog shows an unset
    UDF as an empty cell, so the rows keep the definition's display name and drop the DTO envelope
    rather than making the client unwrap it.
    """

    def __init__(self, api: Any) -> None:
        self._api = api

    def activity_udf_values(
        self, scope: BackendScope, activity_id: str, *, auth_context: Any
    ) -> list[dict[str, Any]]:
        if auth_context is None:
            raise LookupError("status-update UDF reads need the request's auth context")
        rows: list[dict[str, Any]] = []
        for item in self._api.read_values(
            scope,
            P6_UDF_VALUE_REGISTRY_VERSION,
            P6_UDF_VALUE_OBJECT_TYPE,
            activity_id,
            auth_context=auth_context,
        ):
            value = item.get("value")
            rows.append(
                {
                    "field": str(item.get("display_name") or item.get("udf_id") or ""),
                    "value": "" if value is None else str(value),
                }
            )
        return rows


def _status_update_profiles(administration_api: AdministrationAPI | None):
    """The profiles Ch.11's overview sentence asks about, from the platform's own assignments.

    "Users assigned the Project Superuser or Admin Superuser profiles can also process status
    updates" is a statement about :mod:`construction_pm.security_profiles`, so the answer comes from
    ``assigned_profile_ids`` -- which already folds the per-project row and the OBS-element row
    together (G57530-01 §8 p. 60) -- instead of a second copy of that precedence in this window. The
    names are returned because they are what the guide prints; ``SUPERUSER_PROFILES`` also accepts
    the builtin profile ids, for an assignment whose definition row is gone.
    """

    service = getattr(administration_api, "security_profiles", None)
    if service is None:
        return lambda auth_context: ()

    def profiles(auth_context: Any) -> list[str]:
        if auth_context is None:
            return []
        target = TargetUser(
            user_id=str(getattr(auth_context, "user_id", "") or ""),
            tenant_id=str(getattr(auth_context, "tenant_id", "") or ""),
            roles=frozenset(getattr(auth_context, "roles", ()) or ()),
        )
        if not target.user_id or not target.tenant_id:
            return []
        names: list[str] = []
        for scope, project_id in (
            (GLOBAL_SCOPE, ""),
            (PROJECT_SCOPE, str(getattr(auth_context, "project_id", "") or "")),
        ):
            for profile_id in service.assigned_profile_ids(target, scope, project_id):
                profile = service.store.get_profile(target.tenant_id, str(profile_id))
                names.append(str(getattr(profile, "name", "") or profile_id))
        return names

    return profiles


def _build_status_update_routes(
    *,
    activities: ActivityMasterRepository | None,
    progress_api: P6ActivityProgressAPI | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    authorization_policy: AuthorizationPolicy | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
    checkout_lease: ProjectCheckoutLease | None = None,
    p6_code_api: P6CodeAPI | None = None,
    p6_code_assignment_api: P6CodeAssignmentAPI | None = None,
    p6_udf_value_api: P6UserDefinedFieldValueAPI | None = None,
) -> StatusUpdateHttpRoutes | None:
    """Mount Tools > Approvals > Status Updates on whichever authoritative store is wired.

    Approve "applies the data from the selected status updates to the associated activities" (Ch.14,
    printed "Page 168 of 187"), so the card and the activity are written by one runtime: the family
    needs the connection the Activity Master already uses -- which is what :func:`_register_backend`
    decides -- plus the platform's own progress API. The SQLite branch creates its three tables; the
    PostgreSQL branch creates nothing, because boot has to stay DDL-free and migrations.py step 66
    owns those relations.

    ``progress_api`` is required rather than optional. A runtime that can store cards but cannot
    write progress would print Approve and then answer PROGRESS_WRITE_UNAVAILABLE on every click,
    which is the worse of the two honest states. The lease, the code register and the UDF register
    are optional: each only decides whether a printed control answers with the platform's fact or
    says that it has none.

    No ``project_name`` source is wired here, on purpose. Every name in this composition is
    session-scoped (``ProjectLifecycleAPI.get_project`` takes a session id, and the context it
    returns carries no name), so the window prints the project id and the client fills the label it
    already displays -- the same division Update Progress makes with ``?project_name=``.
    """

    if activities is None or progress_api is None:
        return None
    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    register: StatusUpdateRegister
    if engine == "sqlite":
        # The SQLite register creates its relations in its constructor, like the other
        # preview-slice stores; only the Postgres side defers DDL to the migration step.
        register = SQLiteStatusUpdateRegister(connection)  # type: ignore[arg-type]
    else:
        register = PostgresStatusUpdateRegister(connection)
    codes = (
        _StatusUpdateCodeReader(p6_code_assignment_api, p6_code_api)
        if p6_code_assignment_api is not None and p6_code_api is not None
        else None
    )
    udf = _StatusUpdateUdfReader(p6_udf_value_api) if p6_udf_value_api is not None else None
    return StatusUpdateHttpRoutes(
        service=StatusUpdateService(
            register=register,
            activities=activities,
            progress=progress_api,
            # The service's own review gate stays at its default: this boundary asks the profile
            # matrix and ``route_privilege`` for every write before the service runs (see
            # ``_write_denial``), so a second answer inside the service would only decide the same
            # box twice, with a coarser question.
            readiness=LeaseReviewReadiness(lease=checkout_lease),
            codes=codes,
            udf=udf,
            clock=None if clock is None else clock.now,
            profiles=_status_update_profiles(administration_api),
        ),
        sessions=lifecycle_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,  # type: ignore[arg-type]
        audit_recorder=audit_recorder,
        clock=clock,
    )


def compose_comparisons_service(
    *,
    activities: ActivityMasterRepository | None,
    wbs: WBSMasterRepository | None,
    relationships: RelationshipMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
    differences: Any | None = None,
    runs: Any | None = None,
) -> Any | None:
    """Build the Comparisons-window service, or say this deployment cannot back it.

    The single construction site, shared by ``/api/projects/<id>/p6/comparisons`` and the
    assistant's ``schedule.compare``: a recorded comparison is a persisted run, so two
    instances would be two authorities over one journal of runs. The return type is written as
    ``Any`` only because the import below has to stay inside the function -- ``scenario_diff``
    resolves its clock through ``construction_pm.preview.storage``, whose package ``__init__``
    imports that runtime, which imports *this* module. A module-level import here would make
    the composition unimportable in that order, which is the same seam reason
    :func:`_build_comparisons_routes` and :mod:`construction_pm.preview.runtime` give for
    taking the scenario services lazily.

    ``differences`` and ``runs`` are handed through when the caller already owns them. The
    preview runtime builds the scenario engine and its store for the reflection tools, so it
    passes both here and the window reads the journal the merge dialog writes; a caller that
    owns neither gets them built over the Activity Master's own connection.

    Anything the engine would have to guess about returns ``None``: without pre-built objects
    the family needs the scenario store on the same connection the Activity Master uses,
    plus the two repositories the engine reads the other side of the diff from. No half-bound
    service is handed out, because a window or a tool that shows a difference nobody can reopen
    later is worse than the absent one. The engine is the one :func:`_register_backend` names,
    so the deployment gets ``PostgresScenarioRepository`` over its request-scoped connection and
    the relations come from migration step 77 (``scenario-reflection-registers``) rather than
    from composition; the preview slice keeps building its own schema in the store's constructor.

    Nothing in the engine is reconfigured beyond its documented constructor: the same
    repository object, the same lifecycle API, the same central audit recorder.
    """

    if differences is None or runs is None:
        if activities is None or wbs is None or relationships is None:
            return None
        backend = _register_backend(activities)
        if backend is None:
            return None
        engine, connection = backend
        from construction_pm.scenario_diff import ScenarioDifferenceService
        from construction_pm.scenario_repository import (
            PostgresScenarioRepository,
            SQLiteScenarioRepository,
        )

        if engine == "sqlite":
            store: SQLiteScenarioRepository | PostgresScenarioRepository = (
                SQLiteScenarioRepository(connection)  # type: ignore[arg-type]
            )
        else:
            store = PostgresScenarioRepository(connection)
        differences = ScenarioDifferenceService(
            scenarios=store,
            lifecycle=lifecycle_api,
            wbs=wbs,
            activities=activities,
            relationships=relationships,
            **({"clock": clock.now} if clock is not None else {}),
            **({"audit": audit_recorder} if audit_recorder is not None else {}),
        )
        runs = store
    from construction_pm.comparisons_api import ComparisonsService

    return ComparisonsService(
        differences=differences,
        runs=runs,
        **({"clock": clock.now} if clock is not None else {}),
        audit_recorder=audit_recorder,
    )


def _build_comparisons_routes(
    *,
    activities: ActivityMasterRepository | None,
    wbs: WBSMasterRepository | None,
    relationships: RelationshipMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
    comparisons_service: Any | None = None,
) -> ComparisonsHttpRoutes | None:
    """Mount the Comparisons window, or not at all.

    The service comes from :func:`compose_comparisons_service` -- the family's only
    construction site -- unless the deployment already built it there and hands it in, which
    is what production does so the assistant's ``schedule.compare`` and the browser's window
    answer from one object. Without one, the routes are absent and answer 404 through the
    lifecycle router rather than serving a window over a store that cannot keep a run.
    """

    service = (
        comparisons_service
        if comparisons_service is not None
        else compose_comparisons_service(
            activities=activities,
            wbs=wbs,
            relationships=relationships,
            lifecycle_api=lifecycle_api,
            audit_recorder=audit_recorder,
            clock=clock,
        )
    )
    if service is None:
        return None
    from construction_pm.http.comparisons_routes import ComparisonsHttpRoutes as _Routes

    return _Routes(
        service=service,
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _build_project_checker_routes(
    *,
    activities: ActivityMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> ProjectCheckerHttpRoutes | None:
    """Mount the Project Checker on the engine the deployment actually stores projects on.

    The tool reads the stored project and writes only its own report, so it binds to the same
    connection the Activity Master uses, whichever engine :func:`_register_backend` names. The
    hosted register arrives with migration step 63, the way step 50 carries the leveling log and
    step 76 the portfolio selection; mounting issues no DDL of its own.

    Help G57535-02 Ch.11 (printed p. 29) then decides who may use it: "If P6 Professional is
    using Oracle, Microsoft SQL, or using Cloud Connect, only users with Admin Superuser or
    Project Superuser rights can access the Project Checker ... If P6 Professional is using
    SQLite, any user can access the Project Checker." So the non-SQLite mount carries
    ``superuser_only=True`` and resolves the profiles through the platform's own assignment rows
    -- the same reader the Status Updates window uses, which folds the global Admin Superuser row
    and the per-project Project Superuser row together. Without that gate this family would have
    stayed preview-only rather than ship wider than the guide; the gate is the reason it mounts.
    """

    if activities is None:
        return None
    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    if engine == "sqlite":
        store: SQLiteProjectCheckerRunStore | PostgresProjectCheckerRunStore = (
            SQLiteProjectCheckerRunStore(connection)  # type: ignore[arg-type]
        )
        store.initialize()
    else:
        store = PostgresProjectCheckerRunStore(connection)
    return ProjectCheckerHttpRoutes(
        service=ProjectCheckerService(
            connection=connection,
            store=store,
            **({"clock": clock.now} if clock is not None else {}),
        ),
        sessions=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=audit_recorder,
        clock=clock,
        superuser_only=engine != "sqlite",
        profile_reader=_status_update_profiles(administration_api),
    )


def _build_drift_settlement_routes(
    *,
    activities: ActivityMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
) -> DriftSettlementHttpRoutes | None:
    """Mount the operator surface for the drift-settlement register, or not at all.

    The register is a deployment artefact: ``cubi_drift_settlement`` arrives with migration step 64 and lives in
    the same Postgres database the boot migrates. So the family mounts on exactly the engine decision
    :func:`_register_backend` already makes for the register families, and the connection it writes through is the
    request-scoped proxy -- which means the writer's ``INSERT`` commits or rolls back with the request wrapper
    rather than opening a second connection, the same discipline that keeps a checkout lease and its mutation on
    one transaction.

    A preview slice returns ``None``: SQLite has no settlement table, and a surface that created one at request
    time would be a DDL call on the request path, which this composition has ruled out everywhere else. The
    namespace then answers ``ROUTE_NOT_FOUND`` from the lifecycle router, which is the truth rather than a faked
    empty register.
    """

    backend = _register_backend(activities)
    if backend is None or backend[0] != "postgres":
        return None
    return DriftSettlementHttpRoutes(
        connection=backend[1],
        sessions=lifecycle_api,
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _build_job_services_routes(
    *,
    activities: ActivityMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    authorization_policy: AuthorizationPolicy | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
    apply_actuals_routes: Any = None,
    lifecycle_routes: Any = None,
    environment: Mapping[str, str] | None = None,
) -> JobServicesHttpRoutes | None:
    """Mount Tools ▸ Job Services on whichever authoritative store the deployment runs on.

    The dictionary is the tenant's, not the project's -- "Administer Job Services option Determines
    whether the profile will enable users to set up the Apply Actuals, Batch Reports, Export,
    Schedule, and Summarize services to run at specific time intervals using the Job Service" (Ch.12,
    PDF p.485) governs one register that every opened project of the tenant reads. So the family is
    mounted on the same engine decision :func:`_register_backend` makes for the other register
    families: the SQLite branch creates its one relation in its constructor, like the status-update
    store, and the PostgreSQL branch creates nothing, because boot has to stay DDL-free and
    migrations.py step 67 owns ``p6_job_service``.

    The executor is the one from :mod:`construction_pm.http.job_service_legs`, composed against the
    route families this very function is given: Apply Actuals posts to the same
    ``POST /api/projects/<id>/p6/apply-actuals/run`` the dialog uses, and Summarize posts to the
    ``POST /api/projects/<id>/p6/summarize`` the Summary Service dialog uses. That is the whole point
    of the seam -- a tick acquires no authority the operator's window does not show, because the
    session lookup, the module gate and the audit entry are the same code a click travels. A row whose
    type has no reachable engine here is refused by name, and the reasons are in that module's
    docstring: Schedule needs the ``snapshot_id`` a scheduling pass publishes, and Batch Reports and
    Export need an output location this deployment does not have.

    Help puts execution on a component this deployment does not install -- "The Job Service Server
    component must be installed to use the Job Services feature. Also, using the Job Services feature
    requires the appropriate level of security. If a job does not run as scheduled, check with your
    system administrator" (Ch.11 lines 23560-23562) -- and it puts the run under a stored login,
    "Application User Login Name: Lists the login name for the user running the job" (Ch.14 line
    32793). CUBI has neither an EPS enumeration to expand a node target nor a credential for a stored
    login, so a served tick runs as the caller of the tick and the divergence travels in the parity
    register. ``requires_principal`` therefore stays true: an anonymous tick is refused rather than
    run unowned, and the row's Last Run Status says which.

    ``CUBI_JOB_LOG_ROOT`` is what makes Ch.11's "You can mark the Log to File checkbox to send log
    information on the current job to a file you specify" (lines 23592-23593) real: the root belongs to
    the deployment, and :class:`JobFileLogSink` confines every row's path beneath it. With the
    variable unset the run still happens and the row records ``JOB_SERVICE_LOG_SINK_UNSET``, because a
    log nobody can point at is not a log.

    ``administration_api`` is not optional either: without it the profile matrix cannot be asked, and
    a window that paints Add and then writes without the box checked is the worse failure.
    """

    if activities is None or administration_api is None:
        return None
    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    register: Any
    if engine == "sqlite":
        # The SQLite register creates its relation in its constructor, like the other
        # preview-slice stores; only the Postgres side defers DDL to the migration step.
        register = SqliteJobServiceRegister(connection)  # type: ignore[arg-type]
    else:
        register = PostgresJobServiceRegister(connection)
    environment = os.environ if environment is None else environment
    log_root = str(environment.get("CUBI_JOB_LOG_ROOT", "")).strip() or None
    return JobServicesHttpRoutes(
        service=JobServiceService(
            register=register,
            clock=None if clock is None else clock.now,
            dispatcher=build_job_service_dispatcher(
                apply_actuals_routes=apply_actuals_routes,
                lifecycle_routes=lifecycle_routes,
                log_root=log_root,
            ),
        ),
        sessions=lifecycle_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,  # type: ignore[arg-type]
        audit_recorder=audit_recorder,
        clock=clock,
    )


def _composed_website_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(str(item) for item in value)
    return str(getattr(value, "value", value))


def _composed_website_date(value: Any) -> str:
    if value is None:
        return ""
    isoformat = getattr(value, "isoformat", None)
    return str(isoformat()) if callable(isoformat) else str(value)


class _ComposedWebsiteSnapshot:
    """The stored project records a published Web site renders, read through existing services.

    Nothing here writes and nothing derives a schedule figure: the pages are a snapshot of the
    records the rest of the workspace already reads (activities and WBS from their repositories,
    resources and roles from their registers, documents and issues through their APIs when this
    composition carries them). A source the composition does not mount renders an empty section
    with its honest "No …" line instead of inventing rows.
    """

    def __init__(
        self,
        *,
        activities: Any,
        wbs: Any,
        resources: Any = None,
        roles: Any = None,
        documents: Any = None,
        issues: Any = None,
    ) -> None:
        self._activities = activities
        self._wbs = wbs
        self._resources = resources
        self._roles = roles
        self._documents = documents
        self._issues = issues

    def __call__(self, context: Any, auth_context: Any) -> WebsiteSnapshot:
        scope = BackendScope(context.tenant_id, context.project_id, context.revision)
        wbs_rows = tuple(
            WebsiteWbs(
                wbs_id=str(row.wbs_id),
                code=str(row.code),
                name=str(row.name),
                parent_wbs_id=None if row.parent_wbs_id is None else str(row.parent_wbs_id),
                sequence_number=int(getattr(row, "sequence_number", 0) or 0),
                status=_composed_website_text(getattr(row, "status", "")),
            )
            for row in self._wbs.list(scope)
        )
        activity_rows = []
        for row in self._activities.list(scope):
            duration = (
                f"{row.duration_value} {_composed_website_text(row.duration_unit)}".strip()
                if getattr(row, "duration_value", None) is not None
                else ""
            )
            percent = getattr(row, "percent_complete", None)
            activity_rows.append(
                WebsiteActivity(
                    activity_id=str(row.activity_id),
                    name=str(getattr(row, "name", "") or ""),
                    wbs_id=None if getattr(row, "wbs_id", None) is None else str(row.wbs_id),
                    activity_type=_composed_website_text(getattr(row, "activity_type", "")),
                    status=_composed_website_text(getattr(row, "status", "")),
                    duration=duration,
                    duration_type=_composed_website_text(getattr(row, "duration_type", "")),
                    percent_complete="" if percent is None else f"{float(percent):.2f}".rstrip("0").rstrip("."),
                    percent_complete_type=_composed_website_text(
                        getattr(row, "percent_complete_type", "")
                    ),
                    start=_composed_website_date(
                        getattr(row, "actual_start", None) or getattr(row, "remaining_start", None)
                    ),
                    finish=_composed_website_date(
                        getattr(row, "actual_finish", None) or getattr(row, "planned_finish", None)
                    ),
                    expected_finish=_composed_website_date(getattr(row, "expected_finish", None)),
                    actual_start=_composed_website_date(getattr(row, "actual_start", None)),
                    actual_finish=_composed_website_date(getattr(row, "actual_finish", None)),
                    suspend_date=_composed_website_date(getattr(row, "suspend_date", None)),
                    resume_date=_composed_website_date(getattr(row, "resume_date", None)),
                    primary_resource_id=str(getattr(row, "primary_resource_id", None) or ""),
                    cost_account_id=str(getattr(row, "cost_account_id", None) or ""),
                )
            )
        resource_rows: tuple[WebsiteResource, ...] = ()
        if self._resources is not None:
            resource_rows = tuple(
                WebsiteResource(
                    resource_id=str(row.resource_id),
                    name=str(row.name),
                    resource_type=str(getattr(row, "resource_type", "") or ""),
                    parent_resource_id=(
                        None if getattr(row, "parent_resource_id", None) is None else str(row.parent_resource_id)
                    ),
                    unit_of_measure=str(getattr(row, "unit_of_measure", None) or ""),
                )
                for row in self._resources.list(
                    context.tenant_id, context.project_id, context.revision
                )
            )
        role_rows: tuple[WebsiteRole, ...] = ()
        if self._roles is not None:
            role_rows = tuple(
                WebsiteRole(
                    role_id=str(row.role_id),
                    name=str(row.name),
                    description=str(getattr(row, "description", None) or ""),
                )
                for row in self._roles.list(
                    context.tenant_id, context.project_id, context.revision
                )
            )
        document_rows: tuple[WebsiteDocument, ...] = ()
        if self._documents is not None:
            listed = self._documents.list(
                tenant_id=context.tenant_id,
                project_id=context.project_id,
                context=auth_context,
            )
            if isinstance(listed, Mapping) and isinstance(listed.get("documents"), list):
                document_rows = tuple(
                    WebsiteDocument(
                        document_id=str(item.get("document_id", "")),
                        title=str(item.get("title", "")),
                        status=str(item.get("status", "") or ""),
                        category=str(item.get("resource_type", "") or ""),
                    )
                    for item in listed["documents"]
                    if isinstance(item, Mapping)
                )
        issue_rows: tuple[WebsiteIssue, ...] = ()
        if self._issues is not None:
            listed_issues = self._issues.list(scope, auth_context=auth_context)
            rows = listed_issues if isinstance(listed_issues, (list, tuple)) else ()
            for entry in rows:
                issue = entry.get("issue", {}) if isinstance(entry, Mapping) else {}
                if not isinstance(issue, Mapping):
                    continue
                issue_rows = issue_rows + (
                    WebsiteIssue(
                        issue_id=str(issue.get("issue_id", "")),
                        title=str(issue.get("title", "")),
                        status=str(issue.get("status", "") or ""),
                        priority=str(issue.get("priority", "") or ""),
                    ),
                )
        return WebsiteSnapshot(
            project_id=str(context.project_id),
            project_name=str(getattr(context, "project_name", "") or context.project_id),
            wbs=wbs_rows,
            activities=tuple(activity_rows),
            resources=resource_rows,
            roles=role_rows,
            documents=document_rows,
            issues=issue_rows,
        )


def compose_tracking_read_api(
    *,
    activity_master_repository: ActivityMasterRepository | None,
    schedule_facts_provider: Any | None,
    authorization_policy: Any,
    wbs_master_repository: Any | None = None,
    tracking_resource_assignment_repository: Any | None = None,
    tracking_resource_repository: Any | None = None,
    general_settings: P6GeneralSettingsPolicy | None = None,
) -> TrackingReadAPI | None:
    """Build the tracking projection the deployment can back, or say it cannot.

    The single construction site, shared by ``/tracking/read`` and the assistant: tracking reads the
    published schedule FACT projection and persisted assignment facts and never re-runs CPM or money
    calculations, so a composition without a published projection has no tracking to read.

    ``general_settings`` travels with it because the weekly buckets the bar chart and the resource
    profile carry open on the Admin Preferences General tab's Starting Day of Week: an assistant bound
    to a composition without the tab would answer a week total the tracking page no longer shows.
    """

    if activity_master_repository is None or schedule_facts_provider is None:
        return None
    return TrackingReadAPI(
        TrackingReadModelService(
            schedule_facts_provider=schedule_facts_provider,
            sources=TrackingSources(
                activity_repository=activity_master_repository,
                wbs_repository=wbs_master_repository,
                resource_assignment_repository=tracking_resource_assignment_repository,
                resource_repository=tracking_resource_repository,
            ),
            general_settings=general_settings,
        ),
        authorization_policy,
    )


class _ComposedWebsiteLayouts:
    """Resolves the Graphics tab's two layout families from the stores the deployment has.

    Help printed p. 3 of 5 assigns "which activity or tracking layouts to include as graphical reports
    in the Web site", and printed p. 85 of 187 stores the decision on each layout as "Include in project
    web site". A tracking layout is a stored document, so it arrives through the register's own
    visibility-scoped list: a layout shared with nobody shows the site's publisher only what that
    publisher may see. An activity layout is a layout definition, and the deployment composes the
    repository elsewhere (``deployment/production_runtime.py``), so this source accepts one and falls
    back to the canonical Activity Table column set that ``p6_layout_defaults`` documents as the layout
    the window starts from.

    Only visible columns are carried, in the layout's own order: a column the operator hid is not part
    of the report they assigned.
    """

    def __init__(self, *, tracking_store: Any = None, layout_repository: Any = None) -> None:
        self._tracking_store = tracking_store
        self._layout_repository = layout_repository

    @staticmethod
    def _columns(columns: Any) -> tuple[tuple[str, str], ...]:
        return tuple(
            (str(column.field_id), str(getattr(column, "label", "") or ""))
            for column in columns or ()
            if getattr(column, "visible", True)
        )

    def _activity_layout(self, context: Any, layout_scope: str, view_id: str) -> WebsiteLayout | None:
        if self._layout_repository is None:
            return None
        scope = BackendScope(context.tenant_id, context.project_id, context.revision)
        stored = self._layout_repository.get(scope, layout_scope, view_id)
        if stored is None or not getattr(stored, "columns", ()):
            return None
        return WebsiteLayout(
            layout_id=f"activity:{layout_scope}:{view_id}",
            name=f"Activity Table ({layout_scope})",
            family="activity",
            columns=self._columns(stored.columns),
        )

    def __call__(self, context: Any, auth_context: Any) -> WebsiteLayouts:
        actor = str(getattr(auth_context, "user_id", "") or getattr(context, "user_id", "") or "")
        activity: list[WebsiteLayout] = []
        for layout_scope in ("project", "user", "global"):
            found = self._activity_layout(context, layout_scope, "activity")
            if found is not None:
                activity.append(found)
                break
        if not activity:
            activity.append(
                WebsiteLayout(
                    layout_id="activity:default",
                    name="Activity Table (default)",
                    family="activity",
                    columns=self._columns(default_activity_columns()),
                )
            )
        tracking: list[WebsiteLayout] = []
        if self._tracking_store is not None and actor:
            for kind in LAYOUT_KINDS:
                for row in self._tracking_store.list_visible(
                    tenant_id=context.tenant_id,
                    project_id=context.project_id,
                    actor_user_id=actor,
                    kind=kind,
                ):
                    pane = row.top if getattr(row.top, "visible", True) else row.bottom
                    tracking.append(
                        WebsiteLayout(
                            layout_id=f"tracking:{row.layout_id}",
                            name=str(row.name),
                            family="tracking",
                            columns=self._columns(getattr(pane, "columns", ())),
                        )
                    )
        return WebsiteLayouts(activity=tuple(activity), tracking=tuple(tracking))


class _ComposedWebsiteReports:
    """Resolves the Reports tab's assignable reports from the deployment's own report API.

    Help printed p. 3 of 5 step 10 assigns reports to the site ("specify which reports to include in
    the Web site") and printed p. 129 of 187 stores the tick plus the report names. A report is not a
    layout: what it contains is a *run* the project already stored, so the source reads the definitions
    this caller may list and, for the ids actually being published, their latest stored run. A report
    that has never been run is published as exactly that — with its columns and no rows — rather than
    as an empty table that would read as a true zero.
    """

    def __init__(self, *, report_api: Any = None) -> None:
        self._report_api = report_api

    @staticmethod
    def _cell(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, bool):
            return "TRUE" if value else "FALSE"
        return str(value)

    def _headers(self, subject: Any) -> dict[str, str]:
        from construction_pm.report_persistence import report_catalogue

        for entry in report_catalogue():
            if entry.get("subject") != subject:
                continue
            return {
                str(field["key"]): str(field["label"])
                for field in entry.get("fields") or ()
            }
        return {}

    def __call__(self, context: Any, auth_context: Any, wanted: Any) -> tuple[WebsiteReport, ...]:
        if self._report_api is None:
            return ()
        listed = self._report_api.list_definitions(
            tenant_id=context.tenant_id, project_id=context.project_id, context=auth_context
        )
        items = listed.get("reports") if isinstance(listed, dict) else None
        if not isinstance(items, list):
            return ()
        # ``None`` is the tab asking for everything it will list; a sequence is a publish naming the
        # ids whose rows it is about to carry.
        wanted_ids = None if wanted is None else {str(entry) for entry in wanted}
        reports: list[WebsiteReport] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            report_id = str(item.get("report_id") or "")
            name = str(item.get("name") or "")
            subject = str(item.get("subject") or "")
            if not report_id or not name:
                continue
            headers = self._headers(subject)
            columns = tuple(
                (str(column), headers.get(str(column), str(column)))
                for column in item.get("columns") or ()
            )
            run_id, generated_at, generated_by, row_count, rows = "", "", "", 0, ()
            if wanted_ids is None or report_id in wanted_ids:
                # A publish pays only for the ids it carries; the tab's read pays for each definition it
                # is about to stamp, because that stamp is a claim about the project's stored run. The
                # stamp itself costs one listing, never the cells.
                run_id, generated_at, generated_by, row_count, rows = self._latest_run(
                    context,
                    auth_context,
                    report_id,
                    columns,
                    with_rows=wanted_ids is not None,
                )
            reports.append(
                WebsiteReport(
                    report_id=report_id,
                    name=name,
                    subject=subject,
                    columns=columns,
                    rows=rows,
                    run_id=run_id,
                    generated_at=generated_at,
                    generated_by=generated_by,
                    stored_row_count=row_count,
                )
            )
        return tuple(reports)

    def _latest_run(
        self,
        context: Any,
        auth_context: Any,
        report_id: str,
        columns: tuple[tuple[str, str], ...],
        *,
        with_rows: bool,
    ) -> tuple[str, str, str, int, tuple[tuple[str, ...], ...]]:
        """The newest stored run's state, plus — when a publish carries it — its cells.

        ``list_runs`` answers newest-first and already names each run's row count, so the tab's stamp is
        one listing per definition and no cell read at all. A report with no stored run is reported as
        one: the site then prints the assignment without inventing a result for it.
        """

        runs = self._report_api.list_runs(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            report_id=report_id,
            context=auth_context,
        )
        entries = runs.get("runs") if isinstance(runs, dict) else None
        if not isinstance(entries, list) or not entries or not isinstance(entries[0], dict):
            return "", "", "", 0, ()
        summary = entries[0]
        run_id = str(summary.get("run_id") or "")
        if not run_id:
            return "", "", "", 0, ()
        generated_at = str(summary.get("generated_at") or "")
        generated_by = str(summary.get("generated_by") or "")
        listed_count = summary.get("row_count")
        if not with_rows:
            return (
                run_id,
                generated_at,
                generated_by,
                listed_count if isinstance(listed_count, int) and not isinstance(listed_count, bool) else 0,
                (),
            )
        run = self._report_api.read_run(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            report_id=report_id,
            run_id=run_id,
            context=auth_context,
        )
        if not isinstance(run, dict) or not isinstance(run.get("rows"), list):
            return run_id, generated_at, generated_by, 0, ()
        order = [field_id for field_id, _ in columns]
        rows = tuple(
            tuple(self._cell(row.get(field_id)) for field_id in order)
            for row in run["rows"]
            if isinstance(row, dict)
        )
        return (
            run_id,
            str(run.get("generated_at") or generated_at),
            str(run.get("generated_by") or generated_by),
            len(rows),
            rows,
        )


def _build_project_website_routes(
    *,
    activities: ActivityMasterRepository | None,
    wbs: WBSMasterRepository | None,
    lifecycle_api: ProjectLifecycleAPI,
    administration_api: AdministrationAPI | None,
    authorization_policy: AuthorizationPolicy | None,
    audit_recorder: CentralAuditRecorder | None,
    clock: Clock | None,
    resource_repository: P6ResourceRepository | None = None,
    role_repository: P6RoleRepository | None = None,
    document_api: DocumentAPI | None = None,
    issue_api: P6IssueAPI | None = None,
    layout_repository: Any = None,
    report_api: Any = None,
) -> ProjectWebsiteHttpRoutes | None:
    """Mount Tools ▸ Publish ▸ Project Web Site on the store and snapshot source the deployment has.

    The same engine decision every register family uses: the SQLite branch creates its two
    relations in the register's constructor, while the PostgreSQL branch creates nothing because
    boot stays DDL-free and migration step 68 owns ``p6_project_website`` and
    ``p6_project_website_scheme``. Activities and WBS are the minimum an honest snapshot needs;
    without either there is nothing to publish and the family is not mounted.
    """

    if activities is None or wbs is None:
        return None
    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend
    # The Graphics tab reads the tracking layouts the same register the tracking-layout family writes,
    # constructed exactly as _build_tracking_layout_routes builds it: the SQLite branch initializes
    # because boot stays DDL-free, the PostgreSQL branch relies on migration step 49's relations.
    if engine == "sqlite":
        layout_store: SQLiteTrackingLayoutStore | PostgresTrackingLayoutStore = (
            SQLiteTrackingLayoutStore(connection)  # type: ignore[arg-type]
        )
        layout_store.initialize()
    else:
        layout_store = PostgresTrackingLayoutStore(connection)
    register: Any
    if engine == "sqlite":
        register = SqliteProjectWebsiteRegister(connection)  # type: ignore[arg-type]
    else:
        register = PostgresProjectWebsiteRegister(connection)
    return ProjectWebsiteHttpRoutes(
        service=ProjectWebsiteService(
            register=register,
            snapshot_source=_ComposedWebsiteSnapshot(
                activities=activities,
                wbs=wbs,
                resources=resource_repository,
                roles=role_repository,
                documents=document_api,
                issues=issue_api,
            ),
            clock=None if clock is None else clock.now,
            layout_source=_ComposedWebsiteLayouts(
                tracking_store=layout_store,
                layout_repository=layout_repository,
            ),
            report_source=_ComposedWebsiteReports(report_api=report_api),
        ),
        sessions=lifecycle_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,  # type: ignore[arg-type]
        audit_recorder=audit_recorder,
        clock=clock,
    )


def compose_scheduling_job_api(
    *,
    provider: AuthoritativeScheduleQueryProvider,
    snapshot_repository: ScheduleInputSnapshotRepository,
    scheduling_job_repository: SchedulingJobRepository | None = None,
    scheduling_job_runner: SchedulingEngineJobRunner | None = None,
    scheduling_execution_mode: str = "thread",
    scheduling_worker_token: str | None = None,
    environment: Mapping[str, str] | None = None,
) -> SchedulingJobAPI | None:
    """Compose the one durable-scheduling authority: service, runner, worker token, snapshot bind.

    Lifted out of :func:`build_project_lifecycle_wsgi_app` unchanged in behaviour -- the two
    guard codes, the runner-vs-repository split and the token fallback are its own logic -- so the
    ``/api/v1/schedule/projects/<id>/jobs`` routes and the native assistant can be handed the *same*
    object. That matters here more than it does for a read: the single-flight key that turns a
    double submit into a deduplicated run lives inside ``SchedulingJobService``, so two instances
    over one register would be two authorities deciding whether a calculation is already running.
    The three answers are the three deployments: an explicit runner (process mode, where the child
    builds its own repositories), a repository (thread/inline mode on the live connection), or
    neither. The preview and the stdio connector pass neither, which is why they carry no durable
    run at all -- and why ``schedule.calculate`` is absent from their catalogs rather than mounted
    on an object that cannot execute.
    """
    resolved_environment = os.environ if environment is None else environment
    if scheduling_job_runner is not None:
        return SchedulingJobAPI(
            scheduling_job_runner.service,
            runner=scheduling_job_runner,
            worker_token=scheduling_worker_token
            or resolved_environment.get("CONSTRUCTION_PM_SCHEDULING_WORKER_TOKEN"),
            snapshot_repository=snapshot_repository,
        )
    if scheduling_job_repository is None:
        return None
    scheduling_job_service = SchedulingJobService(scheduling_job_repository)
    if scheduling_execution_mode not in ("thread", "process", "inline"):
        raise ValueError("SCHEDULING_EXECUTION_MODE_INVALID")
    if scheduling_execution_mode == "process":
        # Process workers must build their own repositories in the child;
        # the provider above holds the parent's connection, so composing
        # process mode here would fork a live database handle.
        raise ValueError("SCHEDULING_PROCESS_MODE_REQUIRES_RUNNER")
    runner = SchedulingEngineJobRunner(
        scheduling_job_service,
        provider=provider,
        execution_mode=scheduling_execution_mode,
    )
    return SchedulingJobAPI(
        scheduling_job_service,
        runner=runner,
        worker_token=scheduling_worker_token
        or resolved_environment.get("CONSTRUCTION_PM_SCHEDULING_WORKER_TOKEN"),
        snapshot_repository=snapshot_repository,
    )


def compose_scenario_services(
    *,
    activities: ActivityMasterRepository | None,
    wbs: WBSMasterRepository | None,
    relationships: RelationshipMasterRepository | None,
    baselines: Any,
    baseline_activities: Any,
    baseline_role_assignments: Any,
    lifecycle_api: ProjectLifecycleAPI,
    policy: AuthorizationPolicy,
    transactions: TransactionManager | None,
    checkout_lease: ProjectCheckoutLease | None = None,
    baseline_capture: Any | None = None,
    data_limits: Any | None = None,
    id_lengths: Any | None = None,
    audit_recorder: CentralAuditRecorder | None = None,
    clock: Clock | None = None,
) -> tuple[Any, Any, Any, Any] | None:
    """Build the Scenario family once, on whichever engine this deployment runs.

    Returns ``(scenarios, differences, merge, store)`` -- the two services
    :class:`construction_pm.http.scenario_routes.ScenarioHttpMiddleware` mounts and the one
    scenario store both of them, and the Comparisons window, share -- or ``None`` when a
    dependency is missing.

    This is the hosted mount the family was missing. Every piece already existed and was
    tested: :class:`~construction_pm.scenario_service.ScenarioService` over
    ``PostgresScenarioRepository``, the merge write proven as one PostgreSQL transaction in
    ``tests/integration/test_scenario_merge_postgres_live.py``, and relations arriving with
    migration step 77. Only ``preview/runtime.py`` composed them, so on the deployment each of
    the endpoints the shipped web client calls -- ``scenario/reflections``,
    ``scenario/menu-state``, ``scenario/merge``, ``scenario/merge/preview``,
    ``scenario/merge/history``, ``scenario/copy-baselines`` and ``/api/scenario/source-links``
    (``apps/web/src/scenario-api.ts``) -- never reached a scenario service at all. The
    middleware owns its paths and hands anything else to the app beneath it, so the whole
    family was absent rather than degraded, the same shape as the registers :func:`_register_backend`
    was written to end.

    One instance per authority is the reason this function, not two, exists. A reflection
    journal row is read back by the merge dialog, by the Comparisons window and by the
    assistant's ``schedule.compare``; three construction sites would be three authorities over
    one append-only journal, which is what :func:`compose_comparisons_service` documents against
    its own ``differences``/``runs`` kwargs. The deployment therefore builds the family here and
    hands the same ``differences`` and store into that helper.

    ``None`` is the honest answer to a missing dependency, never a half-bound family: Help
    G57535-02 p.22 makes the Copy Baselines dialog part of the merge procedure, so a merge
    service wired without the baseline registers would answer a marked check box by silently
    copying nothing. The engine comes from :func:`_register_backend`, so the deployment gets
    ``PostgresScenarioRepository`` over its request-scoped connection with no DDL at
    composition time (CB-15), while the preview slice keeps the store that builds its own schema.
    """

    required = (
        activities,
        wbs,
        relationships,
        baselines,
        baseline_activities,
        baseline_role_assignments,
        transactions,
        policy,
    )
    if any(dependency is None for dependency in required):
        return None
    backend = _register_backend(activities)
    if backend is None:
        return None
    engine, connection = backend

    from construction_pm.scenario_api import ScenarioService
    from construction_pm.scenario_diff import ScenarioDifferenceService
    from construction_pm.scenario_merge import ScenarioMergeService
    from construction_pm.scenario_repository import (
        PostgresScenarioRepository,
        SQLiteScenarioRepository,
    )

    store: SQLiteScenarioRepository | PostgresScenarioRepository
    if engine == "sqlite":
        store = SQLiteScenarioRepository(connection)  # type: ignore[arg-type]
    else:
        store = PostgresScenarioRepository(connection)

    when = clock.now if clock is not None else None
    differences = ScenarioDifferenceService(
        scenarios=store,
        lifecycle=lifecycle_api,
        wbs=wbs,
        activities=activities,
        relationships=relationships,
        **({"clock": when} if when is not None else {}),
        **({"audit": audit_recorder} if audit_recorder is not None else {}),
    )
    scenarios = ScenarioService(
        lifecycle=lifecycle_api,
        scenarios=store,
        wbs=wbs,
        activities=activities,
        relationships=relationships,
        baselines=baselines,
        baseline_activities=baseline_activities,
        baseline_role_assignments=baseline_role_assignments,
        **({"data_limits": data_limits} if data_limits is not None else {}),
        **({"id_lengths": id_lengths} if id_lengths is not None else {}),
        **({"clock": when} if when is not None else {}),
        **({"audit": audit_recorder} if audit_recorder is not None else {}),
    )
    merge = ScenarioMergeService(
        lifecycle=lifecycle_api,
        scenarios=store,
        differences=differences,
        activities=activities,
        relationships=relationships,
        wbs=wbs,
        baselines=baselines,
        transactions=transactions,
        policy=policy,
        **({"checkout_lease": checkout_lease} if checkout_lease is not None else {}),
        **({"baseline_capture": baseline_capture} if baseline_capture is not None else {}),
        **({"clock": when} if when is not None else {}),
        **({"audit": audit_recorder} if audit_recorder is not None else {}),
    )
    return (scenarios, differences, merge, store)


def build_project_lifecycle_wsgi_app(
    *,
    lifecycle_api: ProjectLifecycleAPI,
    snapshot_repository: ScheduleInputSnapshotRepository,
    calendar_registry_factory: Callable[[], CalendarResolverRegistry],
    calculation_context_repository: CalculationContextRepository,
    authorization_policy: AuthorizationPolicy,
    activity_master_repository: ActivityMasterRepository | None = None,
    activity_operation_api: P6ActivityOperationAPI | None = None,
    activity_progress_history_repository: ActivityProgressHistoryRepository | None = None,
    activity_progress_transaction_manager: TransactionManager | None = None,
    wbs_master_repository: WBSMasterRepository | None = None,
    workspace_read_v2_service: WorkspaceControlRoomReadService | None = None,
    relationship_master_repository: RelationshipMasterRepository | None = None,
    constraint_master_repository: ConstraintMasterRepository | None = None,
    checkout_lease: ProjectCheckoutLease | None = None,
    schedule_snapshot_publication_api: P6ScheduleSnapshotPublicationAPI | None = None,
    backend_p0_api: BackendP0API | None = None,
    p6_field_registry_api: P6FieldRegistryAPI | None = None,
    p6_udf_value_api: P6UserDefinedFieldValueAPI | None = None,
    p6_layout_definition_api: P6LayoutDefinitionAPI | None = None,
    p6_code_api: P6CodeAPI | None = None,
    p6_code_assignment_api: P6CodeAssignmentAPI | None = None,
    p6_formula_authority_api: P6FormulaAuthorityAPI | None = None,
    p6_formula_column_api: P6FormulaColumnAPI | None = None,
    p6_calendar_read_api: P6CalendarReadAPI | None = None,
    p6_calendar_day_facts_api: P6CalendarDayFactsAPI | None = None,
    p6_calendar_usage_api: P6CalendarUsageAPI | None = None,
    p6_calendar_api: P6CalendarAPI | None = None,
    p6_baseline_api: P6BaselineAPI | None = None,
    p6_baseline_activity_api: P6BaselineActivityAPI | None = None,
    p6_baseline_update_api: P6BaselineUpdateAPI | None = None,
    p6_baseline_assignment_api: P6BaselineAssignmentAPI | None = None,
    p6_baseline_conversion_api: P6BaselineConversionAPI | None = None,
    p6_baseline_capture_api: P6BaselineCaptureAPI | None = None,
    # BASE-001 — Help G57535-02 "Delete a baseline" (engineering pages.txt:14921-14929, printed p.11
    # of 61). The API is built with the baseline and role registers by the runtime; the summarize
    # store is attached below because that is the only place this composition has it.
    p6_baseline_delete_api: P6BaselineDeleteAPI | None = None,
    # SCH-003 — per-relationship lag-calendar editor. Help's dialog only offers the project-wide
    # selector (engineering pages.txt:32043-32048); the platform already persists per-relationship
    # rows and the shared core already consumes them, so the runtime builds this API next to the
    # relationship register and the route refuses when it is absent.
    p6_relationship_lag_api: P6RelationshipLagAPI | None = None,
    # Summarize's Project Baseline field (ch. 11 printed p. 11) can name the live project, and the
    # handler reads that choice through the same source Update Baselines uses. Absent composition
    # reports baseline_read: false rather than silently rolling nothing.
    p6_baseline_current_source: BaselineCurrentActivitySource | None = None,
    p6_earned_value_read_api: P6EarnedValueReadModelAPI | None = None,
    p6_earned_value_period_api: P6EarnedValuePeriodSeriesAPI | None = None,
    p6_cash_flow_api: P6CashFlowAPI | None = None,
    p6_activity_period_actual_api: P6ActivityPeriodActualAPI | None = None,
    # PRO-002 reads the stores under these APIs: the Apply Actuals service needs the
    # domain rows (period end dates, assignment units) rather than the DTO shape, and it
    # runs inside one write transaction, so the request's auth context is not its gate.
    p6_activity_period_actual_repository: P6ActivityPeriodActualRepository | None = None,
    p6_financial_period_repository: P6FinancialPeriodRepository | None = None,
    project_schedule_settings_repository: ProjectScheduleSettingsRepository | None = None,
    p6_interchange_api: P6InterchangeAPI | None = None,
    p6_role_api: P6RoleAPI | None = None,
    p6_role_details_api: P6RoleDetailsAPI | None = None,
    p6_resource_api: P6ResourceAPI | None = None,
    p6_expense_api: P6ExpenseAPI | None = None,
    p6_cost_account_api: P6CostAccountAPI | None = None,
    p6_obs_node_api: P6OBSNodeAPI | None = None,
    p6_financial_period_api: P6FinancialPeriodAPI | None = None,
    p6_financial_period_calendar_api: P6FinancialPeriodCalendarAPI | None = None,
    p6_issue_api: P6IssueAPI | None = None,
    p6_activity_step_api: P6ActivityStepReadAPI | None = None,
    document_api: DocumentAPI | None = None,
    external_application_api: ExternalApplicationAPI | None = None,
    # The one Comparisons-window service, built by ``compose_comparisons_service`` at the
    # runtime edge so the assistant's ``schedule.compare`` and ``/api/comparisons/*`` share it.
    # Left ``None`` here means "compose it inside the mount", which is what every caller that
    # never shows the assistant does; nobody gets a second instance of either.
    comparisons_service: Any | None = None,
    tracking_read_api: TrackingReadAPI | None = None,
    tracking_resource_assignment_repository: P6ResourceAssignmentRepository | None = None,
    tracking_resource_repository: P6ResourceRepository | None = None,
    tracking_resource_period_repository: P6ResourceAssignmentPeriodRepository | None = None,
    tracking_role_repository: P6RoleRepository | None = None,
    tracking_role_dictionary_repository: P6RoleDictionaryRepository | None = None,
    tracking_resource_security: object | None = None,
    resource_explorer_api: ResourceExplorerAPI | None = None,
    budget_api: BudgetAPI | None = None,
    cost_api: CostAPI | None = None,
    threshold_api: ThresholdAPI | None = None,
    risk_api: RiskAPI | None = None,
    report_api: ReportAPI | None = None,
    closeout_api: ProjectCloseoutAPI | None = None,
    administration_api: AdministrationAPI | None = None,
    # G57530-01 §4 p. 39: Admin Preferences, ID Lengths tab. The policy
    # reads the stored row per write, so a saved maximum applies to the
    # next added or edited code.
    id_lengths_policy: P6IdLengthPolicy | None = None,
    # G57530-01 §4 pp. 38-39: the Data Limits tab ceilings, from the same
    # preferences row. Optional, because a composition built without it keeps the
    # tab's widest ceiling rather than refusing to start.
    data_limits_policy: P6DataLimitPolicy | None = None,
    # G57530-01 §4 p. 39: the Time Periods tab, which decides whether a
    # versioned calendar or the tab's own factors convert a non-hourly rate.
    # Optional, because a composition built without it keeps the calendar.
    time_periods_policy: P6TimePeriodPolicy | None = None,
    # G57535-02 ch. 12 printed p. 5 with its Note, ch. 14 printed p. 72: the General tab's
    # Starting Day of Week. The two week-bucketed reads (the tracking bar chart and profile,
    # the Resource Explorer's time-phased periods) group on it. Optional, because a
    # composition built without it keeps the Monday bucket CUBI already presented.
    general_settings_policy: P6GeneralSettingsPolicy | None = None,
    exchange_api: ExchangeAPI | None = None,
    central_audit_api: CentralAuditAPI | None = None,
    central_audit_recorder: CentralAuditRecorder | None = None,
    backup_api: BackupAPI | None = None,
    clock: Clock | None = None,
    scheduling_job_repository: SchedulingJobRepository | None = None,
    scheduling_job_runner: SchedulingEngineJobRunner | None = None,
    scheduling_execution_mode: str = "thread",
    scheduling_worker_token: str | None = None,
    scheduling_job_api_sink: Callable[[SchedulingJobAPI | None], None] | None = None,
    ai_action_runtime: AIActionRuntime | None = None,
    # Mission 83419 WP-A: server-side AI usage accounting. The deployment
    # runtime passes a PostgresUsageLedger on its bound connection; with the
    # provider flag on but no ledger injected, composition falls back to the
    # process-local InMemoryUsageLedger so accounting is never silently off.
    ai_usage_ledger: object | None = None,
    # Mission 83419 WP-B: the AI-spending gate, separate from the engineering
    # PROJECT_READ/WRITE licenses (63844 G3). None = today's behaviour, named
    # (DefaultAllowAIUsage); a production operator installs a real policy by
    # passing its own resolver here.
    ai_usage_entitlements: object | None = None,
    ai_action_permission_adapter: AIToolPermissionAdapter | None = None,
    ai_action_transaction_manager: AIActionTransactionManager | None = None,
    leveling_input_resolver: Callable[[ScheduleInputSnapshot, CalculationContext, CalendarResolverRegistry, AuthorizationContext], SchedulerLevelingInput | None] | None = None,
    cost_inputs_resolver: Callable[[ScheduleInputSnapshot, CalculationContext, AuthorizationContext], LevelingCostInputs | None] | None = None,
    resource_read_api: P6ResourceReadAPI | None = None,
    resource_write_api: P6ResourceWriteAPI | None = None,
    p6_resource_spread_api: P6ResourceSpreadAPI | None = None,
    p6_resource_capacity_read_api: P6ResourceCapacityReadAPI | None = None,
    p6_resource_capacity_write_api: P6ResourceCapacityWriteAPI | None = None,
    p6_resource_rate_read_api: P6ResourceRateReadAPI | None = None,
    p6_resource_rate_write_api: P6ResourceRateWriteAPI | None = None,
    resource_calendar_master_repository: CalendarMasterRepository | None = None,
    resource_calendar_snapshot_repository: CalendarSnapshotRepository | None = None,
    resource_calendar_exception_repository: CalendarExceptionRepository | None = None,
    resource_calendar_work_hours_repository: CalendarWorkHourRepository | None = None,
    form_builder_api: FormBuilderAPI | None = None,
    knowledge_database: str | None = None,
    knowledge_plan_port: object | None = None,
    knowledge_services: object | None = None,
    readiness_service: ReadinessService | None = None,
    readiness_probes: Mapping[str, Callable[[], object]] | None = None,
    request_logger: StructuredEventLogger | None = None,
    operational_metrics: OperationalMetrics | None = None,
    metrics_export: MetricsExportService | None = None,
    environment: Mapping[str, str] | None = None,
    operational_endpoints: bool = True,
    # The authorization server needs the identity service that owns the session
    # behind the cookie, so a deployment that has no identity gets no OAuth surface
    # rather than one that answers every request with a refusal.
    identity_service: object | None = None,
    oauth_service: object | None = None,
    # The hosted MCP connector needs the Gateway the deployment composed, because a
    # session must invoke the same capabilities the native assistant does. With no
    # gateway there is no /api/mcp at all rather than one that refuses every request.
    mcp_gateway: object | None = None,
    mcp_project_access: object | None = None,
    # The hosted connector needs the deployment's own project repository, not a name from the
    # request: it is what lets a session with no pin be resolved from the membership rows the
    # product's project list already reads. Absent it, such a session is refused by name.
    mcp_project_reader: object | None = None,
    # Which project a grant selected has to be readable from every instance, so it cannot live in a
    # dictionary on one server object. The deployment passes its own durable store; absent it the
    # selection degrades to the process-local mirror it was before, which a token rotation loses.
    mcp_project_selection: object | None = None,
) -> ProjectLifecycleWsgiApp:
    """Compose the production-facing lifecycle WSGI seam.

    Deployment owns the outer server/runtime and calls this function with its
    concrete lifecycle/session dependencies. Schedule Query is wired here to
    the authoritative snapshot evaluator and persisted CalculationContext;
    HTTP transport remains separate from Shared Core calculations. The optional
    AI action runtime exposes proposal/approval/execution routes only when a
    deployment supplies its current grant provider, durable store, and real
    application-tool handlers. There is deliberately no permissive fallback.
    The optional ``cost_inputs_resolver`` is the application-bound seam that
    supplies persisted, effective-dated rate facts and assignments when a
    schedule requests post-leveling cost recalculation; the evaluator itself
    never reads a repository.
    The assistant is provider-free and uses deterministic command parsing.
    It is enabled only when CUBI_AI_ENABLED=true with a valid action runtime.
    """
    resolved_environment = os.environ if environment is None else environment
    assistant_enabled = resolved_environment.get(
        "CUBI_AI_ENABLED", ""
    ).strip().lower() in {"1", "true", "yes"}

    resource_resolver_dependencies = (
        resource_read_api,
        resource_calendar_master_repository,
        resource_calendar_snapshot_repository,
        resource_calendar_exception_repository,
        resource_calendar_work_hours_repository,
    )
    if leveling_input_resolver is not None and any(
        dependency is not None for dependency in resource_resolver_dependencies
    ):
        raise ValueError("RESOURCE_LEVELING_RESOLVER_CONFIGURATION_CONFLICT")
    if any(dependency is not None for dependency in resource_resolver_dependencies):
        if not all(dependency is not None for dependency in resource_resolver_dependencies):
            raise ValueError("RESOURCE_LEVELING_RESOLVER_DEPENDENCIES_INCOMPLETE")
        leveling_input_resolver = build_persisted_resource_leveling_input_resolver(
            resource_read_api=resource_read_api,
            calendar_master_repository=resource_calendar_master_repository,
            calendar_snapshot_repository=resource_calendar_snapshot_repository,
            calendar_exception_repository=resource_calendar_exception_repository,
            calendar_work_hours_repository=resource_calendar_work_hours_repository,
            time_periods_policy=time_periods_policy,
        )
    # Built before the provider: the leveling log is written by the calculation
    # itself, so the register has to exist by the time a leveled schedule runs.
    leveling_log_service = _build_leveling_log_service(
        activities=activity_master_repository,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    provider = AuthoritativeScheduleQueryProvider(
        snapshot_repository=snapshot_repository,
        calendar_registry_factory=calendar_registry_factory,
        calculation_context_repository=calculation_context_repository,
        leveling_input_resolver=leveling_input_resolver,
        cost_inputs_resolver=cost_inputs_resolver,
        # SCH-006's stored half. A single aggregate read per answered query, bound to
        # the same scope predicate the snapshot was composed from, and absent whenever
        # no Activity Master is wired — which the served document then reports as an
        # unmeasured stored side rather than a zero.
        stored_activity_counter=(
            None
            if activity_master_repository is None
            else lambda scope: persisted_activity_count(
                activity_master_repository, scope
            )
        ),
        leveling_recorder=(
            None if leveling_log_service is None else leveling_log_service.sink
        ),
    )
    schedule_query_api = ScheduleQueryAPI(
        ScheduleQueryApplicationService(
            provider=provider,
            authorization_policy=authorization_policy,
        )
    )
    scheduling_job_api = compose_scheduling_job_api(
        provider=provider,
        snapshot_repository=snapshot_repository,
        scheduling_job_repository=scheduling_job_repository,
        scheduling_job_runner=scheduling_job_runner,
        scheduling_execution_mode=scheduling_execution_mode,
        scheduling_worker_token=scheduling_worker_token,
        environment=resolved_environment,
    )
    if scheduling_job_api_sink is not None:
        # The assistant's catalog is composed by the caller before this app exists, so the object
        # the routes answer from travels back through this sink instead of being rebuilt on the
        # other side of the seam. One call, with the very instance mounted on the routes below.
        scheduling_job_api_sink(scheduling_job_api)
    if tracking_read_api is None:
        # Tracking reads the published schedule FACT projection and persisted
        # assignment facts; it never re-runs CPM or money calculations. The assistant reads the
        # same object, so a float or a percent cannot differ between the tracking page and a
        # answered turn -- which is also why the Admin Preferences tab travels with it: weekly
        # buckets must open on the same day in both surfaces or the two disagree by construction.
        tracking_read_api = compose_tracking_read_api(
            activity_master_repository=activity_master_repository,
            schedule_facts_provider=PublishedScheduleFactsProvider(
                snapshot_repository, provider
            ),
            authorization_policy=authorization_policy,
            wbs_master_repository=wbs_master_repository,
            tracking_resource_assignment_repository=tracking_resource_assignment_repository,
            tracking_resource_repository=tracking_resource_repository,
            general_settings=general_settings_policy,
        )
    if resource_explorer_api is None and (
        tracking_resource_repository is not None
        or tracking_resource_assignment_repository is not None
        or tracking_role_repository is not None
    ):
        # The Resource Explorer pane reads the dictionaries and the persisted
        # assignments, not the schedule projection, so it is composed even where no
        # snapshot has ever been published (Help Ch. 8, printed p. 12 of 31).
        resource_explorer_api = ResourceExplorerAPI(
            ResourceExplorerService(
                ResourceExplorerSources(
                    resource_repository=tracking_resource_repository,
                    assignment_repository=tracking_resource_assignment_repository,
                    period_repository=tracking_resource_period_repository,
                    role_repository=tracking_role_repository,
                    role_dictionary_repository=tracking_role_dictionary_repository,
                ),
                general_settings=general_settings_policy,
            ),
            authorization_policy,
            resource_security=tracking_resource_security,
        )
    runtime_config_requested = (
        ai_action_permission_adapter is not None
        or ai_action_transaction_manager is not None
    )
    if ai_action_runtime is not None and runtime_config_requested:
        raise AIActionRuntimeError("AI_ACTION_RUNTIME_CONFIGURATION_CONFLICT")
    if runtime_config_requested:
        if (
            ai_action_permission_adapter is None
            or ai_action_transaction_manager is None
            or activity_master_repository is None
        ):
            raise AIActionRuntimeError("AI_ACTION_RUNTIME_DEPENDENCIES_INCOMPLETE")
        ai_action_runtime = build_activity_create_runtime(
            activity_master_repository=activity_master_repository,
            authorization_policy=authorization_policy,
            permission_adapter=ai_action_permission_adapter,
            transaction_manager=ai_action_transaction_manager,
            clock=None if clock is None else clock.now,
            checkout_lease=checkout_lease,
        )

    ai_assistant_orchestrator = None
    if assistant_enabled:
        if ai_action_runtime is None:
            raise AIActionRuntimeError("AI_ASSISTANT_ACTION_RUNTIME_REQUIRED")
        ai_assistant_orchestrator = AIAssistantTurnOrchestrator(
            action_runtime=ai_action_runtime,
        )

    # Remote-provider chat (mission 63841) is a separate opt-in and a separate
    # route; it never alters what the native assistant composes above. Credential
    # VALUES are read here once, from the server environment, and handed straight
    # to the adapters - composition stores nothing and echoes nothing. With the
    # flag on but no keys, the service still composes so the status route can
    # report "not configured" honestly instead of 404ing.
    ai_provider_service = None
    providers_enabled = resolved_environment.get(
        "CUBI_AI_PROVIDERS_ENABLED", ""
    ).strip().lower() in {"1", "true", "yes"}
    if providers_enabled:
        if ai_action_runtime is None:
            raise AIActionRuntimeError("AI_PROVIDERS_ACTION_RUNTIME_REQUIRED")
        provider_adapters = build_ai_provider_adapters(resolved_environment)
        # §6: optional operator default provider — validated here, used by the
        # router strictly as a full-tie preference, never as a quality claim.
        provider_default_id = ai_provider_default_id(resolved_environment, provider_adapters)
        ai_provider_service = AIProviderTurnService(
            ai_action_runtime,
            provider_adapters,
            AIProviderModelRouter(
                provider_adapters,
                default_provider_id=provider_default_id,
                rate_windows=ai_provider_rate_windows(provider_adapters),
            ),
            environment_status=provider_environment_status(resolved_environment),
            usage_ledger=ai_usage_ledger if ai_usage_ledger is not None else InMemoryUsageLedger(),
        )

    activity_master_api = (
        None
        if activity_master_repository is None
        else P6ActivityMasterAPI(
            activity_master_repository,
            authorization_policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            # A Limited WBS Read grant is stated in branch roots; the activity
            # read needs the WBS tree to know what lies below them.
            wbs_repository=wbs_master_repository,
        )
    )
    if (
        activity_progress_history_repository is not None
        or activity_progress_transaction_manager is not None
    ) and (
        activity_master_api is None
        or activity_progress_history_repository is None
        or activity_progress_transaction_manager is None
    ):
        raise ValueError("ACTIVITY_PROGRESS_HISTORY_DEPENDENCIES_INCOMPLETE")
    activity_progress_api = (
        None
        if activity_progress_history_repository is None
        else P6ActivityProgressAPI(
            activity_api=activity_master_api,  # type: ignore[arg-type]
            history_repository=activity_progress_history_repository,
            authorization_policy=authorization_policy,
            relationship_repository=relationship_master_repository,
            activity_repository=activity_master_repository,
            transaction_manager=activity_progress_transaction_manager,
        )
    )
    wbs_master_api = (
        None
        if wbs_master_repository is None
        else P6WBSMasterAPI(
            wbs_master_repository,
            authorization_policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
        )
    )
    relationship_api = (
        None
        if relationship_master_repository is None
        else P6RelationshipAPI(
            relationship_master_repository,
            authorization_policy,
            activity_master_repository,
            checkout_lease=checkout_lease,
        )
    )
    constraint_api = (
        None
        if constraint_master_repository is None
        else P6ConstraintAPI(
            constraint_master_repository,
            authorization_policy,
            activity_master_repository,
            checkout_lease=checkout_lease,
        )
    )
    if (
        workspace_read_v2_service is None
        and activity_master_repository is not None
        and wbs_master_repository is not None
    ):
        workspace_read_v2_service = WorkspaceControlRoomReadService(
            provider=PersistedWorkspaceReadProvider(
                activity_repository=activity_master_repository,
                wbs_repository=wbs_master_repository,
                relationship_repository=relationship_master_repository,
                # RES-006: the same resource register the tracking read model is given,
                # so the activity grid's Primary Resource column can resolve a stored id
                # to its name. Unset leaves the name column unreported, never guessed.
                resource_repository=tracking_resource_repository,
            ),
            authorization_policy=authorization_policy,
        )
    global_change_routes = _build_global_change_routes(
        activities=activity_master_repository,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    global_change_definition_routes = _build_global_change_definition_routes(
        activities=activity_master_repository,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    tracking_layout_routes = _build_tracking_layout_routes(
        activities=activity_master_repository,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    remote_exchange_routes = _build_remote_exchange_routes(
        lifecycle_api=lifecycle_api,
        p6_interchange_api=p6_interchange_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        authorization_policy=authorization_policy,
        clock=clock,
    )
    leveling_log_routes = _build_leveling_log_routes(
        service=leveling_log_service,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    apply_actuals_routes = _build_apply_actuals_routes(
        activities=activity_master_repository,
        settings_repository=project_schedule_settings_repository,
        financial_periods=p6_financial_period_repository,
        period_actuals=p6_activity_period_actual_repository,
        assignments=tracking_resource_assignment_repository,
        calendar_registry_factory=calendar_registry_factory,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    update_progress_routes = _build_update_progress_routes(
        activities=activity_master_repository,
        settings_repository=project_schedule_settings_repository,
        assignments=tracking_resource_assignment_repository,
        progress_api=activity_progress_api,
        schedule_facts_provider=PublishedScheduleFactsProvider(
            snapshot_repository, provider
        ),
        calendar_registry_factory=calendar_registry_factory,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
        authorization_policy=authorization_policy,
    )
    top_down_estimation_routes = _build_top_down_estimation_routes(
        activities=activity_master_repository,
        wbs=wbs_master_repository,
        assignments=tracking_resource_assignment_repository,
        resources=tracking_resource_repository,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    # PCT-001: Tools ▸ Approvals ▸ Status Updates. The lease decides Ch.11's checkout refusal and
    # the two code registers fill the More… dialog, both optional; the progress API is not, because
    # Approve is a progress write.
    status_update_routes = _build_status_update_routes(
        activities=activity_master_repository,
        progress_api=activity_progress_api,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,
        audit_recorder=central_audit_recorder,
        clock=clock,
        checkout_lease=checkout_lease,
        p6_code_api=p6_code_api,
        p6_code_assignment_api=p6_code_assignment_api,
        p6_udf_value_api=p6_udf_value_api,
    )
    comparisons_routes = _build_comparisons_routes(
        activities=activity_master_repository,
        wbs=wbs_master_repository,
        relationships=relationship_master_repository,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
        comparisons_service=comparisons_service,
    )
    # The summary register is read and written by the lifecycle router's own summarize slice,
    # so it is composed here rather than through an extra mount family.
    project_summary_store = _build_project_summary_store(
        activities=activity_master_repository,
        wbs=wbs_master_repository,
    )
    if p6_baseline_delete_api is not None and project_summary_store is not None:
        # BASE-001 — the delete must clear the Project Baseline register rows the snapshot authored,
        # so the same store the summarize slice composes here is handed to it rather than a second
        # connection. A deployment with no summary register keeps the plain API: it deletes the
        # baseline and its activity windows and reports ``rollup_rows_cleared`` 0.
        p6_baseline_delete_api = replace(
            p6_baseline_delete_api, summary_store=project_summary_store
        )
    routes = ProjectLifecycleHttpRoutes(
        lifecycle_api,
        clock=clock,
        p6_activity_master_api=activity_master_api,
        p6_activity_operation_api=activity_operation_api,
        p6_activity_progress_api=activity_progress_api,
        p6_wbs_master_api=wbs_master_api,
        workspace_read_v2_service=workspace_read_v2_service,
        p6_relationship_api=relationship_api,
        p6_relationship_lag_api=p6_relationship_lag_api,
        p6_constraint_api=constraint_api,
        p6_schedule_snapshot_api=schedule_snapshot_publication_api,
        p6_field_registry_api=p6_field_registry_api,
        p6_udf_value_api=p6_udf_value_api,
        p6_layout_definition_api=p6_layout_definition_api,
        p6_code_api=p6_code_api,
        p6_code_assignment_api=p6_code_assignment_api,
        p6_formula_authority_api=p6_formula_authority_api,
        p6_formula_column_api=p6_formula_column_api,
        p6_calendar_read_api=p6_calendar_read_api,
        p6_calendar_day_facts_api=p6_calendar_day_facts_api,
        p6_calendar_usage_api=p6_calendar_usage_api,
        p6_calendar_api=p6_calendar_api,
        p6_baseline_api=p6_baseline_api,
        p6_baseline_activity_api=p6_baseline_activity_api,
        p6_baseline_update_api=p6_baseline_update_api,
        p6_baseline_assignment_api=p6_baseline_assignment_api,
        p6_baseline_conversion_api=p6_baseline_conversion_api,
        p6_baseline_capture_api=p6_baseline_capture_api,
        p6_baseline_delete_api=p6_baseline_delete_api,
        p6_baseline_current_source=p6_baseline_current_source,
        p6_earned_value_read_api=p6_earned_value_read_api,
        p6_earned_value_period_api=p6_earned_value_period_api,
        p6_cash_flow_api=p6_cash_flow_api,
        p6_activity_period_actual_api=p6_activity_period_actual_api,
        p6_interchange_api=p6_interchange_api,
        p6_role_api=p6_role_api,
        p6_role_details_api=p6_role_details_api,
        p6_resource_api=p6_resource_api,
        p6_expense_api=p6_expense_api,
        p6_cost_account_api=p6_cost_account_api,
        p6_obs_node_api=p6_obs_node_api,
        p6_financial_period_api=p6_financial_period_api,
        p6_financial_period_calendar_api=p6_financial_period_calendar_api,
        p6_issue_api=p6_issue_api,
        p6_activity_step_api=p6_activity_step_api,
        document_api=document_api,
        external_application_api=external_application_api,
        tracking_read_api=tracking_read_api,
        resource_explorer_api=resource_explorer_api,
        budget_api=budget_api,
        cost_api=cost_api,
        threshold_api=threshold_api,
        risk_api=risk_api,
        report_api=report_api,
        closeout_api=closeout_api,
        administration_api=administration_api,
        exchange_api=exchange_api,
        central_audit_api=central_audit_api,
        central_audit_recorder=central_audit_recorder,
        backup_api=backup_api,
        p6_resource_read_api=resource_read_api,
        p6_resource_write_api=resource_write_api,
        p6_resource_spread_api=p6_resource_spread_api,
        p6_resource_capacity_read_api=p6_resource_capacity_read_api,
        p6_resource_capacity_write_api=p6_resource_capacity_write_api,
        p6_resource_rate_read_api=p6_resource_rate_read_api,
        p6_resource_rate_write_api=p6_resource_rate_write_api,
        backend_p0_api=backend_p0_api,
        schedule_query_api=schedule_query_api,
        scheduling_job_api=scheduling_job_api,
        ai_action_runtime=ai_action_runtime,
        ai_assistant_orchestrator=ai_assistant_orchestrator,
        ai_provider_service=ai_provider_service,
        ai_usage_entitlements=ai_usage_entitlements,
        form_builder_api=form_builder_api,
        project_summary_store=project_summary_store,
        # ENG-KEY-K013: File > Select Project Portfolio narrows GET /api/projects through the
        # session's stored choice, so the route needs the one-row-per-session store.
        portfolio_store=_build_portfolio_selection_store(
            activities=activity_master_repository
        ),
    )
    # Zero-intersection mount: dissolve and fill down routes (Help v26 K023/K033).
    # Builders return None fail-closed if dependencies are missing.
    from .dissolve_routes import build_dissolve_routes
    from .fill_down_routes import build_fill_down_routes

    # Dissolve is the engine in activity_dissolve_api.py plus the three parts it needs to be one
    # transaction: the relationship API that writes the rejoined links, the operation API that
    # deletes the row, and the boundary both were built on. Passing them together is what makes the
    # family mountable at all - build_dissolve_routes returns None when one is missing, or when the
    # relationship repository and the boundary provably sit on two different connections, so the
    # worst case is an absent route rather than a rejoin whose delete half never ran.
    dissolve_routes = build_dissolve_routes(
        relationship_api=relationship_api,
        activity_operation_api=activity_operation_api,
        relationship_master_repository=relationship_master_repository,
        transaction_manager=activity_progress_transaction_manager,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    # Fill Down is the engine in activity_fill_down_api.py over the same three parts: the activity
    # master API it writes every row through (so the door Activity Details uses is also the door a
    # fill uses), the repository it reads the source column from, and the boundary that makes a
    # refusal on the fourth row undo the first three. build_fill_down_routes returns None when one is
    # missing, or when the repository and the boundary provably sit on two different connections.
    fill_down_routes = build_fill_down_routes(
        activity_api=activity_master_api,
        activity_repository=activity_master_repository,
        transaction_manager=activity_progress_transaction_manager,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    project_checker_routes = _build_project_checker_routes(
        activities=activity_master_repository,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    # The drift-settlement register's operator surface (row 68). Mounted beside the register families rather
    # than inside the lifecycle router: the table is deployment-scoped, so no project is opened to reach it.
    drift_settlement_routes = _build_drift_settlement_routes(
        activities=activity_master_repository,
        lifecycle_api=lifecycle_api,
        audit_recorder=central_audit_recorder,
        clock=clock,
    )
    # TOOLS-004: Tools ▸ Job Services. The tenant's service dictionary, gated by the Administer Job
    # Services access level, with the two dates Help's Job Details tab reports. The executor is composed
    # against the two route families already mounted in this deployment, so a scheduled run reaches the
    # project's own engine through the same handler the operator's click reaches.
    job_services_routes = _build_job_services_routes(
        activities=activity_master_repository,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,
        audit_recorder=central_audit_recorder,
        clock=clock,
        apply_actuals_routes=apply_actuals_routes,
        lifecycle_routes=routes,
        environment=environment,
    )
    # PUB-001: Tools ▸ Publish ▸ Project Web Site. The publisher renders stored project records
    # into a static HTML site kept with its publication and retrieved from its own route.
    project_website_routes = _build_project_website_routes(
        activities=activity_master_repository,
        wbs=wbs_master_repository,
        lifecycle_api=lifecycle_api,
        administration_api=administration_api,
        authorization_policy=authorization_policy,
        audit_recorder=central_audit_recorder,
        clock=clock,
        resource_repository=tracking_resource_repository,
        role_repository=tracking_role_repository,
        document_api=document_api,
        issue_api=p6_issue_api,
        report_api=report_api,
    )
    # Zero-intersection mount: the CUBI authorization server (§9). Dynamic
    # registration stays closed unless the deployment opens it explicitly.
    from .oauth_routes import build_oauth_routes

    # The Streamable-HTTP MCP transport (§11): one endpoint, the bearer in the
    # Authorization header, and no password path at all. It is mounted only with an
    # authorization server behind it, so a session cannot be opened anonymously.
    mcp_routes = None
    if mcp_gateway is not None and identity_service is not None and oauth_service is not None:
        from .mcp_http_routes import build_mcp_http_routes
        from construction_pm.mcp_authentication import MCPAuthenticator

        mcp_routes = build_mcp_http_routes(
            gateway=mcp_gateway,
            authenticator=MCPAuthenticator(identity_service, oauth_service=oauth_service),
            project_access=mcp_project_access,
            # No config is passed on purpose. This transport has no environment-supplied pin, so the
            # project a session is served from is its own selection or its own membership row, read
            # through the repository below - never a default invented to make a filter pass.
            project_reader=mcp_project_reader,
            # The selection outlives the request that wrote it, so the answer travels through the
            # deployment's store rather than through whichever instance happens to serve tools/list.
            project_selection=mcp_project_selection,
            # The issuer is the deployment's public origin, which is what lets the
            # transport answer RFC 9728 discovery and point its 401 challenge at that
            # document. Without it a connector would have to be told the endpoints.
            issuer=str(getattr(oauth_service, "issuer", "") or ""),
        )

    oauth_routes = build_oauth_routes(
        service=oauth_service,
        identity=identity_service,
        allow_dynamic_registration=str(
            (os.environ if environment is None else environment).get(
                "CUBI_OAUTH_DYNAMIC_REGISTRATION", ""
            )
        ).strip().lower()
        in {"1", "true", "yes", "on"},
    )

    app: object = ProjectLifecycleWsgiApp(
        routes,
        # Additive mount: each family answers only its own namespace, so every
        # other path still reaches the unchanged lifecycle router.
        extra_routes=tuple(
            family
            for family in (
                global_change_routes,
                global_change_definition_routes,
                tracking_layout_routes,
                remote_exchange_routes,
                leveling_log_routes,
                apply_actuals_routes,
                update_progress_routes,
                top_down_estimation_routes,
                status_update_routes,
                comparisons_routes,
                dissolve_routes,
                fill_down_routes,
                project_checker_routes,
                drift_settlement_routes,
                job_services_routes,
                project_website_routes,
                oauth_routes,
                mcp_routes,
            )
            if family is not None
        ),
    )
    if knowledge_database or knowledge_services is not None:
        # Mounted in front of the lifecycle application: the middleware answers
        # only /api/knowledge* and /api/projects/{id}/knowledge and delegates
        # everything else to the unchanged application behind it. A caller that
        # already composed the services (so the assistant tools read the same
        # KnowledgeAPI) passes them through; only a caller that owns a bare
        # database path lets the mount build its own.
        from construction_pm.knowledge.runtime import build_knowledge_runtime

        app = build_knowledge_runtime(
            app,
            policy=authorization_policy,
            lifecycle_api=lifecycle_api,
            database=knowledge_database,
            plan_port=knowledge_plan_port,
            clock=None if clock is None else clock.now,
            services=knowledge_services,
        ).app
    if metrics_export is None:
        export_settings = MetricsExportSettings.from_environment(
            os.environ if environment is None else environment
        )
        if export_settings.enabled:
            # A missing registry yields an ``unavailable`` service (503) rather
            # than an empty or fabricated exposition. Invalid configuration is
            # carried in the settings and never prevents application start.
            metrics_export = MetricsExportService(
                operational_metrics, settings=export_settings
            )
    if (
        operational_endpoints
        or request_logger is not None
        or metrics_export is not None
    ):
        if readiness_service is None and operational_endpoints:
            readiness_service = build_readiness_service(
                os.environ if environment is None else environment,
                probes=readiness_probes,
            )
        app = OperationalMiddleware(
            app,
            readiness=readiness_service,
            logger=request_logger,
            metrics=operational_metrics,
            metrics_export=metrics_export,
        )
    return app


__all__ = ["build_project_lifecycle_wsgi_app"]