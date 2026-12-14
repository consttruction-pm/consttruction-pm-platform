"""THR-002 served-side witness.

Drives the real preview runtime over loopback HTTP — the same routes the Thresholds
window calls — and records the served bytes for each clause of matrix row 120
("A threshold can be disabled and re-enabled without deleting it") and its delete
rule:

  Help (Adding and Assigning Thresholds > Disable or enable a threshold,
  corpus 16907-16910) "Select the threshold, then double-click in the Status column
  and select Disabled or Enabled"
        -> PATCH /thresholds/<id> with the full definition, status=inactive and the
           expected revision is the request the window's double-click editor sends,
           and the same PATCH with status=active re-enables without recreating,
  Help corpus 16889-16890 "no issues are generated" for a disabled threshold
        -> POST monitor while disabled stores no run and raises no issue. The engine
           answers 400 THRESHOLD_INACTIVE (decision D2: the run is refused rather
           than silently skipped); the witness records the code it actually saw,
  Help corpus 16900-16903 "If you delete a threshold, historical issue data are
  also deleted"
        -> DELETE removes the generated issue from the issue register and the run
           rows — the threshold's own historical data — leave with the threshold row,
  and the disabling does NOT touch history: the issues a generated run raised stay
  listed while the threshold is disabled.

Usage:
    py -3 thr-002-served-witness.py <port> <out.json>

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


class _StopRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, newurl=None, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None


OPENER = urllib.request.build_opener(_StopRedirects())


def call(port: int, method: str, path: str, *, jar: dict[str, str], body=None, form=None):
    """One loopback request on its own cookie jar."""

    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if jar:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in jar.items())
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
                jar[key] = morsel.value
            else:
                jar.pop(key, None)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = None
    return status, parsed, raw


def _tested_code_sha() -> str | None:
    """Name the checkout the served bytes came from, so the record cannot be read as
    a run against some later tree. Env first, then the repository this file sits in."""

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
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4192
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("thr-002-served.json")
    steps: list[dict[str, object]] = []
    failures: list[str] = []
    admin: dict[str, str] = {}

    def step(name: str, expect, detail: dict[str, object]) -> bool:
        ok = bool(expect)
        steps.append({"step": name, "pass": ok, **detail})
        print(("PASS " if ok else "FAIL ") + name + " :: " + json.dumps(detail, ensure_ascii=False)[:400])
        if not ok:
            failures.append(name)
        return ok

    status, _, _ = call(port, "POST", "/login", form={"role": "admin"}, jar=admin)
    if not step("login-as-admin", status == 303 and "cp_session" in admin, {"status": status}):
        return 1

    projects = [item["project_id"] for item in ((call(port, "GET", "/api/projects", jar=admin)[1] or {}).get("projects") or [])]
    project_id = "preview-rps-01" if "preview-rps-01" in projects else (projects[0] if projects else None)
    if not step("project-under-test", project_id is not None, {"project_id": project_id, "visible": len(projects)}):
        return 1
    quote = urllib.parse.quote
    root = f"/api/projects/{quote(str(project_id))}"
    issues_root = f"{root}/p6/issues"

    stamp = datetime.now(timezone.utc).strftime("%H%M%S")
    threshold_id = f"THR-W26-{stamp}"
    seed_issue_id = f"SEED-{stamp}"

    # The seed open issue gives the monitored parameter (open_issue_count) an
    # observed value of at least 1, so upper=0 / issue_level=1 is a guaranteed
    # breach instead of a data-dependent gamble.
    status, seed, _ = call(
        port, "POST", issues_root, jar=admin,
        body={
            "issue_id": seed_issue_id,
            "title": "THR-002 witness seed issue",
            "description": "Seeded so open_issue_count >= 1 for the threshold witness.",
            "issue_type": "quality",
            "status": "open",
            "priority": "normal",
            "owner": "witness",
            "date_identified": "2026-12-14",
        },
    )
    # Probe-contract correction (re-run 2): P6 issue writes answer with the p6_issue
    # DTO envelope {"contract_version", "kind", "scope", "issue": {...}} — the id
    # lives at body["issue"]["issue_id"], not at the top level.
    seed_record = (seed or {}).get("issue") or {}
    if not step("seed-open-issue-created",
                status == 200 and seed_record.get("issue_id") == seed_issue_id
                and (seed or {}).get("kind") == "p6_issue",
                {"status": status, "code": (seed or {}).get("code"),
                 "kind": (seed or {}).get("kind"), "issue_id": seed_record.get("issue_id")}):
        return 1

    def definition(status_value: str, expected_revision: int | None) -> dict[str, object]:
        payload: dict[str, object] = {
            "threshold_id": threshold_id,
            "name": "THR-002 disable/enable watch",
            "monitoring_subject": "quality",
            "parameter": "open_issue_count",
            "currency": None,
            "lower_threshold": None,
            "upper_threshold": "0",
            "warning_level": "0",
            "issue_level": "1",
            "responsible_manager": None,
            "status": status_value,
        }
        if expected_revision is not None:
            payload["expected_revision"] = expected_revision
        return payload

    status, created, _ = call(
        port, "POST", f"{root}/thresholds", jar=admin,
        body={**definition("active", None), "idempotency_key": f"thr002-{stamp}"},
    )
    if not step("threshold-created-active", status == 200 and (created or {}).get("revision") == 1,
                {"status": status, "code": (created or {}).get("code"), "revision": (created or {}).get("revision")}):
        return 1

    status, first, _ = call(port, "POST", f"{root}/thresholds/{quote(threshold_id)}/monitor", jar=admin, body={})
    run1 = (first or {}).get("run") or {}
    generated_issue_id = run1.get("generated_issue_id")
    if not step("first-monitor-raises-an-issue", status == 200 and run1.get("level") == "issue" and bool(generated_issue_id),
                {"status": status, "level": run1.get("level"), "generated_issue_id": generated_issue_id,
                 "observed": run1.get("observed_value")}):
        return 1

    def register_ids() -> list[str]:
        listed = call(port, "GET", issues_root, jar=admin)[1] or {}
        return [
            str((item.get("issue") or item).get("issue_id"))
            for item in (listed.get("issues") or listed.get("items") or [])
            if isinstance(item, dict)
        ]

    ids_after_raise = register_ids()
    step("register-lists-the-generated-issue",
         seed_issue_id in ids_after_raise and str(generated_issue_id) in ids_after_raise,
         {"generated_issue_id": generated_issue_id, "register": sorted(ids_after_raise)})

    status, second, _ = call(port, "POST", f"{root}/thresholds/{quote(threshold_id)}/monitor", jar=admin, body={})
    run2 = (second or {}).get("run") or {}
    step("repeat-monitor-keeps-the-level-but-no-duplicate-issue",
         status == 200 and run2.get("level") == "issue" and not run2.get("generated_issue_id"),
         {"status": status, "level": run2.get("level"), "generated_issue_id": run2.get("generated_issue_id")})

    # Help 16907-16910's gesture: the Status cell editor sends the full definition
    # with status=Disabled, i.e. the wire code inactive, guarded by the revision.
    status, disabled, _ = call(
        port, "PATCH", f"{root}/thresholds/{quote(threshold_id)}", jar=admin,
        body=definition("inactive", 1),
    )
    if not step("status-editor-disable-patches-inactive",
                status == 200 and (disabled or {}).get("status") == "inactive" and (disabled or {}).get("revision") == 2,
                {"status": status, "code": (disabled or {}).get("code"),
                 "stored_status": (disabled or {}).get("status"), "revision": (disabled or {}).get("revision")}):
        return 1

    status, refused, _ = call(port, "POST", f"{root}/thresholds/{quote(threshold_id)}/monitor", jar=admin, body={})
    # Help 16889-16890: "no issues are generated" while disabled. Decision D2 keeps
    # the engine's refusal (THRESHOLD_INACTIVE) instead of a silent skip; the served
    # code is recorded exactly as seen.
    step("disabled-monitor-generates-nothing",
         status == 400 and (refused or {}).get("code") == "THRESHOLD_INACTIVE",
         {"status": status, "code": (refused or {}).get("code"), "category": (refused or {}).get("category")})

    status, runs, _ = call(port, "GET", f"{root}/thresholds/{quote(threshold_id)}/runs", jar=admin)
    run_levels = [item.get("level") for item in ((runs or {}).get("runs") or [])]
    step("no-run-recorded-while-disabled", status == 200 and run_levels == ["issue", "issue"],
         {"status": status, "runs": run_levels})

    ids_while_disabled = register_ids()
    step("historical-issues-stay-listed-while-disabled",
         str(generated_issue_id) in ids_while_disabled and seed_issue_id in ids_while_disabled,
         {"generated_issue_id": generated_issue_id, "register": sorted(ids_while_disabled)})

    status, enabled, _ = call(
        port, "PATCH", f"{root}/thresholds/{quote(threshold_id)}", jar=admin,
        body=definition("active", 2),
    )
    if not step("status-editor-enable-patches-active",
                status == 200 and (enabled or {}).get("status") == "active" and (enabled or {}).get("revision") == 3,
                {"status": status, "stored_status": (enabled or {}).get("status"), "revision": (enabled or {}).get("revision")}):
        return 1

    status, resumed, _ = call(port, "POST", f"{root}/thresholds/{quote(threshold_id)}/monitor", jar=admin, body={})
    run3 = (resumed or {}).get("run") or {}
    step("monitoring-resumes-after-re-enable",
         status == 200 and run3.get("level") == "issue" and run3.get("run_sequence") == 3,
         {"status": status, "level": run3.get("level"), "run_sequence": run3.get("run_sequence"),
          "generated_issue_id": run3.get("generated_issue_id")})

    status, deleted, _ = call(
        port, "DELETE", f"{root}/thresholds/{quote(threshold_id)}?expected_revision=3", jar=admin,
    )
    if not step("delete-removes-the-threshold", status == 200 and (deleted or {}).get("deleted") is True,
                {"status": status, "code": (deleted or {}).get("code")}):
        return 1

    ids_after_delete = register_ids()
    step("delete-removes-the-generated-issue-from-the-register",
         str(generated_issue_id) not in ids_after_delete and seed_issue_id in ids_after_delete,
         {"generated_issue_id": generated_issue_id, "register": sorted(ids_after_delete)})

    status, gone, _ = call(port, "GET", f"{root}/thresholds/{quote(threshold_id)}/runs", jar=admin)
    step("run-history-left-with-the-threshold",
         status == 404 and (gone or {}).get("code") == "THRESHOLD_NOT_FOUND",
         {"status": status, "code": (gone or {}).get("code")})

    status, seed_deleted, _ = call(
        port, "DELETE", f"{issues_root}/{quote(seed_issue_id)}?expected_revision=1", jar=admin,
    )
    step("seed-issue-cleaned-up", status == 200,
         {"status": status, "code": (seed_deleted or {}).get("code"),
          "register": sorted(register_ids())})

    _finish(port, out, steps, failures, project_id, threshold_id, generated_issue_id)
    return 0 if not failures else 1


def _finish(port: int, out: Path, steps, failures, project_id, threshold_id, generated_issue_id) -> dict[str, object]:
    payload = {
        "witness": "thr-002-served",
        "port": port,
        "tested_code_sha": _tested_code_sha(),
        "project_id": project_id,
        "threshold_id": threshold_id,
        "generated_issue_id": generated_issue_id,
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "steps": steps,
        "failures": failures,
        "passed": len(steps) - len(failures),
        "total": len(steps),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nTHR002_SERVED_SUMMARY checks={payload['total']} passed={payload['passed']} failed={len(failures)}")
    print(f"wrote {out}")
    return payload


if __name__ == "__main__":
    raise SystemExit(main())
