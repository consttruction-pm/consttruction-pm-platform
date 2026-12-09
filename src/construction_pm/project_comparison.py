"""Project comparison and variance analysis (CMP-01).

This module provides three comparison modes for CUBI Engineering projects:

1. Project vs Baseline — compare current project state against a captured baseline
2. Revision vs Revision — compare two different revisions of the same project
3. Project vs Project — compare two independent projects with safe identity matching

All comparisons produce structured variance reports with activity-level diffs,
schedule variance, cost variance, and WBS changes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Iterable, Literal

from .p6_baseline_update import (
    P6BaselineActivityComparison,
)


ComparisonMode = Literal[
    "project_vs_baseline",
    "revision_vs_revision",
    "project_vs_project",
]


@dataclass(frozen=True)
class ProjectComparisonRow:
    """Single activity comparison row with variance details."""

    activity_id: str
    status: Literal["added", "removed", "updated", "unchanged"]
    
    # Schedule variance
    baseline_start: date | None = None
    current_start: date | None = None
    start_variance_days: int | None = None
    
    baseline_finish: date | None = None
    current_finish: date | None = None
    finish_variance_days: int | None = None
    
    # Cost variance
    baseline_cost: Decimal | None = None
    current_cost: Decimal | None = None
    cost_variance: Decimal | None = None
    
    # WBS
    wbs_changed: bool | None = None
    baseline_wbs: str | None = None
    current_wbs: str | None = None
    
    # Earned value technique
    technique_changed: bool | None = None
    baseline_technique: str | None = None
    current_technique: str | None = None
    
    def to_payload(self) -> dict[str, Any]:
        """Convert to JSON-serializable payload."""
        def _date(value: date | None) -> str | None:
            return None if value is None else value.isoformat()
        
        def _decimal(value: Decimal | None) -> str | None:
            return None if value is None else str(value)
        
        return {
            "activity_id": self.activity_id,
            "status": self.status,
            "schedule_variance": {
                "baseline_start": _date(self.baseline_start),
                "current_start": _date(self.current_start),
                "variance_days": self.start_variance_days,
                "baseline_finish": _date(self.baseline_finish),
                "current_finish": _date(self.current_finish),
                "variance_days_finish": self.finish_variance_days,
            },
            "cost_variance": {
                "baseline": _decimal(self.baseline_cost),
                "current": _decimal(self.current_cost),
                "variance": _decimal(self.cost_variance),
            },
            "wbs": {
                "changed": self.wbs_changed,
                "baseline": self.baseline_wbs,
                "current": self.current_wbs,
            },
            "earned_value_technique": {
                "changed": self.technique_changed,
                "baseline": self.baseline_technique,
                "current": self.current_technique,
            },
        }


@dataclass(frozen=True)
class ProjectComparisonResult:
    """Complete project comparison result with summary and details."""

    mode: ComparisonMode
    source_project_id: str
    target_project_id: str
    source_revision: int | None = None
    target_revision: int | None = None
    baseline_id: str | None = None
    
    rows: tuple[ProjectComparisonRow, ...] = field(default_factory=tuple)
    
    # Summary counts
    added_count: int = 0
    removed_count: int = 0
    updated_count: int = 0
    unchanged_count: int = 0
    
    # Aggregate variances
    total_start_variance_days: int = 0
    total_finish_variance_days: int = 0
    total_cost_variance: Decimal = Decimal("0")
    
    def to_payload(self) -> dict[str, Any]:
        """Convert to JSON-serializable payload."""
        return {
            "contract_version": "project-comparison.v1",
            "mode": self.mode,
            "source": {
                "project_id": self.source_project_id,
                "revision": self.source_revision,
            },
            "target": {
                "project_id": self.target_project_id,
                "revision": self.target_revision,
                "baseline_id": self.baseline_id,
            },
            "summary": {
                "counts": {
                    "added": self.added_count,
                    "removed": self.removed_count,
                    "updated": self.updated_count,
                    "unchanged": self.unchanged_count,
                    "total": len(self.rows),
                },
                "aggregate_variance": {
                    "total_start_variance_days": self.total_start_variance_days,
                    "total_finish_variance_days": self.total_finish_variance_days,
                    "total_cost_variance": str(self.total_cost_variance),
                },
            },
            "rows": [row.to_payload() for row in self.rows],
        }


def _convert_baseline_comparison(
    comparison: P6BaselineActivityComparison,
) -> ProjectComparisonRow:
    """Convert P6BaselineActivityComparison to ProjectComparisonRow."""
    return ProjectComparisonRow(
        activity_id=comparison.activity_id,
        status=comparison.status,
        baseline_start=comparison.baseline_planned_start,
        current_start=comparison.current_planned_start,
        start_variance_days=comparison.start_variance_days,
        baseline_finish=comparison.baseline_planned_finish,
        current_finish=comparison.current_planned_finish,
        finish_variance_days=comparison.finish_variance_days,
        baseline_cost=comparison.baseline_budgeted_cost,
        current_cost=comparison.current_budgeted_cost,
        cost_variance=comparison.budget_variance,
        wbs_changed=comparison.wbs_changed,
        baseline_wbs=comparison.baseline_wbs_id,
        current_wbs=comparison.current_wbs_id,
        technique_changed=comparison.technique_changed,
        baseline_technique=comparison.baseline_earned_value_technique,
        current_technique=comparison.current_earned_value_technique,
    )


def _compute_summary(rows: tuple[ProjectComparisonRow, ...]) -> dict[str, Any]:
    """Compute summary statistics from comparison rows."""
    added = sum(1 for r in rows if r.status == "added")
    removed = sum(1 for r in rows if r.status == "removed")
    updated = sum(1 for r in rows if r.status == "updated")
    unchanged = sum(1 for r in rows if r.status == "unchanged")
    
    total_start_variance = sum(
        r.start_variance_days for r in rows if r.start_variance_days is not None
    )
    total_finish_variance = sum(
        r.finish_variance_days for r in rows if r.finish_variance_days is not None
    )
    total_cost_variance = sum(
        (r.cost_variance for r in rows if r.cost_variance is not None),
        Decimal("0"),
    )
    
    return {
        "added": added,
        "removed": removed,
        "updated": updated,
        "unchanged": unchanged,
        "total_start_variance_days": total_start_variance,
        "total_finish_variance_days": total_finish_variance,
        "total_cost_variance": total_cost_variance,
    }


@dataclass(frozen=True)
class ProjectComparisonService:
    """Service for project comparison and variance analysis.
    
    Supports three comparison modes:
    - project_vs_baseline: compare current project against a captured baseline
    - revision_vs_revision: compare two revisions of the same project
    - project_vs_project: compare two independent projects
    """

    baseline_service: Any  # P6BaselineUpdateService
    activity_repository: Any  # P6ActivityMasterRepository
    
    def compare_project_vs_baseline(
        self,
        project_id: str,
        baseline_id: str,
        *,
        tenant_id: str,
        expected_revision: int,
    ) -> ProjectComparisonResult:
        """Compare current project state against a captured baseline."""
        from .backend_p0.models import BackendScope
        
        scope = BackendScope(
            tenant_id=tenant_id,
            project_id=project_id,
            project_revision=expected_revision,
        )
        
        # Get baseline comparison from existing service
        baseline_comparisons = self.baseline_service.compare_from_source(
            scope, baseline_id
        )
        
        # Convert to detailed comparison rows
        rows = tuple(
            _convert_baseline_comparison(comparison)
            for comparison in baseline_comparisons
        )
        summary = _compute_summary(rows)
        
        return ProjectComparisonResult(
            mode="project_vs_baseline",
            source_project_id=project_id,
            target_project_id=project_id,
            source_revision=expected_revision,
            target_revision=expected_revision,
            baseline_id=baseline_id,
            rows=rows,
            added_count=summary["added"],
            removed_count=summary["removed"],
            updated_count=summary["updated"],
            unchanged_count=summary["unchanged"],
            total_start_variance_days=summary["total_start_variance_days"],
            total_finish_variance_days=summary["total_finish_variance_days"],
            total_cost_variance=summary["total_cost_variance"],
        )
    
    def compare_revisions(
        self,
        project_id: str,
        source_revision: int,
        target_revision: int,
        *,
        tenant_id: str,
    ) -> ProjectComparisonResult:
        """Compare two different revisions of the same project.
        
        This requires snapshot storage for historical revisions.
        Currently a placeholder for future implementation.
        """
        raise NotImplementedError(
            "REVISION_COMPARISON_NOT_IMPLEMENTED"
        )
    
    def compare_projects(
        self,
        source_project_id: str,
        target_project_id: str,
        *,
        tenant_id: str,
    ) -> ProjectComparisonResult:
        """Compare two independent projects with safe identity matching.
        
        This requires activity identity matching heuristics.
        Currently a placeholder for future implementation.
        """
        raise NotImplementedError(
            "PROJECT_COMPARISON_NOT_IMPLEMENTED"
        )


__all__ = [
    "ComparisonMode",
    "ProjectComparisonRow",
    "ProjectComparisonResult",
    "ProjectComparisonService",
]
