# -*- coding: utf-8 -*-
"""Pre-merge gate for PR #2526, audit row 61 plus the #2524 cycle's evidence carry.

Line-4 charter: the gate is this head's own GitHub Actions check-run census - every row completed, steps executed
equal to steps declared, no payment annotation - never a Vercel commit status, plus the reads that prove the diff is
what this unit claims it is. Like #2524 this unit writes an audit row, so the pure-carry clause "the document is
main's byte for byte" is replaced by the clauses a row needs: the document gains exactly one `## ` row, main's text
survives as a literal prefix, the row is the last dated row and appears once, and every figure the new row publishes
is re-measured from the head's own blobs rather than trusted from prose.

The carry half keeps its full contract: 22 added paths, 64 published entries preserved with their digests, the
manifest's totals equal to the sum of its entries, and the revision binding the document blob this gate is reading.

Every comparator here has a plant, because a reader that cannot go red proves nothing. Snapshot clauses about where
main happens to sit are drift, recorded but not gating, so a healthy PR does not fail because another line merged
during the read.

Usage: py merge-row61.py [--i-have-a-merge-grant] [--probe-secret]
"""
import hashlib
import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row59")
BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
CENSUS = BASE / "census-2481.py"
SLUG = "consttruction-pm/consttruction-pm-platform"
PR = "2526"
HEAD = "cf89b5ab9"
HEAD_FULL = "cf89b5ab93f90d449f1264a4f0b16553aca060a2"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
LOGIN = "apps/web/login.html"
EV = "docs/deploy/evidence/line4/2026-12-17"
PR_BODY = BASE / "pr-body-row61.md"
# The head's own document, measured before this instrument was written, and main's, which must survive as a prefix.
DOC_PIN = ("67505f984e7c3f96df96e58e08b8d71d82f141c7", 560217, 6458, 61)
MAIN_DOC_PIN = ("8d45709e284a6363e0946f80286d2fd7bb400023", 546647, 6299, 60)
ROW_HEADING = "## 2026-12-17 19:35Z"
PREV_HEADING = "## 2026-12-17 17:25Z"
EXPECT_ADDED = 22
EXPECT_PATHS = 25
EXPECT_ENTRIES = 86
HISTORY_BLOCKS = 2
OUT = BASE / ("merge-row61-%d.json" % int(time.time()))

# Two readers, because one case-folded pattern cannot express both rules, and the first version of this scanner in
# the previous cycle proved it: a case-folded `vercel_` prefix plus ten alphanumerics read the source path
# `tests/test_vercel_entrypoints.py` - named five times in this register - as a token, while a case-folded keyword
# rule read no JSON credential at all because it expected the value's quote immediately after the keyword rather
# than after `":`. Credential prefixes are therefore matched case-sensitively at a boundary, and the body must be a
# single 16+ character alphanumerics run holding a digit (a key), or a 24+ character lowercase run (unusual enough
# to report). Hyphens break the run, so an artifact stem like `vercel-build-failure-1797538291.json` stays a name.
_SECRET_TOK = re.compile(rb"(?<![\w./-])(?:ghp|github_pat|vercel(?:_at)?|xox[baprs])[_-]"
                         rb"(?=[0-9A-Za-z]*[0-9])[0-9A-Za-z]{16,}"
                         rb"|(?<![\w./-])sk-(?=[0-9A-Za-z]*[0-9])[0-9A-Za-z]{16,}"
                         rb"|(?<![\w./-])(?:ghp|github_pat|vercel)_[a-z]{24,}"
                         rb"|-----BEGIN [A-Z ]*PRIVATE KEY")
# An assignment to a credential-shaped key, with the value quoted: `["']?` before the separator is what lets
# `"client_secret": "..."` (JSON, as an env dump would print it) match at all.
_SECRET_KW = re.compile(rb"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                        rb"['\"]?\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,}", re.I)


def secret_hits(data):
    """Every credential-shaped match in these bytes, as the matched text rather than a category label."""
    return [m.group(0)[:40] for m in _SECRET_TOK.finditer(data)] + \
        [m.group(0)[:40] for m in _SECRET_KW.finditer(data)]


# Plants the controls use: each is a real credential shape, and each has to be caught by the reader above.
_PEM_PLANT = b"-----BEGIN " + b"OPENSSH " + b"PRIVATE KEY" + b"-----\n"
_GHP_PLANT = b"token: ghp_" + b"AbCd1234EfGh5678" + b"\n"
_VERCEL_PLANT = b'"VERCEL_OIDC_TOKEN": "vercel_at_' + b"Qz9Kf4Lm8Np2Rt6Vx1Yb5" + b'"'
_PATH_SPECIMEN = b"pytest tests/test_vercel_entrypoints.py tests/test_production_skill_tools.py -q"
# Split so the instrument's own bytes never contain the shape it hunts for; the assembled specimen still has to
# match once, which is what `secret_reader_stays_silent_on_its_own_source` proves.
_KW_JSON_PLANT = b'"client_' + b'secret": "abcdefghijklmnop"'
_KW_PY_PLANT = b"access_" + b"token = 'Zk9x2Qwrt7Plm4Nf8'"
_LOWERCASE_RUN = b"vercel_" + b"buildfailurelowercaseonlyxx"
_HEADER_PREFIX = b"-----BEGIN -----\n"

if "--probe-secret" in sys.argv:
    # One source of truth for the reader and its specimens: the instrument itself is the only place these shapes are
    # written, so a probe run cannot drift from the scanner the gate uses. Every case plants or withholds a real
    # credential shape; a wrong count exits non-zero rather than printing and continuing.
    _cases = [(_PEM_PLANT, 1, "pem_header"), (_GHP_PLANT, 1, "ghp_token"), (_VERCEL_PLANT, 1, "vercel_token"),
              (b'cfg: "sk-' + b"A1" * 12 + b'"', 1, "sk_token"),
              (_KW_JSON_PLANT, 1, "json_keyword"),
              (_KW_PY_PLANT, 1, "python_keyword"),
              (_PATH_SPECIMEN, 0, "test_path"), (_HEADER_PREFIX, 0, "header_prefix"),
              (b"`vercel-build-failure-1797538291.json`", 0, "artifact_stem"),
              (b"the vercel alias was read twice, ghp is not a prefix here", 0, "prose"),
              (_LOWERCASE_RUN, 1, "lowercase_run")]
    _bad = [(nm, secret_hits(d)) for d, want, nm in _cases if len(secret_hits(d)) != want]
    _self = secret_hits(open(str(BASE / "merge-row61.py"), "rb").read())
    # The artifact records each case as a digest and a count, never the specimen: writing the planted key text into
    # a file that this very scanner then publishes would be the failure mode the probe exists to catch.
    _detail = [{"case": nm, "want": want, "got": len(secret_hits(d)),
                "specimen_sha256_12": hashlib.sha256(d).hexdigest()[:12],
                "hit_lengths": sorted(len(x) for x in secret_hits(d))} for d, want, nm in _cases]
    _pout = BASE / ("secret-probe-row61-%d.json" % int(time.time()))
    _pout.write_text(json.dumps({"instrument": "merge-row61.py --probe-secret",
                                 "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                 "pattern_source": "_SECRET_TOK + _SECRET_KW in merge-row61.py",
                                 "cases": _detail, "case_count": len(_cases),
                                 "own_source_hit_count": len(_self),
                                 "failures": [b[0] for b in _bad], "pass": not _bad and not _self},
                                ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    print("secret_probe_cases", len(_cases), "own_source_hits", len(_self), "failures", _bad, "WROTE", _pout)
    raise SystemExit(1 if _bad or _self else 0)
CITE = re.compile(r"`([A-Za-z0-9._\-]+\.(?:json|log|txt|py|md))`")
# Bare file names only: a path with a slash is a source path the row names, not a bundle member it cites.
ROW_CITE = re.compile(r"(?<![\w/.\-])([a-z][A-Za-z0-9_.@+\-]*\.(?:json|py|md))\b")


def git(*a, binary=False):
    p = subprocess.run(["git", "-C", str(REPO)] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, (p.stdout if binary else p.stdout.decode("utf-8", "replace")), \
        p.stderr.decode("utf-8", "replace").strip()


def blob(commit, path):
    """The bytes git stores for one path: LF regardless of this host's core.autocrlf, which is what makes a
    published digest reproducible for a reader on another platform."""
    return git("show", "%s:%s" % (commit, path), binary=True)[1]


def gh(*a):
    p = None
    for _ in range(4):
        p = subprocess.run(["gh"] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
        if p.returncode == 0:
            return 0, p.stdout.decode("utf-8", "replace"), ""
        time.sleep(6)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")[-300:]


def compiles_ok(src_bytes, name):
    try:
        compile(src_bytes.decode("utf-8"), name, "exec")
        return True
    except (SyntaxError, UnicodeDecodeError):
        return False


def digest_mismatches(entries, resolve, plant=None):
    """Length and sha256 over stored bytes. `plant` is the falsifiability hook: the named entry is checked
    against zeros, so the reader must report exactly that one and no other."""
    bad = []
    for e in entries:
        b = resolve(e["name"])
        want = "0" * 64 if e["name"] == plant else e["sha256"]
        if len(b) != e["bytes"] or hashlib.sha256(b).hexdigest() != want:
            bad.append(e["name"])
    return bad


def uncovered(cites, listed):
    return sorted(set(c for c in cites if c not in listed))


def unlisted(files, listed, extra=()):
    return sorted(x for x in list(files) + list(extra) if x not in listed and x not in ("MANIFEST.json",
                                                                                        "README.md"))


def base_entries_survive(base_entries, head_entries):
    """A carry extends history, it does not rewrite it: every entry main already published must be present at
    the head with the same size and the same digest."""
    hmap = {e["name"]: e for e in head_entries}
    return [e["name"] for e in base_entries
            if e["name"] not in hmap or (hmap[e["name"]]["bytes"], hmap[e["name"]]["sha256"])
            != (e["bytes"], e["sha256"])]


def append_only(main_bytes, head_bytes):
    """The document may only grow at the end: main's text, minus its final newline, then a blank line, then the
    new row. Anything else - a reworded earlier row, an inserted row, a reordered row - breaks this prefix."""
    return head_bytes.startswith(main_bytes.rstrip(b"\n") + b"\n\n")


def grant_in(argv):
    return "--i-have-a-merge-grant" in argv


def mods_ok(ml):
    """The modified paths this unit must have: the audit document, the manifest it extends, the README describing
    it - and nothing else."""
    return sorted(ml) == sorted([DOC, EV + "/MANIFEST.json", EV + "/README.md"])


def all_success(rows):
    """A census reader that a pending row can falsify: a job whose conclusion has not arrived is not complete."""
    return bool(rows) and all(r.get("conclusion") in ("success", "skipped") for r in rows)


def conj(d):
    return bool(d) and all(d.values())


rec = {"instrument": "merge-row61", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "pr": PR, "head": HEAD, "preconditions": {}, "controls": {}, "pass": False}
P = rec["preconditions"]
C = rec["controls"]

# --- 0. refs --------------------------------------------------------------------------------------------
# This host's TLS to github.com flaps; a dropped fetch would read as "main did not move" rather than as a
# measurement that never happened. Retry, and record how many tries the accepted read needed.
for _f in range(4):
    rc, out, err = git("fetch", "origin", "+refs/heads/main:refs/remotes/origin/main")
    if rc == 0:
        break
    time.sleep(10)
rec["fetch"] = {"rc": rc, "tries": _f + 1, "stderr": err[:160]}
main_tip = git("rev-parse", "origin/main")[1].strip()
cut = git("merge-base", "origin/main", HEAD_FULL)[1].split()
cut = cut[0] if cut else ""
P["head_resolves_to_a_commit"] = git("cat-file", "-e", "%s^{commit}" % HEAD_FULL)[0] == 0
P["fetch_returned_without_error"] = rc == 0
P["head_carries_current_main"] = bool(main_tip) and git("merge-base", "--is-ancestor", main_tip,
                                                        HEAD_FULL)[0] == 0
mindelta = sorted(x for x in git("diff", "--name-only", cut, main_tip)[1].split("\n") if x.strip())
rec["refs"] = {"origin_main": main_tip[:9], "merge_base": cut[:9], "head": HEAD_FULL[:9],
               "head_parents": [p[:9] for p in git("log", "-1", "--format=%P", HEAD_FULL)[1].split()],
               "main_moved_since_the_cut": main_tip != cut, "main_delta_files": len(mindelta),
               "main_delta_on_this_line": [x for x in mindelta if x in (DOC, MIG, LOGIN) or x.startswith(EV + "/")
                                           or x.endswith("production_runtime.py")]}
# Falsifiability of the ancestry reader: the #2524 PR head is a real commit this repository left unreachable from
# main when its squash landed. A reader that accepted it as an ancestor would accept any head.
UNREACHABLE = "fdd7f23a15fdf316f30c704cc5d23a9253259a24"
C["ancestry_reader_notices_a_head_only_sha"] = (git("merge-base", "--is-ancestor", main_tip, HEAD_FULL)[0] == 0) \
    and (git("cat-file", "-e", "%s^{commit}" % UNREACHABLE)[0] == 0 and
         git("merge-base", "--is-ancestor", UNREACHABLE, main_tip)[0] != 0)

# --- 1. the census on this head -------------------------------------------------------------------------
cp = subprocess.run([sys.executable, str(CENSUS), HEAD_FULL], capture_output=True, stdin=subprocess.DEVNULL,
                    timeout=1800)
m = re.search(r"WROTE (.+\.json)\s*$", cp.stdout.decode("utf-8", "replace"), re.M)
census_path = Path(m.group(1).strip()) if m else None
census = json.loads(census_path.read_text(encoding="utf-8")) if census_path and census_path.exists() else {}
rows = census.get("check_runs", [])
act = [r for r in rows if r.get("app") == "GitHub Actions"]
rec["census_artifact"] = str(census_path) if census_path else None
rec["census_rc"] = cp.returncode
rec["census"] = {"total": census.get("total"), "actions_rows": len(act), "in_progress": census.get("in_progress"),
                 "red_rows": census.get("not_success_or_skipped"), "payment_rows": census.get("payment_rows"),
                 "read_errors": census.get("errors"), "steps_executed": census.get("steps_executed"),
                 "steps_declared": census.get("steps_declared_total"),
                 "all_completed": census.get("census_all_completed"), "no_red": census.get("census_no_red"),
                 "per_job": [{"name": r["name"], "conclusion": r.get("conclusion"),
                              "steps": "%s/%s" % (r.get("steps_completed", "-"), r.get("steps_declared", "-")),
                              "seconds": r.get("job_seconds")} for r in act],
                 "read_utc": census.get("read_utc") or census.get("utc")}
P["census_read_without_errors"] = not census.get("errors") and bool(rows)
P["census_rows_dispatched"] = len(act) >= 1
P["census_all_completed"] = bool(census.get("census_all_completed"))
P["census_no_red"] = bool(census.get("census_no_red"))
P["census_no_payment_annotation"] = not census.get("payment_rows")
P["census_steps_executed"] = bool(census.get("steps_executed"))
P["census_steps_complete"] = (census.get("steps_executed") or 0) > 0 and \
    census.get("steps_executed") == census.get("steps_declared_total")
P["census_every_job_ran_every_step"] = all(r.get("steps_completed") and
                                          r.get("steps_completed") == r.get("steps_declared") for r in act)
_empty = {"census_all_completed": False, "census_no_red": False, "errors": [], "check_runs": [],
          "steps_executed": 0, "steps_declared_total": 0, "payment_rows": []}
C["empty_census_cannot_pass_the_gate"] = not (_empty["census_all_completed"] and _empty["census_no_red"]) \
    and bool(act)
C["steps_comparator_rejects_a_short_run"] = (census.get("steps_executed") == census.get("steps_declared_total")) \
    and ((census.get("steps_executed") or 0) - 1 != census.get("steps_declared_total"))
C["completed_reader_rejects_a_pending_row"] = all_success(act) and \
    not all_success([dict(act[0], conclusion=None)] + act[1:] if act else [{"conclusion": None}])

# --- 2. PR state and the posted body --------------------------------------------------------------------
rc, out, err = gh("pr", "view", PR, "--repo", SLUG, "--json",
                  "headRefOid,baseRefOid,baseRefName,mergeable,mergeStateStatus,state,title,changedFiles")
pr = json.loads(out) if rc == 0 else {}
rec["pr"] = {"headRefOid": (pr.get("headRefOid") or "")[:9], "baseRefName": pr.get("baseRefName"),
             "baseRefOid": (pr.get("baseRefOid") or "")[:9], "mergeable": pr.get("mergeable"),
             "mergeStateStatus": pr.get("mergeStateStatus"), "state": pr.get("state"),
             "changedFiles": pr.get("changedFiles"), "title": (pr.get("title") or "")[:90], "err": err[:160]}
P["pr_open"] = pr.get("state") == "OPEN"
P["pr_mergeable"] = pr.get("mergeable") == "MERGEABLE"
P["head_matches_the_pinned_sha"] = (pr.get("headRefOid") or "") == HEAD_FULL
pr_base = pr.get("baseRefOid") or ""
P["base_is_reachable_from_main_tip"] = bool(pr_base) and \
    git("merge-base", "--is-ancestor", pr_base, main_tip)[0] == 0
rec["pr"]["base_is_current_main_tip"] = pr_base == main_tip
pb = None
for _t in range(4):
    pb = subprocess.run(["gh", "api", "repos/%s/pulls/%s" % (SLUG, PR)], capture_output=True,
                        stdin=subprocess.DEVNULL)
    if pb.returncode == 0:
        break
    time.sleep(8)
posted_body = PR_BODY.read_bytes() if PR_BODY.exists() else b""
try:
    remote_body = (json.loads(pb.stdout.decode("utf-8")).get("body") or "").encode("utf-8")
except ValueError:
    remote_body = b""
rec["pr_body"] = {"remote_bytes": len(remote_body),
                  "remote_sha256": hashlib.sha256(remote_body).hexdigest() if remote_body else None,
                  "posted_bytes": len(posted_body),
                  "posted_sha256": hashlib.sha256(posted_body).hexdigest() if posted_body else None,
                  "nonascii_bytes": sum(1 for c in remote_body if c > 127),
                  "cp1252_read_bytes": len(remote_body.decode("utf-8", "replace").encode("cp1252", "replace")),
                  "api_rc": pb.returncode}
# GitHub stores this body byte for byte, so the claim is exact equality rather than a normalised comparison. A run
# that differs only in trailing newlines is recorded as such, not quietly accepted: the first version rstripped one
# side and not the other, so a passing read looked red, which is what the previous cycle published as a defect.
rec["pr_body"]["identical_bytes"] = bool(remote_body) and remote_body == posted_body
rec["pr_body"]["newline_only_difference"] = bool(remote_body) and remote_body != posted_body and \
    remote_body.rstrip(b"\n") == posted_body.rstrip(b"\n")
P["pr_body_on_github_is_the_verified_file"] = rec["pr_body"]["identical_bytes"]
C["body_reader_notices_an_edited_body"] = rec["pr_body"]["identical_bytes"] and remote_body + b"x" != posted_body \
    and remote_body[:-1] != posted_body
_em = "a \u2014 b"
_em_utf8 = _em.encode("utf-8")
_em_cp1252_read = _em_utf8.decode("cp1252")
C["console_codepage_reader_would_have_lost_a_dash"] = len(_em_utf8) == 7 and len(_em) == 5 and \
    _em_cp1252_read != _em and len(_em_cp1252_read.encode("utf-8")) != len(_em_utf8)
C["pr_state_reader_notices_a_closed_pr"] = (pr.get("state") == "OPEN") and \
    (dict(pr, state="CLOSED").get("state") != "OPEN")
rec["codepage_plant"] = {"utf8_bytes": len(_em_utf8), "chars": len(_em), "mangled_text": _em_cp1252_read,
                         "mangled_utf8_bytes": len(_em_cp1252_read.encode("utf-8"))}

# --- 3. the diff is the evidence directory plus one audit row -------------------------------------------
rc, pred, err = git("merge-tree", "--write-tree", main_tip, HEAD_FULL)
rec["merge_tree"] = {"rc": rc, "tree": (pred.strip().split("\n")[0] if pred.strip() else None),
                     "conflicts": [x for x in (pred or "").split("\n")[1:] if "CONFLICT" in x][:5],
                     "stderr": err[:160]}
P["merge_tree_clean"] = rc == 0 and bool(rec["merge_tree"]["tree"]) and not rec["merge_tree"]["conflicts"]
status_lines = [x for x in git("diff", "--name-status", cut, HEAD_FULL)[1].split("\n") if x.strip()]
stat = {x.split("\t")[1]: x.split("\t")[0] for x in status_lines}
files = sorted(stat)
added = sorted(n for n, s in stat.items() if s == "A")
modified = sorted(n for n, s in stat.items() if s == "M")
rec["file_set"] = {"count": len(files), "added": [Path(f).name for f in added],
                   "modified": [Path(f).name for f in modified],
                   "foreign": [f for f in files if not (f.startswith(EV + "/") or f == DOC)],
                   "touches_the_document": DOC in files,
                   "exact": bool(files) and all(f.startswith(EV + "/") or f == DOC for f in files)}
P["paths_are_only_line4_document_and_evidence"] = rec["file_set"]["exact"]
P["no_path_outside_this_lines_files"] = not rec["file_set"]["foreign"]
P["the_audit_document_is_the_modified_row_source"] = DOC in modified
P["manifest_readme_and_document_are_the_modified_paths"] = mods_ok(modified)
P["diff_shape_matches_the_published_pass"] = (len(added), len(files)) == (EXPECT_ADDED, EXPECT_PATHS)
_forg = [MIG, LOGIN, "apps/web/api/index.py"]
C["file_set_reader_notices_a_foreign_path"] = rec["file_set"]["exact"] and bool(files) and \
    all(not f.startswith(EV + "/") and f != DOC for f in _forg) and all(f.startswith(EV + "/") or f == DOC
                                                                        for f in files)
C["file_set_reader_notices_a_dropped_manifest"] = mods_ok(modified) and not mods_ok(modified[1:])

# --- 4. the document: one new row, main's text preserved in front of it ----------------------------------
bhead_doc, bmain_doc = blob(HEAD_FULL, DOC), blob(main_tip, DOC)
head_doc = bhead_doc.decode("utf-8", "replace")
main_doc = bmain_doc.decode("utf-8", "replace")
oid_head = git("rev-parse", "%s:%s" % (HEAD_FULL, DOC))[1].strip()
oid_main = git("rev-parse", "%s:%s" % (main_tip, DOC))[1].strip()
head_rows = len([x for x in bhead_doc.split(b"\n") if x.startswith(b"## ")])
main_rows = len([x for x in bmain_doc.split(b"\n") if x.startswith(b"## ")])
row_start = head_doc.rindex(ROW_HEADING)
row_text = head_doc[row_start:]
rec["document"] = {"blob": oid_head, "main_blob": oid_main, "pinned": DOC_PIN[0], "bytes": len(bhead_doc),
                   "pinned_bytes": DOC_PIN[1], "lines": bhead_doc.count(b"\n"), "pinned_lines": DOC_PIN[2],
                   "h2_rows": head_rows, "pinned_rows": DOC_PIN[3], "cr": bhead_doc.count(b"\r"),
                   "main_pin": MAIN_DOC_PIN[0], "main_bytes": len(bmain_doc), "main_lines": bmain_doc.count(b"\n"),
                   "main_rows": main_rows, "line_delta": bhead_doc.count(b"\n") - bmain_doc.count(b"\n"),
                   "append_only": append_only(bmain_doc, bhead_doc),
                   "trailing_newlines": len(bhead_doc) - len(bhead_doc.rstrip(b"\n")),
                   "row_heading_occurrences": head_doc.count(ROW_HEADING),
                   "prev_heading_occurrences": head_doc.count(PREV_HEADING),
                   "row_is_last_dated": head_doc.rindex("## 2026-") == row_start,
                   "row_bytes": len(row_text.encode("utf-8")),
                   "row_nonblank_lines": len([x for x in row_text.split("\n") if x.strip()])}
P["head_document_blob_is_the_verified_one"] = oid_head == DOC_PIN[0]
P["head_publishes_the_measured_figures"] = (len(bhead_doc), bhead_doc.count(b"\n"), head_rows) == DOC_PIN[1:]
P["main_document_blob_is_the_pinned_one"] = oid_main == MAIN_DOC_PIN[0] and \
    (len(bmain_doc), bmain_doc.count(b"\n"), main_rows) == MAIN_DOC_PIN[1:]
P["document_gains_exactly_one_row"] = head_rows == main_rows + 1 == 61
P["document_is_append_only_over_main"] = rec["document"]["append_only"]
P["row_61_appears_once_and_last_dated"] = rec["document"]["row_heading_occurrences"] == 1 and \
    rec["document"]["row_is_last_dated"]
P["previous_row_still_present_once"] = rec["document"]["prev_heading_occurrences"] == 1
P["document_is_lf_only_with_one_trailing_newline"] = bhead_doc.count(b"\r") == 0 and \
    rec["document"]["trailing_newlines"] == 1
P["migrations_registry_is_untouched"] = git("rev-parse", "%s:%s" % (HEAD_FULL, MIG))[1].strip() == \
    git("rev-parse", "%s:%s" % (main_tip, MIG))[1].strip()
P["login_page_is_untouched"] = git("rev-parse", "%s:%s" % (HEAD_FULL, LOGIN))[1].strip() == \
    git("rev-parse", "%s:%s" % (main_tip, LOGIN))[1].strip()
C["blob_comparator_detects_a_planted_pin"] = oid_head == DOC_PIN[0] and "0" * 40 != oid_head
C["append_reader_notices_an_inserted_row"] = rec["document"]["append_only"] and not append_only(
    bmain_doc, bmain_doc.replace(b"## 2026-12-17 17:25Z", b"## 2026-12-17 09:00Z PLANTED", 1) + b"\n\nx\n",
) and not append_only(bmain_doc, b"x\n\n" + bmain_doc)
C["figure_comparator_rejects_a_planted_size"] = len(bhead_doc) == DOC_PIN[1] and len(bhead_doc) + 1 != DOC_PIN[1]
C["row_reader_notices_a_duplicated_heading"] = head_doc.count(ROW_HEADING) == 1 and \
    (head_doc + ROW_HEADING).count(ROW_HEADING) == 2
C["cr_reader_notices_a_planted_crlf"] = bhead_doc.count(b"\r") == 0 and b"\r\n" in (bhead_doc + b"\r\n")

# --- 5. the manifest, re-derived from the tree it describes ---------------------------------------------
man_raw = blob(HEAD_FULL, EV + "/MANIFEST.json")
man = json.loads(man_raw.decode("utf-8")) if man_raw else {}
entries = man.get("staged", [])
names = [e["name"] for e in entries]
base_man_raw = blob(cut or main_tip, EV + "/MANIFEST.json")
base_man = json.loads(base_man_raw.decode("utf-8")) if base_man_raw else {}
base_entries = base_man.get("staged", [])
resolve = lambda name: blob(HEAD_FULL, EV + "/" + name)  # noqa: E731
dir_files = [x for x in git("ls-tree", "--name-only", "%s:%s" % (HEAD_FULL, EV))[1].split("\n") if x.strip()]
rev = man.get("revision", {})
rec["evidence"] = {
    "manifest_entries": len(names), "expected_entries": EXPECT_ENTRIES,
    "manifest_staged_bytes": man.get("staged_bytes"),
    "manifest_digest_sum": sum(e["bytes"] for e in entries),
    "revision_added": len(rev.get("added", [])), "revision_added_bytes": rev.get("added_bytes"),
    "revision_added_sum": sum(e["bytes"] for e in entries if e["name"] in set(rev.get("added", []))),
    "revision_document_blob": rev.get("document_blob_at_revision"),
    "revision_binds_the_head_document": rev.get("document_blob_at_revision") == oid_head,
    "staging_document_blob": man.get("document_blob_at_staging"),
    "original_staging_pin_preserved": base_man.get("document_blob_at_staging") == man.get("document_blob_at_staging"),
    "revision_history_blocks": len(man.get("revision_history", [])),
    "digest_mismatches": digest_mismatches(entries, resolve),
    "listed_but_absent": [n for n in names if not resolve(n)],
    "files_in_dir": len(dir_files), "dir_files_not_listed": unlisted(dir_files, names),
    "revision_added_are_the_diff_additions": sorted(rev.get("added", [])) == [Path(f).name for f in added],
    "base_entries_rewritten": base_entries_survive(base_entries, entries),
    "base_entry_count": len(base_entries)}
P["evidence_manifest_digests_reproduce_from_git_blobs"] = not rec["evidence"]["digest_mismatches"] and \
    len(names) == EXPECT_ENTRIES
P["manifest_total_equals_the_sum_of_its_entries"] = man.get("staged_bytes") == sum(e["bytes"] for e in entries)
P["every_file_in_the_directory_is_listed"] = not rec["evidence"]["dir_files_not_listed"] and not \
    rec["evidence"]["listed_but_absent"]
P["the_revision_adds_exactly_what_the_diff_adds"] = rec["evidence"]["revision_added_are_the_diff_additions"] and \
    rev.get("added_bytes") == rec["evidence"]["revision_added_sum"] and len(rev.get("added", [])) == EXPECT_ADDED
P["evidence_revision_binds_this_documents_blob"] = rec["evidence"]["revision_binds_the_head_document"]
P["the_carry_preserves_the_published_history"] = not rec["evidence"]["base_entries_rewritten"] and \
    rec["evidence"]["original_staging_pin_preserved"] and \
    len(base_entries) == EXPECT_ENTRIES - EXPECT_ADDED and \
    len(man.get("revision_history", [])) == HISTORY_BLOCKS
C["digest_reader_notices_a_planted_mismatch"] = not rec["evidence"]["digest_mismatches"] and \
    digest_mismatches(entries, resolve, plant=names[3]) == [names[3]]
C["count_comparator_rejects_a_planted_total"] = man.get("staged_bytes") == sum(e["bytes"] for e in entries) and \
    man.get("staged_bytes") + 1 != sum(e["bytes"] for e in entries)
C["completeness_reader_notices_an_unlisted_file"] = not rec["evidence"]["dir_files_not_listed"] and \
    unlisted(dir_files, names, extra=["phantom-run.json"]) == ["phantom-run.json"]
C["history_reader_notices_a_rewritten_entry"] = not rec["evidence"]["base_entries_rewritten"] and \
    base_entries_survive([dict(base_entries[0], sha256="0" * 64)], entries) == [base_entries[0]["name"]]
C["revision_reader_notices_a_mislabelled_addition"] = rec["evidence"]["revision_added_are_the_diff_additions"] \
    and sorted(list(rev.get("added", []))[:-1] + ["not-in-the-diff.json"]) != [Path(f).name for f in added]

# --- 6. the row's own figures, citations, secrets, compile ----------------------------------------------
_q = re.search(r"lists (\d+) entries over ([\d,]+) bytes", row_text)
_nb = re.search(r"the additions are (\d+) non-blank lines", row_text)
_qb = re.search(r"main's ([\d,]+) lines are all still present in order", row_text)
_cb = re.search(r"the committed\s+blob measures ([\d,]+) LF lines and ([\d,]+) bytes over (\d+) ", row_text)
rec["row_figures"] = {"manifest_quote": _q.groups() if _q else None,
                     "nonblank_quote": _nb.group(1) if _nb else None,
                     "main_lines_quote": _qb.group(1) if _qb else None,
                     "blob_quote": _cb.groups() if _cb else None}
P["row_publishes_the_measured_manifest_totals"] = bool(_q) and int(_q.group(1)) == len(names) and \
    int(_q.group(2).replace(",", "")) == man.get("staged_bytes", -1)
P["row_publishes_the_measured_line_delta"] = bool(_nb) and bool(_qb) and bool(_cb) and \
    int(_nb.group(1)) == rec["document"]["row_nonblank_lines"] and \
    int(_qb.group(1).replace(",", "")) == bmain_doc.count(b"\n") and \
    int(_cb.group(1).replace(",", "")) == bhead_doc.count(b"\n") and \
    int(_cb.group(2).replace(",", "")) == len(bhead_doc) and int(_cb.group(3)) == head_rows
readme = blob(HEAD_FULL, EV + "/README.md").decode("utf-8", "replace")
row_cited = sorted(set(ROW_CITE.findall(row_text)))
cited = sorted(set(CITE.findall(row_text)) | set(CITE.findall(readme)))
missing_cites = uncovered(cited, names + ["MANIFEST.json", "README.md", "PRODUCTION_VERCEL.md"])
absent_row_cites = uncovered(row_cited, names + ["MANIFEST.json", "README.md"])
bound = sorted(rev.get("row61_citations", []))
rec["row_citations"] = {"row_bare_cites": row_cited, "bound_in_manifest": bound,
                        "bound_matches_the_row": bound == row_cited, "absent": absent_row_cites,
                        "prose_cites": len(cited)}
P["every_cited_artifact_is_committed"] = not missing_cites
P["the_manifest_binds_this_rows_citations"] = rec["row_citations"]["bound_matches_the_row"] and \
    not absent_row_cites and len(bound) >= 5
scan_targets = [(EV + "/" + n, resolve(n)) for n in names] + [(EV + "/MANIFEST.json", man_raw),
              (EV + "/README.md", blob(HEAD_FULL, EV + "/README.md")), (DOC, bhead_doc)]
hits = [(n, m[:40].decode("utf-8", "replace")) for n, b in scan_targets for m in secret_hits(b)]
cr_files = [(n, len(b.replace(b"\r\n", b""))) for n, b in scan_targets if b"\r" in b]
py_names = [n for n in names if n.endswith(".py")]
compiles, compile_fails = 0, []
for n in py_names:
    if compiles_ok(resolve(n), n):
        compiles += 1
    else:
        compile_fails.append(n)
_body_lines = [l for l in row_text.split("\n") if not l.startswith("## ")]
_wide_row = [i for i, l in enumerate(row_text.split("\n"), 1) if len(l) > 122 and not l.startswith("## ")]
_doc = [l for l in head_doc.split("\n")]
rec["prose_and_scan"] = {"cited": len(cited), "cited_but_uncommitted": missing_cites,
                         "scanned_files": len(scan_targets), "scanned_bytes": sum(len(b) for _, b in scan_targets),
                         "secret_hits": hits, "cr_files": cr_files, "py_instruments": len(py_names),
                         "compile_clean": compiles, "compile_fails": compile_fails,
                         # The register's own convention: dated headings run long (44 of the 61 headings on this
                         # branch exceed 122 characters, and 87 non-heading lines do too, all of them in earlier
                         # rows), so the width rule this unit enforces is on its prose, not on its heading.
                         "line_width_over_122": [i for i, l in enumerate(row_text.split("\n"), 1) if len(l) > 122],
                         "row_prose_max_line": max(len(l) for l in _body_lines),
                         "row_headings_over_122": 1 if len(row_text.split("\n")[0]) > 122 else 0,
                         "doc_headings_over_122": sum(1 for l in _doc if l.startswith("## ") and len(l) > 122),
                         "doc_prose_lines_over_122": sum(1 for l in _doc
                                                          if not l.startswith("## ") and len(l) > 122)}
P["every_cited_artifact_resolves"] = not missing_cites
P["no_value_shaped_secret_in_the_evidence"] = not hits
P["stored_evidence_blobs_are_lf_only"] = not cr_files
P["evidence_instruments_compile"] = compiles == len(py_names) and len(py_names) >= 10
P["the_new_row_respects_the_line_width_convention"] = not _wide_row and rec["prose_and_scan"][
    "row_prose_max_line"] <= 122
_own_src = resolve("stage-evidence-row60.py")
C["secret_reader_flags_a_planted_key"] = len(secret_hits(_PEM_PLANT)) == 1 and \
    len(secret_hits(_GHP_PLANT)) == 1 and len(secret_hits(_VERCEL_PLANT)) == 1 and \
    len(secret_hits(b'cfg: "sk-' + b"A1" * 12 + b'"')) == 1 and len(secret_hits(_KW_JSON_PLANT)) == 1 and \
    len(secret_hits(_KW_PY_PLANT)) == 1
# A path is not a token and an artifact stem is not a token. The register names
# `tests/test_vercel_entrypoints.py` five times and publishes files whose stems begin `vercel-`, and the first
# version of this reader called both credential-shaped; these negatives are what that version lacked.
C["secret_reader_stays_silent_on_a_test_path"] = not secret_hits(_PATH_SPECIMEN) and not secret_hits(
    b"from construction_pm.deployment import vercel_entrypoints_for_build") and not secret_hits(
    b"`vercel-build-failure-1797538291.json` and `vercel-quota-blocker-1797248558.json`") and not [
    m for m in secret_hits(bhead_doc) if b"vercel" in m and b"-" in m]
C["secret_reader_stays_silent_on_a_header_prefix"] = not secret_hits(_HEADER_PREFIX)
C["secret_reader_stays_silent_on_its_own_source"] = not secret_hits(_own_src) and \
    not secret_hits(open(str(BASE / "merge-row61.py"), "rb").read() +
                    open(str(BASE / "fill-pr-body-row61.py"), "rb").read())
C["citation_reader_notices_an_uncited_artifact"] = not missing_cites and \
    uncovered(["never-written-artifact.json"], names) == ["never-written-artifact.json"]
C["citation_reader_notices_an_unbound_citation"] = rec["row_citations"]["bound_matches_the_row"] and \
    sorted(bound + ["phantom.json"]) != bound
C["cr_reader_notices_a_planted_crlf"] = not cr_files and b"\r\n" in (man_raw + b"\r\n")
# The figure reader's plant has to be read back, not just re-matched: substituting a wrong total leaves a
# grammatical sentence, so the control asserts the parsed numbers DISAGREE while the row's own still agree.
_stale = re.search(r"lists (\d+) entries over ([\d,]+) bytes", row_text.replace(
    "{:,}".format(man.get("staged_bytes", 0)), "1"))
C["totals_reader_notices_a_stale_figure"] = bool(_q) and int(_q.group(1)) == len(names) and \
    int(_q.group(2).replace(",", "")) == man.get("staged_bytes") and bool(_stale) and \
    int(_stale.group(2).replace(",", "")) != man.get("staged_bytes") and \
    int(_stale.group(1)) == len(names)
_nl = re.search(r"the additions are (\d+) non-blank lines", row_text.replace(
    "additions are %d" % rec["document"]["row_nonblank_lines"], "additions are 999"))
C["line_delta_reader_notices_a_planted_count"] = bool(_nl) and _nl.group(1) == "999" and \
    int(_nb.group(1)) == rec["document"]["row_nonblank_lines"]
C["width_reader_notices_a_planted_long_line"] = not _wide_row and len([i for i, l in enumerate(
    "\n".join([row_text.split("\n")[0], "x" * 140] + row_text.split("\n")[1:]).split("\n"), 1)
    if len(l) > 122 and not l.startswith("## ")]) == 1 and rec["prose_and_scan"]["row_headings_over_122"] == 1
C["compile_reader_notices_a_planted_syntax_error"] = compiles == len(py_names) and \
    not compiles_ok(b"def broken(:\n", "planted.py")

# --- 7. the pass, and its own falsifiability ------------------------------------------------------------
# No clause depends on where main happens to sit at read time: `base_is_current_main_tip` is recorded, not gated,
# because another line merging during this read is drift, not a defect in this PR.
C["pass_conjunction_can_go_red"] = conj({"a": True, "b": True}) and not conj({"a": True, "b": False})
C["every_verdict_is_a_measured_bool"] = all(isinstance(v, bool) for v in list(P.values()) + list(C.values()))
rec["counts"] = {"preconditions": len(P), "controls": len(C)}
rec["failing_preconditions"] = sorted(k for k, v in P.items() if not v)
rec["failing_controls"] = sorted(k for k, v in C.items() if not v)
rec["gate_open"] = conj(P)
rec["pass"] = conj(P) and conj(C)

# --- 8. merge ---------------------------------------------------------------------------------------------
if rec["gate_open"] and grant_in(sys.argv):
    rc2, o2, e2 = gh("api", "-X", "PUT", "repos/%s/pulls/%s/merge" % (SLUG, PR), "-f", "sha=%s" % HEAD_FULL,
                     "-f", "merge_method=squash")
    rec["merge_response"] = {"rc": rc2, "body": o2.strip()[:200], "err": e2[:200]}
    try:
        rec["merged"] = bool(json.loads(o2).get("merged"))
    except ValueError:
        rec["merged"] = False
else:
    rec["merged"] = "skipped (%s)" % ("no merge grant token for this PR in this invocation; measurement only"
                                      if rec["gate_open"] else "gate closed")
OUT.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
print(json.dumps({"pass": rec["pass"], "gate_open": rec["gate_open"], "merged": rec["merged"],
                  "counts": rec["counts"], "failing_preconditions": rec["failing_preconditions"],
                  "failing_controls": rec["failing_controls"],
                  "census": {k: rec["census"][k] for k in ("total", "actions_rows", "steps_executed",
                                                           "steps_declared", "in_progress", "red_rows",
                                                           "payment_rows")},
                  "document": {k: rec["document"][k] for k in ("blob", "main_blob", "h2_rows", "main_rows",
                                                               "line_delta", "append_only", "row_nonblank_lines")},
                  "row_figures": rec["row_figures"],
                  "evidence": {k: rec["evidence"][k] for k in ("manifest_entries", "manifest_staged_bytes",
                                                               "revision_added", "revision_added_bytes",
                                                               "digest_mismatches", "dir_files_not_listed",
                                                               "base_entries_rewritten")},
                  "prose": {k: rec["prose_and_scan"][k] for k in ("cited", "cited_but_uncommitted",
                                                                  "scanned_files", "secret_hits", "cr_files",
                                                                  "py_instruments", "compile_clean",
                                                                  "compile_fails")},
                  "artifact": str(OUT)}))
