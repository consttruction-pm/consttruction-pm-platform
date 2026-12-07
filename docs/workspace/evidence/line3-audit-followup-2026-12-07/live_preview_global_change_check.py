"""Drive the four p6-global-change-api.v1 routes over real HTTP.

Everything else in this package proves the routes through the in-process WSGI
app. This script proves the same contract through a socket: a live
``python -m construction_pm.preview.server`` process, cookies, JSON bodies and
status codes, with the activity register re-read between the calls so that a
claim about a write is an observation and not an echo of the response.

    py -m construction_pm.preview.server --database .preview/<copy> --port 4179
    py docs/workspace/evidence/line3-audit-followup-2026-12-07/live_preview_global_change_check.py

It only ever talks to 127.0.0.1.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie

BASE = "http://127.0.0.1:4179"
PROJECT = "preview-rps-01"
P6 = f"/api/projects/{PROJECT}/p6"
GC = f"{P6}/global-changes"

PLAN = {
    "contract_version": "p6-global-change-api.v1",
    "kind": "global_change_plan",
    "subject": "activities",
    "filter": {
        "match": "all",
        "conditions": [{"field": "status", "operator": "equals", "value": "Not Started"}],
    },
    "action": {"kind": "assign", "assignments": [{"field": "duration_value", "operator": "add", "value": "2"}]},
    "preview_limit": 50,
}

jar: dict[str, str] = {}
results: list[tuple[str, str]] = []


class _StopRedirects(urllib.request.HTTPRedirectHandler):
    """The preview signs in with a 303 that carries the session cookie.

    Following it transparently would hand back the landing page of the redirect
    and discard the Set-Cookie header, which is exactly the thing this script has
    to observe.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


_OPENER = urllib.request.build_opener(_StopRedirects())


def call(method: str, path: str, *, body: object = None, form: dict[str, str] | None = None, auth: bool = True):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if auth and jar:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in jar.items())
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with _OPENER.open(request) as response:
            raw = response.read()
            status, headers_out = response.status, response.headers
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status, headers_out = exc.code, exc.headers
    set_cookie = headers_out.get("Set-Cookie")
    if set_cookie:
        for key, morsel in SimpleCookie(set_cookie).items():
            if morsel.value:
                jar[key] = morsel.value
            else:
                jar.pop(key, None)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = None
    return status, payload, raw


def record(step: str, detail: str) -> None:
    results.append((step, detail))
    print(f"{step:<46} {detail}")


def register() -> dict[str, dict]:
    status, payload, _ = call("GET", f"{P6}/activities")
    assert status == 200, status
    return {item["activity"]["activity_id"]: item for item in payload["activities"]}


def durations(rows: dict[str, dict]) -> dict[str, str]:
    return {key: str(item["activity"]["duration_value"]) for key, item in rows.items()}


def main() -> int:
    # 1. Nothing is reachable without a session.
    status, payload, _ = call("GET", GC, auth=False)
    record("unauthenticated GET register", f"{status} {payload and payload.get('code')}")
    assert status == 401, status

    # 2. Demo login through the preview's own role picker.
    status, _, raw = call("POST", "/login", form={"role": "admin"}, auth=False)
    record("POST /login role=admin", f"{status} cookie={'cp_session' in jar}")
    assert status == 303 and "cp_session" in jar, (status, raw[:120])

    rows = register()
    revision = int(next(iter(rows.values()))["scope"]["project_revision"])
    before = durations(rows)
    targets = sorted(key for key, item in rows.items() if item["activity"]["status"] == "Not Started")
    record("register read over HTTP", f"{len(rows)} activities, revision {revision}, {len(targets)} Not Started")

    # 3. Preview computes both sides and writes nothing.
    status, preview, raw = call("POST", f"{GC}/preview", body=dict(PLAN, expected_revision=revision))
    record("POST .../preview", f"{status} matched={preview and preview.get('matched_count')} affected={preview and preview.get('affected_count')}")
    assert status == 200 and preview["kind"] == "global_change_preview", raw[:400]
    token = preview["preview_token"]
    assert preview["matched_count"] == len(targets), (preview["matched_count"], len(targets))
    record("preview writes nothing", f"durations identical = {durations(register()) == before}")
    assert durations(register()) == before

    # 4. Apply consumes the single-use token.
    status, applied, raw = call("POST", GC, body={
        "contract_version": "p6-global-change-api.v1",
        "kind": "global_change_apply",
        "preview_token": token,
        "idempotency_key": "live-http-01",
    })
    record("POST .../global-changes (apply)", f"{status} run_id={applied and applied.get('run_id')} status={applied and applied.get('status')}")
    assert status in (200, 201), raw[:400]
    run_id = str(applied["run_id"])

    after = durations(register())
    moved = sorted(key for key in before if before[key] != after[key])
    expected = {key: str(int(before[key]) + 2) for key in targets}
    record("rows actually moved", f"{len(moved)} moved, exactly the filter target = {moved == targets}")
    record("new values are before+2", f"{all(after[key] == expected[key] for key in moved)}")
    assert moved == targets and all(after[key] == expected[key] for key in moved)

    # 5. The token is spent.
    status, replay, raw = call("POST", GC, body={
        "contract_version": "p6-global-change-api.v1",
        "kind": "global_change_apply",
        "preview_token": token,
    })
    record("spent token re-applied", f"{status} {replay and replay.get('code')}")
    assert status == 409, raw[:200]

    # 6. History over HTTP: the register and the immutable run with its plan.
    status, history, _ = call("GET", f"{GC}?limit=5")
    runs = history["runs"] if history else []
    record("GET register", f"{status} runs={[run['run_id'] for run in runs]}")
    status, detail, _ = call("GET", f"{GC}/{run_id}")
    record(
        "GET run detail",
        f"{status} plan.subject={detail and detail.get('plan', {}).get('subject')} entries={len(detail and detail.get('entries') or [])}",
    )
    assert detail["plan"]["filter"]["conditions"][0]["value"] == "Not Started"
    assert detail["entries"][0]["previous_record_revision"] < detail["entries"][0]["new_record_revision"]

    print("\nPASS: preview/apply/history observed over HTTP on 127.0.0.1:4179")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
