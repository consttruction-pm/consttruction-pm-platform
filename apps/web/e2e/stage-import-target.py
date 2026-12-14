#!/usr/bin/env python3
"""Stage an empty import-target project inside a preview database.

Why this exists
---------------
The workbook browser witness must import a source project's workbook into a
*different* project. Importing a project's own rows back into itself answers
``*_ALREADY_EXISTS`` for nearly every row — the validator is right to refuse, but
that refusal is not a round trip. This helper creates the target through the
product's own ``PreviewStore`` (the store the runtime itself uses), attaches the
standard demo members so the register lists it, and writes nothing else.

Re-running against an already created target is a no-op. It never writes to a
production database; the probe passes the database of the preview runtime it is
already testing.

Usage:
  py -3 e2e/stage-import-target.py --database <preview.sqlite3> [--project CUBI-WB-TARGET-001]
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

def _repo_root() -> Path:
    """Walk up until the checkout that owns src/construction_pm is found.

    A fixed parents[] index is wrong for this path (e2e/ -> web/ -> apps/ -> repo/) and would
    silently fall back to the editable-installed copy of another clone.
    """
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "src" / "construction_pm").is_dir():
            return candidate
    raise SystemExit("repo root with src/construction_pm not found")


ROOT = _repo_root()
sys.path.insert(0, str(ROOT / "src"))

from construction_pm.preview.storage import (  # noqa: E402
    DEMO_PROJECT_MEMBER_USER_IDS,
    PREVIEW_TENANT_ID,
    PreviewStore,
)

DEFAULT_PROJECT_ID = "CUBI-WB-TARGET-001"
TARGET_NAME = "Workbook import target"


def stage(database: str, project_id: str = DEFAULT_PROJECT_ID) -> str:
    connection = sqlite3.connect(database, timeout=30)
    try:
        connection.execute("PRAGMA busy_timeout=30000")
        existing = connection.execute(
            "SELECT 1 FROM preview_project WHERE tenant_id=? AND project_id=?",
            (PREVIEW_TENANT_ID, project_id),
        ).fetchone()
        if existing is not None:
            return f"{project_id} already staged"
        store = PreviewStore(connection)
        store.insert_project(
            tenant_id=PREVIEW_TENANT_ID,
            project_id=project_id,
            name=TARGET_NAME,
            revision=1,
            wbs_by_activity={},
            demo=True,
            created_at=datetime.now(timezone.utc),
            description="Empty target staged for the workbook round-trip witness.",
            business_domain="Infrastructure",
        )
        store.add_members(PREVIEW_TENANT_ID, project_id, DEMO_PROJECT_MEMBER_USER_IDS)
        connection.commit()
        return f"{project_id} staged"
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage an empty workbook import target.")
    parser.add_argument("--database", required=True)
    parser.add_argument("--project", default=DEFAULT_PROJECT_ID)
    args = parser.parse_args()
    print(stage(args.database, args.project))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
