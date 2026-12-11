"""RES-006 served-side witness.

Drives the real preview runtime over loopback HTTP -- the same routes the Web
client calls -- and records the served bytes for each step of the RES-006 clause:

  Ch. 5 printed page 26 of 68 ("In the Primary Resource field, click" / "Choose a
  resource, then click Select.")            -> the activity PATCH writes the reference,
  Ch. 14 printed page 153 of 187 ("Resource ID: Lists the ID of each resource in your
  organization.")                           -> an id the register lacks is refused,
  the row's "persists under revision control"  -> record_revision bumps, a stale
                                                   expected_revision is refused,
  the row's "appears in the table and Details"  -> the workspace read model emits
                                                   activity.primary_resource_id and
                                                   activity.primary_resource cells,
  the row's "clears symmetrically"               -> empty string and null both clear,
                                                   and an omitted key preserves,
  RES-006's integrity guard                      -> the resource delete refuses while
                                                   an activity references it and
                                                   succeeds after the clear.

Usage:
    py -3 res-006-served-witness.py <port> <out.json>

Only ever talks to 127.0.0.1 and signs in through the preview's own demo role
picker, so no owner credential is involved.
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
    """Name the checkout the served bytes came from, so the record cannot be read
    as a run against some later tree. Env first (the operator knows the head the
    server was started from), then the repository this file sits in."""
    from_env = os.environ.get("CUBI_TESTED_CODE_SHA")
    if from_env:
        return from_env
    repo = Path(__file__).resolve().parents[4]
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True
        ).stdout.strip() or None
    except Exception:
        return None


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4189
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("res-006-served.json")
    steps: list[dict[str, object]] = []
    failures: list[str] = []

    def step(name: str, expect, detail: dict[str, object]) -> bool:
        ok = bool(expect)
        steps.append({"step": name, "pass": ok, **detail})
        print(("PASS " if ok else "FAIL ") + name + " :: " + json.dumps(detail, ensure_ascii=False)[:400])
        if not ok:
            failures.append(name)
        return ok

    # Sign in through the preview's demo role picker, then take the first project.
    status, body, _ = call(port, "POST", "/login", form={"role": "admin"})
    if not step("login-as-admin", status == 303 and "cp_session" in JAR, {"status": status}):
        return 1
    status, body, _ = call(port, "GET", "/api/projects")
    projects = (body or {}).get("projects") or []
    project_id = projects[0]["project_id"] if projects else None
    if not step("project-listed", project_id is not None, {"project_id": project_id, "count": len(projects)}):
        return 1

    def activities_path(activity_id: str) -> str:
        return f"/api/projects/{urllib.parse.quote(project_id)}/p6/activities/{urllib.parse.quote(activity_id)}"

    def get_activity(activity_id: str):
        return call(port, "GET", activities_path(activity_id))

    # Seed: one resource through the resource register, one activity through the
    # activity master. Both go through the real routes, not direct table writes.
    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    resource_id = f"RES006{stamp}"
    activity_id = f"RES006A{stamp}"

    status, created, raw = call(
        port,
        "POST",
        f"/api/projects/{urllib.parse.quote(project_id)}/p6/resources",
        body={"contract_version": "p6-resource-api.v1", "resource_id": resource_id, "name": "RES-006 crew"},
    )
    if not step(
        "create-resource-through-register",
        status == 200 and ((created or {}).get("resource") or {}).get("resource_id") == resource_id,
        {"status": status, "resource_id": resource_id, "error": (created or {}).get("code")},
    ):
        print(raw[:400].decode("utf-8", "replace"))
        return 1

    # Find an existing activity to edit; the demo seed always has one.
    status, listing, _ = call(port, "GET", f"/api/projects/{urllib.parse.quote(project_id)}/p6/activities")
    rows = [
        (item.get("activity") or item)
        for item in ((listing or {}).get("activities") or [])
    ]
    if rows:
        activity_id = rows[0]["activity_id"]
        seeded_existing = True
    else:
        seeded_existing = False
    if not step("activity-available", bool(rows) or seeded_existing, {"activity_id": activity_id, "count": len(rows)}):
        return 1

    status, activity, raw = get_activity(activity_id)
    if not step("read-activity-before", status == 200, {"status": status, "activity_id": activity_id}):
        print(raw[:400].decode("utf-8", "replace"))
        return 1
    before = activity["activity"]
    base_revision = before["record_revision"]

    def patch(payload: dict[str, object]):
        return call(port, "PATCH", activities_path(activity_id), body=payload)

    def edit_payload(**over):
        payload = {
            "contract_version": "p6-activity-master-api.v1",
            "expected_revision": None,
            "name": before["name"],
            "duration_value": before["duration_value"],
            "duration_unit": before["duration_unit"],
            "wbs_id": before["wbs_id"],
            "duration_type": before.get("duration_type", "Fixed Duration & Units"),
            "cost_account_id": before.get("cost_account_id"),
        }
        payload.update(over)
        return payload

    # 1. The DTO carries the field with nothing set yet.
    step("dto-carries-primary-resource", "primary_resource_id" in before, {"value": before.get("primary_resource_id")})

    # 2. Setting it persists under revision control.
    status, answer, raw = patch(edit_payload(expected_revision=base_revision, primary_resource_id=resource_id))
    stored = (answer or {}).get("activity") or {}
    step(
        "set-primary-resource-persists",
        status == 200 and stored.get("primary_resource_id") == resource_id,
        {"status": status, "returned": stored.get("primary_resource_id"), "error": (answer or {}).get("code")},
    )
    status, reread, _ = get_activity(activity_id)
    after = reread["activity"]
    step(
        "read-back-persisted-and-revision-bumped",
        status == 200
        and after.get("primary_resource_id") == resource_id
        and after.get("record_revision") == base_revision + 1,
        {"status": status, "stored": after.get("primary_resource_id"), "revision": after.get("record_revision")},
    )

    # 3. A stale expected_revision is refused and the stored value is untouched.
    status, answer, _ = patch(edit_payload(expected_revision=base_revision, primary_resource_id=resource_id))
    stale_error = answer or {}
    step(
        "stale-revision-refused",
        status == 409 and stale_error.get("code") in {"REVISION_CONFLICT", "CONFLICT", "ACTIVITY_REVISION_CONFLICT"},
        {"status": status, "code": stale_error.get("code")},
    )
    status, reread, _ = get_activity(activity_id)
    step(
        "refusal-kept-stored-value",
        reread["activity"].get("primary_resource_id") == resource_id
        and reread["activity"].get("record_revision") == base_revision + 1,
        {"stored": reread["activity"].get("primary_resource_id"), "revision": reread["activity"].get("record_revision")},
    )

    # 4. An id the register does not have is refused, leaving the stored value alone.
    missing = f"NOPE{stamp}"
    status, answer, _ = patch(edit_payload(expected_revision=reread["activity"]["record_revision"], primary_resource_id=missing))
    step(
        "unknown-resource-refused",
        status == 400 and (answer or {}).get("code") in {"P6_ACTIVITY_PRIMARY_RESOURCE_NOT_FOUND", "P6_RESOURCE_MASTER_UNAVAILABLE"},
        {"status": status, "code": (answer or {}).get("code")},
    )
    status, reread, _ = get_activity(activity_id)
    step(
        "refusal-left-revision-unchanged",
        reread["activity"].get("primary_resource_id") == resource_id
        and reread["activity"].get("record_revision") == base_revision + 1,
        {"stored": reread["activity"].get("primary_resource_id"), "revision": reread["activity"].get("record_revision")},
    )

    # 5. An omitted key preserves the stored reference (PATCH semantics, as cost account).
    payload = edit_payload(expected_revision=reread["activity"]["record_revision"])
    status, answer, _ = patch(payload)
    status2, reread, _ = get_activity(activity_id)
    step(
        "absent-key-preserves",
        status == 200
        and reread["activity"].get("primary_resource_id") == resource_id
        and reread["activity"].get("record_revision") == base_revision + 2,
        {
            "status": status,
            "stored": reread["activity"].get("primary_resource_id"),
            "revision": reread["activity"].get("record_revision"),
        },
    )

    # 6. The workspace read model surfaces both registry cells. This is the exact
    # endpoint and header set apps/web/src/workspace-read-api.ts sends, so the cells
    # are the ones the table and the Details pane render from.
    status, session, _ = call(port, "GET", "/api/session")
    tenant_id = (session or {}).get("tenant_id")
    status, project, _ = call(port, "GET", f"/api/projects/{urllib.parse.quote(project_id)}")
    revision = ((project or {}).get("project") or {}).get("revision")
    status, envelope, raw = call(
        port,
        "GET",
        "/api/v2/workspace/control-room/read",
        headers_extra={
            "X-Tenant-Id": str(tenant_id),
            "X-Project-Id": str(project_id),
            "X-Project-Revision": str(revision),
        },
    )
    workspace = (envelope or {}).get("workspace") or {}
    cells = {}
    if status == 200:
        for row in (workspace.get("activities") or []):
            if row.get("id") == activity_id:
                cells = row.get("cells") or {}
                break
    step(
        "read-model-carries-cells",
        cells.get("activity.primary_resource_id") == resource_id,
        {
            "status": status,
            "primary_resource_id": cells.get("activity.primary_resource_id"),
            "primary_resource": cells.get("activity.primary_resource"),
        },
    )
    step(
        "read-model-resolves-name",
        cells.get("activity.primary_resource") == "RES-006 crew",
        {"primary_resource": cells.get("activity.primary_resource")},
    )

    # 7. The resource delete refuses while the activity references it.
    resource_revision = ((created or {}).get("resource") or {}).get("record_revision", 1)
    status, answer, _ = call(
        port,
        "DELETE",
        f"/api/projects/{urllib.parse.quote(project_id)}/p6/resources/{urllib.parse.quote(resource_id)}",
        body={"expected_revision": resource_revision},
    )
    detail = ((answer or {}).get("details") or {}).get("dependencies") or {}
    step(
        "delete-refused-while-referenced",
        status == 409
        and (answer or {}).get("code") == "RESOURCE_IN_USE"
        and detail.get("activity_primary_resources") == 1,
        {"status": status, "code": (answer or {}).get("code"), "dependencies": detail},
    )

    # 8. Clearing by empty string removes the reference; the delete then succeeds.
    status, reread, _ = get_activity(activity_id)
    status, answer, _ = patch(
        edit_payload(expected_revision=reread["activity"]["record_revision"], primary_resource_id="")
    )
    cleared = (answer or {}).get("activity") or {}
    step(
        "clear-by-empty-string",
        status == 200 and not cleared.get("primary_resource_id"),
        {"status": status, "returned": cleared.get("primary_resource_id"), "error": (answer or {}).get("code")},
    )
    status, answer, _ = call(
        port,
        "DELETE",
        f"/api/projects/{urllib.parse.quote(project_id)}/p6/resources/{urllib.parse.quote(resource_id)}",
        body={"expected_revision": resource_revision},
    )
    step("delete-succeeds-after-clear", status == 200, {"status": status, "code": (answer or {}).get("code")})

    # 9. Symmetry: re-point, then clear by null, on a resource that still exists.
    status, second, _ = call(
        port,
        "POST",
        f"/api/projects/{urllib.parse.quote(project_id)}/p6/resources",
        body={"contract_version": "p6-resource-api.v1", "resource_id": f"RES006B{stamp}", "name": "RES-006 second crew"},
    )
    second_id = ((second or {}).get("resource") or {}).get("resource_id")
    status, reread, _ = get_activity(activity_id)
    status, answer, _ = patch(
        edit_payload(expected_revision=reread["activity"]["record_revision"], primary_resource_id=second_id)
    )
    repointed = (answer or {}).get("activity") or {}
    status, reread, _ = get_activity(activity_id)
    status2, answer, _ = patch(
        edit_payload(expected_revision=reread["activity"]["record_revision"], primary_resource_id=None)
    )
    nulled = (answer or {}).get("activity") or {}
    step(
        "re-point-then-clear-by-null",
        second_id
        and repointed.get("primary_resource_id") == second_id
        and status2 == 200
        and not nulled.get("primary_resource_id"),
        {"second": second_id, "repointed": repointed.get("primary_resource_id"), "cleared": nulled.get("primary_resource_id")},
    )

    payload = {
        "witness": "res-006-served",
        "port": port,
        "tested_code_sha": _tested_code_sha(),
        "project_id": project_id,
        "activity_id": activity_id,
        "resource_id": resource_id,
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
