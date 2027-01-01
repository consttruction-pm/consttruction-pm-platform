"""Production runtime composition for the Vercel deployment.

This module is the only place where the CUBI workspace is wired to a durable
PostgreSQL database and a real password session. It intentionally composes a
narrower command surface than the local preview runtime: session, project
lifecycle, the canonical workspace read, the field registry and the layout
endpoint. Adding a window to the production surface means adding its
repositories here explicitly, never falling back to preview adapters.

Every HTTP request checks out one pooled connection. Repositories share a
request-scoped proxy, so the object graph can be built once per warm instance
without leaking a connection across requests.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping
from urllib.parse import parse_qs, quote, urlsplit, urlunsplit

from ..activity_master_repository import (
    PostgresActivityMasterRepository,
    persisted_activity_count,
)
from ..activity_progress_history import PostgresActivityProgressHistoryRepository
from ..ai_action_activity_tools import (
    AIActionExecutionIdempotencyStore,
)
from ..ai_action_tool_registry import (
    ActivityDeleteDependencies,
    BaselineVarianceReadDependencies,
    DataDateReadDependencies,
    DataDateUpdateDependencies,
    EarnedValueReadDependencies,
    ResourceAssignmentDependencies,
    ResourceCapacityReadDependencies,
    ResourceLevelingReadDependencies,
    WBSReadDependencies,
    build_ai_action_tools,
)
from ..ai_action_schedule_tools import (
    ScheduleCalculateDependencies,
    ScheduleCompareDependencies,
    SchedulingJobApiHolder,
)
from ..ai_action_issue_tools import IssueApiHolder, IssueToolDependencies
from ..ai_action_data_date_tools import (
    DataDateReadDependencies,
    DataDateUpdateDependencies,
)
from ..ai_action_calendar_working_days_tools import (
    CalendarReadDependencies,
    CalendarWorkingDaysUpdateDependencies,
)
from ..ai_action_global_change_tools import (
    GlobalChangeExecuteDependencies,
    GlobalChangeReadDependencies,
)
from ..ai_action_management_report_tools import ManagementReportDependencies
from ..ai_action_boundary import AIActionApprovalPolicy, AIActionProposal
from ..ai_action_runtime import AIActionRuntime, PostgresAIActionRuntimeStore
from ..ai_workbench.http import AIWorkbenchHttpMiddleware
from ..ai_workbench.studios import Capabilities as WorkbenchCapabilities
from ..enterprise_task_application import EnterpriseTaskApplicationService
from ..enterprise_task_http import EnterpriseTaskHttpMiddleware
from ..enterprise_task_repository import PostgresEnterpriseTaskRepository
from ..field_operations import (
    FieldOperationService,
    PostgresFieldOperationRepository,
)
from ..field_operations_api import FieldOperationAPI
from ..change_claims import (
    ChangeClaimService,
    PostgresChangeClaimRepository,
)
from ..change_claim_api import ChangeClaimAPI
from ..authoritative_schedule_input_composer import (
    AuthoritativeScheduleInputComposer,
)
from ..backup_api import BackupAPI
from ..backup_application import BackupService
from ..backup_persistence import PostgresBackupStore
from ..backend_p0.authoritative_schedule_facts import (
    PublishedScheduleFactsProvider,
)
from ..backend_p0.authoritative_schedule_query import (
    AuthoritativeScheduleQueryProvider,
)
from ..calendar_exception_repository import PostgresCalendarExceptionRepository
from ..calendar_master_repository import PostgresCalendarAssignmentRepository
from ..calendar_master_repository import PostgresCalendarMasterRepository
from ..calendar_snapshot_repository import PostgresCalendarSnapshotRepository
from ..calendar_work_hours_repository import PostgresCalendarWorkHourRepository
from ..leveling_log_api import LevelingLogService
from ..leveling_log_postgres import PostgresLevelingLogStore
from ..global_change_api import GlobalChangeService
from ..global_change_postgres import PostgresGlobalChangeStore, PostgresActivityMasterProjectRevisionSource
from ..p6_persisted_resource_leveling_resolver import (
    build_persisted_resource_leveling_input_resolver,
)
from ..form_builder_api import FormBuilderAPI
from ..ai_action_form_tools import FormToolDependencies
from ..ai_action_bid_tools import build_bid_dependencies
from ..ai_action_compliance_tools import build_compliance_dependencies
from ..backend_p0.persistence import PostgresBackendP0Repository
from ..ai_action_risk_tools import build_risk_dependencies
from ..ai_action_decision_tools import build_decision_dependencies
from ..ai_action_coaching_tools import build_coaching_dependencies
from ..ai_action_team_tools import build_team_dependencies
from ..ai_action_document_tools import DocumentToolDependencies
from ..ai_action_audit_tools import AuditToolDependencies
from ..ai_action_knowledge_tools import KnowledgeToolDependencies
from ..ai_action_progress_tools import ProgressToolDependencies
from ..ai_action_cost_tools import CostReadDependencies
from ..ai_action_expense_tools import build_expense_dependencies
from ..coaching_persistence import PostgresCoachingSessionStore
from ..ai_action_report_intelligence_tools import ReportToolDependencies
from ..ai_gateway import CapabilityRegistry, UniversalCapabilityGateway
from ..ai_gateway_persistence import PostgresAIGatewayStore
from ..ai_usage_ledger import PostgresUsageLedger
from ..gateway_engineering_authorization import EngineeringGatewayAuthorizer
from ..qoder_capability_registration import (
    register_qoder_agent_capabilities,
    register_tools_as_capabilities,
)
from ..qoder_hosted_approval import HostedWriteApprovalGate
from ..qoder_agent_bridge import QODER_AGENT_TOOL_NAMES, build_qoder_agent_tools
from ..qoder_cloud_agents import client_from_environment
from ..free_user_forms import SqlFreeUserFormStore
from ..project_collaboration import (
    IdentityAccountDirectory,
    ProjectAccessService,
    SqlProjectAccessStore,
)
from ..form_builder_repository import PostgresFormBuilderRepository
from ..administration_api import AdministrationAPI
from ..p6_id_lengths import policy_from_administration_store
from ..p6_general_settings import (
    policy_from_administration_store as general_settings_policy_from_store,
)
from ..p6_data_limits import (
    policy_from_administration_store as data_limits_policy_from_store,
)
from ..p6_time_periods import (
    policy_from_administration_store as time_periods_policy_from_store,
)
from ..p6_earned_value_defaults import (
    policy_from_administration_store as earned_value_policy_from_store,
)
from ..administration_application import AdministrationApplicationService
from ..administration_persistence import PostgresAdministrationStore
from ..security_profiles import Actor, SecurityProfileService, SecurityProfileStore
from ..user_directory import UserDirectoryService, UserDirectoryStore
from ..cost_api import CostAPI
from ..cost_application import CostApplicationService
from ..exchange_api import ExchangeAPI
from ..exchange_application import ExchangeService
from ..exchange_persistence import PostgresExchangeStore
from ..central_audit import CentralAuditAPI, CentralAuditRecorder, PostgresCentralAuditStore
from ..cost_expense_store import P6ExpenseCostStore, sql_link_predicate
from ..cost_postgres import PostgresCostAccountStore
from ..p6_cash_flow_api import P6CashFlowAPI
from ..p6_cash_flow_read_model import P6CashFlowService
from ..global_administration import (
    GlobalAdministrationService,
    PostgresGlobalAdministrationStore,
)
from ..global_administration_http import GlobalAdministrationHttpMiddleware
from ..knowledge.postgres_store import PostgresKnowledgeStore
from ..knowledge.runtime import (
    build_knowledge_runtime,
    compose_knowledge_services,
)
from ..p6_activity_master_api import P6ActivityMasterAPI
from ..p6_wbs_master_api import P6WBSMasterAPI
from ..p6_activity_operations import ActivityOperationStore, P6ActivityOperationAPI
from ..p6_relationship_api import P6RelationshipAPI
from ..p6_constraint_api import P6ConstraintAPI
from ..p6_relationship_lag_api import P6RelationshipLagAPI
from ..p6_baseline_activity_api import P6BaselineActivityAPI
from ..p6_baseline_activity_repository import PostgresP6BaselineActivityRepository
from ..p6_baseline_api import P6BaselineAPI
from ..p6_baseline_assignment import (
    P6BaselineAssignmentService,
    PostgresP6BaselineRoleAssignmentRepository,
)
from ..p6_baseline_assignment_api import P6BaselineAssignmentAPI
from ..p6_baseline_capture import (
    CapturedStateBaselineCurrentSource,
    P6BaselineCaptureService,
    PublishedScheduleCaptureSource,
)
from ..p6_baseline_capture_api import P6BaselineCaptureAPI
from ..p6_baseline_delete import P6BaselineDeleteAPI
from ..p6_baseline_conversion import P6BaselineConversionService
from ..p6_baseline_conversion_api import P6BaselineConversionAPI
from ..p6_baseline_repository import (
    P6BaselineApplicationService,
    PostgresP6BaselineRepository,
)
from ..p6_baseline_update import P6BaselineUpdateService
from ..p6_baseline_update_api import P6BaselineUpdateAPI
from ..p6_calendar_api import P6CalendarAPI
from ..p6_calendar_assignment_api import P6CalendarAssignmentAPI
from ..p6_calendar_day_facts_api import P6CalendarDayFactsAPI
from ..p6_calendar_read_api import P6CalendarReadAPI
from ..p6_issue_api import P6IssueAPI
from ..p6_issue_repository import PostgresP6IssueRepository
from ..risk_api import RiskAPI
from ..risk_application import RiskApplicationService
from ..risk_persistence import PostgresRiskStore
from ..enterprise_workbench_http import PostgresEnterpriseWorkbenchStore
from ..threshold_api import ThresholdAPI
from ..threshold_application import ThresholdApplicationService
from ..threshold_metrics import ProjectMetricReader
from ..threshold_persistence import PostgresThresholdStore
from ..tracking_layout_persistence import PostgresTrackingLayoutStore
from ..application.authorization import (
    AuthorizationContext,
    AuthorizationError,
    Permission,
    RoleBasedAuthorizationPolicy,
    default_role_permissions,
    is_platform_owner,
)
from ..application.project_lifecycle import ProjectLifecycleService
from ..application.project_lifecycle_api import ProjectLifecycleAPI
from ..backend_p0.models import BackendScope
from ..backend_p0.workspace_read import WorkspaceControlRoomReadService
from ..backend_p0.workspace_read_provider import PersistedWorkspaceReadProvider
from ..http.production_composition import (
    build_project_lifecycle_wsgi_app,
    compose_comparisons_service,
    compose_scenario_services,
    compose_tracking_read_api,
    compose_update_progress_service,
)
from ..oauth_authorization import OAuthAuthorizationService
from ..oauth_store import PostgresOAuthStore
from ..mcp_project_selection import PostgresMCPProjectSelectionStore
from ..identity_session import (
    IdentityService,
    IdentitySessionRepository,
    PostgresIdentityStore,
    load_identity_settings,
)
from ..constraint_master_repository import PostgresConstraintMasterRepository
from ..p6_resource_assignment_repository import (
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    PostgresP6ResourceAssignmentPeriodRepository,
    PostgresP6ResourceAssignmentRepository,
)
from ..p6_resource_capacity_read_api import P6ResourceCapacityReadAPI
from ..p6_resource_capacity_repository import (
    P6ResourceCapacityApplicationService,
    PostgresP6ResourceCapacityRepository,
)
from ..p6_resource_capacity_write_api import P6ResourceCapacityWriteAPI
from ..p6_resource_master_api import P6ResourceAPI
from ..p6_code_api import P6CodeAPI, P6CodeAssignmentAPI
from ..p6_code_repository import PostgresP6CodeRepository, P6CodeApplicationService
from ..p6_code_assignment_repository import PostgresP6CodeAssignmentRepository, P6CodeAssignmentApplicationService
from ..p6_role_api import P6RoleAPI
from ..p6_role_details_api import P6RoleDetailsAPI
from ..p6_role_dictionary_repository import PostgresP6RoleDictionaryRepository
from ..p6_role_repository import PostgresP6RoleRepository
from ..p6_calendar_usage_api import P6CalendarUsageAPI
from ..p6_activity_step_api import P6ActivityStepReadAPI
from ..p6_activity_step_repository import (
    PostgresP6ActivityStepRepository,
    P6ActivityStepApplicationService,
)
from ..p6_interchange_adapter import interchange_codecs
from ..p6_interchange_api import P6InterchangeAPI
from ..p6_mapping_registry import (
    P6MappingRegistryApplicationService,
    PostgresP6MappingRegistryRepository,
)
from ..resource_security import resource_security_from_connection
from ..p6_resource_master_repository import PostgresP6ResourceRepository
from ..p6_resource_rate_read_api import P6ResourceRateReadAPI
from ..p6_resource_rate_repository import (
    P6ResourceRateApplicationService,
    PostgresP6ResourceRateRepository,
)
from ..p6_resource_leveling_cost_service import cost_inputs_resolver_from
from ..p6_resource_rate_write_api import P6ResourceRateWriteAPI
from ..p6_resource_read_api import P6ResourceReadAPI
from ..p6_resource_spread_api import P6ResourceSpreadAPI
from ..p6_resource_spread_repository import (
    P6ResourceSpreadApplicationService,
    PostgresP6ResourceSpreadRepository,
)
from ..p6_resource_write_api import P6ResourceWriteAPI
from ..p6_schedule_snapshot_publication_api import (
    P6ScheduleSnapshotPublicationAPI,
)
from ..schedule_snapshot_publisher import AuthoritativeScheduleSnapshotPublisher
from ..p6_cost_account_api import P6CostAccountAPI
from .calendar_registry import CalendarRegistryError, build_postgres_calendar_registry
from ..p6_obs_api import P6OBSNodeAPI
from ..p6_obs_repository import P6OBSApplicationService, PostgresP6OBSRepository
from ..budget_api import BudgetAPI
from ..budget_application import BudgetApplicationService
from ..budget_persistence import PostgresBudgetStore
from ..p6_cost_account_repository import (
    P6CostAccountApplicationService,
    PostgresP6CostAccountRepository,
)
from ..p6_expense_api import P6ExpenseAPI
from ..p6_expense_repository import (
    P6ExpenseApplicationService,
    PostgresP6ExpenseRepository,
)
from ..p6_activity_period_actual_api import P6ActivityPeriodActualAPI
from ..p6_activity_period_actual_repository import (
    P6ActivityPeriodActualApplicationService,
    PostgresP6ActivityPeriodActualRepository,
)
from ..p6_financial_period_api import P6FinancialPeriodAPI
from ..p6_financial_period_calendar_api import P6FinancialPeriodCalendarAPI
from ..p6_financial_period_calendar_repository import (
    P6FinancialPeriodCalendarApplicationService,
    PostgresP6FinancialPeriodCalendarRepository,
)
from ..p6_financial_period_repository import (
    P6FinancialPeriodApplicationService,
    PostgresP6FinancialPeriodRepository,
)
from ..p6_earned_value_read_model import (
    P6EarnedValueReadModelError,
    P6EarnedValueReadModelService,
)
from ..p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from ..p6_earned_value_period_series import (
    P6EarnedValuePeriodSeriesService,
)
from ..p6_earned_value_period_series_api import (
    P6EarnedValuePeriodSeriesAPI,
)
from ..report_api import ReportAPI
from ..project_closeout import (
    PostgresProjectCloseoutStore,
    ProjectCloseoutAPI,
    ProjectCloseoutService,
)
from ..report_application import (
    AuthoritativeReportDataset,
    ReportApplicationService,
)
from ..report_persistence import PostgresReportStore
from ..report_schedules import (
    PostgresReportScheduleStore,
    ReportScheduleService,
)
from ..report_organizations import (
    PostgresReportOrganizationStore,
    ReportOrganizationService,
)
from ..p6_field_registry_api import P6FieldRegistryAPI
from ..p6_workspace_presentation import ensure_project_presentation
from ..p6_field_registry_repository import (
    P6FieldRegistryApplicationService,
    PostgresP6FieldRegistryRepository,
)
from ..p6_formula_authority_api import P6FormulaAuthorityAPI
from ..p6_formula_column import P6FormulaColumnAPI, P6FormulaColumnService
from ..p6_formula_definition_repository import (
    P6FormulaDefinitionApplicationService,
    PostgresP6FormulaDefinitionRepository,
)
from ..document_api import DocumentAPI
from ..external_application_api import ExternalApplicationAPI, ExternalApplicationService
from ..external_application_persistence import PostgresExternalApplicationStore
from ..document_application import DocumentApplicationService
from ..document_content_repository import PostgresDocumentContentRepository
from ..document_object_storage import (
    DocumentStorageConfigurationError,
    build_document_storage_from_environment,
)
from ..document_persistence import (
    PostgresDocumentStore,
    RolePermissionDocumentLifecycleAuthorizer,
)
from ..p6_layout_definition_api import P6LayoutDefinitionAPI
from ..p6_layout_definition_repository import PostgresP6LayoutRepository
from ..p6_user_defined_field_values_repository import (
    P6UserDefinedFieldValueApplicationService,
    PostgresP6UserDefinedFieldValueRepository,
    P6UserDefinedFieldValueApplicationService,
)
from ..p6_udf_value_api import P6UserDefinedFieldValueAPI
from ..p6_user_defined_fields_repository import (
    P6UserDefinedFieldApplicationService,
    PostgresP6UserDefinedFieldRepository,
)
from ..postgres_project_lifecycle import PostgresProjectRepository
from ..postgres_scheduling_job_lifecycle import PostgresSchedulingJobRepository
from ..project_schedule_settings_repository import (
    PostgresProjectScheduleSettingsRepository,
)
from ..relationship_master_repository import PostgresRelationshipMasterRepository
from ..schedule_calculation_context_repository import (
    PostgresCalculationContextRepository,
)
from ..schedule_input_snapshot_repository import (
    PostgresScheduleInputSnapshotRepository,
)
from ..wbs_master_repository import PostgresWBSMasterRepository
from .production_web import ProductionWebApp, StaticSite
from .schema import initialize_production_schema



# Publication identity. Both values are recorded in the immutable
# calculation context so a published result can always be traced to the
# rules and engine that produced it.
SCHEDULE_RULES_VERSION = "cubi-production-rules.v1"
SCHEDULE_ENGINE_VERSION = "cubi-production-engine.v1"


class ProductionConfigurationError(RuntimeError):
    """Startup configuration is incomplete; the message is safe to log."""


_SCHEMA_IDENTIFIER = re.compile(r"[a-z_][a-z0-9_]{0,62}")


@dataclass(frozen=True)
class ProductionSettings:
    database_url: str
    session_secret: str
    public_origin: str
    secure_cookies: bool
    static_root: Path
    max_pool_size: int = 2
    connect_timeout: int = 10
    # Optional PostgreSQL schema for the whole runtime. Empty means the
    # connection default (normally ``public``). This exists so a deployment or
    # test can isolate one tenant-independent schema without a second database.
    schema: str = ""
    # Machine worker token. Without it the worker control endpoints answer 404
    # so a misconfigured deployment never exposes anonymous execution; the
    # submit/status/result routes remain usable.
    scheduling_worker_token: str | None = None

    @classmethod
    def from_environment(
        cls, environment: Mapping[str, str] | None = None
    ) -> "ProductionSettings":
        env = os.environ if environment is None else environment
        # The Supabase Vercel integration publishes the shared session-pooler
        # DSN as POSTGRES_URL_NON_POOLING. Prefer the app-specific override,
        # then use that IPv4-reachable session pooler when the branch has not
        # been given a separate CONSTRUCTION_PM_DATABASE_URL. Do not fall back
        # to POSTGRES_URL here: that integration value may use transaction
        # pooling, which is incompatible with this runtime's prepared statements.
        database_url = (
            env.get("CONSTRUCTION_PM_DATABASE_URL", "").strip()
            or env.get("POSTGRES_URL_NON_POOLING", "").strip()
        )
        if not database_url.startswith(("postgresql://", "postgres://")):
            raise ProductionConfigurationError("CONSTRUCTION_PM_DATABASE_URL_INVALID")

        # Serverless Preview can opt into Supabase Shared Pooler transaction
        # mode without ever copying or exposing the stored database password.
        # The host must come from the Supabase Connect dialog; never synthesize
        # its cluster index from the project region.
        pooler_host = env.get("CUBI_DATABASE_POOLER_HOST", "").strip().lower()
        if pooler_host:
            if not re.fullmatch(r"aws-\d+-[a-z0-9-]+\.pooler\.supabase\.com", pooler_host):
                raise ProductionConfigurationError("CUBI_DATABASE_POOLER_HOST_INVALID")
            direct = urlsplit(database_url)
            project = re.fullmatch(r"db\.([a-z0-9]+)\.supabase\.co", direct.hostname or "")
            if project is None or direct.password is None:
                raise ProductionConfigurationError("CUBI_DATABASE_POOLER_SOURCE_INVALID")
            pooler_user = quote(f"postgres.{project.group(1)}", safe=".")
            userinfo = f"{pooler_user}:{direct.password}"
            database_url = urlunsplit((
                direct.scheme,
                f"{userinfo}@{pooler_host}:6543",
                direct.path,
                direct.query,
                direct.fragment,
            ))

        schema = env.get("CONSTRUCTION_PM_DB_SCHEMA", "").strip()
        if schema and not _SCHEMA_IDENTIFIER.fullmatch(schema):
            raise ProductionConfigurationError("CONSTRUCTION_PM_DB_SCHEMA_INVALID")
        identity = load_identity_settings(env)
        secret = identity["csrf_secret"]
        if len(secret) < 32:
            raise ProductionConfigurationError("CONSTRUCTION_PM_SESSION_SECRET_MISSING")
        public_origin = identity["public_origin"]
        if not public_origin.startswith("https://"):
            raise ProductionConfigurationError("CONSTRUCTION_PM_PUBLIC_ORIGIN_INVALID")
        raw_root = env.get("CUBI_WEB_ROOT", "").strip()
        static_root = Path(raw_root) if raw_root else discover_static_root()
        return cls(
            database_url=database_url,
            session_secret=secret,
            public_origin=public_origin,
            secure_cookies=identity["secure_cookies"],
            static_root=static_root,
            max_pool_size=max(1, min(8, int(env.get("CONSTRUCTION_PM_DB_POOL_SIZE", "2") or 2))),
            connect_timeout=max(2, min(30, int(env.get("CONSTRUCTION_PM_DB_CONNECT_TIMEOUT", "10") or 10))),
            schema=schema,
            scheduling_worker_token=(
                env.get("CONSTRUCTION_PM_SCHEDULING_WORKER_TOKEN", "").strip() or None
            ),
        )


def _is_health_probe(environ: Mapping[str, Any]) -> bool:
    path = str(environ.get("PATH_INFO", "") or "")
    rewritten = parse_qs(str(environ.get("QUERY_STRING", "") or "")).get("__path")
    if rewritten:
        path = "/api/" + rewritten[0].lstrip("/")
    return path in {"/api/health/live", "/api/health/ready"}


def discover_static_root(start: Path | None = None) -> Path:
    """Find the built Web root without assuming the deployment layout."""
    candidates: list[Path] = []
    raw = os.environ.get("CUBI_WEB_ROOT", "").strip()
    if raw:
        candidates.append(Path(raw))
    here = (start or Path(__file__)).resolve()
    for parent in (here, *here.parents):
        candidates.extend((parent / "apps" / "web", parent / "public"))
    for candidate in candidates:
        if (candidate / "app.html").is_file() and (candidate / "index.html").is_file():
            return candidate
    raise ProductionConfigurationError("CUBI_WEB_ROOT_NOT_FOUND")


class RequestConnection:
    """Repository-facing proxy bound to the connection of the current request."""

    _current: ContextVar[Any] = ContextVar("cubi_request_connection")

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        connection = self._current.get(None)
        if connection is None:
            raise RuntimeError("REQUEST_CONNECTION_MISSING")
        return connection.execute(sql, params)

    def __getattr__(self, name: str) -> Any:
        connection = self._current.get(None)
        if connection is None:
            raise RuntimeError("REQUEST_CONNECTION_MISSING")
        return getattr(connection, name)


class PostgresProjectCheckoutLease:
    """Read the exclusive project checkout holder on the request transaction.

    The same pooled connection serves the write that follows, so the ownership
    check and the mutation it guards see one consistent database state.
    """

    def __init__(self, connection: RequestConnection) -> None:
        self._connection = connection

    def checked_out_by(self, scope: BackendScope) -> str | None:
        row = self._connection.execute(
            "SELECT checkout_state, checked_out_by FROM project_lifecycle_projects "
            "WHERE tenant_id=%s AND project_id=%s",
            (scope.tenant_id, scope.project_id),
        ).fetchone()
        if row is None:
            return None
        state, holder = row[0], row[1]
        if str(state) != "checked_out" or not holder:
            return None
        return str(holder)


# Marks which connection budget a pooled object was charged to: "pooled" counts
# against ``max_size``, "overflow" is a burst connection released with its
# request. Attribute-based so a fake connection works in tests.
_POOL_SLOT_ATTRIBUTE = "_cubi_pool_slot"


class PostgresConnectionPool:
    """Small, bounded pool. Vercel reuses a warm instance across requests.

    A warm serverless instance is frozen between requests. Its PostgreSQL
    socket can be closed by the peer while frozen (Supabase/Supavisor idle
    reaping, a network drop, a database restart), yet psycopg only reports a
    closed connection after the next I/O. Handing such a socket to a request
    makes its very first statement raise ``OperationalError`` and the request
    boundary answers the generic ``503 SERVICE_UNAVAILABLE`` — the failure the
    Administration window saw on ``GET .../administration/preferences``. The
    pool therefore proves an idle connection is still usable before reuse and
    replaces it otherwise; the next request after an idle gap then recovers
    instead of taking a 503.
    """

    # One round trip on a reused connection is far cheaper than a 503, and a
    # fresh connection pays it only once.
    _VALIDATION_SQL = "SELECT 1"
    # A Vercel instance receives the browser's parallel report fan-out as
    # simultaneous requests. Without a budget, every request past ``max_size``
    # opened its own server connection, so one warm instance could hold dozens
    # and the fleet could push PostgreSQL past ``max_connections``. New
    # connections are then refused (SQLSTATE 53300/08004) while already-open
    # ones keep working — the signature of the 08:32-08:37Z production window,
    # where 15 requests failed inside nine seconds on an instance that had
    # served 210 successfully. The pool therefore waits briefly for a peer
    # request to release a connection before it opens a counted overflow one.
    _OVERFLOW_BUDGET_FACTOR = 1
    # Long enough for a report query to finish, short enough that the damping
    # never approaches the platform's request budget.
    _SLOT_WAIT_SECONDS = 0.4
    _SLOT_POLL_SECONDS = 0.01

    def __init__(
        self, dsn: str, *, max_size: int, connect_timeout: int, schema: str = ""
    ) -> None:
        self._dsn = dsn
        self._max_size = max_size
        self._connect_timeout = connect_timeout
        self._schema = schema
        self._lock = threading.Lock()
        self._idle: list[Any] = []
        self._created = 0
        # Every connection this process still holds, pooled or overflow.
        # ``_created`` only counts the pooled budget; the overflow branch used
        # to be untracked, so the pool could not state how many server
        # connections it was responsible for.
        self._live = 0
        self._overflow_budget = max(1, max_size) * self._OVERFLOW_BUDGET_FACTOR

    def stats(self) -> dict[str, int]:
        """Connection counters for the failure log; never a credential."""

        with self._lock:
            return {
                "max": self._max_size,
                "pooled": self._created,
                "live": self._live,
                "idle": len(self._idle),
            }

    def _connect(self) -> Any:
        import psycopg

        options = "-c statement_timeout=30000 -c idle_in_transaction_session_timeout=60000"
        if self._schema:
            # The identifier is validated at configuration time, so it is safe
            # to place in the startup packet rather than round-tripping a SET.
            options = f"-c search_path={self._schema} " + options
        return psycopg.connect(
            self._dsn,
            autocommit=False,
            connect_timeout=self._connect_timeout,
            options=options,
            # Supabase Shared Pooler transaction mode does not support
            # server-side prepared statements.
            prepare_threshold=None,
        )

    def _open(self, slot: str) -> Any:
        """Create a connection and tag which budget it was charged to."""

        connection = self._connect()
        try:
            setattr(connection, _POOL_SLOT_ATTRIBUTE, slot)
        except Exception:  # pragma: no cover - exotic connection objects
            pass
        return connection

    @staticmethod
    def _slot(connection: Any) -> str:
        # Untagged connections are the pool's own budget: an idle connection can
        # only have come from a pooled slot.
        return str(getattr(connection, _POOL_SLOT_ATTRIBUTE, "pooled"))

    def _forget(self, connection: Any) -> None:
        with self._lock:
            self._live = max(0, self._live - 1)
            if self._slot(connection) == "pooled":
                self._created = max(0, self._created - 1)

    @classmethod
    def _is_usable(cls, connection: Any) -> bool:
        """Prove the peer still answers; never raise from this check."""

        try:
            if getattr(connection, "closed", False) or getattr(
                connection, "broken", False
            ):
                return False
            connection.execute(cls._VALIDATION_SQL).fetchone()
            connection.rollback()
            return True
        except Exception:  # noqa: BLE001 - a dead socket is a normal outcome
            return False

    @staticmethod
    def _close_quietly(connection: Any) -> None:
        try:
            connection.close()
        except Exception:  # pragma: no cover - best effort
            pass

    def acquire(self) -> Any:
        # The liveness probe is network I/O, so it runs outside the pool lock:
        # a hung peer must not serialize unrelated requests.
        deadline = time.monotonic() + self._SLOT_WAIT_SECONDS
        while True:
            spawn = False
            overflow = False
            with self._lock:
                connection = self._idle.pop() if self._idle else None
                if connection is None and self._created < self._max_size:
                    self._created += 1
                    self._live += 1
                    spawn = True
                elif connection is None and self._live - self._created < self._overflow_budget:
                    self._live += 1
                    overflow = True
            if connection is not None:
                if self._is_usable(connection):
                    return connection
                # The peer closed this socket while it sat idle: drop it and
                # free its slot so the request gets a live connection.
                self._close_quietly(connection)
                self._forget(connection)
                continue
            if spawn or overflow:
                try:
                    return self._open("pooled" if spawn else "overflow")
                except Exception:
                    with self._lock:
                        self._live = max(0, self._live - 1)
                        if spawn:
                            self._created = max(0, self._created - 1)
                    raise
            # The pool and its overflow budget are checked out. Opening another
            # server connection here would add to the very pressure that caused
            # the outage, so wait briefly for a peer request to release one.
            if time.monotonic() >= deadline:
                # Past the wait, a cold connection still beats a 503: never
                # fail a request purely because the budget is busy.
                with self._lock:
                    self._live += 1
                try:
                    return self._open("overflow")
                except Exception:
                    with self._lock:
                        self._live = max(0, self._live - 1)
                    raise
            time.sleep(self._SLOT_POLL_SECONDS)

    def release(self, connection: Any, *, healthy: bool) -> None:
        try:
            if not healthy or getattr(connection, "closed", False):
                connection.close()
                self._forget(connection)
                return
            if getattr(connection, "info", None) is not None and connection.info.transaction_status.name != "IDLE":
                connection.rollback()
            with self._lock:
                if (
                    self._slot(connection) == "pooled"
                    and len(self._idle) < self._max_size
                ):
                    self._idle.append(connection)
                    return
            # An overflow connection ends with the request that borrowed it:
            # parking it would keep a server connection slot open that the
            # pooled budget already counts.
            connection.close()
            self._forget(connection)
        except Exception:  # pragma: no cover - release must never raise
            try:
                connection.close()
            except Exception:
                pass

    def close_all(self) -> None:
        with self._lock:
            idle, self._idle = self._idle, []
            self._created = max(0, self._created - len(idle))
            self._live = max(0, self._live - len(idle))
        for connection in idle:
            try:
                connection.close()
            except Exception:
                pass


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes"}


class PostgresAIPermissionAdapter:
    """Default-deny AI action grant over durable roles and project membership.

    The preview adapter links a proposal to a live in-memory demo session. The
    production boundary has no such session registry: the HTTP layer has already
    authenticated the acting session and passes its user id. This adapter reads
    the authoritative identity row and project membership instead, and rejects
    a user who is inactive, locked, expired, in another tenant, not a member of
    the project, or holding a stale project revision.

    The standing question ("may this subject act in this project") is answered
    by the product's one authorization decision -- ``RoleBasedAuthorizationPolicy``
    over the same membership grant ``ProjectAccessService.grant_for`` returns to
    every REST surface -- rather than by a second model of role tokens. Line 4
    measured the difference: a self-registered Pro User owning its project
    (``project_level: write``, ``is_project_owner: true``) created an activity
    over REST and was then refused ``activity.create`` with
    ``AI_TOOL_NOT_PERMITTED``, because the tokens on its session
    (``pro_user``/``viewer``) name no legacy role. The policy reads the grant the
    owner recorded, so one session answers the same way through the assistant as
    through REST: an owner and a write-level member may ask (``ASSISTANT_ACTION``
    is a write-level permission), a read-level member may not, an unclassified
    project keeps the role-token authority it already had, and the platform
    owner holds every project-scoped permission of its tenant. The tool
    allow-list below is unchanged: only the approval-gated ``activity.create``
    create is proposed through this adapter.
    """

    def __init__(
        self,
        identity_store: Any,
        projects: Any,
        *,
        policy: Any = None,
        access: Any = None,
    ) -> None:
        self._identity = identity_store
        self._projects = projects
        self._policy = policy
        self._access = access

    def _may_act(self, user: Any, proposal: AIActionProposal) -> bool:
        """The product's project-standing decision for this subject.

        A missing policy or grant resolver keeps the old refusal rather than
        inventing authority this deployment cannot verify.
        """

        if self._policy is None:
            return False
        grant = None
        if self._access is not None:
            grant = self._access.grant_for(
                proposal.tenant_id, proposal.project_id, user.user_id
            )
        context = AuthorizationContext(
            tenant_id=proposal.tenant_id,
            project_id=proposal.project_id,
            user_id=user.user_id,
            roles=frozenset(user.roles),
            account_type=str(getattr(user, "account_type", "") or ""),
        ).with_grant(grant)
        try:
            return bool(self._policy.is_allowed(context, Permission.ASSISTANT_ACTION))
        except AuthorizationError:
            return False

    def allowed(
        self, proposal: AIActionProposal, *, subject_id: str | None = None
    ) -> bool:
        if not isinstance(subject_id, str) or not subject_id.strip():
            return False
        user = self._identity.find_user_by_id(subject_id)
        if user is None or not user.active or user.locked_at is not None:
            return False
        if user.tenant_id != proposal.tenant_id:
            return False
        if user.expires_at is not None and user.expires_at <= datetime.now(timezone.utc):
            return False
        project = self._projects.get_for_user(
            proposal.tenant_id, proposal.project_id, subject_id
        )
        if project is None:
            # The platform owner reaches every project of its tenant without a
            # membership row, exactly as ``_project_for_session`` answers.
            lookup = getattr(self._projects, "get_for_platform_owner", None)
            if callable(lookup) and is_platform_owner(frozenset(user.roles)):
                project = lookup(proposal.tenant_id, proposal.project_id)
        if project is None or str(project.revision) != proposal.project_revision_id:
            return False
        if proposal.action != "create" or not proposal.requires_human_approval:
            return False
        if proposal.tool_name != "activity.create" or proposal.resource_domain != "activities":
            return False
        return self._may_act(user, proposal)


# SQLSTATE families that mean "the connection failed", not "the request
# failed": 08xxx connection exception, 53300 too_many_connections,
# 57P01/57P02/57P03 server shutdown, crash or "cannot connect now", and
# 58000/58030 operator-triggered system failure with an unknown outcome. Only
# these are retried, so a constraint or authorization error never runs twice.
_TRANSIENT_SQLSTATE_PREFIX = "08"
_TRANSIENT_SQLSTATES = frozenset({"53300", "57P01", "57P02", "57P03", "58000", "58030"})
_TRANSIENT_ERROR_NAMES = frozenset({"OperationalError", "InterfaceError"})
_IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_PSYCOPG_TRANSIENT_TYPES: tuple[type, ...] | None = None


def _psycopg_transient_types() -> tuple[type, ...]:
    """``psycopg.OperationalError``/``InterfaceError`` without importing psycopg early.

    psycopg raises these for a connect timeout or a peer close with no SQLSTATE
    at all, so the class is the only discriminator in that case.
    """

    global _PSYCOPG_TRANSIENT_TYPES
    if _PSYCOPG_TRANSIENT_TYPES is None:
        types: list[type] = []
        try:
            import psycopg

            for name in ("OperationalError", "InterfaceError"):
                candidate = getattr(psycopg, name, None)
                if isinstance(candidate, type):
                    types.append(candidate)
        except Exception:  # pragma: no cover - psycopg is a deployment dependency
            types = []
        _PSYCOPG_TRANSIENT_TYPES = tuple(types)
    return _PSYCOPG_TRANSIENT_TYPES


def _error_chain(error: BaseException, *, depth: int = 4) -> list[BaseException]:
    """``error`` plus its causes, bounded and cycle-safe."""

    chain: list[BaseException] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and len(chain) < depth and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        current = current.__cause__ or current.__context__
    return chain


def _sqlstate(error: BaseException) -> str:
    for attribute in ("sqlstate", "pgcode"):
        value = getattr(error, attribute, "")
        if value:
            return str(value)
    return ""


# A connection-time failure never carries a SQLSTATE object: libpq raises it from
# ``PQerrorMessage`` with no PGresult behind it, which is precisely why the
# 08:32Z production window could be counted but not attributed. These fixed
# PostgreSQL/libpq phrases map such a message back onto its documented SQLSTATE
# plus a short reason token. Only the constant is logged — never the message,
# which embeds the database host, port and user.
_CONNECT_MESSAGE_TOKENS: tuple[tuple[str, str], ...] = (
    # Verbatim PostgreSQL 16 wording, reproduced against a local cluster with
    # ``CREATE ROLE … CONNECTION LIMIT 2``: FATAL: too many connections for role.
    ("too many connections for role", "53300:role-connection-limit"),
    ("too many connections for database", "53300:database-connection-limit"),
    ("sorry, too many clients already", "53300:server-connection-limit"),
    ("remaining connection slots are reserved", "53300:connection-slots-reserved"),
    ("the database system is starting up", "57P03:server-starting"),
    ("the database system is in recovery mode", "57P03:server-recovering"),
    ("the database system is shutting down", "57P01:server-shutting-down"),
    (
        "terminating connection due to administrator command",
        "57P01:backend-terminated",
    ),
    (
        "terminating connection due to idle-in-transaction timeout",
        "57P01:idle-in-transaction-timeout",
    ),
    ("server closed the connection unexpectedly", "08006:peer-closed"),
    ("could not receive data from server", "08006:read-interrupted"),
    ("could not send data to server", "08006:write-interrupted"),
    ("password authentication failed", "28P01:authentication-failed"),
    ("connection refused", "08001:connect-refused"),
    ("connection timed out", "08001:connect-timeout"),
    ("timeout expired", "08001:connect-timeout"),
    ("no route to host", "08001:no-route-to-host"),
    ("network is unreachable", "08001:network-unreachable"),
    ("could not translate host name", "08001:host-name-unresolved"),
    ("could not create socket", "08001:socket-creation-failed"),
)


def _refusal_token(error: BaseException) -> str:
    """Recover ``SQLSTATE:reason`` from a connection message, leaking nothing."""

    try:
        text = str(error).lower()[:400]
    except Exception:  # pragma: no cover - a broken __str__ must not mask the error
        return ""
    if not text:
        return ""
    if "does not exist" in text:
        if "database" in text:
            return "3D000:database-unknown"
        if "role" in text or "user" in text:
            return "28000:role-unknown"
    for needle, token in _CONNECT_MESSAGE_TOKENS:
        if needle in text:
            return token
    return ""


def _is_transient_connection_error(error: BaseException) -> bool:
    for item in _error_chain(error):
        code = (_sqlstate(item) or _refusal_token(item)).split(":", 1)[0]
        if code:
            # The first exception that states a SQLSTATE decides: a 23505 on top
            # of an older socket error is a data failure and must not replay,
            # while 08xxx/53300/57P0x is the connection itself. A recovered
            # authentication or unknown-database code is configuration, so it is
            # never replayed either.
            return code.startswith(_TRANSIENT_SQLSTATE_PREFIX) or code in _TRANSIENT_SQLSTATES
        if (
            type(item).__name__ in _TRANSIENT_ERROR_NAMES
            or isinstance(item, _psycopg_transient_types())
        ):
            # psycopg reports a connect timeout or a peer close without a
            # SQLSTATE; the class is the safe discriminator then.
            return True
        # An unclassified wrapper carries no information; its cause might.
    return False


def _error_signature(error: BaseException) -> str:
    """Class names and SQLSTATEs only — never the message.

    A psycopg connection failure embeds the database host, port and user in its
    message, so the message cannot reach a log line. The SQLSTATE alone already
    attributes the outage: ``53300`` is a connection ceiling, ``08006`` a socket
    closed mid-request, ``57P01`` a server restart. A connect-time failure states
    no SQLSTATE at all, so its reason token is recovered from the fixed message
    patterns above and the signature reads ``53300:role-connection-limit``.
    """

    parts = []
    for item in _error_chain(error):
        state = _sqlstate(item) or _refusal_token(item)
        parts.append(f"{type(item).__name__}:{state}" if state else type(item).__name__)
    return "|".join(parts)


class ProductionRuntime:
    """Composed WSGI application plus its request-scoped connection boundary."""

    # A request that lost its connection is retried once after this pause.
    _RETRY_BACKOFF_SECONDS = 0.25

    def __init__(self, settings: ProductionSettings) -> None:
        self.settings = settings
        self.pool = PostgresConnectionPool(
            settings.database_url,
            max_size=settings.max_pool_size,
            connect_timeout=settings.connect_timeout,
            schema=settings.schema,
        )
        self._initialized = False
        self._init_lock = threading.Lock()
        self.migration_report = None
        self.connection = RequestConnection()
        self.identity = IdentityService(
            PostgresIdentityStore(self.connection),
            csrf_secret=settings.session_secret,
        )
        self._build()

    def _build(self) -> None:
        connection = self.connection
        policy = RoleBasedAuthorizationPolicy(default_role_permissions())
        cost_account_repository = PostgresP6CostAccountRepository(connection)
        calendar_master_repository = PostgresCalendarMasterRepository(connection)
        calendar_snapshot_repository = PostgresCalendarSnapshotRepository(connection)
        calendar_work_hours_repository = PostgresCalendarWorkHourRepository(connection)
        calendar_exception_repository = PostgresCalendarExceptionRepository(connection)
        obs_node_repository = PostgresP6OBSRepository(connection)
        obs_node_service = P6OBSApplicationService(obs_node_repository)
        # G57530-01 §4 p. 39: the Admin Preferences ID Lengths tab, read
        # live over the same store the Administration window writes.
        administration_store = PostgresAdministrationStore(connection)
        id_lengths_policy = policy_from_administration_store(
            administration_store
        )
        # G57530-01 §4 pp. 38-39: the Data Limits tab, read live over the same
        # preferences row the Administration window writes.
        data_limits_policy = data_limits_policy_from_store(
            administration_store
        )
        # G57530-01 §4 p. 39: the Time Periods tab, read live over the same row,
        # so a saved conversion factor reaches the next composed schedule and the
        # next resource-leveling replay.
        time_periods_policy = time_periods_policy_from_store(
            administration_store
        )
        # G57530-01 §4 p. 38 with ch. 14 printed p. 72: the General tab's Code
        # Separator, read live over the same row, so a saved separator gives the next
        # code written its hierarchy levels (ADM-004d).
        general_settings_policy = general_settings_policy_from_store(
            administration_store
        )
        # No DDL here: the composition must stay connection-free at boot (PR #2300),
        # and the grant columns are added by migration step 44. A database that has
        # not migrated yet simply reports no recorded owner, so every account keeps
        # the access it had before this change until the migration runs.
        project_access_store = SqlProjectAccessStore.for_postgres(connection)
        # The Free User form selection, read by the form surface and written by
        # Admin > Users. free_user_form_access comes from migration step 44; until it
        # runs the selection is empty, so a Free User reaches no form rather than
        # every form in the project.
        free_form_store = SqlFreeUserFormStore.for_postgres(connection)
        project_access = ProjectAccessService(
            project_access_store,
            directory=IdentityAccountDirectory(PostgresIdentityStore(connection)),
        )
        # One repository instance for the project list the product serves and for the hosted
        # connector's project context, so the two can never disagree about which projects an account
        # is a member of. Both read the same request-scoped connection the rest of the surface uses.
        project_repository = PostgresProjectRepository(connection)
        lifecycle_api = ProjectLifecycleAPI(
            ProjectLifecycleService(
                IdentitySessionRepository(self.identity),
                project_repository,
                policy,
                cost_accounts=cost_account_repository,
                obs_nodes=obs_node_repository,
                access=project_access,
                # The register's create reads the sixth field of the ID Lengths tab from the tenant's
                # application-wide row, over the same store the Administration window writes.
                id_lengths=id_lengths_policy,
            )
        )
        checkout_lease = PostgresProjectCheckoutLease(connection)
        activity_repository = PostgresActivityMasterRepository(connection)
        # Append-only progress events: the same store the Progress window
        # reads, written in the same transaction as the Activity Master save.
        progress_history_repository = PostgresActivityProgressHistoryRepository(
            connection
        )
        wbs_repository = PostgresWBSMasterRepository(connection)
        relationship_repository = PostgresRelationshipMasterRepository(connection)
        field_repository = PostgresP6FieldRegistryRepository(connection)
        layout_repository = PostgresP6LayoutRepository(connection)
        udf_field_repository = PostgresP6UserDefinedFieldRepository(connection)
        # The UDF value register stores typed activity-level facts validated
        # against the stored definition. Without this kwarg the router answers
        # ROUTE_NOT_FOUND for every /p6/udf-values route even though the
        # Postgres repository, application service and API all exist.
        udf_value_repository = PostgresP6UserDefinedFieldValueRepository(connection)
        # The activity-code dictionary and code assignments are persisted
        # product surfaces. Without these kwargs the router answers
        # ROUTE_NOT_FOUND for every /p6/codes and /p6/code-assignments route.
        code_repository = PostgresP6CodeRepository(connection)
        code_assignment_repository = PostgresP6CodeAssignmentRepository(connection)
        # Activity steps are read-only persisted facts (Help G57535-02 Ch. 6).
        # Without this kwarg the router answers ROUTE_NOT_FOUND for the
        # activity steps route even though the Postgres repository exists.
        activity_step_repository = PostgresP6ActivityStepRepository(connection)
        # Interchange import/export needs the mapping registry to translate
        # between external formats (XML, XER, etc.) and canonical values.
        # Help G57535-02 documents XER/XML/MPX import/export extensively.
        mapping_registry_repository = PostgresP6MappingRegistryRepository(connection)
        constraint_repository = PostgresConstraintMasterRepository(connection)
        calendar_assignment_repository = PostgresCalendarAssignmentRepository(connection)
        resource_assignment_repository = PostgresP6ResourceAssignmentRepository(connection)
        resource_period_repository = PostgresP6ResourceAssignmentPeriodRepository(
            connection
        )
        schedule_settings_repository = PostgresProjectScheduleSettingsRepository(
            connection
        )
        snapshot_repository = PostgresScheduleInputSnapshotRepository(connection)
        calculation_context_repository = PostgresCalculationContextRepository(
            connection
        )
        transaction_manager = _RequestTransactionManager(connection)
        # The Documents window is a persisted production surface. Without this
        # API the router answers ROUTE_NOT_FOUND for every /documents request
        # even though the metadata tables and handlers exist. Bytes stay behind
        # the configured object storage: when no bucket is configured the
        # metadata surface stays usable and an upload fails with
        # DOCUMENT_STORAGE_UNAVAILABLE instead of a missing route.
        document_store = PostgresDocumentStore(connection)
        document_content_repository = PostgresDocumentContentRepository(connection)
        try:
            document_storage = build_document_storage_from_environment(
                local_root="/tmp/cubi-documents",
                production=True,
            )
        except DocumentStorageConfigurationError:
            document_storage = None
        document_api = DocumentAPI(
            DocumentApplicationService(
                document_store,
                policy,
                RolePermissionDocumentLifecycleAuthorizer(),
                transaction_manager,
                storage=document_storage,
                content_repository=document_content_repository,
            )
        )
        # The editable Cost surface is a production surface, not a preview
        # adapter: expenses are written to the same canonical ``p6_expense``
        # register Earned Value and baseline capture read, and accounts to the
        # durable ``project_cost_account`` register created by migration step 25.
        # No second expense store exists here.
        def _cost_project_revision(tenant_id: str, project_id: str) -> int:
            row = connection.execute(
                "SELECT revision FROM project_lifecycle_projects "
                "WHERE tenant_id=%s AND project_id=%s",
                (tenant_id, project_id),
            ).fetchone()
            return int(row[0]) if row is not None else 0

        cost_store = P6ExpenseCostStore(
            PostgresCostAccountStore(connection),
            connection,
            dialect="postgres",
            revision_resolver=_cost_project_revision,
            activity_exists=sql_link_predicate(
                connection,
                dialect="postgres",
                table="activity_master",
                column="activity_id",
            ),
            wbs_exists=sql_link_predicate(
                connection,
                dialect="postgres",
                table="wbs_master",
                column="wbs_id",
            ),
        )
        cost_api = CostAPI(
            CostApplicationService(cost_store, policy, transaction_manager)
        )
        cash_flow_api = P6CashFlowAPI(P6CashFlowService(cost_store), policy)
        # Resource masters, assignments, assignment periods, capacity, rates and
        # spread buckets are the same durable facts the composer reads. The
        # HTTP boundaries are built over exactly these repositories so a write
        # from the product surface is the input of the next calculation; there
        # is no second resource store and no preview-only adapter here.
        resource_repository = PostgresP6ResourceRepository(connection)
        # The Roles window (Help G57535-02 pp. 182-186) keeps four kinds of
        # facts: the role definition, resource-proficiency assignments,
        # effective-dated price/unit rates and effective-dated role limits.
        # Without these kwargs the router answers ROUTE_NOT_FOUND for every
        # /p6/roles route even though the repository, API and HTTP handler
        # all exist and the preview runtime already mounts them.
        role_repository = PostgresP6RoleRepository(connection)
        role_dictionary_repository = PostgresP6RoleDictionaryRepository(connection)
        p6_role_api = P6RoleAPI(
            role_repository,
            policy,
            id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
        )
        p6_role_details_api = P6RoleDetailsAPI(
            role_repository,
            resource_repository,
            role_dictionary_repository,
            policy,
        )
        resource_capacity_repository = PostgresP6ResourceCapacityRepository(connection)
        resource_rate_repository = PostgresP6ResourceRateRepository(connection)
        resource_spread_repository = PostgresP6ResourceSpreadRepository(connection)
        resource_assignment_service = P6ResourceAssignmentApplicationService(
            resource_assignment_repository, transaction_manager
        )
        resource_period_service = P6ResourceAssignmentPeriodApplicationService(
            resource_period_repository, transaction_manager
        )
        resource_spread_service = P6ResourceSpreadApplicationService(
            resource_spread_repository, transaction_manager
        )
        resource_capacity_service = P6ResourceCapacityApplicationService(
            resource_capacity_repository, transaction_manager
        )
        resource_rate_service = P6ResourceRateApplicationService(
            resource_rate_repository, transaction_manager
        )
        # The schedule provider demands its cost inputs before it computes a
        # post-leveling recalculation (DATE_BASED with recalculate_resource_costs),
        # so the persisted rate facts and assignments are bound into the seam here.
        # The evaluator still reads no repository, and a project whose facts price
        # nothing is refused with the provider's own code rather than priced at an
        # assumed zero (G57530-01 ch. 9 leveling cost rules).
        cost_inputs_resolver = cost_inputs_resolver_from(
            resource_rate_repository,
            resource_assignment_repository,
            transaction_manager,
        )
        # G57530-01 §9 pp. 58/79: the Users dialog's resource grant. One object
        # backs every surface that reports it, so the resource register and the
        # Resource Explorer read cannot name different security modes.
        resource_security = resource_security_from_connection(
            connection, dialect="postgres"
        )
        resource_api = P6ResourceAPI(
            resource_repository,
            policy,
            calendar_master_repository,
            id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
            resource_security=resource_security,
        )
        resource_read_api = P6ResourceReadAPI(
            resource_assignment_service,
            resource_period_service,
            resource_spread_service,
            policy,
        )
        resource_write_api = P6ResourceWriteAPI(
            resource_period_service,
            policy,
            resource_repository,
            assignment_service=resource_assignment_service,
        )
        field_service = P6FieldRegistryApplicationService(
            repository=field_repository,
            transaction_manager=transaction_manager,
            # A project created through this lifecycle (or imported before the
            # field catalogue was versioned) has no registry rows, so the
            # Activity Grid and CSV export render empty. Materialize the
            # canonical catalogue and default layout on first read, exactly once
            # per project scope.
            presentation_initializer=lambda scope: ensure_project_presentation(
                field_repository, layout_repository, scope
            ),
        )
        # Formula columns are a persisted product surface: the saved list and
        # validation endpoints answer ROUTE_NOT_FOUND unless the services are
        # built here, and the workspace read needs them to project computed
        # values from the same definitions the editor saves.
        formula_definition_repository = PostgresP6FormulaDefinitionRepository(
            connection
        )
        formula_definition_service = P6FormulaDefinitionApplicationService(
            formula_definition_repository, transaction_manager
        )
        formula_column_service = P6FormulaColumnService(
            field_service, formula_definition_service
        )
        udf_service = P6UserDefinedFieldApplicationService(
            repository=udf_field_repository,
            transaction_manager=transaction_manager,
        )
        udf_value_service = P6UserDefinedFieldValueApplicationService(
            repository=udf_value_repository,
            definition_repository=udf_field_repository,
            transaction_manager=transaction_manager,
        )
        p6_udf_value_api = P6UserDefinedFieldValueAPI(udf_value_service, policy)
        code_service = P6CodeApplicationService(code_repository, transaction_manager)
        code_assignment_service = P6CodeAssignmentApplicationService(
            code_assignment_repository, transaction_manager
        )
        p6_code_api = P6CodeAPI(
            code_service,
            policy,
            data_limits=data_limits_policy,
            general_settings=general_settings_policy,
        )
        p6_code_assignment_api = P6CodeAssignmentAPI(code_assignment_service, policy)
        activity_step_service = P6ActivityStepApplicationService(
            activity_step_repository, transaction_manager
        )
        p6_activity_step_api = P6ActivityStepReadAPI(activity_step_service, policy)
        # Calendar usage aggregates four reference kinds to report which
        # activities, relationships, resources and resource assignments
        # reference one exact calendar version.
        p6_calendar_usage_api = P6CalendarUsageAPI(
            calendar_master_repository,
            calendar_assignment_repository,
            resource_repository,
            resource_assignment_repository,
            policy,
        )
        # Interchange import/export (Help G57535-02 documents XER/XML/MPX).
        # The codec map is every codec the package writes: XER, MPX, MS Project XML, XLS and
        # XLSX sat tested beside an API that answered them UNSUPPORTED_INTERCHANGE_FORMAT.
        mapping_registry_service = P6MappingRegistryApplicationService(
            mapping_registry_repository, transaction_manager
        )
        p6_interchange_api = P6InterchangeAPI(
            mapping_service=mapping_registry_service,
            authorization_policy=policy,
            codecs=interchange_codecs(),
        )
        # One registry builder for the query and the publisher: the evaluator
        # and the workspace projection must read the same durable calendars.
        calendar_registry_factory = lambda: build_postgres_calendar_registry(
            connection
        )
        # A snapshot that carries resource-dependent activity facts must be
        # evaluated with the persisted assignment/period demand; otherwise the
        # evaluator fails closed. The workspace read therefore uses the same
        # persisted resolver as Schedule Query, built over the very repositories
        # the resource HTTP surface writes through.
        resource_leveling_input_resolver = build_persisted_resource_leveling_input_resolver(
            resource_read_api=resource_read_api,
            calendar_master_repository=calendar_master_repository,
            calendar_snapshot_repository=calendar_snapshot_repository,
            calendar_exception_repository=calendar_exception_repository,
            calendar_work_hours_repository=calendar_work_hours_repository,
            time_periods_policy=time_periods_policy,
        )
        schedule_query_provider = AuthoritativeScheduleQueryProvider(
            snapshot_repository=snapshot_repository,
            calendar_registry_factory=calendar_registry_factory,
            calculation_context_repository=calculation_context_repository,
            leveling_input_resolver=resource_leveling_input_resolver,
            # SCH-006's stored half, measured by COUNT over the same predicate the
            # snapshot composer reads. One aggregate per answered query; the
            # calculation itself still reads only the immutable snapshot.
            stored_activity_counter=lambda scope: persisted_activity_count(
                activity_repository, scope
            ),
        )
        # One newest-snapshot projection shared by the workspace read, baseline
        # capture and the assistant's read tools, so no consumer re-resolves the
        # published snapshot on its own.
        published_schedule_facts = PublishedScheduleFactsProvider(
            snapshot_repository, schedule_query_provider
        )
        # Durable rescheduling jobs and their immutable results. The same
        # PostgreSQL rows back submit/status/result/cancel and the worker tick;
        # the job lifecycle stays one authoritative engine, never a second
        # scheduler.
        scheduling_job_repository = PostgresSchedulingJobRepository(connection)
        # Baselines are immutable stored windows. Capture reads the newest
        # published Shared Core facts and writes the baseline row and its
        # activity windows atomically; the read APIs expose those stored rows.
        baseline_repository = PostgresP6BaselineRepository(connection)
        baseline_activity_repository = PostgresP6BaselineActivityRepository(connection)
        expense_repository = PostgresP6ExpenseRepository(connection)
        # The expense register is a product surface in its own right and the
        # baseline capture rolls its activity-linked planned cost into the
        # immutable baseline window. It must be the same repository instance the
        # HTTP route writes, never a test-only table.
        expense_service = P6ExpenseApplicationService(
            expense_repository, transaction_manager
        )
        p6_expense_api = P6ExpenseAPI(expense_service, policy)
        # The budget register is the sanctioned plan side of cost: original
        # budget, approved changes and funding are stored facts. The same
        # PostgreSQL store is passed to the threshold reader so a budget
        # parameter is observed from the rows the API writes.
        budget_store = PostgresBudgetStore(connection)
        budget_api = BudgetAPI(
            BudgetApplicationService(budget_store, policy, transaction_manager)
        )
        baseline_capture_service = P6BaselineCaptureService(
            baseline_repository,
            baseline_activity_repository,
            activity_repository,
            resource_assignment_repository,
            expense_repository,
            PublishedScheduleCaptureSource(published_schedule_facts),
            transaction_manager,
            # Admin, Preferences, Earned Value tab, read live over the same store the
            # Administration window writes.
            defaults_policy=earned_value_policy_from_store(administration_store),
        )
        baseline_capture_api = P6BaselineCaptureAPI(baseline_capture_service, policy)
        p6_baseline_api = P6BaselineAPI(
            P6BaselineApplicationService(baseline_repository, transaction_manager),
            policy,
            data_limits=data_limits_policy,
        )
        p6_baseline_activity_api = P6BaselineActivityAPI(
            baseline_activity_repository, baseline_repository, policy
        )
        # G57535-02 puts the stored baselines of a project in one dialog box
        # (Maintain Baselines, printed pp. 266-269: add, delete, assign a baseline
        # type, copy, restore) and the summary roles in another (Assign Baselines,
        # printed p. 535: project, primary, secondary, tertiary). Both were wired
        # only in the preview runtime, so the deployed app answered
        # ROUTE_NOT_FOUND for /p6/baselines/summary, the assign/history routes, the
        # copy/convert route and the update preview/compare/apply trio even for an
        # account holding Add/Edit/Delete Project Baselines (p. 488), Maintain
        # Baselines and Run Baseline Update (p. 490). The privilege layer was
        # already correct; only the composition was missing.
        baseline_role_assignment_repository = PostgresP6BaselineRoleAssignmentRepository(
            connection
        )
        # The Baseline Update and Copy procedures of Ch.6 act on the project as it
        # stands now, and Shared Core publishes that state through the same
        # snapshot the capture reads. Reusing the capture service as the current
        # source keeps one authority for "new project information": a second
        # reader would disagree with the stored window it is being compared to.
        baseline_current_source = CapturedStateBaselineCurrentSource(
            baseline_capture_service
        )
        p6_baseline_assignment_api = P6BaselineAssignmentAPI(
            P6BaselineAssignmentService(
                repository=baseline_role_assignment_repository,
                baseline_repository=baseline_repository,
                baseline_activity_repository=baseline_activity_repository,
                transaction_manager=transaction_manager,
            ),
            policy,
        )
        p6_baseline_conversion_api = P6BaselineConversionAPI(
            P6BaselineConversionService(
                baseline_repository=baseline_repository,
                baseline_activity_repository=baseline_activity_repository,
                current_source=baseline_current_source,
                transaction_manager=transaction_manager,
            ),
            policy,
        )
        p6_baseline_update_api = P6BaselineUpdateAPI(
            P6BaselineUpdateService(
                repository=baseline_activity_repository,
                transaction_manager=transaction_manager,
                baseline_repository=baseline_repository,
                current_source=baseline_current_source,
            ),
            policy,
        )
        # BASE-001 — Help G57535-02 "Delete a baseline" (engineering pages.txt:14921-14929, printed
        # p.11 of 61; G57529-01 user-guide :7958-7966, printed p.9 of 54) is the one Maintain Baselines
        # write the deployed registers never had. It reads the same three registers the capture and the
        # role routes already own, and the composition attaches the summarize store afterwards so the
        # rollup that cites a deleted snapshot cannot outlive it.
        p6_baseline_delete_api = P6BaselineDeleteAPI(
            baseline_repository,
            baseline_activity_repository,
            baseline_role_assignment_repository,
            policy,
            transaction_manager,
        )
        # SCH-003 — Tools > Schedule > Options names one project-wide lag calendar
        # (engineering pages.txt:32043-32048), and the shared core reads a stored
        # per-relationship override through the snapshot composer. The rows were
        # writable only by import; this API is the editor that writes them through
        # the same registers the composer reads, so a stored value can never be one
        # the next schedule run would refuse.
        p6_relationship_lag_api = P6RelationshipLagAPI(
            assignment_repository=calendar_assignment_repository,
            authorization_policy=policy,
            relationship_repository=relationship_repository,
            calendar_repository=calendar_master_repository,
            calendar_snapshot_repository=calendar_snapshot_repository,
            settings_repository=schedule_settings_repository,
            checkout_lease=checkout_lease,
        )
        # The workspace read projects the newest published snapshot through the
        # single Shared Core evaluator. Without this provider the grid renders
        # persisted inputs only and no date, float or criticality is invented.
        workspace_provider = PersistedWorkspaceReadProvider(
            activity_repository=activity_repository,
            field_service=field_service,
            layout_repository=layout_repository,
            formula_column_service=formula_column_service,
            schedule_facts_provider=published_schedule_facts,
            wbs_repository=wbs_repository,
            relationship_repository=relationship_repository,
            # RES-006: resolves an activity's stored Primary Resource id to its register
            # name for the workspace grid (see PersistedWorkspaceReadProvider).
            resource_repository=resource_repository,
        )
        workspace_read_service = WorkspaceControlRoomReadService(
            workspace_provider, policy
        )
        schedule_publisher = AuthoritativeScheduleSnapshotPublisher(
            composer=AuthoritativeScheduleInputComposer(
                activity_repository=activity_repository,
                relationship_repository=relationship_repository,
                constraint_repository=constraint_repository,
                calendar_repository=calendar_master_repository,
                calendar_assignment_repository=calendar_assignment_repository,
                calendar_snapshot_repository=calendar_snapshot_repository,
                resource_assignment_repository=resource_assignment_repository,
                resource_period_repository=resource_period_repository,
                project_schedule_settings_repository=schedule_settings_repository,
                time_periods_policy=time_periods_policy,
                wbs_repository=wbs_repository,
            ),
            snapshot_repository=snapshot_repository,
            calculation_context_repository=calculation_context_repository,
            transaction_manager=transaction_manager,
            rules_version=SCHEDULE_RULES_VERSION,
            engine_version=SCHEDULE_ENGINE_VERSION,
        )
        schedule_snapshot_publication_api = P6ScheduleSnapshotPublicationAPI(
            publisher=schedule_publisher,
            authorization_policy=policy,
            project_schedule_settings_repository=schedule_settings_repository,
            calendar_repository=calendar_master_repository,
            checkout_lease=checkout_lease,
        )
        activity_api = P6ActivityMasterAPI(
            activity_repository,
            policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            wbs_repository=wbs_repository,
        )
        # Cut/Copy/Paste/Delete is one transactional boundary over the same
        # activity and WBS repositories. The journal tables come from migration
        # step 23, so the store is built without re-running DDL here.
        activity_operation_api = P6ActivityOperationAPI(
            activity_repository=activity_repository,
            wbs_repository=wbs_repository,
            store=ActivityOperationStore(connection, placeholder="%s"),
            authorization_policy=policy,
            checkout_lease=checkout_lease,
            transaction_manager=transaction_manager,
        )

        def _evm_resolver(scope):
            """Resolve the persisted project calendar for one measurement."""

            settings = schedule_settings_repository.get(scope)
            if settings is None:
                raise P6EarnedValueReadModelError(
                    "EVM_PROJECT_CALENDAR_REQUIRED"
                )
            try:
                registry = calendar_registry_factory()
                return registry.resolve(settings.project_calendar)
            except (CalendarRegistryError, KeyError, TypeError, ValueError) as exc:
                raise P6EarnedValueReadModelError(
                    "EVM_PROJECT_CALENDAR_UNRESOLVED"
                ) from exc

        # Earned value is measured from persisted facts only: the captured
        # baseline window, current progress, period actuals, expenses and the
        # stored project calendar. Assignment decomposition stays disabled
        # because a baseline activity budget is not a priced assignment split.
        activity_period_actuals = PostgresP6ActivityPeriodActualRepository(connection)
        # Period actuals are a first-class stored fact the Activities/Progress
        # entry path writes and Earned Value measures against. The handler,
        # repository and table (reference-engineering step) existed, but the API
        # never reached the router, so POST/GET /p6/activity-period-actuals
        # answered ROUTE_NOT_FOUND. The same repository backs the API and EVM.
        p6_activity_period_actual_api = P6ActivityPeriodActualAPI(
            P6ActivityPeriodActualApplicationService(
                activity_period_actuals, transaction_manager
            ),
            policy,
        )
        earned_value_service = P6EarnedValueReadModelService(
            baseline_activities=baseline_activity_repository,
            activities=activity_repository,
            actuals=activity_period_actuals,
            expenses=expense_repository,
            resolver_provider=_evm_resolver,
            wbs_repository=wbs_repository,
            resource_assignments=None,
            # The tab's ETC section and calculation mode, applied when a caller names no
            # method, so a saved default reaches the next measurement.
            defaults_policy=earned_value_policy_from_store(administration_store),
        )
        earned_value_read_api = P6EarnedValueReadModelAPI(
            earned_value_service,
            policy,
        )
        wbs_api = P6WBSMasterAPI(
            wbs_repository,
            policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
        )

        # Workbench decision studio: the canonical proposal runtime over the
        # durable store. Tables come from the migration registry, so the store
        # is constructed without re-running DDL inside the request connection.
        ai_action_store = PostgresAIActionRuntimeStore(connection, initialize=False)
        ai_idempotency_store = AIActionExecutionIdempotencyStore(
            connection, placeholder="%s", initialize=False
        )
        ai_permission_adapter = PostgresAIPermissionAdapter(
            self.identity.store,
            project_repository,
            policy=policy,
            access=project_access,
        )
        global_change_store = PostgresGlobalChangeStore(connection)
        # No ``initialize()`` here: the registers belong to migration step 48
        # ("global-change-registers"), and ``_build()`` runs while ``RequestConnection`` has no
        # connection bound. The store's ``_transaction()`` asks ``hasattr(self.connection,
        # "info")``, and ``RequestConnection.__getattr__`` raises ``RuntimeError`` rather than
        # ``AttributeError``, which ``hasattr`` does not suppress. Calling it during composition
        # therefore aborted ``ProductionRuntime`` construction, so the promoted build answered
        # every ``/api/*`` route with 503 ``CONFIGURATION_REQUIRED``.
        global_change_service = GlobalChangeService(
            activities=activity_repository,
            store=global_change_store,
            revisions=PostgresActivityMasterProjectRevisionSource(connection),
        )
        # The form surface is composed before the AI tools because a form tool is
        # the same FormBuilderAPI the window calls: no second form service, and no
        # tool that reaches the store around the authorization policy.
        form_repository = PostgresFormBuilderRepository(connection, initialize=False)
        form_builder_api = FormBuilderAPI(
            form_repository,
            policy,
            clock=lambda: datetime.now(timezone.utc),
            free_form_store=free_form_store,
        )

        # The report register, its immutable run snapshots and its schedules
        # are durable rows. The dataset builder reads the same activity,
        # resource and risk repositories the rest of this graph writes, so a
        # report is a stored query over Shared Core facts, not a second engine.
        #
        # ``connection`` is the request-scoped proxy, so no store may run DDL
        # here: composition happens while ``get_runtime()`` builds the WSGI app,
        # outside any request, where every statement raises
        # ``REQUEST_CONNECTION_MISSING``. Report groups and batches get their
        # tables from migration step 43 instead.
        #
        # This sits above the AI tools because ``report_intelligence`` wraps this
        # same API: a second ReportAPI over the same stores would give the
        # assistant and the Reports window two registers with one set of rows.
        risk_store = PostgresRiskStore(connection)
        # The approvals plane already deploys: MigrationStep(15, "reference-enterprise") calls
        # initialize_reference_enterprise_schema, which runs this class's initialize() through
        # importing/reference_postgres.py:295, and step 16 revokes the client roles off the schema.
        # What the deployment never had was the object, so the assistant had no way to reach the
        # rows the served workbench writes. The constructor only assigns the connection and the
        # Postgres subclass never commits, so this is inert at build time.
        enterprise_store = PostgresEnterpriseWorkbenchStore(connection)
        report_store = PostgresReportStore(connection)
        report_schedule_store = PostgresReportScheduleStore(connection)
        report_organization_store = PostgresReportOrganizationStore(connection)
        report_api = ReportAPI(
            ReportApplicationService(
                report_store,
                AuthoritativeReportDataset(
                    activity_repository, resource_repository, risk_store
                ),
                policy,
                transaction_manager,
            ),
            schedules=ReportScheduleService(
                report_schedule_store,
                report_store,
                policy,
                transaction_manager,
            ),
            organizations=ReportOrganizationService(
                report_organization_store,
                report_store,
                policy,
                transaction_manager,
            ),
        )

        # The reverse direction exists only when the deployment holds a Qoder
        # credential in its secret store. With no credential there is no client,
        # no tool, and no contract: the capability is absent rather than stubbed.
        qoder_agent_client = client_from_environment(os.environ)
        qoder_agent_tools = (
            ()
            if qoder_agent_client is None
            else build_qoder_agent_tools(qoder_agent_client)
        )

        # The assistant reads the deployment's own risk register, so a risk answer cites the
        # engineer's rows rather than a history that exists only beside the tool call.
        #
        # The compliance tools compose here now that the register they write has a PostgreSQL
        # implementation. ``SQLiteProjectCheckerRunStore`` could not be mounted on this backend: its
        # constructor runs a ``PRAGMA`` and ``initialize`` runs DDL plus a commit, which on the
        # request-scoped proxy is the CB-15 failure shape -- every route down because one register
        # built itself while the WSGI app was still being assembled.
        # ``PostgresProjectCheckerRunStore`` holds the connection without touching it and takes its
        # schema from migration step 63, and ``ProjectCheckerService`` renders the 22 checker
        # statements for the engine it runs on, so ``compliance.run_checks`` answers on the deployment from
        # the same rules the dialog applies to the same tables. The one service object also serves the
        # risk tools, so ``risk.identify`` reads this deployment's register instead of taking the
        # ``RISK_CHECKER_SERVICE_NOT_COMPOSED`` branch.
        ai_compliance_dependencies = build_compliance_dependencies(
            connection=connection,
            authorization_policy=policy,
            project_access=project_access,
        )
        ai_risk_dependencies = build_risk_dependencies(
            risk_store=risk_store,
            transaction_manager=transaction_manager,
            authorization_policy=policy,
            project_access=project_access,
            checker=ai_compliance_dependencies.checker,
            budget_api=budget_api,
            cost_api=cost_api,
        )
        ai_decision_dependencies = build_decision_dependencies(
            enterprise_store=enterprise_store,
            authorization_policy=policy,
            project_access=project_access,
        )
        # Coaching composes here because nothing about it runs at build time: the Postgres
        # journal store issues no statement from its constructor, and the register itself arrives
        # through migration step 54, which boot applies and startup health can then prove exists.
        # The surface reads the approved reference bundle, so unlike the risk and compliance tools
        # it needs no project register of this deployment.
        ai_coaching_dependencies = build_coaching_dependencies(
            session_store=PostgresCoachingSessionStore(connection),
            authorization_policy=policy,
            project_access=project_access,
        )

        # The Enterprise task register is the store this deployment can compose where the
        # procurement and field-operation registers cannot: PostgresEnterpriseTaskRepository only
        # holds the connection in __init__ and its schema arrives with the migration registry, so
        # nothing here runs a statement while the request proxy is still unbuilt (CB-15). One
        # repository object serves both the task HTTP boundary and the assistant's brief, so a
        # window edit and a coordination answer cannot disagree about a status.
        task_repository = PostgresEnterpriseTaskRepository(connection)
        ai_team_dependencies = build_team_dependencies(
            tasks=task_repository,
            authorization_policy=policy,
            project_access=project_access,
        )
        # The Work Products and Documents tools read the same DocumentAPI the Documents
        # window routes are served with; the Postgres stores hold the connection without
        # a statement at composition time, so this composes on the request proxy (CB-15).
        ai_document_dependencies = DocumentToolDependencies(
            document_api=document_api,
            authorization_policy=policy,
            project_access=project_access,
        )
        # Central audit: one append-only register for project, activity and
        # baseline mutations, written best-effort beside the durable change and
        # read through GET /api/projects/{id}/audit (project scope) or
        # GET /api/audit (tenant-wide, platform owner). The table is created by
        # migration step 30. Composed before the assistant tools because
        # audit.read reads this same CentralAuditAPI instance.
        central_audit_store = PostgresCentralAuditStore(connection)
        central_audit_api = CentralAuditAPI(central_audit_store, policy)
        central_audit_recorder = CentralAuditRecorder(central_audit_store)
        ai_audit_dependencies = AuditToolDependencies(
            central_audit_api=central_audit_api,
            authorization_policy=policy,
            project_access=project_access,
        )

        # Field events need a register this backend can compose, and
        # ``SQLiteFieldOperationRepository`` cannot be it: its constructor runs
        # ``CREATE TABLE`` on a connection that here is the request-scoped proxy, which is the
        # CB-15 failure shape, and its statements bind SQLite ``?`` placeholders that psycopg2
        # cannot reach. ``PostgresFieldOperationRepository`` holds the connection without
        # touching it and its schema arrives with migration step 60, so nothing runs a
        # statement while the WSGI app is still being built (CB-15). The same object serves the
        # service and the read path, so a logged event and its read-back cannot disagree.
        field_operation_repository = PostgresFieldOperationRepository(connection)
        field_operations_api = FieldOperationAPI(
            service=FieldOperationService(field_operation_repository),
            repository=field_operation_repository,
            authorization=policy,
        )

        # A drafted claim is the same problem in a different table: the SQLite register builds
        # itself in ``__init__`` and binds ``?``, so composing it here is the CB-15 failure shape.
        # ``PostgresChangeClaimRepository`` holds the connection, takes its schema from migration
        # step 61, and omits ``persist`` so the service keeps using the append-only audit trail
        # that the tool's idempotency guarantee rests on.
        change_claim_repository = PostgresChangeClaimRepository(connection)
        change_claims_api = ChangeClaimAPI(
            service=ChangeClaimService(change_claim_repository),
            repository=change_claim_repository,
            authorization=policy,
        )

        ai_bid_dependencies = build_bid_dependencies(
            # Holds the connection without touching it: the schema arrives from migration step 62.
            repository=PostgresBackendP0Repository(connection),
            # The same application service the /administration routes use, so a rate the assistant
            # quotes is the rate the client's procurement projection sees.
            administration=AdministrationApplicationService(
                administration_store, policy, transaction_manager
            ),
            authorization_policy=policy,
            project_access=project_access,
        )

        # One corpus, two surfaces. The deterministic knowledge store joins the request
        # connection without touching it -- its schema arrives from the migration registry,
        # which is what keeps this out of the CB-15 failure shape -- and the same
        # KnowledgeAPI is mounted in front of the WSGI application below and read by the
        # assistant tools, so a card the reviewer publishes over /api/knowledge* is the card
        # ``knowledge.search`` cites rather than a second retrieval path that can disagree.
        knowledge_services = compose_knowledge_services(
            policy=policy,
            store=PostgresKnowledgeStore(connection, migrate=False),
            lifecycle_api=lifecycle_api,
            plan_port=None,
            clock=lambda: datetime.now(timezone.utc),
        )
        ai_knowledge_dependencies = KnowledgeToolDependencies(
            knowledge_api=knowledge_services.api,
            authorization_policy=policy,
            project_access=project_access,
            clock=lambda: datetime.now(timezone.utc),
        )
        # One tracking object for both surfaces: this deployment's /tracking/read is mounted on the
        # same instance the assistant tool reads, through the composition's own helper, so the
        # tracking page and an answered turn cannot disagree about a float or a percent.
        ai_tracking_api = compose_tracking_read_api(
            activity_master_repository=activity_repository,
            schedule_facts_provider=published_schedule_facts,
            authorization_policy=policy,
            wbs_master_repository=wbs_repository,
            tracking_resource_assignment_repository=resource_assignment_repository,
            tracking_resource_repository=resource_repository,
            general_settings=general_settings_policy,
        )
        # The same compose helper the Update Progress route uses. On this Postgres deployment it
        # returns None, because the family's run register is a SQLite table, so the deployed runtime
        # composes `tracking.read` and not `progress.read`; the preview runtime, which runs the same
        # code on SQLite, composes both. Nothing is stubbed to make the count look complete.
        ai_progress_service = compose_update_progress_service(
            activities=activity_repository,
            settings_repository=schedule_settings_repository,
            assignments=resource_assignment_repository,
            progress_api=None,
            schedule_facts_provider=published_schedule_facts,
            calendar_registry_factory=calendar_registry_factory,
            authorization_policy=policy,
        )
        ai_progress_dependencies = ProgressToolDependencies(
            authorization_policy=policy,
            update_progress_service=ai_progress_service,
            tracking_read_api=ai_tracking_api,
            project_access=project_access,
            clock=lambda: datetime.now(timezone.utc),
        )
        # One Cost API for both surfaces, the same instance the ``/cost/*`` routes are mounted on
        # below (``cost_api=cost_api`` at the route mount). The deployment builds it at line 1168 over
        # ``P6ExpenseCostStore`` -- a Postgres store, so unlike the progress and comparisons families
        # nothing here degrades to ``None`` and ``cost.read`` is published on this side too. The tool
        # computes no amount of its own: Help's remaining-cost formula lives in
        # ``Expense.with_costs_resolved()``, which the same service already calls on write.
        ai_cost_dependencies = CostReadDependencies(
            cost_api=cost_api,
            authorization_policy=policy,
            project_access=project_access,
        )
        # The write half, over the identical ``CostAPI`` instance the ``/cost/*`` routes serve. The
        # deployed store is ``P6ExpenseCostStore``, which validates the activity and WBS links and
        # stamps the project revision, so an approved proposal is refused by the same codes the
        # browser's Expenses tab is refused by -- this composes no second engine and restates no rule.
        ai_expense_dependencies = build_expense_dependencies(
            cost_api=cost_api,
            authorization_policy=policy,
            project_access=project_access,
            clock=lambda: datetime.now(timezone.utc),
        )
        # The Scenario family is composed once here, on the deployment's own request-scoped
        # Postgres repositories, and the very same objects then serve three surfaces: the merge
        # dialog's middleware below, the Comparisons window's routes, and the assistant's
        # ``schedule.compare``. A reflection journal is append-only state that the merge dialog
        # writes and the window reads back, so two construction sites would be two authorities
        # over one register -- which is why ``compose_comparisons_service`` takes the already-built
        # ``differences`` and store instead of making its own. Before this the family existed only
        # in ``preview/runtime.py``, so every ``/scenario/*`` endpoint the shipped web client calls
        # fell through the middleware-less app to the lifecycle router and answered
        # ROUTE_NOT_FOUND on the deployment while passing in the preview.
        scenario_family = compose_scenario_services(
            activities=activity_repository,
            wbs=wbs_repository,
            relationships=relationship_repository,
            baselines=baseline_repository,
            baseline_activities=baseline_activity_repository,
            baseline_role_assignments=baseline_role_assignment_repository,
            lifecycle_api=lifecycle_api,
            policy=policy,
            transactions=transaction_manager,
            checkout_lease=checkout_lease,
            baseline_capture=baseline_capture_api,
            data_limits=data_limits_policy,
            id_lengths=id_lengths_policy,
            audit_recorder=central_audit_recorder,
            clock=None,
        )
        ai_comparisons_service = compose_comparisons_service(
            activities=activity_repository,
            wbs=wbs_repository,
            relationships=relationship_repository,
            lifecycle_api=lifecycle_api,
            audit_recorder=central_audit_recorder,
            clock=None,
            differences=None if scenario_family is None else scenario_family[1],
            runs=None if scenario_family is None else scenario_family[3],
        )
        ai_schedule_compare_dependencies = (
            ScheduleCompareDependencies(comparisons=ai_comparisons_service)
            if ai_comparisons_service is not None
            else None
        )
        # ``scenario.read_reflection`` answers from the same three service objects the dialog is
        # mounted with, which is the whole point of composing the family once above: the assistant
        # and the register cannot disagree about which difference run is the stored one, or about
        # a merge blocker. Read-only by construction -- the tool refuses a write-shaped payload
        # rather than ignoring it -- so the hosted engine gains the reflection reads the preview
        # already answers and no new write path. Imported here because the module resolves its
        # services through ``construction_pm.scenario_api``, which pulls in ``preview.storage``.
        ai_scenario_read_dependencies = None
        if scenario_family is not None:
            from ..ai_action_scenario_read_tools import ScenarioReadDependencies

            ai_scenario_read_dependencies = ScenarioReadDependencies(
                scenario_service=scenario_family[0],
                merge=scenario_family[2],
                difference=scenario_family[1],
            )
        # The write half of the same studio. ``scenario.simulate_impact`` creates a reflection
        # through the Scenario Service, applies the proposed changes to that copy, publishes a real
        # schedule snapshot and answers with the difference -- so it is the assistant's version of the
        # What-If dialog this branch just mounted, and it was absent here only because the registry
        # builds one tool per dependency handed and this call handed none. Every object below is the
        # one the deployment already routes through (one lifecycle, one snapshot publication, one
        # settings register, one calendar register), which is what makes the reflection the proposal
        # writes the same journal the merge dialog then offers to apply. The tool's own guard decides
        # the shape: activity repository, idempotency store and this manager must be the *same*
        # request connection, because a simulation whose calendar copy committed apart from its
        # activity writes would leave a half-changed reflection. The assignment service is built with
        # no manager for the same reason the ``calendar_assignment`` dependency states below -- the AI
        # runtime owns the execution transaction -- and it is approval-gated (``action="create"``,
        # ``requires_human_approval=True``), so nothing here executes without a decision record.
        ai_scenario_simulation_dependencies = None
        if scenario_family is not None:
            from ..ai_action_scenario_tools import ScenarioSimulationDependencies

            ai_scenario_simulation_dependencies = ScenarioSimulationDependencies(
                scenario_service=scenario_family[0],
                difference=scenario_family[1],
                lifecycle=lifecycle_api,
                publication_api=schedule_snapshot_publication_api,
                schedule_facts_provider=published_schedule_facts,
                activity_api=activity_api,
                calendar_api=P6CalendarAPI(
                    calendar_master_repository,
                    calendar_snapshot_repository,
                    calendar_exception_repository,
                    policy,
                    work_hours_repository=calendar_work_hours_repository,
                    transaction_manager=transaction_manager,
                ),
                settings_repository=schedule_settings_repository,
                relationship_api=P6RelationshipAPI(
                    relationship_repository,
                    policy,
                    activity_repository,
                    checkout_lease=checkout_lease,
                ),
                calendar_assignment=P6CalendarAssignmentAPI(
                    assignment_repository=calendar_assignment_repository,
                    calendar_repository=calendar_master_repository,
                    snapshot_repository=calendar_snapshot_repository,
                    activity_repository=activity_repository,
                    authorization_policy=policy,
                    transaction_manager=None,
                ),
            )
        # The durable scheduling run is the opposite case: it exists here and nowhere else, and it
        # is composed *inside* the lifecycle app below, against the provider that carries the
        # leveling recorder and the cost-input resolver. Rebuilding one on this side of the seam
        # would hand the assistant a weaker calculation authority than the operator's click gets,
        # so the app hands the very instance it mounts on ``/api/v1/schedule/projects/<id>/jobs``
        # back through this holder -- one object, one job register, one single-flight key.
        ai_scheduling_job_holder = SchedulingJobApiHolder()
        # Same ordering problem, same answer: the issue register is composed below, with the resource
        # master, the tracking-layout store and the user directory its reference checks need. The
        # holder is filled with that one instance, so ``issue.*`` and the browser's issues window
        # write through one API, one repository and one transaction owner.
        ai_issue_api_holder = IssueApiHolder()

        ai_action_runtime = AIActionRuntime(
            store=ai_action_store,
            permission_adapter=ai_permission_adapter,
            audit_sink=ai_action_store,
            tools=build_ai_action_tools(
                # No register in this call is ``None``. Each of them was at some point a
                # SQLite-only store whose constructor ran ``CREATE TABLE`` (or a ``PRAGMA``) on what
                # is the request-scoped proxy here, and whose statements bound ``?`` placeholders
                # psycopg2 cannot reach; the Postgres stores above hold the connection without
                # touching it and take their schema from migration steps 60, 61, 62 and 63, which is
                # what makes ``log_field_event``, ``draft_change_request``, ``procurement.bid_read``
                # and ``compliance.run_checks`` answer on the deployment as they do in preview.
                change_claims=change_claims_api,
                field_operations=field_operations_api,
                idempotency_store=ai_idempotency_store,
                transaction_manager=transaction_manager,
                # The two structure reads hydrate their authorization context from the
                # membership row, and this surface has the service that answers it.
                project_access=project_access,
                # Workstream A's twenty tools are operational here, not preview-only:
                # the same ids, the same FormBuilderAPI and the same project
                # membership the native assistant and the MCP connector read.
                form_tools=FormToolDependencies(
                    form_api=form_builder_api,
                    authorization_policy=policy,
                    project_access=project_access,
                ),
                report_intelligence=ReportToolDependencies(
                    report_api=report_api,
                    authorization_policy=policy,
                    project_access=project_access,
                ),
                # Wired, not stubbed: the register this capability writes had only a SQLite
                # implementation, whose constructor ran a ``PRAGMA`` and whose ``initialize`` ran DDL
                # plus a commit -- the CB-15 failure shape on the request proxy -- so the deployed
                # registry lacked ``compliance.rule_set`` and ``compliance.run_checks`` while preview
                # answered them. ``PostgresProjectCheckerRunStore`` over migration step 63 and the
                # dialect-rendered checker statements close both halves here.
                compliance=ai_compliance_dependencies,
                risks=ai_risk_dependencies,
                decisions=ai_decision_dependencies,
                coaching=ai_coaching_dependencies,
                # Wired, not stubbed: the three procurement capabilities read the canonical P0
                # record register, which used to have only a SQLite implementation whose
                # constructor runs ``executescript`` plus a commit -- the CB-15 failure shape on the
                # request proxy -- and whose ``backend_p0_records`` relation had no migration step.
                # ``PostgresBackendP0Repository`` over migration step 62 closes both, and the
                # currency side was already composed here through ``PostgresAdministrationStore``,
                # so ``procurement.bid_read`` now answers on the deployment from the same rows the
                # P0 boundary serves rather than from an invented RFQ.
                bids=ai_bid_dependencies,
                teams=ai_team_dependencies,
                documents=ai_document_dependencies,
                audit=ai_audit_dependencies,
                knowledge=ai_knowledge_dependencies,
                progress=ai_progress_dependencies,
                # The same object the window's routes serve from, built over the deployment's
                # Postgres scenario register: ``compose_comparisons_service`` above takes the
                # differences service and store the Scenario family already made, so the
                # assistant's ``schedule.compare`` and ``/api/projects/<id>/p6/comparisons`` read
                # and record one journal rather than two. Before that helper answered the engine
                # (and the family was composed only in the preview), this id was absent here and
                # present in Preview -- which is how a comparison could be listed but never opened.
                schedule_compare=ai_schedule_compare_dependencies,
                # The reflection reads, over the same family: absent here until the scenario store
                # was mounted, so the connector and the native assistant listed no
                # ``scenario.read_reflection`` on the deployment while Preview answered it.
                scenario_read=ai_scenario_read_dependencies,
                # The simulation over the very same family: ``scenario.simulate_impact`` was a
                # Preview-only tool id, so the hosted assistant could read a reflection and compare a
                # schedule but could not propose one, while the dialogs this branch mounted answer the
                # identical write through the product API.
                scenario_simulation=ai_scenario_simulation_dependencies,
                # Present here and absent on the preview and the connector, which compose no
                # durable register at all: they pass neither a scheduling-job repository nor a
                # runner, so ``SchedulingJobAPI`` does not exist to be handed over.
                schedule_calculate=ScheduleCalculateDependencies(
                    holder=ai_scheduling_job_holder
                ),
                # Mounted over the deployment's own Cost API, so ``cost.read`` answers from the rows
                # the ``/cost/*`` routes serve rather than from a second engine.
                cost=ai_cost_dependencies,
                expenses=ai_expense_dependencies,
                # The project issue register, late-bound through the holder the monitoring block fills
                # below. Seven ids appear on the connector and in the native assistant only because the
                # deployment's own ``P6IssueAPI`` is adopted there - nothing in this family writes an
                # issue row of its own.
                issues=IssueToolDependencies(
                    issue_api=ai_issue_api_holder,
                    authorization_policy=policy,
                    clock=lambda: datetime.now(timezone.utc),
                ),
                activity_api=activity_api,
                # ``workspace.read`` answers from the same canonical read model the browser's
                # control-room route serves (``workspace_read_service`` is composed at line 1465
                # of this function), including the early/late dates, float and criticality the
                # published schedule snapshot projects.
                workspace_read_service=workspace_read_service,
                activity_delete=ActivityDeleteDependencies(
                    activity_repository=activity_repository,
                    wbs_repository=wbs_repository,
                    store=ActivityOperationStore(connection, placeholder="%s"),
                    authorization_policy=policy,
                    checkout_lease=checkout_lease,
                ),
                relationship_api=P6RelationshipAPI(
                    relationship_repository,
                    policy,
                    activity_repository,
                    checkout_lease=checkout_lease,
                ),
                baseline_capture_api=baseline_capture_api,
                resource_assignment=ResourceAssignmentDependencies(
                    activity_repository=activity_repository,
                    assignment_repository=resource_assignment_repository,
                    period_service=resource_period_service,
                    resource_repository=resource_repository,
                    authorization_policy=policy,
                ),
                calendar_assignment=P6CalendarAssignmentAPI(
                    assignment_repository=calendar_assignment_repository,
                    calendar_repository=calendar_master_repository,
                    snapshot_repository=calendar_snapshot_repository,
                    activity_repository=activity_repository,
                    authorization_policy=policy,
                    # The AI runtime owns the execution transaction; the
                    # assignment repository commits only outside one.
                    transaction_manager=None,
                ),
                earned_value_read=EarnedValueReadDependencies(
                    earned_value_read_api=earned_value_read_api,
                    baseline_repository=baseline_repository,
                    baseline_activity_repository=baseline_activity_repository,
                ),
                schedule_facts=published_schedule_facts,
                baseline_variance=BaselineVarianceReadDependencies(
                    baseline_update_api=p6_baseline_update_api,
                    baseline_repository=baseline_repository,
                    baseline_activity_repository=baseline_activity_repository,
                ),
                wbs_read=WBSReadDependencies(wbs_api=wbs_api),
                resource_capacity_read=ResourceCapacityReadDependencies(
                    capacity_read_api=P6ResourceCapacityReadAPI(
                        resource_capacity_service, policy
                    ),
                ),
                resource_leveling_read=ResourceLevelingReadDependencies(
                    leveling_log_service=LevelingLogService(
                        store=PostgresLevelingLogStore(connection),
                        clock=lambda: datetime.now(timezone.utc),
                    ),
                ),
                data_date_read=DataDateReadDependencies(
                    schedule_publication_api=schedule_snapshot_publication_api,
                ),
                data_date_update=DataDateUpdateDependencies(
                    schedule_publication_api=schedule_snapshot_publication_api,
                ),
                calendar_read=CalendarReadDependencies(
                    calendar_api=P6CalendarAPI(
                        calendar_master_repository,
                        calendar_snapshot_repository,
                        calendar_exception_repository,
                        policy,
                        work_hours_repository=calendar_work_hours_repository,
                        transaction_manager=transaction_manager,
                    ),
                ),
                calendar_working_days_update=CalendarWorkingDaysUpdateDependencies(
                    calendar_api=P6CalendarAPI(
                        calendar_master_repository,
                        calendar_snapshot_repository,
                        calendar_exception_repository,
                        policy,
                        work_hours_repository=calendar_work_hours_repository,
                        transaction_manager=transaction_manager,
                    ),
                ),
                global_change_read=GlobalChangeReadDependencies(
                    service=global_change_service,
                ),
                global_change_execute=GlobalChangeExecuteDependencies(
                    service=global_change_service,
                ),
                management_report=ManagementReportDependencies(
                    earned_value_read_api=earned_value_read_api,
                    wbs_api=wbs_api,
                    capacity_read_api=P6ResourceCapacityReadAPI(
                        resource_capacity_service, policy
                    ),
                    leveling_log_service=LevelingLogService(
                        store=PostgresLevelingLogStore(connection),
                        clock=lambda: datetime.now(timezone.utc),
                    ),
                    baseline_repository=baseline_repository,
                    baseline_activity_repository=baseline_activity_repository,
                    baseline_update_api=p6_baseline_update_api,
                ),
            )
            + qoder_agent_tools,
            clock=lambda: datetime.now(timezone.utc),
            transaction_manager=transaction_manager,
            approval_policy=AIActionApprovalPolicy(
                allow_self_approval=not _env_flag("CUBI_AI_REQUIRE_DISTINCT_APPROVER")
            ),
        )

        # The MCP connector and the native assistant read one tool set through one
        # Gateway: the contracts come from the same AIActionRuntime definitions, the
        # permission decision is the Engineering authorizer over the same membership
        # rows, and the audit trail is the ``ai_gateway_audit_event`` table that
        # migration step 45 creates. A second registry, an allow-all authorizer or an
        # in-memory sink would make the connector a parallel access path, which is
        # exactly what the mission forbids.
        capability_registry = CapabilityRegistry()
        hosted_write_gate = HostedWriteApprovalGate(runtime=ai_action_runtime)
        register_tools_as_capabilities(
            capability_registry,
            tuple(
                tool
                for tool in ai_action_runtime.tools.values()
                if tool.tool_name not in QODER_AGENT_TOOL_NAMES
            ),
            # The same runtime the browser's assistant drives, so a connector write is a proposal
            # in ``ai_action_proposals`` that a human approved through
            # ``PostgresAIPermissionAdapter`` and the distinct-approver policy above - not a
            # mutation the OAuth caller performed on its own authority. The connector gains a
            # caller; it does not gain a second approval engine or a weaker grant.
            approval_gate=hosted_write_gate,
        )
        # The reverse direction is registered separately so it stays internal-only:
        # a Qoder connector must not be able to ask CUBI to drive a Qoder agent.
        register_qoder_agent_capabilities(
            capability_registry, client=qoder_agent_client, approval_gate=hosted_write_gate
        )
        gateway_store = PostgresAIGatewayStore(connection)
        mcp_gateway = UniversalCapabilityGateway(
            capability_registry,
            authorizer=EngineeringGatewayAuthorizer(
                policy=policy, grants=project_access
            ),
            audit_sink=gateway_store,
            # Side-effect contracts are refused without a durable journal, so a write
            # tool would be discoverable and uninvokable. The journal is the same
            # ``ai_gateway_*`` family step 45 creates, not a second store.
            invocation_journal=gateway_store,
        )
        risk_api = RiskAPI(
            RiskApplicationService(risk_store, policy, transaction_manager)
        )
        # Project exchange (dataset catalogue, CSV/xlsx export and validated
        # import) is a persisted product surface, not a preview-only adapter.
        # Its datasets are the same canonical registers the rest of this graph
        # writes, so an export is a stored query and an import round-trips
        # through the identical application services. Without this API the
        # router answers ROUTE_NOT_FOUND for every /exchange route.
        exchange_api = ExchangeAPI(
            ExchangeService(
                PostgresExchangeStore(connection),
                activity_repository,
                resource_repository,
                resource_api,
                risk_store,
                policy,
                wbs_repository=wbs_repository,
                activity_api=activity_api,
                wbs_api=wbs_api,
                assignment_service=resource_assignment_service,
                expense_service=expense_service,
                transaction_manager=transaction_manager,
                calendar_api=P6CalendarAPI(
                    calendar_master_repository,
                    calendar_snapshot_repository,
                    calendar_exception_repository,
                    policy,
                    work_hours_repository=calendar_work_hours_repository,
                    transaction_manager=transaction_manager,
                ),
                relationship_api=P6RelationshipAPI(
                    relationship_repository,
                    policy,
                    activity_repository,
                    checkout_lease=checkout_lease,
                ),
                constraint_api=P6ConstraintAPI(
                    constraint_repository,
                    policy,
                    activity_repository,
                    checkout_lease=checkout_lease,
                ),
                code_api=p6_code_api,
                code_assignment_api=p6_code_assignment_api,
                udf_definition_service=udf_service,
                udf_value_service=udf_value_service,
                baseline_api=p6_baseline_api,
                baseline_activity_repository=baseline_activity_repository,
                role_repository=role_repository,
            )
        )
        # Project Administration (preferences, dictionary, audit and the
        # permission matrix) is a product surface. Without this kwarg the admin
        # branch stays disabled and every /administration route answers
        # ROUTE_NOT_FOUND; the tables come from migration step 27.
        # Security profiles ride the same API and the same connection; their
        # tables come from migration step 31 and a tenant's starter profiles are
        # seeded on first read (G57530-01 p. 58: profiles are application-wide).
        administration_security = SecurityProfileService(
            SecurityProfileStore(connection, dialect="postgres")
        )
        user_directory_store = UserDirectoryStore(connection, dialect="postgres")
        administration_api = AdministrationAPI(
            AdministrationApplicationService(
                administration_store, policy, transaction_manager
            ),
            security_profiles=administration_security,
            # Admin > Users edits the same ``identity_users`` rows the login path
            # authenticates against; its extra columns come from migration step 33.
            user_directory=UserDirectoryService(
                user_directory_store,
                administration_security,
            ),
            # Project Access rows live in ``project_lifecycle_memberships``, the
            # same table the project list and project-open gate read, so an
            # assignment made in the Users dialog takes effect immediately.
            project_membership=PostgresProjectRepository(connection),
            free_form_store=free_form_store,
        )

        # Central audit: one append-only register for project, activity and
        # baseline mutations, written best-effort beside the durable change and
        # read through GET /api/projects/{id}/audit (project scope) or
        # GET /api/audit (tenant-wide, platform owner). The table is created by
        # migration step 30. (The store, API and recorder are built above,
        # before the assistant tools that also read the API.)
        # The financial-period register is a product surface in its own right:
        # the Administration window lists and creates periods and the profile
        # Earned Value series measures against them. One repository instance
        # backs both so the register and the series read exactly the same rows.
        # Without this API the router answers ROUTE_NOT_FOUND for the register.
        financial_period_repository = PostgresP6FinancialPeriodRepository(
            connection
        )
        p6_financial_period_api = P6FinancialPeriodAPI(
            P6FinancialPeriodApplicationService(
                financial_period_repository, transaction_manager
            ),
            policy,
        )
        # Admin, Financial Period Calendars (Help printed p.21) and the Ch.14
        # Assign Financial Period Calendars dialog. Without this kwarg every
        # /p6/financial-period-calendar* route answers ROUTE_NOT_FOUND in the
        # deployed app even though the Administration window shows the tab, and
        # printed p.24 gates the register by a named global privilege, so the
        # security-profile service the Admin > Users window writes through has to
        # answer that question here rather than the coarse role alone.
        p6_financial_period_calendar_api = P6FinancialPeriodCalendarAPI(
            P6FinancialPeriodCalendarApplicationService(
                PostgresP6FinancialPeriodCalendarRepository(connection),
                transaction_manager,
            ),
            policy,
            lambda context, key: administration_api.security_write_allowed(
                Actor(context.user_id, context.tenant_id, frozenset(context.roles)), key
            ),
        )
        earned_value_period_api = P6EarnedValuePeriodSeriesAPI(
            P6EarnedValuePeriodSeriesService(
                earned_value=earned_value_service,
                periods=financial_period_repository,
                actuals=activity_period_actuals,
            ),
            policy,
        )
        # Threshold definitions, audit and monitoring over the same durable
        # database. The issue writer shares the monitor's transaction (no
        # nested manager) so a raised issue and its run commit atomically.
        issue_repository = PostgresP6IssueRepository(connection)
        threshold_store = PostgresThresholdStore(connection)
        # The issue register answers Help's two issue assignments ("Assign a tracking layout to
        # an issue", "Assign an issue to a resource", printed Page 44 of 79) with references, so
        # the write boundary is given the two dictionaries that decide whether a reference means
        # anything here. Both relations are already durable: the resource master arrives with the
        # reference-engineering step and the layout register with migrations step 49. The Users
        # directory is handed over too, because Help's Notify Issue dialog reads each recipient's
        # email address and responsibility from it (printed Page 106 of 187).
        issue_api = P6IssueAPI(
            issue_repository,
            policy,
            resource_repository=resource_repository,
            tracking_layout_store=PostgresTrackingLayoutStore(connection),
            user_directory=user_directory_store,
        )
        # The catalog built above holds this exact instance, so an assistant write and the window's
        # POST share one register, one set of reference dictionaries and one journal. A second adopt
        # with a different object raises rather than silently splitting the authority.
        ai_issue_api_holder.adopt(issue_api)
        # Closing and reopening a project is a durable, audited lifecycle
        # operation with its own revision and append-only event log. It is
        # separate from the V26 status field and gateable only on stored
        # issue facts, so it cannot be faked from presentation state.
        closeout_api = ProjectCloseoutAPI(
            ProjectCloseoutService(
                PostgresProjectCloseoutStore(connection),
                issue_repository,
                policy,
                transaction_manager,
            )
        )

        def _threshold_issue_writer(issue, *, context, occurred_at):
            issue_api.create(issue, auth_context=context, occurred_at=occurred_at)
            return issue.issue_id

        def _threshold_issue_deleter(tenant_id, project_id, issue_id, *, context, occurred_at):
            # Same cascade as the preview runtime: inside the threshold delete's
            # PROJECT_WRITE check, resolve then delete at the record's revision.
            scope = BackendScope(tenant_id, project_id, 0)
            current = issue_repository.get(scope, issue_id)
            if current is None:
                return False
            issue_repository.delete(
                scope,
                issue_id,
                expected_revision=current.record_revision,
                actor_id=context.user_id,
                occurred_at=occurred_at,
            )
            return True

        threshold_api = ThresholdAPI(
            ThresholdApplicationService(
                threshold_store,
                policy,
                transaction_manager,
                # The budget register and the canonical expense register are
                # both durable here, so budget_balance and expense_actual_total
                # read the rows the APIs write instead of failing closed on a
                # preview-only store.
                ProjectMetricReader(issue_repository, cost_store, budget_store),
                _threshold_issue_writer,
                _threshold_issue_deleter,
            )
        )
        # Calendar masters, snapshots, work hours and exceptions are durable,
        # and the evaluator reads them through this registry. Without it the
        # schedule query could only answer 503 and no float could exist.
        calendar_api = P6CalendarAPI(
            calendar_master_repository,
            calendar_snapshot_repository,
            calendar_exception_repository,
            policy,
            work_hours_repository=calendar_work_hours_repository,
            transaction_manager=transaction_manager,
        )
        calendar_read_api = P6CalendarReadAPI(
            calendar_master_repository, calendar_snapshot_repository, policy
        )
        calendar_day_facts_api = P6CalendarDayFactsAPI(
            calendar_master_repository,
            calendar_snapshot_repository,
            calendar_exception_repository,
            calendar_work_hours_repository,
            policy,
        )
        # §9: CUBI is the identity and authorization authority for the Qoder
        # connection. The grant relations come from migration step 49, never from
        # this composition (a DDL call here breaks boot on the request proxy). The
        # issuer is the deployment's own public origin, which is why the metadata
        # document has to be served at that origin's root rather than under /api.
        oauth_service = OAuthAuthorizationService(
            PostgresOAuthStore(connection),
            self.identity,
            issuer=self.settings.public_origin,
        )
        # Which project a connector grant selected is a fact about the grant, not about the request
        # that named it, so it is read from the same relation every instance serves from. Constructed
        # here, never created: the relation comes from the migration registry, and a DDL call on this
        # path breaks boot behind the request proxy.
        mcp_project_selection = PostgresMCPProjectSelectionStore(connection)
        # File > Backup / Restore (G57535-02 ch. 15) captures versioned snapshots and
        # records each restore run. The store is the deployment twin of the preview's;
        # its relations arrive with migration step 86, so no DDL runs on this connection.
        backup_api = BackupAPI(
            BackupService(
                PostgresBackupStore(connection),
                activity_repository,
                wbs_repository,
                relationship_repository,
                resource_api,
                layout_repository,
                policy,
                transaction_manager,
            )
        )
        self.api_app = build_project_lifecycle_wsgi_app(
            lifecycle_api=lifecycle_api,
            # Mission 83419 WP-A: durable AI usage accounting on this very
            # connection — the ai_usage_ledger relation is created by
            # migration step 75, constructed here, never DDL'd at boot.
            ai_usage_ledger=PostgresUsageLedger(connection),
            # One Comparisons service for both surfaces: this mount and the assistant tool
            # above read the same run register, so a compared run is a listed run.
            comparisons_service=ai_comparisons_service,
            snapshot_repository=snapshot_repository,
            calendar_registry_factory=calendar_registry_factory,
            schedule_snapshot_publication_api=schedule_snapshot_publication_api,
            calculation_context_repository=calculation_context_repository,
            authorization_policy=policy,
            activity_master_repository=activity_repository,
            activity_operation_api=activity_operation_api,
            activity_progress_history_repository=progress_history_repository,
            activity_progress_transaction_manager=transaction_manager,
            wbs_master_repository=wbs_repository,
            # The assistant's tracking tool is mounted on this same object.
            tracking_read_api=ai_tracking_api,
            relationship_master_repository=relationship_repository,
            checkout_lease=checkout_lease,
            workspace_read_v2_service=workspace_read_service,
            p6_field_registry_api=P6FieldRegistryAPI(
                field_service=field_service,
                udf_service=udf_service,
                authorization_policy=policy,
            ),
            # UDF values are typed activity-level facts validated against the
            # stored definition. Without this kwarg every /p6/udf-values route
            # answers ROUTE_NOT_FOUND even though the Postgres repository,
            # application service and API all exist.
            p6_udf_value_api=p6_udf_value_api,
            # Activity codes and code assignments are persisted product
            # surfaces. Without these kwargs every /p6/codes and
            # /p6/code-assignments route answers ROUTE_NOT_FOUND.
            p6_code_api=p6_code_api,
            p6_code_assignment_api=p6_code_assignment_api,
            # Activity steps are read-only persisted facts (Help G57535-02
            # Ch. 6). Without this kwarg the activity steps route answers
            # ROUTE_NOT_FOUND even though the Postgres repository exists.
            p6_activity_step_api=p6_activity_step_api,
            # Calendar usage reports which activities, relationships,
            # resources and resource assignments reference one calendar
            # version. Without this kwarg the calendar uses route answers
            # ROUTE_NOT_FOUND even though all Postgres repositories exist.
            p6_calendar_usage_api=p6_calendar_usage_api,
            # Interchange import/export (Help G57535-02 documents XER/XML/MPX
            # formats). Without this kwarg the interchange routes answer
            # ROUTE_NOT_FOUND even though the Postgres repository exists.
            p6_interchange_api=p6_interchange_api,
            # The formula editor validates against the shared authority and
            # reads/writes persisted columns; both routers stay unreachable in
            # production without these two kwargs.
            p6_formula_authority_api=P6FormulaAuthorityAPI(
                field_service, policy, formula_column_service
            ),
            p6_formula_column_api=P6FormulaColumnAPI(
                formula_column_service, policy
            ),
            p6_cost_account_api=P6CostAccountAPI(
                P6CostAccountApplicationService(
                    cost_account_repository, transaction_manager
                ),
                policy,
                checkout_lease=checkout_lease,
                id_lengths=id_lengths_policy,
                data_limits=data_limits_policy,
            ),
            p6_obs_node_api=P6OBSNodeAPI(
                obs_node_service, policy, data_limits=data_limits_policy
            ),
            p6_calendar_api=calendar_api,
            p6_calendar_read_api=calendar_read_api,
            p6_calendar_day_facts_api=calendar_day_facts_api,
            # The Roles window (Help G57535-02 pp. 182-186) is a first-class
            # production surface: without these kwargs every /p6/roles route
            # answers ROUTE_NOT_FOUND even though the handler, repository and
            # API exist and the preview runtime already mounts them.
            p6_role_api=p6_role_api,
            p6_role_details_api=p6_role_details_api,
            # Resources and Activity Resource Assignments are first-class
            # production surfaces: without these kwargs the router answers
            # ROUTE_NOT_FOUND and the workspace cannot persist or read work
            # demand. The same assignment repositories feed the composer above.
            p6_resource_api=resource_api,
            resource_read_api=resource_read_api,
            resource_write_api=resource_write_api,
            # The Resource Explorer pane (Help G57535-02 Ch. 8, printed pp. 12,
            # 16 and 17 of 31) is composed by the builder itself from these
            # stores (production_composition.py:970-989), so the deployment does
            # not pass an explorer API. What it must pass is the tracking data:
            # without them resource_explorer_api stays None, the router guard in
            # project_lifecycle_routes.py:4400 skips the branch, and the deployed
            # app answers ROUTE_NOT_FOUND for /p6/tracking/resource-explorer while
            # the same build serves the tracking page. Same Postgres repositories
            # the Resources and Roles windows already read.
            tracking_resource_repository=resource_repository,
            tracking_resource_assignment_repository=resource_assignment_repository,
            tracking_resource_period_repository=resource_period_repository,
            tracking_role_repository=role_repository,
            tracking_role_dictionary_repository=role_dictionary_repository,
            tracking_resource_security=resource_security,
            p6_resource_spread_api=P6ResourceSpreadAPI(
                resource_spread_service, policy
            ),
            p6_resource_capacity_read_api=P6ResourceCapacityReadAPI(
                resource_capacity_service, policy
            ),
            p6_resource_capacity_write_api=P6ResourceCapacityWriteAPI(
                resource_capacity_service, policy
            ),
            p6_resource_rate_read_api=P6ResourceRateReadAPI(
                resource_rate_service, policy
            ),
            p6_resource_rate_write_api=P6ResourceRateWriteAPI(
                resource_rate_service, policy
            ),
            # The persisted leveling resolver reads assignments through the
            # read API and capacity/calendar facts through these exact
            # repositories, so leveling recomputes from durable rows.
            resource_calendar_master_repository=calendar_master_repository,
            resource_calendar_snapshot_repository=calendar_snapshot_repository,
            resource_calendar_exception_repository=calendar_exception_repository,
            resource_calendar_work_hours_repository=calendar_work_hours_repository,
            # The Time Periods tab reaches the resolver this composition
            # builds itself, so Schedule Query replays under the stored mode
            # (G57530-01 §4 p. 39).
            time_periods_policy=time_periods_policy,
            # The General tab's Starting Day of Week reaches the two week-bucketed
            # reads this composition builds (tracking bar chart/profile, Resource
            # Explorer periods), so a saved day groups the same week in the served
            # payload as in the summarizer's spreads (G57535-02 ch. 12 printed p. 5,
            # ch. 14 printed p. 72).
            general_settings_policy=general_settings_policy,
            # Without these the composition builds its activity and WBS master APIs on
            # ``limits_or_defaults``: the tabs' widest length, not the saved maximum.
            id_lengths_policy=id_lengths_policy,
            data_limits_policy=data_limits_policy,
            # Built above for the assistant's constraint tools; mounting it is what makes the
            # activity dialog's Constraints table reachable on the hosted engine.
            constraint_master_repository=constraint_repository,
            # The backup dialog's create/list/restore doors, mounted beside the
            # constraint table so the section answers on the deployment too.
            backup_api=backup_api,
            # Same seam for the deployed schedule: without it a DATE_BASED run that
            # asks for cost recalculation is refused instead of recalculated.
            cost_inputs_resolver=cost_inputs_resolver,
            p6_layout_definition_api=P6LayoutDefinitionAPI(layout_repository, policy),
            risk_api=risk_api,
            threshold_api=threshold_api,
            # Issues are the durable backbone of monitoring and project
            # control; the API is built above, so it must reach the router or
            # /p6/issues stays unreachable (ROUTE_NOT_FOUND) in production.
            p6_issue_api=issue_api,
            document_api=document_api,
            # TOOLS-003: Tools > Launching External Applications is a stored dictionary in
            # a deployment too, not only in the preview. The relation comes from migration
            # step 53, and the entitlement answer comes from the same profile service the
            # Admin > Users window writes through, so the two Ch.14 boxes ("Administer
            # Global External Applications", p.485, and "Administer Project External
            # Applications", p.489) decide which half an account may edit.
            external_application_api=ExternalApplicationAPI(
                ExternalApplicationService(
                    PostgresExternalApplicationStore(connection),
                    policy,
                    transaction_manager,
                    privilege_granted=lambda context, key: (
                        administration_api.security_write_allowed(
                            Actor(context.user_id, context.tenant_id, frozenset(context.roles)), key
                        )
                    ),
                )
            ),
            form_builder_api=form_builder_api,
            # Baselines and Schedule Variance are product surfaces, not test
            # fixtures: capture writes immutable rows from published facts and
            # the read APIs serve those same rows.
            p6_baseline_api=p6_baseline_api,
            p6_baseline_activity_api=p6_baseline_activity_api,
            p6_baseline_capture_api=baseline_capture_api,
            p6_baseline_delete_api=p6_baseline_delete_api,
            p6_relationship_lag_api=p6_relationship_lag_api,
            # Summarize's Project Baseline field can name the current project, and that option has to
            # resolve through the same capture-backed authority as Convert, so a deployed account sees
            # today's budget in both dialogs rather than two readers that can disagree.
            p6_baseline_current_source=baseline_current_source,
            # Maintain Baselines (Assign dialog, summary roles and history) and
            # the Baseline Update workbook are stored product surfaces; mounted
            # in the preview runtime only, they answered ROUTE_NOT_FOUND in the
            # deployed app for an account holding the named privileges.
            p6_baseline_assignment_api=p6_baseline_assignment_api,
            p6_baseline_conversion_api=p6_baseline_conversion_api,
            p6_baseline_update_api=p6_baseline_update_api,
            p6_expense_api=p6_expense_api,
            budget_api=budget_api,
            # Stored reports and their schedules, plus the earned-value
            # measurement over the captured baseline. Without these kwargs the
            # report branch is disabled and both routes answer ROUTE_NOT_FOUND.
            report_api=report_api,
            closeout_api=closeout_api,
            administration_api=administration_api,
            # Central audit reads and best-effort writes for project, activity
            # and baseline mutations.
            central_audit_api=central_audit_api,
            central_audit_recorder=central_audit_recorder,
            p6_earned_value_read_api=earned_value_read_api,
            p6_earned_value_period_api=earned_value_period_api,
            # Period actuals written from the Activities/Progress surface are
            # the same facts Earned Value measures; without this kwarg the
            # /p6/activity-period-actuals routes answer ROUTE_NOT_FOUND.
            p6_activity_period_actual_api=p6_activity_period_actual_api,
            # PRO-002 supplies its stores here too. The register mounts only on a
            # SQLite connection today (the write transaction is issued on it), so a
            # Postgres deployment answers 404 for /p6/apply-actuals until that
            # transaction path is taken through the deployment's transaction manager.
            p6_activity_period_actual_repository=activity_period_actuals,
            p6_financial_period_repository=financial_period_repository,
            project_schedule_settings_repository=schedule_settings_repository,
            # The Administration window's Periods tab and the profile Earned
            # Value series share the persistent period register; the same
            # repository backs both APIs above.
            p6_financial_period_api=p6_financial_period_api,
            # The calendar register of the same dialog box, including the project
            # assignment Ch.14 writes.
            p6_financial_period_calendar_api=p6_financial_period_calendar_api,
            # The editable Cost surface and the cash-flow projection read the
            # same canonical expense register as Earned Value. Without these
            # kwargs every /cost/* route answers ROUTE_NOT_FOUND in production.
            cost_api=cost_api,
            p6_cash_flow_api=cash_flow_api,
            exchange_api=exchange_api,
            # Durable rescheduling: submit/status/result/cancel plus a
            # token-guarded worker that runs the one shared scheduling engine.
            scheduling_job_repository=scheduling_job_repository,
            # The instance built from that repository is handed back to the holder above, so the
            # assistant's ``schedule.calculate`` and these routes queue and read the same register.
            scheduling_job_api_sink=ai_scheduling_job_holder.adopt,
            # Inline is required here: every repository is bound to the
            # request-scoped PostgreSQL connection, so the worker must execute
            # on the request thread instead of a spawned thread with no
            # connection context. Leases, CAS and the single-flight index still
            # prevent two workers from running the same job.
            scheduling_execution_mode="inline",
            scheduling_worker_token=self.settings.scheduling_worker_token,
            ai_action_runtime=ai_action_runtime,
            # The authorization server family mounts additively beside the lifecycle
            # router and answers only /api/oauth/* and the RFC 8414 metadata path.
            identity_service=self.identity,
            oauth_service=oauth_service,
            # Qoder Cloud Agents can only sync a Streamable-HTTP connector authorized
            # with the user's own account, so the hosted MCP surface belongs beside the
            # OAuth families that authorize it - not beside the stdio connector, which
            # the desktop plugin launches and Cloud cannot see.
            mcp_gateway=mcp_gateway,
            mcp_project_access=project_access,
            # The same repository the project window lists from, so a hosted connector session is
            # resolved against real membership rows instead of discovering an empty catalog.
            mcp_project_reader=project_repository,
            # Same grant, same answer, whichever instance the router reaches: the selection is read
            # from the relation above rather than from a dictionary one process owns.
            mcp_project_selection=mcp_project_selection,
            environment={},
            operational_endpoints=False,
        )
        # Knowledge and the deterministic assistant read the same durable
        # database: the services composed above carry the store that joins the
        # request connection, whose schema was applied by the migration registry,
        # so this mount and the assistant tools cannot answer from two corpora.
        self.api_app = build_knowledge_runtime(
            self.api_app,
            policy=policy,
            lifecycle_api=lifecycle_api,
            clock=lambda: datetime.now(timezone.utc),
            services=knowledge_services,
        ).app
        self.api_app = GlobalAdministrationHttpMiddleware(
            self.api_app,
            GlobalAdministrationService(
                PostgresGlobalAdministrationStore(connection), self.identity
            ),
        )
        self.api_app = EnterpriseTaskHttpMiddleware(
            self.api_app,
            EnterpriseTaskApplicationService(
                # The object the coordination tools read, not a second adapter over the same table.
                task_repository,
                lifecycle_api,
            ),
        )
        workbench_settings = schedule_settings_repository

        def _workbench_data_date(tenant_id: str, project_id: str, revision: int):
            settings = workbench_settings.get(
                BackendScope(tenant_id, project_id, revision)
            )
            return None if settings is None else settings.schedule_options.data_date

        self.api_app = AIWorkbenchHttpMiddleware(
            self.api_app,
            lifecycle_api=lifecycle_api,
            clock=lambda: datetime.now(timezone.utc),
            data_date_provider=_workbench_data_date,
            capabilities=WorkbenchCapabilities(
                proposal_execution=True,
                # ``ai_workbench/studios.py`` makes this flag the record of what the runtime
                # actually composed: a deployment that mounts ``ScenarioHttpMiddleware`` may not
                # advertise a blocked What-If studio, and one whose family refused may not
                # advertise a live one. Read from the same object the mount is guarded by.
                scenario_service=scenario_family is not None,
            ),
        )
        # The reflection dialogs: Create Reflection with its Copy Baselines sheet (Help
        # G57535-02 printed p.19-20 of 61) and Merge Reflection into Source Project behind the
        # Preview Changes to Project dialog (printed p.112-114 of 187, p.21-22 of 61), plus the
        # Projects register's read-only Source Project column over /api/scenario/source-links
        # (printed p.24 of 61). Mounted only when the family composed above exists, so a
        # deployment that cannot back the journal keeps answering ROUTE_NOT_FOUND for it instead
        # of serving a dialog whose merge writes nothing. The middleware owns only its own paths
        # and resolves the session from the same cp_session cookie the rest of the product uses;
        # no privilege, checkout or selection rule lives here (DEC-010).
        # Imported here for the same reason the preview runtime imports it there:
        # ``scenario_routes`` pulls ``scenario_api``, which resolves its clock through
        # ``construction_pm.preview.storage`` -- a module-level import would make this
        # deployment module unimportable in that order.
        if scenario_family is not None:
            from construction_pm.http.scenario_routes import ScenarioHttpMiddleware

            self.api_app = ScenarioHttpMiddleware(
                self.api_app,
                scenarios=scenario_family[0],
                merge=scenario_family[2],
                lifecycle_api=lifecycle_api,
            )
        self.web_app = ProductionWebApp(
            api_app=self.api_app,
            identity=self.identity,
            site=StaticSite(self.settings.static_root),
            public_origin=self.settings.public_origin,
            secure_cookies=self.settings.secure_cookies,
            ip_secret=self.settings.session_secret,
            readiness=self._readiness,
            oauth_enabled=True,
            # Help ch.2 printed page 84 ties the self-service rule to Admin
            # Preferences > Password Policy, so the account's own change is judged
            # by the same checkbox the Administration window writes, live over the
            # preferences row that window reads. An account-level change has no
            # project in scope, so the tenant's own row is consulted; a missing row
            # is Help's marked default, which the web layer also falls back to.
            password_policy=lambda tenant_id: bool(
                administration_store.read_preferences(tenant_id, "").password_policy_enabled
            ),
        )

    def _initialize(self) -> None:
        if self._initialized:
            return
        with self._init_lock:
            if self._initialized:
                return
            connection = self.pool.acquire()
            try:
                report = initialize_production_schema(connection)
                # Commit schema DDL before the pool releases and rolls back the connection.
                connection.commit()
                reference_tenant = os.environ.get("CUBI_REFERENCE_TENANT", "").strip()
                if reference_tenant:
                    # Register the frozen reference projects as durable shared
                    # tenant data. The importer is idempotent and serialized by
                    # a transaction-scoped advisory lock, so warm instances
                    # racing the first request cannot double-import.
                    from ..importing.reference_postgres import (
                        ensure_reference_projects_postgres,
                    )

                    ensure_reference_projects_postgres(
                        connection,
                        tenant_id=reference_tenant,
                        initialize_schema=False,
                    )
            except Exception as error:
                self.pool.release(connection, healthy=False)
                print(
                    "cubi: database initialization failed "
                    f"({type(error).__name__}:"
                    f"{getattr(error, 'code', '') or getattr(error, 'sqlstate', '')})",
                    file=sys.stderr,
                )
                raise
            self.pool.release(connection, healthy=True)
            self.migration_report = report
            if report.drift is not None:
                # Structured, secret-free: versions, checksums and counts only.
                print(
                    "cubi: schema drift "
                    + json.dumps(report.drift, sort_keys=True, default=str),
                    file=sys.stderr,
                )
            self._initialized = True

    def _pool_counters(self) -> dict[str, int]:
        """Connection-pool pressure, as four integers and nothing else.

        During 08:32-08:37Z the only sign of a connection ceiling was a runtime log
        line, and Vercel's hobby retention drops those within ~40 minutes, so the
        window could be counted afterwards but never attributed. Readiness answers
        while requests fail, and it is polled from outside, so ``live`` pinned at
        ``max`` with ``idle=0`` becomes the ceiling signature - and a small
        ``live`` with failures points at reaped sockets instead. No DSN, host, user
        or query ever joins this payload.
        """

        try:
            return self.pool.stats()
        except Exception:  # pragma: no cover - diagnostics never mask readiness
            return {}

    def _schema_facts(self) -> dict[str, object]:
        """What the last boot recorded, or four nulls when there was no boot to record.

        Every readiness path answers this mapping, including the three that fail before a
        probe can run. A witness that has to guess whether an absent ``schema`` key means
        "no information yet" or "this branch never emits one" cannot tell a cold instance
        from a broken one, and it is exactly the read that has to survive both.

        ``migration`` is the registry's own outcome summary: which steps this build applied,
        which failed and with which SQLSTATE signature, which objects each failing step named and
        whether they are in the schema now, and whether the recorded ledger head still reaches the
        registry it carries. Fail-isolation keeps a single failing step
        from taking readiness down, so without these numbers a boot that could not create a
        relation served traffic and looked healthy - the shape of the #2439 regression, whose
        only trace was a log line that Vercel retention drops in ~40 minutes.
        """

        report = getattr(self, "migration_report", None)
        if report is None:
            return {"version": None, "tables": None, "drift": None, "migration": None}
        try:
            migration = report.outcomes()
        except Exception:  # pragma: no cover - a summary never masks readiness
            migration = None
        return {
            "version": report.ledger_version,
            "tables": report.table_count,
            "drift": report.drift,
            "migration": migration,
        }

    def _readiness(self) -> dict[str, object]:
        # A successful TCP/SELECT 1 probe is not sufficient readiness for this
        # application: its API repositories depend on the versioned production
        # schema. Health probes bypass the normal request wrapper, so initialize
        # the additive migration registry here before reporting ready.
        try:
            self._initialize()
        except Exception as error:  # noqa: BLE001 - health boundary must fail closed
            print(
                f"cubi: readiness initialization failed "
                f"({type(error).__name__}) signature={_error_signature(error)}",
                file=sys.stderr,
            )
            return {
                "status": "not_ready",
                "components": [{"name": "database", "healthy": False}],
                "schema": self._schema_facts(),
                "pool": self._pool_counters(),
            }
        try:
            connection = self.pool.acquire()
        except Exception as error:
            # Silent not_ready made the 08:32-08:37Z window unattributable from
            # the logs: readiness was failing for the same connection reason as
            # the API, and nothing said so. The counters go out in the body as
            # well, because retention drops the log line long after the outage.
            counters = self._pool_counters()
            print(
                f"cubi: readiness acquire failed "
                f"({type(error).__name__}) signature={_error_signature(error)} "
                f"stats={counters}",
                file=sys.stderr,
            )
            return {
                "status": "not_ready",
                "components": [{"name": "database", "healthy": False}],
                "schema": self._schema_facts(),
                "pool": counters,
            }
        try:
            row = connection.execute("SELECT 1").fetchone()
            connection.rollback()
            healthy = bool(row and row[0] == 1)
        except Exception as error:
            counters = self._pool_counters()
            print(
                f"cubi: readiness probe failed "
                f"({type(error).__name__}) signature={_error_signature(error)} "
                f"stats={counters}",
                file=sys.stderr,
            )
            self.pool.release(connection, healthy=False)
            return {
                "status": "not_ready",
                "components": [{"name": "database", "healthy": False}],
                "schema": self._schema_facts(),
                "pool": counters,
            }
        self.pool.release(connection, healthy=True)
        report = getattr(self, "migration_report", None)
        return {
            "status": "ready" if healthy and report is not None and report.ok else "not_ready",
            "components": [{"name": "database", "healthy": healthy}],
            "schema": self._schema_facts(),
            "pool": self._pool_counters(),
        }

    @contextmanager
    def _request(self) -> Iterator[None]:
        self._initialize()
        connection = self.pool.acquire()
        token = RequestConnection._current.set(connection)
        healthy = True
        try:
            yield
            try:
                connection.commit()
            except Exception:
                healthy = False
                raise
        except BaseException:
            try:
                connection.rollback()
            except Exception:
                healthy = False
            raise
        finally:
            RequestConnection._current.reset(token)
            self.pool.release(connection, healthy=healthy)

    def _log_request_failure(
        self,
        error: BaseException,
        *,
        method: str,
        path: str,
        attempt: int,
        retried: bool,
    ) -> None:
        """One secret-free line that is enough to attribute the outage.

        The boundary used to print only the exception class, so the 08:32-08:37Z
        window could be described but not attributed: a connection ceiling and a
        reaped socket both look like ``OperationalError``. The SQLSTATE and the
        pool counters separate them, and the query string is deliberately absent
        because it can carry a token.
        """

        try:
            stats = self.pool.stats()
            counters = (
                f" live={stats['live']} pooled={stats['pooled']}"
                f" idle={stats['idle']} max={stats['max']}"
            )
        except Exception:  # pragma: no cover - diagnostics never mask the error
            counters = ""
        print(
            f"cubi: request failed ({type(error).__name__})"
            f" signature={_error_signature(error)}"
            f" method={method} path={path}"
            f" attempt={attempt}{' retry=1' if retried else ' retry=0'}"
            f"{counters}",
            file=sys.stderr,
        )

    def __call__(self, environ: dict[str, object], start_response: Any) -> Any:
        if _is_health_probe(environ):
            # Liveness is process-only and readiness performs its own probe; a
            # database outage must never turn either endpoint into a 500.
            return self.web_app(environ, start_response)
        method = str(environ.get("REQUEST_METHOD", "GET") or "GET").upper()
        path = str(environ.get("PATH_INFO", "/") or "/")
        attempts = 2 if method in _IDEMPOTENT_METHODS else 1
        for attempt in range(1, attempts + 1):
            started = {"response": False}

            def tracked_start_response(
                status: str, headers: Any, *args: Any, _real: Any = start_response
            ) -> Any:
                # Once headers are on the wire the request cannot be replayed.
                started["response"] = True
                return _real(status, headers, *args)

            try:
                with self._request():
                    return self.web_app(environ, tracked_start_response)
            except Exception as error:  # noqa: BLE001 - boundary: never leak details
                retry = (
                    attempt < attempts
                    and not started["response"]
                    and _is_transient_connection_error(error)
                )
                self._log_request_failure(
                    error, method=method, path=path, attempt=attempt, retried=retry
                )
                if retry:
                    time.sleep(self._RETRY_BACKOFF_SECONDS)
                    continue
                body = b'{"code":"SERVICE_UNAVAILABLE","status":"not_ready"}'
                start_response(
                    "503 Service Unavailable",
                    [
                        ("Content-Type", "application/json; charset=utf-8"),
                        ("Content-Length", str(len(body))),
                        ("Cache-Control", "no-store"),
                        ("X-Content-Type-Options", "nosniff"),
                    ],
                )
                return [body]
        raise AssertionError("unreachable: the loop always returns or continues")

    def close(self) -> None:
        self.pool.close_all()


class _RequestTransactionManager:
    """Commit-per-service transaction manager bound to the request connection."""

    def __init__(self, connection: RequestConnection) -> None:
        self._connection = connection

    @property
    def connection(self) -> RequestConnection:
        """Expose the shared connection so tool factories can prove atomicity."""

        return self._connection

    @contextmanager
    def transaction(self) -> Iterator[None]:
        try:
            yield
            self._connection.commit()
        except Exception:
            self._connection.rollback()
            raise


_RUNTIME: ProductionRuntime | None = None
_RUNTIME_LOCK = threading.Lock()


def get_runtime(environment: Mapping[str, str] | None = None) -> ProductionRuntime:
    global _RUNTIME
    if _RUNTIME is not None:
        return _RUNTIME
    with _RUNTIME_LOCK:
        if _RUNTIME is None:
            _RUNTIME = ProductionRuntime(
                ProductionSettings.from_environment(environment)
            )
    return _RUNTIME

