"""SCH-005 live witness: one real leveled calculation, read back from the register.

Run from the repository root:

    PYTHONPATH=src py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/sch-005-live-witness.py

Nothing here is a mock. The app is the composed deployment app
(:func:`construction_pm.http.production_composition.build_project_lifecycle_wsgi_app`),
the leveling input is the persisted resolver over SQLite, and every line below is a
response the app actually returned over the WSGI boundary. Output is saved next to this
file as ``sch-005-live-witness.txt`` and is the evidence for the SCH-005 matrix row.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))

import construction_pm  # noqa: E402
from construction_pm.http import leveling_log_routes  # noqa: E402  (the new HTTP family)
from construction_pm import schedule_evaluator  # noqa: E402

HARNESS = REPO / "tests" / "test_leveling_log_production_composition.py"
spec = importlib.util.spec_from_file_location("ll_witness_harness", HARNESS)
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


def show(title: str, payload: object) -> None:
    print(f"\n--- {title}")
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True, default=str))


def main() -> int:
    print(f"python: {sys.version.split()[0]}  cwd: {Path.cwd()}")
    print(f"package path: {list(construction_pm.__path__)}")
    for module in (schedule_evaluator, leveling_log_routes):
        print(f"import origin: {module.__name__} <- {module.__file__}")

    fixture = mod._fixture()
    app, audits = mod._app(fixture)
    try:
        status, schedule = mod._call(
            app, "POST", "/api/v1/schedule/query", body=mod._schedule_query(fixture, "EV-1")
        )
        print(f"\nPOST /api/v1/schedule/query -> {status}")
        show(
            "schedule answer (leveled dates the run produced)",
            {
                "calculation_run_identity": schedule["data"]["calculation_run_identity"],
                "project_finish": schedule["data"]["project_finish"],
                "activity_starts": {
                    key: value["start"] for key, value in schedule["data"]["activities"].items()
                },
            },
        )

        status, listing = mod._call(app, "GET", mod.LL)
        print(f"\nGET {mod.LL} -> {status}")
        show("leveling log list (index 301: one row per recorded run)", listing)

        log_id = listing["logs"][0]["log_id"]
        status, document = mod._call(app, "GET", f"{mod.LL}/{log_id}")
        print(f"\nGET {mod.LL}/<log_id> -> {status}")
        show("leveling log document", document)

        run_identity = schedule["data"]["calculation_run_identity"]
        status, by_run = mod._call(app, "GET", f"{mod.LL}/by-run/{run_identity}")
        print(f"\nGET {mod.LL}/by-run/<run identity> -> {status}")
        show("same document addressed by the calculation on screen", by_run["summary"])

        status, exported = mod._call(app, "GET", f"{mod.LL}/{log_id}/export")
        print(f"\nGET {mod.LL}/<log_id>/export -> {status}")
        show(
            "exported log file (no scope columns, plus its own content hash)",
            {
                "format": exported["format"],
                "content_sha256": exported["content_sha256"],
                "carries tenant_id": "tenant_id" in json.dumps(exported),
                "carries logged_by": "logged_by" in json.dumps(exported),
            },
        )

        status, catalogue = mod._call(app, "GET", f"{mod.LL}/catalogue")
        print(f"\nGET {mod.LL}/catalogue -> {status}")
        show("catalogue (vocabularies and the immutability statement)", catalogue)

        for method in ("POST", "PUT", "PATCH", "DELETE"):
            target = mod.LL if method == "POST" else f"{mod.LL}/{log_id}"
            status, refused = mod._call(app, method, target, body={})
            print(f"{method:6} {target} -> {status} {refused.get('code')}")

        status, after = mod._call(app, "GET", mod.LL)
        print(f"\nGET {mod.LL} after four write attempts -> {status}, rows: {len(after['logs'])}")
        show(
            "central audit trail (one recorded row, four refused writes)",
            [{"action": event["action"], "entity_kind": event["entity_kind"]} for event in audits],
        )
    finally:
        fixture["connection"].close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
