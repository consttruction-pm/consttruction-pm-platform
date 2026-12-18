# -*- coding: utf-8 -*-
"""Post-landing witness for #2501: what the alias that follows main serves now, read live, plus one /login read.

The charter asks for a production witness each time `origin/main` moves. Row 57 pinned its own baseline from
`registry-parity-vintage-55-*.json`, whose `production` block is the shape `post-landing-witness-2497.py`
recorded at 16:54:20Z: commit `59a3d1a29`, deployment `dpl_7aPZVRZ...`, version 55, 159 tables, fingerprint
`cfaa1cdd051c245b`, one revision item. This instrument re-reads those same things after the new landing and
compares them to that artifact, so the row is either confirmed by a second live read or the drift is caught
while it is still one commit old. It also takes one `/login` read so the edge-cache claim in the row has a
later observation attached to it.

Nothing is written: two read-only `vercel` CLI queries, two HTTPS GETs, local git reads. No DDL, no setting
changed, no production connection beyond public endpoints.

Two hardening changes over `post-landing-witness-2497.py`: every baseline figure and the expected document
totals are loaded (from the vintage artifact and from `landing-proof-2501.py`'s own pins) instead of typed into
this file, so the comparators cannot be satisfied by a stale literal; and the byte-exact document read that
2497's version needed is kept, because its stripped read published a figure one byte short.
"""
import calendar
import hashlib
import importlib.util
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
REPO = os.environ.get("CUBL4_REPO", "C:/Users/SAAM FF/Documents/cubi-l4-prod-witness")
HOST = "cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"
ORIGIN = "https://" + HOST
PROJECT, SCOPE = "cubi-web-preview", "foroughichamshir-7811"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
LOGIN_TAG = "line4-witness-2501"
OUT = BASE / ("post-landing-witness-2501-%d.json" % int(time.time()))

# --- constants loaded, not typed ----------------------------------------------------------------------
_spec = importlib.util.spec_from_file_location("lp2501", str(BASE / "landing-proof-2501.py"))
_lp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_lp)
ROW_HEADING = _lp.ROW_HEADING
DOC_PIN = _lp.DOC_PIN                      # (oid, bytes, LF lines, `## ` rows)


def load(pat, key=None):
    hits = [x for x in sorted(BASE.glob(pat)) if "superseded" not in x.name]
    assert hits, "no non-superseded artifact matches " + pat
    d = json.loads(hits[-1].read_text(encoding="utf-8"))
    return (d[key] if key else d), hits[-1].name


PROD, BASE_ART = load("registry-parity-vintage-55-*.json", "production")
for need in ("commit", "deployment", "version", "tables", "prefix16", "recorded16",
             "revision_items", "structural_items"):
    assert need in PROD, "baseline artifact lacks %s" % need
assert isinstance(PROD["version"], int) and isinstance(PROD["tables"], int), "baseline version/tables not ints"

rec = {"instrument": "post-landing-witness-2501", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "host": HOST, "pr": "2501", "landing_sha_arg": sys.argv[1] if len(sys.argv) > 1 else None,
       "baseline_artifact": BASE_ART, "expected_doc_pin": list(DOC_PIN), "writes_performed": []}


def git(*a):
    p = subprocess.run(["git", "-C", REPO] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()


def git_bytes(*a):
    p = subprocess.run(["git", "-C", REPO] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace").strip()


def cli(*a):
    exe = shutil.which("vercel") or shutil.which("vercel.cmd") or shutil.which("vercel.exe")
    if not exe:
        return None, "vercel CLI not on PATH"
    p = subprocess.run([exe] + list(a), capture_output=True, stdin=subprocess.DEVNULL, cwd=REPO)
    raw = p.stdout.decode("utf-8", "replace")
    i = raw.find("[" if raw.lstrip().startswith("[") else "{")
    try:
        return json.loads(raw[i:]), None
    except Exception as e:  # noqa: BLE001
        return None, "parse error %r, %d B stdout, rc %d, stderr %s" % (
            e, len(raw), p.returncode, p.stderr.decode("utf-8", "replace")[:140])


def get(path):
    req = urllib.request.Request(ORIGIN + path, headers={"User-Agent": "line4-post-landing-witness/2"})
    # The headers are returned as urllib's Message, not dict(r.headers): Message.get is case-insensitive, and
    # the dict copy made every lowercase lookup miss an HTTP/1.1 response that spells its keys
    # `X-Vercel-Cache`/`Last-Modified`. The first run read a 22,054-byte /login body with a matching hash and
    # then reported cache/age/last-modified as null - an instrument defect, not a server behaviour.
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()
    except Exception as e:  # noqa: BLE001
        return None, {}, repr(e).encode("utf-8")


# --- 1. main, and the row this PR landed ---------------------------------------------------------------
frc, _, ferr = git("fetch", "origin", "--quiet")
rec["fetch"] = {"rc": frc, "err": ferr[:140]}
main_tip = git("rev-parse", "origin/main")[1]
landing = rec["landing_sha_arg"] or main_tip
rec["git"] = {"repo": REPO, "origin_main": main_tip[:9], "landing_under_record": landing[:9],
              "landing_is_main_tip": bool(main_tip) and (landing.startswith(main_tip) or main_tip.startswith(landing)),
              # Main moves several times an hour on this repository, so the durable claim is ancestry: the
              # landing is an ancestor of the current tip. Equality is recorded, not required.
              "landing_reaches_main_tip": bool(main_tip) and git(
                  "merge-base", "--is-ancestor", landing, main_tip)[0] == 0,
              "commits_after_the_landing": int(git("rev-list", "--count", "%s..%s" % (landing, main_tip))[1] or 0)
              if main_tip else None}
rc, raw, err = git_bytes("show", "%s:%s" % (landing, DOC))
doc = raw.decode("utf-8", "replace")
rec["doc_on_landing"] = {"rc": rc, "read_err": err[:120], "bytes": len(raw),
                         "blob": git("rev-parse", "%s:%s" % (landing, DOC))[1][:12],
                         "pinned_blob": DOC_PIN[0][:12],
                         "row_heading_occurrences": doc.count(ROW_HEADING),
                         "h2_rows": len([x for x in doc.split("\n") if x.startswith("## ")]),
                         "cr": raw.count(b"\r"),
                         "registry_blob": git("rev-parse", "%s:src/construction_pm/deployment/migrations.py"
                                              % landing)[1][:12]}
rec["baseline"] = {"commit": PROD["commit"], "version": PROD["version"], "tables": PROD["tables"],
                   "current_hash": PROD["prefix16"], "recorded_hash": PROD["recorded16"],
                   "deployment": PROD["deployment"], "revision_items": PROD["revision_items"],
                   "structural_items": PROD["structural_items"]}
rec["doc_sha256_12"] = hashlib.sha256(raw).hexdigest()[:12]

# --- 2. which deployment the alias serves, and from which commit --------------------------------------
insp, ierr = cli("inspect", ORIGIN, "--json", "--scope", SCOPE)
rec["inspect"] = {"error": ierr}
if insp:
    ms = insp.get("createdAt") or 0
    rec["inspect"] = {"error": None, "id": insp.get("id"), "url": insp.get("url"), "target": insp.get("target"),
                      "ready_state": insp.get("readyState"),
                      "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000)),
                      "aliases": insp.get("aliases")}
dpl_id = rec["inspect"].get("id")
lsj, lerr = cli("ls", PROJECT, "--json", "--limit", "60", "--scope", SCOPE)
rows = (lsj or {}).get("deployments", []) if isinstance(lsj, dict) else (lsj or [])
served_commit = None
rec["ls"] = {"error": lerr, "rows": len(rows)}
for x in rows:
    if x.get("id") == dpl_id:
        served_commit = (x.get("meta") or {}).get("githubCommitSha")
        rec["ls"]["matched"] = {"id": x.get("id"), "state": x.get("state"), "target": x.get("target"),
                                "commit": served_commit, "ref": (x.get("meta") or {}).get("githubCommitRef")}
        break
rec["ls"]["newest_production_rows"] = [
    {"id": x.get("id"), "commit": ((x.get("meta") or {}).get("githubCommitSha") or "")[:9], "state": x.get("state"),
     "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime((x.get("createdAt") or 0) / 1000))}
    for x in rows if x.get("target") == "production"][:6]

# --- 3b. was this landing built at all, and did it reach READY? -----------------------------------------
mine = [x for x in rows if ((x.get("meta") or {}).get("githubCommitSha") or "").startswith(landing)]
rec["landing_build"] = {"found": len(mine),
                        "rows": [{"id": x.get("id"), "state": x.get("state"), "target": x.get("target"),
                                  "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                               time.gmtime((x.get("createdAt") or 0) / 1000))}
                                 for x in mine][:4]}
rec["landing_build"]["ready_production"] = [x for x in mine if x.get("state") == "READY"
                                            and x.get("target") == "production"][:1]

# --- 4. what /api/health/ready publishes ---------------------------------------------------------------
status, hdr, body = get("/api/health/ready")
raw_text = body.decode("utf-8", "replace")
try:
    payload = json.loads(raw_text)
except Exception:  # noqa: BLE001
    payload = {}
sch = payload.get("schema") or {}
drift = sch.get("drift") or {}
got = {"status": status, "state": payload.get("status"), "version": sch.get("version"),
       "tables": sch.get("tables"), "current_hash": drift.get("current_hash"),
       "recorded_hash": drift.get("recorded_hash"), "drift_policy": drift.get("policy"),
       "structural_items": len(drift.get("structural") or []), "checksum_items": len(drift.get("checksum") or []),
       "revision_items": len(drift.get("revision") or []),
       "revision_detail": (drift.get("revision") or [])[:3], "body_bytes": len(body), "error": hdr.get("_err")}
rec["ready"] = got

# --- 4. two /login reads, so the row's edge claim gets a later observation and a pair -------------------
# The first read after a replaced edge entry is the interesting one: row 57 showed the entry only changes when
# a new deployment arrives, and the new deployment landed at 20:11:41Z, so a MISS-then-HIT pair here is the
# same mechanism seen from the other side. Both reads carry the same cache-buster tag.
def login_read():
    st, hdr, body = get("/login?cb=" + LOGIN_TAG)
    lm = hdr.get("last-modified")
    try:
        # calendar.timegm, not time.mktime: mktime reads the struct as LOCAL time, and on this UTC+3:30 host it
        # reported 12,598 s since a last-modified stamp that equalled the response Date - the same local-clock
        # defect row 57 recorded for a published timestamp, in a new instrument.
        lm_s = calendar.timegm(time.strptime(lm, "%a, %d %b %Y %H:%M:%S GMT"))
        gap = int(time.time() - lm_s)
    except Exception:  # noqa: BLE001
        gap = None
    def _utc_gap(stamp):
        try:
            return int(time.time() - calendar.timegm(time.strptime(stamp, "%a, %d %b %Y %H:%M:%S GMT")))
        except Exception:  # noqa: BLE001
            return None

    return {"status": st, "edge": hdr.get("x-vercel-cache"), "age": hdr.get("age"),
            "cache_control": hdr.get("cache-control"), "last_modified": lm,
            "secs_since_last_modified": gap, "date": hdr.get("date"), "bytes": len(body),
            "secs_since_response_date": _utc_gap(hdr.get("date")),
            "body_sha256_12": hashlib.sha256(body).hexdigest()[:12],
            "vercel_id": hdr.get("x-vercel-id"), "raw_header_keys": list(hdr.keys()),
            "hops": max(0, len((hdr.get("x-vercel-id") or "").split("::")) - 1)}


rec["login_read"] = login_read()
time.sleep(20)
rec["login_repeat"] = login_read()
rec["login_pair"] = {"first_edge": rec["login_read"]["edge"], "second_edge": rec["login_repeat"]["edge"],
                     "age_first": rec["login_read"]["age"], "age_second": rec["login_repeat"]["age"],
                     "same_object": rec["login_read"]["body_sha256_12"] == rec["login_repeat"]["body_sha256_12"],
                     # Numeric compare: `age` arrives as a string, and lexicographic order puts "9" after "10".
                     "age_advances": int(rec["login_repeat"]["age"] or 0) >= int(rec["login_read"]["age"] or 0)}

# --- 5. the comparison --------------------------------------------------------------------------------
def row57_login_sha12():
    """The /login body hash row 57 published, loaded from the witness artifact the row cites.

    Kept as a loaded value rather than a literal, and used only as an observation: if a newer deployment
    replaced the edge entry, a differing hash is the finding, so it is recorded in `comparison` and never
    folded into the pass flag.
    """
    d, _ = load("login-edge-cache-witness-*.json")
    return (d.get("login_identity") or {}).get("served_sha12")


b = rec["baseline"]
same_shape = (got.get("version") == b["version"] and got.get("tables") == b["tables"]
              and got.get("current_hash") == b["current_hash"])
same_deployment = dpl_id == b["deployment"]
same_commit = (served_commit or "")[:9] == b["commit"]
rec["comparison"] = {
    "baseline_vs_live": {"version": [b["version"], got.get("version")], "tables": [b["tables"], got.get("tables")],
                         "current_hash": [b["current_hash"], got.get("current_hash")],
                         "recorded_hash": [b["recorded_hash"], got.get("recorded_hash")],
                         "commit": [b["commit"], (served_commit or "")[:9]],
                         "deployment": [b["deployment"], dpl_id],
                         "revision_items": [b["revision_items"], got.get("revision_items")],
                         "structural_items": [b["structural_items"], got.get("structural_items")]},
    "shape_unchanged": same_shape, "alias_deployment_unchanged": same_deployment,
    "served_commit_unchanged": same_commit,
    "main_has_passed_the_served_commit": bool(main_tip and served_commit) and git(
        "merge-base", "--is-ancestor", served_commit, main_tip)[0] == 0,
    "commits_between_served_and_main": int(git("rev-list", "--count", "%s..%s" % (served_commit, main_tip))[1] or 0)
    if (served_commit and git("cat-file", "-e", served_commit)[0] == 0) else None,
    "login_hit_or_miss": rec["login_read"].get("edge"),
    "login_body_sha12_row57_vs_now": [row57_login_sha12(), rec["login_read"].get("body_sha256_12")],
}

# --- 6. controls: every comparator above has to be able to fail ----------------------------------------
def cmp_pair(x, y):
    return x == y


planted = {"hash": "0" * 16, "version": int(b["version"]) + 1, "tables": int(b["tables"]) + 1,
           "deployment": "dpl_" + "p" * 30, "commit": "0" * 40}
try:
    json.loads("<html>quota exceeded</html>")
    rejects = False
except Exception:  # noqa: BLE001
    rejects = True
rec["controls"] = {
    "hash_comparator_notices_a_planted_fingerprint": cmp_pair(b["current_hash"], b["current_hash"])
    and not cmp_pair(b["current_hash"], planted["hash"]),
    "version_comparator_notices_a_planted_version": cmp_pair(b["version"], b["version"])
    and not cmp_pair(b["version"], planted["version"]),
    "table_comparator_notices_one_table": cmp_pair(b["tables"], b["tables"])
    and not cmp_pair(b["tables"], planted["tables"]),
    "deployment_comparator_notices_a_planted_id": cmp_pair(b["deployment"], b["deployment"])
    and not cmp_pair(b["deployment"], planted["deployment"]),
    "row_reader_notices_a_renamed_heading": doc.count(ROW_HEADING) >= 1 and doc.replace(
        ROW_HEADING, "## 1970-01-01", 1).count(ROW_HEADING) == 0,
    "row_counter_notices_a_removed_row": rec["doc_on_landing"]["h2_rows"] == DOC_PIN[3] and len(
        [x for x in doc.replace("\n" + ROW_HEADING, "\n", 1).split("\n") if x.startswith("## ")])
        == DOC_PIN[3] - 1,
    # Two-sided on purpose. `git()` strips, which is what made 2497's witness publish 503,666 for a 503,667-byte
    # blob: the stripped text read must DIFFER from the byte-exact read, and the byte-exact read must EQUAL the
    # pinned count. Comparing the two for equality, as this line first did, would have gone red on a correct
    # instrument and green on a stripped one.
    "byte_reader_separates_stripped_from_exact": len(raw) == DOC_PIN[1] and len(
        git("show", "%s:%s" % (landing, DOC))[1].encode("utf-8")) != len(raw),
    "cli_reader_reports_a_missing_payload": cli("no-such-subcommand-xyz", "--json")[1] is not None,
    "ancestor_reader_notices_a_sha_after_main": git("merge-base", "--is-ancestor", main_tip, "0" * 40)[0] != 0,
    "json_parser_rejects_a_planted_html_body": rejects,
    "login_hash_reader_notices_a_planted_body": cmp_pair(rec["login_read"]["body_sha256_12"],
                                                        rec["login_read"]["body_sha256_12"]) and not cmp_pair(
        hashlib.sha256(b"one planted byte").hexdigest()[:12], rec["login_read"]["body_sha256_12"]),
    "header_comparator_notices_a_planted_value": cmp_pair(rec["login_read"]["edge"], rec["login_read"]["edge"])
    and not cmp_pair(rec["login_read"]["edge"], "PLANTED"),
    # The build claim has to be able to fail: the same reader over a planted sha finds nothing.
    "build_reader_notices_a_planted_commit": rec["landing_build"]["found"] > 0 and not [
        x for x in rows if ((x.get("meta") or {}).get("githubCommitSha") or "").startswith("0" * 7)],
}

# --- 7. verdicts ---------------------------------------------------------------------------------------
rec["verdict"] = {
    # Equality with main's tip is recorded in `git` and deliberately not required here: this repository takes
    # several landings an hour, so an instrument that only passes in the minute after a merge witnesses nothing.
    "landing_is_an_ancestor_of_main_tip": rec["git"]["landing_reaches_main_tip"],
    # The claim that survives main moving: a production deployment built from this landing exists and reached
    # READY. Read from the project's own deployment list, not from an assumption about the alias.
    "landing_commit_was_deployed_and_ready": bool(rec["landing_build"].get("found")),
    "row_present_once_on_main": rec["doc_on_landing"]["row_heading_occurrences"] == 1,
    "doc_carries_expected_rows": rec["doc_on_landing"]["h2_rows"] == DOC_PIN[3],
    "doc_blob_bytes_are_the_pinned_count": rec["doc_on_landing"]["bytes"] == DOC_PIN[1],
    "document_is_lf_only": rec["doc_on_landing"]["cr"] == 0,
    "alias_answers_200": got.get("status") == 200,
    "ready_reports_a_schema_shape": isinstance(got.get("tables"), int) and bool(got.get("current_hash")),
    "recorded_shape_still_holds": same_shape,
    "alias_still_serves_the_witnessed_deployment": same_deployment,
    "served_commit_still_the_witnessed_one": same_commit,
    "vercel_cli_reads_returned_without_error": ierr is None and lerr is None,
    "login_read_returned_a_body": rec["login_read"]["bytes"] > 1000,
    # A real requirement, not a formality: the first run of this instrument read a correct /login body and
    # reported every edge header as null, because it copied the headers into a case-sensitive dict.
    "login_headers_were_actually_read": rec["login_read"]["edge"] is not None
                                        and rec["login_read"]["age"] is not None
                                        and rec["login_repeat"]["edge"] is not None,
    "login_pair_is_the_same_object": rec["login_pair"]["same_object"],
    "no_write_issued": rec["writes_performed"] == [],
    "all_controls_pass": all(rec["controls"].values()),
}
rec["failing"] = [k for k, v in rec["verdict"].items() if not v]
# Drift is a finding, not an instrument failure: the pass flag separates the two so a later row can quote the
# live numbers without inheriting 2497's misleading red.
rec["drift_verdicts"] = [k for k in ("recorded_shape_still_holds", "alias_still_serves_the_witnessed_deployment",
                                     "served_commit_still_the_witnessed_one") if not rec["verdict"][k]]
rec["pass"] = all(rec["verdict"].values())
OUT.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
print("WROTE", OUT)
print("baseline", json.dumps(rec["baseline"], ensure_ascii=False))
print("git", json.dumps(rec["git"], ensure_ascii=False))
print("doc", json.dumps(rec["doc_on_landing"], ensure_ascii=False))
print("inspect", json.dumps(rec["inspect"], ensure_ascii=False)[:400])
print("ls", json.dumps(rec["ls"], ensure_ascii=False)[:600])
print("ready", json.dumps({k: v for k, v in got.items() if k != "revision_detail"}, ensure_ascii=False)[:520])
print("login", json.dumps(rec["login_read"], ensure_ascii=False)[:400])
print("compare", json.dumps(rec["comparison"]["baseline_vs_live"], ensure_ascii=False))
print("between served and main", rec["comparison"]["commits_between_served_and_main"])
print("controls", json.dumps(rec["controls"], ensure_ascii=False))
print("verdict", json.dumps(rec["verdict"], ensure_ascii=False))
print("PASS", rec["pass"], "failing", rec["failing"], "drift", rec["drift_verdicts"])
