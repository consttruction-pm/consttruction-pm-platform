"""PRO-002 Apply Actuals: live witness against the composed application.

Run from the repository root:

    PYTHONPATH=src py -3 docs/workspace/evidence/line3-audit-followup-2026-12-07/apply-actuals-live-witness.py

    # and, to hand the real bodies to the web client witness:
    set AA_BODIES_OUT=<path>  (the script writes them; see apply-actuals-web-parse.mts)

Nothing here is a mock and nothing here is a unit test. The HTTP target is the application
:func:`construction_pm.http.production_composition.build_project_lifecycle_wsgi_app` returns,
mounted the way the deployment mounts it, over the real SQLite repositories the family reads and
writes; the harness helpers are imported from
``tests/test_apply_actuals_production_composition.py`` so this file cannot drift from the suite
that guards the same behaviour. Every block below is a real WSGI round trip whose request body is
shaped the way ``apps/web/src/apply-actuals-api.ts`` shapes it, and the numbers printed after each
write are read back out of the stores, not out of the response.

Help basis (G57535-02 Ch.6, committed v26 text): the dialog updates "all activities and resource
assignments for the periods between the current data date and the new data date" (printed "Page 16
of 61"); one switch decides whether remaining duration is recomputed for Fixed Units / Fixed
Units/Time only or for every activity (printed "Page 17 of 61"); each project keeps its own data
date (printed "Page 7 of 18"); the dialog fields are Ch.14's "Apply Actuals" (printed "Page 12 of
187"); the option that authorizes the write is Admin > Project "Apply Actuals" (G57530-01, chunk
489, footer "Page 35 of 49").

SCOPE: Engineering module only. This script writes no repository file.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))

HARNESS = REPO / "tests" / "test_apply_actuals_production_composition.py"
_spec = importlib.util.spec_from_file_location("apply_actuals_witness_harness", HARNESS)
assert _spec is not None and _spec.loader is not None
mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = mod
_spec.loader.exec_module(mod)

BLOCKS: dict[str, object] = {}
DUMP_PATH = Path(os.environ["AA_BODIES_OUT"]) if os.environ.get("AA_BODIES_OUT") else None


def show(title: str, payload: object) -> None:
    print(f"\n--- {title}")
    print(json.dumps(payload, indent=2, sort_keys=True, default=str) if not isinstance(payload, str) else payload)
    BLOCKS[title] = payload


def brief(status: str, body: object) -> dict:
    """The response the way the window sees it: status line plus the parsed JSON."""
    return {"status": status, "body": body}


def call(app, method: str, path: str, *, body: dict | None = None, query: str = ""):
    """A round trip that reports its own failure instead of ending the witness."""
    try:
        return mod._call(app, method, path, body=body, query=query)
    except Exception as exc:  # noqa: BLE001 - the witness records what the app raised, it does not hide it
        return "raised", {"error": type(exc).__name__, "detail": str(exc)}


def main() -> int:
    fixture = mod._fixture()
    app, audits = mod._app(fixture)
    AA, PROJECT = mod.AA, mod.PROJECT

    print("=" * 78)
    print("PRO-002 Apply Actuals - live witness over the composed application")
    print("generated: " + datetime.now().strftime("%Y-%m-%d %H:%M")
          + " by  PYTHONPATH=src AA_BODIES_OUT=$AA_BODIES_OUT py -3 "
            "docs/workspace/evidence/line3-audit-followup-2026-12-07/apply-actuals-live-witness.py")
    print(f"repo head: {os.popen('git -C ' + chr(34) + str(REPO) + chr(34) + ' rev-parse --short HEAD').read().strip()}")
    print(f"namespace: {AA}   project: {PROJECT}   tenant: {mod.TENANT}")
    print("=" * 78)

    # 1. the row the window opens on
    status, row = call(app, "GET", AA, query="project_name=RPS%20Plant")
    show("1. GET /p6/apply-actuals (the row)", brief(status, row))
    print(f"   current data date: {row['current_data_date']}   settings revision: {row['settings_revision']}")
    print(f"   period ends the arrows offer: {row['period_candidates']}")

    # 2. the catalogue, which is the dialog's two switches
    status, catalogue = call(app, "GET", f"{AA}/catalogue")
    show("2. GET /p6/apply-actuals/catalogue", brief(status, catalogue))

    # 3. a plan: the same arithmetic, no write
    new_date = row["period_candidates"][0]
    plan_body = mod.applyActualsRequestBody(row) if hasattr(mod, "applyActualsRequestBody") else {
        "new_data_date": new_date,
        "recalculate_mode": "by_duration_type",
        "data_date_mode": "per_project",
        "expected_settings_revision": row["settings_revision"],
    }
    revisions_before = mod._revisions(fixture)
    date_before = str(mod._data_date(fixture))
    runs_before = len(mod._run_rows(fixture))
    status, plan = call(app, "POST", f"{AA}/plan", body=plan_body)
    show("3. POST /p6/apply-actuals/plan", brief(status, {"request": plan_body, "response": plan}))
    print(f"   writes: {plan.get('writes')}")
    print(f"   data date before/after the plan: {date_before} / {mod._data_date(fixture)}")
    print(f"   activity revisions before/after the plan: {revisions_before} / {mod._revisions(fixture)}")
    print(f"   register rows before/after the plan: {runs_before} / {len(mod._run_rows(fixture))}")
    assert str(mod._data_date(fixture)) == date_before, "a plan must not move the data date"
    assert mod._revisions(fixture) == revisions_before, "a plan must not rewrite an activity row"
    assert len(mod._run_rows(fixture)) == runs_before, "a plan must not bank a receipt"

    # 4. the apply: the identical body, and the stores prove the write
    status, receipt = call(app, "POST", f"{AA}/run", body=plan_body)
    show("4. POST /p6/apply-actuals/run", brief(status, receipt))
    print(f"   data date after the run: {mod._data_date(fixture)} (asked for {new_date})")
    print(f"   activity revisions after the run: {mod._revisions(fixture)}")
    print(f"   applied periods: {mod._applied(fixture)}")
    rows = mod._run_rows(fixture)
    print(f"   register rows after the run: {len(rows)}")
    stored_run_id, stored_sha, _digest = rows[0]
    # The plan promises a value per activity and the run must land exactly that value in the
    # repository: comparing the two is what shows the preview is not theatre. The plan answers under
    # "activities", so a loop over "rows" would silently print nothing.
    promised_rows = plan.get("activities") or plan.get("rows") or []
    assert promised_rows, "the plan must promise per-activity values for the run to be checked against"
    for promised in promised_rows:
        after = promised.get("after") or {}
        stored = mod._stored(fixture, promised["activity_id"])
        stored_status = getattr(getattr(stored, "status", None), "value", stored.status)
        stored_code = getattr(getattr(stored, "status_code", None), "value", stored.status_code)
        checks = {
            "status": (after.get("status"), stored_status),
            "status_code": (after.get("status_code"), stored_code),
            "remaining_duration": (after.get("remaining_duration"), stored.remaining_duration),
            "remaining_start": (after.get("remaining_start"), stored.remaining_start),
            "actual_start": (after.get("actual_start"), stored.actual_start),
            "actual_finish": (after.get("actual_finish"), stored.actual_finish),
        }
        # JSON says null where the row says None, so both sides normalise before they are compared;
        # a real difference in the value still shows up, an absent date does not.
        def norm(value) -> str:
            return "" if value is None else str(value)

        disagreeing = [f"{k}: planned {norm(a)!r} stored {norm(b)!r}"
                       for k, (a, b) in checks.items() if norm(a) != norm(b)]
        print(
            f"   {promised['activity_id']} ({promised.get('duration_type')}, changed={promised.get('changed')}, "
            f"formula={promised.get('formula')}): planned "
            f"status={after.get('status')}/{after.get('status_code')} "
            f"remaining={after.get('remaining_duration')}@{after.get('remaining_start')} "
            f"actuals={after.get('actual_start')}..{after.get('actual_finish')}"
        )
        print(
            f"                stored  status={stored_status}/{stored_code} "
            f"remaining={stored.remaining_duration}@{stored.remaining_start} "
            f"actuals={stored.actual_start}..{stored.actual_finish}"
        )
        print(f"                plan equals the stored row: {not disagreeing}"
              + (f"  drift: {'; '.join(disagreeing)}" if disagreeing else ""))

    # 5. the register reads back what was banked, verified against its own hash
    status, runs = call(app, "GET", f"{AA}/runs", query="limit=50")
    show("5. GET /p6/apply-actuals/runs?limit=50", brief(status, runs))
    status, one = call(app, "GET", f"{AA}/runs/{stored_run_id}")
    print(f"\n   GET /p6/apply-actuals/runs/{stored_run_id}: {status}")
    recomputed = mod.content_sha256(json.loads(_digest))
    print(f"   stored content_sha256: {stored_sha}")
    print(f"   recomputed over the digest input the register keeps: {recomputed}")
    print(f"   verified against the receipt the endpoint answered: "
          f"{recomputed == stored_sha == (one.get('content_sha256') if isinstance(one, dict) else None)}")

    # 6. the same period never applies twice
    status, second = call(app, "POST", f"{AA}/run", body=plan_body)
    show("6. POST /p6/apply-actuals/run (same period again)", brief(status, second))
    print(f"   data date is still: {mod._data_date(fixture)}")
    print(f"   register rows are still: {len(mod._run_rows(fixture))}")

    # 7. a window built on the revision it already spent
    stale = dict(plan_body, new_data_date=row["period_candidates"][-1])
    status, refused = call(app, "POST", f"{AA}/run", body=stale)
    show("7. POST /p6/apply-actuals/run (spent revision)", brief(status, refused))

    # 8. the row re-read: the window's own refresh after a run
    status, reread = call(app, "GET", AA)
    show("8. GET /p6/apply-actuals (re-read after the run)", brief(status, reread))
    print(f"   settings revision: {row['settings_revision']} -> {reread['settings_revision']}")
    print(f"   period candidates: {row['period_candidates']} -> {reread['period_candidates']}")
    print(f"   last run on the row: {(reread.get('last_run') or {}).get('run_id')}")

    # 9. the roles and the Admin box, measured rather than assumed
    reader_app, reader_audits = mod._app(fixture, roles=frozenset({"viewer"}))
    status, read_as_viewer = call(reader_app, "GET", AA)
    show("9. GET /p6/apply-actuals as a viewer", brief(status, read_as_viewer))
    status, plan_as_viewer = call(reader_app, "POST", f"{AA}/plan", body=plan_body)
    show("10. POST /p6/apply-actuals/plan as a viewer", brief(status, plan_as_viewer))
    status, denied = call(reader_app, "POST", f"{AA}/run", body=plan_body)
    show("11. POST /p6/apply-actuals/run as a viewer", brief(status, denied))
    print(f"   viewer audit actions: {[event['action'] for event in reader_audits]}")
    unboxed_app, unboxed_audits = mod._app(fixture, administration_api=mod._DenyingAdministration())
    status, unboxed_run = call(unboxed_app, "POST", f"{AA}/run", body=plan_body)
    show("12. POST /p6/apply-actuals/run with the Admin box off", brief(status, unboxed_run))
    status, unboxed_plan = call(unboxed_app, "POST", f"{AA}/plan", body=plan_body)
    show("13. POST /p6/apply-actuals/plan with the Admin box off", brief(status, unboxed_plan))
    print(f"   box-off audit actions: {[event['action'] for event in unboxed_audits]}")

    print("\n" + "=" * 78)
    print(f"audit records written by the family: {len(audits)}")
    print("=" * 78)
    if DUMP_PATH is not None:
        DUMP_PATH.write_text(json.dumps(BLOCKS, indent=2, sort_keys=True, default=str), encoding="utf-8")
        print("bodies dumped for the web client witness: $AA_BODIES_OUT "
              f"({DUMP_PATH.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
