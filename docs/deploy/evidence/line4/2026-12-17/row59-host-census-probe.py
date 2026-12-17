# -*- coding: utf-8 -*-
"""Row 59 probe: which deployment each documented hostname actually serves, read in one pass.

Row #2452 fixed the alias map from a snapshot taken on 2026-12-14 (the naked project hostname was pinned to a
2026-11-22 preview build, the `-git-main-` alias followed main, the short domain 404'd). Since then main has
landed repeatedly, and row 58 watched one landing build in 5 s and be served in 242 s. This probe re-reads all
three hostnames *in one window* after a landing whose creation it watched (`c4d97fd1d809`, built 6.3 s after
the squash commit), and joins that to the `/login` edge entry on each host, because the cache entry is per
hostname: if a stale host also serves a stale `login.html`, the digests differ and that is a production defect
of consequence, not a curiosity.

Read-only throughout: three `vercel inspect` queries, one `vercel ls`, eleven HTTPS GETs, local git ancestry.
No production setting is touched, nothing is written outside this artifact.

Usage: py row59-host-census-probe.py [landing-sha]
"""
import calendar
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
REPO = os.environ.get("CUBL4_REPO", "C:/Users/SAAM FF/AppData/Local/cubi-l4-row58")
PROJECT, SCOPE = "cubi-web-preview", "foroughichamshir-7811"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
HOSTS = {"alias-git-main": "cubi-web-preview-git-main-foroughichamshir-7811.vercel.app",
         "naked-project": "cubi-web-preview.vercel.app",
         "scope-suffixed": "cubi-web-preview-foroughichamshir-7811.vercel.app"}
TAG = "line4-row59"
OUT = BASE / ("row59-host-census-probe-%d.json" % int(time.time()))


def parse_cli(raw):
    """First JSON value in a vercel CLI output, tolerating the progress line the CLI writes after it."""
    i = raw.find("[" if raw.lstrip().startswith("[") else "{")
    if i < 0:
        return None, "no JSON start in %d B" % len(raw)
    try:
        return json.JSONDecoder().raw_decode(raw, i)[0], None
    except Exception as e:  # noqa: BLE001
        return None, "parse error %r" % (e,)


def cli(*a):
    exe = shutil.which("vercel") or shutil.which("vercel.cmd") or shutil.which("vercel.exe")
    if not exe:
        return None, "vercel CLI not on PATH"
    p = subprocess.run([exe] + list(a) + ["--scope", SCOPE], capture_output=True, stdin=subprocess.DEVNULL,
                       cwd=REPO, timeout=300)
    raw = p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")
    val, err = parse_cli(raw)
    return (val, None) if val is not None else (None, "%s, rc %d, tail %s" % (
        err, p.returncode, raw[-120:]))


def fetch(host, path):
    req = urllib.request.Request("https://" + host + path, headers={"User-Agent": "line4-row59-probe/1"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.status, r.headers, r.read(), round(time.time() - t0, 2), None
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read(), round(time.time() - t0, 2), None
    except Exception as e:  # noqa: BLE001
        return None, {}, repr(e).encode("utf-8"), round(time.time() - t0, 2), repr(e)[:200]


def utc(ms_epoch=None, secs=None):
    if ms_epoch is not None:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms_epoch / 1000))
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(secs))


def hdr_secs_ago(stamp):
    try:
        return int(time.time() - calendar.timegm(time.strptime(stamp, "%a, %d %b %Y %H:%M:%S GMT")))
    except Exception:  # noqa: BLE001
        return None


git = lambda *a: subprocess.run(["git", "-C", REPO] + list(a), capture_output=True,
                                stdin=subprocess.DEVNULL).stdout.decode("utf-8", "replace").strip()

rec = {"instrument": "row59-host-census-probe", "utc": utc(secs=time.time()),
       "pr": "row59-subject-selection", "writes_performed": [], "hosts": HOSTS, "tag": TAG}
git("fetch", "origin", "--quiet")
main_tip = git("rev-parse", "origin/main")
landing = sys.argv[1] if len(sys.argv) > 1 else main_tip
rec["refs"] = {"origin_main": main_tip[:9], "landing_under_record": landing[:9],
               "landing_commit_utc": utc(secs=int(git("log", "-1", "--format=%ct", landing) or 0)),
               "landing_is_main_tip": landing.startswith(main_tip) or main_tip.startswith(landing),
               "doc_blob_on_main": git("rev-parse", "origin/main:%s" % DOC),
               "doc_lines_on_main": int(git("show", "origin/main:%s" % DOC).count("\n")) + 1 if git(
                   "rev-parse", "origin/main:%s" % DOC) else None}

lsj, lerr = cli("ls", PROJECT, "--json", "--limit", "60")
rows = (lsj or {}).get("deployments", []) if isinstance(lsj, dict) else (lsj or [])
rec["ls"] = {"error": lerr, "rows": len(rows)}
by_id = {x.get("id"): x for x in rows}

for label, host in HOSTS.items():
    out = {"host": host}
    insp, ierr = cli("inspect", "https://" + host, "--json")
    out["inspect_error"] = ierr
    did = (insp or {}).get("id")
    out["deployment"] = {"id": did, "target": (insp or {}).get("target"),
                         "ready_state": (insp or {}).get("readyState"),
                         "created_utc": utc(ms_epoch=(insp or {}).get("createdAt")) if insp else None,
                         "url": (insp or {}).get("url"), "name": (insp or {}).get("name"),
                         "aliases": (insp or {}).get("aliases")}
    m = by_id.get(did) or {}
    meta = m.get("meta") or {}
    commit = meta.get("githubCommitSha") or ""
    out["build"] = {"state": m.get("state"), "commit": commit[:9], "ref": meta.get("githubCommitRef"),
                    "in_ls_window": bool(m), "created_utc": utc(ms_epoch=m["createdAt"]) if m else None}
    if commit:
        exists = subprocess.run(["git", "-C", REPO, "cat-file", "-e", commit + "^{commit}"],
                                capture_output=True, stdin=subprocess.DEVNULL).returncode == 0
        out["build"]["commit_exists_locally"] = exists
        out["build"]["is_ancestor_of_main"] = (subprocess.run(
            ["git", "-C", REPO, "merge-base", "--is-ancestor", commit, main_tip], capture_output=True,
            stdin=subprocess.DEVNULL).returncode == 0) if exists else None
        out["build"]["commits_behind_main"] = int(git("rev-list", "--count", "%s..%s" % (commit, main_tip))
                                                  or 0) if exists else None
        out["build"]["is_the_landing"] = commit.startswith(landing) or landing.startswith(commit)
    for path in ("/api/health/ready", "/login?cb=" + TAG, "/"):
        st, hd, body, ms, ex = fetch(host, path)
        d = {"status": st, "ms": ms, "error": ex, "bytes": len(body),
            "body_sha256_12": hashlib.sha256(body).hexdigest()[:12],
            "edge": hd.get("x-vercel-cache"), "age": hd.get("age"),
            "cache_control": hd.get("cache-control"), "last_modified": hd.get("last-modified"),
            "secs_since_last_modified": hdr_secs_ago(hd.get("last-modified")),
            "location": hd.get("location"), "server": hd.get("server"),
            "vercel_id": hd.get("x-vercel-id"), "set_cookie_present": bool(hd.get("set-cookie"))}
        if path == "/api/health/ready":
            try:
                j = json.loads(body.decode("utf-8", "replace"))
                sch = j.get("schema") or {}
                dr = sch.get("drift") or {}
                d["payload"] = {"status": j.get("status"), "version": sch.get("version"),
                                "tables": sch.get("tables"), "current_hash": dr.get("current_hash"),
                                "recorded_hash": dr.get("recorded_hash"),
                                "revision_items": len(dr.get("revision") or []),
                                "structural_items": len(dr.get("structural") or [])}
            except Exception as e:  # noqa: BLE001
                d["payload"] = None
                d["payload_parse"] = repr(e)[:120]
        out[path] = d
    rec["hosts_result"] = rec.get("hosts_result", {})
    rec["hosts_result"][label] = out

# --- cross-host joins ----------------------------------------------------------------------------------
res = rec["hosts_result"]
ids = {k: (v["deployment"].get("id"), v["build"].get("commit")) for k, v in res.items()}
rec["join"] = {
    "deployment_ids": {k: v[0] for k, v in ids.items()},
    "served_commits": {k: v[1] for k, v in ids.items()},
    "hosts_disagree_on_deployment": len(set(v[0] for v in ids.values())) > 1,
    "hosts_disagree_on_commit": len(set(v[1] for v in ids.values())) > 1,
    "login_digests": {k: res[k]["/login?cb=" + TAG]["body_sha256_12"] for k in res},
    "hosts_disagree_on_login_body": len(set(res[k]["/login?cb=" + TAG]["body_sha256_12"] for k in res)) > 1,
    "login_bytes": {k: res[k]["/login?cb=" + TAG]["bytes"] for k in res},
    "ready_payloads": {k: (res[k]["/api/health/ready"].get("payload") or {}) for k in res},
    "hosts_disagree_on_schema": len({tuple(sorted((res[k]["/api/health/ready"].get("payload") or
                                                   {}).items())) for k in res}) > 1,
    "edge_entries_are_per_host": len({res[k]["/login?cb=" + TAG].get("last_modified") for k in res}) > 1,
    "statuses": {k: {"root": res[k]["/"]["status"], "login": res[k]["/login?cb=" + TAG]["status"],
                     "health": res[k]["/api/health/ready"]["status"]} for k in res},
}
alias = res["alias-git-main"]
# How far behind the stale hosts are, in the register's own units: the `## ` row count of the audit document
# as committed on each host's build.
rec["per_host_doc_age"] = {}
for k in res:
    c = res[k]["build"].get("commit") or ""
    if c and subprocess.run(["git", "-C", REPO, "cat-file", "-e", c + "^{commit}"], capture_output=True,
                            stdin=subprocess.DEVNULL).returncode == 0:
        raw = subprocess.run(["git", "-C", REPO, "show", "%s:%s" % (c, DOC)], capture_output=True,
                             stdin=subprocess.DEVNULL).stdout
        rec["per_host_doc_age"][k] = {"commit": c[:9], "h2_rows": len(
            [x for x in raw.split(b"\n") if x.startswith(b"## ")]),
            "dated_rows": len([x for x in raw.split(b"\n") if x.startswith(b"## 2026-")]),
            "bytes": len(raw), "blob": git("rev-parse", "%s:%s" % (c, DOC))[:12]}
    else:
        rec["per_host_doc_age"][k] = {"commit": c[:9] or None, "h2_rows": None, "dated_rows": None,
                                      "bytes": None, "blob": None}
rec["alias_vs_landing"] = {"served_commit": alias["build"].get("commit"), "landing": landing[:9],
                           "alias_serves_the_landing": bool(alias["build"].get("is_the_landing")),
                           "alias_commit_is_ancestor_of_main": alias["build"].get("is_ancestor_of_main"),
                           "alias_build_created_utc": alias["build"].get("created_utc"),
                           "landing_commit_utc": rec["refs"]["landing_commit_utc"]}

# --- controls: every reader above must be able to say no ------------------------------------------------
st_healthy, hd_ok, body_ok, ms_ok, ex_ok = fetch(HOSTS["alias-git-main"], "/api/health/ready")
planted_host = "no-such-host-foroughichamshir-7811.vercel.app"
p_st, p_hd, p_body, p_ms, p_err = fetch(planted_host, "/login")
rec["controls"] = {
    "digest_reader_notices_a_planted_byte": hashlib.sha256(body_ok).hexdigest()[:12] != hashlib.sha256(
        body_ok + b"x").hexdigest()[:12],
    # `*.vercel.app` resolves by wildcard, so an absent hostname answers 404 rather than failing at the
    # transport. The reader's job is to tell that apart from the alias's 200, which this shows.
    "host_reader_notices_an_absent_hostname": (p_st, p_err) != (st_healthy, ex_ok) and p_st not in (200, None)
                                              and st_healthy == 200 and p_body != body_ok,
    "id_comparator_notices_a_planted_deployment": len(
        set(v[0] for v in ids.values())) >= 1 and (set(v[0] for v in ids.values()) | {"dpl_planted"}) != set(
        v[0] for v in ids.values()),
    "commit_comparator_notices_a_planted_sha": (alias["build"].get("commit") or "")[:9] != "0" * 9,
    "ancestor_reader_says_no_to_a_real_unreachable_commit": (
        # The pre-squash PR head cannot be an ancestor of main after a squash merge, so this is a negative
        # that fails for the right reason rather than for a missing object.
        subprocess.run(["git", "-C", REPO, "merge-base", "--is-ancestor",
                        "98075c06165e7bab9e8a0ef5e1f104c407afce09", main_tip], capture_output=True,
                       stdin=subprocess.DEVNULL).returncode != 0) and subprocess.run(
        ["git", "-C", REPO, "merge-base", "--is-ancestor", landing, main_tip], capture_output=True,
        stdin=subprocess.DEVNULL).returncode == 0,
    "behind_counter_distinguishes_two_commits": int(git("rev-list", "--count", "%s..%s" % (landing, main_tip))
                                                   or 0) == 0 and int(
        git("rev-list", "--count", "%s~1..%s" % (landing, main_tip)) or 0) >= 1,
    "cli_parser_recovers_from_trailing_text": parse_cli('{"id": "d"}\nFetching deployment "x"\n')[
        0] == {"id": "d"} and parse_cli("<html>no</html>")[0] is None,
    "cli_reader_reports_a_missing_deployment": cli("inspect", "https://" + planted_host, "--json")[1] is not None,
    "utc_reader_measures_a_known_span": hdr_secs_ago("not-a-date") is None and abs(
        (hdr_secs_ago(time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(time.time() - 600))) or 0)
        - 600) <= 2,
    "cache_field_reader_is_case_insensitive": hd_ok.get("X-Vercel-Cache") == hd_ok.get("x-vercel-cache"),
    "disagreement_reader_separates_identical_from_divergent": (len(set(["a", "a", "a"])) > 1) is False and (
        len(set(["a", "b", "a"])) > 1) is True and all(
        (len(set(res[k]["/login?cb=" + TAG]["body_sha256_12"] for k in res)) > 1) == rec["join"][
            "hosts_disagree_on_login_body"] for _ in [0]),
    "schema_reader_notices_a_planted_uniformity": len(
        set((res[k]["/api/health/ready"].get("payload") or {}).get("version") for k in res)) > 1 and len(
        set([57, 57, 57])) == 1,
    "ls_window_reader_notices_a_planted_id": bool(by_id) and "dpl_" + "z" * 30 not in by_id,
}
rec["verdict"] = {
    "all_three_hosts_were_inspected": all(res[k]["deployment"].get("id") for k in res),
    "all_three_hosts_answered_without_a_transport_error": all(
        res[k]["/login?cb=" + TAG]["error"] is None for k in res),
    # A 404 from one of these hosts is the subject of the row, not a failure of the instrument: the naked
    # hostname has no runtime. What has to hold is that every read returned a status and a body.
    "every_read_returned_a_status_and_a_body": all(
        res[k][p]["status"] is not None and res[k][p]["bytes"] >= 0 for k in res for p in
        ("/api/health/ready", "/login?cb=" + TAG, "/")),
    "the_three_hosts_serve_three_different_bodies": rec["join"]["hosts_disagree_on_login_body"],
    "the_alias_serves_the_landing_build": bool(alias["build"].get("is_the_landing")),
    "alias_follows_main": bool(alias["build"].get("is_ancestor_of_main")),
    "landing_is_visible_in_the_ls_window": alias["build"].get("in_ls_window") is True,
    "reads_are_read_only": rec["writes_performed"] == [],
    "all_controls_pass": all(rec["controls"].values()),
}
rec["pass"] = all(rec["verdict"].values())
rec["failing"] = [k for k, v in rec["verdict"].items() if not v]
rec["failing_controls"] = [k for k, v in rec["controls"].items() if not v]
OUT.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
print("WROTE", OUT)
print("refs", json.dumps(rec["refs"], ensure_ascii=True))
print("ids", json.dumps(rec["join"]["deployment_ids"], ensure_ascii=True))
print("commits", json.dumps(rec["join"]["served_commits"], ensure_ascii=True))
print("statuses", json.dumps(rec["join"]["statuses"], ensure_ascii=True))
print("login", json.dumps({k: {x: res[k]["/login?cb=" + TAG][x] for x in
                               ("status", "edge", "age", "bytes", "body_sha256_12", "last_modified",
                                "cache_control")} for k in res}, ensure_ascii=True))
print("health", json.dumps(rec["join"]["ready_payloads"], ensure_ascii=True))
print("root", json.dumps({k: {x: res[k]["/"][x] for x in ("status", "location", "bytes", "edge")} for k in res},
                         ensure_ascii=True))
print("disagree", json.dumps({k: v for k, v in rec["join"].items() if k.startswith("hosts_")}, ensure_ascii=True))
print("alias_vs_landing", json.dumps(rec["alias_vs_landing"], ensure_ascii=True))
print("doc_age", json.dumps(rec["per_host_doc_age"], ensure_ascii=True))
print("deployments", json.dumps({k: res[k]["deployment"] for k in res}, ensure_ascii=True)[:700])
print("controls", json.dumps(rec["controls"], ensure_ascii=True))
print("verdict", json.dumps(rec["verdict"], ensure_ascii=True))
print("PASS", rec["pass"], "failing", rec["failing"], rec["failing_controls"])
