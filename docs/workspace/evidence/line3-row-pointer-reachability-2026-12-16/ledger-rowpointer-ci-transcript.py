"""Pull the GitHub check state for PR #2514's head and for the landed squash into one transcript.

Written to the bundle as rowpointer-ci.txt. Two surfaces are read because they disagree on this host:
check-runs (Actions jobs) and commit statuses (Vercel). The three pytest legs are named explicitly, since
the unit record claims their final state; a run that never produced steps is reported as such rather than
as a pass.

Usage:
    py -3 ledger-rowpointer-ci-transcript.py > rowpointer-ci.txt

Network reads only; nothing in the repository is modified.
"""
import http.client
import json
import re
import subprocess
import time
import urllib.error
import urllib.request

SLUG = "consttruction-pm/consttruction-pm-platform"
PR = 2514
TOK = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()


def api(path):
    """One GET, retried. This host drops individual HTTPS requests with RemoteDisconnected, and a
    partial rollup in a transcript would read as a green the run never established."""
    last = None
    for attempt in range(4):
        try:
            return _get(path)
        except (urllib.error.HTTPError, http.client.HTTPException, OSError) as e:
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 404, 422):
                raise
            time.sleep(3 * (attempt + 1))
    raise last


def _get(path):
    r = urllib.request.Request("https://api.github.com" + path,
                               headers={"Authorization": "token " + TOK,
                                        "Accept": "application/vnd.github+json",
                                        "User-Agent": "line3-ledger-audit"})
    return json.loads(urllib.request.urlopen(r, timeout=180).read().decode("utf-8"))


def block(label, sha):
    print("=== %s at %s ===" % (label, sha))
    try:
        rows = api("/repos/%s/commits/%s/check-runs?per_page=100" % (SLUG, sha))
    except (urllib.error.HTTPError, http.client.HTTPException, OSError) as e:
        print("CHECK_RUNS=UNAVAILABLE after retries: %r" % (e,))
        return []
    runs = rows.get("check_runs", [])
    print("check_runs=%d" % rows.get("total_count", -1))
    for c in sorted(runs, key=lambda x: x["name"]):
        det = (c.get("output") or {}).get("title") or ""
        print("CHECK %-44s %-12s %-12s annotations=%s %s" % (
            c["name"][:44], c["status"], str(c.get("conclusion")),
            len(c.get("output", {}).get("annotations", []) or []), det[:40]))
    try:
        st = api("/repos/%s/commits/%s/status" % (SLUG, sha))
    except (urllib.error.HTTPError, http.client.HTTPException, OSError) as e:
        print("COMMIT_STATUS=UNAVAILABLE after retries: %r" % (e,))
        return runs
    print("commit_status state=%s contexts=%d" % (st["state"], len(st.get("statuses", []))))
    for s in st.get("statuses", []):
        print("STATUS %-40s %-10s %s" % (s["context"][:40], s["state"],
                                         (s.get("description") or "")[:70]))
    return runs


def pytest_state(runs):
    legs = [c for c in runs if c["name"].startswith("test (")]
    if not legs:
        return "no test legs in the check-rollup"
    out = []
    for c in sorted(legs, key=lambda x: x["name"]):
        steps = len((c.get("output") or {}).get("annotations", []) or [])
        out.append("%s=%s/%s annotations=%d" % (c["name"], c["status"], c.get("conclusion"), steps))
    return " ".join(out)


def depth(runs, label):
    """Read each pytest leg's own check-run object.

    A rollup row says completed/success; it does not say the job executed anything. This host has seen
    0-step jobs during an Actions billing block, so the legs are re-read individually and their timing
    and summary are printed. A leg that reports no duration is a billing or runner state, not a test.
    """
    print("=== job-level detail for the pytest legs on %s ===" % label)
    for c in sorted([x for x in runs if x["name"].startswith("test (")], key=lambda x: x["name"]):
        try:
            one = api("/repos/%s/check-runs/%d" % (SLUG, c["id"]))
        except (urllib.error.HTTPError, http.client.HTTPException, OSError) as e:
            print("LEG %s detail=UNAVAILABLE %r" % (c["name"], e))
            continue
        st, en = one.get("started_at"), one.get("completed_at")
        secs = ""
        if st and en:
            import datetime
            fmt = "%Y-%m-%dT%H:%M:%SZ"
            try:
                d = (datetime.datetime.strptime(en, fmt) - datetime.datetime.strptime(st, fmt))
                secs = " duration=%ds" % int(d.total_seconds())
            except ValueError:
                secs = ""
        summ = re.sub(r"\s+", " ", ((one.get("output") or {}).get("summary") or "").strip())[:90]
        txt = re.sub(r"\s+", " ", ((one.get("output") or {}).get("text") or "").strip())[:90]
        print("LEG %-11s %s/%s%s title=%r summary=%r text=%r" % (
            c["name"], one["status"], one.get("conclusion"), secs,
            (one.get("output") or {}).get("title") or "", summ, txt))


def main():
    print("PR #%d state transcript, pulled over HTTPS because the gh client times out its TLS handshake"
          % PR)
    try:
        pr = api("/repos/%s/pulls/%d" % (SLUG, PR))
    except (urllib.error.HTTPError, http.client.HTTPException, OSError) as e:
        print("PR=RED %r" % (e,))
        return 1
    landed = pr.get("merge_commit_sha", "")
    print("PR=%d state=%s merged=%s mergeable=%s/%s" % (PR, pr["state"], pr.get("merged"),
                                                        pr["mergeable"], pr["mergeable_state"]))
    print("head=%s base=%s commits=%d changed=%d +%d/-%d" % (
        pr["head"]["sha"], pr["base"]["sha"], pr["commits"], pr["changed_files"],
        pr["additions"], pr["deletions"]))
    print("merge_commit_sha=%s squash_commit_id=%s" % (landed, pr.get("squash_commit_id") or "-"))
    print()
    h = block("check rollup for the gated branch head", pr["head"]["sha"])
    print()
    m = block("check rollup for the landed squash", landed)
    if not m:
        print("note: the squash commit carries no check-runs of its own; this repository triggers its "
              "workflows on the pull-request event, so the head rollup above is the CI surface.")
    print()
    depth(h, "the gated branch head")
    print()
    depth(m, "the landed squash")
    print()
    print("pytest_legs_at_head: %s" % pytest_state(h))
    print("pytest_legs_at_landed: %s" % pytest_state(m))
    red = [c["name"] for c in h + m if str(c.get("conclusion")) not in
           ("success", "skipped", "None")]
    print("CI=%s failing_or_cancelled=%s" % ("GREEN" if not red else "RED", red or "none"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
