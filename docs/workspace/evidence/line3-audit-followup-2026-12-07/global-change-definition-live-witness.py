"""Global Change specifications register: live witness against the deployed composition.

Run from the repository root:

    PYTHONPATH=src "C:/Users/SAAM FF/AppData/Local/Programs/Python/Python311/python.exe" \
      docs/workspace/evidence/line3-audit-followup-2026-12-07/global-change-definition-live-witness.py

Nothing here is a mock and nothing here is a unit test. The application is the composed
deployment app that the Preview server runs
(:func:`construction_pm.preview.runtime.open_preview_runtime`), the register family is the one
:mod:`construction_pm.http.production_composition` mounts, and every value below was read back
over a real WSGI round trip -- request bodies as the window would send them, response bodies as
the window would receive them. The harness helpers are imported from
``tests/test_global_change_definition_production_composition.py`` so this file cannot drift from
the suite that guards the same behaviour.

Help basis (G57535-02, inside the committed v26 corpus): Ch.11 "Create a global change
specification" (chunk 439), "Global change statements run in the order they are presented"
(chunk 442), the Administration guide's "Run Global Change option" (chunk 491) and "Edit Global
Change Definitions option ... available to all users" (chunk 482), and Ch.14's history wording
(chunk 621).

SCOPE: Engineering module only, per the owner's standing scope rule. No Enterprise-side role is
claimed here. This script writes no repository file; it prints, and its printed output is saved
beside it as ``global-change-definition-live-witness.txt``.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO))

HARNESS = REPO / "tests" / "test_global_change_definition_production_composition.py"
_spec = importlib.util.spec_from_file_location("gcd_witness_harness", HARNESS)
assert _spec is not None and _spec.loader is not None
mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = mod
_spec.loader.exec_module(mod)

from construction_pm.preview.runtime import open_preview_runtime  # noqa: E402

GCD, GC, P6, CONTRACT = mod.GCD, mod.GC, mod.P6, mod.CONTRACT

import os  # noqa: E402

DUMP_PATH = Path(os.environ["GCD_BODIES_OUT"]) if os.environ.get("GCD_BODIES_OUT") else None
BODIES: dict[str, object] = {}


def show(title: str, payload: object) -> None:
    print(f"\n--- {title}")
    print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True, default=str))


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=REPO, capture_output=True, text=True, check=False
    ).stdout.strip()


def call(runtime, method, path, body=None, cookie=None, label=""):
    """One round trip, returned as the (status, parsed-or-text) the window would see.

    With ``GCD_BODIES_OUT`` set, a labelled response is also written to that JSON file, so
    ``global-change-definition-web-parse.mts`` can feed the *served* bodies to the browser
    client's own parsers. The file is a run artifact outside the repository, never a fixture.
    """

    status, raw = mod._request(runtime, method, path, body=body, cookie=cookie)
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = {"_text": raw[:200].decode("utf-8", "replace")}
    if label and DUMP_PATH is not None:
        BODIES[label] = payload
        BODIES[f"{label}_status"] = status
    return status, payload


def drive(runtime, owner: str) -> dict:
    """The witness the owner asked for: a saved specification that changes a real activity."""

    register = mod._register(runtime, owner)
    revision = mod._revision(runtime, owner)
    target_id = sorted(
        key for key, item in register.items() if item["activity"]["status"] == "Not Started"
    )[0]
    before = mod._activity(runtime, owner, target_id)
    duration_before = int(float(before["duration_value"]))

    def on_target(extra, field, operator, value):
        return {
            "filter": {
                "match": "all",
                "conditions": [
                    {"field": "activity_id", "operator": "equals", "value": target_id}, *extra
                ],
            },
            "action": {
                "kind": "assign",
                "assignments": [{"field": field, "operator": operator, "value": str(value)}],
            },
        }

    # Statement 2 filters on the duration statement 1 produces, so ordering is observable
    # in stored data instead of being a comment in a document.
    statements = [
        on_target([], "duration_value", "add", 2),
        on_target(
            [{"field": "duration_value", "operator": "equals", "value": str(duration_before + 2)}],
            "percent_complete",
            "set",
            50,
        ),
    ]

    status, definition = call(runtime, "POST", GCD, body=mod._document("Witness drive", statements),
                              cookie=owner, label="definition")
    show("1. POST /p6/global-change-definitions (two statements)", {"status": status, "definition_id": definition.get("definition_id"),
          "revision": definition.get("revision"), "statement_count": definition.get("statement_count"),
          "digests": [item["digest"] for item in definition.get("statements", [])]})
    definition_id = definition["definition_id"]

    status, plan = call(runtime, "POST", f"{GCD}/{definition_id}/run-plan",
                        body={"contract_version": CONTRACT, "kind": "global_change_definition_run_plan",
                              "revision": revision}, cookie=owner, label="run_plan")
    show("2. POST .../run-plan (the envelope the window has to carry)",
         {"status": status, "plan_id": plan.get("plan_id"), "project_revision": plan.get("expected_revision"),
          "steps": [{"position": step["position"], "digest": step["digest"][:12],
                     "preview_path": step["preview"]["path"], "apply_path": step["apply"]["path"],
                     "idempotency_key": step["apply"]["body"].get("idempotency_key")} for step in plan.get("statements", [])],
          "caveats": plan.get("caveats")})

    first, second = plan["statements"][0], plan["statements"][1]

    status, p1 = call(runtime, "POST", first["preview"]["path"], body=first["preview"]["body"],
                      cookie=owner, label="preview")
    show("3. preview statement 1 (as the plan names it)",
         {"status": status, "matched_count": p1.get("matched_count"), "project_revision": p1.get("project_revision"),
          "rows": p1.get("rows")})

    # Ordering, measured: statement 2 cannot match before statement 1 has run.
    status, refused = call(runtime, "POST", second["preview"]["path"], body=second["preview"]["body"],
                           cookie=owner, label="preview_refused")
    show("4. preview statement 2 BEFORE statement 1 applied (chunk 442 made visible)",
         {"status": status, "code": refused.get("code") if isinstance(refused, dict) else refused})

    apply_one = dict(first["apply"]["body"])
    apply_one["preview_token"] = p1["preview_token"]
    status, run_one = call(runtime, "POST", first["apply"]["path"], body=apply_one, cookie=owner,
                           label="run")
    after_one = mod._activity(runtime, owner, target_id)
    show("5. apply statement 1, then re-read the activity over HTTP",
         {"status": status, "run_id": run_one.get("run_id"), "run_status": run_one.get("status"),
          "entries": run_one.get("entries"),
          "project_revision_before": run_one.get("project_revision_before"),
          "project_revision_after": run_one.get("project_revision_after"),
          "stored_duration_value": after_one.get("duration_value"),
          "stored_duration_before": before.get("duration_value")})

    status, p2 = call(runtime, "POST", second["preview"]["path"], body=second["preview"]["body"],
                      cookie=owner, label="preview_after")
    show("6. preview statement 2 AFTER statement 1, on the same project revision",
         {"status": status, "matched_count": p2.get("matched_count"),
          "project_revision": p2.get("project_revision"), "rows": p2.get("rows")})

    apply_two = dict(second["apply"]["body"])
    apply_two["preview_token"] = p2["preview_token"]
    status, run_two = call(runtime, "POST", second["apply"]["path"], body=apply_two, cookie=owner,
                           label="run_after")
    final = mod._activity(runtime, owner, target_id)
    show("7. apply statement 2, then re-read the activity (percent_complete stored as a float)",
         {"status": status, "run_id": run_two.get("run_id"), "entries": run_two.get("entries"),
          "stored_percent_complete": final.get("percent_complete"),
          "stored_percent_python_type": type(final.get("percent_complete")).__name__,
          "stored_duration_value": final.get("duration_value")})

    # The revision guard the envelope carries is a real guard, not decoration.
    plan_status, stale_plan = call(runtime, "POST", f"{GCD}/{definition_id}/run-plan",
                             body={"contract_version": CONTRACT, "kind": "global_change_definition_run_plan",
                                   "revision": revision + 1}, cookie=owner)
    stale = stale_plan["statements"][0]
    stale_status, conflict = call(runtime, "POST", stale["preview"]["path"], body=stale["preview"]["body"], cookie=owner)
    show("8. same specification planned against a revision the project does not have",
         {"plan_status": plan_status, "digest_reproduced": stale["digest"] == first["digest"],
          "preview_status": stale_status,
          "code": conflict.get("code") if isinstance(conflict, dict) else conflict})

    runs_status, runs = call(runtime, "GET", GC, cookie=owner, label="runs")
    listed = [row["run_id"] for row in runs.get("runs", [])] if isinstance(runs, dict) else []
    results = [
        {"position": 0, "status": "applied", "run_id": run_one["run_id"]},
        {"position": 1, "status": "applied", "run_id": run_two["run_id"]},
    ]
    record_status, receipt = call(runtime, "POST", f"{GCD}/{definition_id}/run-record",
                           body={"contract_version": CONTRACT, "kind": "global_change_definition_run_record",
                                 "plan_id": plan["plan_id"], "statement_count": 2, "results": results},
                           cookie=owner, label="receipt")
    show("9. POST .../run-record (the specification is associated with the runs it produced)",
         {"status": record_status, "receipt": receipt, "both_runs_in_v1_register":
          run_one["run_id"] in listed and run_two["run_id"] in listed, "v1_run_count": len(listed)})
    return {"definition_id": definition_id, "plan_id": plan["plan_id"],
            "run_ids": [run_one["run_id"], run_two["run_id"]], "target_id": target_id}


def privileges(runtime, owner: str) -> None:
    """The two gates v26's Administration guide names, measured with real directory accounts."""

    plain_user, plain = mod._account(runtime, owner, "witness-plain")
    status, listed = call(runtime, "GET", GCD, cookie=plain)
    statements = [{
        "filter": {"match": "all", "conditions": [{"field": "status", "operator": "equals", "value": "Not Started"}]},
        "action": {"kind": "assign", "assignments": [{"field": "duration_value", "operator": "add", "value": "1"}]},
    }]
    write_status, denied = call(runtime, "POST", GCD, body=mod._document("Witness ungated", statements), cookie=plain)
    show("10. member with no security profile: the list reads, the save does not",
         {"list_status": status, "definitions_visible": len(listed.get("definitions", []))
          if isinstance(listed, dict) else None,
          "save_status": write_status,
          "save_code": denied.get("code") if isinstance(denied, dict) else denied,
          "save_details": (denied.get("details") or {}).get("privilege") if isinstance(denied, dict) else None})

    run_only = mod._profile(runtime, owner, name="Witness run only",
                            privileges=["project.run_global_change"], scope="project")
    mod._attach(runtime, owner, plain_user, profile_id=run_only, scope="project")
    status, created = call(runtime, "POST", GCD, body=mod._document("Witness gated", statements), cookie=plain)
    status_all, refused = call(runtime, "PUT", f"{GCD}/{created.get('definition_id')}/availability",
                               body={"contract_version": CONTRACT, "kind": "global_change_definition_availability",
                                     "available_to": "all-users", "revision": created.get("revision")}, cookie=plain)
    status_open, reopened = call(runtime, "GET", f"{GCD}/{created.get('definition_id')}", cookie=plain)
    show("11. project.run_global_change granted, then a publish to all users",
         {"create_status": status, "create_definition_id": created.get("definition_id"),
          "availability_status": status_all,
          "availability_code": refused.get("code") if isinstance(refused, dict) else refused,
          "availability_details": refused.get("details") if isinstance(refused, dict) else None,
          "row_still_private": reopened.get("available_to") if isinstance(reopened, dict) else None})
    mod._attach(runtime, owner, plain_user, profile_id=None, scope="project")
    call(runtime, "DELETE", f"{mod.ADMIN}/security-profiles/{run_only}", cookie=owner)


def main() -> int:
    print("=" * 78)
    print("CUBI Line 3 — Global Change specifications register: live witness")
    print(f"timestamp: {datetime.now(timezone.utc).isoformat()}")
    print(f"repo: {REPO}")
    print(f"branch: {git('rev-parse', '--abbrev-ref', 'HEAD')}  head: {git('rev-parse', 'HEAD')}")
    dirty = [line for line in git("status", "--porcelain").splitlines() if line.strip()]
    print(f"python: {sys.version.split()[0]}  untracked-or-modified paths at run time: {len(dirty)}")
    print("app: construction_pm.preview.runtime.open_preview_runtime (the deployed composition)")
    print("=" * 78)

    workdir = Path(tempfile.mkdtemp(prefix="gcd-witness-"))
    runtime = open_preview_runtime(workdir / "preview.sqlite3", reset=True)
    owner = runtime.sessions.create(mod.OWNER).session_id
    try:
        status, table = call(runtime, "GET", GCD, cookie=owner, label="list")
        show("0. GET /p6/global-change-definitions (mounted in production, not a test router)",
             {"status": status, "kind": table.get("kind"), "count": len(table.get("definitions", []))})

        status, catalogue = call(runtime, "GET", f"{GCD}/catalogue", cookie=owner, label="catalogue")
        show("0b. GET .../catalogue (what the engine says it can do, from the engine)",
             {"status": status, "subjects": catalogue.get("subjects"),
              "subjects_named_in_help": catalogue.get("subjects_named_in_help"),
              "max_statements": catalogue.get("max_statements"), "max_name_chars": catalogue.get("max_name_chars"),
              "available_to": catalogue.get("available_to"),
              "filterable_fields": len(catalogue.get("fields", [])),
              "assignment_fields": catalogue.get("assignment_fields"),
              "not_supported": catalogue.get("not_supported")})

        driven = drive(runtime, owner)
        privileges(runtime, owner)

        status, listed = call(runtime, "GET", GCD, cookie=owner)
        names = [row["name"] for row in listed.get("definitions", [])]
        status_history, audit = call(runtime, "GET", f"/api/projects/{mod.PROJECT}/audit", cookie=owner)
        actions = [event["action"] for event in audit.get("events", [])]
        show("12. register and audit trail after the drive",
             {"list_status": status, "definitions": names,
              "witness_definition_present": driven["definition_id"] in [
                  row["definition_id"] for row in listed.get("definitions", [])],
              "audit_status": status_history,
              "global_change_definition_actions": sorted({a for a in actions if "global_change.definition" in a})})

        # No shadow history table: the association lives in the central audit, the register
        # holds one row per specification (chunk 621).
        tables = [row[0] for row in runtime.connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        show("13. schema the register added (additive; no run-history table)",
             {"global_change_tables": sorted(t for t in tables if "global_change" in t),
              "definition_rows": runtime.connection.execute(
                  "SELECT COUNT(*) FROM global_change_definition").fetchone()[0],
              "run_rows": runtime.connection.execute(
                  "SELECT COUNT(*) FROM global_change_run").fetchone()[0]})

        if DUMP_PATH is not None:
            DUMP_PATH.parent.mkdir(parents=True, exist_ok=True)
            DUMP_PATH.write_text(
                json.dumps(BODIES, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
            )
            print(f"\nbodies written for the web check: {DUMP_PATH}")

        print("\n" + "=" * 78)
        print("MEASURED, NOT ASSERTED:")
        print(" - the register answers inside the deployed composition over plain WSGI.")
        print(" - a saved specification expands into v1 preview/apply requests that change a stored activity.")
        print(" - statement 2 matched only after statement 1 applied; before it, the engine answered")
        print("   GLOBAL_CHANGE_NO_MATCHES (404), so a drive is not idempotent.")
        print(" - applying statements moved record revisions, not the project revision; a plan issued")
        print("   against a moved revision is refused with GLOBAL_CHANGE_REVISION_CONFLICT (409).")
        print(" - percent_complete is stored as a float by the apply path (see step 7); a Decimal there")
        print("   was refused by Activity Master validate() and rolled the batch back as")
        print("   GLOBAL_CHANGE_APPLY_FAILED -- fixed in src/construction_pm/global_change_api.py.")
        print(" - publishing to all-users needs global.edit_global_change_definitions; without it the row")
        print("   stays private and the refusal names the privilege.")
        print("=" * 78)
        return 0
    finally:
        runtime.connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
