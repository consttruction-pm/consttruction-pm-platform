"""AI Action tool for Management Reports.

Aggregates real Engineering data from existing read tools into management-level
reports. Reports contain actual calculated data, not mock/placeholder values.

Tools:
- ``management.report``: Generate a management report using real project data
  (read tool, no approval)
"""

from __future__ import annotations

from dataclasses import dataclass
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
) -> dict[str, Any] | None:
    if deps.earned_value_read_api is None:
        return None
    try:
        summary = deps.earned_value_read_api.summary(scope, auth_context=auth_context)
        return _convert_decimals(summary)
    except Exception:
        return None


def _build_wbs_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
) -> dict[str, Any] | None:
    if deps.wbs_api is None:
        return None
    try:
        tree = deps.wbs_api.tree(scope, auth_context=auth_context)
        return {
            "node_count": len(tree) if isinstance(tree, (list, tuple)) else 0,
            "tree": _convert_decimals(tree),
        }
    except Exception:
        return None


def _build_resource_capacity_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
) -> dict[str, Any] | None:
    if deps.capacity_read_api is None:
        return None
    try:
        segments = deps.capacity_read_api.list_segments(
            scope, resource_id=None, auth_context=auth_context
        )
        return {
            "segment_count": len(segments) if segments else 0,
            "segments": _convert_decimals(segments),
        }
    except Exception:
        return None


def _build_leveling_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
) -> dict[str, Any] | None:
    if deps.leveling_log_service is None:
        return None
    try:
        logs = deps.leveling_log_service.list_logs(
            tenant_id=scope.tenant_id,
            project_id=scope.project_id,
            limit=10,
        )
        return {
            "log_count": len(logs) if logs else 0,
            "recent_logs": _convert_decimals(
                [log.as_dict() if hasattr(log, "as_dict") else log for log in (logs or [])]
            ),
        }
    except Exception:
        return None


def _build_baseline_variance_section(
    deps: ManagementReportDependencies,
    scope: BackendScope,
    auth_context: AuthorizationContext,
) -> dict[str, Any] | None:
    if deps.baseline_update_api is None or deps.baseline_repository is None:
        return None
    try:
        baselines = deps.baseline_repository.list(
            scope.tenant_id, scope.project_id, scope.project_revision
        )
        if not baselines:
            return {"baseline_count": 0, "variances": []}
        variances = []
        for baseline in baselines[:5]:
            try:
                variance = deps.baseline_update_api.compute_variance(
                    scope, baseline.baseline_id, auth_context=auth_context
                )
                variances.append({
                    "baseline_id": baseline.baseline_id,
                    "variance": _convert_decimals(variance),
                })
            except Exception:
                continue
        return {
            "baseline_count": len(baselines),
            "variances": variances,
        }
    except Exception:
        return None


def build_management_report_tool(
    *,
    management_report: ManagementReportDependencies,
    idempotency_store: Any,
    transaction_manager: Any,
) -> dict[str, Any]:
    """Build the management.report AI Action tool."""

    def validate_payload(payload: dict[str, Any] | None) -> tuple[str | None, int | None]:
        if payload is not None:
            report_type = payload.get("report_type")
            if report_type is not None and not isinstance(report_type, str):
                return "report_type_must_be_string", None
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

        evm = _build_evm_section(management_report, scope, auth_context)
        if evm is not None:
            sections["earned_value"] = evm

        wbs = _build_wbs_section(management_report, scope, auth_context)
        if wbs is not None:
            sections["wbs"] = wbs

        capacity = _build_resource_capacity_section(management_report, scope, auth_context)
        if capacity is not None:
            sections["resource_capacity"] = capacity

        leveling = _build_leveling_section(management_report, scope, auth_context)
        if leveling is not None:
            sections["resource_leveling"] = leveling

        variance = _build_baseline_variance_section(management_report, scope, auth_context)
        if variance is not None:
            sections["baseline_variance"] = variance

        section_count = len(sections)
        has_evm = "earned_value" in sections
        has_variance = "baseline_variance" in sections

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
            "health_indicators": health_indicators,
        }

    return {
        "tool_name": "management.report",
        "action": "read",
        "resource_domain": "management_report",
        "requires_human_approval": False,
        "validate_payload": validate_payload,
        "execute": execute,
    }


__all__ = [
    "ManagementReportDependencies",
    "build_management_report_tool",
]
