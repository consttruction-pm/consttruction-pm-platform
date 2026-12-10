"""Tests for project comparison and variance analysis (CMP-01)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from construction_pm.project_comparison import (
    ComparisonMode,
    ProjectComparisonResult,
    ProjectComparisonRow,
    ProjectComparisonService,
    _convert_baseline_comparison,
    _compute_summary,
)
from construction_pm.p6_baseline_update import P6BaselineActivityComparison


def _make_comparison(
    activity_id: str,
    *,
    status: str = "unchanged",
    baseline_start: date = date(2026, 1, 1),
    current_start: date = date(2026, 1, 1),
    baseline_finish: date = date(2026, 1, 10),
    current_finish: date = date(2026, 1, 10),
    start_variance: int | None = None,
    finish_variance: int | None = None,
    baseline_cost: Decimal = Decimal("1000"),
    current_cost: Decimal = Decimal("1000"),
    cost_variance: Decimal | None = None,
    wbs_changed: bool = False,
    baseline_wbs: str = "WBS-001",
    current_wbs: str = "WBS-001",
) -> P6BaselineActivityComparison:
    """Create a test baseline comparison."""
    return P6BaselineActivityComparison(
        activity_id=activity_id,
        status=status,
        baseline_planned_start=baseline_start,
        baseline_planned_finish=baseline_finish,
        baseline_budgeted_cost=baseline_cost,
        current_planned_start=current_start,
        current_planned_finish=current_finish,
        current_budgeted_cost=current_cost,
        start_variance_days=start_variance,
        finish_variance_days=finish_variance,
        budget_variance=cost_variance,
        wbs_changed=wbs_changed,
        technique_changed=False,
        baseline_wbs_id=baseline_wbs,
        current_wbs_id=current_wbs,
        baseline_earned_value_technique="activity_percent_complete",
        current_earned_value_technique="activity_percent_complete",
        baseline_currency="USD",
        current_currency="USD",
        currency_changed=False,
    )


class TestProjectComparisonRow:
    """Test ProjectComparisonRow data structure."""
    
    def test_to_payload_includes_all_fields(self):
        """Row payload includes schedule, cost, WBS, and technique."""
        row = ProjectComparisonRow(
            activity_id="A001",
            status="updated",
            baseline_start=date(2026, 1, 1),
            current_start=date(2026, 1, 5),
            start_variance_days=4,
            baseline_finish=date(2026, 1, 10),
            current_finish=date(2026, 1, 15),
            finish_variance_days=5,
            baseline_cost=Decimal("1000"),
            current_cost=Decimal("1200"),
            cost_variance=Decimal("200"),
            wbs_changed=True,
            baseline_wbs="WBS-001",
            current_wbs="WBS-002",
            technique_changed=False,
            baseline_technique="activity_percent_complete",
            current_technique="activity_percent_complete",
        )
        
        payload = row.to_payload()
        
        assert payload["activity_id"] == "A001"
        assert payload["status"] == "updated"
        assert payload["schedule_variance"]["variance_days"] == 4
        assert payload["schedule_variance"]["variance_days_finish"] == 5
        assert payload["cost_variance"]["variance"] == "200"
        assert payload["wbs"]["changed"] is True


class TestConvertBaselineComparison:
    """Test conversion from P6BaselineActivityComparison."""
    
    def test_convert_unchanged_comparison(self):
        """Unchanged comparison has zero variances."""
        comparison = _make_comparison("A001", status="unchanged")
        
        row = _convert_baseline_comparison(comparison)
        
        assert row.activity_id == "A001"
        assert row.status == "unchanged"
        assert row.start_variance_days is None
        assert row.cost_variance is None
    
    def test_convert_updated_comparison_with_variances(self):
        """Updated comparison shows variances."""
        comparison = _make_comparison(
            "A001",
            status="updated",
            baseline_start=date(2026, 1, 1),
            current_start=date(2026, 1, 5),
            start_variance=4,
            baseline_cost=Decimal("1000"),
            current_cost=Decimal("1200"),
            cost_variance=Decimal("200"),
        )
        
        row = _convert_baseline_comparison(comparison)
        
        assert row.status == "updated"
        assert row.start_variance_days == 4
        assert row.cost_variance == Decimal("200")
    
    def test_convert_added_comparison(self):
        """Added comparison has no baseline values."""
        comparison = _make_comparison(
            "A001",
            status="added",
            baseline_start=None,
            baseline_finish=None,
            baseline_cost=None,
        )
        
        row = _convert_baseline_comparison(comparison)
        
        assert row.status == "added"
        assert row.baseline_start is None
        assert row.current_start == date(2026, 1, 1)
    
    def test_convert_removed_comparison(self):
        """Removed comparison has no current values."""
        comparison = _make_comparison(
            "A001",
            status="removed",
            current_start=None,
            current_finish=None,
            current_cost=None,
        )
        
        row = _convert_baseline_comparison(comparison)
        
        assert row.status == "removed"
        assert row.baseline_start == date(2026, 1, 1)
        assert row.current_start is None


class TestComputeSummary:
    """Test summary computation."""
    
    def test_summary_counts_by_status(self):
        """Summary counts activities by status."""
        rows = (
            ProjectComparisonRow("A001", "added"),
            ProjectComparisonRow("A002", "removed"),
            ProjectComparisonRow("A003", "updated"),
            ProjectComparisonRow("A004", "unchanged"),
            ProjectComparisonRow("A005", "unchanged"),
        )
        
        summary = _compute_summary(rows)
        
        assert summary["added"] == 1
        assert summary["removed"] == 1
        assert summary["updated"] == 1
        assert summary["unchanged"] == 2
    
    def test_summary_aggregates_variances(self):
        """Summary aggregates schedule and cost variances."""
        rows = (
            ProjectComparisonRow(
                "A001", "updated",
                start_variance_days=2,
                finish_variance_days=3,
                cost_variance=Decimal("100"),
            ),
            ProjectComparisonRow(
                "A002", "updated",
                start_variance_days=4,
                finish_variance_days=5,
                cost_variance=Decimal("200"),
            ),
        )
        
        summary = _compute_summary(rows)
        
        assert summary["total_start_variance_days"] == 6
        assert summary["total_finish_variance_days"] == 8
        assert summary["total_cost_variance"] == Decimal("300")


class TestProjectComparisonResult:
    """Test ProjectComparisonResult data structure."""
    
    def test_to_payload_includes_mode_and_projects(self):
        """Result payload includes comparison mode and project IDs."""
        result = ProjectComparisonResult(
            mode="project_vs_baseline",
            source_project_id="PROJ-001",
            target_project_id="PROJ-001",
            baseline_id="BL-001",
            rows=(),
        )
        
        payload = result.to_payload()
        
        assert payload["mode"] == "project_vs_baseline"
        assert payload["source"]["project_id"] == "PROJ-001"
        assert payload["target"]["baseline_id"] == "BL-001"
    
    def test_to_payload_includes_summary(self):
        """Result payload includes summary statistics."""
        result = ProjectComparisonResult(
            mode="project_vs_baseline",
            source_project_id="PROJ-001",
            target_project_id="PROJ-001",
            rows=(),
            added_count=5,
            removed_count=3,
            updated_count=10,
            unchanged_count=20,
            total_start_variance_days=15,
            total_cost_variance=Decimal("1000"),
        )
        
        payload = result.to_payload()
        
        assert payload["summary"]["counts"]["added"] == 5
        assert payload["summary"]["counts"]["removed"] == 3
        assert payload["summary"]["aggregate_variance"]["total_start_variance_days"] == 15
        assert payload["summary"]["aggregate_variance"]["total_cost_variance"] == "1000"


class TestProjectComparisonService:
    """Test ProjectComparisonService."""
    
    def test_compare_project_vs_baseline_returns_result(self):
        """Service returns comparison result for project vs baseline."""
        baseline_service = MagicMock()
        activity_repository = MagicMock()
        
        # Mock baseline service to return empty comparison
        baseline_service.compare_from_source.return_value = ()
        
        service = ProjectComparisonService(
            baseline_service=baseline_service,
            activity_repository=activity_repository,
        )
        
        result = service.compare_project_vs_baseline(
            project_id="PROJ-001",
            baseline_id="BL-001",
            tenant_id="TENANT-001",
            expected_revision=0,
        )
        
        assert result.mode == "project_vs_baseline"
        assert result.source_project_id == "PROJ-001"
        assert result.baseline_id == "BL-001"
    
    def test_compare_revisions_raises_not_implemented(self):
        """Revision comparison requires snapshot repository."""
        service = ProjectComparisonService(
            baseline_service=MagicMock(),
            activity_repository=MagicMock(),
            snapshot_repository=None,
        )
        
        with pytest.raises(NotImplementedError, match="REVISION_COMPPARISON_REQUIRES_SNAPSHOT_REPOSITORY"):
            service.compare_revisions(
                project_id="PROJ-001",
                source_revision=0,
                target_revision=1,
                tenant_id="TENANT-001",
            )
    
    def test_compare_revisions_with_snapshots(self):
        """Revision comparison works with snapshot repository."""
        from datetime import datetime
        from construction_pm.schedule_input_snapshot_repository import ScheduleInputSnapshot
        from construction_pm.backend_p0.models import BackendScope
        
        baseline_service = MagicMock()
        activity_repository = MagicMock()
        snapshot_repository = MagicMock()
        
        # Create mock snapshots
        source_scope = BackendScope(
            tenant_id="TENANT-001",
            project_id="PROJ-001",
            project_revision=0,
        )
        target_scope = BackendScope(
            tenant_id="TENANT-001",
            project_id="PROJ-001",
            project_revision=1,
        )
        
        source_snapshot = ScheduleInputSnapshot(
            scope=source_scope,
            snapshot_id="snap-001",
            snapshot_hash="hash-001",
            canonical_payload='{"activities": [{"activity_id": "A001", "planned_start": "2026-01-01", "planned_finish": "2026-01-10", "budgeted_cost": "1000", "wbs_id": "WBS-001"}]}',
            calculation_identity="calc-001",
            created_at=datetime(2026, 1, 1),
            record_revision=0,
            calculation_identity_version=2,
        )
        
        target_snapshot = ScheduleInputSnapshot(
            scope=target_scope,
            snapshot_id="snap-002",
            snapshot_hash="hash-002",
            canonical_payload='{"activities": [{"activity_id": "A001", "planned_start": "2026-01-05", "planned_finish": "2026-01-15", "budgeted_cost": "1200", "wbs_id": "WBS-001"}]}',
            calculation_identity="calc-002",
            created_at=datetime(2026, 1, 2),
            record_revision=0,
            calculation_identity_version=2,
        )
        
        snapshot_repository.list.side_effect = [
            [source_snapshot],
            [target_snapshot],
        ]
        
        service = ProjectComparisonService(
            baseline_service=baseline_service,
            activity_repository=activity_repository,
            snapshot_repository=snapshot_repository,
        )
        
        result = service.compare_revisions(
            project_id="PROJ-001",
            source_revision=0,
            target_revision=1,
            tenant_id="TENANT-001",
        )
        
        assert result.mode == "revision_vs_revision"
        assert result.source_revision == 0
        assert result.target_revision == 1
        assert len(result.rows) == 1
        assert result.rows[0].status == "updated"
        assert result.rows[0].start_variance_days == 4
        assert result.rows[0].cost_variance == Decimal("200")
    
    def test_compare_projects_raises_without_snapshot_repository(self):
        """Project comparison requires snapshot repository."""
        service = ProjectComparisonService(
            baseline_service=MagicMock(),
            activity_repository=MagicMock(),
            snapshot_repository=None,
        )
        
        with pytest.raises(NotImplementedError, match="PROJECT_COMPARISON_REQUIRES_SNAPSHOT_REPOSITORY"):
            service.compare_projects(
                source_project_id="PROJ-001",
                target_project_id="PROJ-002",
                tenant_id="TENANT-001",
            )
    
    def test_compare_projects_raises_for_identical_projects(self):
        """Project comparison rejects identical source and target."""
        service = ProjectComparisonService(
            baseline_service=MagicMock(),
            activity_repository=MagicMock(),
            snapshot_repository=MagicMock(),
        )
        
        with pytest.raises(ValueError, match="SOURCE_AND_TARGET_PROJECTS_IDENTICAL"):
            service.compare_projects(
                source_project_id="PROJ-001",
                target_project_id="PROJ-001",
                tenant_id="TENANT-001",
            )
    
    def test_compare_projects_with_snapshots(self):
        """Project comparison works with snapshot repository."""
        from datetime import datetime
        from construction_pm.schedule_input_snapshot_repository import ScheduleInputSnapshot
        from construction_pm.backend_p0.models import BackendScope
        
        baseline_service = MagicMock()
        activity_repository = MagicMock()
        snapshot_repository = MagicMock()
        
        source_scope = BackendScope(
            tenant_id="TENANT-001",
            project_id="PROJ-001",
            project_revision=1,
        )
        target_scope = BackendScope(
            tenant_id="TENANT-001",
            project_id="PROJ-002",
            project_revision=1,
        )
        
        source_snapshot = ScheduleInputSnapshot(
            scope=source_scope,
            snapshot_id="snap-src",
            snapshot_hash="hash-src",
            canonical_payload='{"activities": [{"activity_id": "A001", "planned_start": "2026-01-01", "planned_finish": "2026-01-10", "budgeted_cost": "1000", "wbs_id": "WBS-001"}, {"activity_id": "A002", "planned_start": "2026-02-01", "planned_finish": "2026-02-15", "budgeted_cost": "2000", "wbs_id": "WBS-002"}]}',
            calculation_identity="calc-src",
            created_at=datetime(2026, 1, 1),
            record_revision=0,
            calculation_identity_version=2,
        )
        
        target_snapshot = ScheduleInputSnapshot(
            scope=target_scope,
            snapshot_id="snap-tgt",
            snapshot_hash="hash-tgt",
            canonical_payload='{"activities": [{"activity_id": "A001", "planned_start": "2026-01-05", "planned_finish": "2026-01-15", "budgeted_cost": "1200", "wbs_id": "WBS-001"}, {"activity_id": "A003", "planned_start": "2026-03-01", "planned_finish": "2026-03-20", "budgeted_cost": "3000", "wbs_id": "WBS-003"}]}',
            calculation_identity="calc-tgt",
            created_at=datetime(2026, 1, 2),
            record_revision=0,
            calculation_identity_version=2,
        )
        
        snapshot_repository.list.side_effect = [
            [source_snapshot],
            [target_snapshot],
        ]
        
        service = ProjectComparisonService(
            baseline_service=baseline_service,
            activity_repository=activity_repository,
            snapshot_repository=snapshot_repository,
        )
        
        result = service.compare_projects(
            source_project_id="PROJ-001",
            target_project_id="PROJ-002",
            tenant_id="TENANT-001",
        )
        
        assert result.mode == "project_vs_project"
        assert result.source_project_id == "PROJ-001"
        assert result.target_project_id == "PROJ-002"
        assert len(result.rows) == 3
        
        row_by_id = {r.activity_id: r for r in result.rows}
        assert row_by_id["A001"].status == "updated"
        assert row_by_id["A001"].start_variance_days == 4
        assert row_by_id["A001"].cost_variance == Decimal("200")
        assert row_by_id["A002"].status == "removed"
        assert row_by_id["A003"].status == "added"
        
        assert result.added_count == 1
        assert result.removed_count == 1
        assert result.updated_count == 1

