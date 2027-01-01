from __future__ import annotations

import base64
import json
import logging
import re
from decimal import Decimal
from urllib.parse import parse_qs, unquote, urlsplit
from dataclasses import asdict, fields as dataclass_fields, replace as dataclass_replace
from datetime import date, datetime, time, timezone
from typing import Any, Callable, Mapping, Protocol, Sequence

from ..application.authorization import (
    ACCOUNT_FREE_USER,
    ACCOUNT_PRO_USER,
    AuthorizationContext,
    AuthorizationError,
    Permission,
    is_platform_owner,
)
from ..form_builder_templates import ORGANIZATION_LIBRARY_PROJECT
from ..privilege_gates import (
    ENGINEERING_MODULE,
    MODULE_DENIED,
    PRIVILEGE_DENIED,
    denial_detail,
    is_engineering_path,
    module_denial_detail,
    matrix_role_tokens,
    route_privilege,
    project_access_route,
)
from ..change_claim_api import (
    ChangeClaimAPI, ChangeClaimCreateRequest, ChangeClaimReadRequest,
    P0_CHANGE_CLAIM_API_VERSION,
)
from ..change_claims import ChangeClaimStatus, ChangeClaimType
from ..application.project_lifecycle import (
    ProjectContext,
    ProjectLifecycleError,
    SessionError,
)
from ..application.project_lifecycle_api import ProjectLifecycleAPI, SessionResponse
from ..ai_action_boundary import AIActionProposal
from ..ai_action_runtime import AIActionRuntime, AIActionRuntimeContext, AIActionRuntimeError
from ..ai_assistant_orchestration import (
    AIAssistantProviderError,
    AIAssistantTurnOrchestrator,
    is_valid_language_tag,
)
# The provider chat surface (mission 63841). Importing the value object here
# is harmless to the native assistant: the turn route above this branch and
# the deterministic parser it calls never touch ai_providers code.
from ..ai_providers.contracts import ChatMessage as AIProviderChatMessage
# The spending gate (mission 83419 WP-B, closes 63844 G3): provider tokens are
# consumed only through an entitlement decision that is SEPARATE from the
# engineering PROJECT_READ/PROJECT_WRITE licenses. None keeps today's
# behaviour, named; a misbehaving hook denies fail-closed.
from ..ai_entitlements import evaluate_ai_entitlement
from ..backend_p0.api import BackendP0API
from ..backend_p0.errors import BackendApplicationError
from ..backend_p0.workspace_read import WorkspaceControlRoomReadService
from ..backend_p0.schedule_query import SCHEDULE_QUERY_VERSION, ScheduleQueryAPI
from ..scheduling_job_api import (
    DEFAULT_ENGINE_VERSION,
    SCHEDULING_JOB_CONTRACT,
    SchedulingJobAPI,
    SchedulingJobAPIError,
    SchedulingJobScope,
)
from ..scheduling_code_reference_api import build_scheduling_code_reference_payload
from ..control_intelligence.contracts import ControlScope
from ..control_intelligence.query import ScheduleQueryKind, ScheduleQueryRequest
from ..backend_p0.models import BackendScope
from ..calendar_master_repository import (
    CalendarMasterRepository,
    CalendarPersistenceError,
    SQLiteCalendarMasterRepository,
)
from ..calendar_snapshot_repository import SQLiteCalendarSnapshotRepository
from ..p6_calendar_day_facts_api import (
    CalendarDayFactsError,
    P6CalendarDayFactsAPI,
)
from ..p6_calendar_read_api import P6CalendarReadAPI
from ..p6_calendar_usage_api import P6CalendarUsageAPI
from ..p6_calendar_api import (
    P6_CALENDAR_API_VERSION,
    P6_CALENDAR_DEFINITION_VERSION,
    P6CalendarAPI,
    P6CalendarCreateRequest,
)
from ..calendar_exception_repository import CalendarException
from ..calendar_work_hours_repository import CalendarWorkHourRule
from ..scheduling.calendar_system import CalendarSystem, JalaliDate
from ..scheduling.evm_source import (
    EarnedValuePVBucket,
    EarnedValuePVCurve,
    EarnedValuePVCurvePoint,
    EarnedValueSourceError,
    EarnedValueTechniqueOverride,
    EarnedValueWBSMilestone,
)
from ..scheduling.activity import (
    ActivityDurationType as P6ActivityDurationType,
    ActivityLevelingPriority as P6ActivityLevelingPriority,
    ActivityStatus as P6ActivityStatus,
    ActivityStatusCode as P6ActivityStatusCode,
    ActivityType as P6ActivityType,
    PercentCompleteType as P6ActivityPercentCompleteType,
)
from ..scheduling.time_duration import DurationUnit as P6ActivityDurationUnit
from ..p6_baseline_api import P6BaselineAPI, P6_BASELINE_API_VERSION
from ..p6_baseline_activity_api import (
    P6BaselineActivityAPI,
    P6BaselineActivityReadError,
)
from ..p6_baseline_update import (
    BASELINE_UPDATE_FIELDS,
    BaselineCurrentActivitySource,
    P6BaselineUpdateError,
    P6BaselineUpdateSelection,
)
from ..p6_baseline_update_api import (
    P6_BASELINE_UPDATE_API_VERSION,
    P6BaselineUpdateAPI,
)
from ..p6_baseline_repository import P6Baseline
from ..p6_baseline_activity_repository import P6BaselineActivityPersistenceError
from ..p6_baseline_repository import P6BaselinePersistenceError
from ..p6_baseline_assignment import (
    BASELINE_SOURCE_BASELINE,
    BASELINE_SOURCE_CURRENT_PROJECT,
    P6BaselineAssignmentError,
)
from ..p6_baseline_assignment_api import (
    P6_BASELINE_ASSIGNMENT_API_VERSION,
    P6BaselineAssignmentAPI,
)
from ..p6_baseline_conversion import P6BaselineConversionError
from ..p6_baseline_conversion_api import (
    P6_BASELINE_CONVERSION_API_VERSION,
    P6BaselineConversionAPI,
)
from ..p6_baseline_capture_api import (
    P6_BASELINE_CAPTURE_API_VERSION,
    P6BaselineCaptureAPI,
)
from ..p6_baseline_capture import P6BaselineCaptureError
from ..p6_baseline_delete import (
    P6_BASELINE_DELETE_API_VERSION,
    P6BaselineDeleteAPI,
    P6BaselineDeleteError,
)
from ..p6_current_activity_value_repository import (
    P6CurrentActivityPersistenceError,
)
from ..p6_earned_value_read_model import (
    P6_EARNED_VALUE_READ_MODEL_VERSION,
    P6EarnedValueReadModelError,
    P6EarnedValueSettings,
)
from ..p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from ..p6_earned_value_period_series import P6EarnedValuePeriodSeriesError
from ..p6_earned_value_period_series_api import (
    P6_EARNED_VALUE_PERIOD_SERIES_VERSION,
    P6EarnedValuePeriodSeriesAPI,
)
from ..p6_cash_flow_read_model import (
    P6_CASH_FLOW_READ_MODEL_VERSION,
    P6CashFlowReadModelError,
)
from ..p6_cash_flow_api import P6CashFlowAPI
from ..p6_activity_period_actual_repository import (
    P6ActivityPeriodActualPersistenceError,
)
from ..p6_expense_repository import P6ExpensePersistenceError
from ..dependency_graph_api import DependencyGraphAPI
from ..client_sync.api_endpoint import VersionedSyncEndpoint, VersionedSyncRevisionEndpoint
from ..p6_field_registry import (
    P6FieldDefinition,
    P6FieldType,
    P6_FIELD_REGISTRY_REFERENCE_PRODUCT,
    P6_FIELD_REGISTRY_REFERENCE_VERSION,
    P6_FIELD_REGISTRY_STATUS,
)
from ..p6_field_registry_api import P6FieldRegistryAPI, P6_FIELD_REGISTRY_API_VERSION
from ..p6_udf_value_api import P6UserDefinedFieldValueAPI, P6_UDF_VALUE_API_VERSION
from ..p6_user_defined_field_values_repository import P6UserDefinedFieldValuePersistenceError
from ..p6_user_defined_fields_repository import (
    P6UserDefinedFieldDefinition,
    P6UserDefinedFieldPersistenceError,
)
from ..p6_formula_authority_api import P6FormulaAuthorityAPI
from ..p6_formula_column import (
    P6_FORMULA_COLUMN_API_VERSION,
    P6FormulaColumnAPI,
    P6FormulaColumnError,
)
from ..p6_financial_period_api import P6FinancialPeriodAPI, P6_FINANCIAL_PERIOD_API_VERSION
from ..p6_general_settings import GeneralSettings, WEEK_START_DAYS
from ..p6_data_limits import DataLimits, P6DataLimitError
from ..p6_id_lengths import IdLengths, P6IdLengthError
from ..p6_time_periods import P6TimePeriodError, TimePeriods
from ..p6_financial_period_calendar_api import P6FinancialPeriodCalendarAPI
from ..p6_financial_period_calendar_repository import (
    P6FinancialPeriodCalendar,
    P6FinancialPeriodCalendarError,
)
from ..p6_expense_api import P6ExpenseAPI, P6_EXPENSE_API_VERSION
from ..p6_issue_api import P6IssueAPI, P6_ISSUE_API_VERSION
from ..p6_activity_step_api import P6ActivityStepReadAPI
from ..document_api import DocumentAPI
from ..external_application_api import (
    ExternalApplicationAPI,
    ExternalApplicationLaunchContext,
    error_payload as external_application_error_payload,
    record_from_payload as external_application_record_from_payload,
)
from ..external_application_persistence import GLOBAL_SCOPE as EXTERNAL_APPLICATION_GLOBAL_SCOPE
from ..external_application_persistence import PROJECT_SCOPE as EXTERNAL_APPLICATION_PROJECT_SCOPE
from ..document_storage import content_disposition
from ..tracking_read_model import (
    TrackingReadAPI,
    TrackingReadModelError,
    TrackingRequest,
)
from ..resource_explorer import (
    ResourceExplorerAPI,
    ResourceExplorerError,
    ResourceExplorerRequest,
)
from ..document_persistence import DocumentRecord
from ..budget_api import BudgetAPI
from ..cost_api import CostAPI
from ..risk_api import RiskAPI
from ..risk_persistence import Risk
from ..report_api import ReportAPI
from ..report_parameters import ReportParameterError, bindings_from_payload
from ..report_persistence import ReportDefinition
from ..report_schedules import ReportSchedule, ReportScheduleError
from ..report_organizations import ReportBatch, ReportGroup
from ..project_closeout import ProjectCloseoutAPI
from ..administration_api import AdministrationAPI, password_confirm_field
from ..exchange_api import ExchangeAPI
from ..central_audit import CentralAuditAPI, CentralAuditRecorder
from ..backup_api import BackupAPI
from ..administration_persistence import (
    AdminCurrency,
    AdministrationPreferences,
    ConsentNotice,
    DictionaryEntry,
    ONLINE_HELP_DEFAULT_URL,
    parse_invalid_document_types,
    split_activity_duration,
)
from ..p6_data_limits import DataLimits, P6DataLimitError
from ..p6_earned_value_defaults import (
    EV_TAB_LABELS,
    EarnedValueDefaults,
    P6EarnedValueDefaultsError,
)
from ..p6_id_lengths import IdLengths, P6IdLengthError
from ..p6_summarize_periods import (
    P6SummarizePeriodError,
    SUMMARIZE_PERIOD_LABELS,
    SummarizePeriods,
)
from ..p6_time_periods import P6TimePeriodError, TimePeriods
from ..threshold_api import ThresholdAPI
from ..threshold_persistence import Threshold, parse_threshold_number
from ..cost_persistence import (
    CostAccount,
    Expense,
    parse_cost_amount,
)
from ..budget_persistence import (
    BudgetChange,
    BudgetLine,
    FundingSource,
    parse_budget_amount,
)
from ..p6_issue_repository import P6Issue, P6IssuePersistenceError
from ..p6_cost_account_api import P6CostAccountAPI, P6_COST_ACCOUNT_API_VERSION
from ..p6_obs_api import P6OBSNodeAPI, P6_OBS_NODE_API_VERSION
from ..p6_obs_repository import P6OBSNode
from ..p6_cost_account_repository import P6CostAccount
from ..p6_activity_period_actual_api import P6ActivityPeriodActualAPI, P6_ACTIVITY_PERIOD_ACTUAL_API_VERSION
from ..p6_relationship_api import P6RelationshipAPI, P6_RELATIONSHIP_API_VERSION
from ..p6_relationship_lag_api import (
    P6RelationshipLagAPI,
    P6_RELATIONSHIP_LAG_API_VERSION,
    RelationshipLagApiError,
)
from ..p6_constraint_api import P6ConstraintAPI, P6_CONSTRAINT_API_VERSION
from ..p6_activity_master_api import P6ActivityMasterAPI, P6_ACTIVITY_MASTER_API_VERSION
from ..p6_activity_operations import (
    ActivityOperationError,
    P6ActivityOperationAPI,
    P6_ACTIVITY_OPERATIONS_API_VERSION,
)
from ..p6_activity_progress_api import P6ActivityProgressAPI
from ..p6_wbs_master_api import P6WBSMasterAPI, P6_WBS_MASTER_API_VERSION
from ..project_checkout import ProjectCheckoutConflict
from ..wbs_master_repository import (
    PercentCompleteTechnique,
    WBSMaster,
    WBSMilestone,
    WBSParentKind,
    WBSPersistenceError,
    WBSStatus,
)
from ..activity_master_repository import ActivityMaster, ActivityPersistenceError
from ..authoritative_schedule_input_composer import (
    ScheduleInputCompositionError,
)
from ..level_resources import build_level_resources_catalogue
from ..summarize_persistence import PERIOD_VIEW_LIMIT, ProjectSummaryError
from ..summarize import (
    SUMMARIZE_CONTRACT,
    SUMMARIZE_FIELDS,
    SUMMARIZE_REMOVAL_RESULT_KIND,
    SUMMARIZE_RESULT_KIND,
    build_summarize_catalogue,
    summarize_project,
    summarize_removal_from_payload,
    summarize_request_from_payload,
)
from ..p6_schedule_snapshot_publication_api import (
    P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION,
    P6_SCHEDULE_SNAPSHOT_API_VERSION,
    P6ScheduleSnapshotPublicationAPI,
)
from ..schedule_snapshot_publisher import ScheduleSnapshotPublicationError
from ..schedule_snapshot_materializer import parse_schedule_options_payload
from ..project_schedule_settings_repository import (
    ProjectScheduleSettings,
    ProjectScheduleSettingsPersistenceError,
)
from ..scheduling.calendar_context import CalendarReference
from ..scheduling.schedule_options import ScheduleOptions
from ..scheduling.authoritative_schedule import AuthoritativeScheduleMode
from ..relationship_master_repository import RelationshipPersistenceError
from ..constraint_master_repository import ConstraintPersistenceError
from ..p6_role_api import P6RoleAPI, P6_ROLE_API_VERSION
from ..p6_role_details_api import P6RoleDetailsAPI
from ..p6_resource_master_api import P6ResourceAPI, P6_RESOURCE_API_VERSION
from ..p6_expense_repository import P6Expense
from ..p6_financial_period_repository import (
    P6FinancialPeriod,
    P6FinancialPeriodPersistenceError,
)
from ..p6_financial_period_batch import P6FinancialPeriodBatchRequest
from ..p6_mapping_api import P6MappingAPI, P6_MAPPING_API_VERSION
from ..p6_interchange_api import P6InterchangeAPI, P6_INTERCHANGE_API_VERSION
from .form_builder_routes import FormBuilderHttpRoutes, ORGANIZATION_ROUTE
from ..p6_resource_read_api import P6ResourceReadAPI, P6_RESOURCE_READ_API_VERSION
from ..p6_resource_capacity_read_api import (
    P6ResourceCapacityReadAPI,
    P6_RESOURCE_CAPACITY_READ_API_VERSION,
)
from ..p6_resource_capacity_write_api import (
    P6ResourceCapacityWriteAPI,
    P6_RESOURCE_CAPACITY_WRITE_API_VERSION,
)
from ..p6_resource_rate_read_api import (
    P6ResourceRateReadAPI,
    P6_RESOURCE_RATE_READ_API_VERSION,
)
from ..p6_resource_rate_write_api import (
    P6ResourceRateWriteAPI,
    P6_RESOURCE_RATE_WRITE_API_VERSION,
)
from ..resources.max_units_time import ResourceCapacityBasis
# RES-007: the interval default and the typed-cell refusal live in the same module the
# write API converts through, so a route cannot accept a cell the grid grays.
from ..resources.future_periods import (
    DEFAULT_TIME_DISTRIBUTED_INTERVAL,
    FuturePeriodError,
)
from ..p6_resource_write_api import P6ResourceWriteAPI, P6_RESOURCE_WRITE_API_VERSION
from ..p6_resource_assignment_repository import (
    P6ResourceAssignment,
    P6ResourceAssignmentPeriodValue,
    P6ResourceAssignmentPersistenceError,
)
from ..p6_resource_spread_api import P6ResourceSpreadAPI, P6_RESOURCE_SPREAD_API_VERSION
from ..p6_resource_spread_repository import P6ResourceSpreadBucket
from ..p6_code_api import (
    P6CodeAPI,
    P6CodeAssignmentAPI,
    P6_CODE_API_VERSION,
    P6_CODE_ASSIGNMENT_API_VERSION,
)
from ..p6_code_repository import GLOBAL_SCOPE_KIND, P6CodeDefinition, P6CodeValue, global_catalogue_scope
from ..p6_code_assignment_repository import P6CodeAssignment, P6CodeAssignmentPersistenceError
from ..p6_mapping_registry import P6MappingDefinition, P6MappingFormat, P6MappingStatus, PersistedP6Mapping
from ..p6_layout_definition_api import P6LayoutDefinitionAPI, P6_LAYOUT_DEFINITION_API_VERSION
from ..p6_layout_definition_repository import (
    PersistedP6Layout,
    P6LayoutPersistenceError,
    layout_column_from_mapping,
)
# File > Select Project Portfolio (Help v26 pages.txt:2062, ENG-KEY-K013): the picker's rows and
# the session's current choice. See ``portfolio_selection_persistence`` for why the portfolios are
# derived and only the choice is stored.
from ..portfolio_selection_persistence import (
    ALL_PORTFOLIO_KEY,
    PortfolioSelectionError,
    derive_portfolios,
    filter_projects,
    is_known_portfolio,
    portfolio_payload,
)


_LOGGER = logging.getLogger(__name__)

# Client-safe codes are opaque constants declared by the application layer;
# anything else (database text, permission requirements, KeyError reprs) is
# logged and replaced by a fixed per-site code. Declared codes are
# colon-separated segments (``CODE:anchor:detail``); a segment containing
# whitespace, quotes, or prose stops the kept prefix.
_CODE_HEAD = re.compile(r"[A-Z][A-Z0-9_]{0,63}")
_CODE_SEGMENT = re.compile(r"[A-Za-z0-9_.\-]{1,64}")
_MAX_CODE_SEGMENTS = 4
_PERMISSION_DENIED_PREFIX = "authorization denied for permission="
_AUTHORIZATION_CONTEXT_PREFIX = "INVALID_AUTHORIZATION_"


def _is_form_path(path: str) -> bool:
    """Whether this request is the form surface a Free User account exists for.

    Only the form family of a project, never the project itself: the workspace
    read, the schedule and every /p6 namespace stay inside the Engineering
    environment the account type excludes.
    """

    clean = urlsplit(path).path
    if clean.startswith("/api/forms/"):
        return True
    return clean.startswith("/api/projects/") and "forms" in clean.split("/")


def _stable_error_code(exc: BaseException, fallback: str) -> str:
    """Map an internal exception to a client-safe error code.

    The response ``code`` must never carry exception text: permission-denied
    messages name the required grant (permission probing), and unexpected
    faults (``KeyError``/``TypeError``) leak internal state. Only opaque
    code segments declared by the application layer pass through; trailing
    prose is dropped and the raw message is logged server-side instead.
    """

    text = str(exc).strip()
    if text == "authorization denied" or text.startswith(_PERMISSION_DENIED_PREFIX):
        return "AUTHORIZATION_PERMISSION_DENIED"
    if text.startswith(_AUTHORIZATION_CONTEXT_PREFIX):
        return "INVALID_AUTHORIZATION_CONTEXT"
    segments = text.split(":")
    if segments and _CODE_HEAD.fullmatch(segments[0]):
        kept = [segments[0]]
        for segment in segments[1:_MAX_CODE_SEGMENTS]:
            if not _CODE_SEGMENT.fullmatch(segment):
                break
            kept.append(segment)
        return ":".join(kept)
    _LOGGER.warning(
        "refusing to reflect internal error text in a response code type=%s",
        type(exc).__name__,
        exc_info=exc,
    )
    return fallback


def _parse_audit_limit(raw: str | None) -> int:
    """Clamp the ``?limit=`` query to the central-audit read bound."""

    if raw is None or raw == "":
        return 50
    try:
        value = int(raw, 10)
    except (TypeError, ValueError):
        return 50
    return max(1, min(500, value))


def _raw_query_value(query: str, key: str) -> str | None:
    """One query-string value, read without percent-decoding it.

    ``parse_qs`` is the right reader for every other query in this file, and it is the
    wrong one here: G57535-02 ch. 12 printed p. 4 makes ``%20`` a *stored* character of a
    website path - "You can include %20 in a path to represent a space" - and the one
    value this reader serves is such a path. Decoding it would hand the exception-site
    engine a literal space, which is the character p. 4 says a path cannot hold, so the
    site the administrator typed would be judged by a url nobody typed. A caller that
    really means a space sends ``POST {"urls": [...]}``, where JSON carries the value
    untouched.
    """

    wanted = f"{key}="
    for chunk in query.split("&"):
        if chunk.startswith(wanted):
            return chunk[len(wanted) :]
    return None


def _issue_link_or_none(value: object) -> str | None:
    """Read one of an issue's two assignment fields off a request payload.

    Help's Project Issues page lets a user assign a tracking layout and a resource to an issue
    (printed Page 44 of 79) and, like any picker, clear it again. A cleared control arrives as ""
    or as an absent key, and both mean the same stored state: no assignment. Anything that is not
    a non-blank string is refused by ``P6Issue.validate`` rather than coerced, so a payload cannot
    smuggle a number into an id column.
    """

    if value is None:
        return None
    if not isinstance(value, str):
        raise P6IssuePersistenceError("INVALID_ISSUE_LINK")
    stripped = value.strip()
    return stripped or None


class Clock(Protocol):
    def now(self) -> datetime: ...


class UtcClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class ProjectLifecycleHttpRoutes:
    """Framework-neutral HTTP boundary between the Web client and application layer.

    The browser authenticates with an opaque session cookie. Tenant/user/project
    identity is never accepted from browser headers as authoritative identity.
    A concrete ASGI/WSGI adapter can translate its request/response objects to
    this small contract without adding business logic.
    """

    SESSION_COOKIE = "cp_session"

    def __init__(
        self,
        api: ProjectLifecycleAPI,
        clock: Clock | None = None,
        *,
        p6_field_registry_api: P6FieldRegistryAPI | None = None,
        p6_udf_value_api: P6UserDefinedFieldValueAPI | None = None,
        p6_layout_definition_api: P6LayoutDefinitionAPI | None = None,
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
        p6_baseline_delete_api: P6BaselineDeleteAPI | None = None,
        p6_baseline_current_source: BaselineCurrentActivitySource | None = None,
        p6_earned_value_read_api: P6EarnedValueReadModelAPI | None = None,
        p6_earned_value_period_api: P6EarnedValuePeriodSeriesAPI | None = None,
        p6_cash_flow_api: P6CashFlowAPI | None = None,
        change_claim_api: ChangeClaimAPI | None = None,
        p6_financial_period_api: P6FinancialPeriodAPI | None = None,
        p6_financial_period_calendar_api: P6FinancialPeriodCalendarAPI | None = None,
        p6_expense_api: P6ExpenseAPI | None = None,
        p6_cost_account_api: P6CostAccountAPI | None = None,
        p6_obs_node_api: P6OBSNodeAPI | None = None,
        p6_issue_api: P6IssueAPI | None = None,
        p6_activity_step_api: P6ActivityStepReadAPI | None = None,
        document_api: DocumentAPI | None = None,
        external_application_api: ExternalApplicationAPI | None = None,
        tracking_read_api: TrackingReadAPI | None = None,
        resource_explorer_api: ResourceExplorerAPI | None = None,
        budget_api: BudgetAPI | None = None,
        cost_api: CostAPI | None = None,
        threshold_api: ThresholdAPI | None = None,
        risk_api: RiskAPI | None = None,
        report_api: ReportAPI | None = None,
        closeout_api: ProjectCloseoutAPI | None = None,
        administration_api: AdministrationAPI | None = None,
        exchange_api: ExchangeAPI | None = None,
        central_audit_api: CentralAuditAPI | None = None,
        central_audit_recorder: CentralAuditRecorder | None = None,
        backup_api: BackupAPI | None = None,
        p6_activity_period_actual_api: P6ActivityPeriodActualAPI | None = None,
        p6_activity_master_api: P6ActivityMasterAPI | None = None,
        p6_activity_operation_api: P6ActivityOperationAPI | None = None,
        p6_activity_progress_api: P6ActivityProgressAPI | None = None,
        p6_wbs_master_api: P6WBSMasterAPI | None = None,
        p6_schedule_snapshot_api: P6ScheduleSnapshotPublicationAPI | None = None,
        p6_relationship_api: P6RelationshipAPI | None = None,
        p6_relationship_lag_api: P6RelationshipLagAPI | None = None,
        p6_constraint_api: P6ConstraintAPI | None = None,
        p6_role_api: P6RoleAPI | None = None,
        p6_role_details_api: P6RoleDetailsAPI | None = None,
        p6_resource_api: P6ResourceAPI | None = None,
        p6_mapping_api: P6MappingAPI | None = None,
        p6_interchange_api: P6InterchangeAPI | None = None,
        p6_resource_read_api: P6ResourceReadAPI | None = None,
        p6_resource_capacity_read_api: P6ResourceCapacityReadAPI | None = None,
        p6_resource_capacity_write_api: P6ResourceCapacityWriteAPI | None = None,
        p6_resource_rate_read_api: P6ResourceRateReadAPI | None = None,
        p6_resource_rate_write_api: P6ResourceRateWriteAPI | None = None,
        p6_resource_write_api: P6ResourceWriteAPI | None = None,
        p6_resource_spread_api: P6ResourceSpreadAPI | None = None,
        p6_code_api: P6CodeAPI | None = None,
        p6_code_assignment_api: P6CodeAssignmentAPI | None = None,
        dependency_graph_api: DependencyGraphAPI | None = None,
        sync_endpoint_factory: Callable[[str, str], VersionedSyncEndpoint] | None = None,
        backend_p0_api: BackendP0API | None = None,
        workspace_read_v2_service: WorkspaceControlRoomReadService | None = None,
        schedule_query_api: ScheduleQueryAPI | None = None,
        scheduling_job_api: SchedulingJobAPI | None = None,
        ai_action_runtime: AIActionRuntime | None = None,
        ai_assistant_orchestrator: AIAssistantTurnOrchestrator | None = None,
        ai_provider_service: object | None = None,
        ai_usage_entitlements: object | None = None,
        form_builder_api: object | None = None,
        project_summary_store: object | None = None,
        portfolio_store: object | None = None,
    ) -> None:
        self._api = api
        self._clock = clock or UtcClock()
        self._p6_field_registry_api = p6_field_registry_api
        self._p6_udf_value_api = p6_udf_value_api
        self._p6_layout_definition_api = p6_layout_definition_api
        self._p6_formula_authority_api = p6_formula_authority_api
        self._p6_formula_column_api = p6_formula_column_api
        self._p6_calendar_read_api = p6_calendar_read_api
        self._p6_calendar_day_facts_api = p6_calendar_day_facts_api
        self._p6_calendar_usage_api = p6_calendar_usage_api
        self._p6_calendar_api = p6_calendar_api
        self._p6_baseline_api = p6_baseline_api
        self._p6_baseline_activity_api = p6_baseline_activity_api
        self._p6_baseline_update_api = p6_baseline_update_api
        self._p6_baseline_assignment_api = p6_baseline_assignment_api
        self._p6_baseline_conversion_api = p6_baseline_conversion_api
        self._p6_baseline_capture_api = p6_baseline_capture_api
        self._p6_baseline_delete_api = p6_baseline_delete_api
        # Tools > Summarize's Project Baseline field can name the live project (ch. 11 printed p. 11 of
        # 31), and the capture's own current source is the only authority for "the project as it stands
        # now" in this codebase — a second reader would disagree with the window Update Baselines compares.
        self._p6_baseline_current_source = p6_baseline_current_source
        self._p6_earned_value_read_api = p6_earned_value_read_api
        self._p6_earned_value_period_api = p6_earned_value_period_api
        self._p6_cash_flow_api = p6_cash_flow_api
        self._change_claim_api = change_claim_api
        self._p6_financial_period_api = p6_financial_period_api
        self._p6_financial_period_calendar_api = p6_financial_period_calendar_api
        self._p6_expense_api = p6_expense_api
        self._p6_cost_account_api = p6_cost_account_api
        self._p6_obs_node_api = p6_obs_node_api
        self._p6_issue_api = p6_issue_api
        self._p6_activity_step_api = p6_activity_step_api
        self._document_api = document_api
        self._external_application_api = external_application_api
        self._tracking_read_api = tracking_read_api
        self._resource_explorer_api = resource_explorer_api
        self._budget_api = budget_api
        self._cost_api = cost_api
        self._threshold_api = threshold_api
        self._risk_api = risk_api
        self._report_api = report_api
        self._closeout_api = closeout_api
        self._administration_api = administration_api
        self._exchange_api = exchange_api
        self._central_audit_api = central_audit_api
        self._central_audit_recorder = central_audit_recorder
        self._backup_api = backup_api
        self._p6_activity_period_actual_api = p6_activity_period_actual_api
        self._p6_activity_master_api = p6_activity_master_api
        self._p6_activity_operation_api = p6_activity_operation_api
        self._p6_activity_progress_api = p6_activity_progress_api
        self._p6_wbs_master_api = p6_wbs_master_api
        # Tools > Summarize writes its register through this store only; the module never
        # opens a connection of its own. ``None`` is a deployment without SQLite, and the
        # route then answers the run with SUMMARIZE_STORE_UNAVAILABLE instead of pretending
        # the rollup was saved.
        self._project_summary_store = project_summary_store
        self._p6_schedule_snapshot_api = p6_schedule_snapshot_api
        self._p6_relationship_api = p6_relationship_api
        self._p6_relationship_lag_api = p6_relationship_lag_api
        self._p6_constraint_api = p6_constraint_api
        self._p6_role_api = p6_role_api
        self._p6_role_details_api = p6_role_details_api
        self._p6_resource_api = p6_resource_api
        self._p6_mapping_api = p6_mapping_api
        self._p6_interchange_api = p6_interchange_api
        self._p6_resource_read_api = p6_resource_read_api
        self._p6_resource_capacity_read_api = p6_resource_capacity_read_api
        self._p6_resource_capacity_write_api = p6_resource_capacity_write_api
        self._p6_resource_rate_read_api = p6_resource_rate_read_api
        self._p6_resource_rate_write_api = p6_resource_rate_write_api
        self._p6_resource_write_api = p6_resource_write_api
        self._p6_resource_spread_api = p6_resource_spread_api
        self._p6_code_api = p6_code_api
        self._p6_code_assignment_api = p6_code_assignment_api
        self._dependency_graph_api = dependency_graph_api
        self._sync_endpoint_factory = sync_endpoint_factory
        self._backend_p0_api = backend_p0_api
        self._workspace_read_v2_service = workspace_read_v2_service
        self._schedule_query_api = schedule_query_api
        self._scheduling_job_api = scheduling_job_api
        self._ai_action_runtime = ai_action_runtime
        self._ai_assistant_orchestrator = ai_assistant_orchestrator
        self._ai_provider_service = ai_provider_service
        self._ai_usage_entitlements = ai_usage_entitlements
        self._form_builder_routes = (
            FormBuilderHttpRoutes(form_builder_api)  # type: ignore[arg-type]
            if form_builder_api is not None
            else None
        )
        # File > Select Project Portfolio (ENG-KEY-K013). ``None`` is a composed answer, not a
        # missing one: the picker still lists the portfolios its project register implies, it
        # reports ``persisted=false``, and setting one is refused instead of remembered in a way
        # the next request forgets. See ``portfolio_selection_persistence``.
        self._portfolio_store = portfolio_store

    def _check_module_gate(
        self,
        path: str,
        *,
        session_id: str,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Refuse the Engineering environment to an account the tab excluded.

        G57530-01 p. 60 (committed as G57535-02 p. 480): "On the Module Access
        tab, mark the checkbox for P6 Professional. This enables the user to
        access the application." CUBI's equivalent checkbox is the Module Access
        row Admin > Users writes, so an explicit cleared row stops the request
        before any command is examined. Reads are inside this gate even though
        the privilege matrix only covers mutations: entry is what the box
        governs here, not a command.

        An account with no stored row, an unreadable session or a missing
        administration API returns ``None``, so nothing about the shipped
        personas or the pre-tab identities changes.
        """

        if self._administration_api is None:
            return None
        if not is_engineering_path(path):
            return None
        try:
            session = self._api.get_session(session_id, now=now)
        except SessionError:
            return None
        if session.account_type == ACCOUNT_FREE_USER and not _is_form_path(path):
            # The account type is the entry rule, checked in the backend before
            # any project data is read: a Free User has no Engineering
            # environment, no Workbench and no project, only the form surface it
            # was created for. Returning the same module refusal the checkbox
            # produces keeps one client contract for "you may not enter".
            detail = dict(module_denial_detail(ENGINEERING_MODULE))
            detail["reason"] = "account_type_free_user"
            segments = [segment for segment in urlsplit(path).path.split("/") if segment]
            self._record_audit(
                tenant_id=session.tenant_id,
                project_id=(
                    segments[2]
                    if segments[:2] == ["api", "projects"] and len(segments) > 2
                    else None
                ),
                actor_user_id=session.user_id,
                action="module.denied",
                entity_kind="security",
                entity_id=ENGINEERING_MODULE,
                detail=detail,
            )
            return self._error(403, MODULE_DENIED, "error.module.denied", detail)
        decision = self._administration_api.module_gate(
            user_id=session.user_id,
            tenant_id=session.tenant_id,
            roles=session.roles,
        )
        if decision.allowed:
            return None
        detail = dict(module_denial_detail(ENGINEERING_MODULE, decision))
        segments = [segment for segment in urlsplit(path).path.split("/") if segment]
        # Audit the refusal against the project the request aimed at, so the
        # central audit window shows it beside the privilege denials; a path with
        # no project scope is recorded at tenant level.
        project_id = segments[2] if segments[:2] == ["api", "projects"] and len(segments) > 2 else None
        self._record_audit(
            tenant_id=session.tenant_id,
            project_id=project_id,
            actor_user_id=session.user_id,
            action="module.denied",
            entity_kind="security",
            entity_id=ENGINEERING_MODULE,
            detail=detail,
        )
        return self._error(403, MODULE_DENIED, "error.module.denied", detail)

    def _check_privilege_gate(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Refuse a mutation whose privilege the account's profile lacks.

        Administration Guide G57530-01 Chapter 8 (PDF pp. 61-73) pairs each box
        of the privilege matrix with a command; ``privilege_gates.GATE_RULES``
        holds the pairs, and this is where a request meets them. Everything else
        about the request is untouched: a route with no pair, an unresolvable
        scope or a missing administration API returns ``None`` so the handler
        below answers exactly as it did before.
        """

        if self._administration_api is None:
            return None
        verb = (method or "").upper()
        if verb not in {"POST", "PUT", "PATCH", "DELETE"}:
            return None
        segments = [segment for segment in urlsplit(path).path.split("/") if segment]
        if segments[:2] != ["api", "projects"] or len(segments) < 3:
            return None
        route = route_privilege(verb, path, body, project_id=segments[2])
        if route is None:
            return None
        try:
            session = self._api.get_session(session_id, now=now)
            context = self._api.open_project(session_id, segments[2], now=now).context
        except (ProjectLifecycleError, SessionError):
            # Unknown project, no membership, expired session: the route that is
            # about to run reports its own scope failure with its own code.
            return None
        decision = self._administration_api.mutation_gate(
            context.authorization_context(session.roles), route=route
        )
        # Only a matrix refusal is reported here. When the coarse role policy is
        # the one that says no — a viewer, or an account with no profile at all —
        # the route below answers with the code it has always answered with, so
        # switching the matrix on adds enforcement without re-labelling anything.
        if decision.reason != "profile-denied":
            return None
        self._record_audit(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            actor_user_id=session.user_id,
            action="privilege.denied",
            entity_kind="security",
            entity_id=decision.route.key if decision.route else None,
            detail=dict(denial_detail(decision)),
        )
        return self._error(
            403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
        )

    def _check_project_access_gate(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Refuse an activity-code read whose project the account cannot reach.

        G57530-01 chapter 10, p. 84: "The EPS-level activity codes that a user
        has access to is based on their project access", and step 3 of the same
        page: "Assign a project profile to the user. The project profile
        determines the privileges for all aspects of a project." The dictionary
        read is the surface that sentence governs, so it is asked here - through
        :meth:`AdministrationApi.project_access_gate`, which answers from the
        same rows the Users dialog's Project Access tab lists.

        Like the mutation gate this only ever reports a matrix refusal. A route
        outside the activity-code namespace, an administration API that is not
        composed, a scope this session cannot open and an account the matrix has
        never touched all return ``None``, so the handler below answers exactly as
        it did before.
        """

        if self._administration_api is None:
            return None
        segments = [segment for segment in urlsplit(path).path.split("/") if segment]
        if segments[:2] != ["api", "projects"] or len(segments) < 3:
            return None
        route = project_access_route(method, path, project_id=segments[2])
        if route is None:
            return None
        try:
            session = self._api.get_session(session_id, now=now)
            context = self._api.open_project(session_id, segments[2], now=now).context
        except (ProjectLifecycleError, SessionError):
            return None
        decision = self._administration_api.project_access_gate(
            context.authorization_context(session.roles), route=route
        )
        if decision.reason != "no-assigned-row":
            return None
        self._record_audit(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            actor_user_id=session.user_id,
            action="project.access.denied",
            entity_kind="security",
            entity_id=decision.route.key if decision.route else None,
            detail=dict(denial_detail(decision)),
        )
        return self._error(
            403, PRIVILEGE_DENIED, "error.privilege.denied", dict(denial_detail(decision))
        )

    def _matrix_authorized_context(
        self,
        context: ProjectContext,
        session: SessionResponse,
        *,
        method: str,
        path: str,
        body: bytes,
    ) -> AuthorizationContext:
        """The coarse authorization context, opened on the matrix answer.

        Chapter 8 (G57530-01 pp. 61-73) lets the assigned security profiles
        decide a command, and :meth:`_check_privilege_gate` refuses a profile that
        lacks the box. The application service behind a governed route still
        answers from the coarse Engineering role tokens, and an account created in
        the Users window carries nothing but ``viewer`` because the guide gives it
        a profile instead of a role. Without this the matrix grant is subtracted a
        few lines later: a Project Superuser's baseline capture answers 403 while
        its own privilege list says the box is held.

        The bridge is as wide as the command it serves and no wider. The token it
        adds is the coarse family of the granted privilege, it is added only while
        the matrix grants this route, an account no profile has touched keeps the
        answer it always had (``legacy-role-bridge``), and a profile that lacks the
        box is refused by the gate before this context is ever built.
        """

        auth = context.authorization_context(session.roles)
        if self._administration_api is None:
            return auth
        route = route_privilege(method, path, body, project_id=context.project_id)
        if route is None:
            return auth
        decision = self._administration_api.mutation_gate(auth, route=route)
        if decision.reason != "profile-granted":
            return auth
        return context.authorization_context(
            frozenset(session.roles) | matrix_role_tokens(route)
        )

    def _summarize_rows(
        self, scope: BackendScope, auth: AuthorizationContext
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """The three row sets a rollup reads, each through the boundary that owns it.

        ``P6WBSMasterAPI.list`` and ``P6ActivityMasterAPI.list`` already apply PROJECT_READ and the
        WBS branch-visibility filter (``p6_wbs_master_api.py:311-325``), so a summarize run can only
        ever roll what the same account can see. The assignment set comes from the read API behind
        ``/p6/resource-assignments``; a deployment without it rolls units and cost as absent rather
        than as zero.
        """

        wbs_rows = list(self._p6_wbs_master_api.list(scope, auth_context=auth))
        activity_rows = list(self._p6_activity_master_api.list(scope, auth_context=auth))
        assignment_rows: list[dict[str, Any]] = []
        if self._p6_resource_read_api is not None:
            assignment_rows = list(
                self._p6_resource_read_api.list_assignments(scope, auth_context=auth)
            )
        return wbs_rows, activity_rows, assignment_rows

    def _summarize_preferences(
        self, scope: BackendScope, auth: AuthorizationContext
    ) -> tuple[SummarizePeriods | None, Callable[[date], date] | None]:
        """The Admin, Preferences half of a run: the summarization section and the week's start day.

        Both come from the one row the Admin, Preferences dialog writes, read through that dialog's
        own API; ``preferences`` needs only PROJECT_READ, which the summarize caller already holds
        (it just opened the project). Ch. 12 printed p. 5 makes the starting day of week global —
        "This setting applies to all global, project, and resource calendars" — so the section's
        week buckets use it rather than a second weekday table.

        An unreadable row answers ``(None, None)``. That is not a fallback to the shipped defaults:
        a run that could not read the section writes no spreads at all and says so, because writing
        the defaults an administrator never confirmed would put rows in a register nobody asked for.
        """

        api = self._administration_api
        if api is None:
            return None, None
        try:
            dto = api.preferences(
                tenant_id=scope.tenant_id, project_id=scope.project_id, context=auth
            )
        except (TypeError, KeyError):
            return None, None
        if not isinstance(dto, Mapping):
            return None, None
        raw = dto.get("summarize_periods")
        periods: SummarizePeriods | None = None
        if isinstance(raw, Mapping):
            try:
                periods = SummarizePeriods.from_payload(raw)
            except P6SummarizePeriodError:
                periods = None
        week_bucket_start: Callable[[date], date] | None = None
        week_start = str(dto.get("week_start_day") or "").strip().lower()
        if week_start in WEEK_START_DAYS:
            week_bucket_start = GeneralSettings(week_start_day=week_start).week_bucket_start
        return periods, week_bucket_start

    def _summarize_spread_inputs(
        self, scope: BackendScope, auth: AuthorizationContext
    ) -> tuple[list[dict[str, Any]], list[Any]]:
        """The time-phased rows and the Financial Periods dictionary a spread run buckets.

        ``P6ResourceReadAPI.list_assignment_periods`` and ``P6FinancialPeriodAPI.list`` are the same
        boundaries the Resource Assignment and Admin, Financial Periods surfaces already answer
        through, both at PROJECT_READ, so a run cannot see a spread the account may not read. An
        absent read API contributes an empty list, which ``rollup_periods`` reports as the note
        ``no-timephased-assignment-rows`` rather than as a zero: ch. 11 printed p. 10 says a marked
        box with nothing to summarize stores nothing, and says nothing about inventing a bucket.
        """

        period_rows: list[dict[str, Any]] = []
        if self._p6_resource_read_api is not None:
            period_rows = list(
                self._p6_resource_read_api.list_assignment_periods(scope, auth_context=auth)
            )
        financial_periods: list[Any] = []
        if self._p6_financial_period_api is not None:
            financial_periods = list(
                self._p6_financial_period_api.list(scope, auth_context=auth)
            )
        return period_rows, financial_periods

    def _summarize_targets(
        self,
        session_id: str,
        *,
        primary_project_id: str,
        scope_choice: str,
        open_project_ids: Sequence[str],
        now: datetime,
    ) -> list[str]:
        """The projects one click covers — Help's Open Projects / All Projects fly-out.

        ``all_projects`` is the visible set from the same listing that backs ``GET /api/projects``,
        so the scope cannot reach a project the account may not open. ``open_projects`` is the tab
        set the client declares, always including the project in the path: the dialog that is open
        on a project is by definition open.
        """

        if scope_choice == "all_projects":
            listed: list[str] = []
            for project in self._api.list_projects(session_id, now=now).projects:
                project_id = str(getattr(project, "project_id", "") or "").strip()
                if project_id:
                    listed.append(project_id)
            return list(dict.fromkeys(listed))
        return list(
            dict.fromkeys(
                [primary_project_id]
                + [str(item).strip() for item in open_project_ids if str(item).strip()]
            )
        )

    def _summarize_baseline_inputs(
        self, scope: BackendScope, auth: AuthorizationContext
    ) -> tuple[bool, dict[str, Any] | None, list[Any]]:
        """The Project Baseline field's value for this project and the activity rows it names.

        Ch. 11 printed p. 11 of 31 (register p. 434) makes the field an input to the same command:
        "select the baseline you want to use to summarize baseline project data. If you want to use
        the current project to summarize baseline project data, select the current project." So the
        slot is read from the assignment register — PROJECT_READ, the privilege the caller already
        holds — and the rows come from whichever source that slot names: the snapshot read for a
        stored baseline, the capture's own current source for the live project. Reusing that source
        keeps one authority for "the project as it stands now" across Summarize, Update Baselines and
        Convert rather than letting three readers disagree about today's budget.

        The triple is ``(read, source, rows)``, and ``read`` is the part a dialog must not guess:
        ``(False, None, [])`` means this deployment has no assignment register, or the account could
        not read it, so the run leaves ``project_baseline_rollup`` standing and says
        ``baseline_read: false``. ``(True, None, [])`` is different — the operator really has assigned
        nothing, which the run reports as ``project-baseline-not-assigned``. An assigned snapshot that
        no longer resolves yields rows for a slot that was read, so the run notes
        ``assigned-baseline-has-no-activity-rows`` instead of inventing a window.
        """

        api = self._p6_baseline_assignment_api
        if api is None:
            return False, None, []
        try:
            source = api.project_baseline_source(scope, auth_context=auth)
        except (P6BaselineAssignmentError, AuthorizationError, TypeError, KeyError):
            return False, None, []
        if not isinstance(source, Mapping):
            return True, None, []
        kind = str(source.get("kind") or source.get("source_kind") or "").strip()
        if kind == BASELINE_SOURCE_CURRENT_PROJECT:
            current = self._p6_baseline_current_source
            if current is None:
                # The slot names the live project but this composition cannot read it; that is the
                # unread case, and the register keeps what the last real run stored.
                return False, None, []
            try:
                return True, dict(source), list(current.list_as_baseline(scope))
            except (
                P6CurrentActivityPersistenceError,
                P6BaselineActivityPersistenceError,
                TypeError,
                KeyError,
            ):
                return True, dict(source), []
        if kind != BASELINE_SOURCE_BASELINE:
            # A kind outside the assignment register's vocabulary is not a choice this command can
            # honour, so it is reported as unread rather than rolled under a label nobody selected.
            return False, None, []
        baseline_id = str(source.get("baseline_id") or "").strip()
        activity_api = self._p6_baseline_activity_api
        if baseline_id == "" or activity_api is None:
            return True, dict(source), []
        try:
            payload = activity_api.list(scope, baseline_id, auth_context=auth)
        except (
            P6BaselineActivityReadError,
            P6BaselineActivityPersistenceError,
            AuthorizationError,
            TypeError,
            KeyError,
        ):
            return True, dict(source), []
        rows = [row for row in (payload.get("activities") or ()) if isinstance(row, Mapping)]
        return True, dict(source), rows

    def _handle_summarize(
        self,
        session_id: str,
        method: str,
        path: str,
        *,
        body: bytes,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes]:
        """GET the Summarize dialog's catalogue; POST the rollup Help describes at pages.txt:23396-23420.

        A run that covers several projects reports one row per project: a project the account cannot
        open, or whose register is stale, fails on its own row instead of silently dropping out of a
        command whose whole purpose is to write values.
        """

        prefix = "/p6/summarize"
        project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
        suffix = path[len("/api/projects/") + len(project_id) + len(prefix):].strip("/")
        if not project_id:
            return self._error(400, "SUMMARIZE_REQUEST_INVALID", "error.request.invalid")
        # One sub-route, and it is the half of ch. 11 printed p. 10 the run cannot do: the spreads a
        # cleared box leaves standing "are not removed; you must remove them manually". Anything else
        # under the prefix is still the 405 it was before this route existed.
        removal = suffix == "spreads"
        if suffix and not removal:
            return self._error(405, "SUMMARIZE_ROUTE_NOT_FOUND", "error.route.not_found")
        if removal:
            if method != "DELETE":
                return self._error(405, "SUMMARIZE_METHOD_NOT_ALLOWED", "error.request.invalid")
        elif method not in {"GET", "POST"}:
            return self._error(405, "SUMMARIZE_METHOD_NOT_ALLOWED", "error.request.invalid")
        try:
            project_context = self._api.open_project(session_id, project_id, now=now).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(
                    403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied"
                )
            raise
        session = self._api.get_session(session_id, now=now)
        auth = self._matrix_authorized_context(
            project_context, session, method=method, path=path, body=body
        )
        scope = BackendScope(
            project_context.tenant_id, project_context.project_id, project_context.revision
        )
        store = self._project_summary_store
        state: dict[str, Any] | None = None
        stored_rows: list[dict[str, Any]] = []
        stored_periods: list[dict[str, Any]] = []
        stored_baseline_rows: list[dict[str, Any]] = []
        if store is not None:
            try:
                state = store.get_state(
                    tenant_id=project_context.tenant_id, project_id=project_context.project_id
                )
                stored_rows = list(
                    store.list_rows(
                        tenant_id=project_context.tenant_id,
                        project_id=project_context.project_id,
                    )
                )
                stored_periods = list(
                    store.list_periods(
                        tenant_id=project_context.tenant_id,
                        project_id=project_context.project_id,
                    )
                )
            except (TypeError, KeyError):
                return self._error(500, "INTERNAL_ERROR", "error.internal")
            except ProjectSummaryError as exc:
                return self._error(400, exc.code, "error.request.invalid")
        if store is not None:
            try:
                stored_baseline_rows = list(
                    store.list_baseline_rows(
                        tenant_id=project_context.tenant_id,
                        project_id=project_context.project_id,
                    )
                )
            except AttributeError:
                # A register built before migration step 59 has no baseline half to show, which the
                # catalogue reports as an empty list beside a field it could still read.
                stored_baseline_rows = []
            except (TypeError, KeyError):
                return self._error(500, "INTERNAL_ERROR", "error.internal")
            except ProjectSummaryError as exc:
                return self._error(400, exc.code, "error.request.invalid")
        try:
            wbs_rows, activity_rows, assignment_rows = self._summarize_rows(scope, auth)
        except AuthorizationError as exc:
            return self._error(
                403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied"
            )
        except (TypeError, KeyError):
            return self._error(500, "INTERNAL_ERROR", "error.internal")

        if method == "GET":
            try:
                listed_projects = [
                    {
                        "project_id": str(getattr(project, "project_id", "") or "").strip() or None,
                        "name": getattr(project, "name", None),
                    }
                    for project in self._api.list_projects(session_id, now=now).projects
                ]
            except (ProjectLifecycleError, SessionError):
                listed_projects = []
            periods, _ = self._summarize_preferences(scope, auth)
            baseline_read, baseline_source, _ = self._summarize_baseline_inputs(scope, auth)
            catalogue = build_summarize_catalogue(
                scope={
                    "tenant_id": project_context.tenant_id,
                    "project_id": project_context.project_id,
                    "revision": project_context.revision,
                },
                project_state=state,
                wbs_nodes=wbs_rows,
                stored_rows=stored_rows,
                projects=[item for item in listed_projects if item["project_id"]],
                summarize_periods=periods,
                spreads=stored_periods,
                spreads_truncated=len(stored_periods) >= PERIOD_VIEW_LIMIT,
                baseline_read=baseline_read,
                baseline_source=baseline_source,
                stored_baseline_rows=stored_baseline_rows,
            )
            catalogue["store_available"] = store is not None
            return self._json(200, catalogue)

        if removal:
            # "you must remove them manually" (ch. 11 printed p. 10). The run cannot do this: its own
            # delete is scoped to the modes the stored section marks, so the cleared box's rows are
            # unreachable from POST. Here the operator states the modes, and the receipt counts what
            # went and what stands.
            if store is None:
                return self._error(503, "SUMMARIZE_STORE_UNAVAILABLE", "error.summarize.unavailable")
            try:
                removal_payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                request = summarize_removal_from_payload(removal_payload)
            except UnicodeDecodeError:
                return self._error(400, "SUMMARIZE_REQUEST_INVALID", "error.request.invalid")
            except ValueError as exc:
                code = str(exc)
                known = {
                    "SUMMARIZE_CONTRACT_VERSION_UNSUPPORTED",
                    "SUMMARIZE_PERIOD_MODE_INVALID",
                    "SUMMARIZE_REMOVAL_MODES_REQUIRED",
                    "SUMMARIZE_REQUEST_INVALID",
                    "SUMMARIZE_REQUEST_UNKNOWN_FIELDS",
                }
                return self._error(
                    400, code if code in known else "SUMMARIZE_REQUEST_INVALID", "error.request.invalid"
                )
            try:
                receipt = store.remove_periods(
                    tenant_id=project_context.tenant_id,
                    project_id=project_context.project_id,
                    modes=request["modes"],
                    expected_revision=request["expected_revision"],
                )
            except ProjectSummaryError as exc:
                if exc.code == "SUMMARIZE_REVISION_CONFLICT":
                    return self._error(409, exc.code, "error.revision.conflict")
                return self._error(400, exc.code, "error.request.invalid")
            except (TypeError, KeyError):
                return self._error(500, "INTERNAL_ERROR", "error.internal")
            self._record_audit(
                tenant_id=project_context.tenant_id,
                project_id=project_context.project_id,
                actor_user_id=session.user_id,
                action="summarize.spreads.removed",
                entity_kind="summary_spreads",
                entity_id=project_context.project_id,
                detail={
                    "modes": list(receipt["modes_removed"]),
                    "rows_removed": int(receipt["rows_removed"]),
                    "rows_per_mode": dict(receipt["rows_per_mode"]),
                    "standing_per_mode": dict(receipt["standing_per_mode"]),
                    "record_revision": int(receipt["record_revision"]),
                },
            )
            return self._json(
                200,
                {
                    "contract_version": SUMMARIZE_CONTRACT,
                    "kind": SUMMARIZE_REMOVAL_RESULT_KIND,
                    "project_id": project_context.project_id,
                    **receipt,
                },
            )

        try:
            payload = json.loads(body.decode("utf-8") or "{}") if body else {}
            arguments = summarize_request_from_payload(payload)
        except UnicodeDecodeError:
            return self._error(400, "SUMMARIZE_REQUEST_INVALID", "error.request.invalid")
        except ValueError as exc:
            code = str(exc)
            known = {
                "SUMMARIZE_CONTRACT_VERSION_UNSUPPORTED",
                "SUMMARIZE_REQUEST_INVALID",
                "SUMMARIZE_REQUEST_UNKNOWN_FIELDS",
                "SUMMARIZE_SCOPE_INVALID",
                "SUMMARIZE_STARTING_WBS_NOT_FOUND",
                "SUMMARIZE_WBS_LEVEL_INVALID",
            }
            return self._error(
                400, code if code in known else "SUMMARIZE_REQUEST_INVALID", "error.request.invalid"
            )
        if store is None:
            # Help's sentence is "saves the new summary values to the project database". Without a
            # register the command cannot keep that promise, so it refuses rather than rolling in
            # memory and showing values nothing stored.
            return self._error(503, "SUMMARIZE_STORE_UNAVAILABLE", "error.summarize.unavailable")
        ceiling = arguments["summarize_to_wbs_level"]
        if ceiling is None and state is not None:
            ceiling = state.get("summarize_to_wbs_level")
        expected = arguments["expected_revisions"]
        targets = self._summarize_targets(
            session_id,
            primary_project_id=project_context.project_id,
            scope_choice=arguments["scope"],
            open_project_ids=arguments["open_project_ids"],
            now=now,
        )
        results: list[dict[str, Any]] = []
        for target_id in targets:
            try:
                target_context = self._api.open_project(session_id, target_id, now=now).context
            except ProjectLifecycleError as exc:
                results.append(
                    {
                        "project_id": target_id,
                        "error": _stable_error_code(exc, "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"),
                    }
                )
                continue
            target_scope = BackendScope(
                target_context.tenant_id, target_context.project_id, target_context.revision
            )
            target_auth = self._matrix_authorized_context(
                target_context,
                session,
                method="POST",
                path=f"/api/projects/{target_context.project_id}{prefix}",
                body=body,
            )
            try:
                target_wbs, target_activities, target_assignments = self._summarize_rows(
                    target_scope, target_auth
                )
            except AuthorizationError as exc:
                results.append(
                    {
                        "project_id": target_id,
                        "error": _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                    }
                )
                continue
            except (TypeError, KeyError):
                return self._error(500, "INTERNAL_ERROR", "error.internal")
            target_periods, target_week_start = self._summarize_preferences(
                target_scope, target_auth
            )
            # The Project Baseline field is read per target: a run over All Projects rolls each
            # project against the baseline that project selected, not against the dialog's own.
            target_baseline_read, target_baseline_source, target_baseline_rows = (
                self._summarize_baseline_inputs(target_scope, target_auth)
            )
            target_spreads, target_financial = self._summarize_spread_inputs(
                target_scope, target_auth
            )
            results.append(
                summarize_project(
                    tenant_id=target_context.tenant_id,
                    project_id=target_context.project_id,
                    project_name=getattr(target_context, "name", None),
                    store=store,
                    wbs_rows=target_wbs,
                    activity_rows=target_activities,
                    assignment_rows=target_assignments,
                    summarize_to_wbs_level=ceiling,
                    starting_wbs_id=(
                        arguments["starting_wbs_id"]
                        if target_context.project_id == project_context.project_id
                        else None
                    ),
                    expected_revision=expected.get(target_context.project_id),
                    summarized_at=now,
                    period_rows=target_spreads,
                    summarize_periods=target_periods,
                    financial_periods=target_financial,
                    week_bucket_start=target_week_start,
                    **(
                        # An unread slot is not sent at all: ``summarize_project`` distinguishes "the
                        # register was not read" from "the register is empty", and only the second may
                        # report a note.
                        {
                            "baseline_source": target_baseline_source,
                            "baseline_rows": target_baseline_rows,
                        }
                        if target_baseline_read
                        else {}
                    ),
                )
            )
        failures = [item for item in results if item.get("error")]
        status = 409 if failures and len(failures) == len(results) else 200
        return self._json(
            status,
            {
                "contract_version": SUMMARIZE_CONTRACT,
                "kind": SUMMARIZE_RESULT_KIND,
                "scope": {
                    "choice": arguments["scope"],
                    "project_id": project_context.project_id,
                    "tenant_id": project_context.tenant_id,
                },
                "starting_wbs_id": arguments["starting_wbs_id"],
                "summarize_to_wbs_level": ceiling,
                "fields": list(SUMMARIZE_FIELDS),
                "projects": results,
                "projects_run": len(results) - len(failures),
                "projects_failed": len(failures),
                "rows_written": sum(int(item.get("rows_written") or 0) for item in results),
                # The spread half reports its own totals: ch. 11 printed p. 10 makes the two modes
                # separable, so a run that wrote 40 rollup rows and no spreads has to say so rather
                # than leave the dialog guessing which register moved.
                "spreads_written": sum(int(item.get("spreads_written") or 0) for item in results),
                # The baseline half reports its own totals for the same reason the spread half does:
                # ch. 11's Project Baseline field can be left unassigned while the roll still runs, and
                # a dialog that saw only ``rows_written`` could not tell those two apart.
                "baseline_rows_written": sum(
                    int(item.get("baseline_rows_written") or 0) for item in results
                ),
                "baseline_read": any(item.get("baseline_read") for item in results),
                "baseline_source_kinds": sorted(
                    {
                        kind
                        for item in results
                        for kind in [item.get("baseline_source_kind")]
                        if kind
                    }
                ),
                "baseline_notes": sorted(
                    {note for item in results for note in item.get("baseline_notes") or ()}
                ),
                "period_modes_selected": sorted(
                    {
                        mode
                        for item in results
                        for mode in item.get("period_modes_selected") or ()
                    }
                ),
                "period_notes": sorted(
                    {note for item in results for note in item.get("period_notes") or ()}
                ),
                # False means no target's Admin, Preferences row could be read, so no spreads were
                # written anywhere; the dialog states that instead of showing an empty spread list.
                "summarize_periods_read": any(
                    item.get("summarize_periods_read") for item in results
                ),
                "errors": [
                    {"project_id": item.get("project_id"), "code": item["error"]}
                    for item in failures
                ],
            },
        )

    # The navigator reads one tenant's whole project set at once, so it needs the bound a
    # single-project register never carried: the number of projects a session can open is
    # not limited anywhere else. A cut is reported as ``truncated``, never hidden.
    NAVIGATOR_DEFAULT_LIMIT = 200
    NAVIGATOR_MAX_LIMIT = 1_000

    @classmethod
    def _navigator_limit(cls, raw: str | None) -> int:
        """Clamp the ``?limit=`` query to the aggregated read bound.

        A value the client cannot mean (blank, not a number, zero, negative) falls back to
        the default rather than refusing the window: the limit is a display bound, not a
        guard against misuse, and Help gives the navigator no error state for it.
        """

        if raw is None or raw.strip() == "":
            return cls.NAVIGATOR_DEFAULT_LIMIT
        try:
            value = int(raw, 10)
        except (TypeError, ValueError):
            return cls.NAVIGATOR_DEFAULT_LIMIT
        if value < 1:
            return cls.NAVIGATOR_DEFAULT_LIMIT
        return min(cls.NAVIGATOR_MAX_LIMIT, value)

    def _handle_issue_navigator_route(
        self,
        query: str,
        *,
        session_id: str,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes]:
        """Tools, Issue Navigator: one authorised read over the visible projects.

        Help's task starts "Choose Tools, Issue Navigator" (Chapter 6, pages.txt:16699 on the
        page footed `Page 43 of 61`) and its window "Lists open issues (and associated details)"
        (pages.txt:32776-32789, footed `Page 92 of 187`); the
        matrix criterion for this row asks for issues from multiple projects in one list.
        So the navigator is not a second register with its own rules — it is the same
        ``P6IssueAPI`` read, run once over every project the session can see. The target
        set is deliberately ``GET /api/projects`` narrowed by the session's portfolio
        choice: the projects the shell already lists are the projects the window scans, and
        a project the navigator could not reach answers as its own ``skipped`` row instead
        of failing the read or vanishing.

        Shared reference projects are not filtered out by name here: the scan set is exactly
        this session's own project list narrowed by its portfolio choice, which is what the
        shell already shows. What keeps the window single-tenant is the read itself —
        ``P6IssueAPI.navigator`` refuses a target set that spans tenants rather than joining
        across them, and the preview runtime lists every project under one tenant.
        """

        if self._p6_issue_api is None:
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        params = parse_qs(query, keep_blank_values=True)

        def filter_value(name: str) -> str | None:
            raw = params.get(name, (None,))[-1]
            if raw is None:
                return None
            trimmed = raw.strip()
            if trimmed == "":
                # An empty query field is the client clearing its filter, not a value the
                # store should reject as INVALID_<NAME>_FILTER.
                return None
            return trimmed

        listing = self._api.list_projects(session_id, now=now)
        visible = {
            project.project_id: project
            for project in self._portfolio_visible(session_id, listing.projects)
        }
        session = self._api.get_session(session_id, now=now)
        requested = [value.strip() for value in params.get("project", ()) if value.strip()]
        targets: list[tuple[BackendScope, AuthorizationContext]] = []
        skipped: list[dict[str, Any]] = []
        for project_id in requested or list(visible):
            if project_id not in visible:
                # Asking for a project this session's own list does not show is a refusal
                # about that row; the rest of the window still answers.
                skipped.append({"project_id": project_id, "error": "PROJECT_NOT_VISIBLE"})
                continue
            try:
                context = self._api.open_project(session_id, project_id, now=now).context
            except ProjectLifecycleError as exc:
                skipped.append(
                    {
                        "project_id": project_id,
                        "error": _stable_error_code(
                            exc, "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED"
                        ),
                    }
                )
                continue
            targets.append(
                (
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    context.authorization_context(session.roles),
                )
            )
        try:
            payload = self._p6_issue_api.navigator(
                targets,
                state=filter_value("state") or "open",
                status=filter_value("status"),
                priority=filter_value("priority"),
                owner=filter_value("owner"),
                issue_type=filter_value("issue_type"),
                search=filter_value("search"),
                limit=self._navigator_limit(params.get("limit", (None,))[-1]),
            )
        except AuthorizationError as exc:
            return self._error(
                403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied"
            )
        except P6IssuePersistenceError as exc:
            return self._error(400, str(exc), "error.request.invalid")
        payload["skipped"] = [*skipped, *payload["skipped"]]
        return self._json(200, payload)

    def _external_application_reply(self, result: dict[str, object]) -> tuple[int, dict[str, object], bytes]:
        """Transport status for a dictionary error DTO.

        The service already decided *what kind* of failure this is; the route only says which
        HTTP code the workspace maps that kind to, so a new error code cannot silently arrive as
        a 200 the way an unmapped branch would.
        """

        code = str(result.get("code") or "EXTERNAL_APPLICATION_REQUEST_INVALID")
        if code == "EXTERNAL_APPLICATION_NOT_FOUND":
            return self._error(404, code, "error.external_application.not_found")
        if code in {
            "EXTERNAL_APPLICATION_REVISION_CONFLICT",
            "EXTERNAL_APPLICATION_NAME_NOT_UNIQUE",
            "EXTERNAL_APPLICATION_IDEMPOTENCY_KEY_REUSE",
        }:
            return self._error(409, code, "error.external_application.conflict")
        if str(result.get("category")) == "authorization":
            return self._error(403, code, "error.external_application.denied")
        if str(result.get("category")) == "persistence":
            return self._error(503, code, "error.external_application.unavailable")
        return self._error(400, code, "error.external_application.invalid")

    def _external_application_revision(self, raw: object) -> int:
        if isinstance(raw, bool) or raw in (None, ""):
            raise ValueError("INVALID_EXPECTED_EXTERNAL_APPLICATION_REVISION")
        return int(raw)

    def _external_application_launch(
        self, context, session, query: dict[str, str]
    ) -> ExternalApplicationLaunchContext:
        """The selection a Tools row resolves against, taken only from the request.

        Help's disabling rules speak of projects the operator has open (23048, 23089-23091). The
        server cannot see a workstation's tabs, so the shell declares them: the project in the URL
        is the selected one, ``open_projects`` is the shell's own list, and an explicit empty
        ``open_projects=`` is the honest "nothing is open" answer rather than a guess. Absent the
        parameter, the window in the URL counts as open, which is what the request itself proves.
        """

        if "open_projects" in query:
            opened = tuple(part.strip() for part in query["open_projects"].split(",") if part.strip())
        else:
            opened = (context.project_id,)
        codes = tuple(
            part.strip()
            for part in (query.get("project_codes") or "").split(",")
            if part.strip()
        )
        return ExternalApplicationLaunchContext(
            user_id=session.user_id,
            open_project_ids=opened,
            selected_project_id=(query.get("selected_project") or "").strip()
            or context.project_id,
            selected_baseline_id=(query.get("selected_baseline") or "").strip(),
            project_codes=codes,
            language=(query.get("language") or "en").strip() or "en",
            country=(query.get("country") or "US").strip() or "US",
        )

    def _handle_external_application_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now,
        body: bytes,
        headers,
    ):
        """Tools > Launching External Applications (Help v26 Ch. 11) as a stored dictionary.

        Two scopes share one path family, because Ch. 14 gives them two different privilege
        boxes: ``/api/projects/<id>/external-applications`` is the tenant-wide list and
        ``/api/projects/<id>/external-applications/project`` is the open project's own list.
        ``/menu`` is the merged Tools rows for this selection and ``/<entry>/resolve`` is the
        launch payload; both are reads, so a profile that may not administer the dictionary can
        still use a tool the administrator defined for it.
        """

        api = self._external_application_api
        if api is None:
            return None
        split = urlsplit(path)
        if not split.path.startswith("/api/projects/"):
            return None
        project_part, marker, tail = split.path[len("/api/projects/") :].partition(
            "/external-applications"
        )
        if not marker or not project_part or (tail and not tail.startswith("/")):
            return None
        try:
            context = self._api.open_project(session_id, project_part, now=now).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(
                    403,
                    _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                    "error.authorization.denied",
                )
            raise
        session = self._api.get_session(session_id, now=now)
        auth = context.authorization_context(session.roles)
        query = {
            key: values[-1] for key, values in parse_qs(split.query, keep_blank_values=True).items()
        }
        launch = self._external_application_launch(context, session, query)
        parts = [part for part in tail.strip("/").split("/") if part]

        if method == "GET" and parts == ["menu"]:
            result = api.menu(
                tenant_id=context.tenant_id,
                project_id=context.project_id,
                context=auth,
                launch=launch,
            )
            return self._json(200, result) if "items" in result else self._external_application_reply(result)

        scope = EXTERNAL_APPLICATION_GLOBAL_SCOPE
        if parts and parts[0] == "project":
            scope = EXTERNAL_APPLICATION_PROJECT_SCOPE
            parts = parts[1:]
        scoped_project_id = context.project_id if scope == EXTERNAL_APPLICATION_PROJECT_SCOPE else ""

        try:
            payload = json.loads(body.decode("utf-8") or "{}") if body else {}
            if not isinstance(payload, dict):
                raise ValueError("EXTERNAL_APPLICATION_REQUEST_INVALID")
            if method in {"POST", "PUT", "PATCH"} and not parts:
                entry_name = str(payload.get("entry_name") or "")
                record = external_application_record_from_payload(
                    payload,
                    tenant_id=context.tenant_id,
                    scope=scope,
                    project_id=scoped_project_id,
                    entry_name=entry_name,
                )
                result = api.create(
                    record,
                    context=auth,
                    idempotency_key=(
                        headers.get("Idempotency-Key") or payload.get("idempotency_key") or ""
                    ),
                    actor_id=session.user_id,
                    occurred_at=now,
                )
                return self._json(200, result) if "entry_name" in result else self._external_application_reply(result)
            if method == "GET" and not parts:
                limit_raw = query.get("limit")
                result = api.list(
                    tenant_id=context.tenant_id,
                    scope=scope,
                    project_id=scoped_project_id,
                    context=auth,
                    visible_only=query.get("visible") in {"true", "1", "Y"},
                    search=query.get("search"),
                    limit=int(limit_raw) if limit_raw not in {None, ""} else None,
                )
                return (
                    self._json(200, result)
                    if "applications" in result
                    else self._external_application_reply(result)
                )
            if len(parts) == 1:
                entry_name = parts[0]
                if method == "GET":
                    result = api.read(
                        tenant_id=context.tenant_id,
                        scope=scope,
                        project_id=scoped_project_id,
                        entry_name=entry_name,
                        context=auth,
                    )
                    return (
                        self._json(200, result)
                        if "entry_name" in result
                        else self._external_application_reply(result)
                    )
                if method in {"PUT", "PATCH"}:
                    current = api.read(
                        tenant_id=context.tenant_id,
                        scope=scope,
                        project_id=scoped_project_id,
                        entry_name=entry_name,
                        context=auth,
                    )
                    if "entry_name" not in current:
                        return self._external_application_reply(current)
                    base = external_application_record_from_payload(
                        current,
                        tenant_id=context.tenant_id,
                        scope=scope,
                        project_id=scoped_project_id,
                        entry_name=entry_name,
                    )
                    record = base.with_overrides(payload)
                    result = api.update(
                        record,
                        expected_revision=self._external_application_revision(
                            payload.get("expected_revision")
                            or query.get("expected_revision")
                            or headers.get("X-Expected-Revision")
                        ),
                        context=auth,
                        actor_id=session.user_id,
                        occurred_at=now,
                        audit_reason=str(payload.get("reason") or ""),
                    )
                    return (
                        self._json(200, result)
                        if "entry_name" in result
                        else self._external_application_reply(result)
                    )
                if method == "DELETE":
                    result = api.delete(
                        tenant_id=context.tenant_id,
                        scope=scope,
                        project_id=scoped_project_id,
                        entry_name=entry_name,
                        expected_revision=self._external_application_revision(
                            query.get("expected_revision")
                            or payload.get("expected_revision")
                            or headers.get("X-Expected-Revision")
                        ),
                        context=auth,
                        actor_id=session.user_id,
                        occurred_at=now,
                        audit_reason=str(payload.get("reason") or query.get("reason") or ""),
                    )
                    return (
                        self._json(200, result)
                        if result.get("deleted")
                        else self._external_application_reply(result)
                    )
                return None
            if len(parts) == 2 and method == "GET" and parts[1] == "resolve":
                result = api.resolve(
                    tenant_id=context.tenant_id,
                    scope=scope,
                    project_id=scoped_project_id,
                    entry_name=parts[0],
                    context=auth,
                    launch=launch,
                )
                return (
                    self._json(200, result)
                    if "resolved_parameters" in result
                    else self._external_application_reply(result)
                )
            if len(parts) == 2 and method == "GET" and parts[1] == "history":
                result = api.history(
                    tenant_id=context.tenant_id,
                    scope=scope,
                    project_id=scoped_project_id,
                    entry_name=parts[0],
                    context=auth,
                )
                return (
                    self._json(200, result)
                    if "events" in result
                    else self._external_application_reply(result)
                )
            return None
        except ProjectLifecycleError as exc:
            return self._error(
                403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied"
            )
        except (ValueError, TypeError) as exc:
            code = str(exc) or "EXTERNAL_APPLICATION_REQUEST_INVALID"
            if not code.startswith(("INVALID_", "EXTERNAL_APPLICATION_")):
                code = "EXTERNAL_APPLICATION_REQUEST_INVALID"
            return self._error(400, code, "error.external_application.invalid")
        except (PermissionError, KeyError) as exc:
            return self._external_application_reply(external_application_error_payload(exc))

    def handle(
        self,
        method: str,
        path: str,
        *,
        cookies: Mapping[str, str] | None = None,
        body: bytes = b"",
        headers: Mapping[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        session_id = (cookies or {}).get(self.SESSION_COOKIE)
        request_headers = headers or {}
        worker_response = self._handle_scheduling_worker_route(
            method, path, headers=request_headers, body=body
        )
        if worker_response is not None:
            # The worker endpoints are machine-to-machine and authenticate with
            # the shared worker token, not with a browser session cookie.
            return worker_response
        if not session_id:
            return self._error(401, "SESSION_REQUIRED", "error.session.required")

        try:
            now = self._clock.now()
            module_response = self._check_module_gate(
                path, session_id=session_id, now=now
            )
            if module_response is not None:
                return module_response
            gate_response = self._check_privilege_gate(
                method, path, session_id=session_id, now=now, body=body
            )
            if gate_response is not None:
                return gate_response
            access_response = self._check_project_access_gate(
                method, path, session_id=session_id, now=now
            )
            if access_response is not None:
                return access_response
            collaboration_response = self._handle_project_collaboration_route(
                method, path, session_id=session_id, now=now, body=body
            )
            if collaboration_response is not None:
                return collaboration_response
            external_application_response = self._handle_external_application_route(
                method, path, session_id=session_id, now=now, body=body, headers=request_headers
            )
            if external_application_response is not None:
                return external_application_response
            if self._form_builder_routes is not None:
                form_path = urlsplit(path).path
                if form_path.startswith(ORGANIZATION_ROUTE) or (
                    form_path.startswith("/api/projects/") and "/forms" in form_path
                ):
                    return self._handle_form_route(
                        method, path, session_id=session_id, now=now, body=body, headers=request_headers
                    )
            baseline_capture_response = self._handle_baseline_capture_route(
                method, path, session_id=session_id, now=now, body=body
            )
            if baseline_capture_response is not None:
                return baseline_capture_response
            baseline_update_response = self._handle_baseline_update_route(
                method, path, session_id=session_id, now=now, body=body
            )
            if baseline_update_response is not None:
                return baseline_update_response
            baseline_role_response = self._handle_baseline_role_route(
                method, path, session_id=session_id, now=now, body=body
            )
            if baseline_role_response is not None:
                return baseline_role_response
            earned_value_response = self._handle_earned_value_route(
                method, path, session_id=session_id, now=now, body=body
            )
            if earned_value_response is not None:
                return earned_value_response
            earned_value_period_response = self._handle_earned_value_period_route(
                method, path, session_id=session_id, now=now, body=body
            )
            if earned_value_period_response is not None:
                return earned_value_period_response
            cash_flow_response = self._handle_cash_flow_route(
                method, path, session_id=session_id, now=now
            )
            if cash_flow_response is not None:
                return cash_flow_response
            if method == "GET" and path == "/api/v1/schedule/code-reference":
                # The catalogue contains no project records, but a valid active session is required.
                self._api.get_session(session_id, now=now)
                return self._json(200, build_scheduling_code_reference_payload())
            if method == "GET" and path == "/api/session":
                response = self._api.get_session(session_id, now=now)
                # The session id is a bearer credential held in an HttpOnly
                # cookie; never echo it in a body scripts and proxies can read.
                return self._json(200, {
                    "user_id": response.user_id,
                    "tenant_id": response.tenant_id,
                    "roles": sorted(response.roles),
                    "expires_at": response.expires_at.isoformat(),
                })
            if method == "GET" and urlsplit(path).path == "/api/audit":
                # Tenant-wide central audit, platform owner only (the "global"
                # audit view). Project-scoped readers use the project endpoint.
                if self._central_audit_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                audit_session = self._api.get_session(session_id, now=now)
                if not is_platform_owner(audit_session.roles):
                    return self._error(
                        403, "AUTHORIZATION_DENIED", "error.authorization.denied"
                    )
                audit_query = {
                    key: values[-1]
                    for key, values in parse_qs(
                        urlsplit(path).query, keep_blank_values=True
                    ).items()
                }
                audit_limit = _parse_audit_limit(audit_query.get("limit"))
                return self._json(
                    200,
                    {
                        "contract_version": "cubi-central-audit.v1",
                        "events": list(
                            self._central_audit_api.list_tenant(
                                audit_session.tenant_id, limit=audit_limit
                            )
                        ),
                    },
                )
            if (
                method == "GET"
                and path.startswith("/api/projects/")
                and urlsplit(path).path.endswith("/audit")
            ):
                audit_project_id = urlsplit(path).path[
                    len("/api/projects/") : -len("/audit")
                ].rstrip("/")
                if audit_project_id and "/" not in audit_project_id:
                    if self._central_audit_api is None:
                        return self._error(
                            404, "ROUTE_NOT_FOUND", "error.route.not_found"
                        )
                    try:
                        audit_context = self._api.open_project(
                            session_id, audit_project_id, now=now
                        ).context
                    except ProjectLifecycleError as exc:
                        if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                            return self._error(
                                403,
                                _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                                "error.authorization.denied",
                            )
                        raise
                    audit_session = self._api.get_session(session_id, now=now)
                    audit_auth = audit_context.authorization_context(
                        audit_session.roles
                    )
                    audit_query = {
                        key: values[-1]
                        for key, values in parse_qs(
                            urlsplit(path).query, keep_blank_values=True
                        ).items()
                    }
                    audit_limit = _parse_audit_limit(audit_query.get("limit"))
                    try:
                        events = self._central_audit_api.list_project(
                            BackendScope(
                                audit_context.tenant_id,
                                audit_context.project_id,
                                audit_context.revision,
                            ),
                            auth_context=audit_auth,
                            limit=audit_limit,
                        )
                    except AuthorizationError as exc:
                        return self._error(
                            403,
                            _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                            "error.authorization.denied",
                        )
                    return self._json(
                        200,
                        {
                            "contract_version": "cubi-central-audit.v1",
                            "events": list(events),
                        },
                    )
            if method == "GET" and path == "/api/projects":
                response = self._api.list_projects(session_id, now=now)
                # Help's portfolio is a filter on this list, not a different database: "Only
                # projects in the selected portfolio are available in the Open Project table"
                # (pages.txt:33562). The session's current choice narrows the rows the account may
                # already read; with no store, or with the default key, every readable project
                # answers exactly as it did before this row existed.
                visible = self._portfolio_visible(session_id, response.projects)
                return self._json(200, {
                    "projects": [asdict(project) for project in visible]
                })
            if path == "/api/session/portfolio" and method in ("GET", "PUT", "POST"):
                # PUT is the canonical write for a session preference; POST answers the same
                # write because the client transport guarantees post() and only optionally
                # put(). Both verbs set one value, so neither can half-apply.
                return self._handle_session_portfolio(
                    "PUT" if method in ("PUT", "POST") else method,
                    session_id,
                    now=now,
                    body=body,
                )
            if method == "GET" and path == "/api/shared-projects":
                response = self._api.list_shared_reference_projects(session_id, now=now)
                return self._json(200, {
                    "projects": [asdict(project) for project in response.projects]
                })
            if method == "GET" and urlsplit(path).path == "/api/p6/issue-navigator":
                # The window is a top-level command because Help opens it from Tools, not
                # from a project; the project each row belongs to travels with the row.
                return self._handle_issue_navigator_route(
                    urlsplit(path).query, session_id=session_id, now=now
                )
            if method == "GET" and path.startswith("/api/projects/") and path.count("/") == 3:
                project_id = path[len("/api/projects/"):]
                if not project_id:
                    return self._error(400, "PROJECT_ID_REQUIRED", "error.project.id_required")
                project = self._api.get_project(session_id, project_id, now=now)
                return self._json(200, {"project": asdict(project)})
            if method == "GET" and path in (
                "/api/v1/workspace/control-room/read",
                "/api/v2/workspace/control-room/read",
            ):
                is_v2_workspace_read = path == "/api/v2/workspace/control-room/read"
                if is_v2_workspace_read and self._workspace_read_v2_service is None:
                    return self._error(404, "WORKSPACE_READ_NOT_CONFIGURED", "error.route.not_found")
                if not is_v2_workspace_read and self._backend_p0_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                tenant_id = request_headers.get("X-Tenant-Id")
                project_id = request_headers.get("X-Project-Id")
                revision_raw = request_headers.get("X-Project-Revision")
                if not tenant_id or not project_id or not revision_raw:
                    return self._error(400, "WORKSPACE_READ_REQUEST_INVALID", "error.request.invalid")
                try:
                    revision = int(revision_raw)
                except (TypeError, ValueError):
                    return self._error(400, "WORKSPACE_READ_REQUEST_INVALID", "error.request.invalid")
                if revision < 0 or str(revision) != revision_raw.strip():
                    return self._error(400, "WORKSPACE_READ_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                if tenant_id != context.tenant_id:
                    return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")
                if revision != context.revision and is_v2_workspace_read:
                    # The v2 scope must match the authoritative project revision;
                    # a stale client never reads a different revision.
                    return self._error(
                        409,
                        "STALE_WORKSPACE_READ_SCOPE",
                        "error.workspace_read.stale_scope",
                    )
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                if is_v2_workspace_read:
                    try:
                        result = self._workspace_read_v2_service.read(
                            BackendScope(context.tenant_id, context.project_id, revision),
                            auth_context=auth,
                        )
                    except BackendApplicationError as exc:
                        result = exc.to_dto()
                else:
                    result = self._backend_p0_api.read_workspace_control_room(
                        tenant_id=context.tenant_id,
                        project_id=context.project_id,
                        revision=revision,
                        auth_context=auth,
                    )
                if result is None:
                    return self._error(404, "WORKSPACE_READ_NOT_FOUND", "error.workspace_read.not_found")
                if not isinstance(result, dict):
                    return self._error(502, "INVALID_WORKSPACE_READ_RESPONSE", "error.workspace_read.invalid_payload")
                backend_error = result.get("error")
                if isinstance(backend_error, dict):
                    category = backend_error.get("category")
                    status = {"authorization": 403, "not_found": 404, "conflict": 409, "validation": 400}.get(category, 500)
                    return self._json(status, result)
                return self._json(200, result)
            if method == "POST" and path == "/api/v1/schedule/query":
                if self._schedule_query_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict):
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                if payload.get("contract_version") != SCHEDULE_QUERY_VERSION:
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                required = ("query_id", "scope", "requested_by", "query_text", "kind", "language")
                if any(key not in payload for key in required):
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                raw_scope = payload.get("scope")
                if not isinstance(raw_scope, dict):
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                requested_project_id = raw_scope.get("project_id")
                if not isinstance(requested_project_id, str) or not requested_project_id.strip():
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, requested_project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                if raw_scope.get("tenant_id") != context.tenant_id or raw_scope.get("project_id") != context.project_id or raw_scope.get("project_revision") != context.revision:
                    return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")
                if payload.get("requested_by") != session.user_id:
                    return self._error(403, "REQUESTED_BY_MISMATCH", "error.authorization.denied")
                if not isinstance(payload.get("query_id"), str) or not payload["query_id"].strip():
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload.get("query_text"), str) or not payload["query_text"].strip():
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload.get("language"), str) or not payload["language"].strip():
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                try:
                    kind = ScheduleQueryKind(payload["kind"])
                    constraints = payload.get("constraints", {})
                    if not isinstance(constraints, dict):
                        return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                    request = ScheduleQueryRequest(
                        query_id=payload["query_id"],
                        scope=ControlScope(context.tenant_id, context.project_id, context.revision),
                        requested_by=session.user_id,
                        query_text=payload["query_text"],
                        kind=kind,
                        language=payload["language"],
                        constraints=constraints,
                    )
                except (TypeError, ValueError):
                    return self._error(400, "SCHEDULE_QUERY_REQUEST_INVALID", "error.request.invalid")
                result = self._schedule_query_api.execute(request, auth_context=auth)
                if not isinstance(result, dict):
                    return self._error(502, "INVALID_SCHEDULE_QUERY_RESPONSE", "error.schedule_query.invalid_payload")
                backend_error = result.get("error")
                if isinstance(backend_error, dict):
                    category = backend_error.get("category")
                    status = {"authorization": 403, "not_found": 404, "conflict": 409, "validation": 400}.get(category, 500)
                    return self._json(status, result)
                if result.get("contract_version") != "schedule-query-result.v1":
                    return self._error(502, "INVALID_SCHEDULE_QUERY_RESPONSE", "error.schedule_query.invalid_payload")
                return self._json(200, result)
            scheduling_job_response = self._handle_scheduling_job_route(
                method, path, session_id=session_id, now=now, body=body
            )
            if scheduling_job_response is not None:
                return scheduling_job_response
            if method == "POST" and path == "/api/v1/sync/mutations":
                if self._sync_endpoint_factory is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return self._error(400, "SYNC_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict):
                    return self._error(400, "SYNC_REQUEST_INVALID", "error.request.invalid")
                required = ("project_id", "mutation_id", "tenant_id", "expected_revision", "operation", "idempotency_key")
                if any(key not in payload for key in required):
                    return self._error(400, "SYNC_REQUEST_INVALID", "error.request.invalid")
                if not all(isinstance(payload.get(key), str) and payload.get(key) for key in ("project_id", "mutation_id", "tenant_id", "operation", "idempotency_key")):
                    return self._error(400, "SYNC_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload.get("expected_revision"), int) or isinstance(payload.get("expected_revision"), bool):
                    return self._error(400, "SYNC_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload.get("payload", {}), dict):
                    return self._error(400, "SYNC_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.authorize_project(
                        session_id, payload["project_id"], Permission.PROJECT_WRITE, now=now
                    ).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                idempotency_key = request_headers.get("Idempotency-Key")
                if not isinstance(idempotency_key, str) or not idempotency_key.strip():
                    return self._error(400, "SYNC_REQUEST_INVALID", "error.request.invalid")
                try:
                    result = self._sync_endpoint_factory(context.tenant_id, context.project_id).post(
                        payload,
                        {
                            "Idempotency-Key": idempotency_key,
                            "X-Tenant-Id": context.tenant_id,
                            "X-Project-Id": context.project_id,
                            "X-Project-Revision": str(context.revision),
                        },
                    )
                except (KeyError, TypeError, ValueError):
                    return self._error(400, "SYNC_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/v1/sync/revision/"):
                if self._sync_endpoint_factory is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/v1/sync/revision/"):].rstrip("/")
                if not project_id or "/" in project_id:
                    return self._error(400, "SYNC_REVISION_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                endpoint = VersionedSyncRevisionEndpoint(
                    context.tenant_id,
                    context.project_id,
                    lambda _tenant, _project: context.revision,
                )
                return self._json(200, endpoint.get({
                    "X-Tenant-Id": context.tenant_id,
                    "X-Project-Id": context.project_id,
                }))
            if path.startswith("/api/projects/") and "/p6/calendars" in path and self._p6_calendar_api is not None:
                calendar_base = "/p6/calendars"
                prefix, suffix = path.split(calendar_base, 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id:
                    return self._error(400, "P6_CALENDAR_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    if method == "POST" and not parts:
                        request = P6CalendarCreateRequest(
                            contract_version=payload.get("contract_version", P6_CALENDAR_API_VERSION),
                            calendar_id=str(payload.get("calendar_id", "")),
                            calendar_version=str(payload.get("calendar_version", "")),
                            calendar_type=str(payload.get("calendar_type", "")),
                            kind=str(payload.get("kind", "")),
                            name=str(payload.get("name", "")),
                            expected_revision=payload.get("expected_revision"),
                            base_calendar_id=payload.get("base_calendar_id"),
                            base_calendar_version=payload.get("base_calendar_version"),
                            system=payload.get("system"),
                        )
                        definition = payload.get("definition")
                        if definition is not None and not isinstance(definition, dict):
                            raise ValueError("definition must be an object")
                        return self._json(200, self._p6_calendar_api.create(
                            scope, request, auth_context=auth, definition=definition
                        ))
                    if len(parts) == 2 and method in {"PATCH", "DELETE"}:
                        calendar_id, calendar_version = parts
                        if method == "DELETE":
                            expected_revision = payload.get("expected_revision")
                            if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
                                raise ValueError("expected_revision required")
                            result = self._p6_calendar_api.delete(scope, calendar_id, calendar_version, expected_revision=expected_revision, auth_context=auth)
                            return self._json(200, {"contract_version": P6_CALENDAR_API_VERSION, "deleted": result})
                        request = P6CalendarCreateRequest(
                            contract_version=payload.get("contract_version", P6_CALENDAR_API_VERSION),
                            calendar_id=calendar_id,
                            calendar_version=calendar_version,
                            calendar_type=str(payload.get("calendar_type", "")),
                            kind=str(payload.get("kind", "")),
                            name=str(payload.get("name", "")),
                            expected_revision=payload.get("expected_revision"),
                            base_calendar_id=payload.get("base_calendar_id"),
                            base_calendar_version=payload.get("base_calendar_version"),
                        )
                        return self._json(200, self._p6_calendar_api.update(scope, request, auth_context=auth))
                    if len(parts) == 3 and parts[2] in {"copy", "replace"} and method == "POST":
                        calendar_id, calendar_version, operation = parts
                        if operation == "copy":
                            return self._json(200, self._p6_calendar_api.copy(
                                scope, calendar_id, calendar_version,
                                str(payload.get("target_calendar_id", "")), str(payload.get("target_calendar_version", "")),
                                auth_context=auth,
                            ))
                        return self._json(200, self._p6_calendar_api.replace(
                            scope, str(payload.get("target_calendar_id", "")), str(payload.get("target_calendar_version", "")),
                            calendar_id, calendar_version, auth_context=auth,
                        ))
                    if len(parts) == 3 and parts[2] == "definition" and method in {"GET", "PUT"}:
                        calendar_id, calendar_version, _resource = parts
                        if method == "GET":
                            result = self._p6_calendar_api.get_definition(
                                scope, calendar_id, calendar_version, auth_context=auth
                            )
                            if result is None:
                                return self._error(404, "P6_CALENDAR_NOT_FOUND", "error.p6.calendar.not_found")
                            return self._json(200, result)
                        # A definition is immutable once stored, so this seals a
                        # master with its first definition under the master's
                        # record revision. Later changes create a new version.
                        definition = payload.get("definition")
                        if not isinstance(definition, dict):
                            raise ValueError("definition must be an object")
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
                            raise ValueError("expected_revision required")
                        return self._json(200, self._p6_calendar_api.save_definition(
                            scope,
                            calendar_id,
                            calendar_version,
                            definition,
                            expected_revision=expected_revision,
                            auth_context=auth,
                        ))
                    if len(parts) == 3 and parts[2] in {"exceptions", "work-hours"}:
                        calendar_id, calendar_version, resource = parts
                        if method == "GET":
                            if resource == "exceptions":
                                return self._json(200, {"contract_version": P6_CALENDAR_API_VERSION, "exceptions": list(self._p6_calendar_api.list_exceptions(scope, calendar_id, calendar_version, auth_context=auth))})
                            # A GET cannot carry a JSON body, so listing without a
                            # kind returns every stored work-hour contract; the
                            # client groups the flat rows by their kind field.
                            kind = str(payload.get("kind", "")) if payload else ""
                            kinds = (kind,) if kind else (
                                "standard_work_week", "standard_detailed_work_hours",
                                "detailed_work_hours", "total_work_hours",
                            )
                            rules = [
                                rule
                                for current in kinds
                                for rule in self._p6_calendar_api.list_work_hours(scope, calendar_id, calendar_version, current, auth_context=auth)
                            ]
                            return self._json(200, {"contract_version": P6_CALENDAR_API_VERSION, "work_hours": rules})
                        if method == "POST" and resource == "exceptions":
                            raw_intervals = payload.get("intervals", [])
                            if not isinstance(raw_intervals, list): raise ValueError("invalid intervals")
                            intervals = tuple((time.fromisoformat(str(item[0])), time.fromisoformat(str(item[1]))) for item in raw_intervals if isinstance(item, (list, tuple)) and len(item) == 2)
                            if len(intervals) != len(raw_intervals): raise ValueError("invalid intervals")
                            calendar_system = CalendarSystem(str(payload.get("system", CalendarSystem.GREGORIAN.value)))
                            raw_date = str(payload.get("date", ""))
                            if calendar_system is CalendarSystem.JALALI:
                                date_parts = raw_date.split("-")
                                if len(date_parts) != 3 or any(not part.isdigit() for part in date_parts):
                                    raise ValueError("invalid Jalali date")
                                exception_date = JalaliDate(*(int(part) for part in date_parts))
                            else:
                                exception_date = date.fromisoformat(raw_date)
                            exception = CalendarException(
                                scope, calendar_id, calendar_version, exception_date,
                                str(payload.get("mode", "")), payload.get("total_work_hours"), intervals,
                                calendar_system,
                            )
                            return self._json(200, self._p6_calendar_api.save_exception(exception, auth_context=auth))
                        if method == "POST" and resource == "work-hours":
                            raw_intervals = payload.get("intervals", [])
                            if not isinstance(raw_intervals, list): raise ValueError("invalid intervals")
                            intervals = tuple((str(item[0]), str(item[1])) for item in raw_intervals if isinstance(item, (list, tuple)) and len(item) == 2)
                            if len(intervals) != len(raw_intervals): raise ValueError("invalid intervals")
                            rule = CalendarWorkHourRule(
                                scope, calendar_id, calendar_version, str(payload.get("kind", "")),
                                payload.get("weekday"), payload.get("is_working_day"),
                                None if payload.get("total_work_hours") is None else Decimal(str(payload.get("total_work_hours"))), intervals,
                            )
                            if payload.get("replace") is True:
                                expected_revision = payload.get("expected_revision")
                                if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
                                    raise ValueError("expected_revision required")
                                return self._json(200, self._p6_calendar_api.replace_work_hours(
                                    rule, expected_revision=expected_revision, auth_context=auth
                                ))
                            return self._json(200, self._p6_calendar_api.save_work_hours(rule, auth_context=auth))
                    if len(parts) == 4 and parts[2] == "exceptions" and method in {"DELETE", "PUT"}:
                        calendar_id, calendar_version, _, raw_date = parts
                        exception_date = date.fromisoformat(unquote(raw_date))
                        if method == "DELETE":
                            deleted = self._p6_calendar_api.delete_exception(
                                scope, calendar_id, calendar_version, exception_date, auth_context=auth
                            )
                            return self._json(200, {"contract_version": P6_CALENDAR_API_VERSION, "deleted": deleted})
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int):
                            raise ValueError("expected_revision required")
                        raw_intervals = payload.get("intervals", [])
                        if not isinstance(raw_intervals, list):
                            raise ValueError("invalid intervals")
                        intervals = tuple(
                            (time.fromisoformat(str(item[0])), time.fromisoformat(str(item[1])))
                            for item in raw_intervals
                            if isinstance(item, (list, tuple)) and len(item) == 2
                        )
                        if len(intervals) != len(raw_intervals):
                            raise ValueError("invalid intervals")
                        return self._json(200, self._p6_calendar_api.revise_exception(
                            scope, calendar_id, calendar_version, exception_date,
                            mode=str(payload.get("mode", "")),
                            total_work_hours=payload.get("total_work_hours"),
                            intervals=intervals,
                            expected_revision=expected_revision,
                            auth_context=auth,
                        ))
                except CalendarPersistenceError as exc:
                    code = _stable_error_code(exc, "P6_CALENDAR_REQUEST_INVALID")
                    if code in {
                        "REVISION_CONFLICT",
                        "SNAPSHOT_IMMUTABLE_CONFLICT",
                        "CALENDAR_DEFINITION_IMMUTABLE",
                        "CALENDAR_ALREADY_EXISTS",
                    }:
                        return self._error(409, code, "error.p6.calendar.conflict")
                    if code in {"CALENDAR_NOT_FOUND", "CALENDAR_VERSION_NOT_FOUND"}:
                        return self._error(404, code, "error.p6.calendar.not_found")
                    # Every other persistence failure keeps the existing
                    # opaque code so internal messages never reach the client.
                    return self._error(400, "P6_CALENDAR_REQUEST_INVALID", "error.request.invalid")
                except (TypeError, ValueError, ArithmeticError) as exc:
                    code = _stable_error_code(exc, "P6_CALENDAR_REQUEST_INVALID")
                    if code.startswith("CALENDAR_DEFINITION_") or code in {
                        "INVALID_CALENDAR_DEFINITION",
                        "INVALID_CALENDAR_SYSTEM",
                    }:
                        # Definition validation is explicit and safe to name:
                        # the caller must be able to correct the payload.
                        return self._error(400, code, "error.request.invalid")
                    return self._error(400, "P6_CALENDAR_REQUEST_INVALID", "error.request.invalid")
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/calendars"):
                if self._p6_calendar_read_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/calendars")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_CALENDAR_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_calendar_read_api.list_calendars(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    auth_context=auth,
                )
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and "/p6/calendars/" in path and path.endswith("/snapshot"):
                if self._p6_calendar_read_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, suffix = path.split("/p6/calendars/", 1)
                project_id = prefix[len("/api/projects/"):]
                parts = suffix[:-len("/snapshot")].rstrip("/").split("/")
                if not project_id or len(parts) != 2 or not all(parts):
                    return self._error(400, "P6_CALENDAR_REQUEST_INVALID", "error.request.invalid")
                calendar_id, calendar_version = parts
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_calendar_read_api.get_snapshot(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    calendar_id,
                    calendar_version,
                    auth_context=auth,
                )
                if result is None:
                    return self._error(404, "P6_CALENDAR_NOT_FOUND", "error.p6.calendar.not_found")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and "/p6/calendars/" in path and path.endswith("/uses"):
                if self._p6_calendar_usage_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, suffix = path.split("/p6/calendars/", 1)
                project_id = prefix[len("/api/projects/"):]
                parts = suffix[:-len("/uses")].rstrip("/").split("/")
                if not project_id or len(parts) != 2 or not all(parts):
                    return self._error(400, "P6_CALENDAR_REQUEST_INVALID", "error.request.invalid")
                calendar_id, calendar_version = parts
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    result = self._p6_calendar_usage_api.list_usages(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        calendar_id,
                        calendar_version,
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except CalendarPersistenceError as exc:
                    return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")
                if result is None:
                    return self._error(404, "P6_CALENDAR_NOT_FOUND", "error.p6.calendar.not_found")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and "/p6/calendars/" in path and path.endswith("/day-facts"):
                if self._p6_calendar_day_facts_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, suffix = path.split("/p6/calendars/", 1)
                project_id = prefix[len("/api/projects/"):]
                parts = suffix[:-len("/day-facts")].rstrip("/").split("/")
                if not project_id or len(parts) != 2 or not all(parts):
                    return self._error(400, "P6_CALENDAR_REQUEST_INVALID", "error.request.invalid")
                calendar_id, calendar_version = parts
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    result = self._p6_calendar_day_facts_api.get_day_facts(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        calendar_id,
                        calendar_version,
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except CalendarPersistenceError as exc:
                    code = _stable_error_code(exc, "P6_CALENDAR_REQUEST_INVALID")
                    if code in {"CALENDAR_NOT_FOUND", "CALENDAR_SNAPSHOT_NOT_FOUND", "BASE_CALENDAR_NOT_FOUND"}:
                        return self._error(404, "P6_CALENDAR_NOT_FOUND", "error.p6.calendar.not_found")
                    if code == "CALENDAR_INHERITANCE_CYCLE":
                        return self._error(409, code, "error.p6.calendar.conflict")
                    return self._error(400, "P6_CALENDAR_REQUEST_INVALID", "error.request.invalid")
                except CalendarDayFactsError:
                    # An exception mode or work-hour rule the Shared Core cannot
                    # consume must not be guessed away in a projection.
                    return self._error(400, "P6_CALENDAR_DAY_FACTS_UNRESOLVED", "error.request.invalid")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/mappings"):
                if self._p6_mapping_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/mappings")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_MAPPING_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_mapping_api.list(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    auth_context=auth,
                )
                return self._json(200, {
                    "contract_version": P6_MAPPING_API_VERSION,
                    "mappings": list(result),
                })
            if method == "GET" and path.startswith("/api/projects/") and "/p6/mappings/" in path:
                if self._p6_mapping_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, mapping_id = path.split("/p6/mappings/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not mapping_id or "/" in mapping_id:
                    return self._error(400, "P6_MAPPING_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_mapping_api.get(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    mapping_id,
                    auth_context=auth,
                )
                if result is None:
                    return self._error(404, "P6_MAPPING_NOT_FOUND", "error.p6.mapping.not_found")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/mappings"):
                if self._p6_mapping_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/mappings")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_MAPPING_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(payload, dict):
                        raise ValueError
                    record = PersistedP6Mapping(
                        scope=BackendScope(context.tenant_id, context.project_id, context.revision),
                        definition=P6MappingDefinition(
                            mapping_id=payload.get("mapping_id", ""),
                            registry_version=payload.get("registry_version", "p6-field-registry.v1"),
                            format=P6MappingFormat(payload.get("format", "")),
                            subject_area=payload.get("subject_area", ""),
                            source_field=payload.get("source_field", ""),
                            canonical_field=payload.get("canonical_field", ""),
                            status=P6MappingStatus(payload.get("status", "SUPPORTED")),
                            source_type=payload.get("source_type"),
                            canonical_type=payload.get("canonical_type"),
                            unit=payload.get("unit"),
                            notes=payload.get("notes"),
                        ),
                    )
                    result = self._p6_mapping_api.create(record, auth_context=auth)
                except (TypeError, ValueError):
                    return self._error(400, "P6_MAPPING_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and "/p6/interchange/" in path and path.endswith("/import"):
                if self._p6_interchange_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, format_path = path.split("/p6/interchange/", 1)
                if not prefix.startswith("/api/projects/") or not format_path.endswith("/import"):
                    return self._error(400, "P6_INTERCHANGE_REQUEST_INVALID", "error.request.invalid")
                project_id = prefix[len("/api/projects/"):]
                format_value = format_path[:-len("/import")].strip("/")
                try:
                    format = P6MappingFormat(format_value)
                    context = self._api.open_project(session_id, project_id, now=now).context
                    auth = context.authorization_context(self._api.get_session(session_id, now=now).roles)
                    result = self._p6_interchange_api.import_document(
                        scope=BackendScope(context.tenant_id, context.project_id, context.revision),
                        format=format,
                        payload=body,
                        auth_context=auth,
                    )
                    return self._json(200, result)
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")

            if method == "POST" and path.startswith("/api/projects/") and "/p6/interchange/" in path and path.endswith("/export"):
                if self._p6_interchange_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, format_path = path.split("/p6/interchange/", 1)
                project_id = prefix[len("/api/projects/"):]
                format_value = format_path[:-len("/export")].strip("/")
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(payload, dict) or not isinstance(payload.get("values"), list):
                        return self._error(400, "P6_INTERCHANGE_REQUEST_INVALID", "error.request.invalid")
                    format = P6MappingFormat(format_value)
                    context = self._api.open_project(session_id, project_id, now=now).context
                    auth = context.authorization_context(self._api.get_session(session_id, now=now).roles)
                    result = self._p6_interchange_api.export_document(
                        scope=BackendScope(context.tenant_id, context.project_id, context.revision),
                        format=format,
                        values=tuple(item for item in payload["values"] if isinstance(item, dict)),
                        extensions=payload.get("extensions"),
                        auth_context=auth,
                    )
                    return self._json(200, result)
                except json.JSONDecodeError:
                    return self._error(400, "P6_INTERCHANGE_REQUEST_INVALID", "error.request.invalid")
                except AuthorizationError as exc:
                    return self._error(
                        403,
                        _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                        "error.authorization.denied",
                    )
                except ValueError as exc:
                    return self._error(
                        400,
                        _stable_error_code(exc, "REQUEST_INVALID"),
                        "error.request.invalid",
                    )

            if method == "GET" and path.startswith("/api/projects/") and "/dependencies/" in path:
                if self._dependency_graph_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, resource_id = path.split("/dependencies/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not resource_id or "/" in resource_id:
                    return self._error(400, "DEPENDENCY_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._dependency_graph_api.get(
                    tenant_id=context.tenant_id,
                    project_id=context.project_id,
                    resource_id=resource_id,
                    auth_context=auth,
                )
                if result is None:
                    return self._error(404, "DEPENDENCY_NOT_FOUND", "error.dependency.not_found")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/financial-periods"):
                if self._p6_financial_period_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/financial-periods")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_financial_period_api.list(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    auth_context=auth,
                )
                return self._json(200, {
                    "contract_version": P6_FINANCIAL_PERIOD_API_VERSION,
                    "financial_periods": list(result),
                })
            if method == "GET" and path.startswith("/api/projects/") and "/p6/financial-periods/" in path:
                if self._p6_financial_period_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, period_id = path.split("/p6/financial-periods/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not period_id or "/" in period_id:
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_financial_period_api.get(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    period_id,
                    auth_context=auth,
                )
                if result is None:
                    return self._error(404, "P6_FINANCIAL_PERIOD_NOT_FOUND", "error.p6.financial_period.not_found")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/financial-periods"):
                if self._p6_financial_period_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/financial-periods")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict):
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                period = P6FinancialPeriod(
                    scope=BackendScope(context.tenant_id, context.project_id, context.revision),
                    period_id=payload.get("period_id", ""),
                    name=payload.get("name", ""),
                    start_date=payload.get("start_date", ""),
                    end_date=payload.get("end_date", ""),
                    status=payload.get("status", "OPEN"),
                )
                try:
                    result = self._p6_financial_period_api.create(period, auth_context=auth)
                except P6FinancialPeriodPersistenceError as exc:
                    # G57530-01 p. 56: "The start and end dates of a financial
                    # period cannot overlap existing financial period dates."
                    if str(exc) == "OVERLAPPING_FINANCIAL_PERIOD":
                        return self._error(
                            409, str(exc), "error.p6.financial_period.overlaps"
                        )
                    return self._error(
                        400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid"
                    )
                except (TypeError, ValueError):
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if (
                method == "POST"
                and path.startswith("/api/projects/")
                and path.endswith("/p6/financial-periods/batch")
                and self._p6_financial_period_api is not None
            ):
                # Admin, Financial Periods -> Batch Create (Help printed p.23).
                suffix = "/p6/financial-periods/batch"
                project_id = path[len("/api/projects/") : -len(suffix)].rstrip("/")
                if not project_id:
                    return self._error(
                        400, "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID", "error.request.invalid"
                    )
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return self._error(
                        400, "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID", "error.request.invalid"
                    )
                if not isinstance(payload, dict):
                    return self._error(
                        400, "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID", "error.request.invalid"
                    )
                request = P6FinancialPeriodBatchRequest(
                    start_date=payload.get("start_date", ""),
                    end_date=payload.get("end_date", ""),
                    unit=payload.get("unit", ""),
                    interval=payload.get("interval", 1),
                    ends_on=payload.get("period_ends_on"),
                )
                try:
                    result = self._p6_financial_period_api.batch_create(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        request,
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except P6FinancialPeriodPersistenceError as exc:
                    code = str(exc)
                    if code == "REVISION_CONFLICT":
                        return self._error(409, code, "error.p6.financial_period.revision_conflict")
                    if code == "OVERLAPPING_FINANCIAL_PERIOD":
                        # p.23 repeats the p.22 range rule, and a clash refuses the
                        # whole batch, so the window needs the conflict itself.
                        return self._error(
                            409, code, "error.p6.financial_period.overlapping"
                        )
                    # The Batch Create section names one field per refusal (p.23), so
                    # the collapsed request-invalid answer still carries which field
                    # the dialog has to mark.
                    return self._error(
                        400,
                        "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID",
                        "error.request.invalid",
                        {"reason": code},
                    )
                except (TypeError, ValueError):
                    return self._error(
                        400, "P6_FINANCIAL_PERIOD_BATCH_REQUEST_INVALID", "error.request.invalid"
                    )
                return self._json(200, result)
            if (
                method == "DELETE"
                and path.startswith("/api/projects/")
                and "/p6/financial-periods/" in path
                and self._p6_financial_period_api is not None
            ):
                # Admin, Financial Periods -> Delete (Help printed p.24).
                if self._p6_activity_period_actual_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, period_id = path.split("/p6/financial-periods/", 1)
                project_id = prefix[len("/api/projects/") :].rstrip("/")
                period_id = unquote(period_id).strip()
                if not project_id or not period_id:
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)

                def period_holds_actuals(requested: BackendScope, wanted: str) -> bool:
                    # p.24 refuses the delete while the period carries past period
                    # actuals, so an unreadable actuals store must not let the row go.
                    rows = self._p6_activity_period_actual_api.list(
                        requested, period_id=wanted, auth_context=auth
                    )
                    return bool(rows)

                try:
                    result = self._p6_financial_period_api.delete(
                        scope,
                        period_id,
                        auth_context=auth,
                        contains_actuals=period_holds_actuals,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except P6FinancialPeriodPersistenceError as exc:
                    code = str(exc)
                    if code == "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS":
                        # G57530-01 p. 57 refuses one named period, so the answer
                        # carries which row the dialog has to leave selected.
                        return self._error(
                            409,
                            code,
                            "error.p6.financial_period.has_period_actuals",
                            {"period_id": period_id},
                        )
                    if code == "REVISION_CONFLICT":
                        return self._error(409, code, "error.p6.financial_period.revision_conflict")
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                except (TypeError, ValueError):
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                if not result["deleted"]:
                    return self._error(404, "P6_FINANCIAL_PERIOD_NOT_FOUND", "error.p6.financial_period.not_found")
                return self._json(200, result)
            if (
                method == "DELETE"
                and path.startswith("/api/projects/")
                and path.endswith("/p6/financial-periods")
                and self._p6_financial_period_api is not None
            ):
                # Admin, Financial Periods → several periods selected, then Delete
                # (Help printed p.24): "none of the financial periods will be deleted
                # if any period contains past period actual data", so the answer is
                # the whole selection or nothing, never a surviving half.
                if self._p6_activity_period_actual_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/") : -len("/p6/financial-periods")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                wanted = payload.get("period_ids") if isinstance(payload, dict) else None
                if not isinstance(wanted, list) or not wanted or not all(
                    isinstance(item, str) and item.strip() for item in wanted
                ):
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)

                def selected_holds_actuals(requested: BackendScope, period_id: str) -> bool:
                    # Same guard the single delete runs: an unreadable actuals store
                    # must not let a period go.
                    rows = self._p6_activity_period_actual_api.list(
                        requested, period_id=period_id, auth_context=auth
                    )
                    return bool(rows)

                try:
                    result = self._p6_financial_period_api.delete_batch(
                        scope,
                        [str(item).strip() for item in wanted],
                        auth_context=auth,
                        contains_actuals=selected_holds_actuals,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except P6FinancialPeriodPersistenceError as exc:
                    code = str(exc)
                    if code == "FINANCIAL_PERIOD_HAS_PERIOD_ACTUALS":
                        return self._error(409, code, "error.p6.financial_period.has_period_actuals")
                    if code == "REVISION_CONFLICT":
                        return self._error(409, code, "error.p6.financial_period.revision_conflict")
                    if code == "P6_FINANCIAL_PERIOD_NOT_FOUND":
                        return self._error(404, code, "error.p6.financial_period.not_found")
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                except (TypeError, ValueError):
                    return self._error(400, "P6_FINANCIAL_PERIOD_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if (
                path.startswith("/api/projects/")
                and "/p6/financial-period-calendar" in path
                and self._p6_financial_period_calendar_api is not None
            ):
                # Admin, Financial Period Calendars (Help printed p.21: Add, a
                # Financial Period Calendar Name field, the Default option) plus the
                # Ch.14 Assign Financial Period Calendars dialog box. The register
                # belongs to the organization, so it is reached through the project
                # the Administration window is open on but keyed by tenant; the
                # singular path is the one calendar a given project uses.
                register_path = "/p6/financial-period-calendars"
                in_force_path = "/p6/financial-period-calendar"
                route_path = urlsplit(path).path
                rest = route_path[len("/api/projects/") :]
                project_id = unquote(
                    rest.split("/p6/financial-period-calendar", 1)[0]
                ).rstrip("/")
                suffix_path = rest[len(project_id) :]
                if not project_id or not suffix_path.startswith(in_force_path):
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                is_register = suffix_path.startswith(register_path)
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                tail = suffix_path[len(register_path if is_register else in_force_path) :]
                parts = [unquote(part) for part in tail.strip("/").split("/") if part]
                try:
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                except json.JSONDecodeError:
                    return self._error(
                        400,
                        "P6_FINANCIAL_PERIOD_CALENDAR_REQUEST_INVALID",
                        "error.request.invalid",
                    )
                calendar_api = self._p6_financial_period_calendar_api
                tenant_id = context.tenant_id

                def calendar_holds_periods(requested_tenant: str, requested_calendar: str) -> bool:
                    # A calendar is the thing the project's periods are cut along
                    # (p.24 sends the user to "the financial period calendar containing
                    # the period you want to delete"). While the window's project still
                    # lists periods, the calendar behind them is not disposable.
                    return bool(
                        self._p6_financial_period_api is not None
                        and self._p6_financial_period_api.list(
                            BackendScope(tenant_id, context.project_id, context.revision),
                            auth_context=auth,
                        )
                    )

                def calendar_error(exc: Exception) -> tuple[int, dict[str, object], bytes]:
                    code = str(exc)
                    if code == "P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND":
                        return self._error(
                            404, code, "error.p6.financial_period_calendar.not_found"
                        )
                    if code in {
                        "FINANCIAL_PERIOD_CALENDAR_IN_USE",
                        "FINANCIAL_PERIOD_CALENDAR_HAS_PERIODS",
                    }:
                        return self._error(
                            409, code, "error.p6.financial_period_calendar.in_use"
                        )
                    return self._error(
                        400,
                        "P6_FINANCIAL_PERIOD_CALENDAR_REQUEST_INVALID",
                        "error.request.invalid",
                    )

                try:
                    if is_register and method == "GET" and not parts:
                        return self._json(
                            200, calendar_api.list(tenant_id, auth_context=auth)
                        )
                    if is_register and method == "GET" and len(parts) == 1:
                        result = calendar_api.get(
                            tenant_id, parts[0], auth_context=auth
                        )
                        if result is None:
                            return self._error(
                                404,
                                "P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND",
                                "error.p6.financial_period_calendar.not_found",
                            )
                        return self._json(200, result)
                    if is_register and method in {"POST", "PUT"} and len(parts) <= 1:
                        calendar_id = str(
                            (parts[0] if parts else payload.get("calendar_id", ""))
                        ).strip()
                        if "is_default" in payload:
                            is_default = payload["is_default"]
                            if not isinstance(is_default, bool):
                                raise ValueError("INVALID_DEFAULT_FLAG")
                        else:
                            # p.22 step 2 is a Modify of the selected row: a body that
                            # names only a new title leaves its Default box alone.
                            stored = calendar_api.get(tenant_id, calendar_id, auth_context=auth)
                            is_default = bool(
                                stored and stored["financial_period_calendar"]["is_default"]
                            )
                        return self._json(
                            200,
                            calendar_api.save(
                                P6FinancialPeriodCalendar(
                                    tenant_id, calendar_id, str(payload.get("name", "")), is_default
                                ),
                                auth_context=auth,
                            ),
                        )
                    if is_register and method == "DELETE" and len(parts) == 1:
                        result = calendar_api.delete(
                            tenant_id,
                            parts[0],
                            auth_context=auth,
                            has_periods=calendar_holds_periods,
                        )
                        if not result["deleted"]:
                            return self._error(
                                404,
                                "P6_FINANCIAL_PERIOD_CALENDAR_NOT_FOUND",
                                "error.p6.financial_period_calendar.not_found",
                            )
                        return self._json(200, result)
                    if not is_register and method == "GET" and not parts:
                        return self._json(
                            200,
                            calendar_api.effective(
                                tenant_id, context.project_id, auth_context=auth
                            ),
                        )
                    if not is_register and method in {"PUT", "POST"} and not parts:
                        return self._json(
                            200,
                            calendar_api.assign(
                                tenant_id,
                                context.project_id,
                                str(payload.get("calendar_id", "")).strip(),
                                auth_context=auth,
                            ),
                        )
                    if not is_register and method == "DELETE" and not parts:
                        return self._json(
                            200,
                            calendar_api.unassign(
                                tenant_id, context.project_id, auth_context=auth
                            ),
                        )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except P6FinancialPeriodCalendarError as exc:
                    return calendar_error(exc)
                except (TypeError, ValueError):
                    return self._error(
                        400,
                        "P6_FINANCIAL_PERIOD_CALENDAR_REQUEST_INVALID",
                        "error.request.invalid",
                    )
                return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
            if path.startswith("/api/projects/") and "/p6/roles" in path and self._p6_role_api is not None:
                prefix = "/p6/roles"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_ROLE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                try:
                    parts = [unquote(part) for part in suffix.strip("/").split("/") if part]
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    if method == "GET" and not parts:
                        result = self._p6_role_api.list(context.tenant_id, context.project_id, context.revision, auth_context=auth)
                        return self._json(200, {"contract_version": P6_ROLE_API_VERSION, "roles": list(result)})
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_role_api.get(context.tenant_id, context.project_id, context.revision, parts[0], auth_context=auth)
                        if result is None:
                            return self._error(404, "P6_ROLE_NOT_FOUND", "error.p6.role.not_found")
                        return self._json(200, result)
                    if method == "POST" and not parts:
                        from ..p6_role_repository import P6Role
                        parent = payload.get("parent_role_id")
                        if parent is not None and not isinstance(parent, str):
                            raise ValueError("INVALID_ROLE_PARENT")
                        calculate = payload.get("calculate_costs_from_units", True)
                        if not isinstance(calculate, bool):
                            raise ValueError("INVALID_ROLE_COST_FLAG")
                        role = P6Role(
                            scope.tenant_id, scope.project_id, scope.project_revision,
                            payload.get("role_id", ""), payload.get("name", ""),
                            payload.get("description"), 0, parent, calculate,
                        )
                        return self._json(200, self._p6_role_api.create(role, auth_context=auth))
                    if method == "PATCH" and len(parts) == 1 and parts[0]:
                        from ..p6_role_repository import P6Role
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("expected_revision required")
                        parent = payload.get("parent_role_id")
                        if parent is not None and not isinstance(parent, str):
                            raise ValueError("INVALID_ROLE_PARENT")
                        calculate = payload.get("calculate_costs_from_units", True)
                        if not isinstance(calculate, bool):
                            raise ValueError("INVALID_ROLE_COST_FLAG")
                        role = P6Role(
                            scope.tenant_id, scope.project_id, scope.project_revision,
                            parts[0], payload.get("name", ""), payload.get("description"),
                            expected_revision, parent, calculate,
                        )
                        return self._json(200, self._p6_role_api.update(role, expected_revision=expected_revision, auth_context=auth))
                    if method == "DELETE" and len(parts) == 1 and parts[0]:
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("expected_revision required")
                        return self._json(200, self._p6_role_api.delete(
                            context.tenant_id, context.project_id, context.revision,
                            parts[0], expected_revision=expected_revision, auth_context=auth,
                        ))
                    if len(parts) >= 2 and parts[1] in {"rates", "limits", "resources"}:
                        if self._p6_role_details_api is None:
                            return self._error(503, "P6_ROLE_DETAILS_UNAVAILABLE", "error.request.invalid")
                        details = self._p6_role_details_api
                        role_id = parts[0]
                        kind = parts[1]
                        if kind == "rates":
                            if method == "GET" and len(parts) == 2:
                                return self._json(200, details.list_rates(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id, auth_context=auth,
                                ))
                            if method == "POST" and len(parts) == 2:
                                return self._json(200, details.save_rate(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id,
                                    effective_from=payload.get("effective_from"),
                                    rate_type=payload.get("rate_type"),
                                    rate=payload.get("rate"),
                                    unit=payload.get("unit"),
                                    currency=payload.get("currency"),
                                    expected_revision=None,
                                    auth_context=auth,
                                ))
                            if method == "PATCH" and len(parts) == 3:
                                return self._json(200, details.save_rate(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id,
                                    effective_from=parts[2],
                                    rate_type=payload.get("rate_type"),
                                    rate=payload.get("rate"),
                                    unit=payload.get("unit"),
                                    currency=payload.get("currency"),
                                    expected_revision=payload.get("expected_revision"),
                                    auth_context=auth,
                                ))
                        if kind == "limits":
                            if method == "GET" and len(parts) == 2:
                                return self._json(200, details.list_limits(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id, auth_context=auth,
                                ))
                            if method == "POST" and len(parts) == 2:
                                return self._json(200, details.save_limit(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id,
                                    effective_from=payload.get("effective_from"),
                                    max_units=payload.get("max_units"),
                                    unit_basis=payload.get("unit_basis"),
                                    expected_revision=None,
                                    auth_context=auth,
                                ))
                            if method == "PATCH" and len(parts) == 3:
                                return self._json(200, details.save_limit(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id,
                                    effective_from=parts[2],
                                    max_units=payload.get("max_units"),
                                    unit_basis=payload.get("unit_basis"),
                                    expected_revision=payload.get("expected_revision"),
                                    auth_context=auth,
                                ))
                        if kind == "resources":
                            if method == "GET" and len(parts) == 2:
                                return self._json(200, details.list_role_resources(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id, auth_context=auth,
                                ))
                            if method == "POST" and len(parts) == 2:
                                return self._json(200, details.save_role_resource(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id,
                                    resource_id=payload.get("resource_id"),
                                    proficiency=payload.get("proficiency"),
                                    is_primary=payload.get("is_primary", False),
                                    expected_revision=None,
                                    auth_context=auth,
                                ))
                            if method == "PATCH" and len(parts) == 3:
                                return self._json(200, details.save_role_resource(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id,
                                    resource_id=parts[2],
                                    proficiency=payload.get("proficiency"),
                                    is_primary=payload.get("is_primary", False),
                                    expected_revision=payload.get("expected_revision"),
                                    auth_context=auth,
                                ))
                            if method == "DELETE" and len(parts) == 3:
                                return self._json(200, details.remove_role_resource(
                                    context.tenant_id, context.project_id, context.revision,
                                    role_id, parts[2],
                                    expected_revision=payload.get("expected_revision"),
                                    auth_context=auth,
                                ))
                    raise ValueError("P6_ROLE_ROUTE_INVALID")
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except (TypeError, KeyError):
                    return self._error(500, "INTERNAL_ERROR", "error.internal")
                except (ValueError, ArithmeticError) as exc:
                    code = _stable_error_code(exc, "P6_ROLE_REQUEST_INVALID")
                    if code == "ROLE_IN_USE":
                        dependencies = getattr(exc, "dependencies", None)
                        return self._error(
                            409,
                            code,
                            "error.p6.role.in_use",
                            details={"dependencies": dependencies} if dependencies else None,
                        )
                    if code in {
                        "REVISION_CONFLICT",
                        "ROLE_ALREADY_EXISTS",
                        "ROLE_PARENT_NOT_FOUND",
                        "ROLE_HIERARCHY_CYCLE",
                        "ROLE_RATE_ALREADY_EXISTS",
                        "ROLE_RATE_LIMIT_EXCEEDED",
                        "ROLE_LIMIT_ALREADY_EXISTS",
                        "ROLE_RESOURCE_ALREADY_ASSIGNED",
                    }:
                        return self._error(409, code, "error.p6.role.conflict")
                    if code in {"ROLE_NOT_FOUND", "ROLE_RESOURCE_NOT_FOUND"}:
                        return self._error(404, code, "error.p6.role.not_found")
                    return self._error(
                        400,
                        code if code.startswith(("INVALID_", "ROLE_")) else "P6_ROLE_REQUEST_INVALID",
                        "error.request.invalid",
                    )
            if path.startswith("/api/projects/") and "/p6/resources" in path and self._p6_resource_api is not None:
                prefix = "/p6/resources"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    if method == "GET" and not parts:
                        result = self._p6_resource_api.list(
                            context.tenant_id, context.project_id, context.revision,
                            auth_context=auth,
                        )
                        return self._json(200, {
                            "contract_version": P6_RESOURCE_API_VERSION,
                            "resources": list(result),
                        })
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_resource_api.get(
                            context.tenant_id, context.project_id, context.revision,
                            parts[0], auth_context=auth,
                        )
                        if result is None:
                            return self._error(404, "P6_RESOURCE_NOT_FOUND", "error.p6.resource.not_found")
                        return self._json(200, result)
                    from ..p6_resource_master_repository import P6Resource
                    if method == "POST" and not parts:
                        resource = P6Resource(
                            context.tenant_id, context.project_id, context.revision,
                            payload.get("resource_id", ""), payload.get("name", ""),
                            payload.get("resource_type", "labor"),
                            payload.get("parent_resource_id"),
                            payload.get("calendar_id"),
                            None if payload.get("default_units_per_time") is None else str(payload.get("default_units_per_time")),
                            payload.get("unit_of_measure"), payload.get("email"),
                            payload.get("is_active", True),
                        )
                        return self._json(200, self._p6_resource_api.create(resource, auth_context=auth))
                    if method == "PATCH" and len(parts) == 1 and parts[0]:
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("expected_revision required")
                        resource = P6Resource(
                            context.tenant_id, context.project_id, context.revision,
                            parts[0], payload.get("name", ""),
                            payload.get("resource_type", "labor"),
                            payload.get("parent_resource_id"),
                            payload.get("calendar_id"),
                            None if payload.get("default_units_per_time") is None else str(payload.get("default_units_per_time")),
                            payload.get("unit_of_measure"), payload.get("email"),
                            payload.get("is_active", True),
                        )
                        return self._json(200, self._p6_resource_api.update(
                            resource, expected_revision=expected_revision, auth_context=auth,
                        ))
                    if method == "DELETE" and len(parts) == 1 and parts[0]:
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("expected_revision required")
                        return self._json(200, self._p6_resource_api.delete(
                            context.tenant_id, context.project_id, context.revision,
                            parts[0], expected_revision=expected_revision, auth_context=auth,
                        ))
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    code = str(exc)
                    if code == "REVISION_CONFLICT":
                        return self._error(409, code, "error.p6.resource.conflict")
                    if code == "RESOURCE_NOT_FOUND":
                        return self._error(404, code, "error.p6.resource.not_found")
                    if code == "RESOURCE_IN_USE":
                        dependencies = getattr(exc, "dependencies", None)
                        return self._error(
                            409,
                            code,
                            "error.p6.resource.in_use",
                            details={"dependencies": dependencies} if dependencies else None,
                        )
                    if code in {
                        "RESOURCE_HIERARCHY_CYCLE",
                        "RESOURCE_PARENT_NOT_FOUND",
                        "RESOURCE_ALREADY_EXISTS",
                    }:
                        return self._error(409, code, "error.p6.resource.conflict")
                    if code == "RESOURCE_CALENDAR_NOT_FOUND":
                        return self._error(
                            409, code, "error.p6.resource.calendar_not_found"
                        )
                    return self._error(400, code if code.startswith(("INVALID_", "RESOURCE_")) else "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
            if path.startswith("/api/projects/") and "/p6/cost-accounts" in path and self._p6_cost_account_api is not None:
                prefix = "/p6/cost-accounts"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_COST_ACCOUNT_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                try:
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    if method == "GET" and not parts:
                        result = self._p6_cost_account_api.list(scope, auth_context=auth)
                        return self._json(200, {
                            "contract_version": P6_COST_ACCOUNT_API_VERSION,
                            "cost_accounts": list(result),
                        })
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_cost_account_api.get(scope, parts[0], auth_context=auth)
                        if result is None:
                            return self._error(404, "P6_COST_ACCOUNT_NOT_FOUND", "error.p6.cost_account.not_found")
                        return self._json(200, result)
                    if method == "POST" and not parts:
                        account = P6CostAccount(
                            scope=scope,
                            account_id=payload.get("account_id", ""),
                            name=payload.get("name", ""),
                            parent_account_id=payload.get("parent_account_id"),
                            description=payload.get("description"),
                        )
                        return self._json(200, self._p6_cost_account_api.create(account, auth_context=auth))
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except (TypeError, KeyError):
                    return self._error(500, "INTERNAL_ERROR", "error.internal")
                except ProjectCheckoutConflict as exc:
                    return self._error(
                        409, exc.code, "error.project.checkout_conflict"
                    )
                except P6DataLimitError as exc:
                    # G57530-01 §4 p. 38: the Cost Account tree ceiling refused this
                    # add. Collapsing it into P6_COST_ACCOUNT_REQUEST_INVALID would
                    # hide which of the two limits the operator has to work with.
                    return self._error(
                        400,
                        exc.code,
                        "error.request.invalid",
                        {
                            "kind": exc.kind,
                            "limit": exc.limit,
                            "value": exc.value,
                        },
                    )
                except P6IdLengthError as exc:
                    # G57530-01 §4 p. 39: the Cost Account ID maximum refused
                    # this add, which is a different answer from a malformed
                    # form and names the field that has to change.
                    return self._error(
                        400,
                        exc.code,
                        "error.request.invalid",
                        {
                            "kind": exc.kind,
                            "limit": exc.limit,
                            "length": exc.length,
                        },
                    )
                except ValueError:
                    return self._error(400, "P6_COST_ACCOUNT_REQUEST_INVALID", "error.request.invalid")
            if path.startswith("/api/projects/") and "/p6/obs-nodes" in path and self._p6_obs_node_api is not None:
                prefix = "/p6/obs-nodes"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_OBS_NODE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                try:
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    if method == "GET" and not parts:
                        return self._json(
                            200, self._p6_obs_node_api.list(scope, auth_context=auth)
                        )
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_obs_node_api.get(
                            scope, parts[0], auth_context=auth
                        )
                        if result is None:
                            return self._error(
                                404,
                                "P6_OBS_NODE_NOT_FOUND",
                                "error.resource.not_found",
                            )
                        return self._json(200, result)
                    if method == "POST" and not parts:
                        node = P6OBSNode(
                            tenant_id=auth.tenant_id,
                            obs_id=payload.get("obs_id", ""),
                            parent_obs_id=payload.get("parent_obs_id"),
                            code=payload.get("code", ""),
                            name=payload.get("name", ""),
                            manager_user_id=payload.get("manager_user_id", ""),
                            sequence_number=payload.get("sequence_number", 0),
                        )
                        return self._json(
                            200, self._p6_obs_node_api.save(node, auth_context=auth)
                        )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except P6DataLimitError as exc:
                    # G57530-01 §4 p. 38: the OBS tree ceiling refused this node. The
                    # collapse below would call a documented limit a malformed request,
                    # so the ceiling answers with its own code and names its field.
                    return self._error(
                        400,
                        exc.code,
                        "error.request.invalid",
                        {
                            "kind": exc.kind,
                            "limit": exc.limit,
                            "value": exc.value,
                        },
                    )
                except (TypeError, KeyError):
                    return self._error(500, "INTERNAL_ERROR", "error.internal")
                except ValueError as exc:
                    code = str(exc)
                    if code in {
                        "OBS_PARENT_NOT_FOUND",
                        "OBS_PARENT_CYCLE",
                        "OBS_SELF_PARENT",
                    }:
                        return self._error(400, code, "error.request.invalid")
                    return self._error(400, "P6_OBS_NODE_REQUEST_INVALID", "error.request.invalid")
            if (
                path.startswith("/api/projects/")
                and "/p6/level-resources" in path
                and self._p6_schedule_snapshot_api is not None
                and self._p6_resource_api is not None
            ):
                prefix = "/p6/level-resources"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "LEVEL_RESOURCES_REQUEST_INVALID", "error.request.invalid")
                if suffix.strip("/") or method != "GET":
                    return self._error(405, "LEVEL_RESOURCES_METHOD_NOT_ALLOWED", "error.request.invalid")
                try:
                    project_context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = project_context.authorization_context(session.roles)
                catalogue = build_level_resources_catalogue(
                    scope=BackendScope(
                        project_context.tenant_id,
                        project_context.project_id,
                        project_context.revision,
                    ),
                    auth_context=auth,
                    settings_api=self._p6_schedule_snapshot_api,
                    resource_api=self._p6_resource_api,
                )
                return self._json(200, catalogue)
            if (
                path.startswith("/api/projects/")
                and "/p6/summarize" in path
                and self._p6_wbs_master_api is not None
                and self._p6_activity_master_api is not None
            ):
                # Tools > Summarize (Alt-T, Z; fly-outs Alt-T, Z, O / Alt-T, Z, A).
                # pages.txt:2179-2181, :5855-5882, :23396-23420.
                return self._handle_summarize(
                    session_id, method, path, body=body, now=now
                )
            if path.startswith("/api/projects/") and "/p6/schedule/settings" in path and self._p6_schedule_snapshot_api is not None:
                prefix = "/p6/schedule/settings"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_PROJECT_SCHEDULE_SETTINGS_REQUEST_INVALID", "error.request.invalid")
                if suffix.strip("/"):
                    return self._error(405, "P6_PROJECT_SCHEDULE_SETTINGS_METHOD_NOT_ALLOWED", "error.request.invalid")
                if method not in {"GET", "POST"}:
                    return self._error(405, "P6_PROJECT_SCHEDULE_SETTINGS_METHOD_NOT_ALLOWED", "error.request.invalid")
                try:
                    project_context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = project_context.authorization_context(session.roles)
                scope = BackendScope(
                    project_context.tenant_id,
                    project_context.project_id,
                    project_context.revision,
                )
                try:
                    if method == "GET":
                        settings = self._p6_schedule_snapshot_api.get_settings(
                            scope, auth_context=auth
                        )
                        if settings is None:
                            return self._error(
                                404, "PROJECT_SCHEDULE_SETTINGS_NOT_FOUND", "error.resource.not_found"
                            )
                        return self._json(200, settings)

                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("INVALID_PAYLOAD")
                    expected_fields = {
                        "contract_version",
                        "expected_record_revision",
                        "mode",
                        "project_calendar_id",
                        "project_calendar_version",
                        "project_calendar_system",
                        "project_start",
                        "project_finish",
                        "schedule_options",
                        "project_leveling_priority",
                    }
                    # Help Ch.16 printed p.13 of 79 puts the Planned/Budget-At Completion link on
                    # this tab, so a save may carry it. It stays optional: Tools > Level Resources
                    # posts the same record without touching the option, and an absent key must
                    # preserve what the project already stores rather than reset it.
                    link_field = "link_planned_and_at_completion"
                    if set(payload) not in (expected_fields, expected_fields | {link_field}):
                        raise ValueError("PROJECT_SCHEDULE_SETTINGS_FIELDS_INVALID")
                    if payload.get("contract_version") != P6_PROJECT_SCHEDULE_SETTINGS_API_VERSION:
                        raise ValueError("INVALID_PROJECT_SCHEDULE_SETTINGS_CONTRACT_VERSION")

                    raw_expected_revision = payload.get("expected_record_revision")
                    if (
                        isinstance(raw_expected_revision, bool)
                        or not isinstance(raw_expected_revision, int)
                        or raw_expected_revision < 0
                    ):
                        raise ValueError("EXPECTED_RECORD_REVISION_REQUIRED")

                    raw_mode = payload.get("mode")
                    if not isinstance(raw_mode, str):
                        raise ValueError("SCHEDULE_MODE_REQUIRED")
                    mode = AuthoritativeScheduleMode(raw_mode)
                    expected_calendar_kind = (
                        "working-day"
                        if mode is AuthoritativeScheduleMode.DATE_BASED
                        else "working-time"
                    )

                    def required_text(field_name: str) -> str:
                        raw = payload.get(field_name)
                        if not isinstance(raw, str) or not raw.strip():
                            raise ValueError(field_name.upper() + "_REQUIRED")
                        return raw

                    def date_only(field_name: str, *, required: bool):
                        if field_name not in payload:
                            if required:
                                raise ValueError(field_name.upper() + "_REQUIRED")
                            return None
                        raw = payload[field_name]
                        if raw is None and not required:
                            return None
                        if not isinstance(raw, str) or not raw.strip() or "T" in raw:
                            raise ValueError("INVALID_" + field_name.upper())
                        try:
                            result = date.fromisoformat(raw)
                        except ValueError as exc:
                            raise ValueError("INVALID_" + field_name.upper()) from exc
                        if result.isoformat() != raw:
                            raise ValueError("INVALID_" + field_name.upper())
                        return result

                    def aware_datetime(field_name: str, *, required: bool):
                        if field_name not in payload:
                            if required:
                                raise ValueError(field_name.upper() + "_REQUIRED")
                            return None
                        raw = payload[field_name]
                        if raw is None and not required:
                            return None
                        if not isinstance(raw, str) or not raw.strip():
                            raise ValueError("INVALID_" + field_name.upper())
                        try:
                            result = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                        except ValueError as exc:
                            raise ValueError("INVALID_" + field_name.upper()) from exc
                        if result.tzinfo is None or result.utcoffset() is None:
                            raise ValueError("TIMEZONE_REQUIRED_FOR_" + field_name.upper())
                        return result

                    if "project_finish" not in payload:
                        raise ValueError("PROJECT_FINISH_FIELD_REQUIRED")
                    if mode is AuthoritativeScheduleMode.DATE_BASED:
                        project_start = date_only("project_start", required=True)
                        project_finish = date_only("project_finish", required=False)
                    else:
                        project_start = aware_datetime("project_start", required=True)
                        project_finish = aware_datetime("project_finish", required=False)

                    options_payload = payload.get("schedule_options")
                    if not isinstance(options_payload, dict):
                        raise ValueError("SCHEDULE_OPTIONS_REQUIRED")
                    expected_option_fields = {item.name for item in dataclass_fields(ScheduleOptions)}
                    if set(options_payload) != expected_option_fields:
                        raise ValueError("SCHEDULE_OPTIONS_SCHEMA_MISMATCH")
                    options = parse_schedule_options_payload(options_payload)

                    raw_priority = payload.get("project_leveling_priority")
                    if isinstance(raw_priority, bool) or not isinstance(raw_priority, int):
                        raise ValueError("PROJECT_LEVELING_PRIORITY_REQUIRED")

                    if link_field not in payload:
                        stored = self._p6_schedule_snapshot_api.get_settings(scope, auth_context=auth) or {}
                        raw_link = bool(stored.get(link_field, False))
                    else:
                        raw_link = payload[link_field]
                        if not isinstance(raw_link, bool):
                            # A present key that is not the checkbox's own state is a contract
                            # mistake; "null means keep" would let a caller uncheck it by accident.
                            raise ValueError("LINK_PLANNED_AND_AT_COMPLETION_MUST_BE_BOOLEAN")

                    calendar_id = required_text("project_calendar_id")
                    calendar_version = required_text("project_calendar_version")
                    calendar_system = CalendarSystem(required_text("project_calendar_system"))
                    settings = ProjectScheduleSettings(
                        scope=scope,
                        mode=mode,
                        project_calendar=CalendarReference(
                            calendar_id,
                            calendar_version,
                            expected_calendar_kind,
                            calendar_system,
                        ),
                        project_start=project_start,
                        project_finish=project_finish,
                        schedule_options=options,
                        project_leveling_priority=raw_priority,
                        link_planned_and_at_completion=raw_link,
                    )
                    result = self._p6_schedule_snapshot_api.save_settings(
                        scope,
                        settings=settings,
                        expected_revision=raw_expected_revision,
                        auth_context=auth,
                    )
                    status_code = 201 if result["record_revision"] == 1 else 200
                    return self._json(status_code, result)
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ProjectScheduleSettingsPersistenceError as exc:
                    code = str(exc) or "P6_PROJECT_SCHEDULE_SETTINGS_REQUEST_INVALID"
                    if code == "REVISION_CONFLICT":
                        return self._error(409, code, "error.revision.conflict")
                    if code == "PROJECT_CHECKED_OUT_BY_OTHER":
                        return self._error(409, code, "error.project.checkout_conflict")
                    return self._error(400, code, "error.request.invalid")
                except (TypeError, KeyError):
                    return self._error(500, "INTERNAL_ERROR", "error.internal")
                except (ValueError, ArithmeticError) as exc:
                    return self._error(
                        400,
                        _stable_error_code(
                            exc, "P6_PROJECT_SCHEDULE_SETTINGS_REQUEST_INVALID"
                        ),
                        "error.request.invalid",
                    )
            if path.startswith("/api/projects/") and "/p6/schedule/snapshots" in path and self._p6_schedule_snapshot_api is not None:
                prefix = "/p6/schedule/snapshots"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_SCHEDULE_SNAPSHOT_REQUEST_INVALID", "error.request.invalid")
                if method != "POST" or suffix.strip("/"):
                    return self._error(405, "P6_SCHEDULE_SNAPSHOT_METHOD_NOT_ALLOWED", "error.request.invalid")
                try:
                    project_context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = project_context.authorization_context(session.roles)
                scope = BackendScope(
                    project_context.tenant_id,
                    project_context.project_id,
                    project_context.revision,
                )
                try:
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("INVALID_PAYLOAD")
                    if set(payload) != {"contract_version", "timezone"}:
                        raise ValueError("SCHEDULE_SNAPSHOT_REQUEST_FIELDS_INVALID")
                    if payload.get("contract_version") != P6_SCHEDULE_SNAPSHOT_API_VERSION:
                        raise ValueError("INVALID_SCHEDULE_SNAPSHOT_CONTRACT_VERSION")
                    timezone_name = payload.get("timezone")
                    if not isinstance(timezone_name, str) or not timezone_name.strip():
                        raise ValueError("CALCULATION_TIMEZONE_REQUIRED")
                    result = self._p6_schedule_snapshot_api.publish(
                        scope,
                        timezone_name=timezone_name,
                        auth_context=auth,
                        request_id=(headers or {}).get("X-Request-Id"),
                        idempotency_key=(headers or {}).get("Idempotency-Key"),
                    )
                    return self._json(201, result)
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ProjectScheduleSettingsPersistenceError as exc:
                    code = str(exc) or "P6_SCHEDULE_SNAPSHOT_REQUEST_INVALID"
                    if code == "REVISION_CONFLICT":
                        return self._error(409, code, "error.revision.conflict")
                    return self._error(400, code, "error.request.invalid")
                except (TypeError, KeyError):
                    return self._error(500, "INTERNAL_ERROR", "error.internal")
                except (
                    ScheduleInputCompositionError,
                    ScheduleSnapshotPublicationError,
                    ValueError,
                    ArithmeticError,
                ) as exc:
                    return self._error(
                        400,
                        _stable_error_code(exc, "P6_SCHEDULE_SNAPSHOT_REQUEST_INVALID"),
                        "error.request.invalid",
                    )
            if (
                method == "DELETE"
                and path.startswith("/api/projects/")
                and "/p6/activities/" in path
                and self._p6_activity_master_api is not None
            ):
                # P6 Professional deletes an activity with Edit > Delete. The
                # durable, audited, revision-checked delete path is the
                # activity-operation journal (POST /p6/activity-operations); this
                # REST DELETE delegates to exactly that engine for a single id
                # instead of answering a silent ROUTE_NOT_FOUND.
                delete_prefix, delete_rest = path.split("/p6/activities/", 1)
                delete_project_id = delete_prefix[len("/api/projects/"):]
                delete_activity_id = delete_rest.strip("/")
                # Sub-resources (progress-history, steps) are not delete targets.
                if (
                    delete_project_id
                    and delete_activity_id
                    and "/" not in delete_activity_id
                ):
                    if self._p6_activity_operation_api is None:
                        return self._error(
                            503,
                            "P6_ACTIVITY_OPERATION_UNAVAILABLE",
                            "error.resource.unavailable",
                        )
                    try:
                        delete_context = self._api.open_project(
                            session_id, delete_project_id, now=now
                        ).context
                    except ProjectLifecycleError as exc:
                        if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                            return self._error(
                                403,
                                _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                                "error.authorization.denied",
                            )
                        raise
                    delete_session = self._api.get_session(session_id, now=now)
                    delete_auth = delete_context.authorization_context(
                        delete_session.roles
                    )
                    delete_scope = BackendScope(
                        delete_context.tenant_id,
                        delete_context.project_id,
                        delete_context.revision,
                    )
                    delete_confirm = False
                    header_confirm = str(
                        request_headers.get("X-Confirm-Dependencies", "")
                    ).strip().lower()
                    if header_confirm in {"1", "true", "yes"}:
                        delete_confirm = True
                    if body:
                        try:
                            delete_payload = json.loads(body.decode("utf-8") or "{}")
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            delete_payload = {}
                        if (
                            isinstance(delete_payload, dict)
                            and delete_payload.get("confirm_dependencies") is True
                        ):
                            delete_confirm = True
                    try:
                        delete_result = self._p6_activity_operation_api.execute(
                            delete_scope,
                            "delete",
                            [delete_activity_id],
                            auth_context=delete_auth,
                            # The operation engine is idempotent by key. A REST
                            # DELETE carries no natural body key, so a retry of
                            # the same activity resolves to the same derived key
                            # and replays instead of applying twice.
                            idempotency_key=(
                                request_headers.get("Idempotency-Key", "")
                                or f"rest-delete-{delete_activity_id}"
                            ),
                            target_wbs_id=None,
                            confirm_dependencies=delete_confirm,
                            expected_revisions=None,
                            now=now,
                        )
                        self._record_audit(
                            tenant_id=delete_context.tenant_id,
                            project_id=delete_context.project_id,
                            actor_user_id=delete_session.user_id,
                            action="activity.delete",
                            entity_kind="activity",
                            entity_id=delete_activity_id,
                            detail={
                                "project_id": delete_context.project_id,
                                "activity_id": delete_activity_id,
                                "operation": "delete",
                            },
                        )
                        return self._json(200, delete_result)
                    except AuthorizationError as exc:
                        return self._error(
                            403,
                            _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                            "error.authorization.denied",
                        )
                    except ProjectCheckoutConflict as exc:
                        return self._error(
                            409, exc.code, "error.project.checkout_conflict"
                        )
                    except ActivityOperationError as exc:
                        op_text = str(exc)
                        op_code, _, op_detail = op_text.partition(":")
                        if op_code in {
                            "REVISION_CONFLICT",
                            "IDEMPOTENCY_KEY_REUSED",
                            "IDEMPOTENCY_KEY_IN_PROGRESS",
                            "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES",
                            "P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED",
                        }:
                            op_status = 409
                        elif op_code in {
                            "P6_ACTIVITY_NOT_FOUND",
                            "P6_ACTIVITY_TARGET_WBS_NOT_FOUND",
                        }:
                            op_status = 404
                        else:
                            op_status = 400
                        op_message = {
                            "P6_ACTIVITY_NOT_FOUND": "error.resource.not_found",
                            "P6_ACTIVITY_TARGET_WBS_NOT_FOUND": "error.resource.not_found",
                            "REVISION_CONFLICT": "error.revision.conflict",
                            "IDEMPOTENCY_KEY_REUSED": "error.idempotency.reused",
                            "IDEMPOTENCY_KEY_IN_PROGRESS": "error.idempotency.in_progress",
                            "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES": "error.activity.delete.blocked",
                            "P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED": "error.activity.delete.confirmation_required",
                        }.get(op_code, "error.request.invalid")
                        op_response: dict[str, object] = {
                            "code": op_code,
                            "retryable": False,
                            "message_key": op_message,
                            "available_actions": [],
                        }
                        if op_detail:
                            try:
                                op_response["details"] = json.loads(op_detail)
                            except ValueError:
                                op_response["detail"] = op_detail
                        return self._json(op_status, op_response)
                    except (TypeError, ValueError, ArithmeticError):
                        return self._error(
                            400,
                            "P6_ACTIVITY_DELETE_REQUEST_INVALID",
                            "error.request.invalid",
                        )
            if (
                path.startswith("/api/projects/")
                and "/p6/activities" in path
                and self._p6_activity_master_api is not None
            ):
                prefix = "/p6/activities"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_ACTIVITY_MASTER_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)

                def parse_activity_date(
                    field_name: str,
                    existing_value: date | datetime | None = None,
                ) -> date | datetime | None:
                    # PATCH distinguishes an omitted field (preserve current value)
                    # from an explicit null (clear an optional date field).
                    if field_name not in payload:
                        return existing_value
                    value = payload[field_name]
                    if value is None:
                        return None
                    if not isinstance(value, str) or not value.strip():
                        raise ValueError("INVALID_" + field_name.upper())
                    try:
                        if "T" in value:
                            return datetime.fromisoformat(value.replace("Z", "+00:00"))
                        return date.fromisoformat(value)
                    except ValueError as exc:
                        raise ValueError("INVALID_" + field_name.upper()) from exc

                def administration_default_duration() -> tuple[str, str] | None:
                    # ch. 12 printed p.5 types "a default activity duration" on the
                    # General tab and its note says the new default "applies only to
                    # activities added after the change; existing activities are not
                    # affected", so this is read when a request adds an activity and
                    # typed no duration at all — never back-filled on a stored row.
                    # An unset preference (the empty string, D-601) and a failed read
                    # both return None, which keeps the existing refusal.
                    if self._administration_api is None:
                        return None
                    stored = self._administration_api.preferences(
                        tenant_id=context.tenant_id,
                        project_id=context.project_id,
                        context=auth,
                    ).get("default_activity_duration", "")
                    parts = split_activity_duration(stored)
                    if parts is None:
                        return None
                    count, unit = parts
                    # The activity contract holds a duration as working days or working
                    # hours only. A week, month, year or minute default would have to be
                    # converted through the Hours per Time Period factors (ch. 12, Time
                    # Periods tab), which this step does not read, so it stays unapplied
                    # rather than being converted with an invented factor.
                    mapped = {"d": "working-day", "h": "working-hour"}.get(unit)
                    if mapped is None:
                        return None
                    return count, mapped

                def build_activity(
                    activity_id: str,
                    existing: ActivityMaster | None = None,
                ) -> ActivityMaster:
                    admin_default = (
                        administration_default_duration()
                        if existing is None
                        and "duration_value" not in payload
                        and "duration_unit" not in payload
                        else None
                    )
                    duration_raw = payload.get(
                        "duration_value",
                        admin_default[0]
                        if admin_default is not None
                        else existing.duration_value
                        if existing is not None
                        else None,
                    )
                    if isinstance(duration_raw, bool) or duration_raw is None:
                        raise ValueError("INVALID_DURATION_VALUE")
                    duration_value = Decimal(str(duration_raw))
                    duration_unit_raw = payload.get(
                        "duration_unit",
                        admin_default[1]
                        if admin_default is not None
                        else existing.duration_unit.value
                        if existing is not None
                        else None,
                    )
                    duration_unit = P6ActivityDurationUnit(duration_unit_raw)
                    raw_remaining_duration = payload.get(
                        "remaining_duration",
                        existing.remaining_duration if existing is not None else None,
                    )
                    if raw_remaining_duration is not None and (
                        isinstance(raw_remaining_duration, bool)
                        or not isinstance(raw_remaining_duration, int)
                    ):
                        raise ValueError("INVALID_REMAINING_DURATION")
                    raw_original_duration = payload.get(
                        "original_duration",
                        existing.original_duration if existing is not None else None,
                    )
                    if raw_original_duration is not None and (
                        isinstance(raw_original_duration, bool)
                        or not isinstance(raw_original_duration, int)
                    ):
                        raise ValueError("INVALID_ORIGINAL_DURATION")
                    raw_percent = payload.get(
                        "percent_complete",
                        existing.percent_complete if existing is not None else None,
                    )
                    if raw_percent is not None and (
                        isinstance(raw_percent, bool)
                        or not isinstance(raw_percent, (int, float))
                    ):
                        raise ValueError("INVALID_PERCENT_COMPLETE")
                    raw_short_name = payload.get(
                        "short_name",
                        existing.short_name if existing is not None else None,
                    )
                    if raw_short_name is not None and (
                        not isinstance(raw_short_name, str) or not raw_short_name.strip()
                    ):
                        raise ValueError("INVALID_SHORT_NAME")
                    raw_cost_account = payload.get(
                        "cost_account_id",
                        existing.cost_account_id if existing is not None else None,
                    )
                    if raw_cost_account is not None:
                        if not isinstance(raw_cost_account, str):
                            raise ValueError("INVALID_COST_ACCOUNT_ID")
                        raw_cost_account = raw_cost_account.strip() or None
                    cost_account_id = raw_cost_account
                    if cost_account_id is not None:
                        if len(cost_account_id) > 120:
                            raise ValueError("INVALID_COST_ACCOUNT_ID")
                        if self._p6_cost_account_api is None:
                            raise ValueError("P6_COST_ACCOUNT_UNAVAILABLE")
                        if self._p6_cost_account_api.get(
                            scope, cost_account_id, auth_context=auth
                        ) is None:
                            raise ValueError("P6_ACTIVITY_COST_ACCOUNT_NOT_FOUND")
                    # RES-006: Ch. 5 printed pages 25-26 of 68 (PDF 219-220) set the
                    # Primary Resource on the activity's own General tab, and Ch. 14
                    # printed page 153 of 187 (PDF 674) offers
                    # every resource of the organization in the dialog — so the value is
                    # an activity-level reference resolved against the resource register,
                    # never a fact derived from the assignment set. The PATCH rule is the
                    # cost-account one: an omitted key preserves what is stored, an empty
                    # string clears it, and an id the register does not have is refused.
                    raw_primary_resource = payload.get(
                        "primary_resource_id",
                        existing.primary_resource_id if existing is not None else None,
                    )
                    if raw_primary_resource is not None:
                        if not isinstance(raw_primary_resource, str):
                            raise ValueError("INVALID_PRIMARY_RESOURCE_ID")
                        raw_primary_resource = raw_primary_resource.strip() or None
                    primary_resource_id = raw_primary_resource
                    if primary_resource_id is not None:
                        if len(primary_resource_id) > 120:
                            raise ValueError("INVALID_PRIMARY_RESOURCE_ID")
                        if self._p6_resource_api is None:
                            raise ValueError("P6_RESOURCE_MASTER_UNAVAILABLE")
                        if (
                            self._p6_resource_api.get(
                                context.tenant_id,
                                context.project_id,
                                context.revision,
                                primary_resource_id,
                                auth_context=auth,
                            )
                            is None
                        ):
                            raise ValueError(
                                "P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND"
                            )
                    suspend_date = parse_activity_date(
                        "suspend_date",
                        existing.suspend_date if existing is not None else None,
                    )
                    resume_date = parse_activity_date(
                        "resume_date",
                        existing.resume_date if existing is not None else None,
                    )
                    # Resolved before the constructor so the Help Note about which
                    # activity types may carry suspend/resume dates can be stated here
                    # with its own code, instead of surfacing as a persistence failure.
                    activity_type = P6ActivityType.from_p6_value(
                        payload.get(
                            "activity_type",
                            existing.activity_type.value if existing is not None
                            else P6ActivityType.TASK_DEPENDENT.value,
                        )
                    )
                    if (suspend_date is not None or resume_date is not None) and activity_type not in (
                        P6ActivityType.TASK_DEPENDENT,
                        P6ActivityType.RESOURCE_DEPENDENT,
                    ):
                        raise ValueError("SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT")
                    return ActivityMaster(
                        scope=scope,
                        activity_id=activity_id,
                        duration_value=duration_value,
                        duration_unit=duration_unit,
                        actual_start=parse_activity_date(
                            "actual_start", existing.actual_start if existing is not None else None
                        ),
                        actual_finish=parse_activity_date(
                            "actual_finish", existing.actual_finish if existing is not None else None
                        ),
                        remaining_duration=raw_remaining_duration,
                        remaining_start=parse_activity_date(
                            "remaining_start", existing.remaining_start if existing is not None else None
                        ),
                        percent_complete=None if raw_percent is None else float(raw_percent),
                        percent_complete_type=P6ActivityPercentCompleteType(
                            payload.get(
                                "percent_complete_type",
                                existing.percent_complete_type.value if existing is not None
                                else P6ActivityPercentCompleteType.DURATION.value,
                            )
                        ),
                        name=payload.get(
                            "name", existing.name if existing is not None else ""
                        ),
                        short_name=raw_short_name,
                        duration_type=P6ActivityDurationType.from_p6_value(
                            payload.get(
                                "duration_type",
                                existing.duration_type.value if existing is not None
                                else P6ActivityDurationType.FIXED_DURATION_UNITS.value,
                            )
                        ),
                        activity_type=activity_type,
                        status=P6ActivityStatus.from_p6_value(
                            payload.get(
                                "status",
                                existing.status.value if existing is not None
                                else P6ActivityStatus.NOT_STARTED.value,
                            )
                        ),
                        status_code=P6ActivityStatusCode.from_p6_value(
                            payload.get(
                                "status_code",
                                existing.status_code.value if existing is not None
                                else P6ActivityStatusCode.PLANNED.value,
                            )
                        ),
                        expected_finish=parse_activity_date(
                            "expected_finish", existing.expected_finish if existing is not None else None
                        ),
                        planned_finish=parse_activity_date(
                            "planned_finish", existing.planned_finish if existing is not None else None
                        ),
                        leveling_priority=P6ActivityLevelingPriority.from_p6_value(
                            payload.get(
                                "leveling_priority",
                                existing.leveling_priority.value if existing is not None
                                else P6ActivityLevelingPriority.NORMAL.value,
                            )
                        ),
                        original_duration=raw_original_duration,
                        wbs_id=payload.get(
                            "wbs_id", existing.wbs_id if existing is not None else None
                        ),
                        cost_account_id=cost_account_id,
                        primary_resource_id=primary_resource_id,
                        # Help's Activity Details Status tab (printed p.16 of 61) and the field
                        # dictionary (printed p.4 of 68) make these two the way P6 records an
                        # interruption of progress. Both keep this route's existing date semantics --
                        # an omitted key preserves the stored value and an explicit null clears it --
                        # and the ordering, actual-start and activity-type constraints are enforced
                        # once, in ActivityMaster.validate, reaching the client as the released
                        # SUSPEND_DATE_* / RESUME_DATE_* codes, so a refusal answers 400 untouched.
                        suspend_date=suspend_date,
                        resume_date=resume_date,
                    )

                try:
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("INVALID_PAYLOAD")
                    if payload.get("contract_version", P6_ACTIVITY_MASTER_API_VERSION) != P6_ACTIVITY_MASTER_API_VERSION:
                        raise ValueError("INVALID_CONTRACT_VERSION")
                    if method == "GET" and not parts:
                        result = self._p6_activity_master_api.list(scope, auth_context=auth)
                        return self._json(200, {
                            "contract_version": P6_ACTIVITY_MASTER_API_VERSION,
                            "activities": list(result),
                        })
                    if method == "POST" and not parts:
                        activity_id = payload.get("activity_id")
                        if not isinstance(activity_id, str) or not activity_id.strip():
                            raise ValueError("INVALID_ACTIVITY_ID")
                        # V26 Defaults tab: a new activity inherits the project's
                        # stored defaults when the client omits these fields.
                        # An explicit value in the request always wins, and only
                        # creation consults the defaults (never a later edit).
                        defaults = self._api.get_project(
                            session_id, project_id, now=now
                        )
                        if "activity_type" not in payload:
                            payload["activity_type"] = defaults.default_activity_type
                        if "percent_complete_type" not in payload:
                            payload[
                                "percent_complete_type"
                            ] = defaults.default_percent_complete_type
                        if "duration_type" not in payload:
                            payload["duration_type"] = defaults.default_duration_type
                        if (
                            "cost_account_id" not in payload
                            and defaults.default_cost_account_id
                        ):
                            payload[
                                "cost_account_id"
                            ] = defaults.default_cost_account_id
                        result = self._p6_activity_master_api.create(
                            build_activity(activity_id), auth_context=auth
                        )
                        # Record the defaults this new activity actually adopted.
                        # The comparison is on the stored values, so a create
                        # form that prefilled the same defaults is audited too;
                        # a value the user changed is not.
                        applied_defaults: dict[str, str] = {}
                        if (
                            payload.get("activity_type")
                            == defaults.default_activity_type
                        ):
                            applied_defaults[
                                "applied_activity_type"
                            ] = defaults.default_activity_type
                        if (
                            payload.get("percent_complete_type")
                            == defaults.default_percent_complete_type
                        ):
                            applied_defaults[
                                "applied_percent_complete_type"
                            ] = defaults.default_percent_complete_type
                        if (
                            payload.get("duration_type")
                            == defaults.default_duration_type
                        ):
                            applied_defaults[
                                "applied_duration_type"
                            ] = defaults.default_duration_type
                        raw_cost_account = payload.get("cost_account_id")
                        if (
                            isinstance(raw_cost_account, str)
                            and defaults.default_cost_account_id
                            and raw_cost_account.strip()
                            == defaults.default_cost_account_id
                        ):
                            applied_defaults[
                                "applied_cost_account_id"
                            ] = defaults.default_cost_account_id
                        if applied_defaults:
                            # Server-written, append-only history of exactly
                            # what the defaults contributed to this activity.
                            self._api.record_defaults_application(
                                session_id,
                                project_id,
                                activity_id=activity_id,
                                now=now,
                                **applied_defaults,
                            )
                        self._record_audit(
                            tenant_id=context.tenant_id,
                            project_id=context.project_id,
                            actor_user_id=session.user_id,
                            action="activity.create",
                            entity_kind="activity",
                            entity_id=activity_id,
                            detail={
                                "project_id": context.project_id,
                                "activity_id": activity_id,
                            },
                        )
                        return self._json(201, result)
                    if (
                        method == "GET"
                        and len(parts) == 2
                        and parts[0]
                        and parts[1] == "progress-history"
                    ):
                        if self._p6_activity_progress_api is None:
                            raise ValueError("P6_ACTIVITY_PROGRESS_HISTORY_UNAVAILABLE")
                        history = self._p6_activity_progress_api.history(
                            scope, parts[0], auth_context=auth
                        )
                        if history is None:
                            return self._error(
                                404,
                                "P6_ACTIVITY_PROGRESS_HISTORY_NOT_FOUND",
                                "error.resource.not_found",
                            )
                        return self._json(200, history)
                    if (
                        method == "GET"
                        and len(parts) == 2
                        and parts[0]
                        and parts[1] == "steps"
                    ):
                        if self._p6_activity_step_api is None:
                            return self._error(
                                503,
                                "P6_ACTIVITY_STEP_READ_UNAVAILABLE",
                                "error.resource.unavailable",
                            )
                        return self._json(
                            200,
                            self._p6_activity_step_api.list(
                                scope, parts[0], auth_context=auth
                            ),
                        )
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_activity_master_api.get(
                            scope, parts[0], auth_context=auth
                        )
                        if result is None:
                            return self._error(404, "P6_ACTIVITY_MASTER_NOT_FOUND", "error.resource.not_found")
                        return self._json(200, result)
                    if method == "PATCH" and len(parts) == 1 and parts[0]:
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("EXPECTED_REVISION_REQUIRED")
                        existing = self._p6_activity_master_api.repository.get(scope, parts[0])
                        if existing is None:
                            return self._error(404, "P6_ACTIVITY_MASTER_NOT_FOUND", "error.resource.not_found")
                        activity = build_activity(parts[0], existing=existing)
                        if self._p6_activity_progress_api is not None:
                            result = self._p6_activity_progress_api.update(
                                activity,
                                expected_revision=expected_revision,
                                auth_context=auth,
                            )
                        else:
                            result = self._p6_activity_master_api.update(
                                activity,
                                expected_revision=expected_revision,
                                auth_context=auth,
                            )
                        self._record_audit(
                            tenant_id=context.tenant_id,
                            project_id=context.project_id,
                            actor_user_id=session.user_id,
                            action="activity.update",
                            entity_kind="activity",
                            entity_id=parts[0],
                            detail={
                                "project_id": context.project_id,
                                "activity_id": parts[0],
                                "revision": expected_revision,
                            },
                        )
                        return self._json(200, result)
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ActivityPersistenceError as exc:
                    if str(exc) == "REVISION_CONFLICT":
                        return self._error(409, _stable_error_code(exc, "REVISION_CONFLICT"), "error.revision.conflict")
                    return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")
                except (TypeError, KeyError):
                    return self._error(500, "INTERNAL_ERROR", "error.internal")
                except ProjectCheckoutConflict as exc:
                    return self._error(
                        409, exc.code, "error.project.checkout_conflict"
                    )
                except (ValueError, ArithmeticError) as exc:
                    return self._error(
                        400,
                        _stable_error_code(exc, "P6_ACTIVITY_MASTER_REQUEST_INVALID"),
                        "error.request.invalid",
                    )
            if (
                path.startswith("/api/projects/")
                and "/p6/activity-operations" in path
                and self._p6_activity_operation_api is not None
            ):
                prefix = "/p6/activity-operations"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(
                        400,
                        "P6_ACTIVITY_OPERATION_REQUEST_INVALID",
                        "error.request.invalid",
                    )
                if method != "POST" or suffix.strip("/"):
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                try:
                    context = self._api.open_project(
                        session_id, project_id, now=now
                    ).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(
                            403,
                            _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                            "error.authorization.denied",
                        )
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(
                    context.tenant_id, context.project_id, context.revision
                )
                try:
                    payload = (
                        json.loads(body.decode("utf-8") or "{}") if body else {}
                    )
                    if not isinstance(payload, dict):
                        raise ValueError("INVALID_PAYLOAD")
                    contract = payload.get(
                        "contract_version", P6_ACTIVITY_OPERATIONS_API_VERSION
                    )
                    if contract != P6_ACTIVITY_OPERATIONS_API_VERSION:
                        raise ValueError("INVALID_CONTRACT_VERSION")
                    activity_ids = payload.get("activity_ids")
                    if activity_ids is None:
                        activity_ids = []
                    # A delete cascade may only be confirmed by a real JSON
                    # boolean. Truthiness would accept "false", "0" or 1 and
                    # bypass the required second confirmation.
                    if "confirm_dependencies" in payload:
                        confirm_dependencies = payload["confirm_dependencies"]
                        if not isinstance(confirm_dependencies, bool):
                            raise ValueError(
                                "P6_ACTIVITY_CONFIRM_DEPENDENCIES_INVALID"
                            )
                    else:
                        confirm_dependencies = False
                    result = self._p6_activity_operation_api.execute(
                        scope,
                        payload.get("operation"),
                        activity_ids,
                        auth_context=auth,
                        idempotency_key=request_headers.get("Idempotency-Key", ""),
                        target_wbs_id=payload.get("target_wbs_id"),
                        confirm_dependencies=confirm_dependencies,
                        expected_revisions=payload.get("expected_revisions"),
                        now=now,
                    )
                    self._record_audit(
                        tenant_id=context.tenant_id,
                        project_id=context.project_id,
                        actor_user_id=session.user_id,
                        action=f"activity.{payload.get('operation', 'operation')}",
                        entity_kind="activity",
                        entity_id=(
                            str(activity_ids[0])
                            if isinstance(activity_ids, list) and activity_ids
                            else None
                        ),
                        detail={
                            "project_id": context.project_id,
                            "activity_ids": list(activity_ids)
                            if isinstance(activity_ids, list)
                            else [],
                            "operation": payload.get("operation", ""),
                        },
                    )
                    return self._json(200, result)
                except AuthorizationError as exc:
                    return self._error(
                        403,
                        _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                        "error.authorization.denied",
                    )
                except ProjectCheckoutConflict as exc:
                    return self._error(
                        409, exc.code, "error.project.checkout_conflict"
                    )
                except ActivityOperationError as exc:
                    text = str(exc)
                    code, _, detail = text.partition(":")
                    if code in {
                        "REVISION_CONFLICT",
                        "IDEMPOTENCY_KEY_REUSED",
                        "IDEMPOTENCY_KEY_IN_PROGRESS",
                        "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES",
                        "P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED",
                    }:
                        status = 409
                    elif code in {
                        "P6_ACTIVITY_NOT_FOUND",
                        "P6_ACTIVITY_TARGET_WBS_NOT_FOUND",
                    }:
                        status = 404
                    else:
                        status = 400
                    message_key = {
                        "P6_ACTIVITY_NOT_FOUND": "error.resource.not_found",
                        "P6_ACTIVITY_TARGET_WBS_NOT_FOUND": "error.resource.not_found",
                        "REVISION_CONFLICT": "error.revision.conflict",
                        "IDEMPOTENCY_KEY_REUSED": "error.idempotency.reused",
                        "IDEMPOTENCY_KEY_IN_PROGRESS": "error.idempotency.in_progress",
                        "P6_ACTIVITY_DELETE_BLOCKED_DEPENDENCIES": "error.activity.delete.blocked",
                        "P6_ACTIVITY_DELETE_CONFIRMATION_REQUIRED": "error.activity.delete.confirmation_required",
                    }.get(code, "error.request.invalid")
                    response: dict[str, object] = {
                        "code": code,
                        "retryable": False,
                        "message_key": message_key,
                        "available_actions": [],
                    }
                    if detail:
                        try:
                            response["details"] = json.loads(detail)
                        except ValueError:
                            response["detail"] = detail
                    return self._json(status, response)
                except (TypeError, KeyError):
                    return self._error(500, "INTERNAL_ERROR", "error.internal")
                except (ValueError, ArithmeticError) as exc:
                    return self._error(
                        400,
                        _stable_error_code(
                            exc, "P6_ACTIVITY_OPERATION_REQUEST_INVALID"
                        ),
                        "error.request.invalid",
                    )
            if path.startswith("/api/projects/") and "/p6/wbs" in path and self._p6_wbs_master_api is not None:
                prefix = "/p6/wbs"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_WBS_MASTER_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)

                def build_wbs(wbs_id: str, existing: WBSMaster | None = None) -> WBSMaster:
                    parent_kind_raw = payload.get(
                        "parent_kind",
                        existing.parent_kind.value if existing is not None else None,
                    )
                    parent_kind = WBSParentKind(parent_kind_raw)
                    parent_wbs_id = payload.get(
                        "parent_wbs_id",
                        existing.parent_wbs_id if existing is not None else None,
                    )
                    raw_sequence = payload.get(
                        "sequence_number",
                        existing.sequence_number if existing is not None else 0,
                    )
                    if isinstance(raw_sequence, bool) or not isinstance(raw_sequence, int):
                        raise ValueError("INVALID_WBS_SEQUENCE_NUMBER")
                    status = WBSStatus(
                        payload.get(
                            "status",
                            existing.status.value if existing is not None else WBSStatus.PLANNED.value,
                        )
                    )
                    technique = PercentCompleteTechnique(
                        payload.get(
                            "percent_complete_technique",
                            existing.percent_complete_technique.value
                            if existing is not None
                            else PercentCompleteTechnique.ACTIVITIES.value,
                        )
                    )
                    return WBSMaster(
                        scope=scope,
                        wbs_id=wbs_id,
                        parent_kind=parent_kind,
                        parent_wbs_id=parent_wbs_id,
                        code=payload.get("code", existing.code if existing is not None else ""),
                        name=payload.get("name", existing.name if existing is not None else ""),
                        sequence_number=raw_sequence,
                        record_revision=0 if existing is None else existing.record_revision,
                        status=status,
                        percent_complete_technique=technique,
                    )

                try:
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("INVALID_PAYLOAD")
                    if payload.get("contract_version", P6_WBS_MASTER_API_VERSION) != P6_WBS_MASTER_API_VERSION:
                        raise ValueError("INVALID_CONTRACT_VERSION")
                    if method == "GET" and not parts:
                        result = self._p6_wbs_master_api.list(scope, auth_context=auth)
                        return self._json(200, {
                            "contract_version": P6_WBS_MASTER_API_VERSION,
                            "wbs_nodes": list(result),
                        })
                    if method == "POST" and not parts:
                        wbs_id = payload.get("wbs_id")
                        if not isinstance(wbs_id, str) or not wbs_id.strip():
                            raise ValueError("INVALID_WBS_ID")
                        return self._json(
                            201,
                            self._p6_wbs_master_api.create(build_wbs(wbs_id), auth_context=auth),
                        )
                    if len(parts) == 2 and parts[0] and parts[1] == "milestones":
                        wbs_id = parts[0]
                        if method == "GET":
                            result = self._p6_wbs_master_api.get(scope, wbs_id, auth_context=auth)
                            if result is None:
                                return self._error(404, "P6_WBS_MASTER_NOT_FOUND", "error.resource.not_found")
                            return self._json(200, {
                                "contract_version": P6_WBS_MASTER_API_VERSION,
                                "kind": "p6_wbs_milestones",
                                "wbs_id": wbs_id,
                                "record_revision": result["wbs"]["record_revision"],
                                "percent_complete_technique": result["wbs"]["percent_complete_technique"],
                                "percent_complete": result["wbs"]["percent_complete"],
                                "milestones": result["milestones"],
                            })
                        if method in ("PUT", "PATCH"):
                            expected_revision = payload.get("expected_revision")
                            if (
                                isinstance(expected_revision, bool)
                                or not isinstance(expected_revision, int)
                                or expected_revision < 1
                            ):
                                raise ValueError("EXPECTED_REVISION_REQUIRED")
                            raw_items = payload.get("milestones")
                            if not isinstance(raw_items, list):
                                raise ValueError("INVALID_WBS_MILESTONES")
                            items: list[WBSMilestone] = []
                            for index, raw in enumerate(raw_items):
                                if not isinstance(raw, dict):
                                    raise ValueError("INVALID_WBS_MILESTONE")
                                milestone_id = raw.get("milestone_id")
                                if not isinstance(milestone_id, str) or not milestone_id.strip():
                                    raise ValueError("INVALID_WBS_MILESTONE_ID")
                                name = raw.get("name")
                                if not isinstance(name, str) or not name.strip():
                                    raise ValueError("INVALID_WBS_MILESTONE_NAME")
                                weight = raw.get("weight")
                                if isinstance(weight, bool) or not isinstance(weight, (int, float)):
                                    raise ValueError("INVALID_WBS_MILESTONE_WEIGHT")
                                completed = raw.get("completed", False)
                                if not isinstance(completed, bool):
                                    raise ValueError("INVALID_WBS_MILESTONE_COMPLETED")
                                raw_sequence = raw.get("sequence_number", index)
                                if isinstance(raw_sequence, bool) or not isinstance(raw_sequence, int):
                                    raise ValueError("INVALID_WBS_MILESTONE_SEQUENCE_NUMBER")
                                items.append(
                                    WBSMilestone(
                                        scope=scope,
                                        wbs_id=wbs_id,
                                        milestone_id=milestone_id,
                                        name=name,
                                        weight=float(weight),
                                        completed=completed,
                                        sequence_number=raw_sequence,
                                    )
                                )
                            return self._json(
                                200,
                                self._p6_wbs_master_api.replace_milestones(
                                    scope,
                                    wbs_id,
                                    tuple(items),
                                    expected_revision=expected_revision,
                                    auth_context=auth,
                                ),
                            )
                        return self._error(405, "P6_WBS_MASTER_METHOD_OR_PATH_UNSUPPORTED", "error.request.invalid")
                    if method == "POST" and len(parts) == 2 and parts[0] and parts[1] == "copy":
                        target_parent_wbs_id = payload.get("target_parent_wbs_id")
                        if not isinstance(target_parent_wbs_id, str) or not target_parent_wbs_id.strip():
                            raise ValueError("INVALID_WBS_PARENT")
                        root_code = payload.get("code")
                        if not isinstance(root_code, str) or not root_code.strip():
                            raise ValueError("INVALID_WBS_CODE")
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("EXPECTED_REVISION_REQUIRED")
                        return self._json(
                            201,
                            self._p6_wbs_master_api.copy(
                                scope,
                                parts[0],
                                target_parent_wbs_id=target_parent_wbs_id,
                                root_code=root_code,
                                expected_revision=expected_revision,
                                auth_context=auth,
                            ),
                        )
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_wbs_master_api.get(scope, parts[0], auth_context=auth)
                        if result is None:
                            return self._error(404, "P6_WBS_MASTER_NOT_FOUND", "error.resource.not_found")
                        return self._json(200, result)
                    if method == "PATCH" and len(parts) == 1 and parts[0]:
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("EXPECTED_REVISION_REQUIRED")
                        existing = self._p6_wbs_master_api.repository.get(scope, parts[0])
                        if existing is None:
                            return self._error(404, "P6_WBS_MASTER_NOT_FOUND", "error.resource.not_found")
                        return self._json(
                            200,
                            self._p6_wbs_master_api.update(
                                build_wbs(parts[0], existing=existing),
                                expected_revision=expected_revision,
                                auth_context=auth,
                            ),
                        )
                    if method == "DELETE" and len(parts) == 1 and parts[0]:
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("EXPECTED_REVISION_REQUIRED")
                        activity_action = payload.get("activity_action", "reject")
                        if not isinstance(activity_action, str):
                            raise ValueError("WBS_DELETE_ACTIVITY_ACTION_INVALID")
                        return self._json(
                            200,
                            self._p6_wbs_master_api.delete(
                                scope,
                                parts[0],
                                expected_revision=expected_revision,
                                auth_context=auth,
                                activity_action=activity_action,
                            ),
                        )
                    return self._error(405, "P6_WBS_MASTER_METHOD_OR_PATH_UNSUPPORTED", "error.request.invalid")
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except WBSPersistenceError as exc:
                    if str(exc) == "REVISION_CONFLICT":
                        return self._error(409, _stable_error_code(exc, "REVISION_CONFLICT"), "error.revision.conflict")
                    if str(exc) == "WBS_NOT_FOUND":
                        return self._error(404, _stable_error_code(exc, "RESOURCE_NOT_FOUND"), "error.resource.not_found")
                    if str(exc) == "WBS_IN_USE":
                        return self._error(409, _stable_error_code(exc, "RESOURCE_IN_USE"), "error.resource.in_use")
                    if str(exc) == "WBS_REASSIGN_PARENT_REQUIRED":
                        return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")
                    return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")
                except (TypeError, KeyError):
                    return self._error(500, "INTERNAL_ERROR", "error.internal")
                except ProjectCheckoutConflict as exc:
                    return self._error(
                        409, exc.code, "error.project.checkout_conflict"
                    )
                except ValueError as exc:
                    return self._error(
                        400,
                        _stable_error_code(exc, "P6_WBS_MASTER_REQUEST_INVALID"),
                        "error.request.invalid",
                    )
            if path.startswith("/api/projects/") and "/p6/relationships" in path and self._p6_relationship_api is not None:
                prefix = "/p6/relationships"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_RELATIONSHIP_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                try:
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    if method == "GET" and not parts:
                        result = self._p6_relationship_api.list(scope, auth_context=auth)
                        return self._json(200, {"contract_version": P6_RELATIONSHIP_API_VERSION, "relationships": list(result)})
                    if (
                        method == "GET"
                        and len(parts) == 1
                        and parts[0] == "lag-calendar"
                        and self._p6_relationship_lag_api is not None
                    ):
                        # The whole override register in one read, so the Logic panel can
                        # show which relationships differ from Help's project-wide field
                        # without a request per row. A relationship literally named
                        # "lag-calendar" is unreachable here, the same reserved-segment
                        # rule every other p6 sub-route already relies on.
                        return self._json(200, {
                            "contract_version": P6_RELATIONSHIP_LAG_API_VERSION,
                            "assignments": list(
                                self._p6_relationship_lag_api.list(scope, auth_context=auth)
                            ),
                        })
                    if method == "DELETE" and len(parts) == 1 and parts[0]:
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("expected_revision required")
                        result = self._p6_relationship_api.delete(scope, parts[0], expected_revision=expected_revision, auth_context=auth)
                        return self._json(200, result)
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_relationship_api.get(scope, parts[0], auth_context=auth)
                        if result is None:
                            return self._error(404, "P6_RELATIONSHIP_NOT_FOUND", "error.p6.relationship.not_found")
                        return self._json(200, result)
                    if method == "POST" and not parts:
                        from ..relationship_master_repository import RelationshipMaster
                        from ..scheduling.relationships import RelationshipType
                        from ..scheduling.time_duration import DurationUnit
                        relationship = RelationshipMaster(
                            scope=scope,
                            relationship_id=payload.get("relationship_id", ""),
                            predecessor_id=payload.get("predecessor_id", ""),
                            successor_id=payload.get("successor_id", ""),
                            relationship_type=RelationshipType(payload.get("relationship_type", "FS")),
                            lag_value=Decimal(str(payload.get("lag_value", "0"))),
                            lag_unit=DurationUnit(payload.get("lag_unit", DurationUnit.WORKING_DAY.value)),
                        )
                        expected_revision = payload.get("expected_revision")
                        if expected_revision is not None and (isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 0):
                            raise ValueError("invalid expected_revision")
                        return self._json(200, self._p6_relationship_api.create(relationship, expected_revision=expected_revision, auth_context=auth))
                    if method == "PATCH" and len(parts) == 1 and parts[0]:
                        from ..relationship_master_repository import RelationshipMaster
                        from ..scheduling.relationships import RelationshipType
                        from ..scheduling.time_duration import DurationUnit
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("expected_revision required")
                        relationship = RelationshipMaster(
                            scope=scope,
                            relationship_id=parts[0],
                            predecessor_id=payload.get("predecessor_id", ""),
                            successor_id=payload.get("successor_id", ""),
                            relationship_type=RelationshipType(payload.get("relationship_type", "FS")),
                            lag_value=Decimal(str(payload.get("lag_value", "0"))),
                            lag_unit=DurationUnit(payload.get("lag_unit", DurationUnit.WORKING_DAY.value)),
                            record_revision=expected_revision,
                        )
                        return self._json(200, self._p6_relationship_api.update(relationship, expected_revision=expected_revision, auth_context=auth))
                    if len(parts) == 2 and parts[0] and parts[1] == "lag-calendar":
                        # SCH-003 — the per-relationship override of Help's
                        # "Calendar for scheduling Relationship Lag" field
                        # (engineering pages.txt:32043-32048, printed p. 78 of 187
                        # on the General tab of the Schedule Options dialog, and
                        # the same field's procedure and note at pages.txt:16179-
                        # 16188, printed p. 34 of 61). Help describes the
                        # project-wide selector only; the override grammar is the
                        # documented divergence and reuses Help's vocabulary.
                        if self._p6_relationship_lag_api is None:
                            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                        if method == "GET":
                            result = self._p6_relationship_lag_api.get(scope, parts[0], auth_context=auth)
                            return self._json(200, {
                                "contract_version": P6_RELATIONSHIP_LAG_API_VERSION,
                                "relationship_id": parts[0],
                                "assignment": result,
                            })
                        payload_keys = set(payload) - {
                            "contract_version", "option", "calendar_id",
                            "calendar_version", "expected_revision",
                        }
                        if payload_keys:
                            raise ValueError("unexpected lag-calendar field")
                        expected_revision = payload.get("expected_revision")
                        if method == "POST":
                            result = self._p6_relationship_lag_api.save(
                                scope,
                                parts[0],
                                payload.get("option"),
                                calendar_id=payload.get("calendar_id"),
                                calendar_version=payload.get("calendar_version"),
                                expected_revision=expected_revision,
                                auth_context=auth,
                            )
                            self._record_audit(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                actor_user_id=session.user_id,
                                action="relationship.lag_calendar",
                                entity_kind="relationship",
                                entity_id=parts[0],
                                detail={
                                    "relationship_id": parts[0],
                                    "option": result["assignment"]["option"],
                                    "calendar_id": result["assignment"]["calendar_id"] or "",
                                    "calendar_version": result["assignment"]["calendar_version"] or "",
                                    "record_revision": result["assignment"]["record_revision"],
                                },
                            )
                            return self._json(200, result)
                        if method == "DELETE":
                            if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                                raise ValueError("expected_revision required")
                            result = self._p6_relationship_lag_api.clear(
                                scope, parts[0], expected_revision=expected_revision, auth_context=auth
                            )
                            self._record_audit(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                actor_user_id=session.user_id,
                                action="relationship.lag_calendar.clear",
                                entity_kind="relationship",
                                entity_id=parts[0],
                                detail={
                                    "relationship_id": parts[0],
                                    "deleted": bool(result.get("deleted")),
                                },
                            )
                            return self._json(200, result)
                        return self._error(405, "P6_RELATIONSHIP_LAG_METHOD_UNSUPPORTED", "error.request.invalid")
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except RelationshipLagApiError as exc:
                    return self._relationship_lag_error(exc)
                except RelationshipPersistenceError as exc:
                    if method == "DELETE" and str(exc) == "RELATIONSHIP_NOT_FOUND":
                        return self._error(404, _stable_error_code(exc, "P6_RELATIONSHIP_NOT_FOUND"), "error.p6.relationship.not_found")
                    if method == "DELETE" and str(exc) == "REVISION_CONFLICT":
                        return self._error(409, _stable_error_code(exc, "REVISION_CONFLICT"), "error.revision.conflict")
                    return self._error(400, "P6_RELATIONSHIP_REQUEST_INVALID", "error.request.invalid")
                except ProjectCheckoutConflict as exc:
                    return self._error(
                        409, exc.code, "error.project.checkout_conflict"
                    )
                except (TypeError, ValueError, ArithmeticError):
                    return self._error(400, "P6_RELATIONSHIP_REQUEST_INVALID", "error.request.invalid")
            if path.startswith("/api/projects/") and "/p6/constraints" in path and self._p6_constraint_api is not None:
                prefix = "/p6/constraints"
                project_id = path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_CONSTRAINT_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                try:
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    if method == "GET" and not parts:
                        result = self._p6_constraint_api.list(scope, auth_context=auth)
                        return self._json(200, {"contract_version": P6_CONSTRAINT_API_VERSION, "constraints": list(result)})
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_constraint_api.get(scope, parts[0], auth_context=auth)
                        if result is None:
                            return self._error(404, "P6_CONSTRAINT_NOT_FOUND", "error.p6.constraint.not_found")
                        return self._json(200, result)
                    if method == "DELETE" and len(parts) == 1 and parts[0]:
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("expected_revision required")
                        result = self._p6_constraint_api.delete(scope, parts[0], expected_revision=expected_revision, auth_context=auth)
                        return self._json(200, result)
                    if method == "POST" and not parts:
                        from ..constraint_master_repository import ConstraintMaster
                        from ..scheduling.constraints import ConstraintType
                        constraint = ConstraintMaster(
                            scope=scope,
                            constraint_id=payload.get("constraint_id", ""),
                            activity_id=payload.get("activity_id", ""),
                            constraint_type=ConstraintType(payload.get("constraint_type", "")),
                            constraint_date=date.fromisoformat(str(payload.get("constraint_date", ""))),
                        )
                        expected_revision = payload.get("expected_revision")
                        if expected_revision is not None and (isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 0):
                            raise ValueError("invalid expected_revision")
                        return self._json(200, self._p6_constraint_api.create(constraint, expected_revision=expected_revision, auth_context=auth))
                    if method == "PATCH" and len(parts) == 1 and parts[0]:
                        from ..constraint_master_repository import ConstraintMaster
                        from ..scheduling.constraints import ConstraintType
                        expected_revision = payload.get("expected_revision")
                        if isinstance(expected_revision, bool) or not isinstance(expected_revision, int) or expected_revision < 1:
                            raise ValueError("expected_revision required")
                        constraint = ConstraintMaster(
                            scope=scope,
                            constraint_id=parts[0],
                            activity_id=payload.get("activity_id", ""),
                            constraint_type=ConstraintType(payload.get("constraint_type", "")),
                            constraint_date=date.fromisoformat(str(payload.get("constraint_date", ""))),
                            record_revision=expected_revision,
                        )
                        return self._json(200, self._p6_constraint_api.update(constraint, expected_revision=expected_revision, auth_context=auth))
                    return self._error(405, "P6_CONSTRAINT_METHOD_OR_PATH_UNSUPPORTED", "error.request.invalid")
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ConstraintPersistenceError as exc:
                    if str(exc) == "CONSTRAINT_NOT_FOUND":
                        return self._error(404, _stable_error_code(exc, "P6_CONSTRAINT_NOT_FOUND"), "error.p6.constraint.not_found")
                    if str(exc) == "REVISION_CONFLICT":
                        return self._error(409, _stable_error_code(exc, "REVISION_CONFLICT"), "error.revision.conflict")
                    return self._error(400, "P6_CONSTRAINT_REQUEST_INVALID", "error.request.invalid")
                except ProjectCheckoutConflict as exc:
                    return self._error(409, exc.code, "error.project.checkout_conflict")
                except (TypeError, ValueError, ArithmeticError):
                    return self._error(400, "P6_CONSTRAINT_REQUEST_INVALID", "error.request.invalid")
            if self._tracking_read_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and split.path.endswith(
                    "/tracking/read"
                ):
                    tracking_project_id = split.path[
                        len("/api/projects/"):-len("/tracking/read")
                    ].strip("/")
                    if tracking_project_id and "/" not in tracking_project_id:
                        if method != "GET":
                            return self._error(
                                400, "TRACKING_METHOD_NOT_ALLOWED", "error.request.invalid"
                            )
                        try:
                            context = self._api.open_project(
                                session_id, tracking_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(
                                    403,
                                    _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                                    "error.authorization.denied",
                                )
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }
                        request = TrackingRequest(
                            scale=str(query.get("scale") or "week"),
                            group_by=query.get("group_by") or None,
                            sort=str(query.get("sort") or "start"),
                            direction=str(query.get("direction") or "asc"),
                        )
                        try:
                            payload = self._tracking_read_api.read(
                                BackendScope(
                                    context.tenant_id,
                                    context.project_id,
                                    context.revision,
                                ),
                                auth_context=auth,
                                request=request,
                            )
                        except AuthorizationError as exc:
                            return self._error(
                                403,
                                _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                                "error.authorization.denied",
                            )
                        except TrackingReadModelError as exc:
                            code = str(exc)
                            if code == "TRACKING_SCHEDULE_NOT_PUBLISHED":
                                return self._error(
                                    409, code, "error.tracking.schedule.not_published"
                                )
                            if code == "TRACKING_SCHEDULE_HAS_NO_ACTIVITIES":
                                return self._error(
                                    409, code, "error.tracking.schedule.empty"
                                )
                            return self._error(400, code, "error.request.invalid")
                        return self._json(200, payload)

            if self._resource_explorer_api is not None:
                # The Resource Explorer pane of the Tracking Bottom Layout (Help Ch. 8,
                # printed p. 12 of 31). It is a separate read from /tracking/read
                # because it needs no published schedule: the window lists resource
                # and role elements from the dictionaries and the persisted
                # assignments, which exist before the first run.
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and split.path.endswith(
                    "/tracking/resource-explorer"
                ):
                    explorer_project_id = split.path[
                        len("/api/projects/"):-len("/tracking/resource-explorer")
                    ].strip("/")
                    if explorer_project_id and "/" not in explorer_project_id:
                        if method != "GET":
                            return self._error(
                                400,
                                "RESOURCE_EXPLORER_METHOD_NOT_ALLOWED",
                                "error.request.invalid",
                            )
                        try:
                            context = self._api.open_project(
                                session_id, explorer_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(
                                    403,
                                    _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                                    "error.authorization.denied",
                                )
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }
                        try:
                            payload = self._resource_explorer_api.read(
                                BackendScope(
                                    context.tenant_id,
                                    context.project_id,
                                    context.revision,
                                ),
                                auth_context=auth,
                                request=ResourceExplorerRequest.from_query(query),
                            )
                        except ResourceExplorerError as exc:
                            return self._error(400, exc.code, "error.request.invalid")
                        except AuthorizationError as exc:
                            return self._error(
                                403,
                                _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                                "error.authorization.denied",
                            )
                        return self._json(200, payload)

            if self._document_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/"):
                    rest = split.path[len("/api/projects/"):]
                    document_project_id, marker, document_rest = rest.partition("/documents")
                    if marker and document_project_id and (
                        document_rest == "" or document_rest.startswith("/")
                    ):
                        try:
                            context = self._api.open_project(
                                session_id, document_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        parts = [part for part in document_rest.strip("/").split("/") if part]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _document_deliverable_filter(raw):
                            # Help's Deliverable checkbox is a flag, so the register's
                            # filter is tri-state: an absent parameter is "no filter",
                            # not "show only non-deliverables".
                            if raw in (None, ""):
                                return None
                            if raw is True or raw == "true":
                                return True
                            if raw is False or raw == "false":
                                return False
                            raise ValueError("INVALID_DOCUMENT_DELIVERABLE_FILTER")

                        def _document_deliverable_field(payload):
                            # A JSON boolean only: "yes"/1/"true" would silently turn a
                            # record into a deliverable, and Help gives the checkbox no
                            # third state. Absent means unchecked, exactly as an absent
                            # linked_entity_refs means no links.
                            value = payload.get("deliverable", False)
                            if not isinstance(value, bool):
                                raise ValueError("INVALID_DOCUMENT_DELIVERABLE_FLAG")
                            return value

                        def _document_reply(result: dict[str, object]):
                            code = str(result.get("code", "DOCUMENT_REQUEST_INVALID"))
                            category = str(result.get("category", "validation"))
                            if code == "DOCUMENT_NOT_FOUND":
                                return self._error(
                                    404, code, "error.document.not_found"
                                )
                            if code == "DOCUMENT_CONTENT_NOT_FOUND":
                                return self._error(
                                    404, code, "error.document.content.not_found"
                                )
                            if code == "DOCUMENT_OCR_NOT_FOUND":
                                return self._error(
                                    404, code, "error.document.ocr.not_found"
                                )
                            if code == "DOCUMENT_OCR_NOT_RETRYABLE":
                                return self._error(
                                    409, code, "error.document.conflict"
                                )
                            if code == "DOCUMENT_RETENTION_NOT_FOUND":
                                return self._error(
                                    404, code, "error.document.not_found"
                                )
                            if code == "DOCUMENT_CONTENT_TOO_LARGE":
                                return self._error(
                                    413, code, "error.document.content.too_large"
                                )
                            if code in {
                                "DOCUMENT_CONTENT_TYPE_REJECTED",
                                "DOCUMENT_CONTENT_TYPE_MISMATCH",
                                "DOCUMENT_CONTENT_TYPE_UNRECOGNIZED",
                            }:
                                return self._error(
                                    415, code, "error.document.content.type_rejected"
                                )
                            if code in {
                                "DOCUMENT_CONTENT_HASH_MISMATCH",
                                "DOCUMENT_CONTENT_INTEGRITY_FAILED",
                            }:
                                return self._error(
                                    409, code, "error.document.content.integrity"
                                )
                            if code == "DOCUMENT_CONTENT_INFECTED":
                                return self._error(
                                    409, code, "error.document.content.infected"
                                )
                            if code == "DOCUMENT_CONTENT_QUARANTINED":
                                return self._error(
                                    409, code, "error.document.content.quarantined"
                                )
                            if code == "DOCUMENT_CONTENT_DISPOSED":
                                return self._error(
                                    409, code, "error.document.content.disposed"
                                )
                            if code in {
                                "DOCUMENT_RETENTION_REVISION_CONFLICT",
                                "DOCUMENT_RETENTION_LEGAL_HOLD",
                                "DOCUMENT_RETENTION_NOT_ELIGIBLE",
                                "DOCUMENT_CONTENT_ALREADY_DISPOSED",
                            }:
                                return self._error(
                                    409, code, "error.document.conflict"
                                )
                            if code in {
                                "DOCUMENT_SCAN_UNAVAILABLE",
                                "DOCUMENT_SCAN_FAILED",
                            }:
                                return self._error(
                                    503, code, "error.document.unavailable"
                                )
                            if category == "conflict":
                                return self._error(
                                    409, code, "error.document.conflict"
                                )
                            if category == "authorization":
                                return self._error(
                                    403, code, "error.authorization.denied"
                                )
                            if category == "persistence":
                                return self._error(
                                    503, code, "error.document.unavailable"
                                )
                            return self._error(400, code, "error.request.invalid")

                        def administration_invalid_document_types() -> frozenset[str]:
                            # ch. 12 printed p. 3 and ch. 14 printed p. 108 make the
                            # Options-tab list the set of types an upload "should not
                            # accept". A preferences read that is unavailable, or a
                            # stored list this field would not have accepted, blocks
                            # nothing: the shipped accept-list decides on its own, the
                            # same fail-soft shape as the General-tab duration above.
                            if self._administration_api is None:
                                return frozenset()
                            stored = self._administration_api.preferences(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                context=auth,
                            ).get("invalid_document_types", "")
                            return parse_invalid_document_types(stored) or frozenset()

                        is_content_upload = (
                            method == "POST"
                            and len(parts) == 2
                            and parts[1] == "content"
                        )
                        try:
                            if is_content_upload:
                                payload: dict[str, object] = dict(query)
                            else:
                                payload = (
                                    json.loads(body.decode("utf-8") or "{}") if body else {}
                                )
                                if not isinstance(payload, dict):
                                    raise ValueError("invalid payload")
                            if is_content_upload:
                                expected_raw = (
                                    query.get("expected_revision")
                                    or request_headers.get("X-Expected-Revision")
                                )
                                expected_value: int | None = None
                                if expected_raw not in (None, ""):
                                    if isinstance(expected_raw, bool):
                                        raise ValueError(
                                            "INVALID_EXPECTED_DOCUMENT_REVISION"
                                        )
                                    expected_value = int(expected_raw)
                                result = self._document_api.upload_content(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    document_id=parts[0],
                                    data=body,
                                    content_type=(
                                        request_headers.get("Content-Type", "")
                                        or str(query.get("content_type") or "")
                                    ),
                                    filename=(
                                        request_headers.get("X-File-Name")
                                        or query.get("filename")
                                    ),
                                    idempotency_key=(
                                        request_headers.get("Idempotency-Key")
                                        or str(query.get("idempotency_key") or "")
                                    ),
                                    expected_revision=expected_value,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    # Admin Preferences > Options > Document Security.
                                    invalid_extensions=(
                                        administration_invalid_document_types()
                                    ),
                                )
                                if "content" in result:
                                    return self._json(
                                        200 if result.get("idempotent_replay") else 201,
                                        result,
                                    )
                                return _document_reply(result)
                            if method == "GET" and not parts:
                                limit_raw = query.get("limit")
                                result = self._document_api.list(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    context=auth,
                                    resource_type=query.get("resource_type"),
                                    status=query.get("status"),
                                    search=query.get("search"),
                                    deliverable=_document_deliverable_filter(
                                        query.get("deliverable")
                                    ),
                                    limit=(
                                        int(limit_raw)
                                        if limit_raw not in {None, ""}
                                        else None
                                    ),
                                )
                                if "documents" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            if method == "POST" and not parts:
                                record = DocumentRecord(
                                    document_id=payload.get("document_id", ""),
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    resource_type=payload.get("resource_type", ""),
                                    title=payload.get("title", ""),
                                    status=payload.get("status", "draft"),
                                    storage_ref=payload.get("storage_ref", ""),
                                    content_hash=payload.get("content_hash", ""),
                                    linked_entity_refs=tuple(
                                        payload.get("linked_entity_refs") or ()
                                    ),
                                    deliverable=_document_deliverable_field(payload),
                                )
                                result = self._document_api.create(
                                    record,
                                    context=auth,
                                    idempotency_key=(
                                        request_headers.get("Idempotency-Key")
                                        or payload.get("idempotency_key")
                                        or ""
                                    ),
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                )
                                if "document_id" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            if method == "GET" and len(parts) == 3 and parts[1] == "content" and parts[2] == "versions":
                                result = self._document_api.list_content_versions(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    document_id=parts[0],
                                    context=auth,
                                )
                                if "versions" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            if (
                                len(parts) in {4, 5}
                                and parts[1] == "content"
                                and parts[3] == "ocr"
                            ):
                                try:
                                    ocr_version = int(parts[2])
                                except (TypeError, ValueError):
                                    return self._error(
                                        400,
                                        "INVALID_DOCUMENT_OCR_VERSION",
                                        "error.request.invalid",
                                    )
                                if method == "GET" and len(parts) == 4:
                                    result = self._document_api.read_ocr(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        document_id=parts[0],
                                        version=ocr_version,
                                        context=auth,
                                    )
                                elif method == "POST" and len(parts) == 4:
                                    result = self._document_api.request_ocr(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        document_id=parts[0],
                                        version=ocr_version,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                elif (
                                    method == "POST"
                                    and len(parts) == 5
                                    and parts[4] == "retry"
                                ):
                                    result = self._document_api.retry_ocr(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        document_id=parts[0],
                                        version=ocr_version,
                                        context=auth,
                                        occurred_at=now,
                                    )
                                else:
                                    return self._error(
                                        400,
                                        "DOCUMENT_REQUEST_INVALID",
                                        "error.request.invalid",
                                    )
                                if "ocr" in result:
                                    status = 200 if method == "GET" else 202
                                    return self._json(status, result)
                                return _document_reply(result)
                            if method == "GET" and len(parts) == 2 and parts[1] == "ocr":
                                result = self._document_api.list_ocr(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    document_id=parts[0],
                                    context=auth,
                                )
                                if "jobs" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            if len(parts) == 2 and parts[1] == "retention":
                                if method == "GET":
                                    result = self._document_api.read_retention(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        document_id=parts[0],
                                        context=auth,
                                        now=now,
                                    )
                                    if "retention" in result:
                                        return self._json(200, result)
                                    return _document_reply(result)
                                if method in {"PUT", "PATCH"}:
                                    retain_days = payload.get("retain_days")
                                    legal_hold = payload.get("legal_hold", False)
                                    expected = payload.get("expected_revision", 0)
                                    if isinstance(retain_days, bool) or isinstance(
                                        expected, bool
                                    ):
                                        raise ValueError(
                                            "INVALID_DOCUMENT_RETENTION_REVISION"
                                        )
                                    result = self._document_api.set_retention(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        document_id=parts[0],
                                        retain_days=int(retain_days),
                                        legal_hold=bool(legal_hold),
                                        reason=str(payload.get("reason") or ""),
                                        expected_revision=int(expected),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                    if "policy" in result:
                                        return self._json(200, result)
                                    return _document_reply(result)
                                return self._error(
                                    400,
                                    "DOCUMENT_REQUEST_INVALID",
                                    "error.request.invalid",
                                )
                            if (
                                method == "POST"
                                and len(parts) == 4
                                and parts[1] == "content"
                                and parts[3] == "dispose"
                            ):
                                try:
                                    dispose_version = int(parts[2])
                                except (TypeError, ValueError):
                                    return self._error(
                                        400,
                                        "INVALID_DOCUMENT_CONTENT_VERSION",
                                        "error.request.invalid",
                                    )
                                result = self._document_api.dispose_content(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    document_id=parts[0],
                                    version=dispose_version,
                                    confirm=str(payload.get("confirm") or ""),
                                    reason=str(payload.get("reason") or ""),
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                )
                                if "disposition" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            if method == "GET" and len(parts) >= 2 and parts[1] == "content":
                                content_version = None
                                if len(parts) == 3:
                                    content_version = int(parts[2])
                                elif len(parts) > 3:
                                    return self._error(
                                        400,
                                        "DOCUMENT_REQUEST_INVALID",
                                        "error.request.invalid",
                                    )
                                download = self._document_api.download_content(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    document_id=parts[0],
                                    context=auth,
                                    version=content_version,
                                )
                                if not isinstance(download, dict):
                                    headers = {
                                        "Content-Type": download.content_type,
                                        "Content-Disposition": content_disposition(
                                            download.filename
                                        ),
                                        "X-Content-SHA256": download.content_hash,
                                        "X-Document-Version": (
                                            ""
                                            if download.version is None
                                            else str(download.version)
                                        ),
                                    }
                                    return (200, headers, download.data)
                                return _document_reply(download)
                            if method == "GET" and len(parts) == 1:
                                result = self._document_api.read(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    document_id=parts[0],
                                    context=auth,
                                )
                                if "document_id" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            if method == "GET" and len(parts) == 2 and parts[1] == "history":
                                result = self._document_api.history(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    document_id=parts[0],
                                    context=auth,
                                )
                                if "events" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            if method in {"PUT", "PATCH"} and len(parts) == 1:
                                record = DocumentRecord(
                                    document_id=parts[0],
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    resource_type=payload.get("resource_type", ""),
                                    title=payload.get("title", ""),
                                    status=payload.get("status", ""),
                                    storage_ref=payload.get("storage_ref", ""),
                                    content_hash=payload.get("content_hash", ""),
                                    linked_entity_refs=tuple(
                                        payload.get("linked_entity_refs") or ()
                                    ),
                                    deliverable=_document_deliverable_field(payload),
                                )
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool):
                                    raise ValueError("INVALID_EXPECTED_DOCUMENT_REVISION")
                                result = self._document_api.update(
                                    record,
                                    expected_revision=int(expected)
                                    if expected is not None
                                    else 0,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                )
                                if "document_id" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            if method == "POST" and len(parts) == 2 and parts[1] == "status":
                                current = self._document_api.read(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    document_id=parts[0],
                                    context=auth,
                                )
                                if "document_id" not in current:
                                    return _document_reply(current)
                                record = DocumentRecord(
                                    document_id=parts[0],
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    resource_type=current["resource_type"],
                                    title=current["title"],
                                    status=payload.get("status", ""),
                                    storage_ref=current["storage_ref"],
                                    content_hash=current["content_hash"],
                                    linked_entity_refs=tuple(
                                        current.get("linked_entity_refs") or ()
                                    ),
                                    deliverable=bool(current.get("deliverable", False)),
                                )
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool):
                                    raise ValueError("INVALID_EXPECTED_DOCUMENT_REVISION")
                                result = self._document_api.transition_status(
                                    record,
                                    expected_revision=int(expected)
                                    if expected is not None
                                    else 0,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    reason=str(payload.get("reason") or ""),
                                )
                                if "document_id" in result:
                                    return self._json(200, result)
                                return _document_reply(result)
                            return self._error(
                                400, "DOCUMENT_REQUEST_INVALID", "error.request.invalid"
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "DOCUMENT_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._budget_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/budget/" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    budget_project_id, marker, budget_rest = rest.partition("/budget/")
                    if marker and budget_project_id:
                        try:
                            context = self._api.open_project(
                                session_id, budget_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        parts = [part for part in budget_rest.strip("/").split("/") if part]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _budget_reply(result: dict[str, object]):
                            if "code" not in result or "category" not in result:
                                return self._json(200, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            if category == "authorization":
                                return self._error(403, code, "error.authorization.denied")
                            if code.endswith("_NOT_FOUND"):
                                return self._error(404, code, "error.budget.not_found")
                            if category == "conflict":
                                return self._error(409, code, "error.budget.conflict")
                            return self._error(400, code, "error.request.invalid")

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "GET" and parts == ["lines"]:
                                return _budget_reply(self._budget_api.list_lines(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    context=auth,
                                    currency=query.get("currency"),
                                    cost_account_id=query.get("cost_account_id"),
                                    search=query.get("search"),
                                ))
                            if method == "POST" and parts == ["lines"]:
                                return _budget_reply(self._budget_api.create_line(
                                    BudgetLine(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        budget_line_id=str(payload.get("budget_line_id", "")),
                                        description=str(payload.get("description", "")),
                                        currency=str(payload.get("currency", "")),
                                        original_amount=parse_budget_amount(
                                            payload.get("original_amount"),
                                            code="INVALID_BUDGET_ORIGINAL_AMOUNT",
                                        ),
                                        cost_account_id=payload.get("cost_account_id"),
                                        period_id=payload.get("period_id"),
                                    ),
                                    idempotency_key=(
                                        request_headers.get("Idempotency-Key")
                                        or payload.get("idempotency_key")
                                        or ""
                                    ),
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                ))
                            if method == "GET" and len(parts) == 2 and parts[0] == "lines":
                                return _budget_reply(self._budget_api.read_line(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    budget_line_id=parts[1],
                                    context=auth,
                                ))
                            if method in {"PUT", "PATCH"} and len(parts) == 2 and parts[0] == "lines":
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    raise ValueError("INVALID_EXPECTED_BUDGET_REVISION")
                                return _budget_reply(self._budget_api.update_line(
                                    BudgetLine(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        budget_line_id=parts[1],
                                        description=str(payload.get("description", "")),
                                        currency=str(payload.get("currency", "")),
                                        original_amount=parse_budget_amount(
                                            payload.get("original_amount"),
                                            code="INVALID_BUDGET_ORIGINAL_AMOUNT",
                                        ),
                                        cost_account_id=payload.get("cost_account_id"),
                                        period_id=payload.get("period_id"),
                                    ),
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    audit_reason=str(payload.get("reason") or ""),
                                ))
                            if (
                                method == "GET"
                                and len(parts) == 3
                                and parts[0] == "lines"
                                and parts[2] == "changes"
                            ):
                                return _budget_reply(self._budget_api.list_changes(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    budget_line_id=parts[1],
                                    context=auth,
                                ))
                            if (
                                method == "POST"
                                and len(parts) == 3
                                and parts[0] == "lines"
                                and parts[2] == "changes"
                            ):
                                return _budget_reply(self._budget_api.create_change(
                                    BudgetChange(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        budget_line_id=parts[1],
                                        change_id=str(payload.get("change_id", "")),
                                        amount=parse_budget_amount(
                                            payload.get("amount"),
                                            code="INVALID_BUDGET_CHANGE_AMOUNT",
                                        ),
                                        reason=str(payload.get("reason", "")),
                                        status=str(payload.get("status", "pending")),
                                    ),
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                ))
                            if (
                                method == "GET"
                                and len(parts) == 3
                                and parts[0] == "lines"
                                and parts[2] == "history"
                            ):
                                return _budget_reply(self._budget_api.line_history(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    budget_line_id=parts[1],
                                    context=auth,
                                ))
                            if (
                                method == "POST"
                                and len(parts) == 3
                                and parts[0] == "changes"
                                and parts[2] == "status"
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    raise ValueError("INVALID_EXPECTED_BUDGET_REVISION")
                                return _budget_reply(self._budget_api.transition_change(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    change_id=parts[1],
                                    status=str(payload.get("status", "")),
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    reason=str(payload.get("reason") or ""),
                                ))
                            if method == "GET" and parts == ["funding"]:
                                return _budget_reply(self._budget_api.list_funding(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    context=auth,
                                ))
                            if method == "POST" and parts == ["funding"]:
                                return _budget_reply(self._budget_api.create_funding(
                                    FundingSource(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        funding_id=str(payload.get("funding_id", "")),
                                        name=str(payload.get("name", "")),
                                        source_type=str(payload.get("source_type", "")),
                                        currency=str(payload.get("currency", "")),
                                        amount=parse_budget_amount(
                                            payload.get("amount"),
                                            code="INVALID_BUDGET_FUNDING_AMOUNT",
                                        ),
                                        period_id=payload.get("period_id"),
                                    ),
                                    idempotency_key=(
                                        request_headers.get("Idempotency-Key")
                                        or payload.get("idempotency_key")
                                        or ""
                                    ),
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                ))
                            if method in {"PUT", "PATCH"} and len(parts) == 2 and parts[0] == "funding":
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    raise ValueError("INVALID_EXPECTED_BUDGET_REVISION")
                                return _budget_reply(self._budget_api.update_funding(
                                    FundingSource(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        funding_id=parts[1],
                                        name=str(payload.get("name", "")),
                                        source_type=str(payload.get("source_type", "")),
                                        currency=str(payload.get("currency", "")),
                                        amount=parse_budget_amount(
                                            payload.get("amount"),
                                            code="INVALID_BUDGET_FUNDING_AMOUNT",
                                        ),
                                        period_id=payload.get("period_id"),
                                    ),
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    audit_reason=str(payload.get("reason") or ""),
                                ))
                            if parts == ["spending-plan"] and method in {"GET", "PUT"}:
                                # The Spending Plan tab is dated from the project start date, so
                                # the window is read from the project record rather than sent by
                                # the client: "The date range spans three months before a project
                                # starts to four years after the project start date."
                                try:
                                    spending_start = self._api.get_project(
                                        session_id, context.project_id, now=now
                                    ).start_date
                                except ProjectLifecycleError as exc:
                                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                        return self._error(
                                            403,
                                            _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                                            "error.authorization.denied",
                                        )
                                    raise
                                spending_currency = query.get("currency") or str(
                                    payload.get("currency", "")
                                )
                                if method == "GET":
                                    return _budget_reply(self._budget_api.spending_plan(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                        project_start_date=spending_start,
                                        currency=spending_currency,
                                    ))
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    raise ValueError("INVALID_EXPECTED_BUDGET_REVISION")
                                return _budget_reply(self._budget_api.put_spending(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    currency=spending_currency,
                                    month=str(payload.get("month", "")),
                                    spending_amount=payload.get("spending_amount"),
                                    benefit_amount=payload.get("benefit_amount"),
                                    expected_revision=expected,
                                    project_start_date=spending_start,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    reason=str(payload.get("reason") or ""),
                                ))
                            if (
                                method == "GET"
                                and len(parts) == 4
                                and parts[0] == "spending-plan"
                                and parts[3] == "history"
                            ):
                                return _budget_reply(self._budget_api.spending_history(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    currency=parts[1],
                                    month=parts[2],
                                    context=auth,
                                ))
                            if method == "GET" and parts == ["summary"]:
                                return _budget_reply(self._budget_api.summary(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    context=auth,
                                ))
                            return self._error(
                                400, "BUDGET_REQUEST_INVALID", "error.request.invalid"
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "BUDGET_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._cost_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/cost/" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    cost_project_id, marker, cost_rest = rest.partition("/cost/")
                    if marker and cost_project_id:
                        try:
                            context = self._api.open_project(
                                session_id, cost_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        parts = [part for part in cost_rest.strip("/").split("/") if part]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _cost_default_account() -> str:
                            # Help counts "activities or projects" when it decides whether the account is
                            # in use (:13975-13976), and the project side of that is the default cost
                            # account pointer, which lives on the project record and not in the cost
                            # register. Read lazily so a plain list call does not pay for it.
                            try:
                                return str(
                                    self._api.get_project(
                                        session_id, cost_project_id, now=now
                                    ).default_cost_account_id
                                    or ""
                                )
                            except ProjectLifecycleError:
                                return ""

                        def _cost_reply(result: dict[str, object]):
                            if "code" not in result or "category" not in result:
                                return self._json(200, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            if category == "authorization":
                                return self._error(403, code, "error.authorization.denied")
                            if code.endswith("_NOT_FOUND"):
                                return self._error(404, code, "error.cost.not_found")
                            if category == "conflict":
                                return self._error(409, code, "error.cost.conflict")
                            return self._error(400, code, "error.request.invalid")

                        def _expense_from_payload(expense_id: str) -> Expense:
                            def optional_amount(key: str):
                                value = payload.get(key)
                                if value in (None, ""):
                                    return None
                                return parse_cost_amount(value, code="INVALID_EXPENSE_AMOUNT")

                            return Expense(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                expense_id=expense_id,
                                name=str(payload.get("name", "")),
                                category=str(payload.get("category", "")),
                                currency=str(payload.get("currency", "")),
                                activity_id=payload.get("activity_id") or None,
                                wbs_id=payload.get("wbs_id") or None,
                                cost_account_id=payload.get("cost_account_id") or None,
                                expense_date=payload.get("expense_date") or None,
                                accrual_type=payload.get("accrual_type") or None,
                                planned_amount=optional_amount("planned_amount"),
                                actual_amount=optional_amount("actual_amount"),
                                remaining_amount=optional_amount("remaining_amount"),
                                note=payload.get("note") or None,
                                vendor=payload.get("vendor") or None,
                                auto_compute_actuals=bool(
                                    payload.get("auto_compute_actuals", False)
                                ),
                            )

                        def _account_from_payload(account_id: str) -> CostAccount:
                            return CostAccount(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                account_id=account_id,
                                name=str(payload.get("name", "")),
                                parent_account_id=payload.get("parent_account_id") or None,
                                description=payload.get("description") or None,
                                is_default=bool(payload.get("is_default", False)),
                            )

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "GET" and parts == ["accounts"]:
                                return _cost_reply(self._cost_api.list_accounts(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    context=auth,
                                ))
                            if method == "POST" and parts == ["accounts"]:
                                return _cost_reply(self._cost_api.create_account(
                                    _account_from_payload(
                                        str(payload.get("account_id", ""))
                                    ),
                                    idempotency_key=(
                                        request_headers.get("Idempotency-Key")
                                        or payload.get("idempotency_key")
                                        or ""
                                    ),
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                ))
                            if method == "GET" and len(parts) == 2 and parts[0] == "accounts":
                                return _cost_reply(self._cost_api.read_account(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    account_id=parts[1],
                                    context=auth,
                                ))
                            if method in {"PUT", "PATCH"} and len(parts) == 2 and parts[0] == "accounts":
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    raise ValueError("INVALID_EXPECTED_COST_REVISION")
                                return _cost_reply(self._cost_api.update_account(
                                    _account_from_payload(parts[1]),
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                ))
                            if method == "DELETE" and len(parts) == 2 and parts[0] == "accounts":
                                expected = payload.get("expected_revision") or query.get(
                                    "expected_revision"
                                )
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    if isinstance(expected, str) and expected.isdigit():
                                        expected = int(expected)
                                    else:
                                        raise ValueError("INVALID_EXPECTED_COST_REVISION")
                                return _cost_reply(self._cost_api.delete_account(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    account_id=parts[1],
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    reason=str(payload.get("reason") or ""),
                                    project_default_account_id=_cost_default_account(),
                                ))
                            if (
                                method == "GET"
                                and len(parts) == 3
                                and parts[0] == "accounts"
                                and parts[2] == "usage"
                            ):
                                # What Help's "Cost Account in Use" dialog has to show before it can
                                # offer either of its two buttons (:13975-13980).
                                return _cost_reply(self._cost_api.account_usage(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    account_id=parts[1],
                                    context=auth,
                                    project_default_account_id=_cost_default_account(),
                                ))
                            if (
                                method == "POST"
                                and len(parts) == 3
                                and parts[0] == "accounts"
                                and parts[2] == "merge"
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    raise ValueError("INVALID_EXPECTED_COST_REVISION")
                                return _cost_reply(self._cost_api.merge_account(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    account_id=parts[1],
                                    replacement_account_id=str(
                                        payload.get("replacement_account_id", "")
                                    ),
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    reason=str(payload.get("reason") or ""),
                                    project_default_account_id=_cost_default_account(),
                                ))
                            if (
                                method == "GET"
                                and len(parts) == 3
                                and parts[0] == "accounts"
                                and parts[2] == "history"
                            ):
                                return _cost_reply(self._cost_api.account_history(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    account_id=parts[1],
                                    context=auth,
                                ))
                            if (
                                method == "POST"
                                and len(parts) == 3
                                and parts[0] == "accounts"
                                and parts[2] == "default"
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    raise ValueError("INVALID_EXPECTED_COST_REVISION")
                                return _cost_reply(self._cost_api.set_default_account(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    account_id=parts[1],
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                ))
                            if (
                                method == "POST"
                                and len(parts) == 3
                                and parts[0] == "accounts"
                                and parts[2] == "copy"
                            ):
                                return _cost_reply(self._cost_api.copy_account(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    source_account_id=parts[1],
                                    account_id=str(payload.get("account_id", "")),
                                    name=str(payload.get("name", "")),
                                    idempotency_key=(
                                        request_headers.get("Idempotency-Key")
                                        or payload.get("idempotency_key")
                                        or ""
                                    ),
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                ))
                            if method == "GET" and parts == ["expenses"]:
                                return _cost_reply(self._cost_api.list_expenses(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    context=auth,
                                    category=query.get("category"),
                                    cost_account_id=query.get("cost_account_id"),
                                    activity_id=query.get("activity_id"),
                                    search=query.get("search"),
                                ))
                            if method == "POST" and parts == ["expenses"]:
                                return _cost_reply(self._cost_api.create_expense(
                                    _expense_from_payload(
                                        str(payload.get("expense_id", ""))
                                    ),
                                    idempotency_key=(
                                        request_headers.get("Idempotency-Key")
                                        or payload.get("idempotency_key")
                                        or ""
                                    ),
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    # Help applies the project's default cost account to new expenses
                                    # (:14019-14020), so the pointer is read at the insert, not stored on
                                    # the row.
                                    project_default_account_id=_cost_default_account(),
                                ))
                            if method == "GET" and len(parts) == 2 and parts[0] == "expenses":
                                return _cost_reply(self._cost_api.read_expense(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    expense_id=parts[1],
                                    context=auth,
                                ))
                            if method in {"PUT", "PATCH"} and len(parts) == 2 and parts[0] == "expenses":
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    raise ValueError("INVALID_EXPECTED_COST_REVISION")
                                return _cost_reply(self._cost_api.update_expense(
                                    _expense_from_payload(parts[1]),
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                ))
                            if method == "DELETE" and len(parts) == 2 and parts[0] == "expenses":
                                expected = payload.get("expected_revision") or query.get(
                                    "expected_revision"
                                )
                                if isinstance(expected, bool) or not isinstance(expected, int):
                                    if isinstance(expected, str) and expected.isdigit():
                                        expected = int(expected)
                                    else:
                                        raise ValueError("INVALID_EXPECTED_COST_REVISION")
                                return _cost_reply(self._cost_api.delete_expense(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    expense_id=parts[1],
                                    expected_revision=expected,
                                    context=auth,
                                    actor_id=session.user_id,
                                    occurred_at=now,
                                    reason=str(payload.get("reason") or ""),
                                ))
                            if (
                                method == "GET"
                                and len(parts) == 3
                                and parts[0] == "expenses"
                                and parts[2] == "history"
                            ):
                                return _cost_reply(self._cost_api.expense_history(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    expense_id=parts[1],
                                    context=auth,
                                ))
                            if method == "GET" and parts == ["summary"]:
                                return _cost_reply(self._cost_api.summary(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    context=auth,
                                ))
                            return self._error(
                                400, "COST_REQUEST_INVALID", "error.request.invalid"
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "COST_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._threshold_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/thresholds" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    threshold_project_id, marker, threshold_suffix = rest.partition(
                        "/thresholds"
                    )
                    if (
                        marker
                        and threshold_project_id
                        and (not threshold_suffix or threshold_suffix.startswith("/"))
                    ):
                        try:
                            context = self._api.open_project(
                                session_id, threshold_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        parts = [
                            part
                            for part in threshold_suffix.strip("/").split("/")
                            if part
                        ]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _threshold_reply(result: dict[str, object]):
                            if "code" not in result or "category" not in result:
                                return self._json(200, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            if category == "authorization":
                                return self._error(403, code, "error.authorization.denied")
                            if code.endswith("_NOT_FOUND"):
                                return self._error(
                                    404, code, "error.threshold.not_found"
                                )
                            if category == "conflict":
                                return self._error(409, code, "error.threshold.conflict")
                            return self._error(400, code, "error.request.invalid")

                        def _threshold_from_payload(threshold_id: str) -> Threshold:
                            def number(key: str, *, allow_negative: bool = False):
                                value = payload.get(key)
                                if value in (None, ""):
                                    return None
                                return parse_threshold_number(
                                    value,
                                    code="INVALID_THRESHOLD_NUMBER",
                                    allow_negative=allow_negative,
                                )

                            body_id = payload.get("threshold_id")
                            if body_id not in (None, "") and str(body_id) != threshold_id:
                                raise ValueError("THRESHOLD_ID_MISMATCH")
                            currency = payload.get("currency")
                            return Threshold(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                threshold_id=threshold_id,
                                name=str(payload.get("name", "")),
                                monitoring_subject=str(
                                    payload.get("monitoring_subject", "")
                                ),
                                parameter=str(payload.get("parameter", "")),
                                currency=(
                                    None
                                    if currency in (None, "")
                                    else str(currency)
                                ),
                                lower_threshold=number(
                                    "lower_threshold", allow_negative=True
                                ),
                                upper_threshold=number(
                                    "upper_threshold", allow_negative=True
                                ),
                                warning_level=number("warning_level"),
                                issue_level=number("issue_level"),
                                responsible_manager=(
                                    payload.get("responsible_manager") or None
                                ),
                                status=str(payload.get("status") or "active"),
                            )

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "GET" and not parts:
                                return _threshold_reply(
                                    self._threshold_api.list_thresholds(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                        monitoring_subject=query.get(
                                            "monitoring_subject"
                                        ),
                                        parameter=query.get("parameter"),
                                        status=query.get("status"),
                                        search=query.get("search"),
                                    )
                                )
                            if method == "POST" and not parts:
                                return _threshold_reply(
                                    self._threshold_api.create_threshold(
                                        _threshold_from_payload(
                                            str(payload.get("threshold_id", ""))
                                        ),
                                        idempotency_key=(
                                            request_headers.get("Idempotency-Key")
                                            or payload.get("idempotency_key")
                                            or ""
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "GET" and len(parts) == 1:
                                return _threshold_reply(
                                    self._threshold_api.read_threshold(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        threshold_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if method in {"PUT", "PATCH"} and len(parts) == 1:
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_EXPECTED_THRESHOLD_REVISION")
                                return _threshold_reply(
                                    self._threshold_api.update_threshold(
                                        _threshold_from_payload(parts[0]),
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "DELETE" and len(parts) == 1:
                                expected = payload.get(
                                    "expected_revision"
                                ) or query.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    if isinstance(expected, str) and expected.isdigit():
                                        expected = int(expected)
                                    else:
                                        raise ValueError("INVALID_EXPECTED_THRESHOLD_REVISION")
                                return _threshold_reply(
                                    self._threshold_api.delete_threshold(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        threshold_id=parts[0],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                        reason=str(payload.get("reason") or ""),
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 2
                                and parts[1] == "history"
                            ):
                                return _threshold_reply(
                                    self._threshold_api.threshold_history(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        threshold_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if method == "GET" and len(parts) == 2 and parts[1] == "runs":
                                return _threshold_reply(
                                    self._threshold_api.runs(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        threshold_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if (
                                method == "POST"
                                and len(parts) == 2
                                and parts[1] == "monitor"
                            ):
                                return _threshold_reply(
                                    self._threshold_api.monitor(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        project_revision=context.revision,
                                        threshold_id=parts[0],
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            return self._error(
                                400, "THRESHOLD_REQUEST_INVALID", "error.request.invalid"
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "THRESHOLD_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._risk_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/risks" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    risk_project_id, marker, risk_suffix = rest.partition("/risks")
                    if (
                        marker
                        and risk_project_id
                        and (not risk_suffix or risk_suffix.startswith("/"))
                    ):
                        try:
                            context = self._api.open_project(
                                session_id, risk_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        parts = [
                            part for part in risk_suffix.strip("/").split("/") if part
                        ]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _risk_reply(result: dict[str, object]):
                            if "code" not in result or "category" not in result:
                                return self._json(200, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            if category == "authorization":
                                return self._error(403, code, "error.authorization.denied")
                            if code.endswith("_NOT_FOUND"):
                                return self._error(404, code, "error.risk.not_found")
                            if category == "conflict":
                                return self._error(409, code, "error.risk.conflict")
                            return self._error(400, code, "error.request.invalid")

                        def _risk_from_payload(risk_id: str) -> Risk:
                            body_id = payload.get("risk_id")
                            if body_id not in (None, "") and str(body_id) != risk_id:
                                raise ValueError("RISK_ID_MISMATCH")
                            return Risk(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                risk_id=risk_id,
                                title=str(payload.get("title", "")),
                                description=str(payload.get("description") or ""),
                                category=str(payload.get("category", "")),
                                status=str(payload.get("status") or "open"),
                                probability=payload.get("probability"),
                                impact=payload.get("impact"),
                                response_strategy=str(
                                    payload.get("response_strategy", "")
                                ),
                                owner=str(payload.get("owner", "")),
                                date_identified=str(payload.get("date_identified", "")),
                                response_owner=payload.get("response_owner") or None,
                                response_due_date=payload.get("response_due_date") or None,
                                responsible_manager=(
                                    payload.get("responsible_manager") or None
                                ),
                                closure_note=payload.get("closure_note") or None,
                            )

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "GET" and not parts:
                                return _risk_reply(
                                    self._risk_api.list_risks(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                        category=query.get("category"),
                                        status=query.get("status"),
                                        response_strategy=query.get("response_strategy"),
                                        exposure=query.get("exposure"),
                                        search=query.get("search"),
                                    )
                                )
                            if method == "POST" and not parts:
                                return _risk_reply(
                                    self._risk_api.create_risk(
                                        _risk_from_payload(
                                            str(payload.get("risk_id", ""))
                                        ),
                                        idempotency_key=(
                                            request_headers.get("Idempotency-Key")
                                            or payload.get("idempotency_key")
                                            or ""
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "GET" and len(parts) == 1:
                                return _risk_reply(
                                    self._risk_api.read_risk(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        risk_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if method in {"PUT", "PATCH"} and len(parts) == 1:
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_EXPECTED_RISK_REVISION")
                                return _risk_reply(
                                    self._risk_api.update_risk(
                                        _risk_from_payload(parts[0]),
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                        reason=str(payload.get("reason") or ""),
                                    )
                                )
                            if method == "DELETE" and len(parts) == 1:
                                expected = payload.get(
                                    "expected_revision"
                                ) or query.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    if isinstance(expected, str) and expected.isdigit():
                                        expected = int(expected)
                                    else:
                                        raise ValueError("INVALID_EXPECTED_RISK_REVISION")
                                return _risk_reply(
                                    self._risk_api.delete_risk(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        risk_id=parts[0],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                        reason=str(payload.get("reason") or ""),
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 2
                                and parts[1] == "history"
                            ):
                                return _risk_reply(
                                    self._risk_api.risk_history(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        risk_id=parts[0],
                                        context=auth,
                                    )
                                )
                            return self._error(
                                400, "RISK_REQUEST_INVALID", "error.request.invalid"
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "RISK_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._report_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/reports" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    report_project_id, marker, report_suffix = rest.partition("/reports")
                    if (
                        marker
                        and report_project_id
                        and (not report_suffix or report_suffix.startswith("/"))
                    ):
                        try:
                            context = self._api.open_project(
                                session_id, report_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        parts = [
                            part
                            for part in report_suffix.strip("/").split("/")
                            if part
                        ]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _report_reply(result: dict[str, object]):
                            if "code" not in result or "category" not in result:
                                return self._json(200, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            if category == "authorization":
                                return self._error(403, code, "error.authorization.denied")
                            if code.endswith("_NOT_FOUND"):
                                return self._error(404, code, "error.report.not_found")
                            if category == "conflict":
                                return self._error(409, code, "error.report.conflict")
                            return self._error(400, code, "error.request.invalid")

                        def _report_from_payload(report_id: str) -> ReportDefinition:
                            body_id = payload.get("report_id")
                            if body_id not in (None, "") and str(body_id) != report_id:
                                raise ValueError("REPORT_ID_MISMATCH")
                            raw_columns = payload.get("columns")
                            if not isinstance(raw_columns, list):
                                raise ValueError("REPORT_COLUMNS_REQUIRED")
                            columns = tuple(str(column) for column in raw_columns)
                            subject = str(payload.get("subject", ""))
                            return ReportDefinition(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                report_id=report_id,
                                name=str(payload.get("name", "")),
                                description=str(payload.get("description") or ""),
                                subject=subject,
                                columns=columns,
                                parameters=bindings_from_payload(
                                    subject, payload.get("parameters")
                                ),
                            )

                        def _schedule_from_payload(
                            report_id: str, schedule_id: str
                        ) -> ReportSchedule:
                            raw_parameters = payload.get("parameters")
                            if raw_parameters is None:
                                parameters: tuple[tuple[str, str], ...] = ()
                            else:
                                if not isinstance(raw_parameters, dict):
                                    raise ReportScheduleError(
                                        "INVALID_REPORT_SCHEDULE_PARAMETERS"
                                    )
                                pairs: list[tuple[str, str]] = []
                                for key, value in raw_parameters.items():
                                    if isinstance(value, bool):
                                        text = "true" if value else "false"
                                    elif isinstance(value, (str, int, float)):
                                        text = str(value)
                                    else:
                                        raise ReportScheduleError(
                                            "INVALID_REPORT_SCHEDULE_PARAMETERS"
                                        )
                                    pairs.append((str(key), text))
                                parameters = tuple(pairs)
                            return ReportSchedule(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                report_id=report_id,
                                schedule_id=schedule_id,
                                cadence=str(payload.get("cadence", "")),
                                run_time=str(payload.get("run_time", "")),
                                timezone=str(payload.get("timezone") or "UTC"),
                                project_revision=payload.get(
                                    "project_revision", context.revision
                                ),
                                export_format=str(
                                    payload.get("export_format") or "csv"
                                ),
                                locale=str(payload.get("locale") or "en"),
                                weekday=payload.get("weekday"),
                                day_of_month=payload.get("day_of_month"),
                                parameters=parameters,
                                enabled=payload.get("enabled", True),
                            )

                        def _group_from_payload(group_id: str) -> ReportGroup:
                            body_id = payload.get("group_id")
                            if body_id not in (None, "") and str(body_id) != group_id:
                                raise ValueError("REPORT_GROUP_ID_MISMATCH")
                            raw_parent = payload.get("parent_id")
                            parent_id = (
                                None if raw_parent in (None, "") else str(raw_parent)
                            )
                            raw_position = payload.get("position", 0)
                            if isinstance(raw_position, bool) or not isinstance(
                                raw_position, int
                            ):
                                raise ValueError("REPORT_GROUP_POSITION_INVALID")
                            return ReportGroup(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                group_id=group_id,
                                name=str(payload.get("name", "")),
                                parent_id=parent_id,
                                position=raw_position,
                            )

                        def _batch_from_payload(batch_id: str) -> ReportBatch:
                            body_id = payload.get("batch_id")
                            if body_id not in (None, "") and str(body_id) != batch_id:
                                raise ValueError("REPORT_BATCH_ID_MISMATCH")
                            raw_members = payload.get("report_ids")
                            if not isinstance(raw_members, list):
                                raise ValueError("REPORT_BATCH_MEMBERS_REQUIRED")
                            return ReportBatch(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                batch_id=batch_id,
                                name=str(payload.get("name", "")),
                                report_ids=tuple(
                                    str(member) for member in raw_members
                                ),
                            )

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "GET" and parts == ["catalogue"]:
                                return self._json(200, self._report_api.catalogue())
                            if method == "GET" and not parts:
                                return _report_reply(
                                    self._report_api.list_definitions(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                        subject=query.get("subject"),
                                        search=query.get("search"),
                                    )
                                )
                            if method == "POST" and not parts:
                                return _report_reply(
                                    self._report_api.create_definition(
                                        _report_from_payload(
                                            str(payload.get("report_id", ""))
                                        ),
                                        idempotency_key=(
                                            request_headers.get("Idempotency-Key")
                                            or payload.get("idempotency_key")
                                            or ""
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            # -- report groups/batches: list + create must be
                            # matched before the single-part report-id handlers --
                            if method == "GET" and parts == ["groups"]:
                                return _report_reply(
                                    self._report_api.list_groups(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if method == "POST" and parts == ["groups"]:
                                return _report_reply(
                                    self._report_api.create_group(
                                        _group_from_payload(
                                            str(payload.get("group_id", ""))
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "GET" and parts == ["batches"]:
                                return _report_reply(
                                    self._report_api.list_batches(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if method == "POST" and parts == ["batches"]:
                                return _report_reply(
                                    self._report_api.create_batch(
                                        _batch_from_payload(
                                            str(payload.get("batch_id", ""))
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "GET" and len(parts) == 1:
                                return _report_reply(
                                    self._report_api.read_definition(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if method in {"PUT", "PATCH"} and len(parts) == 1:
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_EXPECTED_REPORT_REVISION")
                                return _report_reply(
                                    self._report_api.update_definition(
                                        _report_from_payload(parts[0]),
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                        reason=str(payload.get("reason") or ""),
                                    )
                                )
                            if method == "DELETE" and len(parts) == 1:
                                expected = payload.get(
                                    "expected_revision"
                                ) or query.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    if isinstance(expected, str) and expected.isdigit():
                                        expected = int(expected)
                                    else:
                                        raise ValueError("INVALID_EXPECTED_REPORT_REVISION")
                                return _report_reply(
                                    self._report_api.delete_definition(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                        reason=str(payload.get("reason") or ""),
                                    )
                                )
                            if method == "POST" and len(parts) == 2 and parts[1] == "run":
                                parameters: dict[str, object] | None = None
                                if body:
                                    run_payload = json.loads(
                                        body.decode("utf-8") or "{}"
                                    )
                                    if not isinstance(run_payload, dict):
                                        raise ValueError("REPORT_REQUEST_INVALID")
                                    raw_parameters = run_payload.get("parameters")
                                    if raw_parameters is not None:
                                        if not isinstance(raw_parameters, dict):
                                            raise ValueError(
                                                "REPORT_PARAMETERS_INVALID"
                                            )
                                        parameters = raw_parameters
                                return _report_reply(
                                    self._report_api.run_report(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        project_revision=context.revision,
                                        report_id=parts[0],
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                        parameters=parameters,
                                    )
                                )
                            if method == "GET" and len(parts) == 2 and parts[1] == "runs":
                                return _report_reply(
                                    self._report_api.list_runs(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 3
                                and parts[1] == "runs"
                            ):
                                return _report_reply(
                                    self._report_api.read_run(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        run_id=parts[2],
                                        context=auth,
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 4
                                and parts[1] == "runs"
                                and parts[3] == "export"
                            ):
                                export_format = query.get("format") or "csv"
                                locale = query.get("locale") or "en"
                                document = self._report_api.export_run(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    report_id=parts[0],
                                    run_id=parts[2],
                                    export_format=export_format,
                                    context=auth,
                                    locale=locale,
                                )
                                if isinstance(document, dict):
                                    return _report_reply(document)
                                headers = {
                                    "Content-Type": document.content_type,
                                    "Content-Disposition": content_disposition(
                                        document.filename
                                    ),
                                    "X-Content-SHA256": document.content_sha256,
                                    "X-Report-Run": document.run_id,
                                }
                                return (200, headers, document.data)
                            if (
                                method == "GET"
                                and len(parts) == 2
                                and parts[1] == "history"
                            ):
                                return _report_reply(
                                    self._report_api.definition_history(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 2
                                and parts[1] == "schedules"
                            ):
                                return _report_reply(
                                    self._report_api.list_schedules(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if (
                                method == "POST"
                                and len(parts) == 2
                                and parts[1] == "schedules"
                            ):
                                raw_schedule_id = payload.get("schedule_id")
                                if (
                                    not isinstance(raw_schedule_id, str)
                                    or not raw_schedule_id.strip()
                                ):
                                    raise ReportScheduleError(
                                        "INVALID_REPORT_SCHEDULE_ID"
                                    )
                                return _report_reply(
                                    self._report_api.create_schedule(
                                        _schedule_from_payload(
                                            parts[0], raw_schedule_id.strip()
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 3
                                and parts[1] == "schedules"
                            ):
                                return _report_reply(
                                    self._report_api.read_schedule(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        schedule_id=parts[2],
                                        context=auth,
                                    )
                                )
                            if (
                                method in {"PUT", "PATCH"}
                                and len(parts) == 3
                                and parts[1] == "schedules"
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError(
                                        "INVALID_EXPECTED_REPORT_SCHEDULE_REVISION"
                                    )
                                return _report_reply(
                                    self._report_api.update_schedule(
                                        _schedule_from_payload(parts[0], parts[2]),
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method == "DELETE"
                                and len(parts) == 3
                                and parts[1] == "schedules"
                            ):
                                expected = payload.get(
                                    "expected_revision"
                                ) or query.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    if isinstance(expected, str) and expected.isdigit():
                                        expected = int(expected)
                                    else:
                                        raise ValueError(
                                            "INVALID_EXPECTED_REPORT_SCHEDULE_REVISION"
                                        )
                                return _report_reply(
                                    self._report_api.delete_schedule(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        schedule_id=parts[2],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 4
                                and parts[1] == "schedules"
                                and parts[3] == "history"
                            ):
                                return _report_reply(
                                    self._report_api.schedule_history(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        report_id=parts[0],
                                        schedule_id=parts[2],
                                        context=auth,
                                    )
                                )
                            # -- report groups (detail routes) --
                            if method == "GET" and len(parts) == 2 and parts[0] == "groups":
                                return _report_reply(
                                    self._report_api.read_group(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        group_id=parts[1],
                                        context=auth,
                                    )
                                )
                            if (
                                method in {"PUT", "PATCH"}
                                and len(parts) == 2
                                and parts[0] == "groups"
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError(
                                        "INVALID_EXPECTED_REPORT_GROUP_REVISION"
                                    )
                                return _report_reply(
                                    self._report_api.update_group(
                                        _group_from_payload(parts[1]),
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method == "DELETE"
                                and len(parts) == 2
                                and parts[0] == "groups"
                            ):
                                expected = payload.get(
                                    "expected_revision"
                                ) or query.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    if isinstance(expected, str) and expected.isdigit():
                                        expected = int(expected)
                                    else:
                                        raise ValueError(
                                            "INVALID_EXPECTED_REPORT_GROUP_REVISION"
                                        )
                                return _report_reply(
                                    self._report_api.delete_group(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        group_id=parts[1],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            # -- report batches (detail routes) --
                            if (
                                method == "GET"
                                and len(parts) == 2
                                and parts[0] == "batches"
                            ):
                                return _report_reply(
                                    self._report_api.read_batch(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        batch_id=parts[1],
                                        context=auth,
                                    )
                                )
                            if (
                                method in {"PUT", "PATCH"}
                                and len(parts) == 2
                                and parts[0] == "batches"
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError(
                                        "INVALID_EXPECTED_REPORT_BATCH_REVISION"
                                    )
                                return _report_reply(
                                    self._report_api.update_batch(
                                        _batch_from_payload(parts[1]),
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method == "DELETE"
                                and len(parts) == 2
                                and parts[0] == "batches"
                            ):
                                expected = payload.get(
                                    "expected_revision"
                                ) or query.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    if isinstance(expected, str) and expected.isdigit():
                                        expected = int(expected)
                                    else:
                                        raise ValueError(
                                            "INVALID_EXPECTED_REPORT_BATCH_REVISION"
                                        )
                                return _report_reply(
                                    self._report_api.delete_batch(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        batch_id=parts[1],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method == "POST"
                                and len(parts) == 3
                                and parts[0] == "batches"
                                and parts[2] == "run"
                            ):
                                return _report_reply(
                                    self._report_api.run_batch(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        project_revision=context.revision,
                                        batch_id=parts[1],
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            return self._error(
                                400, "REPORT_REQUEST_INVALID", "error.request.invalid"
                            )
                        except ReportParameterError as exc:
                            return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "REPORT_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._closeout_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/closeout" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    closeout_project_id, marker, closeout_suffix = rest.partition(
                        "/closeout"
                    )
                    if (
                        marker
                        and closeout_project_id
                        and (not closeout_suffix or closeout_suffix.startswith("/"))
                    ):
                        try:
                            context = self._api.open_project(
                                session_id, closeout_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        parts = [
                            part
                            for part in closeout_suffix.strip("/").split("/")
                            if part
                        ]

                        def _closeout_reply(result: dict[str, object]):
                            if "code" not in result or "category" not in result:
                                return self._json(200, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            if category == "authorization":
                                return self._error(403, code, "error.authorization.denied")
                            if category == "conflict":
                                return self._error(409, code, "error.project.closeout.conflict")
                            return self._error(400, code, "error.request.invalid")

                        def _closeout_expected_revision() -> int:
                            value = payload.get("expected_revision")
                            if (
                                isinstance(value, bool)
                                or not isinstance(value, int)
                                or value < 0
                            ):
                                raise ValueError("INVALID_CLOSEOUT_REVISION")
                            return value

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "GET" and not parts:
                                return _closeout_reply(
                                    self._closeout_api.read(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if method == "GET" and parts == ["history"]:
                                return _closeout_reply(
                                    self._closeout_api.history(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if method == "POST" and parts == ["close"]:
                                return _closeout_reply(
                                    self._closeout_api.close(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        project_revision=context.revision,
                                        expected_revision=(
                                            _closeout_expected_revision()
                                        ),
                                        note=str(payload.get("note") or ""),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "POST" and parts == ["reopen"]:
                                return _closeout_reply(
                                    self._closeout_api.reopen(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        project_revision=context.revision,
                                        expected_revision=(
                                            _closeout_expected_revision()
                                        ),
                                        note=str(payload.get("note") or ""),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            return self._error(
                                400,
                                "CLOSEOUT_REQUEST_INVALID",
                                "error.request.invalid",
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400,
                                "CLOSEOUT_REQUEST_INVALID",
                                "error.request.invalid",
                            )
            if self._administration_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/administration" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    admin_project_id, marker, admin_suffix = rest.partition("/administration")
                    if (
                        marker
                        and admin_project_id
                        and (not admin_suffix or admin_suffix.startswith("/"))
                    ):
                        try:
                            context = self._api.open_project(
                                session_id, admin_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        parts = [
                            part
                            for part in admin_suffix.strip("/").split("/")
                            if part
                        ]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _admin_reply(result: dict[str, object]):
                            if "code" not in result or "category" not in result:
                                return self._json(200, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            # A refusal that names the offending rows (a missing
                            # prerequisite, a profile still assigned to users)
                            # carries them so the dialog can say what to fix.
                            specifics = result.get("detail")
                            detail = specifics if isinstance(specifics, dict) else None
                            if category == "authorization":
                                return self._error(
                                    403,
                                    code,
                                    "error.authorization.denied",
                                    detail,
                                )
                            if code.endswith("_NOT_FOUND"):
                                return self._error(404, code, "error.admin.not_found", detail)
                            if category == "conflict":
                                return self._error(409, code, "error.admin.conflict", detail)
                            return self._error(400, code, "error.request.invalid", detail)

                        def _admin_flag(
                            payload_values: dict[str, object],
                            query_values: dict[str, str],
                            body_key: str,
                            query_key: str,
                        ) -> bool:
                            """Read a confirm flag from either the body or query."""
                            value: object = payload_values.get(body_key)
                            if value is None:
                                value = query_values.get(query_key)
                            if isinstance(value, str):
                                return value.strip().lower() in {
                                    "1",
                                    "true",
                                    "yes",
                                    "on",
                                }
                            return bool(value)

                        def _entry_from_payload(
                            dictionary_code: str, entry_id: str, revision: int = 1
                        ) -> DictionaryEntry:
                            parent = payload.get("parent_entry_id")
                            attributes = payload.get("attributes")
                            return DictionaryEntry(
                                tenant_id=context.tenant_id,
                                project_id=context.project_id,
                                dictionary_code=dictionary_code,
                                entry_id=entry_id,
                                label=str(payload.get("label", "")),
                                sequence=payload.get("sequence", 0),
                                is_active=payload.get("is_active", True),
                                revision=revision,
                                parent_entry_id=(
                                    None
                                    if parent is None or str(parent).strip() == ""
                                    else str(parent)
                                ),
                                attributes=(
                                    dict(attributes)
                                    if isinstance(attributes, dict)
                                    else {}
                                ),
                            )

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "GET" and parts == ["permission-matrix"]:
                                return self._json(
                                    200, self._administration_api.permission_matrix()
                                )
                            # Security profiles (Administration Guide G57530-01
                            # Chapter 8, PDF pp. 58-78): the editable privilege
                            # matrix behind Admin > Security Profiles.
                            if method == "GET" and parts == ["privileges"]:
                                return _admin_reply(
                                    self._administration_api.privilege_catalogue(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                        scope=str(query.get("scope", "global")),
                                    )
                                )
                            if method == "GET" and parts == ["security", "effective"]:
                                return _admin_reply(
                                    self._administration_api.effective_security(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if parts[:1] == ["security-profiles"]:
                                if len(parts) == 1:
                                    if method == "GET":
                                        return _admin_reply(
                                            self._administration_api.security_profiles_view(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                scope=str(query.get("scope", "global")),
                                            )
                                        )
                                    if method == "POST":
                                        grants = payload.get("privileges", [])
                                        if not isinstance(grants, list) or any(
                                            not isinstance(item, str) for item in grants
                                        ):
                                            raise ValueError("INVALID_PRIVILEGE_LIST")
                                        return _admin_reply(
                                            self._administration_api.create_security_profile(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                scope=str(payload.get("scope", "global")),
                                                name=str(payload.get("name", "")),
                                                privileges=[str(g) for g in grants],
                                                is_default=bool(
                                                    payload.get("is_default", False)
                                                ),
                                            )
                                        )
                                elif len(parts) == 2:
                                    profile_id = parts[1]
                                    if method in {"PUT", "PATCH"}:
                                        expected = payload.get("expected_revision")
                                        if isinstance(expected, bool) or not isinstance(
                                            expected, int
                                        ):
                                            raise ValueError("INVALID_ADMIN_REVISION")
                                        grants = payload.get("privileges")
                                        if grants is not None and (
                                            not isinstance(grants, list)
                                            or any(
                                                not isinstance(item, str)
                                                for item in grants
                                            )
                                        ):
                                            raise ValueError("INVALID_PRIVILEGE_LIST")
                                        is_default = payload.get("is_default")
                                        if is_default is not None and not isinstance(
                                            is_default, bool
                                        ):
                                            raise ValueError("INVALID_DEFAULT_FLAG")
                                        return _admin_reply(
                                            self._administration_api.update_security_profile(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                profile_id=profile_id,
                                                expected_revision=expected,
                                                name=(
                                                    str(payload["name"])
                                                    if "name" in payload
                                                    else None
                                                ),
                                                privileges=(
                                                    [str(g) for g in grants]
                                                    if grants is not None
                                                    else None
                                                ),
                                                is_default=is_default,
                                            )
                                        )
                                    if method == "DELETE":
                                        return _admin_reply(
                                            self._administration_api.delete_security_profile(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                profile_id=profile_id,
                                            )
                                        )
                            # Users (Administration Guide G57530-01 Chapter 8, PDF
                            # pp. 58-78): the Admin > Users window, its General /
                            # Contact / Global Access / Project Access / Module
                            # Access tabs, the Password button and the Count dialog.
                            if parts[:1] == ["users"]:
                                def _body_list(key: str) -> list[str]:
                                    value = payload.get(key, [])
                                    if not isinstance(value, list) or any(
                                        not isinstance(item, str) for item in value
                                    ):
                                        raise ValueError(f"INVALID_{key.upper()}")
                                    return [str(item) for item in value]

                                if len(parts) == 1:
                                    if method == "GET":
                                        return _admin_reply(
                                            self._administration_api.users_view(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                query=str(query.get("q", "")),
                                                status=str(query.get("status", "")),
                                                module_key=str(query.get("module", "")),
                                            )
                                        )
                                    if method == "POST":
                                        # The password in the body is carried
                                        # straight to the store, which hashes it; it
                                        # is never echoed back or logged.
                                        return _admin_reply(
                                            self._administration_api.create_user(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                payload={
                                                    **payload,
                                                    "modules": _body_list("modules"),
                                                },
                                            )
                                        )
                                elif len(parts) == 2:
                                    user_id = parts[1]
                                    if method in {"PUT", "PATCH"}:
                                        return _admin_reply(
                                            self._administration_api.update_user(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=user_id,
                                                payload=payload,
                                            )
                                        )
                                    if method == "DELETE":
                                        return _admin_reply(
                                            self._administration_api.delete_user(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=user_id,
                                            )
                                        )
                                elif len(parts) == 3 and parts[2] == "project-access":
                                    if method == "GET":
                                        # The Project Access tab itself (G57530-01
                                        # pp. 59, 75, 77): one row per OBS element
                                        # with its project profile, the projects that
                                        # element governs, and the elements still free
                                        # for the Assign button.
                                        return _admin_reply(
                                            self._administration_api.user_project_access(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=parts[1],
                                            )
                                        )
                                    if method in {"PUT", "PATCH", "POST"}:
                                        # The same tab's Assign and Remove buttons
                                        # (G57530-01 pp. 75-78). Until now the tab was
                                        # read-only in the product: nothing over HTTP
                                        # wrote the membership row that chapter 10 makes
                                        # the project-access gate, so granting a project
                                        # to an account took a direct store call from the
                                        # harness. The row names the project, not an
                                        # organization, which is what lets a user manage
                                        # their own Engineering projects.
                                        return _admin_reply(
                                            self._administration_api.assign_user_project(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=parts[1],
                                                target_project_id=str(
                                                    payload.get("project_id", "")
                                                ),
                                                remove=bool(payload.get("remove", False)),
                                            )
                                        )
                                    if method == "DELETE":
                                        return _admin_reply(
                                            self._administration_api.assign_user_project(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=parts[1],
                                                target_project_id=str(
                                                    payload.get("project_id", "")
                                                ),
                                                remove=True,
                                            )
                                        )
                                elif len(parts) == 3 and parts[2] == "free-forms":
                                    # Admin > Users for a Free User account: the form
                                    # selection that is the whole of its access. It is
                                    # deliberately not the Project Access tab - the
                                    # decision says completing a form does not make
                                    # anyone a team member - and it is written here, in
                                    # the backend, so the client never decides which
                                    # forms an account may open.
                                    if method == "GET":
                                        return _admin_reply(
                                            self._administration_api.user_free_forms(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=parts[1],
                                            )
                                        )
                                    if method in {"PUT", "PATCH", "POST"}:
                                        return _admin_reply(
                                            self._administration_api.set_user_free_forms(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=parts[1],
                                                template_ids=_body_list("template_ids"),
                                                target_project_id=str(
                                                    payload.get("project_id", "")
                                                ),
                                            )
                                        )
                                elif len(parts) == 3 and parts[2] == "password":
                                    if method in {"PUT", "PATCH"}:
                                        return _admin_reply(
                                            self._administration_api.set_user_password(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=parts[1],
                                                password=str(payload.get("password", "")),
                                                # G57535-02 p. 495: the Password dialog
                                                # types the credential twice, so the
                                                # second entry rides with the first.
                                                password_confirm=password_confirm_field(
                                                    payload
                                                ),
                                            )
                                        )
                                elif len(parts) == 3 and parts[2] == "modules":
                                    if method in {"PUT", "PATCH"}:
                                        return _admin_reply(
                                            self._administration_api.set_user_modules(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=parts[1],
                                                modules=_body_list("modules"),
                                            )
                                        )
                                elif len(parts) == 3 and parts[2] == "profiles":
                                    if method in {"PUT", "PATCH"}:
                                        return _admin_reply(
                                            self._administration_api.assign_user_profile(
                                                tenant_id=context.tenant_id,
                                                project_id=context.project_id,
                                                context=auth,
                                                user_id=parts[1],
                                                scope=str(payload.get("scope", "global")),
                                                profile_id=str(
                                                    payload.get("profile_id", "")
                                                ),
                                                assignment_project_id=str(
                                                    payload.get("project_id", "")
                                                ),
                                                # G57530-01 pp. 60, 77: the Project
                                                # Access row is keyed on the OBS
                                                # element/responsible manager the tab
                                                # picks, so the payload names it.
                                                obs_id=str(payload.get("obs_id", "")),
                                                remove=bool(payload.get("remove", False)),
                                            )
                                        )
                            if method == "GET" and parts == ["preferences"]:
                                return _admin_reply(
                                    self._administration_api.preferences(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if method in {"PUT", "PATCH"} and parts == ["preferences"]:
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_ADMIN_REVISION")
                                # A key the body never mentions comes from a dialog
                                # without that control, so it keeps the stored value
                                # instead of wiping it: "Enable Password Policy"
                                # (G57530-01 p. 59), the view currency (§6 p. 52),
                                # and the three General-tab fields (G57535-02 ch. 12
                                # p. 5) all follow that rule.
                                current = self._administration_api.preferences(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    context=auth,
                                )

                                def _kept(key: str, fallback: object) -> object:
                                    if key in payload:
                                        return payload[key]
                                    return current.get(key, fallback)

                                def _stored_summarize_periods() -> SummarizePeriods:
                                    """The section the row holds, as the base a payload merges into.

                                    Ch. 14 printed p. 108 puts the four controls in one section of
                                    one tab, so a payload that names one of them is the dialog
                                    having changed one control, and the other three belong to the
                                    administrator's stored row. ``SummarizePeriods.merged`` takes
                                    that row as its base; the shipped defaults would rewrite a
                                    mark the dialog never touched.
                                    """

                                    raw = current.get("summarize_periods")
                                    if not isinstance(raw, Mapping):
                                        return SummarizePeriods.defaults()
                                    try:
                                        return SummarizePeriods.from_payload(raw)
                                    except P6SummarizePeriodError:
                                        return SummarizePeriods.defaults()

                                def _stored_earned_value() -> EarnedValueDefaults:
                                    """The tab as the row holds it, as the base a payload merges into.

                                    Ch. 14 printed p. 57 puts the three sections in one tab of one
                                    dialog, so a payload that names one of them is the administrator
                                    having changed one control and the other two belong to the stored
                                    row. Merging over the shipped defaults instead would rewrite a
                                    technique the dialog never touched.
                                    """

                                    raw = current.get("earned_value")
                                    if not isinstance(raw, Mapping):
                                        return EarnedValueDefaults.defaults()
                                    try:
                                        return EarnedValueDefaults.from_payload(raw)
                                    except P6EarnedValueDefaultsError:
                                        return EarnedValueDefaults.defaults()

                                preferences = AdministrationPreferences(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    currency=str(payload.get("currency", "")),
                                    unit_of_measure=str(
                                        payload.get("unit_of_measure", "")
                                    ),
                                    date_display=str(payload.get("date_display", "")),
                                    decimal_places=payload.get("decimal_places"),
                                    fiscal_year_start_month=payload.get(
                                        "fiscal_year_start_month"
                                    ),
                                    wbs_category_name=str(
                                        payload.get("wbs_category_name", "")
                                    )
                                    or "Project Phase",
                                    password_policy_enabled=bool(
                                        # ch.14 printed p.72: "The Enable password policy
                                        # checkbox is marked by default", so a body from a
                                        # dialog that has no such control keeps the marked
                                        # state rather than relaxing the rule.
                                        _kept("password_policy_enabled", True)
                                    ),
                                    # §6 view currency; an empty choice means the
                                    # base currency, which is the shipped default.
                                    view_currency=(
                                        str(payload["view_currency"]).strip().upper()
                                        if "view_currency" in payload
                                        else str(
                                            current.get("view_currency", "")
                                        ).strip().upper()
                                    ),
                                    # General tab, ch. 12 p. 5: "/" splits the
                                    # category from the number in an ID, the week
                                    # start applies to every calendar, and the
                                    # duration only seeds activities added later.
                                    code_separator=str(
                                        _kept("code_separator", "")
                                    ).strip(),
                                    week_start_day=str(
                                        _kept("week_start_day", "")
                                    ).strip().lower(),
                                    default_activity_duration=str(
                                        _kept("default_activity_duration", "")
                                    ).strip().lower(),
                                    # Options tab, ch. 12 p. 3: the list is typed
                                    # comma-separated, so the stored text keeps its
                                    # commas and only loses the surrounding space.
                                    invalid_document_types=str(
                                        _kept("invalid_document_types", "")
                                    ).strip(),
                                    # The Exception Site List of the same tab (ch. 12
                                    # printed p. 4, ch. 14 printed p. 62) is a list of
                                    # rows, not a string, so the kept value is passed
                                    # through as it is: either the tab's own
                                    # [{"template", "is_launchable"}] payload or the list
                                    # this dialog read on GET. validate() refuses a
                                    # template that breaks a printed rule.
                                    exception_sites=_kept("exception_sites", []),
                                    id_lengths=IdLengths.merged(
                                        IdLengths.defaults(), _kept("id_lengths", {})
                                    ),
                                    data_limits=DataLimits.merged(
                                        DataLimits.defaults(), _kept("data_limits", {})
                                    ),
                                    time_periods=TimePeriods.merged(
                                        TimePeriods.defaults(), _kept("time_periods", {})
                                    ),
                                    # Options tab, "Select summarization periods" section (ch. 11
                                    # printed p. 9 of 31, ch. 14 printed p. 108 of 187). A dialog
                                    # that sends no such key keeps the stored section; a dialog
                                    # that sends one field keeps the others, which is the rule the
                                    # three tabs above it already follow. Both boxes cleared is a
                                    # storable state, not a refusal: ch. 11 printed p. 10 describes
                                    # arriving there by clearing a marked box.
                                    summarize_periods=SummarizePeriods.merged(
                                        _stored_summarize_periods(),
                                        _kept("summarize_periods", {}),
                                    ),
                                    # Earned Value tab, ch. 12 printed p. 7 of 49 and ch. 14 printed
                                    # p. 57 of 187. A body that names no section keeps the stored tab;
                                    # one that names a technique keeps the other two; a technique that
                                    # has no PF field cannot arrive with a factor, which is what
                                    # ``EarnedValueDefaults.merged`` refuses on the way in.
                                    earned_value=EarnedValueDefaults.merged(
                                        _stored_earned_value(),
                                        _kept("earned_value", {}),
                                    ),
                                    # Options tab, Online Help section. ch. 14 printed p. 108
                                    # gives the URL a shipped value ("populated with the version
                                    # hosted by Oracle, http://docs.oracle.com/cd/E63417_01_01/
                                    # client_help/"), so a body from a dialog with no such field
                                    # keeps the stored one and, before any row exists, the
                                    # printed default. An empty string is kept as the empty
                                    # string: ch. 12 printed p. 8 makes removing the URL the way
                                    # "to disable the Online Help option from the Help menu for
                                    # all users", so blank is a decision, not a gap.
                                    online_help_url=str(
                                        _kept("online_help_url", ONLINE_HELP_DEFAULT_URL)
                                    ).strip(),
                                    # "The Always launch Online Help for the F1 shortcut key
                                    # and context-sensitive help option is not selected by
                                    # default" (ch. 14 printed p. 108), so the fallback is
                                    # unmarked. validate() refuses the one combination the
                                    # dialog cannot show: marked checkbox, blank URL.
                                    online_help_f1_enabled=bool(
                                        _kept("online_help_f1_enabled", False)
                                    ),
                                    # Industry tab (ch. 12 printed p. 9, ch. 14 printed
                                    # p. 91): one of the four printed keys. A body from a
                                    # dialog with no Industry control keeps the stored
                                    # choice; before any choice was made the fallback is
                                    # the empty string, because neither page prints a
                                    # starting industry.
                                    industry_type=str(
                                        _kept("industry_type", "")
                                    ).strip(),
                                    revision=expected,
                                )
                                return _admin_reply(
                                    self._administration_api.update_preferences(
                                        preferences,
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            # ------------------------------------------------ the application-wide row
                            # G57535-02 ch. 12 printed p. 3 of 49, the paragraph that opens the whole tab
                            # family and prints again on G57530-01 §4 administration chunk 36 (its own
                            # footer "Page 1 of 7"): "Your organization can define a series of
                            # application-wide parameters and values that apply to all projects." CUBI keys
                            # the dialog on (tenant, project), so the application-wide row is the reserved
                            # scope key of administration_scope - one more row of the same table, reached
                            # through the session's own project path because the path's project is what
                            # authorizes the call, not what owns the row. Writing it costs the same pair a
                            # project-row save costs: project.admin in the session's project, then the
                            # global "Edit Admin Preferences" privilege.
                            if (
                                method == "GET"
                                and parts == ["application-preferences"]
                            ):
                                return _admin_reply(
                                    self._administration_api.application_preferences(
                                        tenant_id=context.tenant_id,
                                        context=auth,
                                    )
                                )
                            if method in {"PUT", "PATCH"} and parts == [
                                "application-preferences"
                            ]:
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_ADMIN_REVISION")
                                return _admin_reply(
                                    self._administration_api.update_application_preferences(
                                        tenant_id=context.tenant_id,
                                        changes=payload,
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            # ------------------------------------------------ the Exception Site List
                            # ch. 12 printed p. 4 ("Click the Exception Site List tab",
                            # "Click Add and enter the website", "Mark the checkbox next to a
                            # website to make it clickable by users") and ch. 14 printed p. 62
                            # (the tab's four controls). The tab edits one list, so it gets the
                            # route family that list needs: read the rows with the revision the
                            # write is guarded on, replace the rows through the same
                            # preferences write that already keeps ``exception_sites``, and
                            # answer "may this site be launched" from the server's own
                            # ``site_decision`` so no record surface re-implements the printed
                            # matching rule in the browser.
                            if (
                                method == "GET"
                                and parts == ["preferences", "exception-sites"]
                            ):
                                return _admin_reply(
                                    self._administration_api.exception_sites(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if (
                                method in {"PUT", "PATCH"}
                                and parts == ["preferences", "exception-sites"]
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_ADMIN_REVISION")
                                if "sites" not in payload or payload["sites"] is None:
                                    # An absent list is not an empty one. The tab always
                                    # sends its rows, so a body that names no list is a
                                    # caller that has not read the tab; refusing it keeps the
                                    # stored rows instead of wiping them, which is the same
                                    # keep rule _kept applies to the whole-body write above.
                                    raise ValueError("MISSING_SITE_LIST")
                                return _admin_reply(
                                    self._administration_api.set_exception_sites(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        sites=payload["sites"],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method in {"GET", "POST"}
                                and parts
                                == ["preferences", "exception-sites", "launchable"]
                            ):
                                # A record surface shows one website at a time (the
                                # double-click) and a grid shows many (the Notebook topics),
                                # so both shapes are answered here: ?url= for one, a
                                # {"urls": [...]} document for a batch.
                                wanted: list[str] = []
                                if method == "GET":
                                    # Read raw, not through ``query``: a stored template
                                    # may legitimately hold ``%20`` (p. 4), and the percent
                                    # form has to arrive as the administrator typed it.
                                    single = _raw_query_value(split.query, "url")
                                    if single is None:
                                        raise ValueError("MISSING_SITE_URL")
                                    wanted = [single]
                                else:
                                    raw = payload.get("urls")
                                    if isinstance(raw, str):
                                        raw = [raw]
                                    if not isinstance(raw, (list, tuple)):
                                        raise ValueError("INVALID_SITE_URL_LIST")
                                    wanted = [str(item) for item in raw]
                                if len(wanted) > 200:
                                    # A grid never shows more than this at once; the cap is
                                    # the request guard the rest of this dialog uses, not a
                                    # rule the printed pages state.
                                    raise ValueError("SITE_URL_LIST_TOO_LONG")
                                return _admin_reply(
                                    self._administration_api.site_launchability(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        urls=tuple(wanted),
                                        context=auth,
                                    )
                                )
                            # G57530-01 §6 (printed pp. 52-53): Admin, Currencies
                            # holds the one base currency plus its view
                            # currencies. The base row is reconfigured in place,
                            # so a save may also rename it.
                            def _currency_from_body(currency_id: str) -> AdminCurrency:
                                rate = payload.get("exchange_rate", "")
                                return AdminCurrency(
                                    tenant_id=context.tenant_id,
                                    project_id=context.project_id,
                                    currency_id=str(
                                        payload.get("currency_id", currency_id)
                                    ).strip().upper(),
                                    name=str(payload.get("name", "")),
                                    symbol=str(payload.get("symbol", "")),
                                    exchange_rate=Decimal(str(rate).strip() or "0"),
                                    is_base=bool(payload.get("is_base", False)),
                                    decimal_separator=str(
                                        payload.get("decimal_separator", ".")
                                    ),
                                    thousands_separator=str(
                                        payload.get("thousands_separator", ",")
                                    ),
                                    decimal_places=payload.get("decimal_places", 2),
                                    negative_format=str(
                                        payload.get("negative_format", "minus")
                                    ),
                                    revision=1,
                                )

                            if method == "GET" and parts == ["currencies"]:
                                return _admin_reply(
                                    self._administration_api.currencies(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if (
                                method == "GET"
                                and parts == ["currencies", "convert"]
                            ):
                                return _admin_reply(
                                    self._administration_api.convert_amount(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        amount=str(query.get("amount", "")),
                                        context=auth,
                                    )
                                )
                            if method == "POST" and parts == ["currencies"]:
                                idempotency_key = (
                                    request_headers.get("Idempotency-Key")
                                    or payload.get("idempotency_key")
                                    or ""
                                )
                                return _admin_reply(
                                    self._administration_api.create_currency(
                                        _currency_from_body(""),
                                        idempotency_key=str(idempotency_key),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method in {"PUT", "PATCH"}
                                and len(parts) == 2
                                and parts[0] == "currencies"
                                and parts[1] != "convert"
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_ADMIN_REVISION")
                                return _admin_reply(
                                    self._administration_api.update_currency(
                                        _currency_from_body(parts[1]),
                                        current_currency_id=parts[1],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method == "DELETE"
                                and len(parts) == 2
                                and parts[0] == "currencies"
                            ):
                                expected = payload.get("expected_revision")
                                if expected is None:
                                    expected = query.get("expected_revision")
                                if isinstance(expected, str):
                                    expected = int(expected) if expected.isdigit() else -1
                                return _admin_reply(
                                    self._administration_api.delete_currency(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        currency_id=parts[1],
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method in {"PUT", "PATCH"}
                                and parts == ["preferences", "view-currency"]
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_ADMIN_REVISION")
                                return _admin_reply(
                                    self._administration_api.set_view_currency(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        currency_id=str(
                                            payload.get("currency_id", "")
                                        ),
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            # ------------------------------------------------ consent
                            # Admin, Admin Preferences, Consent Notice tab and the
                            # Status of User Acceptance tab above it (G57535-02 ch.12
                            # printed pp.2-3, ch.14 printed pp.38, 112, 168).
                            if method == "GET" and parts == ["consent", "notices"]:
                                return _admin_reply(
                                    self._administration_api.consent_notices(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if method == "GET" and parts == ["consent", "status"]:
                                return _admin_reply(
                                    self._administration_api.consent_status(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        consent_type=str(
                                            query.get("consent_type", "")
                                        ),
                                        context=auth,
                                    )
                                )
                            if method == "GET" and parts == ["consent", "acceptance"]:
                                return _admin_reply(
                                    self._administration_api.consent_acceptance_grid(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        consent_type=str(
                                            query.get("consent_type", "")
                                        ),
                                        context=auth,
                                    )
                                )
                            if (
                                method in {"PUT", "PATCH"}
                                and len(parts) == 2
                                and parts[0] == "consent"
                            ):
                                expected = payload.get("expected_revision")
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_ADMIN_REVISION")
                                return _admin_reply(
                                    self._administration_api.save_consent_notice(
                                        ConsentNotice(
                                            tenant_id=context.tenant_id,
                                            project_id=context.project_id,
                                            consent_type=parts[1],
                                            message=str(payload.get("message", "")),
                                            is_enabled=bool(
                                                payload.get("is_enabled", False)
                                            ),
                                            revision=expected,
                                        ),
                                        expected_revision=expected,
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "POST" and parts == ["consent", "answer"]:
                                return _admin_reply(
                                    self._administration_api.record_consent_answer(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        consent_type=str(
                                            payload.get("consent_type", "")
                                        ),
                                        decision=str(payload.get("decision", "")),
                                        context=auth,
                                        occurred_at=now,
                                    )
                                )
                            if (
                                method == "POST"
                                and parts == ["consent", "forget-all"]
                            ):
                                api = self._administration_api
                                return _admin_reply(
                                    api.forget_all_consent_acceptance(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        consent_type=str(
                                            payload.get("consent_type", "")
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "POST" and parts == ["consent", "email"]:
                                # ch.12 printed p.3: "To email users who have rejected or
                                # not responded to a consent notice click Email." The verb
                                # records the request; no mail transport exists, so the
                                # receipt says delivered false rather than implying a send.
                                return _admin_reply(
                                    self._administration_api.consent_email_request(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        consent_type=str(
                                            payload.get("consent_type", "")
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if method == "POST" and parts == ["consent", "forget"]:
                                wanted = payload.get("consent_type")
                                return _admin_reply(
                                    self._administration_api.forget_consent_answer(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                        occurred_at=now,
                                        consent_type=(
                                            str(wanted) if wanted else None
                                        ),
                                    )
                                )
                            if parts == ["dictionaries"]:
                                if method == "GET":
                                    return _admin_reply(
                                        self._administration_api.dictionary(
                                            tenant_id=context.tenant_id,
                                            project_id=context.project_id,
                                            context=auth,
                                            dictionary_code=query.get(
                                                "dictionary_code"
                                            ),
                                            search=query.get("search"),
                                        )
                                    )
                                if method == "POST":
                                    idempotency_key = (
                                        request_headers.get("Idempotency-Key")
                                        or payload.get("idempotency_key")
                                        or ""
                                    )
                                    return _admin_reply(
                                        self._administration_api.create_dictionary_entry(
                                            _entry_from_payload(
                                                str(payload.get("dictionary_code", "")),
                                                str(payload.get("entry_id", "")),
                                            ),
                                            idempotency_key=str(idempotency_key),
                                            context=auth,
                                            actor_id=session.user_id,
                                            occurred_at=now,
                                        )
                                    )
                            if method == "GET" and parts == ["categories"]:
                                return _admin_reply(
                                    self._administration_api.category_tabs(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 2
                                and parts[0] == "categories"
                            ):
                                return _admin_reply(
                                    self._administration_api.dictionary_grid(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        dictionary_code=parts[1],
                                        context=auth,
                                        search=query.get("search"),
                                    )
                                )
                            if (
                                method == "POST"
                                and len(parts) == 4
                                and parts[0] == "dictionaries"
                                and parts[3] == "move"
                            ):
                                return _admin_reply(
                                    self._administration_api.move_dictionary_entry(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        dictionary_code=parts[1],
                                        entry_id=parts[2],
                                        direction=str(payload.get("direction", "")),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            if len(parts) == 3 and parts[0] == "dictionaries":
                                dictionary_code, entry_id = parts[1], parts[2]
                                if method == "GET":
                                    return _admin_reply(
                                        self._administration_api.dictionary_entry(
                                            tenant_id=context.tenant_id,
                                            project_id=context.project_id,
                                            dictionary_code=dictionary_code,
                                            entry_id=entry_id,
                                            context=auth,
                                        )
                                    )
                                expected = payload.get(
                                    "expected_revision"
                                ) or query.get("expected_revision")
                                if isinstance(expected, str) and expected.isdigit():
                                    expected = int(expected)
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_ADMIN_REVISION")
                                if method in {"PUT", "PATCH"}:
                                    return _admin_reply(
                                        self._administration_api.update_dictionary_entry(
                                            _entry_from_payload(
                                                dictionary_code, entry_id, expected
                                            ),
                                            expected_revision=expected,
                                            context=auth,
                                            actor_id=session.user_id,
                                            occurred_at=now,
                                        )
                                    )
                                if method == "DELETE":
                                    return _admin_reply(
                                        self._administration_api.delete_dictionary_entry(
                                            tenant_id=context.tenant_id,
                                            project_id=context.project_id,
                                            dictionary_code=dictionary_code,
                                            entry_id=entry_id,
                                            expected_revision=expected,
                                            context=auth,
                                            actor_id=session.user_id,
                                            occurred_at=now,
                                            cascade_children=_admin_flag(
                                                payload, query, "cascade_children", "cascade"
                                            ),
                                            confirm_in_use=_admin_flag(
                                                payload, query, "confirm_in_use", "confirm_in_use"
                                            ),
                                        )
                                    )
                            # ADM-005b: the notebook tab's rows are stored, so the tab
                            # reads and writes them here. ch. 14 printed p. 67 of 68 is
                            # the Add/Modify/Delete gesture; ch. 12 printed p. 50 is
                            # what decides which topics the tab offers at all, and the
                            # service refuses a note whose topic was never marked for
                            # this subject rather than letting the route invent one.
                            if parts == ["notebook", "notes"]:
                                if method == "GET":
                                    return _admin_reply(
                                        self._administration_api.notebook_notes(
                                            tenant_id=context.tenant_id,
                                            project_id=context.project_id,
                                            entity_kind=str(
                                                query.get("entity_kind") or ""
                                            ),
                                            entity_id=str(
                                                query.get("entity_id") or ""
                                            ),
                                            context=auth,
                                        )
                                    )
                                if method == "POST":
                                    wanted = payload.get("note_id")
                                    return _admin_reply(
                                        self._administration_api.add_notebook_note(
                                            tenant_id=context.tenant_id,
                                            project_id=context.project_id,
                                            entity_kind=str(
                                                payload.get("entity_kind") or ""
                                            ),
                                            entity_id=str(
                                                payload.get("entity_id") or ""
                                            ),
                                            topic_code=str(
                                                payload.get("topic_code") or ""
                                            ),
                                            body=str(payload.get("body") or ""),
                                            note_id=(
                                                str(wanted)
                                                if wanted is not None
                                                and str(wanted).strip()
                                                else None
                                            ),
                                            context=auth,
                                            actor_id=session.user_id,
                                            occurred_at=now,
                                        )
                                    )
                            if (
                                len(parts) == 3
                                and parts[0] == "notebook"
                                and parts[1] == "notes"
                            ):
                                note_id = parts[2]
                                expected = payload.get(
                                    "expected_revision"
                                ) or query.get("expected_revision")
                                if isinstance(expected, str) and expected.isdigit():
                                    expected = int(expected)
                                if isinstance(expected, bool) or not isinstance(
                                    expected, int
                                ):
                                    raise ValueError("INVALID_ADMIN_REVISION")
                                if method in {"PUT", "PATCH"}:
                                    return _admin_reply(
                                        self._administration_api.modify_notebook_note(
                                            tenant_id=context.tenant_id,
                                            project_id=context.project_id,
                                            note_id=note_id,
                                            topic_code=str(
                                                payload.get("topic_code") or ""
                                            ),
                                            body=str(payload.get("body") or ""),
                                            expected_revision=expected,
                                            context=auth,
                                            actor_id=session.user_id,
                                            occurred_at=now,
                                        )
                                    )
                                if method == "DELETE":
                                    return _admin_reply(
                                        self._administration_api.remove_notebook_note(
                                            tenant_id=context.tenant_id,
                                            project_id=context.project_id,
                                            note_id=note_id,
                                            expected_revision=expected,
                                            context=auth,
                                            actor_id=session.user_id,
                                            occurred_at=now,
                                        )
                                    )
                            if method == "GET" and parts == ["history"]:
                                return _admin_reply(
                                    self._administration_api.history(
                                        tenant_id=context.tenant_id,
                                        project_id=context.project_id,
                                        context=auth,
                                    )
                                )
                            return self._error(
                                400, "ADMIN_REQUEST_INVALID", "error.request.invalid"
                            )
                        except P6DataLimitError as exc:
                            # Same rule as the ID Lengths tab below: the refused ceiling
                            # names the field and the number, so the dialog can mark the
                            # box instead of reporting a malformed request.
                            return self._error(
                                400,
                                exc.code,
                                "error.request.invalid",
                                {
                                    "kind": exc.kind,
                                    "limit": exc.limit,
                                    "value": exc.value,
                                },
                            )
                        except P6IdLengthError as exc:
                            # The tab names the field it refused, so the answer
                            # carries the field instead of a form-level code.
                            return self._error(
                                400,
                                exc.code,
                                "error.request.invalid",
                                {
                                    "kind": exc.kind,
                                    "limit": exc.limit,
                                    "length": exc.length,
                                },
                            )
                        except P6TimePeriodError as exc:
                            # Same rule for the Time Periods tab: the refused factor
                            # names its field and its bound, and this clause has to
                            # stay above the ValueError collapse below it.
                            return self._error(
                                400,
                                exc.code,
                                "error.request.invalid",
                                {
                                    "kind": exc.kind,
                                    "limit": exc.limit,
                                    "value": exc.value,
                                },
                            )
                        except P6SummarizePeriodError as exc:
                            # The "Select summarization periods" section of the same dialog
                            # names the control it refused, and the label is the one ch. 14
                            # printed p. 108 prints for that field, so the dialog can mark the
                            # box or the popup instead of reporting a malformed request.
                            return self._error(
                                400,
                                exc.code,
                                "error.request.invalid",
                                {
                                    "field": exc.field,
                                    "label": SUMMARIZE_PERIOD_LABELS.get(
                                        str(exc.field), ""
                                    ),
                                    "value": exc.value,
                                },
                            )
                        except P6EarnedValueDefaultsError as exc:
                            # The Earned Value tab names the control it refused, and the label
                            # is the one ch. 14 printed p. 57 prints for it, so the dialog marks
                            # the right popup or the PF field instead of reporting a malformed
                            # request. It has to stay above the ValueError collapse below it.
                            return self._error(
                                400,
                                exc.code,
                                "error.request.invalid",
                                {
                                    "field": exc.field,
                                    "label": EV_TAB_LABELS.get(str(exc.field), ""),
                                    "value": exc.value,
                                },
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "ADMIN_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._exchange_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/exchange" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    exchange_project_id, marker, exchange_suffix = rest.partition("/exchange")
                    if (
                        marker
                        and exchange_project_id
                        and (not exchange_suffix or exchange_suffix.startswith("/"))
                    ):
                        try:
                            context = self._api.open_project(
                                session_id, exchange_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        scope = BackendScope(
                            context.tenant_id, context.project_id, context.revision
                        )
                        parts = [
                            part
                            for part in exchange_suffix.strip("/").split("/")
                            if part
                        ]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _exchange_reply(result: dict[str, object]):
                            if "category" not in result:
                                return self._json(200, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            if category == "authorization":
                                return self._error(403, code, "error.authorization.denied")
                            if category == "conflict":
                                return self._error(409, code, "error.exchange.conflict")
                            return self._error(400, code, "error.request.invalid")

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "GET" and parts == ["datasets"]:
                                return self._json(200, self._exchange_api.catalogue())
                            if method == "GET" and parts == ["export"]:
                                dataset = str(
                                    query.get("dataset") or payload.get("dataset") or ""
                                )
                                export_format = (
                                    query.get("format")
                                    or payload.get("format")
                                    or "csv"
                                )
                                result = self._exchange_api.export(
                                    scope=scope,
                                    dataset=dataset,
                                    context=auth,
                                    generated_at=now,
                                    export_format=export_format,
                                )
                                if "category" in result:
                                    return _exchange_reply(result)
                                encoded = result.pop("content_base64", None)
                                if encoded is None:
                                    return self._json(200, result)
                                headers = {
                                    "Content-Type": str(result["content_type"]),
                                    "Content-Disposition": content_disposition(
                                        f"{dataset}.xlsx"
                                    ),
                                    "X-Content-SHA256": str(result["content_sha256"]),
                                }
                                return (200, headers, base64.b64decode(encoded))
                            if method == "GET" and parts == ["workbook"]:
                                project = asdict(
                                    self._api.get_project(
                                        session_id, exchange_project_id, now=now
                                    )
                                )
                                result = self._exchange_api.export_workbook(
                                    scope=scope,
                                    context=auth,
                                    generated_at=now,
                                    project=project,
                                )
                                if "category" in result:
                                    return _exchange_reply(result)
                                encoded = result.pop("content_base64", None)
                                if encoded is None:
                                    return self._json(200, result)
                                headers = {
                                    "Content-Type": str(result["content_type"]),
                                    "Content-Disposition": content_disposition(
                                        f"{exchange_project_id}-exchange.xlsx"
                                    ),
                                    "X-Content-SHA256": str(result["content_sha256"]),
                                }
                                return (200, headers, base64.b64decode(encoded))
                            if method == "POST" and parts == ["workbook", "preview"]:
                                return _exchange_reply(
                                    self._exchange_api.preview_workbook(
                                        scope=scope,
                                        content=str(payload.get("content", "")),
                                        context=auth,
                                        occurred_at=now,
                                        wbs_root_policy=str(
                                            payload.get("wbs_root_policy") or "reject"
                                        ),
                                    )
                                )
                            if method == "POST" and parts == ["workbook"]:
                                result = self._exchange_api.apply_workbook(
                                    scope=scope,
                                    content=str(payload.get("content", "")),
                                    idempotency_key=str(
                                        payload.get("idempotency_key", "")
                                    ),
                                    context=auth,
                                    occurred_at=now,
                                    wbs_root_policy=str(
                                        payload.get("wbs_root_policy") or "reject"
                                    ),
                                )
                                if (
                                    "category" not in result
                                    and result.get("valid") is False
                                ):
                                    return self._json(400, result)
                                return _exchange_reply(result)
                            if method == "POST" and parts == ["import", "preview"]:
                                return _exchange_reply(
                                    self._exchange_api.preview_import(
                                        scope=scope,
                                        dataset=str(payload.get("dataset", "")),
                                        content=str(payload.get("content", "")),
                                        context=auth,
                                        occurred_at=now,
                                        import_format=str(
                                            payload.get("format") or "csv"
                                        ),
                                        root_policy=str(
                                            payload.get("wbs_root_policy") or "reject"
                                        ),
                                    )
                                )
                            if method == "POST" and parts == ["import"]:
                                result = self._exchange_api.apply_import(
                                    scope=scope,
                                    dataset=str(payload.get("dataset", "")),
                                    content=str(payload.get("content", "")),
                                    idempotency_key=str(
                                        payload.get("idempotency_key", "")
                                    ),
                                    context=auth,
                                    occurred_at=now,
                                    import_format=str(
                                        payload.get("format") or "csv"
                                    ),
                                    root_policy=str(
                                        payload.get("wbs_root_policy") or "reject"
                                    ),
                                )
                                if (
                                    "category" not in result
                                    and result.get("valid") is False
                                ):
                                    # Row-level validation failures are a 400 with
                                    # the full error list, not a generic error code.
                                    return self._json(400, result)
                                return _exchange_reply(result)
                            if method == "GET" and parts == ["imports"]:
                                return _exchange_reply(
                                    self._exchange_api.imports(
                                        scope=scope,
                                        context=auth,
                                    )
                                )
                            return self._error(
                                400, "EXCHANGE_REQUEST_INVALID", "error.request.invalid"
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "EXCHANGE_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._backup_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/backup" in split.path:
                    rest = split.path[len("/api/projects/"):]
                    backup_project_id, marker, backup_suffix = rest.partition("/backup")
                    if (
                        marker
                        and backup_project_id
                        and (not backup_suffix or backup_suffix.startswith("/"))
                    ):
                        try:
                            context = self._api.open_project(
                                session_id, backup_project_id, now=now
                            ).context
                        except ProjectLifecycleError as exc:
                            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                            raise
                        session = self._api.get_session(session_id, now=now)
                        auth = context.authorization_context(session.roles)
                        scope = BackendScope(
                            context.tenant_id, context.project_id, context.revision
                        )
                        parts = [
                            part
                            for part in backup_suffix.strip("/").split("/")
                            if part
                        ]
                        query = {
                            key: values[-1]
                            for key, values in parse_qs(
                                split.query, keep_blank_values=True
                            ).items()
                        }

                        def _backup_reply(result: dict[str, object], success: int = 200):
                            if "category" not in result:
                                return self._json(success, result)
                            code = str(result["code"])
                            category = str(result["category"])
                            if category == "authorization":
                                return self._error(403, code, "error.authorization.denied")
                            if category == "not_found" or code.endswith("_NOT_FOUND"):
                                return self._error(404, code, "error.backup.not_found")
                            if category == "conflict":
                                return self._error(409, code, "error.backup.conflict")
                            return self._error(400, code, "error.request.invalid")

                        try:
                            payload = (
                                json.loads(body.decode("utf-8") or "{}") if body else {}
                            )
                            if not isinstance(payload, dict):
                                raise ValueError("invalid payload")
                            if method == "POST" and not parts:
                                return _backup_reply(
                                    self._backup_api.create(
                                        scope=scope,
                                        kind=str(payload.get("kind", "project")),
                                        label=str(payload.get("label", "")),
                                        idempotency_key=str(
                                            payload.get("idempotency_key", "")
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    ),
                                    201,
                                )
                            if method == "GET" and not parts:
                                return _backup_reply(
                                    self._backup_api.snapshots(
                                        scope=scope,
                                        context=auth,
                                    )
                                )
                            if method == "GET" and parts == ["restores"]:
                                return _backup_reply(
                                    self._backup_api.restores(
                                        scope=scope,
                                        context=auth,
                                    )
                                )
                            if method == "GET" and len(parts) == 1:
                                return _backup_reply(
                                    self._backup_api.snapshot(
                                        scope=scope,
                                        snapshot_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if (
                                method == "GET"
                                and len(parts) == 2
                                and parts[1] == "content"
                            ):
                                return _backup_reply(
                                    self._backup_api.content(
                                        scope=scope,
                                        snapshot_id=parts[0],
                                        context=auth,
                                    )
                                )
                            if (
                                method == "POST"
                                and len(parts) == 2
                                and parts[1] == "restore"
                            ):
                                raw_sections = payload.get("sections")
                                if raw_sections is not None and not isinstance(
                                    raw_sections, list
                                ):
                                    raise ValueError("invalid sections")
                                return _backup_reply(
                                    self._backup_api.restore(
                                        scope=scope,
                                        snapshot_id=parts[0],
                                        mode=str(payload.get("mode", "merge")),
                                        sections=None
                                        if raw_sections is None
                                        else [str(item) for item in raw_sections],
                                        idempotency_key=str(
                                            payload.get("idempotency_key", "")
                                        ),
                                        context=auth,
                                        actor_id=session.user_id,
                                        occurred_at=now,
                                    )
                                )
                            return self._error(
                                400, "BACKUP_REQUEST_INVALID", "error.request.invalid"
                            )
                        except (TypeError, ValueError, ArithmeticError):
                            return self._error(
                                400, "BACKUP_REQUEST_INVALID", "error.request.invalid"
                            )
            if self._p6_issue_api is not None:
                split = urlsplit(path)
                if split.path.startswith("/api/projects/") and "/p6/issues" in split.path:
                    prefix = "/p6/issues"
                    issue_project_id = split.path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                    issue_suffix = split.path[
                        len("/api/projects/") + len(issue_project_id) + len(prefix):
                    ]
                    if not issue_project_id:
                        return self._error(400, "P6_ISSUE_REQUEST_INVALID", "error.request.invalid")
                    try:
                        context = self._api.open_project(session_id, issue_project_id, now=now).context
                    except ProjectLifecycleError as exc:
                        if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                        raise
                    session = self._api.get_session(session_id, now=now)
                    auth = context.authorization_context(session.roles)
                    scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                    occurred_at = now.isoformat()
                    parts = [part for part in issue_suffix.strip("/").split("/") if part]
                    query = {
                        key: values[-1]
                        for key, values in parse_qs(split.query, keep_blank_values=True).items()
                    }
                    try:
                        payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                        if not isinstance(payload, dict):
                            raise ValueError("invalid payload")
                        if method == "GET" and not parts:
                            result = self._p6_issue_api.list(
                                scope,
                                status=query.get("status") or payload.get("status"),
                                priority=query.get("priority") or payload.get("priority"),
                                owner=query.get("owner") or payload.get("owner"),
                                issue_type=query.get("issue_type") or payload.get("issue_type"),
                                wbs_id=query.get("wbs_id") or payload.get("wbs_id"),
                                activity_id=query.get("activity_id") or payload.get("activity_id"),
                                search=query.get("search") or payload.get("search"),
                                auth_context=auth,
                            )
                            return self._json(200, {
                                "contract_version": P6_ISSUE_API_VERSION,
                                "issues": list(result),
                            })
                        if method == "GET" and len(parts) == 1:
                            result = self._p6_issue_api.get(
                                scope, parts[0], auth_context=auth
                            )
                            if result is None:
                                return self._error(
                                    404, "P6_ISSUE_NOT_FOUND", "error.p6.issue.not_found"
                                )
                            return self._json(200, result)
                        if method == "GET" and len(parts) == 2 and parts[1] == "history":
                            result = self._p6_issue_api.history(
                                scope, parts[0], auth_context=auth
                            )
                            return self._json(200, {
                                "contract_version": P6_ISSUE_API_VERSION,
                                "events": list(result),
                            })
                        if method == "POST" and not parts:
                            issue = P6Issue(
                                scope=scope,
                                issue_id=payload.get("issue_id", ""),
                                title=payload.get("title", ""),
                                description=payload.get("description", ""),
                                issue_type=payload.get("issue_type", ""),
                                status=payload.get("status", "open"),
                                priority=payload.get("priority", "normal"),
                                owner=payload.get("owner", ""),
                                responsible_manager=payload.get("responsible_manager"),
                                date_identified=payload.get("date_identified", ""),
                                due_date=payload.get("due_date"),
                                wbs_id=payload.get("wbs_id"),
                                activity_id=payload.get("activity_id"),
                                resource_id=_issue_link_or_none(payload.get("resource_id")),
                                tracking_layout_id=_issue_link_or_none(
                                    payload.get("tracking_layout_id")
                                ),
                                document_refs=tuple(payload.get("document_refs") or ()),
                                resolution_note=payload.get("resolution_note"),
                            )
                            return self._json(200, self._p6_issue_api.create(
                                issue, auth_context=auth, occurred_at=occurred_at
                            ))
                        if method in {"PUT", "PATCH"} and len(parts) == 1:
                            issue = P6Issue(
                                scope=scope,
                                issue_id=parts[0],
                                title=payload.get("title", ""),
                                description=payload.get("description", ""),
                                issue_type=payload.get("issue_type", ""),
                                status=payload.get("status", ""),
                                priority=payload.get("priority", ""),
                                owner=payload.get("owner", ""),
                                responsible_manager=payload.get("responsible_manager"),
                                date_identified=payload.get("date_identified", ""),
                                due_date=payload.get("due_date"),
                                wbs_id=payload.get("wbs_id"),
                                activity_id=payload.get("activity_id"),
                                resource_id=_issue_link_or_none(payload.get("resource_id")),
                                tracking_layout_id=_issue_link_or_none(
                                    payload.get("tracking_layout_id")
                                ),
                                document_refs=tuple(payload.get("document_refs") or ()),
                                resolution_note=payload.get("resolution_note"),
                            )
                            return self._json(200, self._p6_issue_api.update(
                                issue,
                                expected_revision=payload.get("expected_revision"),
                                auth_context=auth,
                                occurred_at=occurred_at,
                            ))
                        if method == "POST" and len(parts) == 2 and parts[1] == "comments":
                            return self._json(200, self._p6_issue_api.add_comment(
                                scope,
                                parts[0],
                                comment=payload.get("comment", ""),
                                expected_revision=payload.get("expected_revision"),
                                auth_context=auth,
                                occurred_at=occurred_at,
                            ))
                        if method == "POST" and len(parts) == 2 and parts[1] == "notify":
                            # Help's Notify Issue dialog box: "Use the Notify Issue dialog box to send
                            # email about the selected issue", with Subject taken from the issue's name
                            # and Contents from its details (printed Page 106 of 187). There is no mail
                            # transport here, so the route records the request and answers
                            # delivered=false; no revision is required because a notification edits
                            # nothing on the record.
                            return self._json(200, self._p6_issue_api.notify(
                                scope,
                                parts[0],
                                recipients=payload.get("recipients"),
                                addition=payload.get("addition"),
                                auth_context=auth,
                                occurred_at=occurred_at,
                            ))
                        if method == "DELETE" and len(parts) == 1:
                            expected = payload.get("expected_revision", query.get("expected_revision"))
                            return self._json(200, self._p6_issue_api.delete(
                                scope,
                                parts[0],
                                expected_revision=int(expected) if expected is not None else None,
                                auth_context=auth,
                                occurred_at=occurred_at,
                            ))
                    except AuthorizationError as exc:
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    except P6IssuePersistenceError as exc:
                        code = str(exc)
                        if code == "ISSUE_NOT_FOUND":
                            return self._error(404, "P6_ISSUE_NOT_FOUND", "error.p6.issue.not_found")
                        if code in {"ISSUE_ALREADY_EXISTS", "ISSUE_REVISION_CONFLICT"}:
                            return self._error(409, code, "error.p6.issue.conflict")
                        return self._error(400, code, "error.request.invalid")
                    except (TypeError, ValueError, ArithmeticError):
                        return self._error(400, "P6_ISSUE_REQUEST_INVALID", "error.request.invalid")
            if path.startswith("/api/projects/") and "/p6/expenses" in path and self._p6_expense_api is not None:
                split = urlsplit(path)
                route_path = split.path
                query = {
                    key: values[-1]
                    for key, values in parse_qs(split.query, keep_blank_values=True).items()
                }
                prefix = "/p6/expenses"
                project_id = route_path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = route_path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_EXPENSE_REQUEST_INVALID", "error.request.invalid")
                try:
                    if method == "POST":
                        # Recording cost is a write operation. A viewer may read
                        # the register, but must not create or move cost facts.
                        context = self._api.authorize_project(
                            session_id, project_id, Permission.PROJECT_WRITE, now=now
                        ).context
                    else:
                        context = self._api.open_project(
                            session_id, project_id, now=now
                        ).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    expense_id = suffix.strip("/")
                    if method == "GET" and not expense_id:
                        result = self._p6_expense_api.list(
                            scope,
                            activity_id=query.get("activity_id"),
                            wbs_id=query.get("wbs_id"),
                            auth_context=auth,
                        )
                        return self._json(200, {
                            "contract_version": P6_EXPENSE_API_VERSION,
                            "expenses": list(result),
                        })
                    if method == "GET" and expense_id and "/" not in expense_id:
                        result = self._p6_expense_api.get(scope, expense_id, auth_context=auth)
                        if result is None:
                            return self._error(404, "P6_EXPENSE_NOT_FOUND", "error.p6.expense.not_found")
                        return self._json(200, result)
                    if method == "POST" and not expense_id:
                        expense = P6Expense(
                            scope=scope,
                            expense_id=payload.get("expense_id", ""),
                            name=payload.get("name", ""),
                            category=payload.get("category", ""),
                            activity_id=payload.get("activity_id"),
                            wbs_id=payload.get("wbs_id"),
                            expense_date=payload.get("expense_date"),
                            planned_cost=None if payload.get("planned_cost") is None else Decimal(str(payload.get("planned_cost"))),
                            actual_cost=None if payload.get("actual_cost") is None else Decimal(str(payload.get("actual_cost"))),
                            remaining_cost=None if payload.get("remaining_cost") is None else Decimal(str(payload.get("remaining_cost"))),
                            currency=payload.get("currency"),
                            note=payload.get("note"),
                            vendor=payload.get("vendor") or None,
                            auto_compute_actuals=bool(
                                payload.get("auto_compute_actuals", False)
                            ),
                        )
                        return self._json(200, self._p6_expense_api.create(expense, auth_context=auth))
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except P6ExpensePersistenceError as exc:
                    code = str(exc)
                    if code in {"REVISION_CONFLICT", "IMMUTABLE_EXPENSE"}:
                        # An expense id is immutable: a different payload for a
                        # stored id is a conflict, never a silent overwrite.
                        return self._error(409, code, "error.p6.expense.conflict")
                    return self._error(400, _stable_error_code(exc, "P6_EXPENSE_REQUEST_INVALID"), "error.request.invalid")
                except (TypeError, ValueError, ArithmeticError):
                    return self._error(400, "P6_EXPENSE_REQUEST_INVALID", "error.request.invalid")
            if "/p6/activity-period-actuals" in path and self._p6_activity_period_actual_api is not None:
                split = urlsplit(path)
                route_path = split.path
                query = {
                    key: values[-1]
                    for key, values in parse_qs(split.query, keep_blank_values=True).items()
                }
                if not route_path.startswith("/api/projects/"):
                    return self._error(400, "P6_ACTIVITY_PERIOD_ACTUAL_REQUEST_INVALID", "error.request.invalid")
                prefix = "/p6/activity-period-actuals"
                project_id = route_path[len("/api/projects/"):].split(prefix, 1)[0].rstrip("/")
                suffix = route_path[len("/api/projects/") + len(project_id) + len(prefix):]
                if not project_id:
                    return self._error(400, "P6_ACTIVITY_PERIOD_ACTUAL_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                try:
                    parts = suffix.strip("/").split("/") if suffix.strip("/") else []
                    payload = json.loads(body.decode("utf-8") or "{}") if body else {}
                    if not isinstance(payload, dict):
                        raise ValueError("invalid payload")
                    if method == "GET" and not parts:
                        activity_id = query.get("activity_id", payload.get("activity_id"))
                        period_id = query.get("period_id", payload.get("period_id"))
                        result = self._p6_activity_period_actual_api.list(scope, activity_id=activity_id, period_id=period_id, auth_context=auth)
                        return self._json(200, {"contract_version": P6_ACTIVITY_PERIOD_ACTUAL_API_VERSION, "activity_period_actuals": list(result)})
                    if method == "GET" and len(parts) == 1 and parts[0]:
                        result = self._p6_activity_period_actual_api.get(scope, parts[0], auth_context=auth)
                        if result is None:
                            return self._error(404, "P6_ACTIVITY_PERIOD_ACTUAL_NOT_FOUND", "error.p6.activity_period_actual.not_found")
                        return self._json(200, result)
                    if method == "POST" and not parts:
                        from ..p6_activity_period_actual_repository import P6ActivityPeriodActual
                        activity_id = payload.get("activity_id", "")
                        period_id = payload.get("period_id", "")
                        # A stored period actual is a period-addressed fact: reject a
                        # dangling activity or financial period instead of persisting an
                        # unreconcilable reference. The checks are skipped when the
                        # composed runtime does not provide the referenced registers.
                        if (
                            self._p6_activity_master_api is not None
                            and isinstance(activity_id, str)
                            and activity_id.strip()
                            and self._p6_activity_master_api.get(scope, activity_id, auth_context=auth) is None
                        ):
                            return self._error(404, "P6_ACTIVITY_PERIOD_ACTUAL_ACTIVITY_NOT_FOUND", "error.p6.activity_period_actual.activity_not_found")
                        if (
                            self._p6_financial_period_api is not None
                            and isinstance(period_id, str)
                            and period_id.strip()
                            and self._p6_financial_period_api.get(scope, period_id, auth_context=auth) is None
                        ):
                            return self._error(404, "P6_ACTIVITY_PERIOD_ACTUAL_PERIOD_NOT_FOUND", "error.p6.activity_period_actual.period_not_found")
                        actual = P6ActivityPeriodActual(
                            scope=scope,
                            actual_id=payload.get("actual_id", ""),
                            activity_id=activity_id,
                            period_id=period_id,
                            actual_units=None if payload.get("actual_units") is None else Decimal(str(payload.get("actual_units"))),
                            actual_cost=None if payload.get("actual_cost") is None else Decimal(str(payload.get("actual_cost"))),
                            unit=payload.get("unit"),
                            currency=payload.get("currency"),
                            note=payload.get("note"),
                        )
                        return self._json(200, self._p6_activity_period_actual_api.create(actual, auth_context=auth))
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except P6ActivityPeriodActualPersistenceError as exc:
                    code = str(exc)
                    status = 409 if code in {"IMMUTABLE_ACTIVITY_PERIOD_ACTUAL", "REVISION_CONFLICT"} else 400
                    return self._error(status, code, "error.p6.activity_period_actual.write_rejected")
                except (TypeError, ValueError, ArithmeticError):
                    return self._error(400, "P6_ACTIVITY_PERIOD_ACTUAL_REQUEST_INVALID", "error.request.invalid")
            if (
                method == "PATCH"
                and path.startswith("/api/projects/")
                and "/p6/resource-assignments/" in path
            ):
                if (
                    self._p6_resource_write_api is None
                    or self._p6_resource_read_api is None
                ):
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                patch_prefix, patch_raw_id = path.split("/p6/resource-assignments/", 1)
                patch_project_id = patch_prefix[len("/api/projects/"):]
                patch_assignment_id = patch_raw_id.strip("/")
                if (
                    patch_project_id
                    and patch_assignment_id
                    and "/" not in patch_assignment_id
                ):
                    assignment_service = getattr(
                        self._p6_resource_write_api, "assignment_service", None
                    )
                    if assignment_service is None:
                        return self._error(
                            503,
                            "P6_RESOURCE_ASSIGNMENT_UNAVAILABLE",
                            "error.resource_assignment.unavailable",
                        )
                    try:
                        patch_context = self._api.open_project(
                            session_id, patch_project_id, now=now
                        ).context
                    except ProjectLifecycleError as exc:
                        if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                            return self._error(
                                403,
                                _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                                "error.authorization.denied",
                            )
                        raise
                    patch_session = self._api.get_session(session_id, now=now)
                    patch_auth = patch_context.authorization_context(
                        patch_session.roles
                    )
                    patch_scope = BackendScope(
                        patch_context.tenant_id,
                        patch_context.project_id,
                        patch_context.revision,
                    )
                    try:
                        patch_payload = json.loads(body.decode("utf-8") or "{}")
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        return self._error(
                            400,
                            "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID",
                            "error.request.invalid",
                        )
                    if not isinstance(patch_payload, dict):
                        return self._error(
                            400,
                            "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID",
                            "error.request.invalid",
                        )
                    try:
                        existing_assignment = assignment_service.read(
                            patch_scope, patch_assignment_id
                        )
                    except (TypeError, ValueError, ArithmeticError):
                        return self._error(
                            400,
                            "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID",
                            "error.request.invalid",
                        )
                    if existing_assignment is None:
                        return self._error(
                            404,
                            "P6_RESOURCE_ASSIGNMENT_NOT_FOUND",
                            "error.p6.resource_assignment.not_found",
                        )
                    decimal_fields = {
                        "units",
                        "actual_units",
                        "remaining_units",
                        "planned_cost",
                        "actual_cost",
                        "remaining_cost",
                        "units_per_time",
                        "hours_per_units_time_period",
                    }
                    allowed_fields = {
                        "activity_id",
                        "resource_id",
                        "role_id",
                        "units",
                        "actual_units",
                        "remaining_units",
                        "planned_cost",
                        "actual_cost",
                        "remaining_cost",
                        "unit",
                        "currency",
                        "calendar_id",
                        "note",
                        "calendar_version",
                        "is_driving",
                        "units_per_time",
                        "units_per_time_period",
                        "hours_per_units_time_period",
                    }
                    overrides: dict[str, object] = {}
                    for key in allowed_fields & set(patch_payload):
                        value = patch_payload[key]
                        if key in decimal_fields and value is not None:
                            overrides[key] = Decimal(str(value))
                        else:
                            overrides[key] = value
                    # Assignments are append-only by id: an identical PATCH is an
                    # idempotent acknowledgement, and a content change is the same
                    # IMMUTABLE_RESOURCE_ASSIGNMENT conflict POST already returns,
                    # so the supported edit is to post a superseding assignment.
                    merged = dataclass_replace(existing_assignment, **overrides)
                    try:
                        result = self._p6_resource_write_api.save_assignment(
                            merged, auth_context=patch_auth
                        )
                    except AuthorizationError as exc:
                        return self._error(
                            403,
                            _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                            "error.authorization.denied",
                        )
                    except ValueError as exc:
                        code = str(exc)
                        if code == "IMMUTABLE_RESOURCE_ASSIGNMENT":
                            return self._error(
                                409, code, "error.resource_assignment.immutable_conflict"
                            )
                        if code == "RESOURCE_ASSIGNMENT_WRITE_SERVICE_NOT_CONFIGURED":
                            return self._error(
                                503, code, "error.resource_assignment.unavailable"
                            )
                        if code in {"RESOURCE_NOT_FOUND", "RESOURCE_INACTIVE"}:
                            return self._error(
                                409, code, "error.resource_assignment.resource_unavailable"
                            )
                        return self._error(
                            400,
                            "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID",
                            "error.request.invalid",
                        )
                    except (TypeError, ArithmeticError):
                        return self._error(
                            400,
                            "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID",
                            "error.request.invalid",
                        )
                    return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/resource-assignments"):
                if self._p6_resource_write_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-assignments")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(400, "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict) or payload.get("contract_version") != P6_RESOURCE_WRITE_API_VERSION:
                    return self._error(400, "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID", "error.request.invalid")
                try:
                    scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                    assignment = P6ResourceAssignment(
                        scope=scope,
                        assignment_id=payload.get("assignment_id", ""),
                        activity_id=payload.get("activity_id", ""),
                        resource_id=payload.get("resource_id", ""),
                        role_id=payload.get("role_id"),
                        units=None if payload.get("units") is None else Decimal(str(payload["units"])),
                        actual_units=None if payload.get("actual_units") is None else Decimal(str(payload["actual_units"])),
                        remaining_units=None if payload.get("remaining_units") is None else Decimal(str(payload["remaining_units"])),
                        planned_cost=None if payload.get("planned_cost") is None else Decimal(str(payload["planned_cost"])),
                        actual_cost=None if payload.get("actual_cost") is None else Decimal(str(payload["actual_cost"])),
                        remaining_cost=None if payload.get("remaining_cost") is None else Decimal(str(payload["remaining_cost"])),
                        unit=payload.get("unit"),
                        currency=payload.get("currency"),
                        calendar_id=payload.get("calendar_id"),
                        calendar_version=payload.get("calendar_version"),
                        note=payload.get("note"),
                        # Never coerce strings or numbers into an explicit driving flag.
                        is_driving=payload.get("is_driving"),
                        units_per_time=(
                            None if payload.get("units_per_time") is None
                            else Decimal(str(payload["units_per_time"]))
                        ),
                        units_per_time_period=payload.get("units_per_time_period"),
                        hours_per_units_time_period=(
                            None if payload.get("hours_per_units_time_period") is None
                            else Decimal(str(payload["hours_per_units_time_period"]))
                        ),
                    )
                    result = self._p6_resource_write_api.save_assignment(assignment, auth_context=auth)
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    code = str(exc)
                    if code == "IMMUTABLE_RESOURCE_ASSIGNMENT":
                        return self._error(409, code, "error.resource_assignment.immutable_conflict")
                    if code == "RESOURCE_ASSIGNMENT_WRITE_SERVICE_NOT_CONFIGURED":
                        return self._error(503, code, "error.resource_assignment.unavailable")
                    if code in {"RESOURCE_NOT_FOUND", "RESOURCE_INACTIVE"}:
                        return self._error(409, code, "error.resource_assignment.resource_unavailable")
                    return self._error(400, "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID", "error.request.invalid")
                except (TypeError, ArithmeticError):
                    return self._error(400, "P6_RESOURCE_ASSIGNMENT_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/resource-assignments"):
                if self._p6_resource_read_api is None: return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-assignments")].rstrip("/")
                if not project_id: return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now); auth = context.authorization_context(session.roles)
                result = self._p6_resource_read_api.list_assignments(BackendScope(context.tenant_id, context.project_id, context.revision), auth_context=auth)
                return self._json(200, {"contract_version": P6_RESOURCE_READ_API_VERSION, "assignments": list(result)})
            if method == "GET" and path.startswith("/api/projects/") and "/p6/resource-assignments/" in path:
                if self._p6_resource_read_api is None: return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, assignment_id = path.split("/p6/resource-assignments/", 1); project_id = prefix[len("/api/projects/"):]; assignment_id = assignment_id.rstrip("/")
                if not project_id or not assignment_id or "/" in assignment_id: return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now); auth = context.authorization_context(session.roles)
                result = self._p6_resource_read_api.get_assignment(BackendScope(context.tenant_id, context.project_id, context.revision), assignment_id, auth_context=auth)
                if result is None: return self._error(404, "P6_RESOURCE_ASSIGNMENT_NOT_FOUND", "error.p6.resource_assignment.not_found")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/resource-capacities"):
                if self._p6_resource_capacity_write_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-capacities")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                if (
                    not isinstance(payload, dict)
                    or payload.get("contract_version") != P6_RESOURCE_CAPACITY_WRITE_API_VERSION
                ):
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                try:
                    result = self._p6_resource_capacity_write_api.save_effective_change(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        resource_id=payload.get("resource_id"),
                        max_units=payload.get("max_units"),
                        unit_basis=payload.get("unit_basis"),
                        hours_per_time_period=payload.get("hours_per_time_period"),
                        effective_from=payload.get("effective_from"),
                        effective_to=payload.get("effective_to"),
                        expected_revision=payload.get("expected_revision"),
                        close_open_segment=payload.get("close_open_segment", False),
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    code = str(exc)
                    if code in {
                        "REVISION_CONFLICT",
                        "CAPACITY_SEGMENTS_OVERLAP",
                        "IMMUTABLE_RESOURCE_CAPACITY_SEGMENT",
                        "RESOURCE_CAPACITY_INSERT_CONFLICT",
                    }:
                        return self._error(409, code, "error.p6.resource_capacity.conflict")
                    if code == "RESOURCE_CAPACITY_WRITE_SERVICE_NOT_CONFIGURED":
                        return self._error(503, code, "error.p6.resource_capacity.unavailable")
                    if code.startswith("INVALID_") or code.startswith("CAPACITY_"):
                        return self._error(400, code, "error.request.invalid")
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                except (TypeError, ArithmeticError):
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and "/p6/resource-capacities/" in path and path.endswith("/resolve"):
                if self._p6_resource_capacity_read_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, suffix = path.split("/p6/resource-capacities/", 1)
                project_id = prefix[len("/api/projects/"):]
                resource_id = suffix[: -len("/resolve")].rstrip("/")
                if not project_id or not resource_id or "/" in resource_id:
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                if (
                    not isinstance(payload, dict)
                    or payload.get("contract_version") != P6_RESOURCE_CAPACITY_READ_API_VERSION
                ):
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                try:
                    period_raw = payload.get("period")
                    if not isinstance(period_raw, str) or not period_raw.strip():
                        raise ValueError("INVALID_EFFECTIVE_DATE")
                    period = date.fromisoformat(period_raw)
                    basis_raw = payload.get("basis")
                    hours_raw = payload.get("hours_per_time_period")
                    if (basis_raw is None) != (hours_raw is None):
                        raise ValueError("CAPACITY_CONVERSION_INCOMPLETE")
                    basis = (
                        None
                        if basis_raw is None
                        else ResourceCapacityBasis(str(basis_raw))
                    )
                    hours = (
                        None
                        if hours_raw is None
                        else Decimal(str(hours_raw))
                    )
                    result = self._p6_resource_capacity_read_api.capacity_on(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        resource_id,
                        period,
                        basis=basis,
                        hours_per_time_period=hours,
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    code = str(exc)
                    if code == "RESOURCE_CAPACITY_NOT_REGISTERED":
                        return self._error(404, code, "error.p6.resource_capacity.not_registered")
                    if code in {
                        "CAPACITY_SEGMENT_NOT_EFFECTIVE",
                        "CAPACITY_SEGMENTS_OVERLAP",
                    }:
                        return self._error(409, code, "error.p6.resource_capacity.conflict")
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                except (TypeError, ArithmeticError):
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                capacity = result.get("capacity")
                if isinstance(capacity, Decimal):
                    # Serialize the authoritative server-side conversion as a
                    # canonical decimal string (no client-side arithmetic).
                    canonical = capacity.normalize()
                    result = {
                        **result,
                        "capacity": f"{canonical:f}"
                        if capacity.is_finite()
                        else str(capacity),
                    }
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/resource-capacities"):
                if self._p6_resource_capacity_read_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-capacities")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                    session = self._api.get_session(session_id, now=now)
                    auth = context.authorization_context(session.roles)
                    result = self._p6_resource_capacity_read_api.list_segments(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        None,
                        auth_context=auth,
                    )
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")
                return self._json(200, {
                    "contract_version": P6_RESOURCE_CAPACITY_READ_API_VERSION,
                    "capacities": list(result),
                })
            if method == "GET" and path.startswith("/api/projects/") and "/p6/resource-capacities/" in path:
                if self._p6_resource_capacity_read_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, resource_id = path.split("/p6/resource-capacities/", 1)
                project_id = prefix[len("/api/projects/"):]
                resource_id = resource_id.rstrip("/")
                if not project_id or not resource_id or "/" in resource_id:
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                    session = self._api.get_session(session_id, now=now)
                    auth = context.authorization_context(session.roles)
                    result = self._p6_resource_capacity_read_api.get_profile(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        resource_id,
                        auth_context=auth,
                    )
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    code = str(exc)
                    if code == "RESOURCE_CAPACITY_NOT_REGISTERED":
                        return self._error(404, code, "error.p6.resource_capacity.not_registered")
                    if code in {"CAPACITY_SEGMENT_NOT_EFFECTIVE", "CAPACITY_SEGMENTS_OVERLAP"}:
                        return self._error(409, code, "error.p6.resource_capacity.conflict")
                    return self._error(400, "P6_RESOURCE_CAPACITY_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/resource-rates"):
                if self._p6_resource_rate_write_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-rates")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                if (
                    not isinstance(payload, dict)
                    or payload.get("contract_version") != P6_RESOURCE_RATE_WRITE_API_VERSION
                ):
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                try:
                    result = self._p6_resource_rate_write_api.save_effective_change(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        resource_id=payload.get("resource_id"),
                        rate=payload.get("rate"),
                        basis=payload.get("basis"),
                        currency=payload.get("currency"),
                        unit=payload.get("unit"),
                        effective_from=payload.get("effective_from"),
                        effective_to=payload.get("effective_to"),
                        expected_revision=payload.get("expected_revision"),
                        close_open_segment=payload.get("close_open_segment", False),
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    code = str(exc)
                    if code in {
                        "REVISION_CONFLICT",
                        "RATE_INTERVALS_OVERLAP",
                        "IMMUTABLE_RESOURCE_RATE_FACT",
                        "RESOURCE_RATE_INSERT_CONFLICT",
                    }:
                        return self._error(409, code, "error.p6.resource_rate.conflict")
                    if code == "RESOURCE_RATE_WRITE_SERVICE_NOT_CONFIGURED":
                        return self._error(503, code, "error.p6.resource_rate.unavailable")
                    if code.startswith("INVALID_") or code.startswith("RATE_"):
                        return self._error(400, code, "error.request.invalid")
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                except (TypeError, ArithmeticError):
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and "/p6/resource-rates/" in path and path.endswith("/resolve"):
                if self._p6_resource_rate_read_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, suffix = path.split("/p6/resource-rates/", 1)
                project_id = prefix[len("/api/projects/"):]
                resource_id = suffix[: -len("/resolve")].rstrip("/")
                if not project_id or not resource_id or "/" in resource_id:
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                if (
                    not isinstance(payload, dict)
                    or payload.get("contract_version") != P6_RESOURCE_RATE_READ_API_VERSION
                ):
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                try:
                    period_raw = payload.get("period")
                    if not isinstance(period_raw, str) or not period_raw.strip():
                        raise ValueError("INVALID_RATE_EFFECTIVE_DATE")
                    result = self._p6_resource_rate_read_api.rate_on(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        resource_id,
                        date.fromisoformat(period_raw),
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    code = str(exc)
                    if code == "RESOURCE_RATE_NOT_REGISTERED":
                        return self._error(404, code, "error.p6.resource_rate.not_registered")
                    if code in {"RATE_NOT_EFFECTIVE", "RATE_INTERVALS_OVERLAP"}:
                        return self._error(409, code, "error.p6.resource_rate.conflict")
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                except (TypeError, ArithmeticError):
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/resource-rates"):
                if self._p6_resource_rate_read_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-rates")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                    session = self._api.get_session(session_id, now=now)
                    auth = context.authorization_context(session.roles)
                    result = self._p6_resource_rate_read_api.list_rates(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        None,
                        auth_context=auth,
                    )
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    return self._error(400, _stable_error_code(exc, "REQUEST_INVALID"), "error.request.invalid")
                return self._json(200, {
                    "contract_version": P6_RESOURCE_RATE_READ_API_VERSION,
                    "rates": list(result),
                })
            if method == "GET" and path.startswith("/api/projects/") and "/p6/resource-rates/" in path:
                if self._p6_resource_rate_read_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, resource_id = path.split("/p6/resource-rates/", 1)
                project_id = prefix[len("/api/projects/"):]
                resource_id = resource_id.rstrip("/")
                if not project_id or not resource_id or "/" in resource_id:
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                    session = self._api.get_session(session_id, now=now)
                    auth = context.authorization_context(session.roles)
                    result = self._p6_resource_rate_read_api.get_profile(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        resource_id,
                        auth_context=auth,
                    )
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except ValueError as exc:
                    code = str(exc)
                    if code == "RESOURCE_RATE_NOT_REGISTERED":
                        return self._error(404, code, "error.p6.resource_rate.not_registered")
                    if code in {"RATE_NOT_EFFECTIVE", "RATE_INTERVALS_OVERLAP"}:
                        return self._error(409, code, "error.p6.resource_rate.conflict")
                    return self._error(400, "P6_RESOURCE_RATE_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/resource-assignment-periods"):
                if self._p6_resource_read_api is None: return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-assignment-periods")].rstrip("/")
                if not project_id: return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now); auth = context.authorization_context(session.roles)
                result = self._p6_resource_read_api.list_assignment_periods(BackendScope(context.tenant_id, context.project_id, context.revision), auth_context=auth)
                return self._json(200, {"contract_version": P6_RESOURCE_READ_API_VERSION, "periods": list(result)})
            if method == "GET" and path.startswith("/api/projects/") and "/p6/resource-assignment-periods/" in path:
                if self._p6_resource_read_api is None: return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, suffix = path.split("/p6/resource-assignment-periods/", 1); project_id = prefix[len("/api/projects/"):]; parts = suffix.rstrip("/").split("/")
                if not project_id or len(parts) != 2 or not all(parts): return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now); auth = context.authorization_context(session.roles)
                result = self._p6_resource_read_api.get_assignment_period(BackendScope(context.tenant_id, context.project_id, context.revision), parts[0], parts[1], auth_context=auth)
                if result is None: return self._error(404, "P6_RESOURCE_ASSIGNMENT_PERIOD_NOT_FOUND", "error.p6.resource_assignment_period.not_found")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/resource-assignment-periods"):
                if self._p6_resource_write_api is None: return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-assignment-periods")].rstrip("/")
                if not project_id: return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now); auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(payload, dict): raise ValueError("invalid payload")
                    value = P6ResourceAssignmentPeriodValue(scope=BackendScope(context.tenant_id, context.project_id, context.revision), assignment_id=str(payload.get("assignment_id","")), activity_id=str(payload.get("activity_id","")), resource_id=str(payload.get("resource_id","")), period_start=str(payload.get("period_start","")), units=Decimal(str(payload.get("units",""))), cost=Decimal(str(payload.get("cost",""))))
                    result = self._p6_resource_write_api.save_assignment_period(value, auth_context=auth)
                except (TypeError, ValueError, ArithmeticError): return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            # RES-007: the spreadsheet's own verbs on one bucket. The plain POST above stays
            # the reference-file shape; typing, editing and deleting a planned cell are the
            # three actions the 'Edit Future Periods' box names (PDF p. 492) and go here.
            if (
                method in {"POST", "PUT", "PATCH", "DELETE"}
                and path.startswith("/api/projects/")
                and "/p6/resource-assignment-periods/" in path
            ):
                handled = self._handle_future_bucket_route(
                    method, path, session_id=session_id, now=now, body=body
                )
                if handled is not None:
                    return handled
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/resource-spreads"):
                if self._p6_resource_spread_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-spreads")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_RESOURCE_SPREAD_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_resource_spread_api.list(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    auth_context=auth,
                )
                return self._json(200, {
                    "contract_version": P6_RESOURCE_SPREAD_API_VERSION,
                    "buckets": result,
                })
            if method == "GET" and path.startswith("/api/projects/") and "/p6/resource-spreads/" in path:
                if self._p6_resource_spread_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, suffix = path.split("/p6/resource-spreads/", 1)
                project_id = prefix[len("/api/projects/"):]
                parts = suffix.rstrip("/").split("/")
                if not project_id or len(parts) != 2 or not all(parts):
                    return self._error(400, "P6_RESOURCE_SPREAD_REQUEST_INVALID", "error.request.invalid")
                spread_id, period_id = parts
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_resource_spread_api.get(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    spread_id,
                    period_id,
                    auth_context=auth,
                )
                if result is None:
                    return self._error(404, "P6_RESOURCE_SPREAD_NOT_FOUND", "error.p6.resource_spread.not_found")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/resource-spreads"):
                if self._p6_resource_spread_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/resource-spreads")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_RESOURCE_SPREAD_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return self._error(400, "P6_RESOURCE_SPREAD_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict):
                    return self._error(400, "P6_RESOURCE_SPREAD_REQUEST_INVALID", "error.request.invalid")
                try:
                    bucket = P6ResourceSpreadBucket(
                        scope=BackendScope(context.tenant_id, context.project_id, context.revision),
                        spread_id=payload.get("spread_id", ""),
                        resource_id=payload.get("resource_id", ""),
                        period_id=payload.get("period_id", ""),
                        period_start=payload.get("period_start", ""),
                        period_end=payload.get("period_end", ""),
                        spread_type=payload.get("spread_type", ""),
                        metric=payload.get("metric", ""),
                        value=__import__("decimal", fromlist=["Decimal"]).Decimal(str(payload.get("value", ""))),
                        unit=payload.get("unit"),
                        currency=payload.get("currency"),
                    )
                    result = self._p6_resource_spread_api.save(bucket, auth_context=auth)
                except (TypeError, ValueError, ArithmeticError):
                    return self._error(400, "P6_RESOURCE_SPREAD_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/change-claims"):
                if self._change_claim_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/change-claims")].rstrip("/")
                if not project_id:
                    return self._error(400, "CHANGE_CLAIM_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(payload, dict):
                        raise ValueError("CHANGE_CLAIM_REQUEST_INVALID")
                    occurred_at = datetime.fromisoformat(str(payload.get("occurred_at", "")).replace("Z", "+00:00"))
                    evidence_refs = payload.get("evidence_refs", [])
                    claim_payload = payload.get("payload", {})
                    if not isinstance(evidence_refs, list) or not isinstance(claim_payload, dict):
                        raise ValueError("CHANGE_CLAIM_REQUEST_INVALID")
                    request = ChangeClaimCreateRequest(
                        contract_version=payload.get("contract_version", ""),
                        tenant_id=context.tenant_id,
                        project_id=context.project_id,
                        resource_id=payload.get("resource_id", ""),
                        revision=payload.get("revision", -1),
                        resource_type=ChangeClaimType(payload.get("resource_type", "")),
                        status=ChangeClaimStatus(payload.get("status", "draft")),
                        actor_id=context.user_id,
                        occurred_at=occurred_at,
                        payload=claim_payload,
                        evidence_refs=tuple(evidence_refs),
                        expected_revision=payload.get("expected_revision", -1),
                        idempotency_key=payload.get("idempotency_key", ""),
                    )
                    result = self._change_claim_api.create(request, auth_context=auth)
                except (KeyError, TypeError, ValueError, OverflowError):
                    return self._error(400, "CHANGE_CLAIM_REQUEST_INVALID", "error.request.invalid")
                return self._json(201, result)
            if method == "GET" and path.startswith("/api/projects/") and "/change-claims/" in path:
                if self._change_claim_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, resource_id = path.split("/change-claims/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not resource_id or "/" in resource_id:
                    return self._error(400, "CHANGE_CLAIM_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._change_claim_api.get(
                    ChangeClaimReadRequest(
                        contract_version=P0_CHANGE_CLAIM_API_VERSION,
                        tenant_id=context.tenant_id,
                        project_id=context.project_id,
                        resource_id=resource_id,
                    ),
                    auth_context=auth,
                )
                if result is None:
                    return self._error(404, "CHANGE_CLAIM_NOT_FOUND", "error.change_claim.not_found")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/baselines"):
                if self._p6_baseline_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/baselines")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_baseline_api.list(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    auth_context=auth,
                )
                return self._json(200, {
                    "contract_version": P6_BASELINE_API_VERSION,
                    "baselines": list(result),
                })
            if (
                method == "GET"
                and path.startswith("/api/projects/")
                and "/p6/baselines/" in path
                and path.rstrip("/").endswith("/activities")
            ):
                # Stored baseline windows for the Gantt and Summary dates. This
                # is a read of the immutable baseline activity rows; nothing is
                # calculated or shifted here.
                if self._p6_baseline_activity_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, remainder = path.split("/p6/baselines/", 1)
                project_id = prefix[len("/api/projects/"):]
                parts = [part for part in remainder.split("/") if part]
                if (
                    not project_id
                    or "/" in project_id
                    or len(parts) != 2
                    or parts[1] != "activities"
                ):
                    return self._error(400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                baseline_session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(baseline_session.roles)
                try:
                    result = self._p6_baseline_activity_api.list(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        parts[0],
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                except P6BaselineActivityReadError as exc:
                    code = str(exc) or "P6_BASELINE_REQUEST_INVALID"
                    status = 404 if code == "BASELINE_NOT_FOUND" else 400
                    return self._error(status, code, "error.request.invalid")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and "/p6/baselines/" in path:
                if self._p6_baseline_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, baseline_id = path.split("/p6/baselines/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not baseline_id or "/" in baseline_id:
                    return self._error(400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_baseline_api.get(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    baseline_id,
                    auth_context=auth,
                )
                if result is None:
                    return self._error(404, "P6_BASELINE_NOT_FOUND", "error.p6.baseline.not_found")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/baselines"):
                if self._p6_baseline_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/baselines")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return self._error(400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict):
                    return self._error(400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid")
                baseline = P6Baseline(
                    scope=BackendScope(context.tenant_id, context.project_id, context.revision),
                    baseline_id=payload.get("baseline_id", ""),
                    name=payload.get("name", ""),
                    baseline_type=payload.get("baseline_type", ""),
                    source_revision=payload.get("source_revision", -1),
                    created_at=payload.get("created_at", ""),
                    notes=payload.get("notes"),
                )
                try:
                    result = self._p6_baseline_api.create(baseline, auth_context=auth)
                except P6DataLimitError as exc:
                    # G57530-01 §4 p. 39: the project already holds the number of
                    # baselines the tab allows, which the operator can read off the
                    # code rather than guess from a form error.
                    return self._error(
                        400,
                        exc.code,
                        "error.request.invalid",
                        {
                            "kind": exc.kind,
                            "limit": exc.limit,
                            "value": exc.value,
                        },
                    )
                except (TypeError, ValueError):
                    return self._error(400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and "/p6/fields/" in path:
                if self._p6_field_registry_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, registry_version = path.split("/p6/fields/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not registry_version or "/" in registry_version:
                    return self._error(400, "P6_FIELD_REGISTRY_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    return self._error(400, "P6_FIELD_REQUEST_INVALID", "error.request.invalid")
                field = P6FieldDefinition(
                    field_id=str(payload.get("field_id", "")),
                    subject_area=str(payload.get("subject_area", "")),
                    p6_field=str(payload.get("p6_field", "")),
                    display_name=str(payload.get("display_name", "")),
                    data_type=P6FieldType(str(payload.get("data_type", ""))),
                    writable=bool(payload.get("writable", False)),
                    computed=bool(payload.get("computed", False)),
                    unit=payload.get("unit"),
                    source=payload.get("source", P6_FIELD_REGISTRY_REFERENCE_PRODUCT),
                    reference_url=payload.get("reference_url", P6FieldDefinition.reference_url),
                    read_only=payload.get("read_only"),
                    filterable=payload.get("filterable"),
                    orderable=payload.get("orderable"),
                    nullable=payload.get("nullable"),
                    disposition=payload.get("disposition", P6_FIELD_REGISTRY_STATUS),
                )
                result = self._p6_field_registry_api.save_field(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    registry_version,
                    field,
                    auth_context=auth,
                )
                return self._json(200, {"contract_version": P6_FIELD_REGISTRY_API_VERSION, **result["field"]})

            if method == "GET" and path.startswith("/api/projects/") and "/p6/fields/" in path:
                if self._p6_field_registry_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, registry_version = path.split("/p6/fields/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not registry_version or "/" in registry_version:
                    return self._error(400, "P6_FIELD_REGISTRY_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                fields = self._p6_field_registry_api.list_fields(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    registry_version,
                    "Activity",
                    auth_context=auth,
                )
                return self._json(200, {
                    "contract_version": P6_FIELD_REGISTRY_API_VERSION,
                    "registry_version": registry_version,
                    "reference_product": P6_FIELD_REGISTRY_REFERENCE_PRODUCT,
                    "reference_version": P6_FIELD_REGISTRY_REFERENCE_VERSION,
                    "status": P6_FIELD_REGISTRY_STATUS,
                    "fields": [item["field"] for item in fields],
                })
            if (
                method in {"GET", "PUT"}
                and path.startswith("/api/projects/")
                and "/p6/udf-values/" in path
            ):
                if self._p6_udf_value_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                split = urlsplit(path)
                prefix, remainder = split.path.split("/p6/udf-values/", 1)
                project_id = prefix[len("/api/projects/"):]
                parts = [unquote(part) for part in remainder.split("/") if part]
                expected_parts = 3 if method == "GET" else 4
                if (
                    not project_id
                    or "/" in project_id
                    or len(parts) != expected_parts
                    or any(not part for part in parts)
                ):
                    return self._error(400, "P6_UDF_VALUE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                registry_version, object_type, object_id = parts[0], parts[1], parts[2]

                def udf_value_failure(exc: Exception) -> tuple[int, dict[str, str], bytes]:
                    if isinstance(exc, AuthorizationError):
                        return self._error(403, "P6_UDF_VALUE_PERMISSION_DENIED", "error.authorization.denied")
                    code = str(exc) or "P6_UDF_VALUE_REQUEST_INVALID"
                    status = 404 if code == "UDF_NOT_FOUND" else 409 if code in {
                        "REVISION_CONFLICT",
                        "UDF_NOT_WRITABLE",
                    } else 400
                    return self._error(status, code, "error.request.invalid")

                if method == "GET":
                    try:
                        values = self._p6_udf_value_api.read_values(
                            scope,
                            registry_version,
                            object_type,
                            object_id,
                            auth_context=auth,
                        )
                    except (AuthorizationError, P6UserDefinedFieldValuePersistenceError) as exc:
                        return udf_value_failure(exc)
                    return self._json(200, {
                        "contract_version": P6_UDF_VALUE_API_VERSION,
                        "kind": "user_defined_field_value_list",
                        "object_type": object_type.lower(),
                        "object_id": object_id,
                        "values": list(values),
                    })

                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(400, "P6_UDF_VALUE_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict) or "value" not in payload:
                    return self._error(400, "P6_UDF_VALUE_REQUEST_INVALID", "error.request.invalid")
                try:
                    saved = self._p6_udf_value_api.save_value(
                        scope,
                        registry_version,
                        object_type,
                        object_id,
                        parts[3],
                        payload.get("value"),
                        auth_context=auth,
                    )
                except (AuthorizationError, P6UserDefinedFieldValuePersistenceError) as exc:
                    return udf_value_failure(exc)
                return self._json(200, saved)
            if method == "POST" and path.startswith("/api/projects/") and "/p6/udfs/" in path:
                if self._p6_field_registry_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, registry_version = path.split("/p6/udfs/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not registry_version or "/" in registry_version:
                    return self._error(400, "P6_UDF_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    return self._error(400, "P6_UDF_REQUEST_INVALID", "error.request.invalid")
                try:
                    definition = P6UserDefinedFieldDefinition(
                        scope=BackendScope(context.tenant_id, context.project_id, context.revision),
                        registry_version=registry_version,
                        udf_id=str(payload.get("udf_id", "")),
                        subject_area=str(payload.get("subject_area", "")),
                        display_name=str(payload.get("display_name", "")),
                        data_type=P6FieldType(str(payload.get("data_type", ""))),
                        writable=bool(payload.get("writable", False)),
                        nullable=bool(payload.get("nullable", False)),
                        unit=payload.get("unit"),
                        allowed_values=tuple(payload.get("allowed_values", ())),
                    )
                except (TypeError, ValueError):
                    return self._error(400, "P6_UDF_REQUEST_INVALID", "error.request.invalid")
                result = self._p6_field_registry_api.save_udf(definition, auth_context=auth)
                return self._json(200, {"contract_version": P6_FIELD_REGISTRY_API_VERSION, **result["udf"]})

            if method == "GET" and path.startswith("/api/projects/") and "/p6/udfs/" in path:
                if self._p6_field_registry_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                # The definition editor asks for one subject area at a time. The
                # Help topic's list covers Activity, Project, Resource, Resource
                # Assignment and WBS, so the filter is a query parameter; without
                # it the route keeps the Activity default the Details pane uses.
                split = urlsplit(path)
                prefix, registry_version = split.path.split("/p6/udfs/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not registry_version or "/" in registry_version:
                    return self._error(400, "P6_UDF_REQUEST_INVALID", "error.request.invalid")
                subject_area = (
                    parse_qs(split.query, keep_blank_values=True).get("subject_area", [""])[0]
                    or "Activity"
                )
                if len(subject_area) > 80 or "\x00" in subject_area:
                    return self._error(400, "P6_UDF_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                udfs = self._p6_field_registry_api.list_udfs(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    registry_version,
                    subject_area,
                    auth_context=auth,
                )
                return self._json(200, {
                    "contract_version": P6_FIELD_REGISTRY_API_VERSION,
                    "registry_version": registry_version,
                    "udfs": [item["udf"] for item in udfs],
                })
            if (
                method in {"GET", "POST"}
                and path.startswith("/api/projects/")
                and path.endswith("/p6/formula-columns")
            ):
                if self._p6_formula_column_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/formula-columns")]
                if not project_id or "/" in project_id:
                    return self._error(400, "P6_FORMULA_COLUMN_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                if method == "GET":
                    columns = self._p6_formula_column_api.list(scope, auth_context=auth)
                    return self._json(200, {
                        "contract_version": P6_FORMULA_COLUMN_API_VERSION,
                        "kind": "formula_column_list",
                        "scope": {
                            "tenant_id": context.tenant_id,
                            "project_id": context.project_id,
                            "project_revision": context.revision,
                        },
                        "formula_columns": list(columns),
                    })
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    return self._error(400, "P6_FORMULA_COLUMN_REQUEST_INVALID", "error.request.invalid")
                formula_id = payload.get("formula_id")
                title = payload.get("title")
                expression = payload.get("expression")
                if not all(isinstance(item, str) for item in (formula_id, title, expression)):
                    return self._error(400, "P6_FORMULA_COLUMN_REQUEST_INVALID", "error.request.invalid")
                try:
                    result = self._p6_formula_column_api.create(
                        scope,
                        formula_id=formula_id,
                        title=title,
                        expression=expression,
                        auth_context=auth,
                    )
                except P6FormulaColumnError as exc:
                    return self._error(400, _stable_error_code(exc, "FORMULA_COLUMN_INVALID"), "error.request.invalid")
                return self._json(200, result)

            if method == "POST" and path.startswith("/api/projects/") and "/p6/formulas/" in path:
                if self._p6_formula_authority_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, registry_version = path.split("/p6/formulas/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not registry_version or "/" in registry_version:
                    return self._error(400, "P6_FORMULA_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict) or not isinstance(payload.get("expression"), str):
                    return self._error(400, "P6_FORMULA_REQUEST_INVALID", "error.request.invalid")
                context_field_id = payload.get("context_field_id")
                if context_field_id is not None and not isinstance(context_field_id, str):
                    return self._error(400, "P6_FORMULA_REQUEST_INVALID", "error.request.invalid")
                result = self._p6_formula_authority_api.validate(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    registry_version,
                    payload["expression"],
                    auth_context=auth,
                    context_field_id=context_field_id,
                )
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and "/p6/layouts/" in path:
                if self._p6_layout_definition_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, layout_path = path.split("/p6/layouts/", 1)
                project_id = prefix[len("/api/projects/"):]
                parts = layout_path.split("/", 1)
                if not project_id or len(parts) != 2 or not all(parts):
                    return self._error(400, "P6_LAYOUT_REQUEST_INVALID", "error.request.invalid")
                layout_scope, view_id = parts
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    return self._error(400, "INVALID_LAYOUT_REQUEST", "error.request.invalid")
                revision = int(payload.get("revision", 0))
                raw_columns = payload.get("columns", [])
                if not isinstance(raw_columns, list):
                    return self._error(400, "INVALID_LAYOUT_COLUMNS", "error.request.invalid")
                try:
                    columns = tuple(
                        layout_column_from_mapping(item) for item in raw_columns
                    )
                except P6LayoutPersistenceError:
                    return self._error(400, "INVALID_LAYOUT_COLUMNS", "error.request.invalid")
                metadata = payload.get("metadata", {})
                if not isinstance(metadata, dict):
                    return self._error(400, "INVALID_LAYOUT_METADATA", "error.request.invalid")
                layout = PersistedP6Layout(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    layout_scope,
                    view_id,
                    revision,
                    columns,
                    metadata,
                )
                try:
                    result = self._p6_layout_definition_api.save(layout, auth_context=auth)
                except P6LayoutPersistenceError as exc:
                    code = str(exc)
                    if code in {"REVISION_CONFLICT", "IMMUTABLE_LAYOUT_REVISION"}:
                        return self._error(409, code, "error.p6.layout.conflict")
                    return self._error(400, code or "INVALID_LAYOUT_REQUEST", "error.request.invalid")
                return self._json(200, {"contract_version": P6_LAYOUT_DEFINITION_API_VERSION, **result["layout"]})
            if (
                method == "GET"
                and path.startswith("/api/projects/")
                and "/p6/layouts/" in path
                and path.endswith("/default")
            ):
                if self._p6_layout_definition_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, layout_path = path.split("/p6/layouts/", 1)
                project_id = prefix[len("/api/projects/"):]
                layout_path = layout_path[:-len("/default")]
                parts = layout_path.split("/", 1)
                if not project_id or len(parts) != 2 or not all(parts):
                    return self._error(400, "P6_LAYOUT_REQUEST_INVALID", "error.request.invalid")
                layout_scope, view_id = parts
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    result = self._p6_layout_definition_api.default_layout(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        layout_scope,
                        view_id,
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                if result is None:
                    return self._error(404, "P6_LAYOUT_DEFAULT_NOT_DEFINED", "error.p6.layout.default_not_defined")
                return self._json(200, {"contract_version": P6_LAYOUT_DEFINITION_API_VERSION, **result["layout"]})
            if (
                method == "GET"
                and path.startswith("/api/projects/")
                and "/p6/layouts/" in path
                and path.endswith("/revisions")
            ):
                if self._p6_layout_definition_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, layout_path = path.split("/p6/layouts/", 1)
                project_id = prefix[len("/api/projects/"):]
                layout_path = layout_path[:-len("/revisions")]
                parts = layout_path.split("/", 1)
                if not project_id or len(parts) != 2 or not all(parts):
                    return self._error(400, "P6_LAYOUT_REQUEST_INVALID", "error.request.invalid")
                layout_scope, view_id = parts
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    result = self._p6_layout_definition_api.list_revisions(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        layout_scope,
                        view_id,
                        auth_context=auth,
                    )
                except AuthorizationError as exc:
                    return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and "/p6/layouts/" in path:
                if self._p6_layout_definition_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, layout_path = path.split("/p6/layouts/", 1)
                project_id = prefix[len("/api/projects/"):]
                parts = layout_path.split("/", 1)
                if not project_id or len(parts) != 2 or not all(parts):
                    return self._error(400, "P6_LAYOUT_REQUEST_INVALID", "error.request.invalid")
                layout_scope, view_id = parts
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_layout_definition_api.get(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    layout_scope,
                    view_id,
                    auth_context=auth,
                )
                if result is None:
                    return self._error(404, "P6_LAYOUT_NOT_FOUND", "error.p6.layout.not_found")
                return self._json(200, {"contract_version": P6_LAYOUT_DEFINITION_API_VERSION, **result["layout"]})
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/p6/codes"):
                if self._p6_code_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/codes")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED": return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_code_api.list(BackendScope(context.tenant_id, context.project_id, context.revision), auth_context=auth)
                return self._json(200, {"contract_version": P6_CODE_API_VERSION, "codes": list(result)})
            if method == "GET" and path.startswith("/api/projects/") and "/p6/codes/" in path:
                if self._p6_code_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                prefix, code_id = path.split("/p6/codes/", 1)
                project_id = prefix[len("/api/projects/"):]
                if not project_id or not code_id or "/" in code_id:
                    return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED": return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                result = self._p6_code_api.get(BackendScope(context.tenant_id, context.project_id, context.revision), code_id, auth_context=auth)
                if result is None: return self._error(404, "P6_CODE_NOT_FOUND", "error.p6.code.not_found")
                return self._json(200, result)
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/p6/codes"):
                if self._p6_code_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = path[len("/api/projects/"):-len("/p6/codes")].rstrip("/")
                if not project_id: return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED": return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                # D-731: the box the diversion just chose is the box that has to answer. The gate
                # above (:818-848) subtracts the command from a profile that lacks it, and nothing
                # added it back: `sp-project-manager` seeds "Edit Global Activity Codes"
                # (security_profiles.py:325), while an account created in the Users window carries
                # nothing but `viewer` - so a granted profile lost to the coarse role a few lines
                # later, the failure :918-930 already describes for baseline capture. An account
                # no profile has touched keeps the answer it had ("legacy-role-bridge"), so this
                # only ever moves a command the matrix grants.
                auth = self._matrix_authorized_context(
                    context, session, method=method, path=path, body=body
                )
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(payload, dict): raise ValueError
                    raw_values = payload.get("values", [])
                    if not isinstance(raw_values, list): raise ValueError
                    values = tuple(P6CodeValue(value_id=item.get("value_id", ""), value=item.get("value", ""), description=item.get("description")) for item in raw_values if isinstance(item, dict))
                    if len(values) != len(raw_values): raise ValueError
                    project_scope = BackendScope(context.tenant_id, context.project_id, context.revision)
                    # The record keeps the body's own label; the only thing asked of it here is
                    # whether that label names the tenant catalogue. An unrecognised spelling
                    # stays what it was and P6CodeDefinition.validate() refuses it, as before.
                    scope_kind = payload.get("scope_kind", "")
                    if isinstance(scope_kind, str) and scope_kind.strip().upper() == GLOBAL_SCOPE_KIND:
                        scope_kind = GLOBAL_SCOPE_KIND
                    if scope_kind == GLOBAL_SCOPE_KIND:
                        # D-731: "Global" in the body is a tenancy now, not a caption. Before
                        # this unit the line below was one, and the same payload was filed at
                        # project_scope - so a code named Global in project A was simply absent
                        # from project B. Help pp. 145-148 puts the box under Enterprise, so the
                        # row goes to the tenant catalogue and every project in the tenant reads
                        # it back through the merged list above. The ceiling is still the opened
                        # project's, which is why project_scope is passed separately.
                        definition = P6CodeDefinition(global_catalogue_scope(context.tenant_id), payload.get("code_id", ""), payload.get("name", ""), payload.get("subject_area", ""), scope_kind, payload.get("scope_key", ""), values)
                        result = self._p6_code_api.create_global(definition, project_scope=project_scope, auth_context=auth)
                        return self._json(200, result)
                    definition = P6CodeDefinition(project_scope, payload.get("code_id", ""), payload.get("name", ""), payload.get("subject_area", ""), scope_kind, payload.get("scope_key", ""), values)
                    result = self._p6_code_api.create(definition, auth_context=auth)
                # G57530-01 §4 p. 39: "Maximum activity codes per project ... Valid
                # values are 0-500" (G57535-02 p. 566). A documented administrative
                # ceiling is not a malformed form, so it keeps its own code.
                except P6DataLimitError as exc: return self._error(400, exc.code, "error.request.invalid", {"kind": exc.kind, "limit": exc.limit, "value": exc.value})
                except (TypeError, ValueError): return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "GET" and path.startswith("/api/projects/") and "/p6/code-assignments" in urlsplit(path).path:
                # Which code values are attached to which activity/resource. The
                # preference "Define how to display codes" (Help p.81) needs both
                # the value and the description, so the read is scoped by owner
                # when a single window asks for its own rows.
                if self._p6_code_assignment_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                route = urlsplit(path)
                project_id = route.path[len("/api/projects/"):-len("/p6/code-assignments")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED": return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                params = parse_qs(route.query)
                result = self._p6_code_assignment_api.list(
                    BackendScope(context.tenant_id, context.project_id, context.revision),
                    owner_type=(params.get("owner_type") or [None])[0],
                    owner_id=(params.get("owner_id") or [None])[0],
                    auth_context=auth,
                )
                return self._json(200, {"contract_version": P6_CODE_ASSIGNMENT_API_VERSION, "assignments": list(result)})
            if method == "POST" and path.startswith("/api/projects/") and urlsplit(path).path.endswith("/p6/code-assignments"):
                # Activity Details > Codes > Assign. The reference stores the pair
                # (code value, owner) as its own record, so the write goes through
                # the same canonical assignment service the dictionary read uses.
                if self._p6_code_assignment_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = urlsplit(path).path[len("/api/projects/"):-len("/p6/code-assignments")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED": return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                    if not isinstance(payload, dict): raise ValueError
                    # P6CodeAssignment stores metadata as text, and the persistence
                    # layer rejects anything else, so an empty object from the editor
                    # is normalised to "no metadata" instead of being forwarded.
                    metadata = payload.get("metadata")
                    if isinstance(metadata, dict):
                        metadata = json.dumps(metadata, sort_keys=True) if metadata else None
                    if metadata is not None and not isinstance(metadata, str): raise ValueError
                    assignment = P6CodeAssignment(BackendScope(context.tenant_id, context.project_id, context.revision), payload.get("code_id", ""), payload.get("value_id", ""), payload.get("owner_type", ""), payload.get("owner_id", ""), metadata)
                    result = self._p6_code_assignment_api.create(assignment, auth_context=auth)
                except (TypeError, ValueError): return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                return self._json(200, result)
            if method == "DELETE" and path.startswith("/api/projects/") and urlsplit(path).path.endswith("/p6/code-assignments"):
                # Activity Details > Codes > Remove (Help v26 p.145). The key is the
                # full primary key of the assignment, so an incomplete request is a
                # client bug and must not degrade into "remove every value of code X".
                if self._p6_code_assignment_api is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                route = urlsplit(path)
                project_id = route.path[len("/api/projects/"):-len("/p6/code-assignments")].rstrip("/")
                if not project_id:
                    return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                try:
                    context = self._api.open_project(session_id, project_id, now=now).context
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED": return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                session = self._api.get_session(session_id, now=now)
                auth = context.authorization_context(session.roles)
                params = parse_qs(route.query)
                # The browser transport sends a JSON body on DELETE, so the key may
                # arrive either way. Both sources are read; neither is invented.
                body_fields: dict[str, object] = {}
                if body:
                    try:
                        decoded = json.loads(body.decode("utf-8") or "{}")
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                    if not isinstance(decoded, dict):
                        return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                    body_fields = decoded

                def removal_field(name: str) -> str:
                    from_body = body_fields.get(name)
                    if isinstance(from_body, str) and from_body.strip():
                        return from_body
                    return (params.get(name) or [""])[0]

                try:
                    result = self._p6_code_assignment_api.delete(
                        BackendScope(context.tenant_id, context.project_id, context.revision),
                        removal_field("code_id"),
                        removal_field("value_id"),
                        removal_field("owner_type"),
                        removal_field("owner_id"),
                        auth_context=auth,
                    )
                except P6CodeAssignmentPersistenceError as exc:
                    if str(exc).startswith("INVALID_"):
                        return self._error(400, "P6_CODE_REQUEST_INVALID", "error.request.invalid")
                    raise
                if not result.get("removed"):
                    return self._error(404, "P6_CODE_ASSIGNMENT_NOT_FOUND", "error.p6_code_assignment.not_found")
                return self._json(200, result)
            # Remote-provider chat (mission 63841). Deliberately a SEPARATE
            # route from /ai/assistant/turn: the native assistant stays
            # deterministic and provider-free, and nothing here changes what
            # that route answers. Every tool the model requests still runs
            # through AIActionRuntime propose/execute - reads execute, writes
            # only ever become proposals awaiting human approval.
            if path.startswith("/api/projects/") and "/ai/provider/" in path:
                parts = path[len("/api/projects/"):].split("/")
                if (
                    len(parts) != 4
                    or not parts[0]
                    or parts[1:3] != ["ai", "provider"]
                    or parts[3] not in {"chat", "status"}
                ):
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                if self._ai_provider_service is None or self._ai_action_runtime is None:
                    return self._error(503, "AI_PROVIDERS_NOT_CONFIGURED", "error.ai_providers.not_configured")
                project_id = parts[0]
                if parts[3] == "status":
                    if method != "GET":
                        return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                    try:
                        authorized = self._api.authorize_project(
                            session_id, project_id, Permission.PROJECT_READ, now=now
                        )
                        session = self._api.get_session(session_id, now=now)
                    except ProjectLifecycleError as exc:
                        if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                        raise
                    status_context = AIActionRuntimeContext(
                        subject_id=session.user_id,
                        tenant_id=authorized.context.tenant_id,
                        project_id=authorized.context.project_id,
                        project_revision_id=str(authorized.context.revision),
                        roles=session.roles,
                        session_id=session.session_id,
                    )
                    return self._json(200, {
                        "contract_version": "ai-provider-status.v1",
                        "enabled": True,
                        **self._ai_provider_service.status_view(),
                        "selection": dict(self._ai_provider_service.selection_for(status_context)),
                    })
                if method != "POST":
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                if len(body) > 128_000:
                    return self._error(400, "AI_PROVIDER_REQUEST_INVALID", "error.request.invalid")
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(400, "AI_PROVIDER_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict) or set(payload).difference(
                    {"expected_revision", "message", "language", "mode", "model", "history"}
                ):
                    return self._error(400, "AI_PROVIDER_REQUEST_INVALID", "error.request.invalid")
                expected_revision = payload.get("expected_revision")
                message = payload.get("message")
                language = payload.get("language")
                mode = payload.get("mode", "auto")
                requested_model = payload.get("model")
                history_raw = payload.get("history", [])
                if (
                    isinstance(expected_revision, bool)
                    or not isinstance(expected_revision, int)
                    or expected_revision < 0
                    or not isinstance(message, str)
                    or not 1 <= len(message.strip()) <= 6000
                    or mode not in {"auto", "manual"}
                    or not (
                        requested_model is None
                        or (isinstance(requested_model, str) and 1 <= len(requested_model) <= 64)
                    )
                    or not (
                        language is None
                        or (
                            isinstance(language, str)
                            and is_valid_language_tag(language)
                            and len(language) <= 64
                        )
                    )
                    or not isinstance(history_raw, list)
                    or len(history_raw) > 12
                ):
                    return self._error(400, "AI_PROVIDER_REQUEST_INVALID", "error.request.invalid")
                provider_history = []
                history_chars = 0
                for entry in history_raw:
                    # Only plain user/assistant text is accepted from the
                    # client: tool results and reasoning are server-owned and
                    # can never be injected through this seam.
                    if (
                        not isinstance(entry, dict)
                        or set(entry) != {"role", "content"}
                        or entry.get("role") not in {"user", "assistant"}
                        or not isinstance(entry.get("content"), str)
                        or not entry["content"].strip()
                        or len(entry["content"]) > 4000
                    ):
                        return self._error(400, "AI_PROVIDER_REQUEST_INVALID", "error.request.invalid")
                    history_chars += len(entry["content"])
                    if history_chars > 12000:
                        return self._error(400, "AI_PROVIDER_REQUEST_INVALID", "error.request.invalid")
                    provider_history.append(
                        AIProviderChatMessage(role=entry["role"], content=entry["content"].strip())
                    )
                try:
                    authorized = self._api.authorize_project(
                        session_id, project_id, Permission.PROJECT_READ, now=now
                    )
                    session = self._api.get_session(session_id, now=now)
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                context = authorized.context
                can_propose = True
                try:
                    self._api.authorize_project(
                        session_id, project_id, Permission.PROJECT_WRITE, now=now
                    )
                except AuthorizationError:
                    can_propose = False
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                runtime_context = AIActionRuntimeContext(
                    subject_id=session.user_id,
                    tenant_id=context.tenant_id,
                    project_id=context.project_id,
                    project_revision_id=str(context.revision),
                    roles=session.roles,
                    session_id=session.session_id,
                )
                # WP-B (63844 G3): the spending gate, asked AFTER the project
                # license still holds and BEFORE anything can reach a provider
                # — no selection is remembered, no token is consumed on a
                # denial. Fail-closed: a broken hook denies the turn.
                entitlement = evaluate_ai_entitlement(
                    self._ai_usage_entitlements,
                    tenant_id=context.tenant_id,
                    subject_id=session.user_id,
                    project_id=context.project_id,
                )
                if not entitlement.allowed:
                    self._ai_action_runtime.record_request_event(
                        runtime_context,
                        "provider_turn_entitlement_denied",
                        metadata={
                            "reason": entitlement.reason[:120],
                            "source": entitlement.source[:64],
                        },
                    )
                    return self._error(
                        403, "AI_USAGE_NOT_ENTITLED", "error.ai_usage.not_entitled"
                    )
                if expected_revision != context.revision:
                    self._ai_action_runtime.record_request_event(
                        runtime_context,
                        "provider_turn_stale_revision",
                        metadata={
                            "expected_revision": expected_revision,
                            "current_revision": context.revision,
                        },
                    )
                    return self._error(
                        409, "AI_ASSISTANT_STALE_REVISION", "error.conflict.stale_revision"
                    )
                # Audit metadata only; the prompt text is never stored as an
                # audit event, same as the native assistant route.
                self._ai_action_runtime.record_request_event(
                    runtime_context,
                    "provider_turn_requested",
                    metadata={
                        "mode": mode,
                        "requested_model": requested_model or "",
                        "message_length": len(message.strip()),
                        "can_propose": can_propose,
                    },
                )
                self._ai_provider_service.remember_selection(
                    runtime_context, mode, requested_model if mode == "manual" else None
                )
                turn_result = self._ai_provider_service.run(
                    runtime_context,
                    user_text=message.strip(),
                    history=tuple(provider_history),
                    mode=mode,
                    requested_model=requested_model,
                    allow_mutations=can_propose,
                )
                self._ai_action_runtime.record_request_event(
                    runtime_context,
                    "provider_turn_answered" if turn_result.kind in {"answer", "truncated"} else "provider_turn_failed",
                    metadata={
                        "kind": turn_result.kind,
                        "provider_id": turn_result.provider_id,
                        "model_id": turn_result.model_id,
                        "steps": turn_result.steps,
                        "tool_calls": len(turn_result.tool_trace),
                        "proposals_created": len(turn_result.pending_proposals),
                        "switched_provider": bool(turn_result.switched_from),
                        "total_tokens": turn_result.usage.total_tokens,
                    },
                )
                http_status = 200
                if turn_result.kind == "unavailable":
                    http_status = 503
                elif turn_result.kind == "failed":
                    http_status = 502
                return self._json(http_status, {
                    "contract_version": "ai-provider-chat.v1",
                    "language": language.strip() if isinstance(language, str) else None,
                    "selection": dict(self._ai_provider_service.selection_for(runtime_context)),
                    **turn_result.as_dict(),
                })
            if path.startswith("/api/projects/") and "/ai/assistant/turn" in path:
                parts = path[len("/api/projects/"):].split("/")
                if len(parts) != 4 or not parts[0] or parts[1:] != ["ai", "assistant", "turn"]:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                if method != "POST":
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                if self._ai_action_runtime is None or self._ai_assistant_orchestrator is None:
                    return self._error(503, "AI_ASSISTANT_NOT_CONFIGURED", "error.ai_assistant.not_configured")
                # Bound parsing work before decoding attacker-controlled JSON.
                if len(body) > 128_000:
                    return self._error(400, "AI_ASSISTANT_REQUEST_INVALID", "error.request.invalid")
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(400, "AI_ASSISTANT_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict) or set(payload).difference(
                    {"expected_revision", "message", "language", "history"}
                ):
                    return self._error(400, "AI_ASSISTANT_REQUEST_INVALID", "error.request.invalid")
                expected_revision = payload.get("expected_revision")
                message = payload.get("message")
                language = payload.get("language")
                history_raw = payload.get("history", [])
                if not isinstance(history_raw, list) or len(history_raw) > 12:
                    return self._error(400, "AI_ASSISTANT_REQUEST_INVALID", "error.request.invalid")
                history = []
                history_chars = 0
                for entry in history_raw:
                    if (
                        not isinstance(entry, dict)
                        or set(entry) != {"role", "content"}
                        or not isinstance(entry.get("role"), str)
                        or entry.get("role") not in {"user", "assistant"}
                        or not isinstance(entry.get("content"), str)
                        or not entry["content"].strip()
                        or len(entry["content"]) > 4000
                    ):
                        return self._error(400, "AI_ASSISTANT_REQUEST_INVALID", "error.request.invalid")
                    history_content = entry["content"].strip()
                    history_chars += len(history_content)
                    if history_chars > 12000:
                        return self._error(400, "AI_ASSISTANT_REQUEST_INVALID", "error.request.invalid")
                    history.append({"role": entry["role"], "content": history_content})
                if (
                    isinstance(expected_revision, bool)
                    or not isinstance(expected_revision, int)
                    or expected_revision < 0
                    or not isinstance(message, str)
                    or not 1 <= len(message.strip()) <= 6000
                    or not is_valid_language_tag(language)
                    or len(language) > 64
                ):
                    return self._error(400, "AI_ASSISTANT_REQUEST_INVALID", "error.request.invalid")
                project_id = parts[0]
                try:
                    # Conversation is available to readers; proposal creation is a
                    # separate write capability and is exposed only after write authorization.
                    authorized = self._api.authorize_project(
                        session_id, project_id, Permission.PROJECT_READ, now=now
                    )
                    session = self._api.get_session(session_id, now=now)
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                context = authorized.context
                can_propose = True
                try:
                    self._api.authorize_project(
                        session_id, project_id, Permission.PROJECT_WRITE, now=now
                    )
                except AuthorizationError:
                    can_propose = False
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                runtime_context = AIActionRuntimeContext(
                    subject_id=session.user_id,
                    tenant_id=context.tenant_id,
                    project_id=context.project_id,
                    project_revision_id=str(context.revision),
                    roles=session.roles,
                    session_id=session.session_id,
                )
                if expected_revision != context.revision:
                    self._ai_action_runtime.record_request_event(
                        runtime_context,
                        "assistant_turn_stale_revision",
                        metadata={
                            "expected_revision": expected_revision,
                            "current_revision": context.revision,
                        },
                    )
                    return self._error(
                        409, "AI_ASSISTANT_STALE_REVISION", "error.conflict.stale_revision"
                    )
                # Audit metadata only; never persist the user's prompt as part of an audit event.
                self._ai_action_runtime.record_request_event(
                    runtime_context,
                    "assistant_turn_requested",
                    metadata={
                        "language": language.strip(),
                        "message_length": len(message.strip()),
                        "can_propose": can_propose,
                    },
                )
                try:
                    turn = self._ai_assistant_orchestrator.turn(
                        runtime_context,
                        user_message=message.strip(),
                        language=language.strip(),
                        history=tuple(history),
                        allow_mutations=can_propose,
                    )
                except AIAssistantProviderError as exc:
                    self._ai_action_runtime.record_request_event(
                        runtime_context,
                        "assistant_turn_failed",
                        metadata={"reason_code": exc.code},
                    )
                    raise
                proposal = turn.proposal
                proposal_payload = None
                if proposal is not None:
                    proposal_payload = {
                        "proposal_id": proposal.proposal.proposal_id,
                        "tool_name": proposal.proposal.tool_name,
                        "action": proposal.proposal.action,
                        "status": proposal.status,
                        "requires_human_approval": proposal.proposal.requires_human_approval,
                        "requested_by": proposal.proposal.requested_by,
                        "evidence_refs": list(proposal.proposal.evidence_refs),
                        "project_revision_id": proposal.proposal.project_revision_id,
                        "resource_domain": proposal.proposal.resource_domain,
                        "payload": dict(proposal.payload),
                        "result": None if proposal.result is None else dict(proposal.result),
                        "created_at": proposal.created_at.isoformat(),
                        "updated_at": proposal.updated_at.isoformat(),
                        "decided_by": proposal.decided_by,
                        "is_stale": proposal.proposal.project_revision_id != runtime_context.project_revision_id,
                    }
                self._ai_action_runtime.record_request_event(
                    runtime_context,
                    "assistant_turn_completed",
                    proposal_id=None if proposal is None else proposal.proposal.proposal_id,
                    metadata={
                        "kind": turn.kind,
                        "proposal_created": proposal is not None,
                    },
                )
                return self._json(200, {
                    "contract_version": "ai-assistant-turn.v1",
                    "kind": turn.kind,
                    "message": turn.message,
                    # Additive to v1: the reason a request stayed a clarification, and
                    # the language the sentence was answered in. A client can neither
                    # recover the former from prose nor direction from its own setting.
                    "code": turn.code,
                    "language": turn.language,
                    "proposal": proposal_payload,
                })
            if path.startswith("/api/projects/") and "/ai/actions/" in path:
                if self._ai_action_runtime is None:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                if method not in {"GET", "POST"}:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                parts = path[len("/api/projects/"):].split("/")
                if not parts or not parts[0] or parts[1:3] != ["ai", "actions"]:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                project_id = parts[0]
                if method == "GET":
                    if len(parts) == 4 and parts[3] == "proposals":
                        read_operation = "list"
                        read_proposal_id = None
                    elif len(parts) == 5 and parts[3] == "proposals" and parts[4]:
                        read_operation = "get"
                        read_proposal_id = parts[4]
                    elif len(parts) == 4 and parts[3] == "tools":
                        read_operation = "tools"
                        read_proposal_id = None
                    else:
                        return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                    # Proposal payloads may contain actionable or sensitive project changes.
                    # Only project editors can inspect them; execution still rechecks the
                    # exact AI tool grant and the current revision independently.
                    try:
                        authorized = self._api.authorize_project(
                            session_id, project_id, Permission.PROJECT_WRITE, now=now
                        )
                        session = self._api.get_session(session_id, now=now)
                    except ProjectLifecycleError as exc:
                        if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                        raise
                    context = authorized.context
                    runtime_context = AIActionRuntimeContext(
                        subject_id=session.user_id,
                        tenant_id=context.tenant_id,
                        project_id=context.project_id,
                        project_revision_id=str(context.revision),
                        roles=session.roles,
                        session_id=session.session_id,
                    )
                    if read_operation == "tools":
                        return self._json(
                            200, self._ai_action_tools_catalog(context, session)
                        )
                    if read_operation == "list":
                        records = self._ai_action_runtime.list_proposals(runtime_context)
                    else:
                        records = (self._ai_action_runtime.get_proposal(runtime_context, read_proposal_id or ""),)
                    proposals = []
                    for record in records:
                        proposals.append({
                            "proposal_id": record.proposal.proposal_id,
                            "tool_name": record.proposal.tool_name,
                            "action": record.proposal.action,
                            "status": record.status,
                            "requires_human_approval": record.proposal.requires_human_approval,
                            "requested_by": record.proposal.requested_by,
                            "evidence_refs": list(record.proposal.evidence_refs),
                            "project_revision_id": record.proposal.project_revision_id,
                            "resource_domain": record.proposal.resource_domain,
                            "payload": dict(record.payload),
                            "result": None if record.result is None else dict(record.result),
                            "created_at": record.created_at.isoformat(),
                            "updated_at": record.updated_at.isoformat(),
                            "decided_by": record.decided_by,
                            "is_stale": record.proposal.project_revision_id != runtime_context.project_revision_id,
                        })
                    if read_operation == "get":
                        return self._json(200, {
                            "contract_version": "ai-action-runtime.v1",
                            "proposal": proposals[0],
                        })
                    return self._json(200, {
                        "contract_version": "ai-action-runtime.v1",
                        "proposals": proposals,
                    })
                operation = None
                proposal_id = None
                if len(parts) == 4 and parts[3] == "proposals":
                    operation = "propose"
                elif len(parts) == 6 and parts[3] == "proposals" and parts[4] and parts[5] in {"decision", "execute"}:
                    operation = parts[5]
                    proposal_id = parts[4]
                else:
                    return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    return self._error(400, "AI_ACTION_REQUEST_INVALID", "error.request.invalid")
                if not isinstance(payload, dict):
                    return self._error(400, "AI_ACTION_REQUEST_INVALID", "error.request.invalid")
                expected_revision = payload.get("expected_revision")
                if (
                    isinstance(expected_revision, bool)
                    or not isinstance(expected_revision, int)
                    or expected_revision < 0
                ):
                    return self._error(400, "AI_ACTION_REQUEST_INVALID", "error.request.invalid")
                try:
                    authorized = self._api.authorize_project(
                        session_id, project_id, Permission.PROJECT_WRITE, now=now
                    )
                    session = self._api.get_session(session_id, now=now)
                except ProjectLifecycleError as exc:
                    if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                        return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
                    raise
                context = authorized.context
                runtime_context = AIActionRuntimeContext(
                    subject_id=session.user_id,
                    tenant_id=context.tenant_id,
                    project_id=context.project_id,
                    project_revision_id=str(context.revision),
                    roles=session.roles,
                    session_id=session.session_id,
                )
                if expected_revision != context.revision:
                    self._ai_action_runtime.record_request_event(
                        runtime_context,
                        "stale_expected_revision",
                        proposal_id=proposal_id,
                        metadata={
                            "operation": operation,
                            "expected_revision": expected_revision,
                            "current_revision": context.revision,
                        },
                    )
                    return self._error(409, "AI_ACTION_PROPOSAL_STALE_REVISION", "error.conflict.stale_revision")
                if operation == "propose":
                    tool_name = payload.get("tool_name")
                    action_payload = payload.get("payload")
                    evidence_refs = payload.get("evidence_refs", [])
                    if (
                        not isinstance(tool_name, str)
                        or not tool_name.strip()
                        or not isinstance(action_payload, dict)
                        or not isinstance(evidence_refs, list)
                        or any(not isinstance(ref, str) or not ref.strip() for ref in evidence_refs)
                    ):
                        return self._error(400, "AI_ACTION_REQUEST_INVALID", "error.request.invalid")
                    record = self._ai_action_runtime.propose(
                        runtime_context,
                        tool_name=tool_name,
                        payload=action_payload,
                        evidence_refs=tuple(evidence_refs),
                    )
                    return self._json(201, {
                        "contract_version": "ai-action-runtime.v1",
                        "status": record.status,
                        "proposal": {
                            "proposal_id": record.proposal.proposal_id,
                            "tool_name": record.proposal.tool_name,
                            "action": record.proposal.action,
                            "requires_human_approval": record.proposal.requires_human_approval,
                            "requested_by": record.proposal.requested_by,
                            "evidence_refs": list(record.proposal.evidence_refs),
                            "project_revision_id": record.proposal.project_revision_id,
                            "resource_domain": record.proposal.resource_domain,
                            "payload": dict(record.payload),
                            "created_at": record.created_at.isoformat(),
                            "updated_at": record.updated_at.isoformat(),
                            "decided_by": record.decided_by,
                            "is_stale": False,
                        },
                    })
                if operation == "decision":
                    approved = payload.get("approved")
                    if not isinstance(approved, bool):
                        return self._error(400, "AI_ACTION_REQUEST_INVALID", "error.request.invalid")
                    record = self._ai_action_runtime.decide(
                        runtime_context, proposal_id or "", approved=approved
                    )
                    return self._json(200, {
                        "contract_version": "ai-action-runtime.v1",
                        "proposal_id": record.proposal.proposal_id,
                        "status": record.status,
                        "decided_by": record.decided_by,
                    })
                record = self._ai_action_runtime.execute(runtime_context, proposal_id or "")
                return self._json(200, {
                    "contract_version": "ai-action-runtime.v1",
                    "proposal_id": record.proposal.proposal_id,
                    "status": record.status,
                    "result": None if record.result is None else dict(record.result),
                })
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/open"):
                project_id = path[len("/api/projects/"):-len("/open")]
                if not project_id:
                    return self._error(400, "PROJECT_ID_REQUIRED", "error.project.id_required")
                response = self._api.open_project(session_id, project_id, now=now)
                return self._json(200, {"context": response.context.document()})
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/checkout"):
                project_id = path[len("/api/projects/"):-len("/checkout")].rstrip("/")
                if not project_id or "/" in project_id:
                    return self._error(400, "PROJECT_ID_REQUIRED", "error.project.id_required")
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    return self._error(400, "PROJECT_REQUEST_INVALID", "error.request.invalid")
                if "checked_out" not in payload:
                    return self._error(400, "PROJECT_CHECKOUT_STATE_INVALID", "error.request.invalid")
                project = self._api.set_project_checkout(
                    session_id,
                    project_id,
                    checked_out=payload.get("checked_out"),
                    expected_revision=payload.get("expected_revision"),
                    now=now,
                )
                return self._json(200, {
                    "contract_version": "project-checkout-api.v1",
                    "project": asdict(project),
                })
            if method == "POST" and path.startswith("/api/projects/") and path.endswith("/status"):
                project_id = path[len("/api/projects/"):-len("/status")].rstrip("/")
                if not project_id or "/" in project_id:
                    return self._error(400, "PROJECT_ID_REQUIRED", "error.project.id_required")
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    return self._error(400, "PROJECT_REQUEST_INVALID", "error.request.invalid")
                project = self._api.set_project_status(
                    session_id,
                    project_id,
                    status=payload.get("status"),
                    expected_revision=payload.get("expected_revision"),
                    now=now,
                )
                return self._json(200, {
                    "contract_version": "project-status-api.v1",
                    "project": asdict(project),
                })
            if method == "GET" and path.startswith("/api/projects/") and path.endswith("/status-history"):
                project_id = path[len("/api/projects/"):-len("/status-history")].rstrip("/")
                if not project_id or "/" in project_id:
                    return self._error(400, "PROJECT_ID_REQUIRED", "error.project.id_required")
                events = self._api.project_status_history(session_id, project_id, now=now)
                return self._json(200, {
                    "contract_version": "project-status-api.v1",
                    "events": [
                        {
                            "event_id": event.event_id,
                            "tenant_id": event.tenant_id,
                            "project_id": event.project_id,
                            "from_status": event.from_status,
                            "to_status": event.to_status,
                            "actor_user_id": event.actor_user_id,
                            "recorded_at": event.recorded_at.isoformat(),
                            "settings_revision": event.settings_revision,
                        }
                        for event in events
                    ],
                })
            if (
                method == "GET"
                and path.startswith("/api/projects/")
                and path.endswith("/defaults-history")
            ):
                project_id = path[
                    len("/api/projects/"):-len("/defaults-history")
                ].rstrip("/")
                if not project_id or "/" in project_id:
                    return self._error(
                        400, "PROJECT_ID_REQUIRED", "error.project.id_required"
                    )
                events = self._api.project_defaults_history(
                    session_id, project_id, now=now
                )
                return self._json(200, {
                    "contract_version": "project-defaults-history-api.v1",
                    "events": [
                        {
                            "event_id": event.event_id,
                            "tenant_id": event.tenant_id,
                            "project_id": event.project_id,
                            "activity_id": event.activity_id,
                            "applied_activity_type": event.applied_activity_type,
                            "applied_percent_complete_type": (
                                event.applied_percent_complete_type
                            ),
                            "applied_duration_type": event.applied_duration_type,
                            "applied_cost_account_id": event.applied_cost_account_id,
                            "actor_user_id": event.actor_user_id,
                            "recorded_at": (
                                event.recorded_at.isoformat()
                                if event.recorded_at is not None
                                else ""
                            ),
                        }
                        for event in events
                    ],
                })
            if method == "POST" and path == "/api/projects":
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    return self._error(400, "PROJECT_REQUEST_INVALID", "error.request.invalid")
                try:
                    response = self._api.create_project(
                        session_id,
                        str(payload.get("project_id", "")),
                        str(payload.get("name", "")),
                        description=payload.get("description", ""),
                        start_date=payload.get("start_date"),
                        date_system=payload.get("date_system", "gregorian"),
                        primary_calendar_id=payload.get("primary_calendar_id"),
                        business_domain=payload.get("business_domain", ""),
                        obs_responsible_manager=payload.get("obs_responsible_manager", ""),
                        website_url=payload.get("website_url", ""),
                        default_activity_type=payload.get(
                            "default_activity_type", "Task Dependent"
                        ),
                        default_percent_complete_type=payload.get(
                            "default_percent_complete_type", "DURATION"
                        ),
                        default_duration_type=payload.get(
                            "default_duration_type", "Fixed Duration & Units"
                        ),
                        default_cost_account_id=payload.get("default_cost_account_id", ""),
                        obs_id=payload.get("obs_id", ""),
                        activity_id_prefix=payload.get("activity_id_prefix", ""),
                        activity_id_suffix=payload.get("activity_id_suffix", ""),
                        activity_id_increment=payload.get("activity_id_increment", 10),
                        increment_activity_id=payload.get("increment_activity_id", False),
                        now=now,
                    )
                except ProjectLifecycleError:
                    # Every labelled lifecycle refusal (a missing id, a missing name,
                    # an id longer than the tenant's ceiling, a missing OBS node) keeps
                    # travelling to the handler that already answers it, unchanged.
                    raise
                except ValueError as exc:
                    # A project id that is already taken in this tenant is the one
                    # refusal the stores raise as a bare ValueError, from both
                    # repositories: preview/storage.py:1559 and the pre-check in
                    # postgres_project_lifecycle.py:create_for_user. It is neither a
                    # bad request shape (400) nor a server fault (503): the resource the
                    # client named already exists and nothing was written, so 409 with
                    # the stable code, retryable false, and no new project. Any other
                    # ValueError keeps its previous route-wide answer.
                    if _stable_error_code(exc, "") != "PROJECT_ALREADY_EXISTS":
                        raise
                    return self._error(
                        409, "PROJECT_ALREADY_EXISTS", "error.project.already_exists"
                    )
                self._record_audit(
                    tenant_id=response.context.tenant_id,
                    project_id=response.context.project_id,
                    actor_user_id=response.context.user_id,
                    action="project.create",
                    entity_kind="project",
                    entity_id=response.context.project_id,
                    detail={
                        "project_id": response.context.project_id,
                        "name": str(payload.get("name", "")),
                    },
                )
                return self._json(201, {"context": response.context.document()})
            if method == "PATCH" and path.startswith("/api/projects/") and path.count("/") == 3:
                project_id = path[len("/api/projects/"):]
                if not project_id:
                    return self._error(400, "PROJECT_ID_REQUIRED", "error.project.id_required")
                payload = json.loads(body.decode("utf-8") or "{}")
                if not isinstance(payload, dict):
                    return self._error(400, "PROJECT_REQUEST_INVALID", "error.request.invalid")
                project = self._api.update_project(
                    session_id,
                    project_id,
                    name=payload.get("name", ""),
                    description=payload.get("description", ""),
                    start_date=payload.get("start_date"),
                    date_system=payload.get("date_system", "gregorian"),
                    primary_calendar_id=payload.get("primary_calendar_id"),
                    business_domain=(
                        payload["business_domain"]
                        if "business_domain" in payload
                        else None
                    ),
                    obs_responsible_manager=(
                        payload["obs_responsible_manager"]
                        if "obs_responsible_manager" in payload
                        else None
                    ),
                    website_url=(
                        payload["website_url"] if "website_url" in payload else None
                    ),
                    default_activity_type=(
                        payload["default_activity_type"]
                        if "default_activity_type" in payload
                        else None
                    ),
                    default_percent_complete_type=(
                        payload["default_percent_complete_type"]
                        if "default_percent_complete_type" in payload
                        else None
                    ),
                    default_duration_type=(
                        payload["default_duration_type"]
                        if "default_duration_type" in payload
                        else None
                    ),
                    default_cost_account_id=(
                        payload["default_cost_account_id"]
                        if "default_cost_account_id" in payload
                        else None
                    ),
                    obs_id=(
                        payload["obs_id"] if "obs_id" in payload else None
                    ),
                    activity_id_prefix=(
                        payload["activity_id_prefix"]
                        if "activity_id_prefix" in payload
                        else None
                    ),
                    activity_id_suffix=(
                        payload["activity_id_suffix"]
                        if "activity_id_suffix" in payload
                        else None
                    ),
                    activity_id_increment=(
                        payload["activity_id_increment"]
                        if "activity_id_increment" in payload
                        else None
                    ),
                    increment_activity_id=(
                        payload["increment_activity_id"]
                        if "increment_activity_id" in payload
                        else None
                    ),
                    expected_revision=payload.get("expected_revision"),
                    now=now,
                )
                self._record_audit(
                    tenant_id=project.tenant_id,
                    project_id=project.project_id,
                    actor_user_id=self._api.get_session(
                        session_id, now=now
                    ).user_id,
                    action="project.update",
                    entity_kind="project",
                    entity_id=project.project_id,
                    detail={
                        "project_id": project.project_id,
                        "revision": project.revision,
                    },
                )
                return self._json(200, {"project": asdict(project)})
            if method == "DELETE" and path.startswith("/api/projects/") and path.count("/") == 3:
                project_id = path[len("/api/projects/"):]
                if not project_id:
                    return self._error(400, "PROJECT_ID_REQUIRED", "error.project.id_required")
                # SC-41: Help v26 answers the source-delete question directly - "Q. What
                # happens to the reflection when I delete the source project? A. The link is
                # deleted from the source project field in the reflection" (pages.txt:15648-
                # 15649, printed footer "Page 24 of 61") - and the profile box that lets anyone
                # do it is "Delete Projects option … enable users to delete, cut, and paste
                # projects within the EPS node" (pages.txt:26363, printed "Page 34 of 49").
                # The lifecycle service has owned that behaviour since SC-40; this is the route
                # that makes it reachable, so the answer can be witnessed rather than unit
                # tested. Everything about the deletion is the service's decision: project-admin
                # authority, the shared-reference refusal, and the repository's own
                # can-this-store-delete answer. The matrix box is spent upstream in
                # ``privilege_gates.route_privilege``.
                actor_user_id = self._api.get_session(session_id, now=now).user_id
                result = self._api.delete_project(session_id, project_id, now=now)
                self._record_audit(
                    tenant_id=str(result.get("tenant_id", "")),
                    project_id=project_id,
                    actor_user_id=actor_user_id,
                    action="project.delete",
                    entity_kind="project",
                    entity_id=project_id,
                    detail={
                        "project_id": project_id,
                        "removed": result.get("removed") or {},
                    },
                )
                return self._json(200, {"deleted": True, "result": result})
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        except SessionError as exc:
            return self._error(401, _stable_error_code(exc, "SESSION_INVALID"), "error.session.invalid")
        except AuthorizationError as exc:
            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
        except AIAssistantProviderError as exc:
            code = exc.code
            if code == "AI_ASSISTANT_ACTION_NOT_ALLOWED":
                status = 403
            elif code == "AI_ASSISTANT_REQUEST_INVALID":
                status = 400
            elif code in {
                "AI_ASSISTANT_PROVIDER_UNAVAILABLE",
                "AI_ASSISTANT_PROVIDER_RATE_LIMITED",
                "AI_ASSISTANT_PROVIDER_CONFIGURATION_INVALID",
            }:
                status = 503
            else:
                status = 502
            return self._error(status, code, "error.ai_assistant.request_failed")
        except AIActionRuntimeError as exc:
            code = str(exc)
            status = 400
            if code in {"AI_TOOL_NOT_PERMITTED", "AI_ACTION_PERMISSION_CHECK_FAILED"}:
                status = 403
            elif code == "AI_ACTION_PROPOSAL_NOT_FOUND":
                status = 404
            elif code in {
                "AI_ACTION_PROPOSAL_STALE_REVISION",
                "AI_ACTION_PROPOSAL_NOT_PENDING",
                "AI_ACTION_PROPOSAL_NOT_APPROVED",
                "AI_ACTION_PROPOSAL_ID_CONFLICT",
                "AI_ACTION_IDEMPOTENCY_KEY_REUSE",
                "AI_ACTION_EXECUTION_OUTCOME_UNCERTAIN",
                "AI_ACTION_EXECUTION_PRECONDITION_FAILED",
            }:
                status = 409
            elif code == "AI_ACTION_EXECUTION_FAILED":
                status = 502
            elif code.startswith("AI_ACTION_AUDIT_") or code in {
                "AI_ACTION_PROPOSAL_PERSISTENCE_FAILED",
                "AI_ACTION_EXECUTION_RESULT_NOT_PERSISTED",
                "AI_ACTION_EXECUTION_STATE_NOT_PERSISTED",
                "AI_ACTION_EXECUTION_RESERVATION_FAILED",
                "AI_ACTION_IDEMPOTENCY_RESULT_NOT_PERSISTED",
                "AI_ACTION_IDEMPOTENCY_RESULT_INVALID",
                "AI_ACTION_TRANSACTION_FAILED",
            }:
                status = 500
            return self._error(status, code, "error.ai_action.request_failed")
        except ProjectLifecycleError as exc:
            code = str(exc)
            if code == "PROJECT_REVISION_CONFLICT":
                return self._error(409, code, "error.project.revision_conflict")
            if code == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(403, code, "error.authorization.denied")
            if code == "PROJECT_STATUS_INVALID":
                return self._error(400, code, "error.project.status_invalid")
            if code in {"PROJECT_CHECKED_OUT_BY_OTHER", "PROJECT_CHECKOUT_CONFLICT"}:
                return self._error(409, code, "error.project.checkout_conflict")
            if code == "PROJECT_STATUS_READBACK_MISMATCH":
                return self._error(500, code, "error.project.status_readback")
            if code == "PROJECT_SHARED_REFERENCE_READ_ONLY":
                # Nothing was deleted and the project stays exactly where it was. The
                # refusal is about the data's nature rather than a missing grant, which is
                # the same reading the scenario menu takes (DEC-013).
                return self._error(403, code, "error.authorization.denied")
            if code == "PROJECT_DELETE_UNAVAILABLE":
                # A composition whose project store cannot delete: saying so with 503 keeps
                # the project present instead of pretending a half-removal succeeded.
                return self._error(503, code, "error.resource.unavailable")
            return self._error(400, code, "error.project.lifecycle")
        except (ValueError, json.JSONDecodeError) as exc:
            return self._error(
                400, _stable_error_code(exc, "INVALID_REQUEST"), "error.request.invalid"
            )
        except TypeError:
            return self._error(500, "INTERNAL_ERROR", "error.internal")

    # ------------------------------------------------------------------
    # ENG-KEY-K013: File > Select Project Portfolio (Alt-F, L)
    #
    # Help describes the portfolio as a filter over the projects the account can already
    # open ("Only projects in the selected portfolio are available in the Open Project
    # table", pages.txt:33562; the procedure is pages.txt:6750-6759), and CUBI has no
    # per-portfolio grant model - the authoring side is settled as MENU_ABSENT_BY_PRODUCT_
    # DECISION on K071 - so this family stores one session preference and invents no
    # privilege page. The read rides the ordinary project read it narrows.
    # ------------------------------------------------------------------

    def _portfolio_key(self, session_id: str) -> str:
        """The session's current portfolio, defaulting to Help's unfiltered row."""

        if self._portfolio_store is None:
            return ALL_PORTFOLIO_KEY
        try:
            key = self._portfolio_store.get(session_id=session_id)
        except PortfolioSelectionError:
            return ALL_PORTFOLIO_KEY
        return str(key or ALL_PORTFOLIO_KEY)

    def _portfolio_visible(self, session_id: str, projects: object) -> list[object]:
        """``projects`` narrowed by the session's choice.

        A stored key that no longer names a real bucket - the domain was renamed or the
        last project in it deleted - answers as :data:`ALL_PORTFOLIO_KEY`, which is exactly
        what ``GET /api/session/portfolio`` reports as ``current``. The list and the
        picker can therefore never disagree about what is being shown.
        """

        listed = list(projects or ())
        key = self._portfolio_key(session_id)
        if key == ALL_PORTFOLIO_KEY:
            return listed
        if not is_known_portfolio(derive_portfolios(listed), key):
            return listed
        return list(filter_projects(listed, key))

    def _handle_session_portfolio(
        self,
        method: str,
        session_id: str,
        *,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, object], bytes]:
        listing = self._api.list_projects(session_id, now=now)
        projects = list(listing.projects)
        if method == "GET":
            return self._json(
                200,
                portfolio_payload(
                    projects=projects,
                    current_key=self._portfolio_key(session_id),
                    persisted=self._portfolio_store is not None,
                ),
            )
        if self._portfolio_store is None:
            # Refusing beats remembering the choice only inside this worker: a picker that
            # narrows the list for one request and forgets it on the next is worse than an
            # unavailable one, and the client says so instead of showing a stale filter.
            return self._error(
                503, "PORTFOLIO_STORE_UNAVAILABLE", "error.portfolio.unavailable"
            )
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(400, "PORTFOLIO_REQUEST_INVALID", "error.request.invalid")
        requested = payload.get("portfolio_key") if isinstance(payload, dict) else None
        if not isinstance(requested, str) or not requested.strip():
            return self._error(400, "PORTFOLIO_REQUEST_INVALID", "error.request.invalid")
        key = requested.strip()
        options = derive_portfolios(projects)
        if not is_known_portfolio(options, key):
            # Only a portfolio this session can actually open is storable, so the write
            # cannot park the session on an empty project list.
            return self._error(
                400,
                "PORTFOLIO_KEY_UNKNOWN",
                "error.portfolio.unknown",
                {"portfolio_key": key, "known": [option.key for option in options]},
            )
        try:
            stored = self._portfolio_store.set(
                session_id=session_id, portfolio_key=key, now=now
            )
        except PortfolioSelectionError as exc:
            return self._error(400, str(exc), "error.request.invalid")
        return self._json(
            200,
            portfolio_payload(
                projects=projects, current_key=str(stored), persisted=True
            ),
        )

    # The owner-facing project-collaboration contract. One membership row is the
    # whole answer to "who is on this project and at which level", so this family
    # writes that row and never a role.
    PROJECT_COLLABORATION_CONTRACT_VERSION = "project-collaboration-http.v1"
    _COLLABORATION_REQUEST_CODES = (
        "PROJECT_MEMBER_TARGET_REQUIRED",
        "PROJECT_ACCESS_LEVEL_INVALID",
        "PROJECT_ACCESS_LEVEL_REQUIRED",
        "PROJECT_WBS_SCOPE_INVALID",
        "ACCOUNT_TYPE_INVALID",
    )

    def _handle_project_collaboration_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, object], bytes] | None:
        """Route the project owner\'s collaboration surface over HTTP.

        Three account types decide *who you are*; the routes here decide what one
        Pro User may do inside one project: Read, Write or Limited WBS Read, plus
        the two independent management flags and the WBS branch roots that narrow
        a Limited WBS Read. Every call is re-authorized from the stored
        membership row on the way in - never from a flag in the request - so
        hiding this panel in the browser is not what protects a project, and a
        revoked collaborator is out on the very next request.

        A path outside ``/collaboration/members`` returns ``None``, which keeps
        every other route family answering exactly as it did before.
        """

        if not path.startswith("/api/projects/") or "/collaboration/members" not in path:
            return None
        head, _, tail = path.partition("/collaboration/members")
        project_id = head[len("/api/projects/"):]
        if not project_id or "/" in project_id:
            return self._collaboration_request_invalid()
        try:
            payload = json.loads(body.decode("utf-8") or "{}") if body else {}
        except (UnicodeDecodeError, ValueError):
            return self._collaboration_request_invalid()
        if not isinstance(payload, dict):
            return self._collaboration_request_invalid()
        if (
            payload.get("contract_version", self.PROJECT_COLLABORATION_CONTRACT_VERSION)
            != self.PROJECT_COLLABORATION_CONTRACT_VERSION
        ):
            return self._error(
                400,
                "PROJECT_COLLABORATION_CONTRACT_UNSUPPORTED",
                "error.request.invalid",
            )
        parts = [segment for segment in tail.strip("/").split("/") if segment]
        if len(parts) > 1 and parts[1] != "wbs-scope":
            return self._collaboration_request_invalid()
        session = self._api.get_session(session_id, now=now)

        def document(kind: str, **fields: object) -> tuple[int, dict[str, object], bytes]:
            return self._json(
                200,
                {
                    "contract_version": self.PROJECT_COLLABORATION_CONTRACT_VERSION,
                    "kind": kind,
                    "project_id": project_id,
                    **fields,
                },
            )

        def collaboration_roots(default: object = None) -> tuple[str, ...]:
            """The branch list as the owner stated it, never as a split string.

            A JSON body should carry a list. A comma-separated string is accepted
            because the dialog posts one; anything else is a request error rather
            than a grant over someone\'s project data.
            """

            raw_roots = payload.get("wbs_roots", default)
            if raw_roots is None:
                return ()
            if isinstance(raw_roots, str):
                return tuple(
                    part.strip()
                    for part in raw_roots.replace(";", ",").split(",")
                    if part.strip()
                )
            if isinstance(raw_roots, (list, tuple)):
                return tuple(str(part) for part in raw_roots if str(part).strip())
            raise ValueError("PROJECT_WBS_SCOPE_INVALID")

        try:
            if method == "GET" and not parts:
                members = self._api.list_project_members(session_id, project_id, now=now)
                return document("project_collaboration_members", members=list(members))
            if method == "POST" and not parts:
                target_user_id = str(payload.get("target_user_id") or "").strip()
                grant = self._api.invite_project_member(
                    session_id,
                    project_id,
                    target_user_id=target_user_id,
                    level=str(payload.get("level") or ""),
                    can_manage_members=bool(payload.get("can_manage_members", False)),
                    can_manage_settings=bool(payload.get("can_manage_settings", False)),
                    wbs_roots=collaboration_roots(),
                    now=now,
                )
                self._record_audit(
                    tenant_id=session.tenant_id,
                    project_id=project_id,
                    actor_user_id=session.user_id,
                    action="project.member.grant",
                    entity_kind="collaboration",
                    entity_id=target_user_id,
                    detail={"level": grant.get("level"), "wbs_roots": list(grant.get("wbs_roots") or ())},
                )
                status, headers, raw = document(
                    "project_collaboration_grant", grant=grant
                )
                return (201, headers, raw)
            if method == "PATCH" and len(parts) == 1:
                target_user_id = parts[0]
                current = self._collaboration_grant(
                    session_id, project_id, target_user_id, now=now
                )
                if current is None:
                    return self._error(
                        404,
                        "PROJECT_COLLABORATION_MEMBER_NOT_FOUND",
                        "error.resource.not_found",
                    )
                level = payload.get("level")
                if level is None:
                    level = current.get("level") or ""
                    if not level:
                        # The row predates the decision, so no level is implied by
                        # an edit of the flags alone: the owner has to state one.
                        return self._error(
                            400,
                            "PROJECT_ACCESS_LEVEL_REQUIRED",
                            "error.request.invalid",
                        )
                grant = self._api.invite_project_member(
                    session_id,
                    project_id,
                    target_user_id=target_user_id,
                    level=str(level),
                    can_manage_members=(
                        bool(payload["can_manage_members"])
                        if "can_manage_members" in payload
                        else bool(current.get("can_manage_members"))
                    ),
                    can_manage_settings=(
                        bool(payload["can_manage_settings"])
                        if "can_manage_settings" in payload
                        else bool(current.get("can_manage_settings"))
                    ),
                    wbs_roots=collaboration_roots(tuple(current.get("wbs_roots") or ())),
                    now=now,
                )
                self._record_audit(
                    tenant_id=session.tenant_id,
                    project_id=project_id,
                    actor_user_id=session.user_id,
                    action="project.member.update",
                    entity_kind="collaboration",
                    entity_id=target_user_id,
                    detail={"level": grant.get("level"), "wbs_roots": list(grant.get("wbs_roots") or ())},
                )
                return document("project_collaboration_grant", grant=grant)
            if method == "DELETE" and len(parts) == 1:
                revocation = self._api.revoke_project_member(
                    session_id, project_id, target_user_id=parts[0], now=now
                )
                self._record_audit(
                    tenant_id=session.tenant_id,
                    project_id=project_id,
                    actor_user_id=session.user_id,
                    action="project.member.revoke",
                    entity_kind="collaboration",
                    entity_id=parts[0],
                    detail={"revoked": bool(revocation.get("revoked"))},
                )
                return document("project_collaboration_revocation", revocation=revocation)
            if method == "PUT" and len(parts) == 2 and parts[1] == "wbs-scope":
                if "wbs_roots" not in payload:
                    return self._collaboration_request_invalid()
                grant = self._api.set_project_member_wbs_scope(
                    session_id,
                    project_id,
                    target_user_id=parts[0],
                    wbs_roots=collaboration_roots(),
                    now=now,
                )
                self._record_audit(
                    tenant_id=session.tenant_id,
                    project_id=project_id,
                    actor_user_id=session.user_id,
                    action="project.member.wbs_scope",
                    entity_kind="collaboration",
                    entity_id=parts[0],
                    detail={"wbs_roots": list(grant.get("wbs_roots") or ())},
                )
                return document("project_collaboration_grant", grant=grant)
        except AuthorizationError as exc:
            code = _stable_error_code(exc, "AUTHORIZATION_DENIED")
            if code in self._COLLABORATION_REQUEST_CODES:
                return self._error(400, code, "error.request.invalid")
            self._record_audit(
                tenant_id=session.tenant_id,
                project_id=project_id,
                actor_user_id=session.user_id,
                action="project.collaboration.denied",
                entity_kind="security",
                entity_id=code,
                detail={"project_id": project_id},
            )
            return self._error(403, code, "error.authorization.denied")
        except ProjectLifecycleError as exc:
            code = str(exc)
            if code == "PROJECT_COLLABORATION_UNAVAILABLE":
                return self._error(503, code, "error.resource.unavailable")
            if code == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(
                    403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied"
                )
            return self._error(
                400,
                _stable_error_code(exc, "PROJECT_COLLABORATION_REQUEST_INVALID"),
                "error.request.invalid",
            )
        except (TypeError, KeyError):
            return self._error(500, "INTERNAL_ERROR", "error.internal")
        return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")

    def _collaboration_request_invalid(self) -> tuple[int, dict[str, object], bytes]:
        return self._error(
            400, "PROJECT_COLLABORATION_REQUEST_INVALID", "error.request.invalid"
        )

    def _collaboration_grant(
        self,
        session_id: str,
        project_id: str,
        target_user_id: str,
        *,
        now: datetime,
    ) -> dict[str, object] | None:
        """The stored row for one collaborator, read through the same authorization.

        :meth:`ProjectLifecycleService.project_members` already refuses a caller
        without the member-management grant, so a PATCH cannot be used to probe a
        row the actor may not list.
        """

        for grant in self._api.list_project_members(session_id, project_id, now=now):
            if grant.get("user_id") == target_user_id:
                return dict(grant)
        return None


    def _handle_earned_value_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Route one versioned project EVM measurement over the Shared Core.

        The request selects the baseline, Data Date, currency and explicit EVM
        settings only. Planned values, progress, actuals, expenses and
        assignment costs are always read from persisted facts; the boundary
        never accepts a client-computed earned value.
        """
        if method != "POST" or not path.startswith("/api/projects/"):
            return None
        marker = "/p6/earned-value"
        if not path.endswith(marker):
            return None
        project_id = path[len("/api/projects/"):-len(marker)]
        if not project_id or "/" in project_id:
            return self._error(
                400, "EVM_REQUEST_INVALID", "error.request.invalid"
            )
        if self._p6_earned_value_read_api is None:
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        try:
            context = self._api.open_project(
                session_id, project_id, now=now
            ).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            raise
        session = self._api.get_session(session_id, now=now)
        auth = context.authorization_context(session.roles)
        scope = BackendScope(
            context.tenant_id, context.project_id, context.revision
        )
        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(
                400, "EVM_REQUEST_INVALID", "error.request.invalid"
            )
        if not isinstance(payload, dict):
            return self._error(
                400, "EVM_REQUEST_INVALID", "error.request.invalid"
            )
        try:
            self._reject_unknown_keys(
                payload,
                {
                    "contract_version",
                    "baseline_id",
                    "data_date",
                    "currency",
                    "etc_method",
                    "performance_factor",
                    "settings",
                },
                "EVM_REQUEST_UNKNOWN_FIELD",
            )
            baseline_id = self._evm_required_string(
                payload, "baseline_id", "EVM_BASELINE_ID_REQUIRED"
            )
            currency = self._evm_required_string(
                payload, "currency", "EVM_CURRENCY_REQUIRED"
            )
            data_date = self._evm_date(payload.get("data_date"))
            etc_method = payload.get("etc_method")
            if etc_method is not None and (
                not isinstance(etc_method, str) or not etc_method.strip()
            ):
                raise P6EarnedValueReadModelError("EVM_ETC_METHOD_INVALID")
            performance_factor = payload.get("performance_factor")
            if isinstance(performance_factor, bool) or (
                performance_factor is not None
                and not isinstance(performance_factor, (str, int, float))
            ):
                raise P6EarnedValueReadModelError(
                    "EVM_PERFORMANCE_FACTOR_INVALID"
                )
            result = self._p6_earned_value_read_api.get(
                scope,
                baseline_id,
                data_date=data_date,
                currency=currency,
                auth_context=auth,
                etc_method=etc_method,
                performance_factor=performance_factor,
                settings=self._evm_settings(payload.get("settings")),
                contract_version=payload.get(
                    "contract_version", P6_EARNED_VALUE_READ_MODEL_VERSION
                ),
            )
        except AuthorizationError as exc:
            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
        except P6EarnedValueReadModelError as exc:
            return self._evm_error(exc)
        except (
            P6BaselineActivityPersistenceError,
            P6ActivityPeriodActualPersistenceError,
            P6ExpensePersistenceError,
            P6ResourceAssignmentPersistenceError,
            WBSPersistenceError,
            ProjectScheduleSettingsPersistenceError,
        ) as exc:
            code = str(exc)
            if code == "REVISION_CONFLICT":
                return self._error(409, code, "error.p6.evm.conflict")
            return self._error(400, code, "error.p6.evm.invalid")
        return self._json(200, result)

    def _handle_earned_value_period_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Route one financial-period Earned Value series over stored facts.

        Only the baseline, currency, Data Date and explicit EVM settings are
        accepted. Period planned value is time-phased by the shared EVM core at
        each stored period end; period actual cost is summed from stored period
        actuals. Historical per-period Earned Value is not accepted from the
        client or fabricated server-side.
        """
        if method != "POST" or not path.startswith("/api/projects/"):
            return None
        marker = "/p6/earned-value/periods"
        if not path.endswith(marker):
            return None
        project_id = path[len("/api/projects/"):-len(marker)]
        if not project_id or "/" in project_id:
            return self._error(
                400, "EVM_REQUEST_INVALID", "error.request.invalid"
            )
        if self._p6_earned_value_period_api is None:
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        try:
            context = self._api.open_project(
                session_id, project_id, now=now
            ).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            raise
        session = self._api.get_session(session_id, now=now)
        auth = context.authorization_context(session.roles)
        scope = BackendScope(
            context.tenant_id, context.project_id, context.revision
        )
        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(
                400, "EVM_REQUEST_INVALID", "error.request.invalid"
            )
        if not isinstance(payload, dict):
            return self._error(
                400, "EVM_REQUEST_INVALID", "error.request.invalid"
            )
        try:
            self._reject_unknown_keys(
                payload,
                {
                    "contract_version",
                    "baseline_id",
                    "currency",
                    "data_date",
                    "etc_method",
                    "performance_factor",
                    "settings",
                },
                "EVM_REQUEST_UNKNOWN_FIELD",
            )
            baseline_id = self._evm_required_string(
                payload, "baseline_id", "EVM_BASELINE_ID_REQUIRED"
            )
            currency = payload.get("currency")
            if currency is not None and (
                not isinstance(currency, str) or not currency.strip()
            ):
                raise P6EarnedValueReadModelError("EVM_CURRENCY_REQUIRED")
            raw_data_date = payload.get("data_date")
            data_date = (
                None
                if raw_data_date is None
                else self._evm_date(raw_data_date)
            )
            etc_method = payload.get("etc_method")
            if etc_method is not None and (
                not isinstance(etc_method, str) or not etc_method.strip()
            ):
                raise P6EarnedValueReadModelError("EVM_ETC_METHOD_INVALID")
            performance_factor = payload.get("performance_factor")
            if isinstance(performance_factor, bool) or (
                performance_factor is not None
                and not isinstance(performance_factor, (str, int, float))
            ):
                raise P6EarnedValueReadModelError(
                    "EVM_PERFORMANCE_FACTOR_INVALID"
                )
            result = self._p6_earned_value_period_api.get(
                scope,
                baseline_id,
                auth_context=auth,
                currency=currency,
                data_date=data_date,
                etc_method=etc_method,
                performance_factor=performance_factor,
                settings=self._evm_settings(payload.get("settings")),
                contract_version=payload.get(
                    "contract_version", P6_EARNED_VALUE_PERIOD_SERIES_VERSION
                ),
            )
        except AuthorizationError as exc:
            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
        except P6EarnedValuePeriodSeriesError as exc:
            code = str(exc)
            if code == "EVM_FINANCIAL_PERIODS_EMPTY":
                return self._error(
                    404, code, "error.p6.financial_period.not_found"
                )
            if code in {
                "EVM_BASELINE_CURRENCY_MIXED",
                "EVM_PERIOD_PLANNED_VALUE_DECREASED",
            }:
                return self._error(409, code, "error.p6.evm.conflict")
            return self._error(400, code, "error.p6.evm.invalid")
        except P6EarnedValueReadModelError as exc:
            return self._evm_error(exc)
        except (
            P6BaselineActivityPersistenceError,
            P6ActivityPeriodActualPersistenceError,
            P6ExpensePersistenceError,
            P6ResourceAssignmentPersistenceError,
            WBSPersistenceError,
            ProjectScheduleSettingsPersistenceError,
        ) as exc:
            code = str(exc)
            if code == "REVISION_CONFLICT":
                return self._error(409, code, "error.p6.evm.conflict")
            return self._error(400, code, "error.p6.evm.invalid")
        return self._json(200, result)

    def _handle_cash_flow_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Route one read-only project cash-flow projection over shared facts.

        The request only selects the reporting window, currency and grouping.
        Planned and actual amounts are always summed from persisted expenses by
        the shared read model; the boundary never accepts client-computed
        buckets.
        """
        if method != "GET" or not path.startswith("/api/projects/"):
            return None
        split = urlsplit(path)
        marker = "/cost/cash-flow"
        if not split.path.endswith(marker):
            return None
        project_id = split.path[len("/api/projects/"):-len(marker)]
        if not project_id or "/" in project_id:
            return self._error(
                400, "CASH_FLOW_REQUEST_INVALID", "error.request.invalid"
            )
        if self._p6_cash_flow_api is None:
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        try:
            context = self._api.open_project(
                session_id, project_id, now=now
            ).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            raise
        session = self._api.get_session(session_id, now=now)
        auth = context.authorization_context(session.roles)
        scope = BackendScope(
            context.tenant_id, context.project_id, context.revision
        )
        query = {
            key: values[-1]
            for key, values in parse_qs(
                split.query, keep_blank_values=True
            ).items()
        }
        try:
            payload = self._p6_cash_flow_api.read(
                scope,
                from_date=query.get("from_date"),
                to_date=query.get("to_date"),
                currency=query.get("currency"),
                granularity=query.get("granularity") or "MONTH",
                group_by=query.get("group_by") or "NONE",
                auth_context=auth,
                contract_version=query.get(
                    "contract_version", P6_CASH_FLOW_READ_MODEL_VERSION
                ),
            )
        except AuthorizationError as exc:
            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
        except P6CashFlowReadModelError as exc:
            return self._error(400, str(exc), "error.request.invalid")
        return self._json(200, payload)

    @staticmethod
    def _reject_unknown_keys(
        payload: Mapping[str, object],
        allowed: set[str],
        code: str,
    ) -> None:
        if set(payload) - allowed:
            raise P6EarnedValueReadModelError(code)

    @staticmethod
    def _evm_required_string(
        payload: Mapping[str, object], key: str, code: str
    ) -> str:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise P6EarnedValueReadModelError(code)
        return value

    @classmethod
    def _evm_date(
        cls, value: object, code: str = "EVM_DATA_DATE_INVALID"
    ) -> date:
        if not isinstance(value, str):
            raise P6EarnedValueReadModelError(code)
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise P6EarnedValueReadModelError(code) from exc

    @classmethod
    def _evm_decimal(cls, value: object, code: str) -> Decimal:
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise P6EarnedValueReadModelError(code)
        try:
            result = Decimal(str(value))
        except (ArithmeticError, ValueError) as exc:
            raise P6EarnedValueReadModelError(code) from exc
        if not result.is_finite():
            raise P6EarnedValueReadModelError(code)
        return result

    @classmethod
    def _evm_settings(cls, value: object) -> P6EarnedValueSettings | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise P6EarnedValueReadModelError("EVM_SETTINGS_INVALID")
        cls._reject_unknown_keys(
            value,
            {
                "technique_overrides",
                "wbs_milestones",
                "pv_buckets",
                "pv_curves",
            },
            "EVM_SETTINGS_UNKNOWN_FIELD",
        )
        try:
            return P6EarnedValueSettings(
                technique_overrides=cls._evm_technique_overrides(
                    value.get("technique_overrides", [])
                ),
                wbs_milestones=cls._evm_wbs_milestones(
                    value.get("wbs_milestones", [])
                ),
                pv_buckets=cls._evm_pv_buckets(value.get("pv_buckets", [])),
                pv_curves=cls._evm_pv_curves(value.get("pv_curves", [])),
            )
        except EarnedValueSourceError as exc:
            raise P6EarnedValueReadModelError(str(exc)) from exc

    @classmethod
    def _evm_items(cls, value: object, code: str) -> tuple[dict, ...]:
        if not isinstance(value, list):
            raise P6EarnedValueReadModelError(code)
        items: list[dict] = []
        for item in value:
            if not isinstance(item, dict):
                raise P6EarnedValueReadModelError(code)
            items.append(item)
        return tuple(items)

    @classmethod
    def _evm_technique_overrides(
        cls, value: object
    ) -> tuple[EarnedValueTechniqueOverride, ...]:
        rows: list[EarnedValueTechniqueOverride] = []
        for item in cls._evm_items(value, "EVM_TECHNIQUE_OVERRIDE_INVALID"):
            cls._reject_unknown_keys(
                item,
                {"wbs_id", "technique"},
                "EVM_TECHNIQUE_OVERRIDE_INVALID",
            )
            rows.append(
                EarnedValueTechniqueOverride(
                    cls._evm_required_string(
                        item,
                        "wbs_id",
                        "EVM_TECHNIQUE_OVERRIDE_WBS_ID_INVALID",
                    ),
                    cls._evm_required_string(
                        item,
                        "technique",
                        "EVM_TECHNIQUE_UNSUPPORTED",
                    ),
                )
            )
        return tuple(rows)

    @classmethod
    def _evm_wbs_milestones(
        cls, value: object
    ) -> tuple[EarnedValueWBSMilestone, ...]:
        rows: list[EarnedValueWBSMilestone] = []
        for item in cls._evm_items(value, "EVM_WBS_MILESTONE_INVALID"):
            cls._reject_unknown_keys(
                item,
                {"wbs_id", "milestone_id", "weight", "completed"},
                "EVM_WBS_MILESTONE_INVALID",
            )
            completed = item.get("completed", False)
            if not isinstance(completed, bool):
                raise P6EarnedValueReadModelError(
                    "EVM_WBS_MILESTONE_COMPLETED_INVALID"
                )
            rows.append(
                EarnedValueWBSMilestone(
                    cls._evm_required_string(
                        item,
                        "wbs_id",
                        "EVM_WBS_MILESTONE_WBS_ID_INVALID",
                    ),
                    cls._evm_required_string(
                        item,
                        "milestone_id",
                        "EVM_WBS_MILESTONE_ID_INVALID",
                    ),
                    cls._evm_decimal(
                        item.get("weight"),
                        "EVM_WBS_MILESTONE_WEIGHT_INVALID",
                    ),
                    completed,
                )
            )
        return tuple(rows)

    @classmethod
    def _evm_pv_buckets(
        cls, value: object
    ) -> tuple[EarnedValuePVBucket, ...]:
        rows: list[EarnedValuePVBucket] = []
        for item in cls._evm_items(value, "EVM_PV_BUCKET_INVALID"):
            cls._reject_unknown_keys(
                item,
                {"activity_id", "period_start", "period_finish", "value"},
                "EVM_PV_BUCKET_INVALID",
            )
            rows.append(
                EarnedValuePVBucket(
                    cls._evm_required_string(
                        item,
                        "activity_id",
                        "EVM_PV_BUCKET_ACTIVITY_ID_INVALID",
                    ),
                    cls._evm_date(
                        item.get("period_start"), "EVM_PV_BUCKET_PERIOD_INVALID"
                    ),
                    cls._evm_date(
                        item.get("period_finish"), "EVM_PV_BUCKET_PERIOD_INVALID"
                    ),
                    cls._evm_decimal(
                        item.get("value"), "EVM_PV_BUCKET_VALUE_INVALID"
                    ),
                )
            )
        return tuple(rows)

    @classmethod
    def _evm_pv_curves(
        cls, value: object
    ) -> tuple[EarnedValuePVCurve, ...]:
        rows: list[EarnedValuePVCurve] = []
        for item in cls._evm_items(value, "EVM_PV_CURVE_INVALID"):
            cls._reject_unknown_keys(
                item,
                {"activity_id", "curve_id", "points"},
                "EVM_PV_CURVE_INVALID",
            )
            points: list[EarnedValuePVCurvePoint] = []
            for point in cls._evm_items(
                item.get("points"), "EVM_PV_CURVE_POINTS_INVALID"
            ):
                cls._reject_unknown_keys(
                    point,
                    {"offset_percent", "cumulative_percent"},
                    "EVM_PV_CURVE_POINTS_INVALID",
                )
                points.append(
                    EarnedValuePVCurvePoint(
                        cls._evm_decimal(
                            point.get("offset_percent"),
                            "EVM_PV_CURVE_OFFSET_INVALID",
                        ),
                        cls._evm_decimal(
                            point.get("cumulative_percent"),
                            "EVM_PV_CURVE_CUMULATIVE_INVALID",
                        ),
                    )
                )
            rows.append(
                EarnedValuePVCurve(
                    cls._evm_required_string(
                        item,
                        "activity_id",
                        "EVM_PV_CURVE_ACTIVITY_ID_INVALID",
                    ),
                    cls._evm_required_string(
                        item, "curve_id", "EVM_PV_CURVE_ID_INVALID"
                    ),
                    tuple(points),
                )
            )
        return tuple(rows)

    @classmethod
    def _evm_error(
        cls, exc: P6EarnedValueReadModelError
    ) -> tuple[int, dict[str, str], bytes]:
        code = str(exc)
        if code.startswith("EVM_BASELINE_ACTIVITIES_EMPTY:"):
            return cls._error(404, code, "error.p6.baseline.not_found")
        if code == "REVISION_CONFLICT" or code in {
            "EVM_PROJECT_CALENDAR_REQUIRED",
            "EVM_PROJECT_CALENDAR_UNRESOLVED",
        }:
            return cls._error(409, code, "error.p6.evm.conflict")
        if code.startswith(
            (
                "EVM_ACTUAL_CURRENCY_MISMATCH",
                "EVM_EXPENSE_CURRENCY_MISMATCH",
                "EVM_ASSIGNMENT_CURRENCY_MISMATCH",
            )
        ):
            return cls._error(409, code, "error.p6.evm.conflict")
        return cls._error(400, code, "error.p6.evm.invalid")

    @classmethod
    def _future_bucket_error(
        cls, exc: FuturePeriodError
    ) -> tuple[int, dict[str, str], bytes]:
        """Map a typed-cell refusal to the status the grid's behaviour implies.

        PDF p. 248: with an interval of Week the finer buckets "are not editable", which is
        a state of the user preference rather than a malformed cell, so it answers 409. A
        cell this vocabulary cannot read is a bad request and reports its own code, which
        is the same code the client-side graying function refuses.
        """

        code = exc.code
        if code in {"BUCKET_INTERVAL_NOT_EDITABLE", "BUCKET_FIELD_NOT_EDITABLE"}:
            return cls._error(409, code, "error.p6.future_bucket.not_editable")
        return cls._error(400, code, "error.p6.future_bucket.invalid")

    def _handle_future_bucket_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Enter, modify, spread or delete one future-period bucket (RES-007).

        The route family mirrors the verbs the 'Edit Future Periods' box grants (PDF p.
        492: "enter, modify, and delete future period assignment values in the Planned
        Units and Remaining (Early) Units fields of the Resource Usage Spreadsheet") plus
        the even spread of an entered total (PDF p. 247):

        * ``POST   .../p6/resource-assignment-periods/plan`` - type one bucket;
        * ``POST   .../p6/resource-assignment-periods/spread`` - spread a total over buckets;
        * ``PUT`` / ``PATCH .../p6/resource-assignment-periods/<assignment>/<period>`` -
          re-type the bucket the user edited;
        * ``DELETE .../p6/resource-assignment-periods/<assignment>/<period>`` - remove it.

        No arithmetic happens here. Conversion to the assignment's own Unit/Time, the
        interval refusal, the Planned/Remaining mirror and the *Manual* curve stamp all
        live behind :meth:`P6ResourceWriteAPI.plan_future_bucket`, so a posted cell cannot
        talk around the rule that grays it in the grid. The Calculations-tab link option is read
        from the stored project settings rather than from the request - that is audit decision
        D6, closed by the reader below - while the activity's not-started state still arrives on
        the request, which the matrix row keeps as its residual.
        """

        marker = "/p6/resource-assignment-periods/"
        if method not in {"POST", "PUT", "PATCH", "DELETE"}:
            return None
        prefix, suffix = path.split(marker, 1)
        project_id = prefix[len("/api/projects/"):]
        parts = [item for item in suffix.rstrip("/").split("/") if item]
        if method == "POST":
            if parts not in (["plan"], ["spread"]):
                return None
        elif len(parts) != 2:
            return None
        if self._p6_resource_write_api is None:
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        if not project_id or "/" in project_id:
            return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
        try:
            context = self._api.open_project(session_id, project_id, now=now).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(
                    403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied"
                )
            raise
        session = self._api.get_session(session_id, now=now)
        auth = context.authorization_context(session.roles)
        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
        if not isinstance(payload, dict):
            return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
        scope = BackendScope(context.tenant_id, context.project_id, context.revision)
        timescale = str(payload.get("timescale") or "day")
        interval = str(payload.get("interval") or DEFAULT_TIME_DISTRIBUTED_INTERVAL)
        # Help Ch.16 printed p.13 of 79 puts the Planned/Remaining mirror on the project's
        # Calculations tab, and every page that describes the behaviour calls it "the
        # project-level setting" (pages.txt:12496, :12917, :13020, :13519). The option is
        # therefore read from the stored settings record rather than from this request: a bucket
        # write cannot link two series for a project that never opted in, and a project that
        # opted in keeps the link whatever the grid happens to send. A project with no settings
        # record has an unmarked checkbox (pages.txt:39734-39736), which is `False`.
        if "link_planned_and_at_completion" in payload:
            return self._error(
                400,
                "LINK_PLANNED_AND_AT_COMPLETION_IS_A_PROJECT_SETTING",
                "error.request.invalid",
            )
        try:
            stored_settings = (
                self._p6_schedule_snapshot_api.get_settings(scope, auth_context=auth)
                if self._p6_schedule_snapshot_api is not None
                else None
            )
        except ProjectScheduleSettingsPersistenceError as exc:
            return self._error(400, str(exc) or "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
        link_planned_and_at_completion = bool(
            (stored_settings or {}).get("link_planned_and_at_completion", False)
        )
        try:
            if method == "DELETE":
                # PDF p. 492's "delete": the repository protects a bucket a reference file
                # wrote, so this leg cannot erase provenance.
                result = self._p6_resource_write_api.delete_future_bucket(
                    scope=scope,
                    assignment_id=parts[0],
                    period_start=parts[1],
                    auth_context=auth,
                )
            elif parts == ["spread"]:
                result = self._p6_resource_write_api.spread_future_buckets(
                    scope=scope,
                    assignment_id=str(payload.get("assignment_id") or ""),
                    total_units=payload.get("total_units"),
                    period_starts=tuple(
                        str(item) for item in payload.get("period_starts") or ()
                    ),
                    planned_cost=payload.get("planned_cost"),
                    timescale=timescale,
                    interval=interval,
                    auth_context=auth,
                )
            else:
                typed = method in {"PUT", "PATCH"}
                result = self._p6_resource_write_api.plan_future_bucket(
                    scope=scope,
                    assignment_id=parts[0] if typed else str(payload.get("assignment_id") or ""),
                    period_start=parts[1] if typed else str(payload.get("period_start") or ""),
                    # ``units`` is the legacy name of the same planned series on the plain
                    # POST above; a cell typed in neither is refused, never invented.
                    planned_units=payload.get(
                        "planned_units", payload.get("units")
                    ),
                    planned_cost=payload.get("planned_cost"),
                    remaining_units=payload.get("remaining_units"),
                    remaining_cost=payload.get("remaining_cost"),
                    timescale=timescale,
                    interval=interval,
                    link_planned_and_at_completion=link_planned_and_at_completion,
                    not_started=bool(payload.get("not_started", False)),
                    auth_context=auth,
                )
        except FuturePeriodError as exc:
            return self._future_bucket_error(exc)
        except ValueError as exc:
            code = str(exc)
            if code == "IMMUTABLE_RESOURCE_ASSIGNMENT_PERIOD_VALUE":
                return self._error(
                    409, code, "error.resource_assignment.immutable_conflict"
                )
            if code == "RESOURCE_ASSIGNMENT_WRITE_SERVICE_NOT_CONFIGURED":
                return self._error(503, code, "error.resource_assignment.unavailable")
            if code in {"RESOURCE_ASSIGNMENT_NOT_FOUND", "RESOURCE_NOT_FOUND"}:
                return self._error(
                    404, code, "error.p6.resource_assignment_period.not_found"
                )
            if code == "REVISION_CONFLICT":
                return self._error(409, code, "error.resource_assignment.revision_conflict")
            return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
        except (TypeError, ArithmeticError):
            return self._error(400, "P6_RESOURCE_REQUEST_INVALID", "error.request.invalid")
        return self._json(200, result)

    def _handle_baseline_capture_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Capture the current calculated schedule as a new immutable baseline."""
        marker = "/p6/baselines/capture"
        if method != "POST" or not path.startswith("/api/projects/"):
            return None
        if not path.endswith(marker):
            return None
        project_id = path[len("/api/projects/"): -len(marker)].rstrip("/")
        if not project_id or "/" in project_id:
            return self._error(
                400, "P6_BASELINE_CAPTURE_REQUEST_INVALID", "error.request.invalid"
            )
        if self._p6_baseline_capture_api is None:
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        try:
            context = self._api.open_project(session_id, project_id, now=now).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            raise
        session = self._api.get_session(session_id, now=now)
        auth = self._matrix_authorized_context(
            context, session, method=method, path=path, body=body
        )
        scope = BackendScope(context.tenant_id, context.project_id, context.revision)
        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(
                400, "P6_BASELINE_CAPTURE_REQUEST_INVALID", "error.request.invalid"
            )
        if not isinstance(payload, dict):
            return self._error(
                400, "P6_BASELINE_CAPTURE_REQUEST_INVALID", "error.request.invalid"
            )
        allowed = {
            "contract_version",
            "expected_revision",
            "baseline_id",
            "name",
            "baseline_type",
            "notes",
            "currency",
            "earned_value_technique",
        }
        if set(payload) - allowed:
            return self._error(
                400, "P6_BASELINE_CAPTURE_REQUEST_INVALID", "error.request.invalid"
            )
        try:
            result = self._p6_baseline_capture_api.capture(
                scope,
                baseline_id=payload.get("baseline_id", ""),
                name=payload.get("name", ""),
                expected_revision=payload.get("expected_revision"),
                auth_context=auth,
                baseline_type=payload.get("baseline_type", "USER_SELECTED"),
                notes=payload.get("notes"),
                currency=payload.get("currency"),
                # No technique in the body is the tab's case, not a choice of Activity
                # Percent Complete: the capture stamps the stored Earned Value default
                # (ch. 12 printed p. 7 of 49, ch. 14 printed p. 57 of 187).
                earned_value_technique=payload.get("earned_value_technique"),
                contract_version=payload.get(
                    "contract_version", P6_BASELINE_CAPTURE_API_VERSION
                ),
            )
        except AuthorizationError as exc:
            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
        except P6BaselineCaptureError as exc:
            return self._baseline_capture_error(exc)
        except (
            P6BaselinePersistenceError,
            P6BaselineActivityPersistenceError,
        ) as exc:
            code = str(exc)
            if code in {
                "REVISION_CONFLICT",
                "IMMUTABLE_BASELINE",
                "IMMUTABLE_BASELINE_ACTIVITIES",
            }:
                return self._error(409, code, "error.p6.baseline.capture.conflict")
            return self._error(400, code, "error.p6.baseline.capture.invalid")
        self._record_audit(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            actor_user_id=session.user_id,
            action="baseline.capture",
            entity_kind="baseline",
            entity_id=str(result.get("baseline_id", payload.get("baseline_id", ""))),
            detail={
                "project_id": context.project_id,
                "baseline_id": result.get(
                    "baseline_id", payload.get("baseline_id", "")
                ),
                "name": payload.get("name", ""),
                "replayed": bool(result.get("replayed", False)),
            },
        )
        return self._json(200 if result["replayed"] else 201, result)

    @classmethod
    def _baseline_capture_error(
        cls, exc: P6BaselineCaptureError
    ) -> tuple[int, dict[str, str], bytes]:
        code = str(exc)
        if code == "BASELINE_CAPTURE_SCHEDULE_SNAPSHOT_MISSING":
            return cls._error(404, code, "error.p6.baseline.capture.not_found")
        if code.startswith("BASELINE_CAPTURE_ACTIVITY_NOT_FOUND:"):
            return cls._error(404, code, "error.p6.baseline.capture.not_found")
        if code in {
            "BASELINE_CAPTURE_TARGET_EXISTS",
            "BASELINE_CAPTURE_STALE_REVISION",
            "BASELINE_CAPTURE_NO_MEASURABLE_ACTIVITIES",
        } or code.startswith(
            (
                "BASELINE_CAPTURE_CURRENCY_MISMATCH:",
                "BASELINE_CAPTURE_CURRENCY_AMBIGUOUS:",
            )
        ):
            return cls._error(409, code, "error.p6.baseline.capture.conflict")
        return cls._error(400, code, "error.p6.baseline.capture.invalid")

    def _handle_baseline_role_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Route BAS-01 summary-role assignment and cross-project conversion."""
        marker = "/p6/baselines/"
        if not path.startswith("/api/projects/") or marker not in path:
            return None
        prefix, remainder = path.split(marker, 1)
        project_id = prefix[len("/api/projects/"):]
        if not project_id:
            return self._error(
                400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid"
            )
        operation: str | None = None
        baseline_id = ""
        role = ""
        if method == "GET" and remainder == "summary":
            operation = "summary"
        elif method == "POST" and remainder == "convert":
            operation = "convert"
        elif (
            method == "POST"
            and remainder.endswith("/assign")
            and not remainder.startswith("roles/")
        ):
            # ``roles/`` is the role-addressed grammar below; reading it as a snapshot id would hit
            # the slash guard and refuse a legal request.
            baseline_id = remainder[: -len("/assign")]
            operation = "assign"
        elif (
            method == "POST"
            and remainder.startswith("roles/")
            and remainder.endswith("/assign")
        ):
            # The live-project choice has no snapshot id to put in the path, so the field is
            # addressed by role instead — the same grammar the history route already uses.
            role = remainder[len("roles/"):-len("/assign")]
            operation = "assign-source"
        elif (
            method == "GET"
            and remainder.startswith("roles/")
            and remainder.endswith("/history")
        ):
            role = remainder[len("roles/"):-len("/history")]
            operation = "history"
        elif (
            method == "DELETE"
            and remainder
            and "/" not in remainder
            and remainder != "capture"
        ):
            # BASE-001 — Help G57535-02 "Delete a baseline", printed p.11 of 61
            # (engineering pages.txt:14921-14929; G57529-01 user-guide :7958-7966, printed p.9 of 54).
            # The snapshot is addressed in the path and the verb carries the intent, the same shape
            # every other p6 register delete uses. "capture" is excluded because it is the POST
            # sibling's own marker, never a baseline id.
            baseline_id = remainder
            operation = "delete"
        if operation is None:
            return None
        if "/" in baseline_id or "/" in role:
            return self._error(
                400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid"
            )
        if operation == "convert":
            if self._p6_baseline_conversion_api is None:
                return self._error(
                    404, "ROUTE_NOT_FOUND", "error.route.not_found"
                )
        elif operation == "delete":
            if self._p6_baseline_delete_api is None:
                return self._error(
                    404, "ROUTE_NOT_FOUND", "error.route.not_found"
                )
        elif self._p6_baseline_assignment_api is None:
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        try:
            context = self._api.open_project(
                session_id, project_id, now=now
            ).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            raise
        session = self._api.get_session(session_id, now=now)
        auth = context.authorization_context(session.roles)
        scope = BackendScope(
            context.tenant_id, context.project_id, context.revision
        )

        if operation == "summary":
            try:
                result = self._p6_baseline_assignment_api.summary(
                    scope, auth_context=auth
                )
            except AuthorizationError as exc:
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            except P6BaselineAssignmentError as exc:
                return self._baseline_role_error(exc)
            return self._json(200, result)

        if operation == "history":
            try:
                result = self._p6_baseline_assignment_api.history(
                    scope, role, auth_context=auth
                )
            except AuthorizationError as exc:
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            except P6BaselineAssignmentError as exc:
                return self._baseline_role_error(exc)
            return self._json(200, result)

        if operation == "delete":
            try:
                payload = json.loads(body.decode("utf-8") or "{}")
            except (UnicodeDecodeError, json.JSONDecodeError):
                return self._error(
                    400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid"
                )
            if not isinstance(payload, dict):
                return self._error(
                    400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid"
                )
            if set(payload) - {"contract_version", "expected_revision"}:
                return self._error(
                    400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid"
                )
            try:
                result = self._p6_baseline_delete_api.delete(
                    scope,
                    baseline_id,
                    expected_revision=payload.get("expected_revision"),
                    auth_context=auth,
                    contract_version=payload.get(
                        "contract_version", P6_BASELINE_DELETE_API_VERSION
                    ),
                )
            except AuthorizationError as exc:
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            except P6BaselineDeleteError as exc:
                return self._baseline_delete_error(exc)
            except (
                P6BaselinePersistenceError,
                P6BaselineActivityPersistenceError,
            ) as exc:
                code = str(exc)
                if code == "REVISION_CONFLICT":
                    return self._error(409, code, "error.p6.baseline.conflict")
                return self._error(400, code, "error.p6.baseline.invalid")
            self._record_audit(
                tenant_id=context.tenant_id,
                project_id=context.project_id,
                actor_user_id=session.user_id,
                action="baseline.delete",
                entity_kind="baseline",
                entity_id=baseline_id,
                detail={
                    "project_id": context.project_id,
                    "baseline_id": baseline_id,
                    "name": result.get("name", ""),
                    "activities_deleted": int(
                        result.get("activities_deleted", 0) or 0
                    ),
                    "rollup_rows_cleared": int(
                        result.get("rollup_rows_cleared", 0) or 0
                    ),
                },
            )
            return self._json(200, result)

        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(
                400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid"
            )
        if not isinstance(payload, dict):
            return self._error(
                400, "P6_BASELINE_REQUEST_INVALID", "error.request.invalid"
            )

        try:
            if operation == "assign-source":
                # Ch. 11 printed p. 11 of 31 offers the field two kinds of answer, and only one of
                # them is an addressable snapshot. A stored baseline still arrives on its own id path,
                # so this path refuses one rather than accepting two spellings of the same choice.
                kind = payload.get(
                    "source_kind", BASELINE_SOURCE_CURRENT_PROJECT
                )
                if kind != BASELINE_SOURCE_CURRENT_PROJECT:
                    raise P6BaselineAssignmentError(
                        "BASELINE_SOURCE_PATH_MISMATCH"
                    )
                result = self._p6_baseline_assignment_api.assign(
                    scope,
                    role,
                    None,
                    expected_revision=payload.get("expected_revision"),
                    replace=payload.get("replace", False),
                    auth_context=auth,
                    source_kind=BASELINE_SOURCE_CURRENT_PROJECT,
                    contract_version=payload.get(
                        "contract_version",
                        P6_BASELINE_ASSIGNMENT_API_VERSION,
                    ),
                )
                return self._json(200, result)

            if operation == "assign":
                if not baseline_id:
                    raise P6BaselineAssignmentError(
                        "P6_BASELINE_REQUEST_INVALID"
                    )
                result = self._p6_baseline_assignment_api.assign(
                    scope,
                    payload.get("role", ""),
                    baseline_id,
                    expected_revision=payload.get("expected_revision"),
                    replace=payload.get("replace", False),
                    auth_context=auth,
                    contract_version=payload.get(
                        "contract_version",
                        P6_BASELINE_ASSIGNMENT_API_VERSION,
                    ),
                )
                return self._json(200, result)

            source_project_id = payload.get("source_project_id", "")
            if not isinstance(source_project_id, str) or not source_project_id.strip():
                return self._error(
                    400,
                    "P6_BASELINE_REQUEST_INVALID",
                    "error.request.invalid",
                )
            try:
                source_context = self._api.open_project(
                    session_id, source_project_id, now=now
                ).context
            except ProjectLifecycleError as exc:
                if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                    return self._error(
                        403,
                        _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                        "error.authorization.denied",
                    )
                raise
            source_auth = source_context.authorization_context(session.roles)
            source_scope = BackendScope(
                source_context.tenant_id,
                source_context.project_id,
                source_context.revision,
            )
            result = self._p6_baseline_conversion_api.convert(
                source_scope,
                scope,
                source_baseline_id=payload.get("source_baseline_id"),
                target_baseline_id=payload.get("target_baseline_id", ""),
                target_name=payload.get("name", ""),
                baseline_type=payload.get("baseline_type", "USER_SELECTED"),
                notes=payload.get("notes"),
                expected_revision=payload.get("expected_revision"),
                auth_context=auth,
                source_auth_context=source_auth,
                contract_version=payload.get(
                    "contract_version",
                    P6_BASELINE_CONVERSION_API_VERSION,
                ),
            )
            return self._json(200 if result["replayed"] else 201, result)
        except AuthorizationError as exc:
            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
        except P6BaselineAssignmentError as exc:
            return self._baseline_role_error(exc)
        except P6BaselineConversionError as exc:
            return self._baseline_conversion_error(exc)
        except (
            P6BaselinePersistenceError,
            P6BaselineActivityPersistenceError,
            P6CurrentActivityPersistenceError,
        ) as exc:
            code = str(exc)
            if code == "REVISION_CONFLICT":
                return self._error(
                    409, code, "error.p6.baseline.conflict"
                )
            return self._error(400, code, "error.p6.baseline.invalid")

    @classmethod
    def _baseline_delete_error(
        cls, exc: P6BaselineDeleteError
    ) -> tuple[int, dict[str, str], bytes]:
        """Help's refusal and the register's own failures, on the status codes the other baseline
        routes already answer with (G57535-02 printed p.11 of 61 for the refusal itself)."""

        code = str(exc)
        if code == "BASELINE_NOT_FOUND":
            return cls._error(404, code, "error.p6.baseline.not_found")
        if code in {
            "BASELINE_DELETE_STALE_REVISION",
            "BASELINE_PROJECT_SLOT_IN_USE",
        } or code.startswith("BASELINE_ACTIVE_CANNOT_DELETE:"):
            return cls._error(409, code, "error.p6.baseline.conflict")
        return cls._error(400, code, "error.p6.baseline.invalid")

    @classmethod
    def _relationship_lag_error(
        cls, exc: RelationshipLagApiError
    ) -> tuple[int, dict[str, str], bytes]:
        """The lag-calendar editor's refusals.

        A 404 means the row the editor points at does not exist; a 409 means the
        register moved under the editor, which is the same answer every other
        revision-guarded p6 write gives. Everything else is a bad request.
        """

        code = str(exc)
        if code == "RELATIONSHIP_LAG_RELATIONSHIP_NOT_FOUND" or code.startswith(
            ("RELATIONSHIP_LAG_CALENDAR_NOT_FOUND:", "RELATIONSHIP_LAG_CALENDAR_SNAPSHOT_NOT_FOUND:")
        ):
            return cls._error(404, code, "error.p6.relationship.not_found")
        if code == "RELATIONSHIP_LAG_STALE_REVISION":
            return cls._error(409, code, "error.revision.conflict")
        return cls._error(400, code, "error.request.invalid")

    @classmethod
    def _baseline_role_error(
        cls, exc: P6BaselineAssignmentError
    ) -> tuple[int, dict[str, str], bytes]:
        code = str(exc)
        if code == "BASELINE_NOT_FOUND":
            return cls._error(404, code, "error.p6.baseline.not_found")
        if code == "REVISION_CONFLICT" or code.startswith(
            "BASELINE_ROLE_ALREADY_ASSIGNED:"
        ):
            return cls._error(409, code, "error.p6.baseline.conflict")
        return cls._error(400, code, "error.p6.baseline.invalid")

    @classmethod
    def _baseline_conversion_error(
        cls, exc: P6BaselineConversionError
    ) -> tuple[int, dict[str, str], bytes]:
        code = str(exc)
        if code == "BASELINE_CONVERSION_SOURCE_NOT_FOUND":
            return cls._error(404, code, "error.p6.baseline.not_found")
        if code in {
            "BASELINE_CONVERSION_TARGET_EXISTS",
            "BASELINE_CONVERSION_SOURCE_EMPTY",
        }:
            return cls._error(409, code, "error.p6.baseline.conflict")
        return cls._error(400, code, "error.p6.baseline.invalid")

    def _handle_baseline_update_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Route BAS-02 preview/apply/compare over the versioned API.

        The current project state is always read from the persisted current
        activity source inside the service. The request body may select what to
        copy, but it can never supply the current values themselves.
        """
        if method != "POST":
            return None
        marker = "/p6/baselines/"
        if not path.startswith("/api/projects/") or marker not in path:
            return None
        prefix, remainder = path.split(marker, 1)
        project_id = prefix[len("/api/projects/"):]
        operation: str | None = None
        baseline_id = ""
        for suffix, name in (
            ("/update/preview", "preview"),
            ("/update/apply", "apply"),
            ("/compare", "compare"),
        ):
            if remainder.endswith(suffix):
                baseline_id = remainder[: -len(suffix)]
                operation = name
                break
        if operation is None:
            return None
        if not project_id or not baseline_id or "/" in baseline_id:
            return self._error(
                400,
                "P6_BASELINE_UPDATE_REQUEST_INVALID",
                "error.request.invalid",
            )
        if self._p6_baseline_update_api is None:
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        try:
            context = self._api.open_project(session_id, project_id, now=now).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
            raise
        session = self._api.get_session(session_id, now=now)
        auth = context.authorization_context(session.roles)
        scope = BackendScope(context.tenant_id, context.project_id, context.revision)
        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(
                400,
                "P6_BASELINE_UPDATE_REQUEST_INVALID",
                "error.request.invalid",
            )
        if not isinstance(payload, dict):
            return self._error(
                400,
                "P6_BASELINE_UPDATE_REQUEST_INVALID",
                "error.request.invalid",
            )
        if "current" in payload or "current_activities" in payload:
            return self._error(
                400,
                "BASELINE_UPDATE_CURRENT_BODY_FORBIDDEN",
                "error.request.invalid",
            )
        try:
            contract_version = payload.get("contract_version", "")
            expected_revision = payload.get("expected_revision")
            if isinstance(expected_revision, bool):
                raise P6BaselineUpdateError("BASELINE_UPDATE_REVISION_INVALID")
            if operation == "compare":
                self._reject_unknown_baseline_update_keys(
                    payload,
                    {"contract_version", "expected_revision", "activity_ids"},
                )
                raw_ids = payload.get("activity_ids")
                activity_ids = (
                    None
                    if raw_ids is None
                    else self._baseline_update_id_list(raw_ids)
                )
                result = self._p6_baseline_update_api.compare(
                    scope,
                    baseline_id,
                    expected_revision=expected_revision,
                    auth_context=auth,
                    activity_ids=activity_ids,
                    contract_version=contract_version,
                )
            else:
                selection = self._baseline_update_selection(
                    payload.get("selection")
                )
                target_baseline_id = payload.get("target_baseline_id", "")
                if operation == "preview":
                    self._reject_unknown_baseline_update_keys(
                        payload,
                        {
                            "contract_version",
                            "expected_revision",
                            "target_baseline_id",
                            "selection",
                        },
                    )
                    result = self._p6_baseline_update_api.preview(
                        scope,
                        baseline_id,
                        target_baseline_id,
                        selection,
                        expected_revision=expected_revision,
                        auth_context=auth,
                        contract_version=contract_version,
                    )
                else:
                    self._reject_unknown_baseline_update_keys(
                        payload,
                        {
                            "contract_version",
                            "expected_revision",
                            "target_baseline_id",
                            "selection",
                            "target_name",
                            "baseline_type",
                        },
                    )
                    result = self._p6_baseline_update_api.apply(
                        scope,
                        baseline_id,
                        target_baseline_id,
                        selection,
                        target_name=payload.get("target_name", ""),
                        expected_revision=expected_revision,
                        auth_context=auth,
                        baseline_type=payload.get(
                            "baseline_type", "USER_SELECTED"
                        ),
                        contract_version=contract_version,
                    )
        except AuthorizationError as exc:
            return self._error(403, _stable_error_code(exc, "AUTHORIZATION_DENIED"), "error.authorization.denied")
        except P6BaselineUpdateError as exc:
            return self._baseline_update_error(exc)
        except (
            P6BaselinePersistenceError,
            P6BaselineActivityPersistenceError,
            P6CurrentActivityPersistenceError,
        ) as exc:
            code = str(exc)
            if code in {
                "REVISION_CONFLICT",
                "IMMUTABLE_BASELINE",
                "IMMUTABLE_BASELINE_ACTIVITIES",
            }:
                return self._error(
                    409, code, "error.p6.baseline.update.conflict"
                )
            return self._error(
                400, code, "error.p6.baseline.update.invalid"
            )
        return self._json(201 if operation == "apply" else 200, result)

    @staticmethod
    def _reject_unknown_baseline_update_keys(
        payload: Mapping[str, object], allowed: set[str]
    ) -> None:
        if set(payload) - allowed:
            raise P6BaselineUpdateError(
                "P6_BASELINE_UPDATE_REQUEST_INVALID"
            )

    @staticmethod
    def _baseline_update_id_list(value: object) -> tuple[str, ...]:
        if not isinstance(value, list) or any(
            not isinstance(item, str)
            or not item.strip()
            or item != item.strip()
            for item in value
        ):
            raise P6BaselineUpdateError(
                "BASELINE_UPDATE_ACTIVITY_IDS_INVALID"
            )
        return tuple(value)

    @classmethod
    def _baseline_update_selection(
        cls, value: object
    ) -> P6BaselineUpdateSelection:
        if value is None:
            return P6BaselineUpdateSelection()
        if not isinstance(value, dict):
            raise P6BaselineUpdateError("BASELINE_UPDATE_SELECTION_INVALID")
        allowed = {
            "activity_ids",
            "fields",
            "add_new_activities",
            "remove_missing_activities",
        }
        if set(value) - allowed:
            raise P6BaselineUpdateError("BASELINE_UPDATE_SELECTION_INVALID")
        raw_ids = value.get("activity_ids")
        activity_ids = (
            None
            if raw_ids is None
            else frozenset(cls._baseline_update_id_list(raw_ids))
        )
        raw_fields = value.get("fields")
        if raw_fields is None:
            fields = frozenset(BASELINE_UPDATE_FIELDS)
        else:
            if not isinstance(raw_fields, list) or any(
                not isinstance(item, str) or not item.strip()
                for item in raw_fields
            ):
                raise P6BaselineUpdateError("BASELINE_UPDATE_FIELDS_INVALID")
            fields = frozenset(raw_fields)
        return P6BaselineUpdateSelection(
            activity_ids=activity_ids,
            fields=fields,
            add_new_activities=value.get("add_new_activities", True),
            remove_missing_activities=value.get(
                "remove_missing_activities", False
            ),
        )

    @classmethod
    def _baseline_update_error(
        cls, exc: P6BaselineUpdateError
    ) -> tuple[int, dict[str, str], bytes]:
        code = str(exc)
        if code == "BASELINE_UPDATE_SOURCE_NOT_FOUND":
            return cls._error(
                404, code, "error.p6.baseline.not_found"
            )
        if code in {
            "BASELINE_UPDATE_STALE_REVISION",
            "BASELINE_UPDATE_TARGET_ALREADY_EXISTS",
            "BASELINE_UPDATE_CURRENT_EMPTY",
        } or code.startswith("BASELINE_UPDATE_CURRENCY_MISMATCH:"):
            return cls._error(
                409, code, "error.p6.baseline.update.conflict"
            )
        if code == "BASELINE_UPDATE_CURRENT_SOURCE_REQUIRED":
            return cls._error(
                503, code, "error.p6.baseline.update.unavailable"
            )
        return cls._error(
            400, code, "error.p6.baseline.update.invalid"
        )

    def _handle_form_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
        headers: Mapping[str, str],
    ) -> tuple[int, dict[str, str], bytes]:
        assert self._form_builder_routes is not None
        split = urlsplit(path)
        route_path = split.path
        query = {
            key: values[-1]
            for key, values in parse_qs(split.query, keep_blank_values=True).items()
        }
        session = self._api.get_session(session_id, now=now)
        if getattr(session, "account_type", ACCOUNT_PRO_USER) == ACCOUNT_FREE_USER:
            # A Free User is not a project member, so the ordinary path here - open
            # the project and take the collaboration grant its owner recorded - does
            # not apply to it. The account carries its own grant instead: the context
            # is built from the identity with no roles at all, and both the request
            # shapes and the per-form selection are narrowed in the backend, so the
            # account reaches its chosen form and nothing else.
            marker = route_path.find("/forms")
            free_project = ""
            if route_path.startswith("/api/projects/") and marker > 0:
                free_project = unquote(route_path[len("/api/projects/"):marker].strip("/"))
            free_auth = AuthorizationContext(
                tenant_id=session.tenant_id,
                project_id=free_project or ORGANIZATION_LIBRARY_PROJECT,
                user_id=session.user_id,
                roles=frozenset(),
                account_type=ACCOUNT_FREE_USER,
            )
            return self._form_builder_routes.handle(
                method,
                route_path,
                auth=free_auth,
                body=body,
                headers=headers,
                query=query,
            )
        if route_path.startswith(ORGANIZATION_ROUTE):
            auth = AuthorizationContext(
                tenant_id=session.tenant_id,
                project_id="__organization__",
                user_id=session.user_id,
                roles=frozenset(session.roles),
            )
        else:
            project_id = route_path[len("/api/projects/"):route_path.find("/forms")].strip("/")
            context = self._api.open_project(session_id, project_id, now=now).context
            auth = context.authorization_context(session.roles)
        return self._form_builder_routes.handle(
            method,
            route_path,
            auth=auth,
            body=body,
            headers=headers,
            query=query,
        )

    def _handle_scheduling_worker_route(
        self,
        method: str,
        path: str,
        *,
        headers: Mapping[str, str],
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Token-guarded worker control, independent of the session cookie."""
        if self._scheduling_job_api is None:
            return None
        if path not in (
            "/api/v1/schedule/worker/tick",
            "/api/v1/schedule/worker/status",
        ):
            return None
        token = headers.get("X-Worker-Token")
        try:
            if method == "GET" and path == "/api/v1/schedule/worker/status":
                return self._json(
                    200, self._scheduling_job_api.worker_status(token=token)
                )
            if method == "POST" and path == "/api/v1/schedule/worker/tick":
                try:
                    payload = json.loads(body.decode("utf-8") or "{}")
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return self._error(
                        400, "SCHEDULING_WORKER_REQUEST_INVALID", "error.request.invalid"
                    )
                if not isinstance(payload, dict):
                    return self._error(
                        400, "SCHEDULING_WORKER_REQUEST_INVALID", "error.request.invalid"
                    )
                outcome = self._scheduling_job_api.tick(
                    token=token, timeout=payload.get("timeout")
                )
                return self._json(200, outcome)
            return self._error(405, "METHOD_NOT_ALLOWED", "error.route.not_found")
        except SchedulingJobAPIError as exc:
            return self._error(exc.status, exc.code, "error.scheduling_job.rejected")

    def _handle_scheduling_job_route(
        self,
        method: str,
        path: str,
        *,
        session_id: str,
        now: datetime,
        body: bytes,
    ) -> tuple[int, dict[str, str], bytes] | None:
        """Durable scheduling runs, scoped to a project the caller already opened."""
        if self._scheduling_job_api is None:
            return None
        prefix = "/api/v1/schedule/projects/"
        if not path.startswith(prefix):
            return None
        parts = path[len(prefix):].split("/")
        if len(parts) < 2 or parts[1] != "jobs":
            return None
        project_id = parts[0]
        if not project_id:
            return self._error(
                400, "SCHEDULING_JOB_REQUEST_INVALID", "error.request.invalid"
            )
        try:
            if method == "POST":
                # Submitting and cancelling a durable run are write operations.
                # A viewer may read status and a completed result, but must not
                # start or stop a calculation.
                context = self._api.authorize_project(
                    session_id, project_id, Permission.PROJECT_WRITE, now=now
                ).context
            else:
                context = self._api.open_project(
                    session_id, project_id, now=now
                ).context
        except ProjectLifecycleError as exc:
            if str(exc) == "PROJECT_NOT_FOUND_OR_NOT_AUTHORIZED":
                return self._error(
                    403,
                    _stable_error_code(exc, "AUTHORIZATION_DENIED"),
                    "error.authorization.denied",
                )
            raise
        session = self._api.get_session(session_id, now=now)
        scope = SchedulingJobScope(
            tenant_id=context.tenant_id,
            project_id=context.project_id,
            project_revision=context.revision,
            user_id=session.user_id,
            roles=frozenset(session.roles),
        )
        rest = parts[2:]
        try:
            if method == "POST" and not rest:
                return self._submit_scheduling_job(scope, body)
            if not rest or not rest[0]:
                return self._error(
                    400, "SCHEDULING_JOB_REQUEST_INVALID", "error.request.invalid"
                )
            job_id = rest[0]
            if method == "GET" and len(rest) == 1:
                return self._json(
                    200, self._scheduling_job_api.status(scope, job_id).as_dict()
                )
            if method == "GET" and len(rest) == 2 and rest[1] == "result":
                return self._json(
                    200, self._scheduling_job_api.result_payload(scope, job_id)
                )
            if method == "POST" and len(rest) == 2 and rest[1] == "cancel":
                return self._json(
                    200, self._scheduling_job_api.cancel(scope, job_id).as_dict()
                )
            return self._error(404, "ROUTE_NOT_FOUND", "error.route.not_found")
        except SchedulingJobAPIError as exc:
            return self._error(exc.status, exc.code, "error.scheduling_job.rejected")

    def _submit_scheduling_job(
        self, scope: SchedulingJobScope, body: bytes
    ) -> tuple[int, dict[str, str], bytes]:
        try:
            payload = json.loads(body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._error(
                400, "SCHEDULING_JOB_REQUEST_INVALID", "error.request.invalid"
            )
        if not isinstance(payload, dict):
            return self._error(
                400, "SCHEDULING_JOB_REQUEST_INVALID", "error.request.invalid"
            )
        version = payload.get("contract_version", SCHEDULING_JOB_CONTRACT)
        if version != SCHEDULING_JOB_CONTRACT:
            return self._error(
                400, "SCHEDULING_JOB_REQUEST_INVALID", "error.request.invalid"
            )
        # The scope comes from the opened project. An echoed scope is only
        # accepted when it agrees, so a client can never target another tenant.
        echoed_tenant = payload.get("tenant_id")
        echoed_project = payload.get("project_id")
        echoed_revision = payload.get("project_revision")
        if (
            (echoed_tenant is not None and echoed_tenant != scope.tenant_id)
            or (echoed_project is not None and echoed_project != scope.project_id)
            or (
                echoed_revision is not None
                and echoed_revision != scope.project_revision
            )
        ):
            return self._error(403, "CROSS_SCOPE_ACCESS", "error.authorization.denied")
        view = self._scheduling_job_api.submit(
            scope,
            snapshot_id=payload.get("snapshot_id"),
            engine_version=payload.get("engine_version", DEFAULT_ENGINE_VERSION),
            calculation_identity=payload.get("calculation_identity"),
            activity_count=payload.get("activity_count"),
            relationship_count=payload.get("relationship_count"),
        )
        # 202 for a new run, 200 when the single-flight key already existed.
        return self._json(200 if view.deduplicated else 202, view.as_dict())

    @staticmethod
    def _json(status: int, payload: object) -> tuple[int, dict[str, str], bytes]:
        return (
            status,
            {"Content-Type": "application/json; charset=utf-8"},
            json.dumps(payload, separators=(",", ":"), default=str).encode("utf-8"),
        )

    def _record_audit(
        self,
        *,
        tenant_id: str,
        project_id: str | None,
        actor_user_id: str,
        action: str,
        entity_kind: str,
        entity_id: str | None = None,
        detail: dict[str, object] | None = None,
    ) -> None:
        """Best-effort central audit emission; never fails the mutation."""

        recorder = self._central_audit_recorder
        if recorder is None:
            return
        recorder.record(
            tenant_id=tenant_id,
            project_id=project_id,
            actor_user_id=actor_user_id,
            action=action,
            entity_kind=entity_kind,
            entity_id=entity_id,
            detail=detail,
        )

    def _ai_action_tools_catalog(
        self, context: Any, session: Any
    ) -> dict[str, object]:
        """The registered AI tools and whether this subject may propose each.

        The registry is server-owned -- a client cannot choose a tool's privilege
        or approval policy -- so the read exposes exactly what ``AIActionRuntime``
        holds. ``permitted`` is the permission adapter's own answer for this
        subject, the same check ``propose`` runs, so a client sees the refusal it
        would get before sending a proposal. The probe is fail-closed: a tool
        whose check raises is listed as not permitted.
        """

        entries: list[dict[str, object]] = []
        for tool_name in sorted(self._ai_action_runtime.tools):
            definition = self._ai_action_runtime.tools[tool_name]
            permitted = False
            try:
                probe = AIActionProposal(
                    tenant_id=context.tenant_id,
                    project_id=context.project_id,
                    proposal_id="catalog",
                    tool_name=definition.tool_name,
                    action=definition.action,
                    requires_human_approval=definition.requires_human_approval,
                    requested_by=session.user_id,
                    project_revision_id=str(context.revision),
                    resource_domain=definition.resource_domain,
                )
                permitted = bool(
                    self._ai_action_runtime.permission_adapter.allowed(
                        probe, subject_id=session.user_id
                    )
                )
            except Exception:  # noqa: BLE001 - a probe never grants; it reports
                permitted = False
            entries.append(
                {
                    "tool_name": definition.tool_name,
                    "action": definition.action,
                    "resource_domain": definition.resource_domain,
                    "requires_human_approval": definition.requires_human_approval,
                    "description": definition.description,
                    "input_schema": (
                        None
                        if definition.input_schema is None
                        else dict(definition.input_schema)
                    ),
                    "output_schema": (
                        None
                        if definition.output_schema is None
                        else dict(definition.output_schema)
                    ),
                    "permitted": permitted,
                }
            )
        return {"contract_version": "ai-action-runtime.v1", "tools": entries}

    @classmethod
    def _error(
        cls,
        status: int,
        code: str,
        message_key: str,
        details: dict[str, object] | None = None,
    ) -> tuple[int, dict[str, object], bytes]:
        non_retryable_integrity_errors = {
            "AI_ACTION_EXECUTION_RESULT_NOT_PERSISTED",
            "AI_ACTION_EXECUTION_STATE_NOT_PERSISTED",
            "AI_ACTION_EXECUTION_RESERVATION_FAILED",
            "AI_ACTION_IDEMPOTENCY_RESULT_NOT_PERSISTED",
            "AI_ACTION_IDEMPOTENCY_RESULT_INVALID",
        }
        retryable = status >= 500 and code not in non_retryable_integrity_errors
        payload: dict[str, object] = {
            "code": code,
            "retryable": retryable,
            "message_key": message_key,
            "available_actions": ["retry"] if retryable else [],
        }
        if details:
            payload["details"] = details
        return cls._json(status, payload)
