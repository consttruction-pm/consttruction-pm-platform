"""Served HTTP witness for ISSUE-002: GET /api/p6/issue-navigator over a running preview runtime.

Runs against the process the gate script boots (fresh SQLite, this worktree's source) and proves
the aggregated cross-project read at the HTTP boundary, not in a test harness: the contract, the
scan set the session's own project list defines, the store's filter vocabulary, the per-project
skip row, the limit/truncation flag, and that an unauthenticated caller is not served a window.
"""
from __future__ import annotations

import http.cookiejar
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BASE = "http://127.0.0.1:4191"
NAVIGATOR = "/api/p6/issue-navigator"
SEED_PROJECT = "preview-rps-01"
stamp = datetime.now(timezone.utc).strftime("%H%M%S")
extra_project = f"WITNESS-NAV-{stamp}"
issues = {
    "linked": f"NAV-S-LINKED-{stamp}",
    "done": f"NAV-S-DONE-{stamp}",
    "foreign": f"NAV-S-OTHER-{stamp}",
}

checks: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    checks.append((name, bool(condition), detail))
    print(f"{'PASS' if condition else 'FAIL'} {name}" + (f" :: {detail}" if detail else ""), flush=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return None


jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), NoRedirect)
bare = urllib.request.build_opener(NoRedirect)


def call(path: str, *, method: str = "GET", form: dict[str, str] | None = None, payload: dict | None = None,
         anonymous: bool = False):
    data = None
    headers = {}
    if form is not None:
        data = urllib.parse.urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    transport = bare if anonymous else opener
    try:
        with transport.open(request, timeout=30) as response:
            body = response.read().decode("utf-8")
            return response.status, (json.loads(body) if body.startswith("{") else body)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        return exc.code, (json.loads(body) if body.startswith("{") else body)



def issue_payload(issue_id: str, **overrides) -> dict:
    payload = {
        "contract_version": "p6-issue-api.v1",
        "issue_id": issue_id,
        "title": f"Served witness issue {issue_id}",
        "description": "Stored over HTTP by the ISSUE-002 served witness.",
        "issue_type": "schedule",
        "status": "open",
        "priority": "normal",
        "owner": "Served Witness Owner",
        "responsible_manager": None,
        "date_identified": "2026-11-01",
        "due_date": "2026-11-20",
        "wbs_id": None,
        "activity_id": None,
        "document_refs": [],
        "resolution_note": None,
    }
    payload.update(overrides)
    return payload


def main() -> int:
    print(f"ISSUE-002 served HTTP witness against {BASE} at {datetime.now(timezone.utc).isoformat()}", flush=True)
    status, health = call("/preview/health")
    check("preview answers /preview/health", status == 200, f"status={status}")

    status, anonymous = call(NAVIGATOR, anonymous=True)
    check(
        "an unauthenticated scan is not served a window",
        status != 200,
        f"status={status} body={json.dumps(anonymous)[:120]}",
    )

    status, _body = call("/preview/login", method="POST", form={"role": "admin", "next": "/app"})
    check("project administrator logs in", status == 303, f"status={status}")
    check("login sets the session cookie", any(c.name for c in jar), json.dumps([c.name for c in jar]))

    status, listed = call("/api/projects")
    project_ids = [project["project_id"] for project in listed.get("projects", [])]
    check("the session lists its own projects", status == 200 and SEED_PROJECT in project_ids, ",".join(project_ids[:8]))

    status, created = call("/api/projects", method="POST", payload={
        "project_id": extra_project,
        "name": "Served Witness Second Project",
        "description": "Second project so one navigator read spans two.",
        "start_date": "2026-11-01",
        "date_system": "gregorian",
    })
    check("the second project is created over HTTP", status == 201, f"status={status} body={json.dumps(created)[:140]}")

    writes = [
        (f"/api/projects/{SEED_PROJECT}/p6/issues", issue_payload(issues["linked"], issue_type="quality", priority="high", owner="Served Witness Owner A", activity_id="A100", wbs_id="WBS-1")),
        (f"/api/projects/{SEED_PROJECT}/p6/issues", issue_payload(issues["done"], issue_type="cost", status="resolved", priority="low", owner="Served Witness Owner B", resolution_note="Issued drawing revision C on site.")),
        (f"/api/projects/{extra_project}/p6/issues", issue_payload(issues["foreign"], issue_type="scope", status="in_progress", priority="critical", owner="Served Witness Owner C", due_date=None)),
    ]
    for path, payload in writes:
        status, body = call(path, method="POST", payload=payload)
        check(f"issue {payload['issue_id']} stores over HTTP", status == 200, f"status={status} body={json.dumps(body)[:140]}")

    status, default = call(NAVIGATOR)
    keys = [(row["scope"]["project_id"], row["issue"]["issue_id"], row["issue"]["status"]) for row in default.get("issues", [])]
    check("the navigator read answers 200", status == 200, f"status={status}")
    check("the read carries its own contract", default.get("contract_version") == "p6-issue-navigator.v1"
          and default.get("kind") == "p6_issue_navigator", json.dumps({k: default.get(k) for k in ("contract_version", "kind", "state")}))
    check("one read lists both projects", sorted({project for project, _issue, _status in keys}) == sorted([SEED_PROJECT, extra_project])
          or set(project for project, _issue, _status in keys) >= {SEED_PROJECT, extra_project},
          json.dumps(keys[:6]))
    check("the aggregated rows order by project then issue id", keys == sorted(keys, key=lambda row: (row[0], row[1])), json.dumps(keys[:6]))
    check("the default scan is the open vocabulary only",
          all(status_value in {"open", "in_progress"} for _project, _issue, status_value in keys)
          and issues["done"] not in [issue for _project, issue, _status in keys], json.dumps(keys[:6]))
    listed_count = len([project for project in project_ids]) + 1
    check("the scan covers every project the session lists", default.get("scanned_projects") == listed_count,
          f"scanned={default.get('scanned_projects')} listed_after_create={listed_count}")
    check("nothing was skipped for a reader that can open them all", default.get("skipped") == [], json.dumps(default.get("skipped")))
    # The preview runtime seeds reference projects of its own, so the counts are proven against the
    # rows this read returned rather than against a fixture of the witness's making.
    row_projects = [project for project, _issue, _status in keys]
    tally = {project: row_projects.count(project) for project in sorted(set(row_projects))}
    counts = {entry["project_id"]: entry["count"] for entry in default.get("listed_by_project", [])}
    check("the per-project counts match the rows they describe", counts == tally
          and counts.get(extra_project) == 1 and counts.get(SEED_PROJECT, 0) >= 1,
          f"listed_by_project={json.dumps(default.get('listed_by_project'))} tally={json.dumps(tally)}")

    status, every = call(f"{NAVIGATOR}?state=all")
    every_keys = [row["issue"]["issue_id"] for row in every.get("issues", [])]
    check("state=all reveals the resolved record", status == 200 and issues["done"] in every_keys, f"status={status} n={len(every_keys)}")
    check("state=all reports itself back", every.get("state") == "all", json.dumps(every.get("state")))

    status, narrowed = call(f"{NAVIGATOR}?state=all&status=resolved")
    narrowed_rows = [(row["issue"]["issue_id"], row["issue"]["status"]) for row in narrowed.get("issues", [])]
    check("one status filter narrows the aggregate to that status", status == 200
          and bool(narrowed_rows)
          and all(value == "resolved" for _row_id, value in narrowed_rows)
          and issues["done"] in [row_id for row_id, _value in narrowed_rows],
          f"status={status} rows={json.dumps(narrowed_rows[:6])}")

    status, searched = call(f"{NAVIGATOR}?search={urllib.parse.quote('Served Witness Owner C')}")
    check("the owner column is searchable across projects", status == 200
          and [row["issue"]["issue_id"] for row in searched.get("issues", [])] == [issues["foreign"]],
          f"status={status} rows={json.dumps([row['issue']['issue_id'] for row in searched.get('issues', [])])}")

    status, scoped = call(f"{NAVIGATOR}?project={extra_project}")
    check("a named project scopes the scan", status == 200 and scoped.get("scanned_projects") == 1
          and all(row["scope"]["project_id"] == extra_project for row in scoped.get("issues", [])),
          f"status={status} scanned={scoped.get('scanned_projects')}")

    status, refused = call(f"{NAVIGATOR}?project=NAVIGATOR-NOT-A-PROJECT")
    check("an unlisted project answers as its own skip row", status == 200 and refused.get("scanned_projects") == 0
          and refused.get("skipped") == [{"project_id": "NAVIGATOR-NOT-A-PROJECT", "error": "PROJECT_NOT_VISIBLE"}]
          and refused.get("issues") == [], f"status={status} body={json.dumps(refused)[:200]}")

    for name, query, code in (
        ("status", "status=done", "INVALID_STATUS_FILTER"),
        ("state", "state=bogus", "INVALID_STATE_FILTER"),
        ("priority", "priority=urgent", "INVALID_PRIORITY_FILTER"),
        ("issue_type", "issue_type=procurement", "INVALID_ISSUE_TYPE_FILTER"),
    ):
        status, body = call(f"{NAVIGATOR}?{query}")
        check(f"an out-of-vocabulary {name} is refused as {code}", status == 400 and body.get("code") == code,
              f"status={status} code={body.get('code') if isinstance(body, dict) else str(body)[:80]}")

    # ``limit`` is a display bound, not a vocabulary: a value the client cannot mean falls back to the
    # aggregated-read default and an oversized one is clamped, so the window is never refused for it.
    status, fell_back = call(f"{NAVIGATOR}?limit=0")
    check("a meaningless limit falls back to the display bound", status == 200
          and fell_back.get("limit") == 200 and fell_back.get("truncated") is False,
          f"status={status} limit={fell_back.get('limit')} truncated={fell_back.get('truncated')}")
    status, clamped = call(f"{NAVIGATOR}?limit=99999")
    check("a limit above the cap is clamped rather than refused", status == 200 and clamped.get("limit") == 1000,
          f"status={status} limit={clamped.get('limit')}")

    status, cut = call(f"{NAVIGATOR}?state=all&limit=1")
    check("the limit cuts after ordering and says so", status == 200 and len(cut.get("issues", [])) == 1
          and cut.get("truncated") is True and cut.get("limit") == 1,
          f"status={status} n={len(cut.get('issues', []))} truncated={cut.get('truncated')} limit={cut.get('limit')}")

    status, full = call(f"{NAVIGATOR}?state=all&limit=50")
    check("a limit above the row count does not claim truncation", status == 200 and full.get("truncated") is False,
          f"status={status} n={len(full.get('issues', []))} truncated={full.get('truncated')}")

    status, body = call(f"{NAVIGATOR}/extra")
    check("a path under the navigator is not silently matched", status in (400, 404), f"status={status} body={json.dumps(body)[:120]}")

    failed = [name for name, ok, _detail in checks if not ok]
    print(f"\nSERVED_WITNESS_SUMMARY checks={len(checks)} passed={len(checks) - len(failed)} failed={len(failed)}", flush=True)
    for name in failed:
        print(f"  FAILED {name}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
