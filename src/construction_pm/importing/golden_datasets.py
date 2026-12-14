"""Slice 10 — Golden Test Datasets.

Provides infrastructure for round-trip testing against known-good datasets.
Two sources:
  1. Synthetic fixtures for deterministic, boundary, and negative tests
  2. Real account project exports (when database access is available)

The reference workbook CUBI_Three_Reference_Projects_Master_Data_v1-1.xlsx
is not currently available in the repository. Tests requiring it are marked
BLOCKED_PENDING_REFERENCE_FILES.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Mapping, Sequence


class DatasetStatus(Enum):
    AVAILABLE = "available"
    BLOCKED_PENDING_REFERENCE_FILES = "blocked_pending_reference_files"
    BLOCKED_DATABASE_UNAVAILABLE = "blocked_database_unavailable"


@dataclass(frozen=True)
class GoldenDataset:
    name: str
    status: DatasetStatus
    format: str
    record_counts: dict[str, int]
    checksum: str = ""
    provenance: str = ""
    blocked_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status.value,
            "format": self.format,
            "record_counts": self.record_counts,
            "checksum": self.checksum,
            "provenance": self.provenance,
            "blocked_reason": self.blocked_reason,
        }


@dataclass
class GoldenDatasetRegistry:
    datasets: dict[str, GoldenDataset] = field(default_factory=dict)

    def register(self, dataset: GoldenDataset) -> None:
        self.datasets[dataset.name] = dataset

    def get(self, name: str) -> GoldenDataset | None:
        return self.datasets.get(name)

    def available_datasets(self) -> list[GoldenDataset]:
        return [d for d in self.datasets.values() if d.status == DatasetStatus.AVAILABLE]

    def blocked_datasets(self) -> list[GoldenDataset]:
        return [d for d in self.datasets.values() if d.status != DatasetStatus.AVAILABLE]

    def summary(self) -> dict[str, Any]:
        return {
            "total": len(self.datasets),
            "available": len(self.available_datasets()),
            "blocked": len(self.blocked_datasets()),
            "datasets": {name: d.to_dict() for name, d in self.datasets.items()},
        }


def build_synthetic_activity_dataset() -> dict[str, Sequence[Mapping[str, Any]]]:
    return {
        "activity": [
            {
                "id": "A100",
                "name": "Foundation",
                "duration_hours": 120,
                "start_date": "2026-01-20",
                "finish_date": "2026-01-25",
                "percent_complete": 50,
                "constraint_type": "FS",
                "calendar_id": "CAL-001",
            },
            {
                "id": "A101",
                "name": "Framing",
                "duration_hours": 240,
                "start_date": "2026-02-01",
                "finish_date": "2026-02-10",
                "percent_complete": 0,
                "constraint_type": "FS",
                "calendar_id": "CAL-001",
            },
            {
                "id": "A102",
                "name": "Roofing",
                "duration_hours": 80,
                "start_date": "2026-02-11",
                "finish_date": "2026-02-14",
                "percent_complete": 0,
                "constraint_type": "SS",
                "lag_hours": 24,
                "calendar_id": "CAL-001",
            },
        ],
        "relationship": [
            {"id": "R1", "predecessor_id": "A100", "successor_id": "A101", "type": "FS", "lag_hours": 0},
            {"id": "R2", "predecessor_id": "A101", "successor_id": "A102", "type": "SS", "lag_hours": 24},
        ],
        "resource": [
            {"id": "RES-001", "name": "Laborer", "type": "LABOR", "rate": Decimal("25.50"), "max_units": Decimal("1.0")},
            {"id": "RES-002", "name": "Excavator", "type": "EQUIPMENT", "rate": Decimal("150.00"), "max_units": Decimal("0.5")},
        ],
        "assignment": [
            {"id": "ASGN-001", "activity_id": "A100", "resource_id": "RES-001", "units": Decimal("1.0")},
            {"id": "ASGN-002", "activity_id": "A101", "resource_id": "RES-001", "units": Decimal("0.5")},
            {"id": "ASGN-003", "activity_id": "A100", "resource_id": "RES-002", "units": Decimal("0.25")},
        ],
        "calendar": [
            {
                "id": "CAL-001",
                "name": "Standard 5-day",
                "working_weekdays": [0, 1, 2, 3, 4],
                "hours_per_day": "8",
                "holidays": ["2026-01-01", "2026-12-25"],
            },
        ],
        "baseline": [
            {
                "id": "BL-001",
                "name": "Project Baseline",
                "type": "PRIMARY",
                "source_revision": 0,
            },
        ],
    }


def build_boundary_dataset() -> dict[str, Sequence[Mapping[str, Any]]]:
    return {
        "activity": [
            {
                "id": "EDGE-001",
                "name": "Zero Duration",
                "duration_hours": 0,
                "start_date": "2026-01-01",
                "finish_date": "2026-01-01",
                "percent_complete": 0,
            },
            {
                "id": "EDGE-002",
                "name": "Null Fields",
                "duration_hours": None,
                "start_date": None,
                "finish_date": None,
                "percent_complete": None,
                "constraint_type": None,
            },
            {
                "id": "EDGE-003",
                "name": "Decimal Precision",
                "duration_hours": Decimal("0.001"),
                "start_date": "2026-06-15",
                "finish_date": "2026-06-15",
                "percent_complete": Decimal("33.333"),
            },
            {
                "id": "EDGE-004",
                "name": "Empty String",
                "duration_hours": 8,
                "start_date": "2026-03-01",
                "finish_date": "2026-03-01",
                "name_suffix": "",
            },
            {
                "id": "EDGE-005",
                "name": "Boolean False",
                "duration_hours": 16,
                "start_date": "2026-04-01",
                "finish_date": "2026-04-02",
                "is_milestone": False,
            },
        ],
    }


def build_negative_dataset() -> dict[str, Sequence[Mapping[str, Any]]]:
    return {
        "activity": [
            {
                "id": "NEG-001",
                "name": "Negative Duration",
                "duration_hours": -10,
                "start_date": "2026-01-01",
            },
            {
                "id": "NEG-002",
                "name": "Future Finish Before Start",
                "duration_hours": 8,
                "start_date": "2026-06-15",
                "finish_date": "2026-06-10",
            },
            {
                "id": "NEG-003",
                "name": "Over 100 Percent",
                "duration_hours": 40,
                "start_date": "2026-01-01",
                "percent_complete": 150,
            },
        ],
    }


def build_default_registry() -> GoldenDatasetRegistry:
    registry = GoldenDatasetRegistry()

    registry.register(
        GoldenDataset(
            name="synthetic_activities",
            status=DatasetStatus.AVAILABLE,
            format="python_dict",
            record_counts={
                "activity": 3,
                "relationship": 2,
                "resource": 2,
                "assignment": 3,
                "calendar": 1,
                "baseline": 1,
            },
            provenance="Synthetic fixture for deterministic round-trip tests",
        )
    )

    registry.register(
        GoldenDataset(
            name="boundary_values",
            status=DatasetStatus.AVAILABLE,
            format="python_dict",
            record_counts={"activity": 5},
            provenance="Synthetic fixture for zero/null/decimal/empty/false edge cases",
        )
    )

    registry.register(
        GoldenDataset(
            name="negative_cases",
            status=DatasetStatus.AVAILABLE,
            format="python_dict",
            record_counts={"activity": 3},
            provenance="Synthetic fixture for invalid data that should fail validation",
        )
    )

    registry.register(
        GoldenDataset(
            name="CUBI-REF-001",
            status=DatasetStatus.BLOCKED_PENDING_REFERENCE_FILES,
            format="xlsx",
            record_counts={},
            blocked_reason="CUBI_Three_Reference_Projects_Master_Data_v1-1.xlsx not found in repository",
        )
    )

    registry.register(
        GoldenDataset(
            name="CUBI-REF-002",
            status=DatasetStatus.BLOCKED_PENDING_REFERENCE_FILES,
            format="xlsx",
            record_counts={},
            blocked_reason="CUBI_Three_Reference_Projects_Master_Data_v1-1.xlsx not found in repository",
        )
    )

    registry.register(
        GoldenDataset(
            name="CUBI-REF-003",
            status=DatasetStatus.BLOCKED_PENDING_REFERENCE_FILES,
            format="xlsx",
            record_counts={},
            blocked_reason="CUBI_Three_Reference_Projects_Master_Data_v1-1.xlsx not found in repository",
        )
    )

    registry.register(
        GoldenDataset(
            name="real_account_projects",
            status=DatasetStatus.BLOCKED_DATABASE_UNAVAILABLE,
            format="xlsx",
            record_counts={},
            blocked_reason="CONSTRUCTION_PM_DATABASE_URL not configured; cannot enumerate or export real account projects",
        )
    )

    return registry
