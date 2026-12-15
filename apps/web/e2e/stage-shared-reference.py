#!/usr/bin/env python3
"""Stage a shared reference build inside a preview database (Line 2, SC-05 fixture).

Why this exists
---------------
The Projects register renders a *Shared* row from ``GET /api/shared-projects``, and
both storages scope that read model to the DAM build identity ``CUBI-DAM-001`` once
it is registered in ``cubi_reference_project``. The preview seeds the three
``CUBI-REF-00x`` reference builds instead, so they classify as ordinary personal
rows and the register never showed a shared row in a browser. That left the
read-only refusal branch (DEC-013) without a browser witness.

What it does
------------
Nothing is invented and nothing else is touched. The database is left in the shape
the product's own reference importer leaves it:

* one project row through :meth:`PreviewStore.insert_project` (the store the runtime
  itself uses), with no ``preview_project_member`` rows, so membership cannot be the
  reason for the refusal, and
* the registry row through :class:`SQLiteReferenceJournal` -- the product's SQLite
  journal -- via ``prepare()`` + ``register_reference()`` + ``commit()``.

Re-running against an already registered project is a no-op, so the browser probe
may call it on every run. It never writes to a production database; the probe passes
the temporary database of the managed preview runtime it started itself.

Usage:
  py -3 e2e/stage-shared-reference.py --database <preview.sqlite3>
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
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

from construction_pm.importing.reference_journal import SQLiteReferenceJournal  # noqa: E402
from construction_pm.preview.storage import PREVIEW_TENANT_ID, PreviewStore  # noqa: E402

SHARED_PROJECT_ID = "CUBI-DAM-001"
SHARED_PROJECT_NAME = "Dam Reference Build (shared)"
SHARED_REVISION = 3
SOURCE_SHA256 = "0" * 64


def stage(database: str, project_id: str = SHARED_PROJECT_ID) -> str:
    connection = sqlite3.connect(database, timeout=30)
    try:
        connection.execute("PRAGMA busy_timeout=30000")
        registered = connection.execute(
            "SELECT 1 FROM cubi_reference_project WHERE tenant_id=? AND project_id=?",
            (PREVIEW_TENANT_ID, project_id),
        ).fetchone()
        if registered is not None:
            return f"{project_id} already registered as shared"
        store = PreviewStore(connection)
        store.insert_project(
            tenant_id=PREVIEW_TENANT_ID,
            project_id=project_id,
            name=SHARED_PROJECT_NAME,
            revision=SHARED_REVISION,
            wbs_by_activity={},
            demo=True,
            created_at=datetime.now(timezone.utc),
            description="Durable shared reference build staged for the read-only witness.",
            business_domain="Infrastructure",
        )
        # Membership would be the wrong explanation for a read-only refusal, so the
        # staged build is deliberately not attached to any member row.
        connection.execute(
            "DELETE FROM preview_project_member WHERE tenant_id=? AND project_id=?",
            (PREVIEW_TENANT_ID, project_id),
        )
        journal = SQLiteReferenceJournal(connection)
        journal.prepare()
        journal.register_reference(PREVIEW_TENANT_ID, project_id, SOURCE_SHA256, SHARED_REVISION)
        journal.commit()
        return f"{project_id} staged as shared (no membership rows)"
    finally:
        connection.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage the SC-05 shared reference project.")
    parser.add_argument("--database", required=True, help="preview SQLite database of a running runtime")
    parser.add_argument("--project-id", default=SHARED_PROJECT_ID)
    args = parser.parse_args(argv)
    if not Path(args.database).exists():
        parser.error(f"database not found: {args.database}")
    print(f"shared-reference: {stage(args.database, args.project_id)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
