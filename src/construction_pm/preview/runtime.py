"""Full-stack local preview runtime.

The runtime composes the real HTTP routes, the real SQLite repositories, the
real project lifecycle boundary and the Shared Domain/Calculation Core. The
only preview-specific pieces are the guarded demo database, demo sessions and
curated fixture data. No scheduling is reimplemented here.
"""

from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from typing import Mapping

from construction_pm.activity_master_repository import (
    ActivityMaster,
    SQLiteActivityMasterRepository,
    persisted_activity_count,
)
from construction_pm.ai_action_activity_tools import (
    SQLiteAIActionExecutionIdempotencyStore,
)
from construction_pm.ai_action_tool_registry import (
    ActivityDeleteDependencies,
    ResourceAssignmentDependencies,
    build_ai_action_tools,
)
from construction_pm.ai_action_read_tools import (
    BaselineVarianceReadDependencies,
    EarnedValueReadDependencies,
    ResourceCapacityReadDependencies,
    ResourceLevelingReadDependencies,
    WBSReadDependencies,
)
from construction_pm.ai_action_scenario_tools import (
    ScenarioSimulationDependencies,
)
from construction_pm.ai_action_scenario_read_tools import (
    ScenarioReadDependencies,
)
from construction_pm.field_operations import (
    FieldOperationService,
    SQLiteFieldOperationRepository,
)
from construction_pm.change_claim_api import ChangeClaimAPI
from construction_pm.change_claims import (
    ChangeClaimService,
    SQLiteChangeClaimRepository,
)
from construction_pm.field_operations_api import FieldOperationAPI
from construction_pm.ai_action_data_date_tools import (
    DataDateReadDependencies,
    DataDateUpdateDependencies,
)
from construction_pm.ai_action_calendar_working_days_tools import (
    CalendarReadDependencies,
    CalendarWorkingDaysUpdateDependencies,
)
from construction_pm.ai_action_global_change_tools import (
    GlobalChangeExecuteDependencies,
    GlobalChangeReadDependencies,
)
from construction_pm.ai_action_management_report_tools import ManagementReportDependencies
from construction_pm.ai_action_compliance_tools import (
    build_compliance_dependencies,
)
from construction_pm.ai_action_risk_tools import build_risk_dependencies
from construction_pm.ai_action_decision_tools import build_decision_dependencies
from construction_pm.ai_action_coaching_tools import build_coaching_dependencies
from construction_pm.ai_action_bid_tools import build_bid_dependencies
from construction_pm.ai_action_team_tools import build_team_dependencies
from construction_pm.ai_action_document_tools import DocumentToolDependencies
from construction_pm.ai_action_audit_tools import AuditToolDependencies
from construction_pm.ai_action_knowledge_tools import KnowledgeToolDependencies
from construction_pm.ai_action_progress_tools import ProgressToolDependencies
from construction_pm.ai_action_cost_tools import CostReadDependencies
from construction_pm.ai_action_expense_tools import build_expense_dependencies
from construction_pm.knowledge.runtime import compose_knowledge_services
from construction_pm.knowledge.sqlite_store import SqliteKnowledgeStore
from construction_pm.ai_action_report_intelligence_tools import ReportToolDependencies
from construction_pm.ai_action_project_plan_tools import build_project_plan_create_tool
# The issue register's family needs the holder (composed after the tool tuple) and the dependency
# bag, both of which live in the family module rather than in the registry's import surface.
from construction_pm.ai_action_issue_tools import IssueApiHolder, IssueToolDependencies
from construction_pm.ai_action_schedule_tools import ScheduleCompareDependencies
from construction_pm.ai_action_boundary import AIActionApprovalPolicy
from construction_pm.ai_action_runtime import (
    AIActionProposal,
    AIActionRuntime,
    AIActionToolDefinition,
    SQLiteAIActionRuntimeStore,
)
from construction_pm.ai_assistant_orchestration import AIAssistantTurnOrchestrator
from construction_pm.application.authorization import (
    AuthorizationContext,
    RoleBasedAuthorizationPolicy,
    default_project_policy,
)
from construction_pm.application.project_lifecycle import (
    ProjectLifecycleService,
    ProjectSummary,
)
from construction_pm.application.project_lifecycle_api import ProjectLifecycleAPI
from construction_pm.authoritative_schedule_input_composer import (
    AuthoritativeScheduleInputComposer,
)
from construction_pm.backend_p0.api import BackendP0API
from construction_pm.backend_p0.application import BackendP0ApplicationService
from construction_pm.backend_p0.authoritative_schedule_facts import (
    PublishedScheduleFactsProvider,
)
from construction_pm.backend_p0.authoritative_schedule_query import (
    AuthoritativeScheduleQueryProvider,
)
from construction_pm.backend_p0.models import BackendScope
from construction_pm.backend_p0.repository import InMemoryBackendP0Repository
from construction_pm.backend_p0.transactions import SQLiteTransactionManager
from construction_pm.backend_p0.workspace_read import WorkspaceControlRoomReadService
from construction_pm.backend_p0.workspace_read_provider import (
    PersistedWorkspaceReadProvider,
    WorkspaceScheduleFactsProvider,
)
from construction_pm.ai_workbench.http import AIWorkbenchHttpMiddleware
from construction_pm.ai_workbench.studios import Capabilities as WorkbenchCapabilities
from construction_pm.enterprise_task_application import EnterpriseTaskApplicationService
from construction_pm.enterprise_task_http import EnterpriseTaskHttpMiddleware
from construction_pm.enterprise_task_sqlite_repository import (
    SQLiteEnterpriseTaskRepository,
)
from construction_pm.enterprise_workbench_http import (
    EnterpriseWorkbenchHttpMiddleware,
    EnterpriseWorkbenchStore,
)
from construction_pm.calendar_exception_kernel import (
    CalendarExceptionKernelError,
    persisted_exception_to_kernel,
)
from construction_pm.calendar_exception_repository import (
    SQLiteCalendarExceptionRepository,
)
from construction_pm.calendar_master_repository import (
    CalendarMaster,
    SQLiteCalendarAssignmentRepository,
    SQLiteCalendarMasterRepository,
)
from construction_pm.calendar_snapshot_repository import (
    SQLiteCalendarSnapshotRepository,
)
from construction_pm.calendar_work_hours_repository import (
    SQLiteCalendarWorkHourRepository,
)
from construction_pm.p6_versioned_resource_calendar_resolver import (
    apply_weekly_work_hour_rules,
)
from construction_pm.constraint_master_repository import (
    SQLiteConstraintMasterRepository,
)
from construction_pm.form_builder_api import FormBuilderAPI
from construction_pm.form_builder_repository import SQLiteFormBuilderRepository
from construction_pm.form_builder_templates import seed_organization_library
from construction_pm.preview.form_bindings import PreviewFormBindingProvider, PreviewFormDirectory
from construction_pm.p6_id_lengths import policy_from_administration_store
from construction_pm.p6_general_settings import (
    policy_from_administration_store as general_settings_policy_from_store,
)
from construction_pm.p6_data_limits import (
    policy_from_administration_store as data_limits_policy_from_store,
)
from construction_pm.p6_time_periods import (
    policy_from_administration_store as time_periods_policy_from_store,
)
from construction_pm.p6_earned_value_defaults import (
    policy_from_administration_store as earned_value_policy_from_store,
)
from construction_pm.resource_security import resource_security_from_connection
from construction_pm.http.production_composition import (
    build_project_lifecycle_wsgi_app,
    compose_comparisons_service,
    compose_tracking_read_api,
    compose_update_progress_service,
)
from construction_pm.http.project_lifecycle_routes import Clock
from construction_pm.http.wsgi import ProjectLifecycleWsgiApp
from construction_pm.p6_earned_value_read_model import (
    P6EarnedValueReadModelError,
    P6EarnedValueReadModelService,
)
from construction_pm.p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from construction_pm.p6_earned_value_period_series import (
    P6EarnedValuePeriodSeriesService,
)
from construction_pm.p6_earned_value_period_series_api import (
    P6EarnedValuePeriodSeriesAPI,
)
from construction_pm.p6_cash_flow_api import P6CashFlowAPI
from construction_pm.p6_cash_flow_read_model import P6CashFlowService
from construction_pm.p6_activity_period_actual_api import P6ActivityPeriodActualAPI
from construction_pm.p6_activity_period_actual_repository import (
    P6ActivityPeriodActualApplicationService,
    SQLiteP6ActivityPeriodActualRepository,
)
from construction_pm.p6_cost_account_api import P6CostAccountAPI
from construction_pm.p6_obs_api import P6OBSNodeAPI
from construction_pm.p6_obs_repository import (
    P6OBSApplicationService,
    SQLiteP6OBSRepository,
)
from construction_pm.p6_cost_account_repository import (
    P6CostAccountApplicationService,
    SQLiteP6CostAccountRepository,
)
# Edit > User Preferences > Application ("Define how to display codes", Help p.81)
# reads its code definitions and assignments from the same canonical services the
# /p6/codes routes use, so the preview needs them mounted like every other store.
from construction_pm.p6_code_api import P6CodeAPI, P6CodeAssignmentAPI
from construction_pm.p6_code_assignment_repository import (
    P6CodeAssignment,
    P6CodeAssignmentApplicationService,
    SQLiteP6CodeAssignmentRepository,
)
from construction_pm.p6_code_repository import (
    P6CodeApplicationService,
    P6CodeDefinition,
    P6CodeValue,
    SQLiteP6CodeRepository,
)
from construction_pm.p6_expense_api import P6ExpenseAPI
from construction_pm.p6_expense_repository import (
    P6ExpenseApplicationService,
    SQLiteP6ExpenseRepository,
)
from construction_pm.p6_financial_period_api import P6FinancialPeriodAPI
from construction_pm.p6_issue_api import P6IssueAPI
from construction_pm.p6_issue_repository import SQLiteP6IssueRepository
from construction_pm.tracking_layout_persistence import SQLiteTrackingLayoutStore
from construction_pm.document_api import DocumentAPI
from construction_pm.document_application import DocumentApplicationService
from construction_pm.document_content_repository import (
    SQLiteDocumentContentRepository,
)
from construction_pm.document_ocr import (
    DocumentOcrService,
    SQLiteDocumentOcrRepository,
)
from construction_pm.document_persistence import (
    RolePermissionDocumentLifecycleAuthorizer,
    SQLiteDocumentStore,
)
from construction_pm.document_retention import (
    DocumentRetentionService,
    SQLiteDocumentRetentionStore,
)
from construction_pm.external_application_api import (
    ExternalApplicationAPI,
    ExternalApplicationService,
)
from construction_pm.external_application_persistence import (
    SQLiteExternalApplicationStore,
)
from construction_pm.document_scan import ReferenceDocumentScanner
from construction_pm.document_storage import LocalDocumentStorage
from construction_pm.administration_api import AdministrationAPI
from construction_pm.administration_application import AdministrationApplicationService
from construction_pm.administration_persistence import SQLiteAdministrationStore
from construction_pm.security_profiles import (
    Actor,
    SecurityProfileService,
    SecurityProfileStore,
)
from construction_pm.identity_session import SQLiteIdentityStore
from construction_pm.free_user_forms import SqlFreeUserFormStore
from construction_pm.project_collaboration import (
    IdentityAccountDirectory,
    ProjectAccessService,
    SqlProjectAccessStore,
)
from construction_pm.user_directory import UserDirectoryService, UserDirectoryStore
from construction_pm.backup_application import BackupService
from construction_pm.backup_api import BackupAPI
from construction_pm.backup_persistence import SQLiteBackupStore
from construction_pm.exchange_application import ExchangeService
from construction_pm.exchange_api import ExchangeAPI
from construction_pm.exchange_persistence import SQLiteExchangeStore
from construction_pm.central_audit import (
    CentralAuditAPI,
    CentralAuditRecorder,
    SQLiteCentralAuditStore,
)
from construction_pm.budget_api import BudgetAPI
from construction_pm.budget_application import BudgetApplicationService
from construction_pm.budget_persistence import SQLiteBudgetStore
from construction_pm.cost_api import CostAPI
from construction_pm.cost_application import CostApplicationService
from construction_pm.cost_expense_store import P6ExpenseCostStore, sql_link_predicate
from construction_pm.cost_persistence import CostStore, SQLiteCostStore
from construction_pm.risk_api import RiskAPI
from construction_pm.risk_application import RiskApplicationService
from construction_pm.risk_persistence import SQLiteRiskStore
from construction_pm.coaching_persistence import SQLiteCoachingSessionStore
from construction_pm.report_application import (
    AuthoritativeReportDataset,
    ReportApplicationService,
)
from construction_pm.report_api import ReportAPI
from construction_pm.report_persistence import SQLiteReportStore
from construction_pm.report_schedules import (
    SQLiteReportScheduleStore,
    ReportScheduleService,
)
from construction_pm.report_organizations import (
    SQLiteReportOrganizationStore,
    ReportOrganizationService,
)
from construction_pm.threshold_api import ThresholdAPI
from construction_pm.threshold_application import ThresholdApplicationService
from construction_pm.threshold_metrics import ProjectMetricReader
from construction_pm.threshold_persistence import SQLiteThresholdStore
from construction_pm.p6_financial_period_repository import (
    P6FinancialPeriodApplicationService,
    SQLiteP6FinancialPeriodRepository,
)
from construction_pm.p6_financial_period_calendar_api import (
    P6FinancialPeriodCalendarAPI,
)
from construction_pm.p6_financial_period_calendar_repository import (
    P6FinancialPeriodCalendarApplicationService,
    SQLiteP6FinancialPeriodCalendarRepository,
)
from construction_pm.p6_activity_master_api import P6ActivityMasterAPI
from construction_pm.p6_activity_operations import (
    ActivityOperationStore,
    P6ActivityOperationAPI,
)
from construction_pm.global_change_api import GlobalChangeService
from construction_pm.global_change_persistence import (
    ActivityMasterProjectRevisionSource,
    SQLiteGlobalChangeStore,
)
from construction_pm.p6_wbs_master_api import P6WBSMasterAPI
from construction_pm.knowledge.plan import MasterDataPlanPort, RealScheduleSettingsWriter
from construction_pm.activity_progress_history import (
    SQLiteActivityProgressHistoryRepository,
)
from construction_pm.p6_activity_progress_api import P6ActivityProgressAPI
from construction_pm.p6_activity_step_api import P6ActivityStepReadAPI
from construction_pm.p6_activity_step_repository import (
    P6ActivityStep,
    P6ActivityStepApplicationService,
    SQLiteP6ActivityStepRepository,
)
from construction_pm.p6_baseline_activity_repository import (
    SQLiteP6BaselineActivityRepository,
)
from construction_pm.p6_baseline_activity_api import P6BaselineActivityAPI
from construction_pm.p6_baseline_api import P6BaselineAPI
from construction_pm.p6_baseline_assignment import (
    P6BaselineAssignmentService,
    SQLiteP6BaselineRoleAssignmentRepository,
)
from construction_pm.p6_baseline_assignment_api import P6BaselineAssignmentAPI
from construction_pm.p6_baseline_capture import (
    CapturedStateBaselineCurrentSource,
    P6BaselineCaptureService,
    PublishedScheduleCaptureSource,
)
from construction_pm.p6_baseline_capture_api import P6BaselineCaptureAPI
from construction_pm.p6_baseline_conversion import P6BaselineConversionService
from construction_pm.p6_baseline_conversion_api import P6BaselineConversionAPI
from construction_pm.p6_baseline_delete import P6BaselineDeleteAPI
from construction_pm.p6_baseline_repository import (
    P6BaselineApplicationService,
    SQLiteP6BaselineRepository,
)
from construction_pm.p6_baseline_update import P6BaselineUpdateService
from construction_pm.p6_baseline_update_api import P6BaselineUpdateAPI
from construction_pm.p6_calendar_api import P6CalendarAPI
from construction_pm.p6_calendar_assignment_api import P6CalendarAssignmentAPI
from construction_pm.p6_calendar_day_facts_api import P6CalendarDayFactsAPI
from construction_pm.p6_calendar_read_api import P6CalendarReadAPI
from construction_pm.p6_calendar_usage_api import P6CalendarUsageAPI
from construction_pm.p6_current_activity_value_repository import (
    P6CurrentActivityApplicationService,
    SQLiteP6CurrentActivityRepository,
)
from construction_pm.p6_field_registry import get_field
from construction_pm.p6_field_registry_api import P6FieldRegistryAPI
from construction_pm.p6_field_registry_repository import (
    P6FieldRegistryApplicationService,
    PersistedP6Field,
    SQLiteP6FieldRegistryRepository,
)
from construction_pm.p6_formula_authority_api import P6FormulaAuthorityAPI
from construction_pm.p6_formula_column import P6FormulaColumnAPI, P6FormulaColumnService
from construction_pm.p6_formula_definition_repository import (
    P6FormulaDefinitionApplicationService,
    SQLiteP6FormulaDefinitionRepository,
)
from construction_pm.p6_interchange_api import P6InterchangeAPI
from construction_pm.p6_layout_definition_api import P6LayoutDefinitionAPI
from construction_pm.p6_layout_definition_repository import (
    LayoutColumn,
    PersistedP6Layout,
    SQLiteP6LayoutRepository,
)
from construction_pm.p6_mapping_registry import (
    P6MappingDefinition,
    P6MappingFormat,
    P6MappingRegistryApplicationService,
    P6MappingStatus,
    PersistedP6Mapping,
    SQLiteP6MappingRegistryRepository,
)
from construction_pm.p6_primavera_xml_codec import P6PrimaveraXmlCodec
from construction_pm.leveling_log_api import LevelingLogService
from construction_pm.leveling_log_persistence import SQLiteLevelingLogStore
from construction_pm.p6_resource_capacity_read_api import P6ResourceCapacityReadAPI
from construction_pm.p6_resource_capacity_write_api import P6ResourceCapacityWriteAPI
from construction_pm.p6_resource_capacity_repository import (
    P6ResourceCapacityApplicationService,
    P6ResourceCapacityRecord,
    SQLiteP6ResourceCapacityRepository,
)
from construction_pm.p6_resource_rate_read_api import P6ResourceRateReadAPI
from construction_pm.p6_resource_rate_write_api import P6ResourceRateWriteAPI
from construction_pm.p6_resource_rate_repository import (
    P6ResourceRateApplicationService,
    P6ResourceRateRecord,
    SQLiteP6ResourceRateRepository,
)
from construction_pm.resources.rate_facts import ResourceRateFact
from construction_pm.p6_relationship_api import P6RelationshipAPI
from construction_pm.p6_constraint_api import P6ConstraintAPI
from construction_pm.p6_relationship_lag_api import P6RelationshipLagAPI
from construction_pm.p6_role_api import P6RoleAPI
from construction_pm.p6_role_details_api import P6RoleDetailsAPI
from construction_pm.p6_role_dictionary_repository import (
    SQLiteP6RoleDictionaryRepository,
)
from construction_pm.p6_role_repository import SQLiteP6RoleRepository
from construction_pm.p6_resource_master_api import P6ResourceAPI
from construction_pm.p6_resource_master_repository import (
    P6Resource,
    SQLiteP6ResourceRepository,
)
from construction_pm.p6_resource_assignment_repository import (
    P6ResourceAssignmentApplicationService,
    P6ResourceAssignmentPeriodApplicationService,
    SQLiteP6ResourceAssignmentPeriodRepository,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.p6_resource_read_api import P6ResourceReadAPI
from construction_pm.p6_persisted_resource_leveling_resolver import (
    build_persisted_resource_leveling_input_resolver,
)
from construction_pm.p6_resource_spread_repository import (
    P6ResourceSpreadApplicationService,
    SQLiteP6ResourceSpreadRepository,
)
from construction_pm.p6_resource_write_api import P6ResourceWriteAPI
from construction_pm.p6_schedule_snapshot_publication_api import (
    P6ScheduleSnapshotPublicationAPI,
)
from construction_pm.p6_user_defined_fields_repository import (
    P6UserDefinedFieldApplicationService,
    SQLiteP6UserDefinedFieldRepository,
)
from construction_pm.p6_udf_value_api import P6UserDefinedFieldValueAPI
from construction_pm.p6_user_defined_field_values_repository import (
    P6UserDefinedFieldValueApplicationService,
    SQLiteP6UserDefinedFieldValueRepository,
)
from construction_pm.p6_workspace_presentation import ACTIVITY_PRESENTATION_FIELD_IDS
from construction_pm.project_schedule_settings_repository import (
    ProjectScheduleSettings,
    SQLiteProjectScheduleSettingsRepository,
)
from construction_pm.relationship_master_repository import (
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.resources.max_units_time import ResourceMaxUnitsTime
from construction_pm.schedule_assignment_facts import build_schedule_assignment_facts_resolver
from construction_pm.schedule_baseline_facts import build_schedule_baseline_facts_resolver
from construction_pm.schedule_calculation_context_repository import (
    SQLiteCalculationContextRepository,
)
from construction_pm.schedule_input_snapshot_repository import (
    SQLiteScheduleInputSnapshotRepository,
)
from construction_pm.schedule_snapshot_publisher import (
    AuthoritativeScheduleSnapshotPublisher,
)
from construction_pm.scheduling.calendar import WorkingCalendar, WorkingTimeResolver
from construction_pm.scheduling.time_calendar import TimeAwareWorkingTimeResolver, WorkingTimeCalendar
from construction_pm.scheduling.calendar_context import (
    CalendarReference,
    CalendarResolverRegistry,
)
from construction_pm.scheduling.calendar_exception_overlay import CalendarExceptionLayers
from construction_pm.scheduling.calendar_system import CalendarSystem
from construction_pm.scheduling.calculation_context import CalculationContext
from construction_pm.scheduling.relationships import RelationshipType
from construction_pm.scheduling.schedule_options import ScheduleOptions
from construction_pm.scheduling.time_duration import DurationUnit
from construction_pm.wbs_master_repository import (
    SQLiteWBSMasterRepository,
    WBSMaster,
    WBSParentKind,
)

from construction_pm.importing.reference_persistence import (
    ensure_reference_projects,
)
from construction_pm.importing.reference_enterprise import (
    ensure_reference_enterprise,
)

from .fixtures import (
    CURATED_FIELD_IDS,
    DEFAULT_CALENDAR_VERSION,
    DEFAULT_PROJECT_LEVELING_PRIORITY,
    DEMO_PROJECTS,
    LAYOUT_COLUMNS,
    LAYOUT_SCOPE,
    LAYOUT_VIEW,
    REGISTRY_VERSION,
    DemoProjectFixture,
)
from .storage import (
    DEMO_PROJECT_MEMBER_USER_IDS,
    DEMO_USERS,
    PREVIEW_SEED_VERSION,
    PREVIEW_TENANT_ID,
    PreviewDatabaseError,
    PreviewProjectRepository,
    PreviewSessionRepository,
    PreviewStore,
    open_preview_database,
)


PREVIEW_RULES_VERSION = "cubi-preview-rules.v1"
PREVIEW_ENGINE_VERSION = "cubi-preview-engine.v1"
PREVIEW_DEFAULT_CALENDAR_NAME = "Project working calendar (Mon-Fri)"
PREVIEW_DEFAULT_WORKING_WEEKDAYS = frozenset({0, 1, 2, 3, 4})


class _PreviewCheckoutLease:
    """Read the stored exclusive checkout holder for schedule-settings writes."""

    def __init__(self, store: PreviewStore) -> None:
        self._store = store

    def checked_out_by(self, scope: BackendScope) -> str | None:
        return self._store.checkout_holder(scope.tenant_id, scope.project_id)

# Explicit activity-step definitions seeded into the demo project. Only the
# earthworks activity carries steps; every other fixture activity stays without
# steps so the tab can also demonstrate an authoritative empty collection.
PREVIEW_ACTIVITY_STEPS: dict[str, tuple[tuple[int, str, str], ...]] = {
    "A130": (
        (1, "Strip topsoil and set out the earthworks footprint", "25"),
        (2, "Cut and fill to the design subgrade", "50"),
        (3, "Compact and survey acceptance", "25"),
    ),
}


class PreviewRuntimeError(RuntimeError):
    """Raised when the preview cannot be composed safely."""

    def __init__(self, code: str, message: str = "") -> None:
        self.code = code
        super().__init__(message or code)


class PreviewClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


@dataclass
class PreviewRepositories:
    activities: SQLiteActivityMasterRepository
    progress_history: SQLiteActivityProgressHistoryRepository
    wbs: SQLiteWBSMasterRepository
    relationships: SQLiteRelationshipMasterRepository
    constraints: SQLiteConstraintMasterRepository
    calendars: SQLiteCalendarMasterRepository
    calendar_assignments: SQLiteCalendarAssignmentRepository
    calendar_snapshots: SQLiteCalendarSnapshotRepository
    calendar_exceptions: SQLiteCalendarExceptionRepository
    calendar_work_hours: SQLiteCalendarWorkHourRepository
    resource_assignments: SQLiteP6ResourceAssignmentRepository
    resource_periods: SQLiteP6ResourceAssignmentPeriodRepository
    resource_assignment_service: P6ResourceAssignmentApplicationService
    resource_period_service: P6ResourceAssignmentPeriodApplicationService
    resource_spread_service: P6ResourceSpreadApplicationService
    capacities: SQLiteP6ResourceCapacityRepository
    capacity_service: P6ResourceCapacityApplicationService
    rates: SQLiteP6ResourceRateRepository
    rate_service: P6ResourceRateApplicationService
    settings: SQLiteProjectScheduleSettingsRepository
    fields: SQLiteP6FieldRegistryRepository
    field_service: P6FieldRegistryApplicationService
    formula_definitions: SQLiteP6FormulaDefinitionRepository
    formula_definition_service: P6FormulaDefinitionApplicationService
    formula_column_service: P6FormulaColumnService
    udfs: SQLiteP6UserDefinedFieldRepository
    udf_service: P6UserDefinedFieldApplicationService
    udf_values: SQLiteP6UserDefinedFieldValueRepository
    udf_value_service: P6UserDefinedFieldValueApplicationService
    mappings: SQLiteP6MappingRegistryRepository
    mapping_service: P6MappingRegistryApplicationService
    layouts: SQLiteP6LayoutRepository
    codes: SQLiteP6CodeRepository
    code_service: P6CodeApplicationService
    code_assignments: SQLiteP6CodeAssignmentRepository
    code_assignment_service: P6CodeAssignmentApplicationService
    snapshots: SQLiteScheduleInputSnapshotRepository
    contexts: SQLiteCalculationContextRepository
    baselines: SQLiteP6BaselineRepository
    baseline_activities: SQLiteP6BaselineActivityRepository
    baseline_assignments: SQLiteP6BaselineRoleAssignmentRepository
    current_activity_values: SQLiteP6CurrentActivityRepository
    current_activity_service: P6CurrentActivityApplicationService
    roles: SQLiteP6RoleRepository
    role_dictionary: SQLiteP6RoleDictionaryRepository
    resources: SQLiteP6ResourceRepository
    expenses: SQLiteP6ExpenseRepository
    expense_service: P6ExpenseApplicationService
    cost_accounts: SQLiteP6CostAccountRepository
    obs_nodes: SQLiteP6OBSRepository
    obs_node_service: P6OBSApplicationService
    cost_account_service: P6CostAccountApplicationService
    financial_periods: SQLiteP6FinancialPeriodRepository
    financial_period_service: P6FinancialPeriodApplicationService
    financial_period_calendars: SQLiteP6FinancialPeriodCalendarRepository
    financial_period_calendar_service: P6FinancialPeriodCalendarApplicationService
    issues: SQLiteP6IssueRepository
    # The tracking layout register, over the same connection as the issue rows. The preview needs
    # it for one reason beyond the register's own routes: an issue can name a layout (Help, Project
    # Issues window, printed Page 44 of 79), and that reference is only meaningful if the boundary
    # can ask the register whether the id exists.
    issue_tracking_layouts: SQLiteTrackingLayoutStore
    activity_steps: SQLiteP6ActivityStepRepository
    activity_step_service: P6ActivityStepApplicationService
    documents: SQLiteDocumentStore
    document_content: SQLiteDocumentContentRepository
    document_ocr: SQLiteDocumentOcrRepository
    document_retention: SQLiteDocumentRetentionStore
    # Ch.11's Tools dictionary, stored per scope the way Ch.14 owns it in two boxes.
    external_applications: SQLiteExternalApplicationStore
    budget: SQLiteBudgetStore
    cost: CostStore
    thresholds: SQLiteThresholdStore
    risks: SQLiteRiskStore
    reports: SQLiteReportStore
    report_schedules: SQLiteReportScheduleStore
    report_organizations: SQLiteReportOrganizationStore
    administration: SQLiteAdministrationStore
    security_profiles: SecurityProfileStore
    user_directory: "UserDirectoryStore"
    exchange: SQLiteExchangeStore
    backup: SQLiteBackupStore
    transaction_manager: SQLiteTransactionManager

    @classmethod
    def create(cls, connection: sqlite3.Connection) -> "PreviewRepositories":
        transaction_manager = SQLiteTransactionManager(connection)
        activities = SQLiteActivityMasterRepository(connection)
        progress_history = SQLiteActivityProgressHistoryRepository(connection)
        wbs = SQLiteWBSMasterRepository(connection)
        relationships = SQLiteRelationshipMasterRepository(connection)
        constraints = SQLiteConstraintMasterRepository(connection)
        calendars = SQLiteCalendarMasterRepository(connection)
        calendar_assignments = SQLiteCalendarAssignmentRepository(connection)
        calendar_snapshots = SQLiteCalendarSnapshotRepository(connection)
        calendar_exceptions = SQLiteCalendarExceptionRepository(connection)
        calendar_work_hours = SQLiteCalendarWorkHourRepository(connection)
        resource_assignments = SQLiteP6ResourceAssignmentRepository(connection)
        resource_periods = SQLiteP6ResourceAssignmentPeriodRepository(connection)
        resource_assignment_service = P6ResourceAssignmentApplicationService(
            resource_assignments, transaction_manager
        )
        resource_period_service = P6ResourceAssignmentPeriodApplicationService(
            resource_periods, transaction_manager
        )
        resource_spread_service = P6ResourceSpreadApplicationService(
            SQLiteP6ResourceSpreadRepository(connection), transaction_manager
        )
        capacities = SQLiteP6ResourceCapacityRepository(connection)
        capacity_service = P6ResourceCapacityApplicationService(
            capacities, transaction_manager
        )
        rates = SQLiteP6ResourceRateRepository(connection)
        rate_service = P6ResourceRateApplicationService(rates, transaction_manager)
        settings = SQLiteProjectScheduleSettingsRepository(connection)
        fields = SQLiteP6FieldRegistryRepository(connection)
        layouts = SQLiteP6LayoutRepository(connection)
        field_service = P6FieldRegistryApplicationService(
            fields,
            transaction_manager,
            presentation_initializer=lambda scope: backfill_curated_fields(fields, scope),
        )
        formula_definitions = SQLiteP6FormulaDefinitionRepository(connection)
        formula_definition_service = P6FormulaDefinitionApplicationService(
            formula_definitions, transaction_manager
        )
        formula_column_service = P6FormulaColumnService(
            field_service, formula_definition_service
        )
        udfs = SQLiteP6UserDefinedFieldRepository(connection)
        udf_service = P6UserDefinedFieldApplicationService(udfs, transaction_manager)
        udf_values = SQLiteP6UserDefinedFieldValueRepository(connection)
        udf_value_service = P6UserDefinedFieldValueApplicationService(
            udf_values, udfs, transaction_manager
        )
        mappings = SQLiteP6MappingRegistryRepository(connection)
        mapping_service = P6MappingRegistryApplicationService(
            mappings, transaction_manager
        )
        codes = SQLiteP6CodeRepository(connection)
        code_service = P6CodeApplicationService(codes, transaction_manager)
        code_assignments = SQLiteP6CodeAssignmentRepository(connection)
        code_assignment_service = P6CodeAssignmentApplicationService(
            code_assignments, transaction_manager
        )
        snapshots = SQLiteScheduleInputSnapshotRepository(connection)
        contexts = SQLiteCalculationContextRepository(connection)
        baselines = SQLiteP6BaselineRepository(connection)
        baseline_activities = SQLiteP6BaselineActivityRepository(connection)
        baseline_assignments = SQLiteP6BaselineRoleAssignmentRepository(connection)
        current_activity_values = SQLiteP6CurrentActivityRepository(connection)
        current_activity_service = P6CurrentActivityApplicationService(
            current_activity_values, transaction_manager
        )
        roles = SQLiteP6RoleRepository(connection)
        role_dictionary = SQLiteP6RoleDictionaryRepository(connection)
        resources = SQLiteP6ResourceRepository(connection)
        expenses = SQLiteP6ExpenseRepository(connection)
        expense_service = P6ExpenseApplicationService(expenses, transaction_manager)
        cost_accounts = SQLiteP6CostAccountRepository(connection)
        cost_account_service = P6CostAccountApplicationService(
            cost_accounts, transaction_manager
        )
        obs_nodes = SQLiteP6OBSRepository(connection)
        obs_node_service = P6OBSApplicationService(obs_nodes)
        financial_periods = SQLiteP6FinancialPeriodRepository(connection)
        financial_period_service = P6FinancialPeriodApplicationService(
            financial_periods, transaction_manager
        )
        # Admin, Financial Period Calendars (Help printed p.21): one register per
        # organization, one calendar of it marked Default, and a project linked to the
        # calendar its periods are cut along (Ch.14, Assign Financial Period Calendars).
        financial_period_calendars = SQLiteP6FinancialPeriodCalendarRepository(connection)
        financial_period_calendar_service = P6FinancialPeriodCalendarApplicationService(
            financial_period_calendars, transaction_manager
        )
        issues = SQLiteP6IssueRepository(connection)
        # The issue register's two dictionaries. The resource master is the one this object
        # already builds (line 732); the layout register is constructed over the same connection
        # and initialized here, because preview boot is otherwise DDL-free for this relation and
        # an issue that names a layout would be refusing a register it never created.
        issue_tracking_layouts = SQLiteTrackingLayoutStore(connection)
        issue_tracking_layouts.initialize()
        activity_steps = SQLiteP6ActivityStepRepository(connection)
        activity_step_service = P6ActivityStepApplicationService(
            activity_steps, transaction_manager
        )
        documents = SQLiteDocumentStore(connection)
        documents.initialize()
        document_content = SQLiteDocumentContentRepository(connection)
        document_content.initialize()
        document_ocr = SQLiteDocumentOcrRepository(connection)
        document_ocr.initialize()
        document_retention = SQLiteDocumentRetentionStore(connection)
        document_retention.initialize()
        # Help v26 Ch.11 turns Tools > Launching External Applications into a stored
        # dictionary; the table is created here so the preview and the tests both exercise
        # the same schema the deployed Postgres migration carries.
        external_applications = SQLiteExternalApplicationStore(connection)
        external_applications.initialize()
        budget = SQLiteBudgetStore(connection)
        budget.initialize()
        # One expense register. The editable Cost API, cash flow and Earned
        # Value all read/write ``p6_expense``; ``project_cost_account`` still
        # owns the account hierarchy. Stamping the project revision keeps the
        # P6-native readers' snapshot filter valid.
        def _cost_project_revision(tenant_id: str, project_id: str) -> int:
            row = connection.execute(
                "SELECT project_revision FROM preview_project "
                "WHERE tenant_id=? AND project_id=?",
                (tenant_id, project_id),
            ).fetchone()
            return int(row[0]) if row is not None else 0

        cost = P6ExpenseCostStore(
            SQLiteCostStore(connection),
            connection,
            dialect="sqlite",
            revision_resolver=_cost_project_revision,
            activity_exists=sql_link_predicate(
                connection,
                dialect="sqlite",
                table="activity_master",
                column="activity_id",
            ),
            wbs_exists=sql_link_predicate(
                connection,
                dialect="sqlite",
                table="wbs_master",
                column="wbs_id",
            ),
        )
        cost.initialize()
        thresholds = SQLiteThresholdStore(connection)
        thresholds.initialize()
        risks = SQLiteRiskStore(connection)
        risks.initialize()
        reports = SQLiteReportStore(connection)
        reports.initialize()
        report_schedules = SQLiteReportScheduleStore(connection)
        report_schedules.initialize()
        report_organizations = SQLiteReportOrganizationStore(connection)
        report_organizations.initialize()
        administration = SQLiteAdministrationStore(connection)
        administration.initialize()
        # Security profiles are tenant-wide (G57530-01 p. 58), so the preview
        # tenant is seeded here rather than per project. The shipped Admin and
        # Project Superuser profiles come from the same seed.
        security_profiles = SecurityProfileStore(connection, dialect="sqlite")
        security_profiles.initialize(PREVIEW_TENANT_ID)
        # Admin > Users edits the real account rows (G57530-01 pp. 59, 73-76), so the
        # preview harness carries the same identity table the deployed runtime uses
        # plus the columns this window owns. Preview sign-in stays the demo
        # identities; an account added here is a durable row either way.
        SQLiteIdentityStore(connection).initialize()
        user_directory = UserDirectoryStore(connection, dialect="sqlite")
        user_directory.initialize()
        exchange = SQLiteExchangeStore(connection)
        exchange.initialize()
        backup = SQLiteBackupStore(connection)
        return cls(
            activities=activities,
            progress_history=progress_history,
            wbs=wbs,
            relationships=relationships,
            constraints=constraints,
            calendars=calendars,
            calendar_assignments=calendar_assignments,
            calendar_snapshots=calendar_snapshots,
            calendar_exceptions=calendar_exceptions,
            calendar_work_hours=calendar_work_hours,
            resource_assignments=resource_assignments,
            resource_periods=resource_periods,
            resource_assignment_service=resource_assignment_service,
            resource_period_service=resource_period_service,
            resource_spread_service=resource_spread_service,
            capacities=capacities,
            capacity_service=capacity_service,
            rates=rates,
            rate_service=rate_service,
            settings=settings,
            fields=fields,
            field_service=field_service,
            formula_definitions=formula_definitions,
            formula_definition_service=formula_definition_service,
            formula_column_service=formula_column_service,
            udfs=udfs,
            udf_service=udf_service,
            udf_values=udf_values,
            udf_value_service=udf_value_service,
            mappings=mappings,
            mapping_service=mapping_service,
            layouts=layouts,
            codes=codes,
            code_service=code_service,
            code_assignments=code_assignments,
            code_assignment_service=code_assignment_service,
            snapshots=snapshots,
            contexts=contexts,
            baselines=baselines,
            baseline_activities=baseline_activities,
            baseline_assignments=baseline_assignments,
            current_activity_values=current_activity_values,
            current_activity_service=current_activity_service,
            roles=roles,
            role_dictionary=role_dictionary,
            resources=resources,
            expenses=expenses,
            expense_service=expense_service,
            cost_accounts=cost_accounts,
            cost_account_service=cost_account_service,
            obs_nodes=obs_nodes,
            obs_node_service=obs_node_service,
            financial_periods=financial_periods,
            financial_period_service=financial_period_service,
            financial_period_calendars=financial_period_calendars,
            financial_period_calendar_service=financial_period_calendar_service,
            issues=issues,
            issue_tracking_layouts=issue_tracking_layouts,
            activity_steps=activity_steps,
            activity_step_service=activity_step_service,
            documents=documents,
            document_content=document_content,
            document_ocr=document_ocr,
            document_retention=document_retention,
            external_applications=external_applications,
            budget=budget,
            cost=cost,
            thresholds=thresholds,
            risks=risks,
            reports=reports,
            report_schedules=report_schedules,
            report_organizations=report_organizations,
            administration=administration,
            security_profiles=security_profiles,
            user_directory=user_directory,
            exchange=exchange,
            backup=backup,
            transaction_manager=transaction_manager,
        )


def _project_calendar_id(project_id: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", project_id).strip("-").upper() or "PROJECT"
    digest = hashlib.sha256(project_id.encode("utf-8")).hexdigest()[:8].upper()
    return f"CUBI-{slug[:24]}-{digest}-CAL"


def _presentation_columns() -> tuple[LayoutColumn, ...]:
    return tuple(
        LayoutColumn(
            field_id=column.field_id,
            visible=column.visible,
            order=index,
            label=column.label,
            width=column.width,
            alignment=column.alignment,
            pinned=False,
            frozen=False,
        )
        for index, column in enumerate(LAYOUT_COLUMNS)
    )


def seed_presentation(repositories: PreviewRepositories, scope: BackendScope) -> None:
    """Seed the curated field catalogue and the initial persisted layout."""

    for field_id in CURATED_FIELD_IDS:
        repositories.field_service.save_field(
            PersistedP6Field(scope, REGISTRY_VERSION, get_field(field_id))
        )
    repositories.layouts.upsert(
        PersistedP6Layout(
            scope=scope,
            layout_scope=LAYOUT_SCOPE,
            view_id=LAYOUT_VIEW,
            revision=1,
            columns=_presentation_columns(),
            metadata={
                "source": "cubi-local-preview",
                "seed_version": PREVIEW_SEED_VERSION,
                "layoutName": "Classic Schedule Layout",
            },
        )
    )


def backfill_curated_fields(fields, scope: BackendScope) -> None:
    """Add the curated fields a project was seeded without; never rewrite its layout.

    The preview seeds the catalogue only when a project is created, so a database written
    before an id joined ``CURATED_FIELD_IDS`` serves a registry that lacks it, and the
    Columns dialog can offer no such column -- the field is persisted and served in the
    read model, yet unreachable from the table. Production avoids that by passing
    ``ensure_project_presentation`` as the service's ``presentation_initializer``; this is
    the same idea scoped to the catalogue, so an existing demo project gains only what it
    is missing and its persisted column order stays untouched.

    The presentation set joins the curated set here rather than being seeded through
    ``ensure_project_presentation`` itself: RES-006's Primary Resource pair lives in
    ``ACTIVITY_PRESENTATION_FIELD_IDS``, and taking the whole initializer would also
    install the default layout over a demo project's saved column order, which is exactly
    what this function exists to avoid.
    """

    seeded = {entry.field.field_id for entry in fields.list_fields(scope, REGISTRY_VERSION)}
    wanted = tuple(dict.fromkeys((*CURATED_FIELD_IDS, *ACTIVITY_PRESENTATION_FIELD_IDS)))
    missing = tuple(field_id for field_id in wanted if field_id not in seeded)
    if missing:
        fields.ensure_catalog(
            scope, REGISTRY_VERSION, tuple(get_field(field_id) for field_id in missing)
        )


PREVIEW_INTERCHANGE_FORMAT = P6MappingFormat.PRIMAVERA_XML


def _interchange_mappings(scope: BackendScope) -> tuple[PersistedP6Mapping, ...]:
    definitions = (
        ("PREVIEW-P6XML-ACTIVITY-ID", "Id", "activity.id"),
        ("PREVIEW-P6XML-ACTIVITY-NAME", "Name", "activity.name"),
    )
    return tuple(
        PersistedP6Mapping(
            scope=scope,
            definition=P6MappingDefinition(
                mapping_id=mapping_id,
                registry_version=REGISTRY_VERSION,
                format=PREVIEW_INTERCHANGE_FORMAT,
                subject_area="activity",
                source_field=source_field,
                canonical_field=canonical_field,
                status=P6MappingStatus.SUPPORTED,
            ),
        )
        for mapping_id, source_field, canonical_field in definitions
    )


def seed_interchange_mappings(
    repositories: PreviewRepositories, scope: BackendScope
) -> None:
    """Seed the provider mapping registry used by the real interchange codec."""

    for mapping in _interchange_mappings(scope):
        repositories.mapping_service.save_mapping(mapping)


def seed_resource_capacities(
    repositories: PreviewRepositories,
    fixture: DemoProjectFixture,
    scope: BackendScope,
) -> None:
    """Seed explicit effective-dated ceilings through the real typed repository.

    The values come from the fixture, not from assignment demand or a calendar
    default, and each segment gets its content-addressed identity.
    """

    for capacity in fixture.capacities:
        segment = ResourceMaxUnitsTime.create(
            resource_id=capacity.resource_id,
            max_units=capacity.max_units,
            unit_basis=capacity.unit_basis,
            hours_per_time_period=capacity.hours_per_time_period,
            effective_from=capacity.effective_from,
            effective_to=capacity.effective_to,
            source=capacity.source,
        )
        repositories.capacity_service.save(
            P6ResourceCapacityRecord(scope=scope, segment=segment)
        )


def seed_resource_rates(
    repositories: PreviewRepositories,
    fixture: DemoProjectFixture,
    scope: BackendScope,
) -> None:
    """Seed explicit effective-dated price facts through the real repository.

    Prices come from the fixture, not from assignment costs or a default, and
    each interval receives its content-addressed identity.
    """

    for rate in fixture.rates:
        fact = ResourceRateFact.create(
            resource_id=rate.resource_id,
            rate=rate.rate,
            basis=rate.basis,
            currency=rate.currency,
            unit=rate.unit,
            effective_from=rate.effective_from,
            effective_to=rate.effective_to,
            source=rate.source,
        )
        repositories.rate_service.save(P6ResourceRateRecord(scope=scope, fact=fact))


def seed_activity_steps(
    repositories: PreviewRepositories,
    fixture: DemoProjectFixture,
    scope: BackendScope,
) -> None:
    """Seed explicit step definitions for the fixture's earthworks activity.

    Sequence, description and weight come from the fixture table below. The
    step repository stores no completion state, so nothing here invents one.
    """

    known = {activity.activity_id for activity in fixture.activities}
    for activity_id, steps in PREVIEW_ACTIVITY_STEPS.items():
        if activity_id not in known:
            continue
        for sequence, description, weight in steps:
            repositories.activity_step_service.save(
                P6ActivityStep(
                    scope=scope,
                    step_id=f"STEP-{activity_id}-{sequence:02d}",
                    activity_id=activity_id,
                    sequence=sequence,
                    description=description,
                    weight=Decimal(weight),
                )
            )


def seed_resource_master(
    repositories: PreviewRepositories,
    fixture: DemoProjectFixture,
    scope: BackendScope,
) -> None:
    """Seed the resource identities that the capacity/rate facts reference.

    Only the resources already named by the fixture are created; no synthetic
    resource is invented to fill the register.
    """

    for resource in fixture.resources:
        repositories.resources.save(
            P6Resource(
                scope.tenant_id,
                scope.project_id,
                scope.project_revision,
                resource.resource_id,
                resource.name,
                resource.resource_type,
                resource.parent_resource_id,
                resource.calendar_id,
                resource.default_units_per_time,
                resource.unit_of_measure,
                None,
                True,
            )
        )


def seed_wbs_nodes(
    repositories: PreviewRepositories,
    fixture: DemoProjectFixture,
    scope: BackendScope,
) -> dict[str, str]:
    """Persist the fixture WBS tree, then resolve every activity assignment.

    Nodes come from the explicit fixture, never from activity rows. The
    assignment map is a seed-time join; the runtime read path uses the persisted
    ``activity_wbs_assignment`` rows instead.
    """

    display_by_node: dict[str, str] = {}
    ordered = sorted(
        fixture.wbs_nodes,
        key=lambda node: 0 if node.parent_wbs_id is None else 1,
    )
    for node in ordered:
        stored = repositories.wbs.save(
            WBSMaster(
                scope=scope,
                wbs_id=node.wbs_id,
                parent_kind=(
                    WBSParentKind.PROJECT
                    if node.parent_wbs_id is None
                    else WBSParentKind.WBS
                ),
                parent_wbs_id=node.parent_wbs_id,
                code=node.local_code,
                name=node.name,
                sequence_number=node.sequence_number,
            )
        )
        display_by_node[f"{stored.code} {stored.name}"] = stored.wbs_id

    assignments: dict[str, str] = {}
    for activity_id, display in fixture.wbs.items():
        wbs_id = display_by_node.get(display)
        if wbs_id is None:
            raise PreviewRuntimeError(
                "PREVIEW_FIXTURE_WBS_REFERENCE_INVALID",
                f"Activity {activity_id} references unknown WBS node {display!r}.",
            )
        assignments[activity_id] = wbs_id
    return assignments


def project_root_wbs_id(project_id: str) -> str:
    return f"WBS-{project_id}"


def seed_project_root_wbs(
    repositories: PreviewRepositories,
    *,
    scope: BackendScope,
    name: str,
) -> None:
    """Create the single project-parent WBS node for a new project."""

    repositories.wbs.save(
        WBSMaster(
            scope=scope,
            wbs_id=project_root_wbs_id(scope.project_id),
            parent_kind=WBSParentKind.PROJECT,
            parent_wbs_id=None,
            code="1",
            name=name,
            sequence_number=0,
        )
    )


def seed_default_calendar(
    repositories: PreviewRepositories,
    *,
    scope: BackendScope,
    calendar_id: str,
    name: str,
    working_weekdays: frozenset[int],
    system: CalendarSystem,
    holidays: tuple[date, ...] = (),
) -> CalendarMaster:
    calendar = repositories.calendars.save(
        CalendarMaster(
            scope=scope,
            calendar_id=calendar_id,
            calendar_version=DEFAULT_CALENDAR_VERSION,
            kind="working-day",
            name=name,
            calendar_type="project",
        ),
        expected_revision=0,
    )
    repositories.calendar_snapshots.save(
        calendar,
        WorkingCalendar(
            working_weekdays=working_weekdays,
            holidays=frozenset(holidays),
            system=system,
        ),
    )
    return calendar


def seed_working_time_calendar(
    repositories: PreviewRepositories,
    *,
    scope: BackendScope,
    calendar_id: str,
    name: str,
    working_weekdays: frozenset[int],
    system: CalendarSystem,
    holidays: tuple[date, ...] = (),
) -> CalendarMaster:
    """Seed a split-shift calendar so the window has a real working-time target.

    The intervals are an explicit demo definition (morning and afternoon
    shifts), not a computed value, and the calendar is independent of the
    project calendar used by the schedule.
    """
    calendar = repositories.calendars.save(
        CalendarMaster(
            scope=scope,
            calendar_id=calendar_id,
            calendar_version=DEFAULT_CALENDAR_VERSION,
            kind="working-time",
            name=name,
            calendar_type="project",
        ),
        expected_revision=0,
    )
    repositories.calendar_snapshots.save(
        calendar,
        WorkingTimeCalendar(
            working_weekdays=working_weekdays,
            holidays=frozenset(holidays),
            daily_intervals={
                weekday: ((time(8, 0), time(12, 0)), (time(13, 0), time(17, 0)))
                for weekday in working_weekdays
            },
            system=system,
        ),
    )
    return calendar


class PreviewProjectInitializer:
    """Initialise a newly-created project with real structured metadata."""

    def __init__(self, repositories: PreviewRepositories) -> None:
        self.repositories = repositories

    def __call__(self, scope: BackendScope, name: str) -> None:
        seed_project_root_wbs(self.repositories, scope=scope, name=name)
        seed_presentation(self.repositories, scope)
        seed_interchange_mappings(self.repositories, scope)
        seed_default_calendar(
            self.repositories,
            scope=scope,
            calendar_id=_project_calendar_id(scope.project_id),
            name=PREVIEW_DEFAULT_CALENDAR_NAME,
            working_weekdays=PREVIEW_DEFAULT_WORKING_WEEKDAYS,
            system=CalendarSystem.GREGORIAN,
        )


def _to_activity(scope: BackendScope, item, wbs_id: str) -> ActivityMaster:
    return ActivityMaster(
        scope=scope,
        activity_id=item.activity_id,
        duration_value=Decimal(item.duration),
        duration_unit=DurationUnit.WORKING_DAY,
        actual_start=item.actual_start,
        actual_finish=item.actual_finish,
        remaining_duration=item.remaining_duration,
        percent_complete=item.percent_complete,
        planned_finish=None,
        leveling_priority=item.leveling_priority,
        original_duration=item.duration,
        name=item.name,
        short_name=item.short_name,
        activity_type=item.activity_type,
        status=item.status,
        status_code=item.status_code,
        wbs_id=wbs_id,
    )


def _to_relationship(scope: BackendScope, item) -> RelationshipMaster:
    return RelationshipMaster(
        scope=scope,
        relationship_id=item.relationship_id,
        predecessor_id=item.predecessor_id,
        successor_id=item.successor_id,
        relationship_type=item.relationship_type,
        lag_value=Decimal(item.lag),
        lag_unit=DurationUnit.WORKING_DAY,
    )


def publish_fixture_snapshot(
    repositories: PreviewRepositories,
    fixture: DemoProjectFixture,
    scope: BackendScope,
) -> None:
    publisher = AuthoritativeScheduleSnapshotPublisher(
        composer=AuthoritativeScheduleInputComposer(
            activity_repository=repositories.activities,
            relationship_repository=repositories.relationships,
            constraint_repository=repositories.constraints,
            calendar_repository=repositories.calendars,
            calendar_assignment_repository=repositories.calendar_assignments,
            calendar_snapshot_repository=repositories.calendar_snapshots,
            resource_assignment_repository=repositories.resource_assignments,
            resource_period_repository=repositories.resource_periods,
            project_schedule_settings_repository=repositories.settings,
            # Live read of the Time Periods tab, bound to the same preferences row
            # the Administration window writes (G57530-01 §4 p. 39).
            time_periods_policy=time_periods_policy_from_store(
                repositories.administration
            ),
            wbs_repository=repositories.wbs,
        ),
        snapshot_repository=repositories.snapshots,
        calculation_context_repository=repositories.contexts,
        transaction_manager=repositories.transaction_manager,
        rules_version=PREVIEW_RULES_VERSION,
        engine_version=PREVIEW_ENGINE_VERSION,
        clock=lambda: fixture.snapshot_clock,
        snapshot_id_factory=lambda: fixture.snapshot_id,
    )
    publisher.publish(
        scope,
        timezone_name=fixture.timezone_name,
        actor_id="preview-seed",
        request_id=f"preview-seed:{fixture.project_id}",
    )


def seed_code_dictionary(
    repositories: PreviewRepositories,
    fixture: DemoProjectFixture,
    scope: BackendScope,
) -> None:
    """Persist the activity code dictionary the Application preference displays.

    Help p.81 ("Define how to display codes") switches a code value between its
    ID and its description, and p.11 says the setting reaches the table columns.
    A switch needs both spellings of one stored fact, so the demo projects get
    two codes built from data they already carry: DISCIPLINE from the WBS group
    each activity sits in, and ACTIVITY_STATUS from its own status. Nothing here
    invents a row-level fact: the value is the group's initials and the
    description is the group's name.
    """

    def initials(label: str) -> str:
        words = [word for word in re.split(r"[^0-9A-Za-z]+", label) if word and not word.isdigit()]
        return ("".join(word[0] for word in words).upper()[:6]) or "GEN"

    def discipline(group: str) -> str:
        label = re.sub(r"^\s*\d+[.\s]*", "", group).strip() or group
        ordinal = re.match(r"\s*(\d+)", group)
        value = initials(label)
        taken = disciplines.get(value)
        if taken is not None and taken != label:
            value = f"{value}{ordinal.group(1)}" if ordinal else f"{value}{len(disciplines) + 1}"
            disciplines.setdefault(value, label)
        else:
            disciplines.setdefault(value, label)
        return value

    disciplines: dict[str, str] = {}
    statuses: dict[str, str] = {}
    assigned: list[tuple[str, str, str]] = []
    for item in fixture.activities:
        group = (item.wbs or "").strip()
        if group:
            assigned.append((item.activity_id, "DISCIPLINE", discipline(group)))
        status_name = str(getattr(item.status, "name", "") or "").replace("_", " ").strip().title()
        if status_name:
            value = initials(status_name)
            statuses.setdefault(value, status_name)
            assigned.append((item.activity_id, "ACTIVITY_STATUS", value))

    for code_id, name, values in (
        ("DISCIPLINE", "Discipline", disciplines),
        ("ACTIVITY_STATUS", "Activity Status", statuses),
    ):
        if not values:
            continue
        repositories.code_service.save(
            P6CodeDefinition(
                scope=scope,
                code_id=code_id,
                name=name,
                subject_area="ACTIVITY",
                scope_kind="PROJECT",
                scope_key=scope.project_id,
                values=tuple(
                    P6CodeValue(value_id=value, value=value, description=description)
                    for value, description in sorted(values.items())
                ),
            )
        )
    for owner_id, code_id, value_id in assigned:
        repositories.code_assignment_service.save(
            P6CodeAssignment(
                scope=scope,
                code_id=code_id,
                value_id=value_id,
                owner_type="ACTIVITY",
                owner_id=owner_id,
            )
        )


def seed_demo_project(
    repositories: PreviewRepositories,
    store: PreviewStore,
    fixture: DemoProjectFixture,
) -> None:
    scope = BackendScope(PREVIEW_TENANT_ID, fixture.project_id, fixture.revision)
    seed_presentation(repositories, scope)
    seed_interchange_mappings(repositories, scope)
    seed_resource_capacities(repositories, fixture, scope)
    seed_resource_rates(repositories, fixture, scope)
    seed_resource_master(repositories, fixture, scope)
    seed_activity_steps(repositories, fixture, scope)
    calendar = seed_default_calendar(
        repositories,
        scope=scope,
        calendar_id=fixture.calendar_id,
        name=fixture.calendar_name,
        working_weekdays=fixture.working_weekdays,
        system=fixture.calendar_system,
        holidays=fixture.holiday_dates,
    )
    snapshot = repositories.calendar_snapshots.get(calendar)
    if snapshot is None:
        raise PreviewRuntimeError("PREVIEW_FIXTURE_CALENDAR_SNAPSHOT_MISSING")
    if "system" not in snapshot.snapshot:
        raise PreviewRuntimeError("PREVIEW_FIXTURE_CALENDAR_SYSTEM_MISSING")
    seed_working_time_calendar(
        repositories,
        scope=scope,
        calendar_id=f"{fixture.calendar_id}-TIME",
        name=f"{fixture.calendar_name} split shifts",
        working_weekdays=fixture.working_weekdays,
        system=fixture.calendar_system,
        holidays=fixture.holiday_dates,
    )

    settings = ProjectScheduleSettings(
        scope=scope,
        mode=_date_based_mode(),
        project_calendar=CalendarReference(
            calendar.calendar_id,
            calendar.calendar_version,
            calendar.kind,
            fixture.calendar_system,
        ),
        project_start=fixture.project_start,
        project_finish=None,
        schedule_options=ScheduleOptions(data_date=fixture.data_date),
        project_leveling_priority=DEFAULT_PROJECT_LEVELING_PRIORITY,
    )
    repositories.settings.save(settings, expected_revision=0)

    wbs_by_activity = seed_wbs_nodes(repositories, fixture, scope)
    for item in fixture.activities:
        repositories.activities.save(
            _to_activity(scope, item, wbs_by_activity[item.activity_id])
        )
    for item in fixture.relationships:
        repositories.relationships.save(_to_relationship(scope, item))
    seed_code_dictionary(repositories, fixture, scope)
    publish_fixture_snapshot(repositories, fixture, scope)

    store.insert_project(
        tenant_id=PREVIEW_TENANT_ID,
        project_id=fixture.project_id,
        name=fixture.name,
        revision=fixture.revision,
        wbs_by_activity=dict(fixture.wbs),
        demo=True,
        created_at=fixture.snapshot_clock,
        start_date=fixture.project_start.isoformat(),
        date_system=fixture.calendar_system.value,
        primary_calendar_id=fixture.calendar_id,
        business_domain=fixture.business_domain,
    )
    store.add_members(PREVIEW_TENANT_ID, fixture.project_id, DEMO_PROJECT_MEMBER_USER_IDS)


def _date_based_mode():
    from construction_pm.scheduling.authoritative_schedule import (
        AuthoritativeScheduleMode,
    )

    return AuthoritativeScheduleMode.DATE_BASED


def seed_database(connection: sqlite3.Connection) -> None:
    """Seed a new guarded preview database. Called only by storage.open_*."""

    repositories = PreviewRepositories.create(connection)
    store = PreviewStore(connection)
    form_repository = SQLiteFormBuilderRepository(connection)
    form_binding_provider = PreviewFormBindingProvider(
        store,
        repositories.activities,
        repositories.wbs,
        repositories.resource_assignments,
    )
    # The account type says a Free User may only complete forms; this store says
    # which ones. The preview database owns its schema, so the table is created
    # additively here and an existing preview keeps every account it holds.
    free_form_store = SqlFreeUserFormStore.for_preview(connection)
    free_form_store.ensure_schema()
    form_builder_api = FormBuilderAPI(
        form_repository,
        default_project_policy(),
        binding_provider=form_binding_provider,
        clock=PreviewClock().now,
        free_form_store=free_form_store,
    )
    seed_organization_library(form_repository, PREVIEW_TENANT_ID, "preview-admin")
    for fixture in DEMO_PROJECTS:
        seed_demo_project(repositories, store, fixture)
    # The three DEMO/SYNTHETIC reference projects come from the frozen bundle,
    # not from a hand-written fixture. They are ordinary projects in the same
    # repositories and use the same canonical schedule engine.
    ensure_reference_projects(
        repositories,
        store,
        tenant_id=PREVIEW_TENANT_ID,
        member_user_ids=DEMO_PROJECT_MEMBER_USER_IDS,
    )
    connection.commit()


def build_calendar_registry(connection: sqlite3.Connection) -> CalendarResolverRegistry:
    """Read every persisted calendar definition into one fail-closed registry.

    Calendar exceptions become local exception layers and persisted work-hour
    rules are applied to the stored snapshot, so a workweek edit changes the
    resolver the schedule actually uses. Working-day and working-time calendars
    are both registered; base-calendar references are bound after every calendar
    has been read so the order of rows cannot matter. Ambiguous or unsupported
    rules still fail closed instead of being ignored.
    """

    exception_table = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        ("calendar_exception",),
    ).fetchone()
    exception_repository = (
        SQLiteCalendarExceptionRepository(connection)
        if exception_table is not None
        else None
    )
    work_hour_table = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        ("calendar_work_hour_rule",),
    ).fetchone()
    work_hour_repository = (
        SQLiteCalendarWorkHourRepository(connection)
        if work_hour_table is not None
        else None
    )

    scopes = connection.execute(
        "SELECT DISTINCT tenant_id, project_id, project_revision FROM calendar_master "
        "ORDER BY tenant_id, project_id, project_revision"
    ).fetchall()
    master_repository = SQLiteCalendarMasterRepository(connection)
    snapshot_repository = SQLiteCalendarSnapshotRepository(connection)
    day_resolvers: dict[str, WorkingTimeResolver] = {}
    time_resolvers: dict[str, TimeAwareWorkingTimeResolver] = {}
    canonical_by_key: dict[str, dict[str, object]] = {}
    exception_layers: dict[str, CalendarExceptionLayers] = {}
    exception_signature_by_key: dict[str, tuple[dict[str, object], ...]] = {}
    base_references: dict[str, CalendarReference] = {}
    pending_bases: list[tuple[str, str, str, str]] = []

    for tenant_id, project_id, revision in scopes:
        scope = BackendScope(str(tenant_id), str(project_id), int(revision))
        for calendar in master_repository.list(scope):
            if calendar.kind not in {"working-day", "working-time"}:
                raise PreviewRuntimeError(
                    "PREVIEW_CALENDAR_KIND_UNSUPPORTED",
                    f"Unsupported calendar kind {calendar.kind} for "
                    f"{calendar.calendar_id}@{calendar.calendar_version}.",
                )
            record = snapshot_repository.get(calendar)
            if record is None:
                raise PreviewRuntimeError(
                    "PREVIEW_CALENDAR_SNAPSHOT_MISSING",
                    f"No immutable snapshot exists for {calendar.calendar_id}@"
                    f"{calendar.calendar_version}.",
                )
            try:
                definition = (
                    WorkingTimeCalendar.from_canonical_snapshot(record.snapshot)
                    if calendar.kind == "working-time"
                    else WorkingCalendar.from_canonical_snapshot(record.snapshot)
                )
            except (TypeError, ValueError) as exc:
                raise PreviewRuntimeError(
                    "PREVIEW_CALENDAR_SNAPSHOT_INVALID",
                    f"Calendar snapshot for {calendar.calendar_id}@"
                    f"{calendar.calendar_version} is invalid.",
                ) from exc
            if work_hour_repository is not None:
                rules = {
                    kind: tuple(
                        work_hour_repository.list(
                            scope, calendar.calendar_id, calendar.calendar_version, kind
                        )
                    )
                    for kind in (
                        "standard_work_week",
                        "standard_detailed_work_hours",
                        "detailed_work_hours",
                        "total_work_hours",
                    )
                }
                try:
                    definition, _ = apply_weekly_work_hour_rules(definition, rules)
                except ValueError as exc:
                    raise PreviewRuntimeError(
                        "PREVIEW_CALENDAR_WORK_HOURS_INVALID",
                        f"Calendar work hours for {calendar.calendar_id}@"
                        f"{calendar.calendar_version} cannot be applied: {exc}.",
                    ) from exc
            canonical = definition.canonical_snapshot()
            key = f"{calendar.calendar_id}@{calendar.calendar_version}"
            existing = canonical_by_key.get(key)
            if existing is not None and existing != canonical:
                raise PreviewRuntimeError(
                    "PREVIEW_CALENDAR_CONFLICT",
                    f"Calendar key {key} resolves to different snapshots in two scopes.",
                )
            canonical_by_key[key] = canonical
            if calendar.kind == "working-time":
                time_resolvers[key] = TimeAwareWorkingTimeResolver(definition)
            else:
                day_resolvers[key] = WorkingTimeResolver(definition)
            if calendar.base_calendar_id is not None or calendar.base_calendar_version is not None:
                if not calendar.base_calendar_id or not calendar.base_calendar_version:
                    raise PreviewRuntimeError(
                        "PREVIEW_CALENDAR_INHERITANCE_INVALID",
                        f"Incomplete base reference on {key}.",
                    )
                pending_bases.append(
                    (key, calendar.base_calendar_id, calendar.base_calendar_version, definition.system.value)
                )

            if exception_repository is None:
                continue
            persisted = exception_repository.list(
                scope, calendar.calendar_id, calendar.calendar_version
            )
            if not persisted:
                continue
            try:
                local_exceptions = tuple(
                    persisted_exception_to_kernel(item) for item in persisted
                )
            except CalendarExceptionKernelError as exc:
                raise PreviewRuntimeError(
                    "PREVIEW_CALENDAR_EXCEPTION_INVALID",
                    f"Calendar exception for {key} cannot be consumed: {exc}.",
                ) from exc
            signature = tuple(item.canonical_snapshot() for item in persisted)
            previous = exception_signature_by_key.get(key)
            if previous is not None and previous != signature:
                raise PreviewRuntimeError(
                    "PREVIEW_CALENDAR_EXCEPTION_CONFLICT",
                    f"Calendar key {key} has different exception layers in two scopes.",
                )
            exception_signature_by_key[key] = signature
            exception_layers[key] = CalendarExceptionLayers(local=local_exceptions)

    kinds_by_key = {
        **{key: "working-time" for key in time_resolvers},
        **{key: "working-day" for key in day_resolvers},
    }
    for key, base_id, base_version, system in pending_bases:
        parent_key = f"{base_id}@{base_version}"
        if parent_key not in kinds_by_key:
            raise PreviewRuntimeError(
                "PREVIEW_CALENDAR_BASE_NOT_FOUND",
                f"Base calendar {parent_key} for {key} is not registered.",
            )
        base_references[key] = CalendarReference(
            base_id, base_version, kinds_by_key[parent_key], CalendarSystem(system)
        )

    return CalendarResolverRegistry(
        day_resolvers=day_resolvers,
        time_resolvers=time_resolvers,
        exception_layers=exception_layers,
        base_calendar_references=base_references,
    )


def _uses_reference_measurement_calendar(
    connection: sqlite3.Connection, scope: BackendScope
) -> bool:
    """True only for a project imported from the frozen reference bundle.

    The reference workbook dates baseline activities on Sundays although no
    assigned calendar works Sunday. Its baseline dates are calendar-day
    offsets, so earned-value measurement uses the seven-day union calendar for
    these demo projects. The number is still calculated from stored dates and
    budgets; only the calendar used to interpret them changes, and the import
    manifest records the source inconsistency.
    """
    row = connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='cubi_reference_import'"
    ).fetchone()
    if row is None:
        return False
    found = connection.execute(
        "SELECT 1 FROM cubi_reference_import WHERE tenant_id=? AND project_id=?",
        (scope.tenant_id, scope.project_id),
    ).fetchone()
    return found is not None


@dataclass(frozen=True)
class PreviewWorkspaceReadProvider:
    """Build the authorized workspace envelope from persisted preview state.

    ``wbs_repository`` switches the projection to the canonical WBS contract
    (v2). Without it the adapter keeps the legacy v1 display mapping that is
    still stored in preview project metadata.
    """

    activity_repository: object
    field_service: object
    layout_repository: object
    schedule_facts_provider: WorkspaceScheduleFactsProvider
    store: PreviewStore
    formula_column_service: object | None = None
    wbs_repository: object | None = None
    relationship_repository: object | None = None
    # RES-006: the resource register behind the preview store, so the workspace read can
    # resolve an activity's Primary Resource id to its name instead of reporting the id
    # under a name column.
    resource_repository: object | None = None

    def read(
        self,
        scope: BackendScope,
        *,
        auth_context: AuthorizationContext | None = None,
    ) -> Mapping[str, object] | None:
        from construction_pm.p6_layout_definition_repository import (
            SQLiteP6LayoutRepository,
        )
        from construction_pm.p6_field_registry_repository import (
            P6FieldRegistryApplicationService,
        )

        if not isinstance(self.field_service, P6FieldRegistryApplicationService):
            raise PreviewRuntimeError("PREVIEW_FIELD_SERVICE_INVALID")
        if not isinstance(self.layout_repository, SQLiteP6LayoutRepository):
            raise PreviewRuntimeError("PREVIEW_LAYOUT_REPOSITORY_INVALID")
        if self.wbs_repository is not None:
            provider = PersistedWorkspaceReadProvider(
                activity_repository=self.activity_repository,  # type: ignore[arg-type]
                field_service=self.field_service,
                layout_repository=self.layout_repository,
                formula_column_service=self.formula_column_service,  # type: ignore[arg-type]
                schedule_facts_provider=self.schedule_facts_provider,
                wbs_repository=self.wbs_repository,  # type: ignore[arg-type]
                relationship_repository=self.relationship_repository,  # type: ignore[arg-type]
                resource_repository=self.resource_repository,  # type: ignore[arg-type]
            )
            return provider.read(scope, auth_context=auth_context)
        provider = PersistedWorkspaceReadProvider(
            activity_repository=self.activity_repository,  # type: ignore[arg-type]
            field_service=self.field_service,
            layout_repository=self.layout_repository,
            formula_column_service=self.formula_column_service,  # type: ignore[arg-type]
            schedule_facts_provider=self.schedule_facts_provider,
            wbs_by_activity=self.store.wbs_for(scope.tenant_id, scope.project_id),
            resource_repository=self.resource_repository,  # type: ignore[arg-type]
        )
        return provider.read(scope, auth_context=auth_context)


def mounted_ai_assistant_orchestrator(app: object) -> object | None:
    """Follows the transport wrappers down to the assistant surface the composition mounted.

    The preview stack layers the WSGI app several times, so a flat attribute read reports an
    unmounted surface for a composition that did mount it. Only wrapper links are followed and
    each node is visited once, so a cycle cannot spin here.
    """
    pending: list[object] = [app]
    seen: set[int] = set()
    while pending and len(seen) < 64:
        node = pending.pop(0)
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        routes = getattr(node, "_routes", None)
        if routes is not None and hasattr(routes, "_ai_assistant_orchestrator"):
            return getattr(routes, "_ai_assistant_orchestrator")
        for attr in ("_app", "app"):
            inner = getattr(node, attr, None)
            if inner is not None and inner is not node:
                pending.append(inner)
    return None


class PreviewAIPermissionAdapter:
    """Default-deny preview grant adapter bound to an active server-side session."""

    def __init__(self, sessions: object, store: PreviewStore) -> None:
        self.sessions = sessions
        self.store = store

    def allowed(self, proposal: AIActionProposal, *, subject_id: str | None = None) -> bool:
        if not isinstance(subject_id, str) or not subject_id.strip():
            return False
        active_session = getattr(self.sessions, "active_for_user", lambda _user: None)(subject_id)
        if (
            active_session is None
            or active_session.user_id != subject_id
            or active_session.tenant_id != proposal.tenant_id
        ):
            return False
        project = self.store.get_for_user(proposal.tenant_id, proposal.project_id, subject_id)
        if project is None or str(project.revision) != proposal.project_revision_id:
            return False
        if proposal.action == "read" and not proposal.requires_human_approval:
            # ``action`` and ``requires_human_approval`` are copied from the registered
            # tool definition, never from the caller, so this branch can only admit a tool
            # that declares itself a read. The read still runs through the same role-based
            # authorization the panel's own REST reads use: the adapter decides whether the
            # subject may ask, the application service decides what that subject may see.
            return True
        if proposal.action != "create" or not proposal.requires_human_approval:
            return False
        if proposal.tool_name == "activity.create":
            return proposal.resource_domain == "activities" and bool(
                {"planner", "project_admin"} & set(active_session.roles)
            )
        if proposal.tool_name == "project.plan.create":
            return proposal.resource_domain == "projects" and "project_admin" in active_session.roles
        return False


@dataclass
class PreviewRuntime:
    database: Path
    web_root: Path | None
    connection: sqlite3.Connection
    store: PreviewStore
    sessions: PreviewSessionRepository
    lifecycle_api: ProjectLifecycleAPI
    policy: RoleBasedAuthorizationPolicy
    app: ProjectLifecycleWsgiApp
    clock: PreviewClock
    ai_assistant_enabled: bool = False
    ai_actions_enabled: bool = False
    # Whether the mounted routes actually hold an assistant turn orchestrator. Read back
    # from the composition, because the environment flag alone cannot tell a refused
    # mount from a successful one.
    ai_assistant_turn_composed: bool = False
    ai_tool_names: tuple[str, ...] = ()
    # The definitions the composition actually handed the runtime, not a copy of
    # the factory list: a tool built but never registered is invisible here too.
    ai_action_tools: tuple[AIActionToolDefinition, ...] = ()
    # The scenario services are carried so a caller (test or UI probe) reaches the same
    # objects the mounted routes call, never a second instance over the same store.
    scenario_service: object | None = None
    scenario_differences: object | None = None
    scenario_merge: object | None = None
    # Carried for the same reason: the Comparisons window's mount and the assistant's
    # ``schedule.compare`` are served by this one object, so a test can prove the identity
    # instead of trusting a comment.
    comparisons_service: object | None = None
    # Carried for the same reason as the comparison service above: the ``/cost/*`` routes and the
    # assistant's ``cost.read`` are served by this one CostAPI, so a test can prove that identity
    # over the booted composition instead of trusting a comment in this file.
    cost_api: object | None = None

    def close(self) -> None:
        self.connection.close()

    def health(self) -> dict[str, object]:
        projects = self.store.project_rows()
        activity_count = self.connection.execute(
            "SELECT COUNT(*) FROM activity_master WHERE tenant_id=?",
            (PREVIEW_TENANT_ID,),
        ).fetchone()
        capacity_count = self.connection.execute(
            "SELECT COUNT(*) FROM p6_resource_capacity_segment WHERE tenant_id=?",
            (PREVIEW_TENANT_ID,),
        ).fetchone()
        rate_count = self.connection.execute(
            "SELECT COUNT(*) FROM p6_resource_rate_fact WHERE tenant_id=?",
            (PREVIEW_TENANT_ID,),
        ).fetchone()
        resource_count = self.connection.execute(
            "SELECT COUNT(*) FROM p6_resource_master WHERE tenant_id=?",
            (PREVIEW_TENANT_ID,),
        ).fetchone()
        wbs_count = self.connection.execute(
            "SELECT COUNT(*) FROM wbs_master WHERE tenant_id=?",
            (PREVIEW_TENANT_ID,),
        ).fetchone()
        return {
            "status": "ok",
            "mode": "local-full-stack-preview",
            "seed_version": PREVIEW_SEED_VERSION,
            "tenant_id": PREVIEW_TENANT_ID,
            "project_count": len(projects),
            "demo_project_count": sum(1 for item in projects if item["demo"]),
            "activity_count": int(activity_count[0]) if activity_count else 0,
            "wbs_node_count": int(wbs_count[0]) if wbs_count else 0,
            "capacity_segment_count": int(capacity_count[0]) if capacity_count else 0,
            "rate_fact_count": int(rate_count[0]) if rate_count else 0,
            "resource_count": int(resource_count[0]) if resource_count else 0,
            "session_count": self.sessions.count(),
            "assistant": {
                "enabled": self.ai_assistant_enabled,
                "actions_enabled": self.ai_actions_enabled,
                "turn_surface_composed": self.ai_assistant_turn_composed,
                # The native turn surface is provider-free, so it was never the same fact as
                # a configured chat provider. Reporting the environment flag twice let the
                # panel read "provider configured" while no provider client exists here.
                "provider_environment_complete": all(
                    os.environ.get(key, "").strip()
                    for key in ("CUBI_AI_API_KEY", "CUBI_AI_BASE_URL", "CUBI_AI_MODEL")
                ),
                "available_tools": list(self.ai_tool_names),
            },
            "private_owner_login_enabled": bool(
                os.environ.get("CUBI_PREVIEW_PRIVATE_ACCESS_TOKEN", "").strip()
            ),
        }

    def projects_for_user(self, user_id: str) -> tuple[ProjectSummary, ...]:
        return self.store.list_for_user(PREVIEW_TENANT_ID, user_id)


def open_preview_runtime(
    database: Path,
    *,
    web_root: Path | None = None,
    reset: bool = False,
) -> PreviewRuntime:
    database = Path(database).expanduser().resolve()
    try:
        connection = open_preview_database(
            database,
            seed=seed_database,
            reset=reset,
        )
    except PreviewDatabaseError as exc:
        raise PreviewRuntimeError(exc.code, str(exc)) from exc

    repositories = PreviewRepositories.create(connection)
    store = PreviewStore(connection)
    # Copy any pre-existing ``project_expense`` rows into the authoritative
    # register. Non-destructive: the legacy table is left untouched, so this is
    # safe to re-run and safe to roll back by reverting the composition.
    repositories.cost.migrate_legacy_expenses()
    # Cut/Copy/Paste/Delete journal. Idempotent DDL so a preview database that
    # predates this feature gains the tables on open, exactly like the
    # PostgreSQL migration registry does for production.
    ActivityOperationStore(connection, placeholder="?").initialize()
    # Idempotent for a database that already holds the bundle and a no-op for
    # every project row that already exists, so a fixed preview database
    # created before this feature gains the reference projects on next open
    # without a seed-version bump or a reset.
    ensure_reference_projects(
        repositories,
        store,
        tenant_id=PREVIEW_TENANT_ID,
        member_user_ids=DEMO_PROJECT_MEMBER_USER_IDS,
    )
    form_repository = SQLiteFormBuilderRepository(connection)
    form_binding_provider = PreviewFormBindingProvider(
        store,
        repositories.activities,
        repositories.wbs,
        repositories.resource_assignments,
    )
    free_form_store = SqlFreeUserFormStore.for_preview(connection)
    free_form_store.ensure_schema()
    form_builder_api = FormBuilderAPI(
        form_repository,
        default_project_policy(),
        binding_provider=form_binding_provider,
        directory_provider=PreviewFormDirectory(store),
        clock=PreviewClock().now,
        free_form_store=free_form_store,
    )
    seed_organization_library(form_repository, PREVIEW_TENANT_ID, "preview-admin")
    sessions = PreviewSessionRepository()
    policy = default_project_policy()
    public_demo = os.environ.get("CUBI_PREVIEW_PUBLIC_DEMO", "").strip().lower() in {
        "1", "true", "yes",
    }
    project_repository = PreviewProjectRepository(
        store,
        initializer=PreviewProjectInitializer(repositories),
        # On the hosted public demo, newly-created projects belong only to their
        # creator. The seeded fixture projects remain shared and read-only.
        member_user_ids=() if public_demo else DEMO_PROJECT_MEMBER_USER_IDS,
    )
    # G57530-01 §4 p. 39: every surface that mints one of the tab's five
    # project-scoped codes shares this policy over the same preferences row
    # the Admin Preferences window writes, live rather than at process start.
    id_lengths_policy = policy_from_administration_store(
        repositories.administration
    )
    # G57530-01 §4 pp. 38-39: the Data Limits tab of the same dialog. Read live
    # over the row the Administration window writes, so a saved ceiling applies to
    # the next added or edited element rather than at process start.
    data_limits_policy = data_limits_policy_from_store(
        repositories.administration
    )
    # G57530-01 §4 p. 39: the Time Periods tab of the same dialog. Read live over
    # the same preferences row, so a saved Hours per Time Period change applies to
    # the next composed schedule rather than at process start.
    time_periods_policy = time_periods_policy_from_store(
        repositories.administration
    )
    # G57530-01 §4 p. 38 with ch. 14 printed p. 72: the General tab's Code Separator,
    # read live over the same preferences row, so a saved separator gives the next code
    # written its hierarchy levels (ADM-004d).
    general_settings_policy = general_settings_policy_from_store(
        repositories.administration
    )
    # G57530-01 §9 pp. 58/79: the Users dialog's resource grant, read live over the
    # connection the Administration window writes. p. 58, "By default, new users do
    # not have access to resources", is enforced on the dictionary here instead of
    # only being remembered as a checkbox value.
    resource_security = resource_security_from_connection(connection)
    # The project collaboration row: the account type says who the person is, this
    # store says what that person may do inside one project. The preview database
    # keeps the same membership table the project list and project-open gate read,
    # so an assignment made here takes effect on the next request.
    project_access_store = SqlProjectAccessStore.for_preview(connection)
    project_access_store.ensure_schema()
    project_access = ProjectAccessService(
        project_access_store,
        directory=IdentityAccountDirectory(SQLiteIdentityStore(connection)),
    )
    lifecycle_service = ProjectLifecycleService(
        sessions,
        project_repository,
        policy,
        cost_accounts=repositories.cost_accounts,
        obs_nodes=repositories.obs_nodes,
        access=project_access,
        # Same store, same tab: the served preview bounds a register create with the application-wide
        # ID Lengths row so what a witness measures here is what production enforces.
        id_lengths=id_lengths_policy,
    )
    lifecycle_api = ProjectLifecycleAPI(lifecycle_service)

    # A snapshot that carries resource-dependent activity facts or stored
    # leveling options must be evaluated with the persisted assignment/period
    # demand; otherwise the evaluator fails closed. The workspace read uses the
    # same persisted resolver Schedule Query's own provider is wired with in the
    # production composition (production_runtime.py builds it identically), so
    # a Level Resources run that stored leveling settings can never turn the
    # next workspace read into a 400.
    # One read boundary over the assignment tables, shared by the leveling resolver and the Resource /
    # Cost check seam below, so the Preview never builds a second instance of either.
    schedule_resource_read_api = P6ResourceReadAPI(
        repositories.resource_assignment_service,
        repositories.resource_period_service,
        repositories.resource_spread_service,
        policy,
    )
    resource_leveling_input_resolver = build_persisted_resource_leveling_input_resolver(
        resource_read_api=schedule_resource_read_api,
        calendar_master_repository=repositories.calendars,
        calendar_snapshot_repository=repositories.calendar_snapshots,
        calendar_exception_repository=repositories.calendar_exceptions,
        calendar_work_hours_repository=repositories.calendar_work_hours,
        time_periods_policy=time_periods_policy,
    )
    # Built here rather than with the rest of the baseline family below because the schedule query
    # provider needs both reads to answer Check Schedule's Late Activities row. They are the same two
    # authorized APIs the rest of the Preview serves, over the same repositories and the same policy.
    baseline_activity_api = P6BaselineActivityAPI(
        repositories.baseline_activities,
        repositories.baselines,
        policy,
    )
    baseline_assignment_api = P6BaselineAssignmentAPI(
        P6BaselineAssignmentService(
            repository=repositories.baseline_assignments,
            baseline_repository=repositories.baselines,
            baseline_activity_repository=repositories.baseline_activities,
            transaction_manager=repositories.transaction_manager,
        ),
        policy,
    )
    query_provider = AuthoritativeScheduleQueryProvider(
        snapshot_repository=repositories.snapshots,
        calendar_registry_factory=lambda: build_calendar_registry(connection),
        calculation_context_repository=repositories.contexts,
        leveling_input_resolver=resource_leveling_input_resolver,
        # SCH-006: the Preview store is the one place a count can be compared against
        # the rows the browser is about to show, so the stored half of the chain is
        # measured here too rather than left unreported.
        stored_activity_counter=lambda scope: persisted_activity_count(
            repositories.activities, scope
        ),
        # Check Schedule's Resource / Cost row (Help p. 124) needs the assignment and expense tables,
        # which no immutable snapshot carries. Both reads go through their authorized API over the same
        # policy the rest of the Preview uses, so the sheet the operator sees here answers the row the
        # production composition answers.
        assignment_facts_resolver=build_schedule_assignment_facts_resolver(
            schedule_resource_read_api,
            P6ExpenseAPI(repositories.expense_service, policy),
        ),
        # Late Activities (Help p. 52) asks which baseline is the project baseline and what finish it
        # gives each activity; neither is in an immutable snapshot. Same two authorized reads the rest
        # of the Preview serves, so the sheet answers the row production answers.
        baseline_facts_resolver=build_schedule_baseline_facts_resolver(
            baseline_assignment_api, baseline_activity_api
        ),
    )
    facts_provider = PublishedScheduleFactsProvider(repositories.snapshots, query_provider)
    legacy_workspace_provider = PreviewWorkspaceReadProvider(
        activity_repository=repositories.activities,
        field_service=repositories.field_service,
        layout_repository=repositories.layouts,
        formula_column_service=repositories.formula_column_service,
        schedule_facts_provider=facts_provider,
        store=store,
        resource_repository=repositories.resources,
    )
    workspace_service = WorkspaceControlRoomReadService(
        legacy_workspace_provider, policy
    )
    canonical_workspace_provider = PreviewWorkspaceReadProvider(
        activity_repository=repositories.activities,
        field_service=repositories.field_service,
        layout_repository=repositories.layouts,
        formula_column_service=repositories.formula_column_service,
        schedule_facts_provider=facts_provider,
        store=store,
        wbs_repository=repositories.wbs,
        relationship_repository=repositories.relationships,
        resource_repository=repositories.resources,
    )
    workspace_v2_service = WorkspaceControlRoomReadService(
        canonical_workspace_provider, policy
    )
    # Named because the bid tools read the identical register the P0 HTTP surface serves:
    # an RFQ issued through that API is what the assistant compares, not a second copy.
    backend_p0_repository = InMemoryBackendP0Repository()
    backend_api = BackendP0API(
        BackendP0ApplicationService(
            repository=backend_p0_repository,
            transaction_manager=repositories.transaction_manager,
            authorization_policy=policy,
        ),
        workspace_read_service=workspace_service,
    )
    # One administration service for both surfaces: the Admin, Currencies window and the
    # bid tools must report the same base currency and the same rates, and the bid tools
    # hand this service the grant the Gateway already checked.
    administration_service = AdministrationApplicationService(
        repositories.administration, policy, repositories.transaction_manager
    )

    publisher = AuthoritativeScheduleSnapshotPublisher(
        composer=AuthoritativeScheduleInputComposer(
            activity_repository=repositories.activities,
            relationship_repository=repositories.relationships,
            constraint_repository=repositories.constraints,
            calendar_repository=repositories.calendars,
            calendar_assignment_repository=repositories.calendar_assignments,
            calendar_snapshot_repository=repositories.calendar_snapshots,
            resource_assignment_repository=repositories.resource_assignments,
            resource_period_repository=repositories.resource_periods,
            project_schedule_settings_repository=repositories.settings,
            # Live read of the Time Periods tab, bound to the same preferences row
            # the Administration window writes (G57530-01 §4 p. 39).
            time_periods_policy=time_periods_policy_from_store(
                repositories.administration
            ),
            wbs_repository=repositories.wbs,
        ),
        snapshot_repository=repositories.snapshots,
        calculation_context_repository=repositories.contexts,
        transaction_manager=repositories.transaction_manager,
        rules_version=PREVIEW_RULES_VERSION,
        engine_version=PREVIEW_ENGINE_VERSION,
    )
    # One authoritative reader for every project-scoped write boundary: the
    # preview store row that holds the exclusive checkout lease.
    checkout_lease = _PreviewCheckoutLease(store)
    snapshot_api = P6ScheduleSnapshotPublicationAPI(
        publisher,
        policy,
        repositories.settings,
        repositories.calendars,
        checkout_lease=checkout_lease,
    )
    baseline_api = P6BaselineAPI(
        P6BaselineApplicationService(
            repositories.baselines, repositories.transaction_manager
        ),
        policy,
        data_limits=data_limits_policy,
    )
    baseline_update_service = P6BaselineUpdateService(
        repository=repositories.baseline_activities,
        transaction_manager=repositories.transaction_manager,
        baseline_repository=repositories.baselines,
        current_source=repositories.current_activity_service,
    )
    baseline_update_api = P6BaselineUpdateAPI(
        baseline_update_service, policy
    )
    baseline_conversion_api = P6BaselineConversionAPI(
        P6BaselineConversionService(
            baseline_repository=repositories.baselines,
            baseline_activity_repository=repositories.baseline_activities,
            current_source=repositories.current_activity_service,
            transaction_manager=repositories.transaction_manager,
        ),
        policy,
    )
    baseline_capture_service = P6BaselineCaptureService(
        baseline_repository=repositories.baselines,
        baseline_activity_repository=repositories.baseline_activities,
        activity_repository=repositories.activities,
        assignment_repository=repositories.resource_assignments,
        expense_repository=repositories.expenses,
        schedule_source=PublishedScheduleCaptureSource(facts_provider),
        transaction_manager=repositories.transaction_manager,
        # Admin, Preferences, Earned Value tab: the technique a capture with no answer
        # stamps, read live over the row the Administration window writes.
        defaults_policy=earned_value_policy_from_store(repositories.administration),
    )
    baseline_capture_api = P6BaselineCaptureAPI(
        baseline_capture_service,
        policy,
    )
    # BASE-001 — Project > Maintain Baselines > Delete. Composition hands this API the same summary
    # register the preview's Summarize slice writes, so a deleted snapshot cannot stay listed there.
    baseline_delete_api = P6BaselineDeleteAPI(
        repositories.baselines,
        repositories.baseline_activities,
        repositories.baseline_assignments,
        policy,
        repositories.transaction_manager,
    )
    # SCH-003 — the per-relationship lag-calendar editor writes the rows the snapshot composer
    # reads (engineering pages.txt:32043-32048 names the four policies; the per-relationship
    # grammar is the documented divergence). Same registers, same lease, same calendar master
    # the preview already serves, so an edited override survives into the next published snapshot.
    relationship_lag_api = P6RelationshipLagAPI(
        assignment_repository=repositories.calendar_assignments,
        authorization_policy=policy,
        relationship_repository=repositories.relationships,
        calendar_repository=repositories.calendars,
        calendar_snapshot_repository=repositories.calendar_snapshots,
        settings_repository=repositories.settings,
        checkout_lease=checkout_lease,
    )

    def _evm_resolver(scope: BackendScope) -> WorkingTimeResolver:
        """Resolve the persisted project calendar for this EVM measurement."""
        settings = repositories.settings.get(scope)
        if settings is None:
            raise P6EarnedValueReadModelError("EVM_PROJECT_CALENDAR_REQUIRED")
        try:
            registry = build_calendar_registry(connection)
            resolver = registry.resolve(settings.project_calendar)
        except PreviewRuntimeError as exc:
            raise P6EarnedValueReadModelError(exc.code) from exc
        except (KeyError, TypeError, ValueError) as exc:
            raise P6EarnedValueReadModelError(
                "EVM_PROJECT_CALENDAR_UNRESOLVED"
            ) from exc
        # The DEMO/SYNTHETIC reference workbook dates several baseline
        # activities on Sundays even though the assigned Site (Mon-Sat) and
        # Office (Mon-Fri) calendars never work that day. Its baseline dates
        # are therefore calendar-day offsets rather than working-day offsets.
        # For the imported reference projects only, measurement uses the union
        # calendar (all seven days) so every stored baseline date is valid;
        # the schedule engine still evaluates each activity on its assigned
        # calendar and the run manifest keeps the CPM result unchanged.
        # Operator-owned projects never take this path.
        if _uses_reference_measurement_calendar(connection, scope):
            return WorkingTimeResolver(
                WorkingCalendar(working_weekdays=frozenset(range(7)))
            )
        return resolver

    activity_period_actuals = SQLiteP6ActivityPeriodActualRepository(connection)
    earned_value_service = P6EarnedValueReadModelService(
        baseline_activities=repositories.baseline_activities,
        activities=repositories.activities,
        actuals=activity_period_actuals,
        expenses=repositories.expenses,
        resolver_provider=_evm_resolver,
        wbs_repository=repositories.wbs,
        # Assignment cost decomposition is only valid when every
        # activity's assignment budget equals its baseline budget. The
        # reference workbook's activity budget covers labour, equipment
        # and non-resource cost while its assignments price only labour
        # and equipment, so decomposition would be a fabricated split.
        # EVM therefore measures at activity level; assignments remain
        # authoritative for the resource histogram and loading views.
        resource_assignments=None,
        # The same tab's ETC section and calculation mode, read at measurement time, so a
        # saved default reaches the next read without a restart.
        defaults_policy=earned_value_policy_from_store(repositories.administration),
    )
    earned_value_read_api = P6EarnedValueReadModelAPI(
        earned_value_service,
        policy,
    )
    leveling_log_store = SQLiteLevelingLogStore(connection)
    leveling_log_store.initialize()
    leveling_log_service = LevelingLogService(
        store=leveling_log_store,
        clock=lambda: datetime.now(timezone.utc),
    )
    earned_value_period_api = P6EarnedValuePeriodSeriesAPI(
        P6EarnedValuePeriodSeriesService(
            earned_value=earned_value_service,
            periods=repositories.financial_periods,
            actuals=activity_period_actuals,
        ),
        policy,
    )

    # Cash flow is a projection over the editable cost authority, so the same
    # repositories.cost store that backs /cost/expenses also backs the
    # read-only cash-flow endpoint. Amounts are summed server-side only.
    cash_flow_api = P6CashFlowAPI(
        P6CashFlowService(repositories.cost),
        policy,
    )

    # Built before the AI block because the report tools wrap this instance: two
    # ReportAPI objects over the same repositories would give the assistant and the
    # Reports window separate in-memory state for the same register.
    report_service = ReportApplicationService(
        repositories.reports,
        AuthoritativeReportDataset(
            repositories.activities,
            repositories.resources,
            repositories.risks,
        ),
        policy,
        repositories.transaction_manager,
    )
    report_api = ReportAPI(
        report_service,
        schedules=ReportScheduleService(
            repositories.report_schedules,
            repositories.reports,
            policy,
            repositories.transaction_manager,
        ),
        organizations=ReportOrganizationService(
            repositories.report_organizations,
            repositories.reports,
            policy,
            repositories.transaction_manager,
        ),
    )
    ai_assistant_enabled = os.environ.get("CUBI_AI_ENABLED", "").strip().lower() in {
        "1", "true", "yes",
    }
    # The proposal/approve/execute surface is deterministic and does not need a
    # chat provider. It can therefore be enabled on its own for managed preview
    # and CI without inventing provider credentials; the conversational endpoint
    # still fails closed unless CUBI_AI_ENABLED composes a real provider.
    ai_actions_enabled = ai_assistant_enabled or os.environ.get(
        "CUBI_AI_ACTIONS_ENABLED", ""
    ).strip().lower() in {"1", "true", "yes"}
    # Optional separation-of-duty policy: the proposer cannot approve their own
    # proposal. Off by default so a single-operator deployment keeps working.
    ai_require_distinct_approver = os.environ.get(
        "CUBI_AI_REQUIRE_DISTINCT_APPROVER", ""
    ).strip().lower() in {"1", "true", "yes"}
    ai_action_runtime = None
    ai_tool_names: tuple[str, ...] = ()
    ai_action_tools: tuple[AIActionToolDefinition, ...] = ()
    # The same append-only central audit register production uses, on the
    # preview's SQLite connection. Project, activity and baseline writes record
    # here and the Administration "Audit History" tab reads it back. Built at
    # function scope because the scenario services below and the AI action tools
    # both record through it, and the scenario routes run whether or not the
    # assistant is enabled.
    central_audit_store = SQLiteCentralAuditStore(connection)
    central_audit_api = CentralAuditAPI(central_audit_store, policy)
    central_audit_recorder = CentralAuditRecorder(central_audit_store)
    from construction_pm.scenario_api import ScenarioService
    from construction_pm.scenario_diff import ScenarioDifferenceService
    from construction_pm.scenario_merge import ScenarioMergeService
    from construction_pm.scenario_repository import SQLiteScenarioRepository

    scenario_store = SQLiteScenarioRepository(connection)
    scenario_service = ScenarioService(
        lifecycle=lifecycle_api,
        scenarios=scenario_store,
        wbs=repositories.wbs,
        activities=repositories.activities,
        relationships=repositories.relationships,
        baselines=repositories.baselines,
        baseline_activities=repositories.baseline_activities,
        baseline_role_assignments=repositories.baseline_assignments,
        # The Copy Baselines dialog's Copy column is bounded by the Admin Preferences tab
        # (G57535-02 corpus 30103-30107), and this is the one place in the product where a
        # documented project copy happens -- so the same policy object every other
        # ceiling-consuming surface above is wired to is wired here too.
        data_limits=data_limits_policy,
        # The same reasoning, for the sixth field of the sibling tab: the reflection create
        # is the one documented project copy whose new ID a stored Project ID maximum can
        # reach, so the ID Lengths policy is wired to this service too (G57530-01 ch. 4
        # printed p. 4 of 7, repeated as G57535-02 ch. 12 printed p. 6 of 49).
        id_lengths=id_lengths_policy,
        clock=PreviewClock().now,
        audit=central_audit_recorder,
    )
    scenario_differences = ScenarioDifferenceService(
        scenarios=scenario_store,
        lifecycle=lifecycle_api,
        wbs=repositories.wbs,
        activities=repositories.activities,
        relationships=repositories.relationships,
        clock=PreviewClock().now,
        audit=central_audit_recorder,
    )
    # Built here rather than where the HTTP boundary wraps it, because the assistant's
    # reflection reads (:mod:`construction_pm.ai_action_scenario_read_tools`) answer from
    # ``menu_state`` and ``merge_history`` and have to be served by the same object the
    # dialog merges with: two instances would be two authorities over one journal. The
    # constructor only stores these references and builds the two P6 boundaries over
    # them, so the move changes no behaviour.
    scenario_merge = ScenarioMergeService(
        lifecycle=lifecycle_api,
        scenarios=scenario_store,
        differences=scenario_differences,
        activities=repositories.activities,
        relationships=repositories.relationships,
        wbs=repositories.wbs,
        baselines=repositories.baselines,
        transactions=repositories.transaction_manager,
        policy=policy,
        checkout_lease=checkout_lease,
        baseline_capture=baseline_capture_api,
        clock=PreviewClock().now,
        audit=central_audit_recorder,
    )
    # The Comparisons service is composed here, at the family's only construction site, so the
    # window's mount below and the assistant's ``schedule.compare`` above answer from one object.
    # A recorded comparison is a persisted run, so two instances would be two authorities over one
    # journal of runs -- the same reason the tracking projection and the progress service are built
    # outside the assistant gate. The preview runtime already owns the scenario engine and its
    # store, so both are handed through instead of rebuilt: the difference the window shows is the
    # difference the merge dialog computed, over the store the reflection tools read back.
    preview_comparisons_service = compose_comparisons_service(
        activities=repositories.activities,
        wbs=repositories.wbs,
        relationships=repositories.relationships,
        lifecycle_api=lifecycle_api,
        audit_recorder=central_audit_recorder,
        clock=PreviewClock(),
        differences=scenario_differences,
        runs=scenario_store,
    )
    ai_schedule_compare_dependencies = (
        ScheduleCompareDependencies(comparisons=preview_comparisons_service)
        if preview_comparisons_service is not None
        else None
    )
    change_claim_repository = SQLiteChangeClaimRepository(connection)
    change_claim_api = ChangeClaimAPI(
        service=ChangeClaimService(change_claim_repository),
        repository=change_claim_repository,
        authorization=policy,
    )
    field_operation_repository = SQLiteFieldOperationRepository(connection)
    field_operations_api = FieldOperationAPI(
        service=FieldOperationService(field_operation_repository),
        repository=field_operation_repository,
        authorization=policy,
    )
    calendar_assignment_api = P6CalendarAssignmentAPI(
        assignment_repository=repositories.calendar_assignments,
        calendar_repository=repositories.calendars,
        snapshot_repository=repositories.calendar_snapshots,
        activity_repository=repositories.activities,
        authorization_policy=policy,
        # The AI runtime owns the execution transaction; the
        # assignment repository commits only on its own.
        transaction_manager=None,
    )
    # Composed outside the assistant gate because the platform's own Finance windows use these
    # services whether or not AI actions are switched on. The risk tools read the same summaries
    # so a candidate about an overrun cites the figure the engineer sees, instead of a second
    # computation over the tables.
    budget_api = BudgetAPI(
        BudgetApplicationService(
            repositories.budget,
            policy,
            repositories.transaction_manager,
        )
    )
    cost_api = CostAPI(
        CostApplicationService(
            repositories.cost,
            policy,
            repositories.transaction_manager,
        )
    )
    # One DocumentAPI object serves the Documents window routes and the assistant's
    # Work Products and Documents reads. It is composed outside the assistant gate because
    # the Documents window itself uses it with AI actions switched off.
    document_api = DocumentAPI(
        DocumentApplicationService(
            repositories.documents,
            policy,
            RolePermissionDocumentLifecycleAuthorizer(),
            repositories.transaction_manager,
            storage=LocalDocumentStorage(database.parent / "document-store"),
            content_repository=repositories.document_content,
            scanner=ReferenceDocumentScanner(),
            require_scanned_content=True,
            ocr_store=repositories.document_ocr,
            disposition_repository=repositories.document_retention,
        ),
        ocr=DocumentOcrService(
            repositories.document_ocr,
            repositories.document_content,
            policy,
        ),
        retention=DocumentRetentionService(
            repositories.document_retention,
            repositories.document_content,
            repositories.documents,
            LocalDocumentStorage(database.parent / "document-store"),
            policy,
        ),
    )
    # The deterministic knowledge/assistant surface is mounted in front of the
    # lifecycle application. It owns only /api/knowledge* and the project
    # knowledge route; every other request is delegated unchanged.
    knowledge_database = (
        os.environ.get("CUBI_KNOWLEDGE_DB", "").strip()
        or str(database.parent / "knowledge.sqlite3")
    )
    knowledge_plan_port = MasterDataPlanPort(
        wbs_api=P6WBSMasterAPI(
            repositories.wbs,
            policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
        ),
        activity_api=P6ActivityMasterAPI(
            repositories.activities,
            policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            wbs_repository=repositories.wbs,
        ),
        relationship_api=P6RelationshipAPI(
            repositories.relationships,
            policy,
            repositories.activities,
            checkout_lease=checkout_lease,
        ),
        settings_port=RealScheduleSettingsWriter(
            publication_api=snapshot_api,
            calendar_repository=repositories.calendars,
            calendar_snapshot_repository=repositories.calendar_snapshots,
            settings_repository=repositories.settings,
        ),
        snapshot_api=snapshot_api,
    )
    # The corpus is composed once, outside the assistant gate: the /api/knowledge*
    # routes mount this object and the assistant tools below bind the same
    # KnowledgeAPI, so a card the engineer publishes in the Knowledge window is
    # the card the assistant cites, with no second retrieval path to drift.
    knowledge_services = compose_knowledge_services(
        policy=policy,
        store=SqliteKnowledgeStore(knowledge_database),
        lifecycle_api=lifecycle_api,
        plan_port=knowledge_plan_port,
        clock=PreviewClock().now,
    )
    # The tracking read model is composed outside the assistant gate for the same reason the
    # corpus is: /tracking/read mounts this object whether or not the assistant is on, and the
    # ``tracking.read`` tool below binds the very same instance. One projection, two surfaces --
    # a percent, a float or a data date cannot differ between the page and an answered turn.
    preview_tracking_api = compose_tracking_read_api(
        activity_master_repository=repositories.activities,
        schedule_facts_provider=facts_provider,
        authorization_policy=policy,
        wbs_master_repository=repositories.wbs,
        tracking_resource_assignment_repository=repositories.resource_assignments,
        tracking_resource_repository=repositories.resources,
        general_settings=general_settings_policy,
    )
    # Late-bound so the assistant's issue tools can be composed with the rest of the tool tuple and
    # still be served by the single ``P6IssueAPI`` instance built after this block. Declared outside
    # the assistant gate because that instance is composed outside it: the register exists whether or
    # not AI actions are switched on, and the holder only becomes live when a tool family adopts it.
    ai_issue_api_holder = IssueApiHolder()
    if ai_actions_enabled:
        action_store = SQLiteAIActionRuntimeStore(connection)
        idempotency_store = SQLiteAIActionExecutionIdempotencyStore(connection)
        permission_adapter = PreviewAIPermissionAdapter(sessions, store)
        activity_api = P6ActivityMasterAPI(
            repositories.activities,
            policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            wbs_repository=repositories.wbs,
        )
        relationship_api = P6RelationshipAPI(
            repositories.relationships,
            policy,
            repositories.activities,
            checkout_lease=checkout_lease,
        )
        wbs_api = P6WBSMasterAPI(
            repositories.wbs,
            policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
        )
        project_plan_tool = build_project_plan_create_tool(
            lifecycle_api=lifecycle_api,
            get_active_session_for_user=sessions.active_for_user,
            project_store=store,
            repositories=repositories,
            activity_api=activity_api,
            relationship_api=relationship_api,
            schedule_snapshot_api=snapshot_api,
            backend_api=backend_api,
            idempotency_store=idempotency_store,
            authorization_policy=policy,
            timezone_name="Asia/Tehran",
        )
        global_change_store = SQLiteGlobalChangeStore(connection)
        global_change_store.initialize()
        global_change_service = GlobalChangeService(
            activities=repositories.activities,
            store=global_change_store,
            revisions=ActivityMasterProjectRevisionSource(connection),
        )
        # One checker service and one risk store for both surfaces: the assistant's compliance
        # run lands in the same register the Project Checker dialog writes, and the risk
        # candidates cite that stored run instead of starting one of their own.
        ai_compliance_dependencies = build_compliance_dependencies(
            connection=connection,
            authorization_policy=policy,
            project_access=project_access,
        )
        ai_risk_dependencies = build_risk_dependencies(
            risk_store=repositories.risks,
            transaction_manager=repositories.transaction_manager,
            authorization_policy=policy,
            project_access=project_access,
            checker=ai_compliance_dependencies.checker,
            budget_api=budget_api,
            cost_api=cost_api,
        )
        # Over the same connection the workbench store at the end of this function is built on.
        # Two instances is deliberate and inert: __init__ only assigns the connection
        # (enterprise_workbench_http.py:173-174) and initialize()/seed stay where the middleware
        # mount puts them, so the assistant answers from the rows the approvals page writes.
        # Mounting beside the risk bag also keeps the families' availability identical.
        ai_decision_dependencies = build_decision_dependencies(
            enterprise_store=EnterpriseWorkbenchStore(connection),
            authorization_policy=policy,
            project_access=project_access,
        )
        # Coaching runs its pre-flight over the immutable reference bundle and appends only the
        # coach's own journal, on this connection, so the session the answer cites is the one a
        # read-back finds.
        ai_coaching_dependencies = build_coaching_dependencies(
            session_store=SQLiteCoachingSessionStore(connection),
            authorization_policy=policy,
            project_access=project_access,
        )
        # Bids read the procurement records the P0 surface holds and the currency rows the
        # Administration window saves, through the one policy this runtime authorizes with:
        # the comparison is over the engineer's own figures or it reports what is missing.
        ai_bid_dependencies = build_bid_dependencies(
            repository=backend_p0_repository,
            administration=administration_service,
            authorization_policy=policy,
            project_access=project_access,
        )
        # The task register the coordination tools read is the same connection and table the
        # Enterprise Task HTTP boundary below serves, so a brief and a window edit cannot disagree
        # about a status. The constructor holds the connection without running a statement and
        # initialize() is idempotent, which is what lets this surface compose here where the
        # SQLite-only registers could not.
        task_repository = SQLiteEnterpriseTaskRepository(connection)
        task_repository.initialize()
        ai_team_dependencies = build_team_dependencies(
            tasks=task_repository,
            authorization_policy=policy,
            project_access=project_access,
            clock=PreviewClock().now,
        )
        ai_document_dependencies = DocumentToolDependencies(
            document_api=document_api,
            authorization_policy=policy,
            project_access=project_access,
            clock=PreviewClock().now,
        )
        # The audit history tool reads the same CentralAuditAPI the /audit route serves.
        ai_audit_dependencies = AuditToolDependencies(
            central_audit_api=central_audit_api,
            authorization_policy=policy,
            project_access=project_access,
            clock=PreviewClock().now,
        )
        # The corpus tools read the same KnowledgeAPI the /api/knowledge* middleware mounts,
        # so the assistant cites the cards, project entries and memory the window shows.
        ai_knowledge_dependencies = KnowledgeToolDependencies(
            knowledge_api=knowledge_services.api,
            authorization_policy=policy,
            project_access=project_access,
            clock=PreviewClock().now,
        )
        # Progress reads the same settings repository and the same immutable run register over the
        # same connection, through the same compose helper the dialog's route uses. The one
        # deliberate difference is ``progress_api=None``: that collaborator exists only so Apply can
        # append a progress event (update_progress_api.py:475 and :684, both write paths), and the
        # assistant never calls plan or run, so every read the tool performs is byte-identical to
        # what the dialog's own service answers from the same stores.
        ai_progress_service = compose_update_progress_service(
            activities=repositories.activities,
            settings_repository=repositories.settings,
            assignments=repositories.resource_assignments,
            progress_api=None,
            schedule_facts_provider=facts_provider,
            calendar_registry_factory=lambda: build_calendar_registry(connection),
            authorization_policy=policy,
        )
        ai_progress_dependencies = ProgressToolDependencies(
            authorization_policy=policy,
            update_progress_service=ai_progress_service,
            tracking_read_api=preview_tracking_api,
            project_access=project_access,
            clock=PreviewClock().now,
        )
        ai_action_runtime = AIActionRuntime(
            store=action_store,
            permission_adapter=permission_adapter,
            audit_sink=action_store,
            tools=(
                *build_ai_action_tools(
                    idempotency_store=idempotency_store,
                    transaction_manager=repositories.transaction_manager,
                    project_access=project_access,
                    activity_api=activity_api,
                    # The preview assistant reads the canonical v2 control room (composed at
                    # line 2137), the same snapshot the preview browser's workspace renders. The
                    # legacy v1 service at line 2123 is deliberately not handed to the tool.
                    workspace_read_service=workspace_v2_service,
                    activity_delete=ActivityDeleteDependencies(
                        activity_repository=repositories.activities,
                        wbs_repository=repositories.wbs,
                        store=ActivityOperationStore(connection, placeholder="?"),
                        authorization_policy=policy,
                        checkout_lease=checkout_lease,
                    ),
                    relationship_api=relationship_api,
                    baseline_capture_api=baseline_capture_api,
                    resource_assignment=ResourceAssignmentDependencies(
                        activity_repository=repositories.activities,
                        assignment_repository=repositories.resource_assignments,
                        period_service=repositories.resource_period_service,
                        resource_repository=repositories.resources,
                        authorization_policy=policy,
                    ),
                    calendar_assignment=calendar_assignment_api,
                    earned_value_read=EarnedValueReadDependencies(
                        earned_value_read_api=earned_value_read_api,
                        baseline_repository=repositories.baselines,
                        baseline_activity_repository=repositories.baseline_activities,
                    ),
                    schedule_facts=facts_provider,
                    field_operations=field_operations_api,
                    change_claims=change_claim_api,
                    scenario_simulation=ScenarioSimulationDependencies(
                        scenario_service=scenario_service,
                        difference=scenario_differences,
                        lifecycle=lifecycle_api,
                        publication_api=snapshot_api,
                        schedule_facts_provider=facts_provider,
                        activity_api=activity_api,
                        calendar_api=P6CalendarAPI(
                            repositories.calendars,
                            repositories.calendar_snapshots,
                            repositories.calendar_exceptions,
                            policy,
                            work_hours_repository=repositories.calendar_work_hours,
                            transaction_manager=repositories.transaction_manager,
                        ),
                        settings_repository=repositories.settings,
                        relationship_api=relationship_api,
                        calendar_assignment=calendar_assignment_api,
                    ),
                    # The reflection reads go through the same service objects the dialog
                    # is wrapped with, so the assistant and the register cannot disagree
                    # about a blocker or about which difference run is the stored one.
                    scenario_read=ScenarioReadDependencies(
                        scenario_service=scenario_service,
                        merge=scenario_merge,
                        difference=scenario_differences,
                    ),
                    baseline_variance=BaselineVarianceReadDependencies(
                        baseline_update_api=baseline_update_api,
                        baseline_repository=repositories.baselines,
                        baseline_activity_repository=repositories.baseline_activities,
                    ),
                    wbs_read=WBSReadDependencies(wbs_api=wbs_api),
                    resource_capacity_read=ResourceCapacityReadDependencies(
                        capacity_read_api=P6ResourceCapacityReadAPI(
                            repositories.capacity_service,
                            policy,
                        ),
                    ),
                    resource_leveling_read=ResourceLevelingReadDependencies(
                        leveling_log_service=leveling_log_service,
                    ),
                    data_date_read=DataDateReadDependencies(
                        schedule_publication_api=snapshot_api,
                    ),
                    data_date_update=DataDateUpdateDependencies(
                        schedule_publication_api=snapshot_api,
                    ),
                    calendar_read=CalendarReadDependencies(
                        calendar_api=P6CalendarAPI(
                            repositories.calendars,
                            repositories.calendar_snapshots,
                            repositories.calendar_exceptions,
                            policy,
                            work_hours_repository=repositories.calendar_work_hours,
                            transaction_manager=repositories.transaction_manager,
                        ),
                    ),
                    calendar_working_days_update=CalendarWorkingDaysUpdateDependencies(
                        calendar_api=P6CalendarAPI(
                            repositories.calendars,
                            repositories.calendar_snapshots,
                            repositories.calendar_exceptions,
                            policy,
                            work_hours_repository=repositories.calendar_work_hours,
                            transaction_manager=repositories.transaction_manager,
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
                            repositories.capacity_service,
                            policy,
                        ),
                        leveling_log_service=leveling_log_service,
                        baseline_repository=repositories.baselines,
                        baseline_activity_repository=repositories.baseline_activities,
                        baseline_update_api=baseline_update_api,
                    ),
                    # The same ReportAPI the Reports window serves, so an assistant
                    # run and a window run read one register and store one snapshot.
                    report_intelligence=ReportToolDependencies(
                        report_api=report_api,
                        authorization_policy=policy,
                        project_access=project_access,
                    ),
                    # The Project Checker's rule set, composed over this same connection:
                    # the assistant's compliance answer and the dialog's saved report come
                    # from one service and one register.
                    compliance=ai_compliance_dependencies,
                    # The canonical risk register behind the Risks window, on the same
                    # connection and transaction manager, so a read-back proves the answer.
                    risks=ai_risk_dependencies,
                    # The approval-decision plane on this connection and transaction manager, so a
                    # recorded decision and its read-back are the same database the page serves.
                    decisions=ai_decision_dependencies,
                    # Coaching over the reference bundle and the session journal on this same
                    # connection: an assistant session is readable by the next call, and the
                    # projects it measured stay exactly as imported.
                    coaching=ai_coaching_dependencies,
                    bids=ai_bid_dependencies,
                    teams=ai_team_dependencies,
                    documents=ai_document_dependencies,
                    audit=ai_audit_dependencies,
                    knowledge=ai_knowledge_dependencies,
                    progress=ai_progress_dependencies,
                    # The same Cost API the preview's Finance windows answer from (composed at line
                    # 2516 over ``repositories.cost``), so an assistant expense read and the screen
                    # show one set of amounts. The preview store is SQLite, where the deployment's is
                    # Postgres; both are the canonical service, and neither is a second engine.
                    cost=CostReadDependencies(
                        cost_api=cost_api,
                        authorization_policy=policy,
                        project_access=project_access,
                    ),
                    # The three expense writes over that same Cost API and the same
                    # ``repositories.transaction_manager`` the runtime hands the registry below, so
                    # an approved proposal journals its audit event on the connection the preview
                    # store was built on rather than a second one.
                    expenses=build_expense_dependencies(
                        cost_api=cost_api,
                        authorization_policy=policy,
                        project_access=project_access,
                        clock=lambda: datetime.now(timezone.utc),
                    ),
                    # The same Comparisons service the window below is mounted on, so an answered
                    # difference is one the browser can reopen from the run register.
                    schedule_compare=ai_schedule_compare_dependencies,
                    # Seven tools over the issue register composed below at line 2976. The holder is
                    # late-bound for the same reason the scheduling-job holder is: the assistant's
                    # tool tuple is built before the repositories are handed to P6IssueAPI, and a
                    # second P6IssueAPI here would be a second engine over repositories.issues.
                    issues=IssueToolDependencies(
                        issue_api=ai_issue_api_holder,
                        authorization_policy=policy,
                        clock=lambda: datetime.now(timezone.utc),
                    ),
                ),
                project_plan_tool,
            ),
            clock=lambda: datetime.now(timezone.utc),
            transaction_manager=repositories.transaction_manager,
            approval_policy=AIActionApprovalPolicy(
                allow_self_approval=not ai_require_distinct_approver
            ),
        )
        ai_tool_names = tuple(ai_action_runtime.tools)
        ai_action_tools = tuple(ai_action_runtime.tools.values())

    # Both dictionaries are wired here, not just in production: the browser witness that certifies
    # Help's "Assign an issue to a resource" and "Assign a tracking layout to an issue" runs against
    # this runtime, and a refusal it never sees is a rule it cannot certify. The Users directory is
    # handed over for the same reason: Help's Notify Issue dialog reads each recipient's email
    # address and responsibility from it (printed Page 106 of 187).
    issue_api = P6IssueAPI(
        repositories.issues,
        policy,
        repositories.transaction_manager,
        resource_repository=repositories.resources,
        tracking_layout_store=repositories.issue_tracking_layouts,
        user_directory=repositories.user_directory,
    )
    # Hand the same object to the assistant's issue tools. ``adopt`` refuses a second different
    # authority, so the register the browser dialog writes through and the register the tools write
    # through cannot drift apart within one process.
    ai_issue_api_holder.adopt(issue_api)

    def _threshold_issue_writer(issue, *, context, occurred_at):
        issue_api.create(issue, auth_context=context, occurred_at=occurred_at)
        return issue.issue_id

    def _threshold_issue_deleter(tenant_id, project_id, issue_id, *, context, occurred_at):
        # The cascade runs inside the threshold delete's own PROJECT_WRITE check
        # (threshold_application._authorize_write), the same permission the issue
        # delete verb enforces. The register matches on tenant + project + issue
        # id — the scope's project_revision only labels reads — so the stored
        # record is resolved first and deleted at its own record revision.
        scope = BackendScope(tenant_id, project_id, 0)
        current = repositories.issues.get(scope, issue_id)
        if current is None:
            return False
        repositories.issues.delete(
            scope,
            issue_id,
            expected_revision=current.record_revision,
            actor_id=context.user_id,
            occurred_at=occurred_at,
        )
        return True

    threshold_api = ThresholdAPI(
        ThresholdApplicationService(
            repositories.thresholds,
            policy,
            repositories.transaction_manager,
            ProjectMetricReader(
                repositories.issues, repositories.cost, repositories.budget
            ),
            _threshold_issue_writer,
            _threshold_issue_deleter,
        )
    )
    risk_api = RiskAPI(
        RiskApplicationService(
            repositories.risks, policy, repositories.transaction_manager
        )
    )
    preview_security_profiles = SecurityProfileService(repositories.security_profiles)
    administration_api = AdministrationAPI(
        administration_service,
        security_profiles=preview_security_profiles,
        # The Users window writes through the same profile service the Security
        # Profiles dialog uses, so a profile assigned from either place is the one
        # the login path reads (G57530-01 pp. 59, 76-77).
        user_directory=UserDirectoryService(
            repositories.user_directory, preview_security_profiles
        ),
        # Admin > Users > Project Access writes the same preview_project_member
        # rows this store reads back on list and on open, so an assignment made
        # in the dialog is what lets the account reach the project.
        project_membership=store,
        # The same Users window also selects which forms a Free User account may
        # complete; the form surface reads the identical table.
        free_form_store=free_form_store,
    )
    exchange_api = ExchangeAPI(
        ExchangeService(
            repositories.exchange,
            repositories.activities,
            repositories.resources,
            P6ResourceAPI(
                repositories.resources,
                policy,
                repositories.calendars,
                id_lengths=id_lengths_policy,
                data_limits=data_limits_policy,
                # G57530-01 §9 pp. 58/79: the Users dialog's resource grant.
                resource_security=resource_security,
            ),
            repositories.risks,
            policy,
            wbs_repository=repositories.wbs,
            activity_api=P6ActivityMasterAPI(
                repositories.activities,
                policy,
                checkout_lease=checkout_lease,
                id_lengths=id_lengths_policy,
                wbs_repository=repositories.wbs,
            ),
            wbs_api=P6WBSMasterAPI(
                repositories.wbs,
                policy,
                checkout_lease=checkout_lease,
                id_lengths=id_lengths_policy,
                data_limits=data_limits_policy,
            ),
            assignment_service=repositories.resource_assignment_service,
            expense_service=repositories.expense_service,
            transaction_manager=repositories.transaction_manager,
            calendar_api=P6CalendarAPI(
                repositories.calendars,
                repositories.calendar_snapshots,
                repositories.calendar_exceptions,
                policy,
                work_hours_repository=repositories.calendar_work_hours,
                transaction_manager=repositories.transaction_manager,
            ),
            relationship_api=P6RelationshipAPI(
                repositories.relationships,
                policy,
                repositories.activities,
                checkout_lease=checkout_lease,
            ),
            constraint_api=P6ConstraintAPI(
                repositories.constraints,
                policy,
                repositories.activities,
                checkout_lease=checkout_lease,
            ),
            # The workbook's code sheets write through the same canonical code
            # services that /p6/codes and /p6/code-assignments use, so an import
            # cannot bypass the immutability or count rules of a code dictionary.
            code_api=P6CodeAPI(
                repositories.code_service,
                policy,
                data_limits=data_limits_policy,
                general_settings=general_settings_policy,
            ),
            code_assignment_api=P6CodeAssignmentAPI(
                repositories.code_assignment_service, policy
            ),
            # The workbook's UDF sheets write through the same canonical UDF
            # services that /p6/udfs and /p6/udf-values use, so an import
            # cannot bypass the definition immutability or typed value rules.
            udf_definition_service=repositories.udf_service,
            udf_value_service=repositories.udf_value_service,
            # The workbook's baseline and role sheets write through the same
            # canonical services that the baseline and role APIs use.
            baseline_api=baseline_api,
            baseline_activity_repository=repositories.baseline_activities,
            role_repository=repositories.roles,
        )
    )
    backup_api = BackupAPI(
        BackupService(
            repositories.backup,
            repositories.activities,
            repositories.wbs,
            repositories.relationships,
            P6ResourceAPI(
                repositories.resources,
                policy,
                repositories.calendars,
                id_lengths=id_lengths_policy,
                data_limits=data_limits_policy,
                # G57530-01 §9 pp. 58/79: the Users dialog's resource grant.
                resource_security=resource_security,
            ),
            repositories.layouts,
            policy,
            repositories.transaction_manager,
        )
    )
    # Cut / Copy / Paste / Delete is owned by one transactional service over
    # the canonical activity and WBS repositories, so the preview Edit menu
    # performs real schedule edits rather than UI-only clipboard state.
    activity_operation_api = P6ActivityOperationAPI(
        activity_repository=repositories.activities,
        wbs_repository=repositories.wbs,
        store=ActivityOperationStore(connection, placeholder="?"),
        authorization_policy=policy,
        checkout_lease=checkout_lease,
        transaction_manager=repositories.transaction_manager,
    )
    app = build_project_lifecycle_wsgi_app(
        lifecycle_api=lifecycle_api,
        # One Comparisons service for both surfaces: this mount and the assistant tool above.
        comparisons_service=preview_comparisons_service,
        snapshot_repository=repositories.snapshots,
        calendar_registry_factory=lambda: build_calendar_registry(connection),
        calculation_context_repository=repositories.contexts,
        authorization_policy=policy,
        activity_master_repository=repositories.activities,
        id_lengths_policy=id_lengths_policy,
        data_limits_policy=data_limits_policy,
        general_settings_policy=general_settings_policy,
        activity_operation_api=activity_operation_api,
        activity_progress_history_repository=repositories.progress_history,
        activity_progress_transaction_manager=repositories.transaction_manager,
        # One tracking object for both surfaces: the route below and the assistant tool above.
        tracking_read_api=preview_tracking_api,
        wbs_master_repository=repositories.wbs,
        tracking_resource_assignment_repository=repositories.resource_assignments,
        tracking_resource_repository=repositories.resources,
        # The Resource Explorer pane also reads the time-phased assignment values
        # and the role dictionary (Help Ch. 8, printed pp. 13/16/17 of 31).
        tracking_resource_period_repository=repositories.resource_periods,
        tracking_role_repository=repositories.roles,
        tracking_role_dictionary_repository=repositories.role_dictionary,
        tracking_resource_security=resource_security,
        workspace_read_v2_service=workspace_v2_service,
        relationship_master_repository=repositories.relationships,
        constraint_master_repository=repositories.constraints,
        checkout_lease=checkout_lease,
        schedule_snapshot_publication_api=snapshot_api,
        backend_p0_api=backend_api,
        p6_field_registry_api=P6FieldRegistryAPI(
            repositories.field_service,
            repositories.udf_service,
            policy,
            repositories.formula_column_service,
        ),
        p6_udf_value_api=P6UserDefinedFieldValueAPI(
            repositories.udf_value_service,
            policy,
        ),
        p6_layout_definition_api=P6LayoutDefinitionAPI(repositories.layouts, policy),
        # /p6/codes and /p6/code-assignments are served by the same canonical
        # handler production uses; the preview only supplies the stores.
        p6_code_api=P6CodeAPI(
            repositories.code_service,
            policy,
            data_limits=data_limits_policy,
            general_settings=general_settings_policy,
        ),
        p6_code_assignment_api=P6CodeAssignmentAPI(repositories.code_assignment_service, policy),
        p6_formula_authority_api=P6FormulaAuthorityAPI(
            repositories.field_service,
            policy,
            repositories.formula_column_service,
        ),
        p6_formula_column_api=P6FormulaColumnAPI(
            repositories.formula_column_service,
            policy,
        ),
        p6_calendar_read_api=P6CalendarReadAPI(
            repositories.calendars,
            repositories.calendar_snapshots,
            policy,
        ),
        p6_calendar_day_facts_api=P6CalendarDayFactsAPI(
            repositories.calendars,
            repositories.calendar_snapshots,
            repositories.calendar_exceptions,
            repositories.calendar_work_hours,
            policy,
        ),
        p6_calendar_usage_api=P6CalendarUsageAPI(
            repositories.calendars,
            repositories.calendar_assignments,
            repositories.resources,
            repositories.resource_assignments,
            policy,
        ),
        p6_calendar_api=P6CalendarAPI(
            repositories.calendars,
            repositories.calendar_snapshots,
            repositories.calendar_exceptions,
            policy,
            work_hours_repository=repositories.calendar_work_hours,
            transaction_manager=repositories.transaction_manager,
        ),
        p6_baseline_api=baseline_api,
        p6_baseline_activity_api=baseline_activity_api,
        p6_baseline_update_api=baseline_update_api,
        p6_baseline_assignment_api=baseline_assignment_api,
        p6_baseline_conversion_api=baseline_conversion_api,
        p6_baseline_capture_api=baseline_capture_api,
        p6_baseline_delete_api=baseline_delete_api,
        p6_relationship_lag_api=relationship_lag_api,
        # Help's "current project" answer in Tools > Summarize (ch. 11 printed p. 11 of 31, register
        # p. 433) has to roll the project as it durably stands, which is what the capture service reads
        # as "new project information" — so the preview wires the same reader production wires
        # (production_runtime.py:1363). The previous value, repositories.current_activity_service,
        # reads the p6_current_activity_value register, and no preview route, fixture or seed writes
        # that table; the live choice could therefore only ever answer "the selected baseline holds no
        # activity rows" here while the deployed app stored rows.
        p6_baseline_current_source=CapturedStateBaselineCurrentSource(baseline_capture_service),
        p6_earned_value_read_api=earned_value_read_api,
        p6_earned_value_period_api=earned_value_period_api,
        p6_cash_flow_api=cash_flow_api,
        p6_activity_period_actual_api=P6ActivityPeriodActualAPI(
            P6ActivityPeriodActualApplicationService(
                SQLiteP6ActivityPeriodActualRepository(connection),
                repositories.transaction_manager,
            ),
            policy,
        ),
        # PRO-002: Apply Actuals reads the same stores the earned-value and period
        # surfaces use, but as domain rows and on the activity master's connection, so it
        # takes the repositories rather than the auth-gated APIs.
        p6_activity_period_actual_repository=SQLiteP6ActivityPeriodActualRepository(
            connection
        ),
        p6_financial_period_repository=repositories.financial_periods,
        project_schedule_settings_repository=repositories.settings,
        p6_interchange_api=P6InterchangeAPI(
            mapping_service=repositories.mapping_service,
            authorization_policy=policy,
            codecs={PREVIEW_INTERCHANGE_FORMAT: P6PrimaveraXmlCodec()},
        ),
        p6_role_api=P6RoleAPI(
            repositories.roles, policy, id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
        ),
        p6_role_details_api=P6RoleDetailsAPI(
            repositories.roles,
            repositories.resources,
            repositories.role_dictionary,
            policy,
        ),
        p6_resource_api=P6ResourceAPI(
            repositories.resources,
            policy,
            repositories.calendars,
            id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
            # G57530-01 §9 pp. 58/79: the Users dialog's resource grant.
            resource_security=resource_security,
        ),
        p6_expense_api=P6ExpenseAPI(repositories.expense_service, policy),
        p6_cost_account_api=P6CostAccountAPI(
            repositories.cost_account_service,
            policy,
            checkout_lease=checkout_lease,
            id_lengths=id_lengths_policy,
            data_limits=data_limits_policy,
        ),
        p6_obs_node_api=P6OBSNodeAPI(
            repositories.obs_node_service, policy, data_limits=data_limits_policy
        ),
        p6_financial_period_api=P6FinancialPeriodAPI(
            repositories.financial_period_service,
            policy,
        ),
        p6_financial_period_calendar_api=P6FinancialPeriodCalendarAPI(
            repositories.financial_period_calendar_service,
            policy,
            # p.24 gates this register by name: "You must have the Add/Edit/Delete
            # Financial Period Calendars global privilege to add or edit data". The
            # same profile service the Security Profiles dialog writes through answers.
            lambda context, key: administration_api.security_write_allowed(
                Actor(context.user_id, context.tenant_id, frozenset(context.roles)), key
            ),
        ),
        p6_issue_api=issue_api,
        p6_activity_step_api=P6ActivityStepReadAPI(
            repositories.activity_step_service,
            policy,
        ),
        document_api=document_api,
        # TOOLS-003: the Tools dictionary Ch.11 describes, gated by the two Ch.14 boxes. The
        # same profile service the Security Profiles dialog writes through answers for the
        # scope box, so a profile without "Administer Global External Applications" cannot
        # add a row even where the coarse role would let it write.
        external_application_api=ExternalApplicationAPI(
            ExternalApplicationService(
                repositories.external_applications,
                policy,
                repositories.transaction_manager,
                privilege_granted=lambda context, key: (
                    administration_api.security_write_allowed(
                        Actor(context.user_id, context.tenant_id, frozenset(context.roles)), key
                    )
                ),
            )
        ),
        budget_api=budget_api,
        cost_api=cost_api,
        threshold_api=threshold_api,
        risk_api=risk_api,
        report_api=report_api,
        administration_api=administration_api,
        exchange_api=exchange_api,
        central_audit_api=central_audit_api,
        central_audit_recorder=central_audit_recorder,
        backup_api=backup_api,
        resource_read_api=P6ResourceReadAPI(
            repositories.resource_assignment_service,
            repositories.resource_period_service,
            repositories.resource_spread_service,
            policy,
        ),
        resource_write_api=P6ResourceWriteAPI(
            repositories.resource_period_service,
            policy,
            repositories.resources,
            assignment_service=repositories.resource_assignment_service,
        ),
        # The assignment read API also feeds the persisted leveling resolver,
        # so the resolver receives the exact same calendar repositories the
        # schedule core already reads.
        resource_calendar_master_repository=repositories.calendars,
        resource_calendar_snapshot_repository=repositories.calendar_snapshots,
        resource_calendar_exception_repository=repositories.calendar_exceptions,
        resource_calendar_work_hours_repository=repositories.calendar_work_hours,
        p6_resource_capacity_read_api=P6ResourceCapacityReadAPI(
            repositories.capacity_service,
            policy,
        ),
        p6_resource_capacity_write_api=P6ResourceCapacityWriteAPI(
            repositories.capacity_service,
            policy,
            clock=PreviewClock(),
        ),
        p6_resource_rate_read_api=P6ResourceRateReadAPI(
            repositories.rate_service,
            policy,
        ),
        p6_resource_rate_write_api=P6ResourceRateWriteAPI(
            repositories.rate_service,
            policy,
            clock=PreviewClock(),
        ),
        clock=PreviewClock(),
        ai_action_runtime=ai_action_runtime,
        form_builder_api=form_builder_api,
        knowledge_services=knowledge_services,
    )
    # The health block reports what the composition mounted, not what the environment
    # asked for: a flag that survived a refused mount would tell a browser journey the
    # assistant answers while the route still refuses. The assistant turn surface is
    # composed inside the production seam, so it is read back from the mounted routes.
    ai_assistant_turn_composed = mounted_ai_assistant_orchestrator(app) is not None
    # Enterprise Task API v1: the same authenticated application service and
    # HTTP middleware used by the production runtime, backed here by a SQLite
    # adapter so the preview exercises real reads and writes instead of
    # reporting the route as missing.
    task_repository = SQLiteEnterpriseTaskRepository(connection)
    task_repository.initialize()
    app = EnterpriseTaskHttpMiddleware(
        app,
        EnterpriseTaskApplicationService(
            task_repository,
            lifecycle_api,
            clock=PreviewClock().now,
        ),
    )
    enterprise_store = EnterpriseWorkbenchStore(connection)
    enterprise_store.initialize()
    enterprise_store.seed_preview_fixtures(
        PREVIEW_TENANT_ID,
        [
            {
                "user_id": user.user_id,
                "display_name": user.label_en,
                "email": None,
                "roles": sorted(user.roles),
            }
            for user in DEMO_USERS
        ],
    )
    # Enterprise-owned register rows for the reference projects. Runs after the
    # identity catalogue is seeded so the fixtures keep ownership of the
    # tenant organization, users, roles and starter team.
    ensure_reference_enterprise(
        connection,
        repositories,
        enterprise_store,
        tenant_id=PREVIEW_TENANT_ID,
    )
    app = EnterpriseWorkbenchHttpMiddleware(app, lifecycle_api, enterprise_store)

    def _workbench_data_date(tenant_id: str, project_id: str, revision: int):
        """Read the published data date for the exact pinned revision.

        The Workbench header never derives a data date from today's clock or
        from the newest row; when settings do not exist the header shows that
        no data date is published.
        """
        settings = repositories.settings.get(
            BackendScope(tenant_id, project_id, revision)
        )
        if settings is None:
            return None
        return settings.schedule_options.data_date

    app = AIWorkbenchHttpMiddleware(
        app,
        lifecycle_api=lifecycle_api,
        clock=PreviewClock().now,
        data_date_provider=_workbench_data_date,
        # The preview composition mounts the canonical AI action runtime, so
        # proposal review, decision and execution are backed by a real service.
        # The scenario flag is set from the same ``scenario_service`` object this
        # function builds and wraps in ``ScenarioHttpMiddleware`` below: leaving it
        # false advertised a live capability as blocked.
        capabilities=WorkbenchCapabilities(
            proposal_execution=True, scenario_service=True
        ),
    )
    # Scenario Merge: the *Preview Changes to Project* dialog (G57535-02 p.21-22,
    # p.112-114) is served by a middleware in front of the same authenticated
    # application, over the canonical repositories the preview already owns. Writes go
    # through the P6 boundaries, and the dialog's *Prior to merging* baseline reuses the
    # production capture API, so a merge started from the UI is the same code path a
    # hand edit takes rather than a preview-only stand-in.
    #
    # Imported here rather than at module scope: ``scenario_api`` resolves its clock
    # through ``construction_pm.preview.storage``, which runs this package's
    # ``__init__`` and therefore this module. A module-level import would make the
    # scenario services unimportable in that order, so the composition seam — the only
    # place they are used — takes them lazily, the way ``_date_based_mode`` does.
    from construction_pm.http.scenario_routes import ScenarioHttpMiddleware
    app = ScenarioHttpMiddleware(
        app,
        scenarios=scenario_service,
        merge=scenario_merge,
        lifecycle_api=lifecycle_api,
        clock=PreviewClock(),
    )
    return PreviewRuntime(
        database=database,
        web_root=None if web_root is None else Path(web_root).expanduser().resolve(),
        connection=connection,
        store=store,
        sessions=sessions,
        lifecycle_api=lifecycle_api,
        policy=policy,
        app=app,
        clock=PreviewClock(),
        ai_assistant_enabled=ai_assistant_enabled,
        ai_actions_enabled=ai_actions_enabled,
        ai_assistant_turn_composed=ai_assistant_turn_composed,
        ai_tool_names=ai_tool_names,
        ai_action_tools=ai_action_tools,
        scenario_service=scenario_service,
        scenario_differences=scenario_differences,
        scenario_merge=scenario_merge,
        comparisons_service=preview_comparisons_service,
        cost_api=cost_api,
    )


__all__ = [
    "PREVIEW_ENGINE_VERSION",
    "PREVIEW_RULES_VERSION",
    "PreviewClock",
    "PreviewRepositories",
    "PreviewRuntime",
    "PreviewRuntimeError",
    "build_calendar_registry",
    "open_preview_runtime",
    "seed_database",
    "seed_resource_capacities",
    "seed_resource_rates",
]
