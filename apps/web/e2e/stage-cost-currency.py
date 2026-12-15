#!/usr/bin/env python3
"""Stage one cost row on a preview project so the baseline capture can detect a currency.

Why this exists
---------------
Line 2, SC-08. Help G57535-02 p.22 makes the *Prior to merging* check box the rollback
for a merge, and `P6BaselineCaptureService` takes its currency from the project's own cost
rows (``_rollup_budget`` reads assignments and expenses), refusing
``BASELINE_CAPTURE_CURRENCY_REQUIRED`` when there are none -- the documented rule of
``p6_baseline_capture``, mirrored by ``tests/test_scenario_http_routes.py``. The preview's
seeded projects carry resource *rates* but no assignments, so a browser run that simply
ticks the box meets a refusal, not a baseline, and proves nothing about the happy path.

What it does
------------
Nothing is invented: it writes exactly the row the product's Costs page would have written,
through :class:`~construction_pm.p6_resource_assignment_repository.SQLiteP6ResourceAssignmentRepository`,
against the temporary database of the managed preview runtime the probe started itself. The
activity is the project's own lowest-id activity, the resource is the one the preview fixture
seeds for that project, and the currency is the one its rate facts use.

It is idempotent (the repository upserts on the primary key), so the probe may call it on every
run. It never writes to a production database.

Usage:
  py -3 e2e/stage-cost-currency.py --database <preview.sqlite3> [--project preview-rps-01]
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path

def _repo_root() -> Path:
    """Find the checkout that owns src/construction_pm.

    A fixed parents[] index is wrong for this path (e2e -> web -> apps -> repo) and
    would silently fall back to the editable-installed copy of another clone.
    """
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "src" / "construction_pm").is_dir():
            return candidate
    raise SystemExit("repo root with src/construction_pm not found")


ROOT = _repo_root()
sys.path.insert(0, str(ROOT / "src"))

from construction_pm.activity_master_repository import SQLiteActivityMasterRepository  # noqa: E402
from construction_pm.backend_p0.models import BackendScope  # noqa: E402
from construction_pm.p6_resource_assignment_repository import (  # noqa: E402
    P6ResourceAssignment,
    SQLiteP6ResourceAssignmentRepository,
)
from construction_pm.preview.storage import PREVIEW_TENANT_ID  # noqa: E402

ASSIGNMENT_ID = "E2E-SCENARIO-COST"
COST_CURRENCY = "USD"
PLANNED_COST = Decimal("1200.00")
# The preview fixture's own resource for preview-rps-01; a stranger id would not be what
# the Costs page could have offered.
RESOURCE_BY_PROJECT = {"preview-rps-01": "RPS-CIVIL-CREW", "preview-nse-02": "NSE-DESIGN-TEAM"}
UNIT_BY_PROJECT = {"preview-rps-01": "crew-day", "preview-nse-02": "team-day"}


def stage(database: str, project_id: str) -> dict:
    connection = sqlite3.connect(database, timeout=30)
    try:
        connection.execute("PRAGMA busy_timeout=30000")
        row = connection.execute(
            "SELECT project_revision FROM preview_project WHERE tenant_id=? AND project_id=?",
            (PREVIEW_TENANT_ID, project_id),
        ).fetchone()
        if row is None:
            raise SystemExit(f"preview project {project_id!r} is not in {database}")
        scope = BackendScope(PREVIEW_TENANT_ID, project_id, int(row[0]))
        activities = sorted(
            SQLiteActivityMasterRepository(connection).list(scope),
            key=lambda item: item.activity_id,
        )
        if not activities:
            raise SystemExit(f"preview project {project_id!r} has no activities to cost")
        activity_id = activities[0].activity_id
        repository = SQLiteP6ResourceAssignmentRepository(connection)
        repository.upsert(
            P6ResourceAssignment(
                scope=scope,
                assignment_id=ASSIGNMENT_ID,
                activity_id=activity_id,
                resource_id=RESOURCE_BY_PROJECT.get(project_id, f"{project_id}-CREW"),
                planned_cost=PLANNED_COST,
                currency=COST_CURRENCY,
                unit=UNIT_BY_PROJECT.get(project_id, "day"),
            )
        )
        connection.commit()
        currencies = sorted(
            {
                str(getattr(item, "currency", "") or "")
                for item in repository.list(scope)
                if getattr(item, "currency", None)
            }
        )
        return {
            "project_id": project_id,
            "assignment_id": ASSIGNMENT_ID,
            "activity_id": activity_id,
            "planned_cost": str(PLANNED_COST),
            "detected_currencies": currencies,
        }
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--database", required=True)
    parser.add_argument("--project", default="preview-rps-01")
    args = parser.parse_args()
    print(json.dumps(stage(args.database, args.project), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
