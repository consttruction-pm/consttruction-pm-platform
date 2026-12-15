#!/usr/bin/env python3
"""Stage a duplicate relationship pair on a preview project so the difference report can answer with Help's fourth status.

Why this exists
---------------
Line 2, SC-10. Help G57535-02 printed p.25 of 61 asks "What happens when there are duplicate
records for resources?" and answers "The resources will not be updated. You will have to update
the resources in the source project manually."; the status list on p.113 of 187 names
*Duplicate Record* as one of the four the preview grid can show. `scenario_diff.py` implements
exactly that: :func:`_duplicates` counts identity collisions inside one side, and every
collision gets **an additional** ``STATUS_DUPLICATE_RECORD`` row that is not merge-selectable
(:meth:`EntityDifference.is_merge_selectable` refuses the status by name). ``tests/test_scenario_diff.py``
pins the engine half; nothing had ever shown the row in the page.

The preview fixture cannot produce the collision on purpose: `activity_master`'s primary key is
``(tenant_id, project_id, activity_id)``, and a project's relationships are keyed by
``relationship_id`` while the diff's identity is ``(predecessor, successor, type)`` -- so two
distinct rows may carry the same pair, which is precisely the case Help describes. The live
``POST .../p6/relationships`` route is the product's own door for that write; this script is the
fallback used when the runtime rejects a second row, and it writes through the product's
:class:`~construction_pm.relationship_master_repository.SQLiteRelationshipMasterRepository`
against the temporary database of the managed preview runtime the probe started itself.

It is idempotent (it checks for its own row first), so the probe may call it on every run. It
never writes to a production database.

Usage:
  py -3 e2e/stage-duplicate-relationship.py --database <preview.sqlite3> --project <reflection-id>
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

from construction_pm.backend_p0.models import BackendScope  # noqa: E402
from construction_pm.preview.storage import PREVIEW_TENANT_ID  # noqa: E402
from construction_pm.relationship_master_repository import (  # noqa: E402
    RelationshipMaster,
    SQLiteRelationshipMasterRepository,
)
from construction_pm.scheduling.relationships import RelationshipType  # noqa: E402,F401
from construction_pm.scenario_diff import _display  # noqa: E402
from construction_pm.scheduling.time_duration import DurationUnit  # noqa: E402

STAGED_RELATIONSHIP_ID = "E2E-SCENARIO-DUP"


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
        repository = SQLiteRelationshipMasterRepository(connection)
        existing = list(repository.list(scope))
        if not existing:
            raise SystemExit(f"preview project {project_id!r} has no relationships to duplicate")

        already = [item for item in existing if item.relationship_id == STAGED_RELATIONSHIP_ID]
        if already:
            return {
                "project_id": project_id,
                "staged": False,
                "relationship_id": STAGED_RELATIONSHIP_ID,
                "pair": [already[0].predecessor_id, already[0].successor_id, _kind(already[0].relationship_type)],
                "rows": len(existing),
                "collisions": _collisions(existing),
                "note": "the staged row was already present; the probe may re-run",
            }

        # Copy the pair of an existing row under a different relationship id: same identity,
        # different record, which is the collision the diff reports and the merge must not resolve.
        template = existing[0]
        repository.save(
            RelationshipMaster(
                scope=scope,
                relationship_id=STAGED_RELATIONSHIP_ID,
                predecessor_id=template.predecessor_id,
                successor_id=template.successor_id,
                relationship_type=template.relationship_type,
                lag_value=Decimal(str(getattr(template, "lag_value", "0") or 0)),
                lag_unit=getattr(template, "lag_unit", DurationUnit.WORKING_DAY),
            ),
            expected_revision=0,
        )
        connection.commit()
        after = list(repository.list(scope))
        return {
            "project_id": project_id,
            "staged": True,
            "relationship_id": STAGED_RELATIONSHIP_ID,
            "template_relationship_id": template.relationship_id,
            "pair": [template.predecessor_id, template.successor_id, _kind(template.relationship_type)],
            "rows": len(after),
            "collisions": _collisions(after),
        }
    finally:
        connection.close()


def _kind(value) -> str:
    """The identity part the product itself uses.

    ``scenario_diff`` builds a duplicate row's ``entity_id`` from ``_display`` of the
    relationship type (scenario_diff.py:296), and ``RelationshipType`` is a plain
    ``(str, Enum)`` mixin, so on Python 3.11+ that text is ``"RelationshipType.FS"`` and
    not ``"FS"``. This stager must key on the same string the collision row will carry,
    or the probe would compare two different spellings of one identity. The leak of a
    Python repr into an API-level ``entity_id`` is recorded in the fix-log; nothing on the
    screen shows it (the dialog renders ``title`` and the status cell, not the id).
    """

    return _display(value)


def _collisions(rows) -> dict:
    counts: dict = {}
    for item in rows:
        key = f"{item.predecessor_id}~{item.successor_id}~{_kind(item.relationship_type)}"
        counts[key] = counts.get(key, 0) + 1
    return {key: total for key, total in counts.items() if total > 1}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--database", required=True)
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.database, args.project), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
