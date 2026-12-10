"""SCH-006 browser witness, served side.

Runs the exact three calls the Schedule run panel makes -- session, publish
snapshot, /api/v1/schedule/query as kind=fact -- against a live
``construction_pm.preview.server`` on loopback, and writes the served answer to
``served.json`` next to this script's output directory.  The browser leg reads the
rendered population line off the same preview; this file is what the line has to
match.

    py -3 docs/workspace/evidence/.../sch-006-browser-witness-served.py <port> <out.json>

Only ever talks to 127.0.0.1 and signs in through the preview's own demo role
picker, so no owner credential is involved.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from pathlib import Path

BASE = "http://127.0.0.1"
JAR: dict[str, str] = {}


class _StopRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, newurl=None, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None


OPENER = urllib.request.build_opener(_StopRedirects())


def call(port: int, method: str, path: str, *, body=None, form=None):
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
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
        return status, json.loads(raw), raw
    except json.JSONDecodeError:
        return status, None, raw


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4188
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("served.json")
    locale = sys.argv[3] if len(sys.argv) > 3 else "en"
    # The untouched answer envelope, for the leg that renders the client's population line
    # out of exactly these bytes.
    raw_out = Path(sys.argv[4]) if len(sys.argv) > 4 else None

    status, _, raw = call(port, "GET", "/api/session")
    print(f"GET /api/session before login -> {status}")
    status, _, raw = call(port, "POST", "/login", form={"role": "admin"}, body=None)
    print(f"POST /login role=admin -> {status} cookie={'cp_session' in JAR}")
    if "cp_session" not in JAR:
        print(raw[:300].decode("utf-8", "replace"))
        return 1

    status, session, raw = call(port, "GET", "/api/session")
    print(f"GET /api/session -> {status} user={session and session.get('user_id')}")
    status, projects, raw = call(port, "GET", "/api/projects")
    rows = (projects or {}).get("projects") or (projects or {}).get("items") or []
    print(f"GET /api/projects -> {status} projects={[p.get('project_id') for p in rows][:6]}")
    project = next((p for p in rows if p.get("project_id") == "preview-rps-01"), rows[0])
    project_id = str(project.get("project_id"))
    tenant_id = str(project.get("tenant_id"))
    revision = int(project.get("revision", project.get("project_revision", 0)))
    print(f"project {tenant_id}/{project_id} revision {revision}")

    status, snapshot, raw = call(
        port,
        "POST",
        f"/api/projects/{urllib.parse.quote(project_id)}/p6/schedule/snapshots",
        body={"contract_version": "p6-schedule-snapshot-api.v1", "timezone": "UTC"},
    )
    snapshot = snapshot or {}
    snapshot_id = snapshot.get("snapshot_id")
    print(f"POST .../schedule/snapshots -> {status} snapshot_id={snapshot_id}")
    if status not in (200, 201) or not snapshot_id:
        print(raw[:400].decode("utf-8", "replace"))
        return 1

    payload = {
        "contract_version": "schedule-query.v1",
        "query_id": "sch-006-preview-witness-" + locale,
        "scope": {"tenant_id": tenant_id, "project_id": project_id, "project_revision": revision},
        "requested_by": (session or {}).get("user_id") or "preview-admin",
        "query_text": "Show calculated schedule facts for this saved project snapshot.",
        "kind": "fact",
        "language": locale,
        "constraints": {"snapshot_id": snapshot_id},
    }
    status, answer, raw = call(port, "POST", "/api/v1/schedule/query", body=payload)
    print(f"POST /api/v1/schedule/query -> {status} contract={answer and answer.get('contract_version')}")
    if status != 200 or not answer:
        print(raw[:600].decode("utf-8", "replace"))
        return 1
    data = answer.get("data") or {}
    completeness = data.get("schedule_completeness")
    if not isinstance(completeness, dict):
        print("no schedule_completeness block in the served answer; keys=" + ",".join(sorted(data))[:400])
        return 1
    counts = completeness.get("counts") or {}
    rows_in_answer = data.get("activities")
    served_rows = len(rows_in_answer) if isinstance(rows_in_answer, dict) else None
    print("counts " + json.dumps(counts, sort_keys=True))
    print(
        "equality "
        + json.dumps(completeness.get("equality"), sort_keys=True)
        + " consistent="
        + str(completeness.get("consistent"))
        + " source="
        + str(completeness.get("stored_count_source"))
        + " digest="
        + str((completeness.get("digest") or ""))[:16]
    )
    print(f"excluded_entries={len(completeness.get('excluded') or [])} unexplained={len(completeness.get('unexplained_activity_ids') or [])}")
    print(f"served activity rows = {served_rows}")
    if raw_out is not None:
        raw_out.write_text(raw.decode("utf-8"), encoding="utf-8")
        print(f"wrote raw answer {raw_out}")
    out.write_text(
        json.dumps(
            {
                "project": {"tenant_id": tenant_id, "project_id": project_id, "revision": revision},
                "snapshot_id": snapshot_id,
                "snapshot_hash": snapshot.get("snapshot_hash"),
                "counts": counts,
                "equality": completeness.get("equality"),
                "consistent": completeness.get("consistent"),
                "stored_count_source": completeness.get("stored_count_source"),
                "returned_facts_scope": completeness.get("returned_facts_scope"),
                "returned_facts_measured": completeness.get("returned_facts_measured"),
                "digest": completeness.get("digest"),
                "excluded": completeness.get("excluded"),
                "unexplained_activity_ids": completeness.get("unexplained_activity_ids"),
                "served_rows": served_rows,
                "document": completeness,
            },
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
