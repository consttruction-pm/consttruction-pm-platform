"""PRO-004 served-side witness.

Drives the real preview runtime over loopback HTTP -- the same routes the Web client
calls -- and records the served bytes for every half of the matrix clause
("Suspending stores the status and suspend date, resuming restores it, and the schedule
answer reflects both"):

  Help Ch. 6 *Suspend or resume an activity's progress*, printed page 16 of 61
  (PDF page 278) -- "In the Status tab, enter a Suspend date. When the activity
  resumes, enter a Resume date."          -> the activity PATCH writes the pair,
  the same page's Note (actual start first; Task Dependent and Resource Dependent only)
                                           -> two refusals on two other activities,
  the same page's nonworktime sentence     -> POST /p6/apply-actuals/plan answers the
                                             suspended interval as fewer actual days,
                                             and the baseline back after a clear,
  the same page's Tip ("show suspend and resume dates as columns")
                                           -> the field registry offers both ids and the
                                             workspace read model emits both cells,
  the row's "resuming restores it"         -> an omitted key preserves, null clears, and
                                             the cleared cells stop being served.

Usage:
    py -3 pro004-served-witness.py <port> <out.json>

Only ever talks to 127.0.0.1 and signs in through the preview's own demo role picker, so
no owner credential is involved. The plan endpoint writes nothing; the only mutations are
three activities this witness creates in its own database copy.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from pathlib import Path

BASE = "http://127.0.0.1"
PROJECT_ID = "preview-rps-01"
CONTRACT = "p6-activity-master-api.v1"
JAR: dict[str, str] = {}


class _StopRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, newurl=None, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None


OPENER = urllib.request.build_opener(_StopRedirects())


def call(port: int, method: str, path: str, *, body=None, form=None, headers_extra=None):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if headers_extra:
        headers.update(headers_extra)
    if JAR:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in JAR.items())
    request = urllib.request.Request(f"{BASE}:{port}{path}", data=data, headers=headers, method=method)
    try:
        with OPENER.open(request) as response:
            raw, status, out_headers = response.read(), response.status, response.headers
    except urllib.error.HTTPError as exc:
        raw, status, out_headers = exc.read(), exc.code, exc.headers
    set_cookie = out_headers.get("Set-Cookie")
    if set_cookie:
        for key, morsel in SimpleCookie(set_cookie).items():
            if morsel.value:
                JAR[key] = morsel.value
            else:
                JAR.pop(key, None)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = None
    return status, parsed, raw


def _tested_code_sha() -> str | None:
    """Name the checkout the served witness exercised, so the JSON cannot be re-used."""

    # <clone>/docs/workspace/evidence/<bundle>/this-file.py
    root = Path(__file__).resolve().parents[4]
    try:
        return (
            subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=str(root),
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
    except Exception:
        return os.environ.get("CUBI_TESTED_CODE_SHA")


def _module_origin() -> str | None:
    try:
        import importlib.util

        spec = importlib.util.find_spec("construction_pm.preview.server")
        return None if spec is None else spec.origin
    except Exception:
        return None


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4191
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("pro004-served.json")
    steps: list[dict[str, object]] = []
    failures: list[str] = []

    def step(name: str, expect, detail: dict[str, object]) -> bool:
        ok = bool(expect)
        steps.append({"step": name, "pass": ok, **detail})
        print(("PASS " if ok else "FAIL ") + name + " :: " + json.dumps(detail, ensure_ascii=False)[:400])
        if not ok:
            failures.append(name)
        return ok

    status, _body, _ = call(port, "POST", "/login", form={"role": "admin"})
    if not step("login-as-admin", status == 303 and "cp_session" in JAR, {"status": status}):
        return 1
    status, listing, _ = call(port, "GET", "/api/projects")
    projects = [p.get("project_id") for p in ((listing or {}).get("projects") or [])]
    if not step("project-listed", PROJECT_ID in projects, {"project_id": PROJECT_ID, "count": len(projects)}):
        return 1

    quote = urllib.parse.quote
    activities_path = f"/api/projects/{quote(PROJECT_ID)}/p6/activities"

    def create_activity(activity_id: str, **over):
        payload = {
            "contract_version": CONTRACT,
            "activity_id": activity_id,
            "name": f"PRO-004 {activity_id}",
            "activity_type": "Task Dependent",
            "status": "In Progress",
            "status_code": "Active",
            "duration_value": "10",
            "duration_unit": "working-day",
            "duration_type": "Fixed Duration & Units",
        }
        payload.update(over)
        return call(port, "POST", activities_path, body=payload)

    status, wbs_list, _ = call(port, "GET", f"/api/projects/{quote(PROJECT_ID)}/p6/wbs")
    wbs_rows = (wbs_list or {}).get("wbs_nodes") or []
    wbs_id = None
    for node in wbs_rows:
        record = node.get("wbs") or node
        wbs_id = record.get("wbs_id") or record.get("id")
        if wbs_id:
            break
    if not step("wbs-anchor-available", wbs_id is not None, {"wbs_id": wbs_id, "count": len(wbs_rows)}):
        return 1

    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    main_id = f"PRO004M{stamp}"
    fresh_id = f"PRO004N{stamp}"
    loe_id = f"PRO004L{stamp}"

    status, created, raw = create_activity(
        main_id, wbs_id=wbs_id, actual_start="2026-11-01"
    )
    if not step(
        "create-activity-with-actual-start",
        status in (200, 201) and ((created or {}).get("activity") or {}).get("activity_id") == main_id,
        {"status": status, "activity_id": main_id, "error": (created or {}).get("code")},
    ):
        print(raw[:400].decode("utf-8", "replace"))
        return 1
    status, created_fresh, _ = create_activity(fresh_id, wbs_id=wbs_id)
    step("create-activity-without-actual-start", status in (200, 201), {"status": status, "activity_id": fresh_id})
    status, created_loe, _ = create_activity(
        loe_id, wbs_id=wbs_id, activity_type="Level of Effort", actual_start="2026-11-01"
    )
    step("create-level-of-effort-activity", status in (200, 201), {"status": status, "activity_id": loe_id})

    def path_of(activity_id: str) -> str:
        return f"{activities_path}/{quote(activity_id)}"

    def patch(activity_id: str, **over):
        return call(port, "PATCH", path_of(activity_id), body={"contract_version": CONTRACT, **over})

    def read(activity_id: str):
        return call(port, "GET", path_of(activity_id))

    status, before, _ = read(main_id)
    row = (before or {}).get("activity") or {}
    base_revision = row.get("record_revision")
    step(
        "dto-carries-the-pair-when-nothing-is-set",
        status == 200 and "suspend_date" in row and "resume_date" in row and row["suspend_date"] is None,
        {"status": status, "suspend_date": row.get("suspend_date"), "resume_date": row.get("resume_date")},
    )

    # --- the scheduling answer, before anything is suspended -----------------------
    def plan():
        return call(
            port,
            "POST",
            f"/api/projects/{quote(PROJECT_ID)}/p6/apply-actuals/plan",
            body={
                "contract_version": "p6-apply-actuals.v1",
                "recalculate_mode": "by_duration_type",
                "data_date_mode": "per_project",
                "new_data_date": "2026-12-31",
            },
        )

    def planned_days(answer, activity_id):
        for item in ((answer or {}).get("activities") or []):
            if item.get("activity_id") == activity_id:
                return item
        return None

    status, plan_before, _ = plan()
    target_before = planned_days(plan_before, main_id)
    baseline_days = (target_before or {}).get("actual_duration_days")
    step(
        "plan-serves-a-baseline-actual-duration",
        status == 200 and (plan_before or {}).get("writes") is False and isinstance(baseline_days, int),
        {"status": status, "writes": (plan_before or {}).get("writes"), "actual_duration_days": baseline_days},
    )

    # --- Help's two refusals -------------------------------------------------------
    status, fresh, _ = read(fresh_id)
    fresh_revision = ((fresh or {}).get("activity") or {}).get("record_revision")
    status, answer, _ = patch(fresh_id, expected_revision=fresh_revision, suspend_date="2026-11-10")
    step(
        "suspend-before-actual-start-refused",
        status == 400 and (answer or {}).get("code") == "SUSPEND_DATE_REQUIRES_ACTUAL_START",
        {"status": status, "code": (answer or {}).get("code")},
    )
    status, loe, _ = read(loe_id)
    loe_revision = ((loe or {}).get("activity") or {}).get("record_revision")
    status, answer, _ = patch(loe_id, expected_revision=loe_revision, suspend_date="2026-11-10")
    step(
        "suspend-on-level-of-effort-refused",
        status == 400
        and (answer or {}).get("code")
        in {"SUSPEND_RESUME_REQUIRES_TASK_OR_RESOURCE_DEPENDENT", "INVALID_SUSPEND_DATE"},
        {"status": status, "code": (answer or {}).get("code")},
    )
    status, reread, _ = read(fresh_id)
    step(
        "refusal-stored-nothing",
        ((reread or {}).get("activity") or {}).get("suspend_date") is None,
        {"suspend_date": ((reread or {}).get("activity") or {}).get("suspend_date")},
    )

    # --- the ordering rules on the main activity -----------------------------------
    status, answer, _ = patch(main_id, expected_revision=base_revision, resume_date="2026-11-12")
    step(
        "resume-without-suspend-refused",
        status == 400 and (answer or {}).get("code") == "RESUME_DATE_WITHOUT_SUSPEND_DATE",
        {"status": status, "code": (answer or {}).get("code")},
    )
    status, answer, _ = patch(main_id, expected_revision=base_revision, suspend_date="2026-11-01")
    step(
        "suspend_on_the_actual_start_day_refused",
        status == 400 and (answer or {}).get("code") == "SUSPEND_DATE_NOT_AFTER_ACTUAL_START",
        {"status": status, "code": (answer or {}).get("code")},
    )
    status, answer, _ = patch(main_id, expected_revision=base_revision, suspend_date="not-a-date")
    step(
        "malformed-suspend-date-refused",
        status == 400 and (answer or {}).get("code") == "INVALID_SUSPEND_DATE",
        {"status": status, "code": (answer or {}).get("code")},
    )

    # --- suspending, then resuming --------------------------------------------------
    status, answer, _ = patch(main_id, expected_revision=base_revision, suspend_date="2026-11-10")
    suspended = (answer or {}).get("activity") or {}
    step(
        "suspend-date-persists-under-revision-control",
        status == 200
        and suspended.get("suspend_date") == "2026-11-10"
        and suspended.get("resume_date") is None
        and suspended.get("record_revision") == base_revision + 1,
        {
            "status": status,
            "suspend_date": suspended.get("suspend_date"),
            "revision": suspended.get("record_revision"),
            "error": (answer or {}).get("code"),
        },
    )
    status, answer, _ = patch(main_id, expected_revision=base_revision + 1, resume_date="2026-11-11")
    resumed = (answer or {}).get("activity") or {}
    resume_revision = resumed.get("record_revision")
    step(
        "resume-date-persists-beside-the-suspend-date",
        status == 200
        and (resumed.get("suspend_date"), resumed.get("resume_date")) == ("2026-11-10", "2026-11-11")
        and resume_revision == base_revision + 2,
        {
            "status": status,
            "suspend_date": resumed.get("suspend_date"),
            "resume_date": resumed.get("resume_date"),
            "revision": resume_revision,
            "error": (answer or {}).get("code"),
        },
    )
    status, answer, _ = patch(main_id, expected_revision=base_revision, suspend_date="2026-11-09")
    step(
        "stale-revision-refused",
        status == 409 and (answer or {}).get("code") in {"REVISION_CONFLICT", "ACTIVITY_REVISION_CONFLICT"},
        {"status": status, "code": (answer or {}).get("code")},
    )
    status, answer, _ = patch(main_id, expected_revision=resume_revision, resume_date="2026-11-10")
    step(
        "resume_on_the_suspend_day_refused",
        status == 400 and (answer or {}).get("code") == "RESUME_DATE_NOT_AFTER_SUSPEND_DATE",
        {"status": status, "code": (answer or {}).get("code")},
    )
    status, reread, _ = read(main_id)
    untouched = (reread or {}).get("activity") or {}
    step(
        "refusals-left-the-pair-and-revision-alone",
        (untouched.get("suspend_date"), untouched.get("resume_date"), untouched.get("record_revision"))
        == ("2026-11-10", "2026-11-11", resume_revision),
        {
            "suspend_date": untouched.get("suspend_date"),
            "resume_date": untouched.get("resume_date"),
            "revision": untouched.get("record_revision"),
        },
    )

    # --- the schedule answer reflects the suspension --------------------------------
    status, plan_after, _ = plan()
    target_after = planned_days(plan_after, main_id)
    after_days = (target_after or {}).get("actual_duration_days")
    step(
        "suspended-day-counts-as-nonworktime",
        status == 200
        and isinstance(baseline_days, int)
        and isinstance(after_days, int)
        and baseline_days - after_days == 1,
        {
            "status": status,
            "baseline": baseline_days,
            "suspended": after_days,
            "formula": (target_after or {}).get("formula"),
            "progress_basis": (target_after or {}).get("progress_basis"),
        },
    )

    # --- PATCH semantics: omitted preserves, null clears ----------------------------
    status, answer, _ = patch(main_id, expected_revision=resume_revision, name="PRO-004 renamed")
    renamed = (answer or {}).get("activity") or {}
    step(
        "absent-keys-preserve-the-pair",
        status == 200
        and renamed.get("name") == "PRO-004 renamed"
        and (renamed.get("suspend_date"), renamed.get("resume_date")) == ("2026-11-10", "2026-11-11"),
        {
            "status": status,
            "suspend_date": renamed.get("suspend_date"),
            "resume_date": renamed.get("resume_date"),
            "revision": renamed.get("record_revision"),
        },
    )
    name_revision = renamed.get("record_revision")

    # --- the read model and the catalogue carry the pair ----------------------------
    status, session, _ = call(port, "GET", "/api/session")
    tenant_id = (session or {}).get("tenant_id")
    status, project, _ = call(port, "GET", f"/api/projects/{quote(PROJECT_ID)}")
    revision = ((project or {}).get("project") or {}).get("revision")

    def workspace_cells():
        status, envelope, _ = call(
            port,
            "GET",
            "/api/v2/workspace/control-room/read",
            headers_extra={
                "X-Tenant-Id": str(tenant_id),
                "X-Project-Id": str(PROJECT_ID),
                "X-Project-Revision": str(revision),
            },
        )
        for row in (((envelope or {}).get("workspace") or {}).get("activities") or []):
            if row.get("id") == main_id or row.get("code") == main_id:
                return status, row.get("cells") or {}
        return status, {}

    status, cells = workspace_cells()
    step(
        "read-model-carries-both-date-cells",
        status == 200
        and cells.get("activity.suspend_date") == "2026-11-10"
        and cells.get("activity.resume_date") == "2026-11-11",
        {
            "status": status,
            "suspend": cells.get("activity.suspend_date"),
            "resume": cells.get("activity.resume_date"),
        },
    )
    status, registry, _ = call(port, "GET", f"/api/projects/{quote(PROJECT_ID)}/p6/fields/p6-field-registry.v1")
    registry_rows = (registry or {}).get("fields") or (registry or {}).get("p6_fields") or []
    offered = {
        (f.get("field_id") or (f.get("field") or {}).get("field_id"))
        for f in registry_rows
    }
    step(
        "curated-catalogue-offers-both-columns",
        status == 200
        and {"activity.suspend_date", "activity.resume_date"} <= offered,
        {"status": status, "offered": len(offered), "keys": sorted(registry_rows[0].keys())[:8] if registry_rows else []},
    )

    # --- clearing restores the schedule answer and empties the cells ----------------
    status, answer, _ = patch(
        main_id, expected_revision=name_revision, suspend_date=None, resume_date=None
    )
    cleared = (answer or {}).get("activity") or {}
    step(
        "clearing-by-null-removes-both-dates",
        status == 200
        and cleared.get("suspend_date") is None
        and cleared.get("resume_date") is None
        and cleared.get("record_revision") == name_revision + 1,
        {
            "status": status,
            "suspend_date": cleared.get("suspend_date"),
            "resume_date": cleared.get("resume_date"),
            "revision": cleared.get("record_revision"),
            "error": (answer or {}).get("code"),
        },
    )
    status, plan_cleared, _ = plan()
    cleared_days = (planned_days(plan_cleared, main_id) or {}).get("actual_duration_days")
    step(
        "schedule-answer-returns-to-baseline-after-clear",
        status == 200 and cleared_days == baseline_days,
        {"baseline": baseline_days, "after_clear": cleared_days},
    )
    status, cells_after = workspace_cells()
    step(
        "read-model-drops-cleared-cells",
        status == 200
        and "activity.suspend_date" not in cells_after
        and "activity.resume_date" not in cells_after,
        {
            "status": status,
            "suspend": cells_after.get("activity.suspend_date"),
            "resume": cells_after.get("activity.resume_date"),
        },
    )

    payload = {
        "witness": "pro-004-served",
        "port": port,
        "tested_code_sha": _tested_code_sha(),
        "module_origin": _module_origin(),
        "project_id": PROJECT_ID,
        "activity_id": main_id,
        "activity_without_actual_start": fresh_id,
        "level_of_effort_activity": loe_id,
        "wbs_id": wbs_id,
        "baseline_actual_duration_days": baseline_days,
        "suspended_actual_duration_days": after_days,
        "cleared_actual_duration_days": cleared_days,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "steps": steps,
        "failures": failures,
        "passed": len(steps) - len(failures),
        "total": len(steps),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{payload['passed']}/{payload['total']} steps passed; wrote {out}")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
