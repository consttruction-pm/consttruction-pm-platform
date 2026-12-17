# -*- coding: utf-8 -*-
"""Post-landing witness for #2515 (audit row 58): what the alias that follows main serves now, read live.

The charter asks for a production witness each time `origin/main` moves. Row 58's own baseline is the newest
live read it cites, `row58-reseed-probe-*.json`: commit `10936dc0b`, deployment `dpl_74a3EtR8…`, version 57,
160 tables, fingerprint `d5b70e8416cb1233`, one revision item. Those figures are *loaded* from that artifact
rather than typed here, so the comparators cannot be satisfied by a stale literal.

What this run has to establish, and what row 58 does not already claim:

  * the landing commit was actually built and reached READY on the production target (the quota ceiling is an
    external blocker, so "no build of this landing" is a finding to record, not something to code around);
  * the document on main is the blob the row published - same oid, same byte length, same `## ` row count,
    LF-only - read byte-exact, because `git()` strips and stripping made witness #2497 publish a figure one
    byte short;
  * the `/login` edge entry observed after the landing, with its cache headers read through urllib's
    case-insensitive `Message` (defect 4 of the row) and seconds computed with `calendar.timegm` (defect 5).

Read-only: two `vercel` CLI queries, health and `/login` GETs, local git reads. No writes, no setting changed,
no DDL, no env file opened.

Usage: py post-landing-witness-2515.py [landing-sha]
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
REPO = os.environ.get("CUBL4_REPO", "C:/Users/SAAM FF/AppData/Local/cubi-l4-row58")
HOST = "cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"
ORIGIN = "https://" + HOST
PROJECT, SCOPE = "cubi-web-preview", "foroughichamshir-7811"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
LOGIN_TAG = "line4-witness-2515"
OUT = BASE / ("post-landing-witness-2515-%d.json" % int(time.time()))

# --- constants loaded, not typed -----------------------------------------------------------------------
_spec = importlib.util.spec_from_file_location("lp2515", str(BASE / "landing-proof-2515.py"))
_lp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_lp)
ROW_HEADING = _lp.ROW_HEADING
DOC_PIN = _lp.LAND_DOC_PIN           # (oid, bytes, LF lines, `## ` rows) of the landed document
BASE_PIN = _lp.BASE_DOC_PIN          # main's document before this row


def load(pat, key=None, want=None):
    hits = [x for x in sorted(BASE.glob(pat)) if "superseded" not in x.name]
    if want:
        hits = [x for x in hits if want(json.loads(x.read_text(encoding="utf-8")))]
    assert hits, "no non-superseded artifact matches " + pat
    d = json.loads(hits[-1].read_text(encoding="utf-8"))
    return (d[key] if key else d), hits[-1].name


PROD_ART = None
_prod, PROD_ART = load("row58-reseed-probe-*.json", want=lambda d: d.get("pass") is True)
PROD = {"commit": (_prod["ls"]["matched"]["commit"] or "")[:9], "deployment": _prod["inspect"]["id"],
        "version": _prod["ready"]["version"], "tables": _prod["ready"]["tables"],
        "current_hash": _prod["ready"]["current_hash"], "recorded_hash": _prod["ready"]["recorded_hash"],
        "revision_items": _prod["ready"]["revision_items"],
        "structural_items": _prod["ready"]["structural_items"]}
for need in ("commit", "deployment", "version", "tables", "current_hash", "recorded_hash",
             "revision_items", "structural_items"):
    assert PROD[need] is not None, "baseline artifact lacks %s" % need
assert isinstance(PROD["version"], int) and isinstance(PROD["tables"], int), "baseline version/tables not ints"
R58_SHA, R58_BYTES = _prod["reads"]["reseed_new_token"]["body_sha256_12"], _prod["reads"]["reseed_new_token"]["bytes"]

rec = {"instrument": "post-landing-witness-2515", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "host": HOST, "pr": "2515", "landing_sha_arg": sys.argv[1] if len(sys.argv) > 1 else None,
       "baseline_artifact": PROD_ART, "expected_doc_pin": list(DOC_PIN), "base_doc_pin": list(BASE_PIN),
       "writes_performed": []}


def git(*a):
    p = subprocess.run(["git", "-C", REPO] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()


def git_bytes(*a):
    p = subprocess.run(["git", "-C", REPO] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace").strip()


def parse_cli(raw):
    """Decode the first JSON value in a vercel CLI output and say whether anything illegible followed it.

    The CLI prints its report to stderr (defect 6 of the row) AND a progress line BELOW the payload, so
    `json.loads(stdout+stderr)` dies on "Extra data: line 378". raw_decode is the reader; a body with no JSON
    start is still an error, which the control below plants.
    """
    i = raw.find("[" if raw.lstrip().startswith("[") else "{")
    if i < 0:
        return None, "no JSON start in %d B" % len(raw)
    try:
        val, end = json.JSONDecoder().raw_decode(raw, i)
        return val, None
    except Exception as e:  # noqa: BLE001
        return None, "parse error %r" % (e,)


def cli(*a):
    exe = shutil.which("vercel") or shutil.which("vercel.cmd") or shutil.which("vercel.exe")
    if not exe:
        return None, "vercel CLI not on PATH"
    p = subprocess.run([exe] + list(a) + ["--scope", SCOPE], capture_output=True, stdin=subprocess.DEVNULL,
                       cwd=REPO, timeout=300)
    # The CLI prints its report to stderr AND a progress line after the payload, so the union is read through
    # parse_cli() - the same function the plant-control below exercises. Nothing here re-implements it.
    raw = p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")
    val, err = parse_cli(raw)
    if val is None:
        return None, "%s, %d B, rc %d, tail %s" % (err, len(raw), p.returncode, raw[-140:])
    rec.setdefault("cli_trailing_text", {})[str(a[0])] = raw[raw.rfind("}") + 1:].strip()[:90]
    return val, None


def get(path):
    req = urllib.request.Request(ORIGIN + path, headers={"User-Agent": "line4-post-landing-witness/3"})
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
              # Main moves several times an hour here, so the durable claim is ancestry, not equality.
              "landing_reaches_main_tip": bool(main_tip) and git(
                  "merge-base", "--is-ancestor", landing, main_tip)[0] == 0,
              "commits_after_the_landing": int(git("rev-list", "--count", "%s..%s" % (landing, main_tip))[1] or 0)
              if main_tip else None}
rc, raw, err = git_bytes("show", "%s:%s" % (landing, DOC))
doc = raw.decode("utf-8", "replace")
rec["doc_on_landing"] = {"rc": rc, "read_err": err[:120], "bytes": len(raw),
                         "blob": git("rev-parse", "%s:%s" % (landing, DOC))[1],
                         "pinned_blob": DOC_PIN[0],
                         "row_heading_occurrences": doc.count(ROW_HEADING),
                         "h2_rows": len([x for x in doc.split("\n") if x.startswith("## ")]),
                         "cr": raw.count(b"\r"), "registry_blob": git("rev-parse", "%s:%s" % (landing, MIG))[1][:12]}
rec["doc_sha256_12"] = hashlib.sha256(raw).hexdigest()[:12]

# --- 2. which deployment the alias serves, and from which commit --------------------------------------
insp, ierr = cli("inspect", ORIGIN, "--json")
rec["inspect"] = {"error": ierr}
if insp:
    ms = insp.get("createdAt") or 0
    rec["inspect"] = {"error": None, "id": insp.get("id"), "url": insp.get("url"), "target": insp.get("target"),
                      "ready_state": insp.get("readyState"),
                      "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ms / 1000)),
                      "aliases": insp.get("aliases")}
dpl_id = rec["inspect"].get("id")
lsj, lerr = cli("ls", PROJECT, "--json", "--limit", "60")
rows = (lsj or {}).get("deployments", []) if isinstance(lsj, dict) else (lsj or [])
# Commits the payload itself attests to: the positive anchor the plant-control below needs, so a reader that
# never matches anything cannot pass by matching nothing.
known_commits = [c for c in (((x.get("meta") or {}).get("githubCommitSha") or "") for x in rows) if c]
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

# --- 3. was this landing built at all, and did it reach READY? ------------------------------------------
def rows_for(prefix):
    return [x for x in rows if ((x.get("meta") or {}).get("githubCommitSha") or "").startswith(prefix or "0" * 40)]


mine = rows_for(landing)
rec["landing_build"] = {"found": len(mine),
                        "rows": [{"id": x.get("id"), "state": x.get("state"), "target": x.get("target"),
                                  "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                               time.gmtime((x.get("createdAt") or 0) / 1000))}
                                 for x in mine][:4]}
rec["landing_build"]["ready_production"] = [x for x in mine if x.get("state") == "READY"
                                            and x.get("target") == "production"][:1]
# Created-to-READY latency, the figure the row's quota narrative rests on: both sides are real epochs, not
# time-of-day arithmetic (the trap a cloned watcher fell into when it subtracted "%H%M" strings).
_landing_epoch = int(git("log", "-1", "--format=%ct", landing)[1] or 0)
rec["landing_commit_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_landing_epoch))
_created = [x.get("createdAt") for x in mine if x.get("createdAt")]
rec["build_gap_s"] = (min(_created) / 1000 - _landing_epoch) if _created and _landing_epoch else None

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


# --- 5. two /login reads -------------------------------------------------------------------------------
def _utc_gap(stamp):
    try:
        return int(time.time() - calendar.timegm(time.strptime(stamp, "%a, %d %b %Y %H:%M:%S GMT")))
    except Exception:  # noqa: BLE001
        return None


def login_read():
    st, hdr, body = get("/login?cb=" + LOGIN_TAG)
    lm = hdr.get("last-modified")
    return {"status": st, "edge": hdr.get("x-vercel-cache"), "age": hdr.get("age"),
            "cache_control": hdr.get("cache-control"), "last_modified": lm,
            "secs_since_last_modified": _utc_gap(lm), "date": hdr.get("date"), "bytes": len(body),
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
                     "age_advances": int(rec["login_repeat"]["age"] or 0) >= int(rec["login_read"]["age"] or 0)}

# --- 6. the comparison ---------------------------------------------------------------------------------
b = rec["baseline"] = dict(PROD)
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
    "login_body_sha12_row58_vs_now": [R58_SHA, rec["login_read"].get("body_sha256_12")],
    "login_object_unchanged_since_the_row58_read": rec["login_read"].get("body_sha256_12") == R58_SHA and (
        rec["login_read"].get("bytes") == R58_BYTES),
}

# --- 7. controls: every comparator above has to be able to fail ----------------------------------------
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
    # Two-sided on purpose: `git()` strips, which made witness #2497 publish 503,666 for a 503,667-byte blob.
    # The stripped read must DIFFER from the byte-exact read and the byte-exact read must EQUAL the pin.
    "byte_reader_separates_stripped_from_exact": len(raw) == DOC_PIN[1] and len(
        git("show", "%s:%s" % (landing, DOC))[1].encode("utf-8")) != len(raw),
    "cli_reader_reports_a_missing_payload": cli("no-such-subcommand-xyz", "--json")[1] is not None,
    # The exact failure that killed the first run of this witness: a payload followed by the CLI's progress
    # line. The reader must recover from that shape and still refuse a body with no JSON in it at all.
    "cli_parser_recovers_from_the_trailing_progress_line": parse_cli(
        '{"id": "d1"}\nFetching deployment "x" in y\n')[0] == {"id": "d1"} and parse_cli(
        "<html>quota exceeded</html>")[0] is None and parse_cli('[{"a": 1}]\nok\n')[0] == [{"a": 1}],
    # Two negatives that fail for different reasons: a sha that does not exist, and a real commit (this PR's
    # pre-squash head) that main cannot reach because the landing replaced it. Without the second, the reader
    # could be passing because every lookup errors.
    "ancestor_reader_notices_a_real_unreachable_commit": git("merge-base", "--is-ancestor", _lp.HEAD_FULL,
                                                             main_tip)[0] != 0 and git(
        "merge-base", "--is-ancestor", main_tip, "0" * 40)[0] != 0 and git(
        "merge-base", "--is-ancestor", landing, main_tip)[0] == 0,
    "json_parser_rejects_a_planted_html_body": rejects,
    "login_hash_reader_notices_a_planted_body": cmp_pair(rec["login_read"]["body_sha256_12"],
                                                        rec["login_read"]["body_sha256_12"]) and not cmp_pair(
        hashlib.sha256(b"one planted byte").hexdigest()[:12], rec["login_read"]["body_sha256_12"]),
    "header_comparator_notices_a_planted_value": cmp_pair(rec["login_read"]["edge"], rec["login_read"]["edge"])
    and not cmp_pair(rec["login_read"]["edge"], "PLANTED"),
    # Positive anchor is a commit known to be in this very payload, so the reader is shown able to match
    # before it is shown refusing a planted one.
    "build_reader_notices_a_planted_commit": bool(known_commits) and len(rows_for(known_commits[0][:9])) >= 1
                                             and not rows_for("0" * 40) and not rows_for("f" * 40)
                                             and rec["landing_build"]["found"] == len(rows_for(landing)),
    "baseline_loader_is_not_a_literal": PROD["deployment"] == _prod["inspect"]["id"] and PROD[
        "current_hash"] == _prod["ready"]["current_hash"],
}

# --- 8. verdicts ---------------------------------------------------------------------------------------
# The instrument's job is to prove that the landing was built and is what the alias now serves, and that the
# served schema shape is the one row 58 recorded. Whether the alias still points at the deployment row 58
# watched is the opposite question: main moving is the normal case, so those three comparisons are findings.
# The first version of this witness kept them inside `pass` and read red on a perfectly good landing.
DRIFT_KEYS = ("recorded_shape_still_holds", "alias_still_serves_the_witnessed_deployment",
              "served_commit_still_the_witnessed_one")
rec["verdict"] = {
    "landing_is_an_ancestor_of_main_tip": rec["git"]["landing_reaches_main_tip"],
    "landing_commit_was_deployed_and_ready": bool(rec["landing_build"].get("ready_production")),
    "alias_serves_a_build_of_the_landing_commit": (served_commit or "")[:9] == (landing or "")[:9],
    "alias_deployment_is_ready": (rec["ls"].get("matched") or {}).get("state") == "READY",
    "served_build_was_created_after_the_landing": bool(rec["build_gap_s"] is not None
                                                       and rec["build_gap_s"] >= 0),
    "row_present_once_on_main": rec["doc_on_landing"]["row_heading_occurrences"] == 1,
    "doc_carries_expected_rows": rec["doc_on_landing"]["h2_rows"] == DOC_PIN[3],
    "doc_blob_is_the_pinned_one": rec["doc_on_landing"]["blob"] == DOC_PIN[0],
    "doc_blob_bytes_are_the_pinned_count": rec["doc_on_landing"]["bytes"] == DOC_PIN[1],
    "document_is_lf_only": rec["doc_on_landing"]["cr"] == 0,
    "alias_answers_200": got.get("status") == 200,
    "ready_reports_a_schema_shape": isinstance(got.get("tables"), int) and bool(got.get("current_hash")),
    "vercel_cli_reads_returned_without_error": ierr is None and lerr is None,
    "login_read_returned_a_body": rec["login_read"]["bytes"] > 1000,
    "login_headers_were_actually_read": rec["login_read"]["edge"] is not None
                                        and rec["login_read"]["age"] is not None
                                        and rec["login_repeat"]["edge"] is not None,
    "login_pair_is_the_same_object": rec["login_pair"]["same_object"],
    "no_write_issued": rec["writes_performed"] == [],
    "all_controls_pass": all(rec["controls"].values()),
    # Informational, excluded from `pass` by DRIFT_KEYS:
    "recorded_shape_still_holds": same_shape,
    "alias_still_serves_the_witnessed_deployment": same_deployment,
    "served_commit_still_the_witnessed_one": same_commit,
}
rec["failing"] = [k for k, v in rec["verdict"].items() if not v]
rec["drift_verdicts"] = [k for k in DRIFT_KEYS if not rec["verdict"][k]]
rec["gating_verdicts"] = len([k for k in rec["verdict"] if k not in DRIFT_KEYS])
# Two controls that can only be written once the verdict set exists, then the self-referential control verdict
# is recomputed so it cannot certify a stale, shorter control set.
# Both directions of the drift separation have to be *shown*, not asserted: flipping a gating verdict has to
# block the pass flag, and flipping a drift verdict must not. A control that merely re-counts DRIFT_KEYS would
# be the same vacuity that made the merge gate refuse a green PR.
_v = dict(rec["verdict"])
_v["no_write_issued"] = False
rec["controls"]["a_flipped_gating_verdict_blocks_pass"] = rec["verdict"]["no_write_issued"] is True and all(
    v for k, v in rec["verdict"].items() if k not in DRIFT_KEYS) and not all(
    v for k, v in _v.items() if k not in DRIFT_KEYS)
_v2 = dict(rec["verdict"])
_v2["alias_still_serves_the_witnessed_deployment"] = False
rec["controls"]["a_flipped_drift_verdict_leaves_pass_alone"] = all(
    v for k, v in _v2.items() if k not in DRIFT_KEYS)
rec["controls"]["served_identity_verdict_can_fail"] = ((served_commit or "")[:9] == (landing or "")[
    :9]) != ((served_commit or "")[:9] == planted["commit"][:9])
rec["verdict"]["all_controls_pass"] = all(rec["controls"].values())
rec["pass"] = all(v for k, v in rec["verdict"].items() if k not in DRIFT_KEYS)
rec["failing"] = [k for k, v in rec["verdict"].items() if not v]
rec["pass"] = all(v for k, v in rec["verdict"].items() if k not in DRIFT_KEYS)
OUT.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
print("WROTE", OUT)
print("baseline", json.dumps(rec["baseline"], ensure_ascii=True))
print("git", json.dumps(rec["git"], ensure_ascii=True))
print("doc", json.dumps(rec["doc_on_landing"], ensure_ascii=True))
print("inspect", json.dumps(rec["inspect"], ensure_ascii=True)[:400])
print("ls", json.dumps(rec["ls"], ensure_ascii=True)[:600])
print("landing_build", json.dumps(rec["landing_build"], ensure_ascii=True)[:400])
print("ready", json.dumps({k: v for k, v in got.items() if k != "revision_detail"}, ensure_ascii=True)[:520])
print("login", json.dumps(rec["login_read"], ensure_ascii=True)[:400])
print("compare", json.dumps(rec["comparison"]["baseline_vs_live"], ensure_ascii=True))
print("between served and main", rec["comparison"]["commits_between_served_and_main"])
print("controls", json.dumps(rec["controls"], ensure_ascii=True))
print("verdict", json.dumps(rec["verdict"], ensure_ascii=True))
print("PASS", rec["pass"], "failing", rec["failing"], "drift", rec["drift_verdicts"])
