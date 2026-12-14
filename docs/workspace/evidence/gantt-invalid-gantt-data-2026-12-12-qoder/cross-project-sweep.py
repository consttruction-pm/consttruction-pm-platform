"""Cross-project Gantt sweep over the live workspace read route.

Runs against an isolated copy of the preview database. Every figure written here
is read back from the HTTP response the client consumes, not from a recomputation.
"""

import json
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from http.cookiejar import CookieJar
from pathlib import Path

BASE = os.environ.get("SWEEP_BASE", "http://127.0.0.1:4477")
ROUTE = "/api/v2/workspace/control-room/read"
HERE = Path(__file__).resolve().parent
DB = Path(os.environ.get("SWEEP_DB", str(HERE / "iso.sqlite3")))

TARGETS = [
    ("CUBI-REF-001", 1),
    ("CUBI-REF-002", 1),
    ("CUBI-REF-003", 1),
    ("preview-nse-02", 2),
    ("preview-rps-01", 7),
    ("rt-fix-test", 0),
]

cookie = CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie))
data = urllib.parse.urlencode({"role": "admin", "next": "/app"}).encode()
login = opener.open(urllib.request.Request(BASE + "/preview/login", data=data))
login_state = {"status": login.status, "final_url": login.geturl()}

db = sqlite3.connect(DB)
recorded = {}
for tenant, project, revision, aid, a_s, a_f, status in db.execute(
    "select tenant_id, project_id, project_revision, activity_id, actual_start,"
    " actual_finish, status from activity_master"
):
    recorded[(project, aid)] = (a_s, a_f, status)


def iso(value):
    return date.fromisoformat(value) if isinstance(value, str) and value else None


results = []
for project_id, revision in TARGETS:
    request = urllib.request.Request(
        BASE + ROUTE,
        headers={
            "X-Tenant-Id": "cubi-preview-tenant",
            "X-Project-Id": project_id,
            "X-Project-Revision": str(revision),
            "Accept": "application/json",
        },
    )
    entry = {"project_id": project_id, "revision": revision}
    try:
        with opener.open(request) as response:
            payload = json.loads(response.read().decode("utf-8"))
            entry["http_status"] = response.status
    except urllib.error.HTTPError as exc:
        entry["http_status"] = exc.code
        entry["error_code"] = exc.read().decode("utf-8", "replace")[:200]
        results.append(entry)
        continue

    workspace = payload.get("workspace") or payload
    activities = (
        workspace.get("activities")
        or payload.get("activities")
        or []
    )
    bars = [a for a in activities if a.get("gantt")]
    inverted = []
    bad_progress = 0
    bad_critical = 0
    negative_float = []
    missing_bar = 0
    completed = 0
    completed_mismatch = []
    for a in activities:
        g = a.get("gantt")
        if g is None:
            missing_bar += 1
        g = g or {}
        cells = a.get("cells") or {}
        s, f = iso(g.get("start")), iso(g.get("finish"))
        if s and f and f < s:
            inverted.append(
                {"activity_id": a.get("id") or a.get("activity_id"),
                 "start": g.get("start"), "finish": g.get("finish")}
            )
        p = g.get("progressPercent")
        if p is not None and not (isinstance(p, (int, float)) and 0 <= p <= 100):
            bad_progress += 1
        if "critical" in g and not isinstance(g["critical"], bool):
            bad_critical += 1
        tf = cells.get("activity.total_float")
        if isinstance(tf, int) and tf < 0:
            negative_float.append(a.get("id") or a.get("activity_id"))
        key = (project_id, a.get("id") or a.get("activity_id"))
        a_s, a_f, status = recorded.get(key, (None, None, None))
        if status and str(status).lower().startswith("complet"):
            completed += 1
            if a_s and a_f and s and f and (str(a_s) != str(s) or str(a_f) != str(f)):
                completed_mismatch.append(
                    {"activity_id": key[1], "recorded": [str(a_s), str(a_f)],
                     "published": [g.get("start"), g.get("finish")]}
                )

    entry.update(
        {
            "rows_read": len(activities),
            "gantt_bars": len(bars),
            "rows_without_gantt_bar": missing_bar,
            "inverted_bars": len(inverted),
            "inverted_detail": inverted[:10],
            "completed_activities": completed,
            "completed_publishing_wrong_dates": len(completed_mismatch),
            "completed_mismatch_detail": completed_mismatch[:10],
            "invalid_progress_percent": bad_progress,
            "non_boolean_critical": bad_critical,
            "negative_float": len(negative_float),
            "negative_float_ids": negative_float[:10],
        }
    )
    results.append(entry)

report = {
    "schema": "cubi-gantt-cross-project-sweep.v1",
    "measured_at": os.environ.get("SWEEP_DATE", "2026-12-13"),
    "head": os.environ.get("SWEEP_HEAD", "673683c88"),
    "route": ROUTE,
    "database": "isolated copy of .preview/cubi-preview.sqlite3",
    "server_base": BASE,
    "login": login_state,
    "projects": results,
    "totals": {
        "projects_requested": len(TARGETS),
        "projects_read_200": sum(1 for r in results if r.get("http_status") == 200),
        "inverted_bars": sum(r.get("inverted_bars", 0) for r in results),
        "completed_publishing_wrong_dates": sum(
            r.get("completed_publishing_wrong_dates", 0) for r in results
        ),
    },
    "unavailable": {
        "CUBI-DAM-001": "not present in this preview database (activity_master has no such project)"
    },
}
out = Path(os.environ.get("SWEEP_OUT", str(HERE / "sweep.json")))
out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps(report["totals"], indent=1))
for r in results:
    print(r["project_id"], r.get("http_status"), r.get("rows_read"), "inv",
          r.get("inverted_bars"), "cmis", r.get("completed_publishing_wrong_dates"),
          "neg", r.get("negative_float"), r.get("error_code", ""))
