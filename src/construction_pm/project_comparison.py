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
    snapshot_repository: Any | None = None  # ScheduleInputSnapshotRepository
    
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
        
        Loads schedule snapshots for both revisions and compares them.
        Requires snapshot storage to be available.
        """
        from .backend_p0.models import BackendScope
        
        if source_revision == target_revision:
            raise ValueError("SOURCE_AND_TARGET_REVISIONS_IDENTICAL")
        
        if self.snapshot_repository is None:
            raise NotImplementedError(
                "REVISION_COMPPARISON_REQUIRES_SNAPSHOT_REPOSITORY"
            )
        
        source_scope = BackendScope(
            tenant_id=tenant_id,
            project_id=project_id,
            project_revision=source_revision,
        )
        target_scope = BackendScope(
            tenant_id=tenant_id,
            project_id=project_id,
            project_revision=target_revision,
        )
        
        # Load snapshots for both revisions
        source_snapshots = self.snapshot_repository.list(source_scope)
        target_snapshots = self.snapshot_repository.list(target_scope)
        
        if not source_snapshots:
            raise ValueError(f"SOURCE_REVISION_{source_revision}_NO_SNAPSHOT")
        if not target_snapshots:
            raise ValueError(f"TARGET_REVISION_{target_revision}_NO_SNAPSHOT")
        
        # Use the most recent snapshot for each revision
        source_snapshot = max(source_snapshots, key=lambda s: s.created_at)
        target_snapshot = max(target_snapshots, key=lambda s: s.created_at)
        
        # Parse canonical payloads to extract activity data
        source_activities = self._parse_snapshot_activities(source_snapshot)
        target_activities = self._parse_snapshot_activities(target_snapshot)
        
        # Compare activities
        rows = self._compare_snapshot_activities(source_activities, target_activities)
        summary = _compute_summary(rows)
        
        return ProjectComparisonResult(
            mode="revision_vs_revision",
            source_project_id=project_id,
            target_project_id=project_id,
            source_revision=source_revision,
            target_revision=target_revision,
            rows=rows,
            added_count=summary["added"],
            removed_count=summary["removed"],
            updated_count=summary["updated"],
            unchanged_count=summary["unchanged"],
            total_start_variance_days=summary["total_start_variance_days"],
            total_finish_variance_days=summary["total_finish_variance_days"],
            total_cost_variance=summary["total_cost_variance"],
        )
    
    def _parse_snapshot_activities(
        self, snapshot: Any
    ) -> dict[str, dict[str, Any]]:
        """Parse snapshot canonical payload to extract activity data."""
        import json
        payload = json.loads(snapshot.canonical_payload)
        activities = {}
        for activity in payload.get("activities", []):
            activities[activity["activity_id"]] = activity
        return activities
    
    def _compare_snapshot_activities(
        self,
        source_activities: dict[str, dict[str, Any]],
        target_activities: dict[str, dict[str, Any]],
    ) -> tuple[ProjectComparisonRow, ...]:
        """Compare activities from two snapshots."""
        rows: list[ProjectComparisonRow] = []
        all_ids = set(source_activities.keys()) | set(target_activities.keys())
        
        for activity_id in sorted(all_ids):
            source = source_activities.get(activity_id)
            target = target_activities.get(activity_id)
            
            if source and not target:
                # Activity removed
                rows.append(ProjectComparisonRow(
                    activity_id=activity_id,
                    status="removed",
                    baseline_start=_parse_date_or_none(source.get("planned_start")),
                    baseline_finish=_parse_date_or_none(source.get("planned_finish")),
                    baseline_cost=_parse_decimal_or_none(source.get("budgeted_cost")),
                    baseline_wbs=source.get("wbs_id"),
                ))
            elif target and not source:
                # Activity added
                rows.append(ProjectComparisonRow(
                    activity_id=activity_id,
                    status="added",
                    current_start=_parse_date_or_none(target.get("planned_start")),
                    current_finish=_parse_date_or_none(target.get("planned_finish")),
                    current_cost=_parse_decimal_or_none(target.get("budgeted_cost")),
                    current_wbs=target.get("wbs_id"),
                ))
            else:
                # Both exist — check for changes
                start_var = _date_diff_days(
                    target.get("planned_start"), source.get("planned_start")
                )
                finish_var = _date_diff_days(
                    target.get("planned_finish"), source.get("planned_finish")
                )
                cost_var = _decimal_diff(
                    target.get("budgeted_cost"), source.get("budgeted_cost")
                )
                wbs_changed = source.get("wbs_id") != target.get("wbs_id")
                
                status = "unchanged" if (
                    start_var == 0 and finish_var == 0 and cost_var == Decimal("0") and not wbs_changed
                ) else "updated"
                
                rows.append(ProjectComparisonRow(
                    activity_id=activity_id,
                    status=status,
                    baseline_start=_parse_date_or_none(source.get("planned_start")),
                    current_start=_parse_date_or_none(target.get("planned_start")),
                    start_variance_days=start_var,
                    baseline_finish=_parse_date_or_none(source.get("planned_finish")),
                    current_finish=_parse_date_or_none(target.get("planned_finish")),
                    finish_variance_days=finish_var,
                    baseline_cost=_parse_decimal_or_none(source.get("budgeted_cost")),
                    current_cost=_parse_decimal_or_none(target.get("budgeted_cost")),
                    cost_variance=cost_var,
                    wbs_changed=wbs_changed,
                    baseline_wbs=source.get("wbs_id"),
                    current_wbs=target.get("wbs_id"),
                ))
        
        return tuple(rows)
    
    def compare_projects(
        self,
        source_project_id: str,
        target_project_id: str,
        *,
        tenant_id: str,
    ) -> ProjectComparisonResult:
        """Compare two independent projects with safe identity matching.
        
        Uses snapshot-based comparison: loads the most recent snapshot for each
        project and compares activities by activity_id. Activities with the same
        ID are compared; activities only in one project are marked as added/removed.
        
        This approach provides safe identity matching without requiring heuristic
        name-based matching, which could produce false positives.
        """
        from .backend_p0.models import BackendScope
        
        if source_project_id == target_project_id:
            raise ValueError("SOURCE_AND_TARGET_PROJECTS_IDENTICAL")
        
        if self.snapshot_repository is None:
            raise NotImplementedError(
                "PROJECT_COMPARISON_REQUIRES_SNAPSHOT_REPOSITORY"
            )
        
        # Load latest snapshots for both projects
        # Use revision 1 as default if not specified
        source_scope = BackendScope(
            tenant_id=tenant_id,
            project_id=source_project_id,
            project_revision=1,
        )
        target_scope = BackendScope(
            tenant_id=tenant_id,
            project_id=target_project_id,
            project_revision=1,
        )
        
        source_snapshots = self.snapshot_repository.list(source_scope)
        target_snapshots = self.snapshot_repository.list(target_scope)
        
        if not source_snapshots:
            raise ValueError(f"SOURCE_PROJECT_{source_project_id}_NO_SNAPSHOT")
        if not target_snapshots:
            raise ValueError(f"TARGET_PROJECT_{target_project_id}_NO_SNAPSHOT")
        
        # Use the most recent snapshot for each project
        source_snapshot = max(source_snapshots, key=lambda s: s.created_at)
        target_snapshot = max(target_snapshots, key=lambda s: s.created_at)
        
        # Parse canonical payloads to extract activity data
        source_activities = self._parse_snapshot_activities(source_snapshot)
        target_activities = self._parse_snapshot_activities(target_snapshot)
        
        # Compare activities
        rows = self._compare_snapshot_activities(source_activities, target_activities)
        summary = _compute_summary(rows)
        
        return ProjectComparisonResult(
            mode="project_vs_project",
            source_project_id=source_project_id,
            target_project_id=target_project_id,
            source_revision=1,
            target_revision=1,
            rows=rows,
            added_count=summary["added"],
            removed_count=summary["removed"],
            updated_count=summary["updated"],
            unchanged_count=summary["unchanged"],
            total_start_variance_days=summary["total_start_variance_days"],
            total_finish_variance_days=summary["total_finish_variance_days"],
            total_cost_variance=summary["total_cost_variance"],
        )


def _parse_date_or_none(value: Any) -> date | None:
    """Parse date string or return None."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


def _parse_decimal_or_none(value: Any) -> Decimal | None:
    """Parse decimal value or return None."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _date_diff_days(target: Any, source: Any) -> int:
    """Calculate date difference in days."""
    target_date = _parse_date_or_none(target)
    source_date = _parse_date_or_none(source)
    if target_date is None or source_date is None:
        return 0
    return (target_date - source_date).days


def _decimal_diff(target: Any, source: Any) -> Decimal:
    """Calculate decimal difference."""
    target_dec = _parse_decimal_or_none(target)
    source_dec = _parse_decimal_or_none(source)
    if target_dec is None or source_dec is None:
        return Decimal("0")
    return target_dec - source_dec


__all__ = [
    "ComparisonMode",
    "ProjectComparisonRow",
    "ProjectComparisonResult",
    "ProjectComparisonService",
]
