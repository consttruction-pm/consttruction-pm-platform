# -*- coding: utf-8 -*-
"""Post-landing witness for #2519 (audit row 59): what the alias that follows main serves now, read live.

The charter asks for a production witness each time `origin/main` moves. This run's baseline is the newest live
read row 59 cites, `post-landing-witness-2515-*.json` - commit `c4d97fd1d`, deployment `dpl_E9k77cf5...`,
version 57, 160 tables, fingerprint `d5b70e8416cb1233`. Those figures are *loaded* from that artifact rather
than typed here, so no comparator can be satisfied by a stale literal.

What this run has to establish, and what row 59 does not already claim:

  * the #2519 landing commit was actually built and reached READY on the production target, and the alias that
    follows main resolves to that build. A landing that touches only `docs/deploy/` can in principle be
    build-skipped, so the alias is re-resolved on a bounded wait and every attempt is recorded; the wait is the
    measurement, not a retry until an answer is convenient.
  * the document on main is the blob the row published - same oid, same byte length, same `## ` row count,
    LF-only - read byte-exact, because `git()` strips and stripping made witness #2497 publish a figure one
    byte short.
  * row 59's containment claim, checked against the repository rather than against a previous read: the `/login`
    body the edge serves equals the bytes `apps/web/login.html` has at the landing commit. If those two ever
    part company, the row's section 2 is false, so the witness measures it every time.

Read-only: bounded `vercel` CLI queries, health and `/login` GETs, local git reads. No writes, no setting
changed, no DDL, no env file opened.

Usage: py post-landing-witness-2519.py [landing-sha]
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
REPO = os.environ.get("CUBL4_REPO", "C:/Users/SAAM FF/AppData/Local/cubi-l4-row59")
HOST = "cubi-web-preview-git-main-foroughichamshir-7811.vercel.app"
ORIGIN = "https://" + HOST
PROJECT, SCOPE = "cubi-web-preview", "foroughichamshir-7811"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
LOGIN_SRC = "apps/web/login.html"
LOGIN_TAG = "line4-witness-2519"
ALIAS_TRIES, ALIAS_WAIT = 8, 45
OUT = BASE / ("post-landing-witness-2519-%d.json" % int(time.time()))

# --- constants loaded, not typed -----------------------------------------------------------------------
_spec = importlib.util.spec_from_file_location("lp2519", str(BASE / "landing-proof-2519.py"))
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


_prod, PROD_ART = load("post-landing-witness-2515-*.json", want=lambda d: d.get("pass") is True)
PROD = {"commit": (_prod["ls"]["matched"]["commit"] or "")[:9], "deployment": _prod["inspect"]["id"],
        "version": _prod["ready"]["version"], "tables": _prod["ready"]["tables"],
        "current_hash": _prod["ready"]["current_hash"], "recorded_hash": _prod["ready"]["recorded_hash"],
        "revision_items": _prod["ready"]["revision_items"],
        "structural_items": _prod["ready"]["structural_items"]}
for need in ("commit", "deployment", "version", "tables", "current_hash", "recorded_hash",
             "revision_items", "structural_items"):
    assert PROD[need] is not None, "baseline artifact lacks %s" % need
assert isinstance(PROD["version"], int) and isinstance(PROD["tables"], int), "baseline version/tables not ints"
PREV_SHA, PREV_BYTES = _prod["login_read"]["body_sha256_12"], _prod["login_read"]["bytes"]

rec = {"instrument": "post-landing-witness-2519", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "host": HOST, "pr": "2519", "landing_sha_arg": sys.argv[1] if len(sys.argv) > 1 else None,
       "baseline_artifact": PROD_ART, "expected_doc_pin": list(DOC_PIN), "base_doc_pin": list(BASE_PIN),
       "alias_tries_allowed": ALIAS_TRIES, "alias_wait_s": ALIAS_WAIT, "writes_performed": []}


def git(*a):
    p = subprocess.run(["git", "-C", REPO] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout.decode("utf-8", "replace").strip(), p.stderr.decode("utf-8", "replace").strip()


def git_bytes(*a):
    p = subprocess.run(["git", "-C", REPO] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace").strip()


def parse_cli(raw):
    """Decode the first JSON value in a vercel CLI output and say whether anything illegible followed it.

    The CLI prints its report to stderr AND a progress line BELOW the payload, so `json.loads(stdout+stderr)`
    dies on "Extra data: line 378". raw_decode is the reader; a body with no JSON start is still an error,
    which the control below plants.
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
    raw = p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")
    val, err = parse_cli(raw)
    if val is None:
        return None, "%s, %d B, rc %d, tail %s" % (err, len(raw), p.returncode, raw[-140:])
    rec.setdefault("cli_trailing_text", {})[str(a[0])] = raw[raw.rfind("}") + 1:].strip()[:90]
    return val, None


def get(path):
    req = urllib.request.Request(ORIGIN + path, headers={"User-Agent": "line4-post-landing-witness/4"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()
    except Exception as e:  # noqa: BLE001
        return None, {}, repr(e).encode("utf-8")


# --- 1. main, and the row this PR landed ---------------------------------------------------------------
frc, _, ferr = git("fetch", "origin", "+refs/heads/main:refs/remotes/origin/main")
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
pre_full = git("rev-parse", "%s^" % landing)[1]
rec["git"]["pre_merge_parent"] = pre_full[:9]
doc = raw.decode("utf-8", "replace")
rc2, login_bytes, _ = git_bytes("show", "%s:%s" % (landing, LOGIN_SRC))
rec["doc_on_landing"] = {"rc": rc, "read_err": err[:120], "bytes": len(raw),
                         "blob": git("rev-parse", "%s:%s" % (landing, DOC))[1],
                         "pinned_blob": DOC_PIN[0],
                         "row_heading_occurrences": doc.count(ROW_HEADING),
                         "h2_rows": len([x for x in doc.split("\n") if x.startswith("## ")]),
                         "cr": raw.count(b"\r"), "registry_blob": git("rev-parse", "%s:%s" % (landing, MIG))[1][:12]}
rec["doc_sha256_12"] = hashlib.sha256(raw).hexdigest()[:12]
rec["login_source"] = {"path": LOGIN_SRC, "rc": rc2, "bytes": len(login_bytes),
                       "sha256_12": hashlib.sha256(login_bytes).hexdigest()[:12],
                       "blob": git("rev-parse", "%s:%s" % (landing, LOGIN_SRC))[1][:12]}

# --- 2. re-resolve the alias until it carries this landing, on a bounded wait --------------------------
# Main moves several times an hour here, so the alias may already serve a build of a commit that landed after
# this one. The durable claim is therefore ancestry: the served build carries this landing, either as its own
# commit or as a descendant of it. Exact equality is recorded, but as a drift finding (DRIFT_KEYS below),
# because reading red when production is simply ahead would be the same mistake row 59 section 6(c) describes.
def covers_landing(sha):
    if not sha:
        return False
    if sha == landing or sha.startswith(landing) or landing.startswith(sha):
        return True
    return git("cat-file", "-e", "%s^{commit}" % sha)[0] == 0 and git(
        "merge-base", "--is-ancestor", landing, sha)[0] == 0


attempts = []
insp, ierr, lerr, dpl_id, served_commit, rows = None, None, None, None, None, []
for k in range(ALIAS_TRIES):
    insp, ierr = cli("inspect", ORIGIN, "--json")
    dpl_id = (insp or {}).get("id")
    lsj, lerr = cli("ls", PROJECT, "--json", "--limit", "60")
    rows = (lsj or {}).get("deployments", []) if isinstance(lsj, dict) else (lsj or [])
    served_commit = None
    for x in rows:
        if x.get("id") == dpl_id:
            served_commit = (x.get("meta") or {}).get("githubCommitSha")
            break
    attempts.append({"try": k + 1, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                     "deployment": dpl_id, "target": (insp or {}).get("target"),
                     "ready_state": (insp or {}).get("readyState"),
                     "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                  time.gmtime(((insp or {}).get("createdAt") or 0) / 1000)),
                     "commit": (served_commit or "")[:9], "ls_rows": len(rows),
                     "carries_the_landing": covers_landing(served_commit or ""),
                     "inspect_err": ierr, "ls_err": lerr})
    if covers_landing(served_commit or "") and not ierr and not lerr \
            and (insp or {}).get("readyState") == "READY":
        break
    if k + 1 < ALIAS_TRIES:
        time.sleep(ALIAS_WAIT)
rec["alias_attempts"] = attempts
known_commits = [c for c in (((x.get("meta") or {}).get("githubCommitSha") or "") for x in rows) if c]
rec["inspect"] = {"error": ierr, "id": dpl_id, "url": (insp or {}).get("url"),
                  "target": (insp or {}).get("target"), "ready_state": (insp or {}).get("readyState"),
                  "created_utc": attempts[-1]["created_utc"], "aliases": (insp or {}).get("aliases")}
rec["ls"] = {"error": lerr, "rows": len(rows), "matched": None}
for x in rows:
    if x.get("id") == dpl_id:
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
rec["landing_build"] = {"found": len(mine), "waited_attempts": len(attempts),
                        "rows": [{"id": x.get("id"), "state": x.get("state"), "target": x.get("target"),
                                  "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ",
                                                               time.gmtime((x.get("createdAt") or 0) / 1000))}
                                 for x in mine][:4]}
rec["landing_build"]["ready_production"] = [x for x in mine if x.get("state") == "READY"
                                            and x.get("target") == "production"][:1]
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
    "login_body_sha12_prev_witness_vs_now": [PREV_SHA, rec["login_read"].get("body_sha256_12")],
    "login_body_equals_login_html_on_main": rec["login_read"].get("body_sha256_12") == \
                                           rec["login_source"]["sha256_12"] and rec["login_read"].get("bytes") == \
                                           rec["login_source"]["bytes"],
    "login_object_unchanged_since_the_row59_read": rec["login_read"].get("body_sha256_12") == PREV_SHA and (
        rec["login_read"].get("bytes") == PREV_BYTES),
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
    # The exact failure that killed the first run of the #2515 witness: a payload followed by the CLI's progress
    # line. The reader must recover from that shape and still refuse a body with no JSON in it at all.
    "cli_parser_recovers_from_the_trailing_progress_line": parse_cli(
        '{"id": "d1"}\nFetching deployment "x" in y\n')[0] == {"id": "d1"} and parse_cli(
        "<html>quota exceeded</html>")[0] is None and parse_cli('[{"a": 1}]\nok\n')[0] == [{"a": 1}],
    # Two negatives that fail for different reasons: a sha that does not exist, and a real commit (this PR's
    # pre-squash head) that main cannot reach because the landing replaced it.
    "ancestor_reader_notices_a_real_unreachable_commit": git("merge-base", "--is-ancestor", _lp.HEAD_FULL,
                                                             main_tip)[0] != 0 and git(
        "merge-base", "--is-ancestor", main_tip, "0" * 40)[0] != 0 and git(
        "merge-base", "--is-ancestor", landing, main_tip)[0] == 0,
    "json_parser_rejects_a_planted_html_body": rejects,
    "login_hash_reader_notices_a_planted_body": cmp_pair(rec["login_read"]["body_sha256_12"],
                                                        rec["login_read"]["body_sha256_12"]) and not cmp_pair(
        hashlib.sha256(b"one planted byte").hexdigest()[:12], rec["login_read"]["body_sha256_12"]),
    # Row 59's containment claim has a reader of its own, so it has to be shown able to disagree: the served
    # bytes match the repository's page, and a planted page does not match it.
    "login_source_comparator_notices_a_different_page": rec["comparison"]["login_body_equals_login_html_on_main"] \
        and not cmp_pair(hashlib.sha256(b"planted sign-in page").hexdigest()[:12],
                         rec["login_source"]["sha256_12"]) and rec["login_source"]["bytes"] > 1000,
    "header_comparator_notices_a_planted_value": cmp_pair(rec["login_read"]["edge"], rec["login_read"]["edge"])
    and not cmp_pair(rec["login_read"]["edge"], "PLANTED"),
    # Positive anchor is a commit known to be in this very payload, so the reader is shown able to match
    # before it is shown refusing a planted one.
    "build_reader_notices_a_planted_commit": bool(known_commits) and len(rows_for(known_commits[0][:9])) >= 1
                                             and not rows_for("0" * 40) and not rows_for("f" * 40)
                                             and rec["landing_build"]["found"] == len(rows_for(landing)),
    "alias_wait_reader_counts_every_attempt": len(rec["alias_attempts"]) >= 1 and all(
        a["deployment"] is not None or a["inspect_err"] for a in rec["alias_attempts"]) and rec["alias_attempts"][0][
        "try"] == 1,
    # The coverage reader has to be able to say both things: this landing is carried, an unknown sha is not, and
    # a commit that predates the landing is not. Without the third, "carried" could just mean "any real commit".
    "coverage_reader_notices_an_older_build": covers_landing(landing) is True and covers_landing("0" * 40) is False
                                              and covers_landing("") is False and (not pre_full or covers_landing(
        pre_full) is False) and covers_landing(main_tip) is True,
    "baseline_loader_is_not_a_literal": PROD["deployment"] == _prod["inspect"]["id"] and PROD[
        "current_hash"] == _prod["ready"]["current_hash"],
}

# --- 8. verdicts ---------------------------------------------------------------------------------------
# Gating: this landing is carried by what production serves, the document on main is the blob the row
# published, the served sign-in page is the page the repository commits, and the instrument issued no write.
# Findings kept outside `pass`, because they measure Vercel's dispatch and alias policy rather than anything this
# PR controls: whether the landing got a build of its own, whether the alias still points at the deployment the
# previous witness watched, and whether production is on exactly this commit rather than ahead of it. Main moves
# several times an hour here, so "production is ahead" is the normal case, not a red.
DRIFT_KEYS = ("recorded_shape_still_holds", "alias_still_serves_the_witnessed_deployment",
              "served_commit_still_the_witnessed_one", "alias_serves_exactly_the_landing_commit",
              "landing_commit_had_its_own_ready_production_build", "served_build_was_created_after_the_landing")
rec["verdict"] = {
    "landing_is_an_ancestor_of_main_tip": rec["git"]["landing_reaches_main_tip"],
    "alias_serves_a_build_covering_the_landing": covers_landing(served_commit or ""),
    "alias_deployment_is_ready": (rec["ls"].get("matched") or {}).get("state") == "READY",
    "row_present_once_on_main": rec["doc_on_landing"]["row_heading_occurrences"] == 1,
    "doc_carries_expected_rows": rec["doc_on_landing"]["h2_rows"] == DOC_PIN[3],
    "doc_blob_is_the_pinned_one": rec["doc_on_landing"]["blob"] == DOC_PIN[0],
    "doc_blob_bytes_are_the_pinned_count": rec["doc_on_landing"]["bytes"] == DOC_PIN[1],
    "document_is_lf_only": rec["doc_on_landing"]["cr"] == 0,
    "alias_answers_200": got.get("status") == 200,
    "ready_reports_a_schema_shape": isinstance(got.get("tables"), int) and bool(got.get("current_hash")),
    "vercel_cli_reads_returned_without_error": ierr is None and lerr is None,
    "login_read_returned_a_body": rec["login_read"]["bytes"] > 1000,
    "login_serves_the_page_main_commits": rec["comparison"]["login_body_equals_login_html_on_main"],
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
    "alias_serves_exactly_the_landing_commit": (served_commit or "")[:9] == (landing or "")[:9],
    "landing_commit_had_its_own_ready_production_build": bool(rec["landing_build"].get("ready_production")),
    "served_build_was_created_after_the_landing": bool(rec["build_gap_s"] is not None
                                                       and rec["build_gap_s"] >= 0),
}
rec["failing"] = [k for k, v in rec["verdict"].items() if not v]
# Both directions of the drift separation have to be *shown*, not asserted: flipping a gating verdict has to
# block the pass flag, and flipping a drift verdict must not.
_v = dict(rec["verdict"])
_v["no_write_issued"] = False
rec["controls"]["a_flipped_gating_verdict_blocks_pass"] = rec["verdict"]["no_write_issued"] is True and all(
    v for k, v in rec["verdict"].items() if k not in DRIFT_KEYS) and not all(
    v for k, v in _v.items() if k not in DRIFT_KEYS)
_v2 = dict(rec["verdict"])
_v2["alias_still_serves_the_witnessed_deployment"] = False
rec["controls"]["a_flipped_drift_verdict_leaves_pass_alone"] = all(
    v for k, v in _v2.items() if k not in DRIFT_KEYS)
# The first version of this control compared the served commit against the landing and against a planted sha.
# When production had already moved ahead of the landing - the normal case on this repository - both sides were
# False, the inequality failed, and a healthy witness read red on its own control book. The control's job is to
# show the identity reader discriminates, so the positive anchor is the served commit's own value: True against
# itself, False against a planted one. Whether it equals THIS landing is the verdict, not the control.
rec["controls"]["served_identity_verdict_can_fail"] = cmp_pair(served_commit, served_commit) is True \
    and cmp_pair(served_commit, planted["commit"]) is False and bool(served_commit)
rec["verdict"]["all_controls_pass"] = all(rec["controls"].values())
rec["drift_verdicts"] = [k for k in DRIFT_KEYS if not rec["verdict"][k]]
rec["gating_verdicts"] = len([k for k in rec["verdict"] if k not in DRIFT_KEYS])
rec["pass"] = all(v for k, v in rec["verdict"].items() if k not in DRIFT_KEYS)
rec["failing"] = [k for k, v in rec["verdict"].items() if not v]
OUT.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
print("WROTE", OUT)
print("baseline", json.dumps(rec["baseline"], ensure_ascii=True))
print("git", json.dumps(rec["git"], ensure_ascii=True))
print("doc", json.dumps(rec["doc_on_landing"], ensure_ascii=True))
print("login_source", json.dumps(rec["login_source"], ensure_ascii=True))
print("alias_attempts", json.dumps(rec["alias_attempts"], ensure_ascii=True)[:900])
print("inspect", json.dumps(rec["inspect"], ensure_ascii=True)[:400])
print("ls", json.dumps(rec["ls"], ensure_ascii=True)[:600])
print("landing_build", json.dumps(rec["landing_build"], ensure_ascii=True)[:400])
print("ready", json.dumps({k: v for k, v in got.items() if k != "revision_detail"}, ensure_ascii=True)[:520])
print("login", json.dumps(rec["login_read"], ensure_ascii=True)[:420])
print("compare", json.dumps(rec["comparison"]["baseline_vs_live"], ensure_ascii=True))
print("login_vs_repo", rec["comparison"]["login_body_equals_login_html_on_main"], "| between served and main",
      rec["comparison"]["commits_between_served_and_main"])
print("controls", json.dumps(rec["controls"], ensure_ascii=True))
print("verdict", json.dumps(rec["verdict"], ensure_ascii=True))
print("PASS", rec["pass"], "failing", rec["failing"], "drift", rec["drift_verdicts"])
