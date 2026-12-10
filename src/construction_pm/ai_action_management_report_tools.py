"""AI Action tool for Management Reports.

Aggregates real Engineering data from existing read APIs into management-level
reports. Reports contain actual calculated data, not mock/placeholder values:
a section whose read model is unavailable is named in ``sections_omitted`` with
the reason, never dropped so that an empty report can read as a healthy one.

Tools:
- ``management.report``: Generate a management report using real project data
  (read tool, no approval)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from .ai_action_read_tools import (
    BaselineVarianceReadDependencies,
    EarnedValueReadDependencies,
    ResourceCapacityReadDependencies,
    ResourceLevelingReadDependencies,
    WBSReadDependencies,
)
from .application.authorization import AuthorizationContext
from .backend_p0.models import BackendScope
from .leveling_log_api import LevelingLogService
from .p6_baseline_update_api import P6BaselineUpdateAPI
from .p6_earned_value_read_model_api import P6EarnedValueReadModelAPI
from .p6_resource_capacity_read_api import P6ResourceCapacityReadAPI
from .p6_wbs_master_api import P6WBSMasterAPI


@dataclass(frozen=True)
class ManagementReportDependencies:
    """Dependencies for the management.report tool."""

    earned_value_read_api: P6EarnedValueReadModelAPI | None = None
    wbs_api: P6WBSMasterAPI | None = None
    capacity_read_api: P6ResourceCapacityReadAPI | None = None
    leveling_log_service: LevelingLogService | None = None
    baseline_repository: Any = None
    baseline_activity_repository: Any = None
    baseline_update_api: P6BaselineUpdateAPI | None = None


def _convert_decimals(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {k: _convert_decimals(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_convert_decimals(item) for item in value]
    return value


def _build_evm_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
    payload: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    if deps.earned_value_read_api is None:
        return None, "earned_value_source_not_wired"
    baseline_id = payload.get("baseline_id")
    data_date = payload.get("data_date")
    currency = payload.get("currency")
    if not baseline_id or not data_date or not currency:
        # A measurement needs a captured baseline and a date to measure against.
        # Guessing either would put an invented number in a management report.
        return None, "earned_value_inputs_missing"
    try:
        summary = deps.earned_value_read_api.get(
            scope,
            str(baseline_id),
            data_date=date.fromisoformat(str(data_date)),
            currency=str(currency),
            auth_context=auth_context,
            etc_method=payload.get("etc_method"),
            performance_factor=payload.get("performance_factor"),
        )
        return _convert_decimals(summary), None
    except Exception as exc:
        return None, f"earned_value_read_failed:{type(exc).__name__}"


def _build_wbs_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
) -> tuple[dict[str, Any] | None, str | None]:
    if deps.wbs_api is None:
        return None, "wbs_source_not_wired"
    try:
        tree = deps.wbs_api.list(scope, auth_context=auth_context)
        return {
            "node_count": len(tree) if isinstance(tree, (list, tuple)) else 0,
            "tree": _convert_decimals(tree),
        }, None
    except Exception as exc:
        return None, f"wbs_read_failed:{type(exc).__name__}"


def _build_resource_capacity_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
) -> tuple[dict[str, Any] | None, str | None]:
    if deps.capacity_read_api is None:
        return None, "resource_capacity_source_not_wired"
    try:
        segments = deps.capacity_read_api.list_segments(
            scope, None, auth_context=auth_context
        )
        return {
            "segment_count": len(segments) if segments else 0,
            "segments": _convert_decimals(segments),
        }, None
    except Exception as exc:
        return None, f"resource_capacity_read_failed:{type(exc).__name__}"


def _build_leveling_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
) -> tuple[dict[str, Any] | None, str | None]:
    if deps.leveling_log_service is None:
        return None, "leveling_source_not_wired"
    try:
        document = deps.leveling_log_service.list_logs(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            actor_user_id=auth_context.user_id,
            limit=10,
        )
        logs = document.get("logs", []) if isinstance(document, dict) else []
        return {
            "log_count": len(logs),
            "recent_logs": _convert_decimals(logs),
        }, None
    except Exception as exc:
        return None, f"leveling_read_failed:{type(exc).__name__}"


def _build_baseline_variance_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
) -> tuple[dict[str, Any] | None, str | None]:
    if deps.baseline_update_api is None or deps.baseline_repository is None:
        return None, "baseline_variance_source_not_wired"
    try:
        baselines = deps.baseline_repository.list(scope)
    except Exception as exc:
        return None, f"baseline_list_failed:{type(exc).__name__}"
    if not baselines:
        return {"baseline_count": 0, "variances": []}, None
    variances = []
    failures: list[str] = []
    for baseline in baselines[:5]:
        try:
            variance = deps.baseline_update_api.compare(
                scope,
                baseline.baseline_id,
                expected_revision=scope.project_revision,
                auth_context=auth_context,
            )
            variances.append({
                "baseline_id": baseline.baseline_id,
                "variance": _convert_decimals(variance),
            })
        except Exception as exc:
            failures.append(f"{baseline.baseline_id}:{type(exc).__name__}")
    section: dict[str, Any] = {
        "baseline_count": len(baselines),
        "variances": variances,
    }
    if failures:
        section["variance_failures"] = failures
    return section, None


def build_management_report_tool(
    *,
    management_report: ManagementReportDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the management.report AI Action tool."""

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        if payload is None:
            return None, None
        report_type = payload.get("report_type")
        if report_type is not None and not isinstance(report_type, str):
            return "report_type_must_be_string", None
        given = [key for key in ("baseline_id", "data_date", "currency") if payload.get(key)]
        if given and len(given) != 3:
            return "earned_value_inputs_incomplete", None
        data_date = payload.get("data_date")
        if isinstance(data_date, str):
            try:
                date.fromisoformat(data_date)
            except ValueError:
                return "data_date_must_be_iso", None
        return None, None

    def execute(
        *,
        scope: BackendScope,
        auth_context: AuthorizationContext,
        payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        payload = payload or {}
        report_type = payload.get("report_type", "executive_summary")

        sections: dict[str, Any] = {}
        omitted: dict[str, str] = {}

        built = (
            ("earned_value", _build_evm_section(management_report, scope, auth_context, payload)),
            ("wbs", _build_wbs_section(management_report, scope, auth_context)),
            ("resource_capacity", _build_resource_capacity_section(management_report, scope, auth_context)),
            ("resource_leveling", _build_leveling_section(management_report, scope, auth_context)),
            ("baseline_variance", _build_baseline_variance_section(management_report, scope, auth_context)),
        )
        for name, (section, reason) in built:
            if section is not None:
                sections[name] = section
            if reason is not None:
                omitted[name] = reason

        section_count = len(sections)
        has_evm = "earned_value" in sections

        health_indicators = []
        if has_evm:
            evm_data = sections["earned_value"]
            cpi = evm_data.get("cost_performance_index")
            spi = evm_data.get("schedule_performance_index")
            if cpi is not None:
                try:
                    cpi_val = float(cpi) if not isinstance(cpi, (int, float)) else cpi
                    if cpi_val >= 1.0:
                        health_indicators.append("cost_on_track")
                    elif cpi_val >= 0.9:
                        health_indicators.append("cost_slightly_over")
                    else:
                        health_indicators.append("cost_over_budget")
                except (ValueError, TypeError):
                    pass
            if spi is not None:
                try:
                    spi_val = float(spi) if not isinstance(spi, (int, float)) else spi
                    if spi_val >= 1.0:
                        health_indicators.append("schedule_on_track")
                    elif spi_val >= 0.9:
                        health_indicators.append("schedule_slightly_behind")
                    else:
                        health_indicators.append("schedule_behind")
                except (ValueError, TypeError):
                    pass

        return {
            "contract_version": "management-report-api.v1",
            "kind": "management_report",
            "report_type": report_type,
            "scope": {
                "tenant_id": scope.tenant_id,
                "project_id": scope.project_id,
                "project_revision": scope.project_revision,
            },
            "sections": sections,
            "section_count": section_count,
            "sections_omitted": omitted,
            "health_indicators": health_indicators,
        }

    return {
        "tool_name": "management.report",
        "action": "read",
        "resource_domain": "management_report",
        "requires_human_approval": False,
        "validate_payload": validate_payload,
        "execute": execute,
        "description": (
            "Assemble a management report for the project from its real read "
            "models: earned value (needs baseline_id, data_date and currency), "
            "WBS structure, resource capacity, recent leveling logs and baseline "
            "variance. A section that cannot be read is named in "
            "sections_omitted with its reason, and the report never fills a gap "
            "with a placeholder. Needs the project read permission."
        ),
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": [],
            "properties": {
                "report_type": {"type": "string", "minLength": 1},
                "baseline_id": {"type": "string", "minLength": 1},
                "data_date": {"type": "string", "minLength": 10, "maxLength": 10},
                "currency": {"type": "string", "minLength": 1},
                "etc_method": {"type": "string", "minLength": 1},
                "performance_factor": {"type": "string", "minLength": 1},
            },
        },
    }


__all__ = [
    "ManagementReportDependencies",
    "build_management_report_tool",
]
