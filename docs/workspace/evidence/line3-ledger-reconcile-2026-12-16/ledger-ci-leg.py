#!/usr/bin/env python3
"""CI leg census for the ledger reconcile PR, attributed to its own head sha.

Read-only: every subprocess call is a gh GET (git rev-parse, gh api repos/...,
gh pr view/checks) plus one unauthenticated HTTP GET of the preview hostname.
Nothing here writes to the repository, to GitHub, or to the deployment.

Usage:  py -3 ledger-ci-leg.py [out-path]

It answers three questions the audit's environment section had been answering
from other units' older transcripts:
  1. do hosted Actions jobs on this head actually run steps, and did they pass?
  2. is mergeStateStatus UNSTABLE a conflict or just a pending check?
  3. does a deployed Preview exist for this head, and is it reachable without
     authentication?
"""
import base64
import collections
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.request

REPO = "consttruction-pm/consttruction-pm-platform"
PR = "2492"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "ledger-ci-leg.txt")


def run(args):
    """Run a command, return (rc, stdout+stderr) as text. Never raises."""
    try:
        p = subprocess.run(args, shell=isinstance(args, str), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=240)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:  # noqa: BLE001 - a census must record the failure, not die on it
        return 900, "exception: %r" % (exc,)


def emit(lines, label, rc, body):
    lines.append("%s exit=%d" % (label, rc))
    for ln in body.rstrip("\n").splitlines():
        lines.append("  " + ln)
    lines.append("")


def main():
    lines = []
    _, head = run(["git", "rev-parse", "HEAD"])
    head = head.strip()
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    target = sys.argv[2] if len(sys.argv) > 2 else head
    lines.append("# CI leg census for PR #%s, attributed to the sha it measured: %s" % (PR, target))
    lines.append("# clone head at run time=%s" % head)
    lines.append("# taken_at=%s (UTC)  instrument=ledger-ci-leg.py  usage: py -3 ledger-ci-leg.py [out] [sha]" % now.strip())
    lines.append("# read-only: gh GETs + one unauthenticated GET of the preview host")
    lines.append("")

    rc, body = run(["gh", "pr", "view", PR, "--json", "mergeable,mergeStateStatus,state,headRefOid"])
    emit(lines, "gh pr view %s --json mergeable,mergeStateStatus,state,headRefOid" % PR, rc, body)

    rc, body = run(["gh", "pr", "checks", PR, "--json", "name,bucket,state,link"])
    checks = []
    if rc == 0:
        try:
            checks = json.loads(body)
        except Exception as exc:  # noqa: BLE001
            lines.append("checks_parse_error %r" % (exc,))
    hist = collections.Counter(c.get("bucket") for c in checks)
    lines.append("checks=%d %s" % (len(checks), " ".join("%s=%d" % (k, v) for k, v in hist.most_common())))
    for c in checks:
        lines.append("  %-30s %-10s %-12s %s" % ((c.get("name") or "?")[:30], c.get("bucket"), c.get("state"), c.get("link") or ""))
    lines.append("")

    run_ids = set()
    rc, body = run(["gh", "api", "repos/%s/commits/%s/check-runs?per_page=50" % (REPO, target)])
    lines.append("=== check-runs attached to %s (per-sha attribution) ===" % target[:9])
    if rc == 0:
        try:
            for cr in json.loads(body).get("check_runs", []):
                lines.append("  %-30s status=%-12s conclusion=%-10s %s"
                             % ((cr.get("name") or "?")[:30], cr.get("status"), cr.get("conclusion"),
                                cr.get("html_url") or cr.get("details_url") or ""))
                for rid in re.findall(r"actions/runs/(\d+)", (cr.get("html_url") or "") + (cr.get("details_url") or "")):
                    run_ids.add(rid)
        except Exception as exc:  # noqa: BLE001
            lines.append("  checkruns_parse_error %r" % (exc,))
    else:
        lines.append("  checkruns_fetch_failed: %s" % body.strip()[:300])
        run_ids = {m for c in checks for m in re.findall(r"actions/runs/(\d+)", c.get("link") or "")}
    lines.append("")
    run_ids = sorted(run_ids | {m for c in checks for m in re.findall(r"actions/runs/(\d+)", c.get("link") or "")})
    lines.append("=== runs this head triggered: job status and STEP COUNTS ===")
    for rid in run_ids:
        rc, body = run(["gh", "api", "repos/%s/actions/runs/%s" % (REPO, rid)])
        if rc == 0:
            try:
                r = json.loads(body)
                lines.append("RUN %s name=%s head=%s event=%s status=%s conclusion=%s attempt=%s created=%s"
                             % (rid, r.get("name"), r.get("head_sha"), r.get("event"), r.get("status"),
                                r.get("conclusion"), r.get("run_attempt"), r.get("created_at")))
            except Exception as exc:  # noqa: BLE001
                lines.append("RUN %s parse_error %r" % (rid, exc))
        else:
            lines.append("RUN %s run_fetch_failed:\n  %s" % (rid, body.strip()[:400]))
        rc, body = run(["gh", "api", "repos/%s/actions/runs/%s/jobs" % (REPO, rid)])
        if rc == 0:
            try:
                for j in json.loads(body).get("jobs", []):
                    steps = j.get("steps") or []
                    lines.append("  job=%-30s status=%-12s conclusion=%-10s steps=%d %s"
                                 % ((j.get("name") or "?")[:30], j.get("status"), j.get("conclusion"),
                                    len(steps), j.get("html_url") or ""))
                    for s in steps:
                        lines.append("      step %-2d %-12s %-10s %s" % (s.get("number"), s.get("status"),
                                                                        s.get("conclusion"), s.get("name")))
            except Exception as exc:  # noqa: BLE001
                lines.append("  jobs_parse_error %r body=%s" % (exc, body.strip()[:300]))
        else:
            lines.append("  jobs_fetch_failed:\n  %s" % body.strip()[:400])
        lines.append("")

    lines.append("=== Vercel: what the bot actually reported for this head ===")
    rc, body = run(["gh", "pr", "view", PR, "--json", "comments"])
    preview_urls = []
    if rc == 0:
        try:
            comments = json.loads(body).get("comments", [])
        except Exception as exc:  # noqa: BLE001
            comments = []
            lines.append("comments_parse_error %r" % (exc,))
        for c in comments:
            b = c.get("body") or ""
            if c.get("author", {}).get("login") == "vercel" and b.startswith("[vc]:"):
                payload = b.split(":", 2)[2].strip()
                payload += "=" * ((4 - len(payload) % 4) % 4)
                try:
                    d = json.loads(base64.urlsafe_b64decode(payload).decode("utf-8", "replace"))
                except Exception as exc:  # noqa: BLE001
                    lines.append("  payload_decode_error %r" % (exc,))
                    continue
                for p in d.get("projects", []):
                    pu = p.get("previewUrl") or ""
                    if pu:
                        preview_urls.append(pu)
                    lines.append("  project=%s state=%s previewUrl=%s inspectUrl=%s"
                                 % (p.get("name"), p.get("state"), pu or "-", p.get("inspectUrl") or "-"))
            elif c.get("author", {}).get("login") == "vercel":
                first = b.strip().splitlines()[0] if b.strip() else ""
                lines.append("  comment @ %s: %s" % (c.get("createdAt"), first[:160]))
    else:
        lines.append("  comments_fetch_failed: %s" % body.strip()[:300])
    lines.append("")

    lines.append("=== is the preview reachable unauthenticated? (single GET, no writes) ===")
    for pu in preview_urls:
        url = pu if pu.startswith("http") else "https://" + pu + "/"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ledger-ci-leg/1.0"})
            with urllib.request.urlopen(req, timeout=45) as resp:  # noqa: S310 - fixed host from bot comment
                final = resp.geturl()
                code = resp.status
                ctype = resp.headers.get("content-type", "")
        except Exception as exc:  # noqa: BLE001
            final, code, ctype = "exception", repr(exc), ""
        landed_on_vercel_login = "vercel.com/login" in str(final) or "/sso-api" in str(final)
        lines.append("  url=%s http_code=%s final_url=%s content_type=%s" % (url, code, final, ctype))
        lines.append("  redirected_to_vercel_sso=%s" % landed_on_vercel_login)
    lines.append("")

    lines.append("=== repository-wide census, last 100 workflow runs of any branch ===")
    rc, body = run(["gh", "api", "repos/%s/actions/runs?per_page=100" % REPO])
    if rc == 0:
        try:
            rows = json.loads(body).get("workflow_runs", [])
            c2 = collections.Counter(str(r.get("conclusion")) for r in rows)
            lines.append("total=%d %s" % (len(rows), "  ".join("%s=%d" % (k, v) for k, v in c2.most_common())))
            per_name = collections.Counter((r.get("name"), str(r.get("conclusion"))) for r in rows)
            lines.append("by workflow (name, conclusion) -> count:")
            for (nm, cc), n in sorted(per_name.items()):
                lines.append("  %-34s %-10s %d" % ((nm or "?")[:34], cc, n))
        except Exception as exc:  # noqa: BLE001
            lines.append("  census_parse_error %r" % (exc,))
    else:
        lines.append("  census_fetch_failed: %s" % body.strip()[:300])
    lines.append("")

    text = "\n".join(lines) + "\n"
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
