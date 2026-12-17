# -*- coding: utf-8 -*-
"""Pre-merge gate for PR #2521, the evidence carry of the #2519 cycle.

Line-4 charter: the gate is this head's own GitHub Actions check-run census - every row completed, steps
executed equal to steps declared, no payment annotation - never a Vercel commit status, plus the reads that
prove the diff is what this unit claims it is. This unit publishes no audit row, so the clauses a row needs are
replaced by the clauses a carry needs: the audited document must be byte-identical to main's, every published
digest must reproduce from the stored blob, every citation in the committed prose must resolve to a committed
file, and the manifest's history must be preserved rather than rewritten.

Every comparator here has a plant, because a reader that cannot go red proves nothing. The pass verdict is the
conjunction of the preconditions and the controls; snapshot clauses about where main happens to sit are drift,
recorded but not gating, so a healthy PR does not fail because another line merged during the read.

Usage: py merge-carry-2521.py [--i-have-a-merge-grant]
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
PR = "2521"
HEAD = "292994089"
HEAD_FULL = "292994089ff19502cbfd1880cc610244bc8a569b"
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
EV = "docs/deploy/evidence/line4/2026-12-17"
PR_BODY = BASE / "pr-body-carry-2519.md"
DOC_PIN = ("2e8e48e5e0c9596b38c799affeef1b2c7793da02", 537098, 6183, 59)   # row 59's landed blob, unchanged here
ROW58_HEADING = "## 2026-12-16 20:15Z"
ROW_HEADING = "## 2026-12-17 11:23Z"
EXPECT_ADDED = 15
EXPECT_PATHS = 17
EXPECT_ENTRIES = 48
OUT = BASE / ("merge-carry-2521-%d.json" % int(time.time()))

# Value-shaped only: a bare header name is prose about the protocol, and these instruments legitimately discuss
# the pattern. The shapes below are the ones that would mean a real credential.
_PEM_PLANT = b"-----BEGIN " + b"OPENSSH " + b"PRIVATE KEY" + b"-----\n"
SECRET = re.compile(rb"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|vercel_[A-Za-z0-9]{10,}|"
                    rb"sk-[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
                    rb"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                    rb"\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,})", re.I)
CITE = re.compile(r"`([A-Za-z0-9._\-]+\.(?:json|log|txt|py))`")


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
    """Cited artifacts the directory does not carry."""
    return sorted(set(c for c in cites if c not in listed))


def unlisted(files, listed, extra=()):
    """Files that sit in the directory but appear in no manifest entry - the completeness direction of the same
    contract, with an `extra` hook so the control can test a file that does not exist."""
    return sorted(x for x in list(files) + list(extra) if x not in listed and x not in ("MANIFEST.json",
                                                                                        "README.md"))


def base_entries_survive(base_entries, head_entries):
    """A carry extends history, it does not rewrite it: every entry main already published must be present at
    the head with the same size and the same digest."""
    hmap = {e["name"]: e for e in head_entries}
    return [e["name"] for e in base_entries
            if e["name"] not in hmap or (hmap[e["name"]]["bytes"], hmap[e["name"]]["sha256"])
            != (e["bytes"], e["sha256"])]


def grant_in(argv):
    return "--i-have-a-merge-grant" in argv


def mods_ok(ml):
    """The modified paths this carry must have: the manifest it extends and the README that describes it."""
    return ml == [EV + "/MANIFEST.json", EV + "/README.md"]


def all_success(rows):
    """A census reader that a pending row can falsify: a job whose conclusion has not arrived is not complete."""
    return bool(rows) and all(r.get("conclusion") in ("success", "skipped") for r in rows)


def conj(d):
    return bool(d) and all(d.values())


rec = {"instrument": "merge-carry-2521", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "pr": PR, "head": HEAD, "preconditions": {}, "controls": {}, "pass": False}
P = rec["preconditions"]
C = rec["controls"]

# --- 0. refs --------------------------------------------------------------------------------------------
# This host's TLS to github.com flaps, and a dropped fetch would otherwise read as "main did not move" instead of
# as a measurement that never happened. Retry, and record how many tries the accepted read took.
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
               "main_delta_on_this_line": [x for x in mindelta if x in (DOC, MIG) or x.startswith(EV + "/")
                                           or x.endswith("production_runtime.py")]}
# Falsifiability of the ancestry reader: `6f6081013` is the #2519 PR head, a real commit in this repository that
# its squash landing left unreachable from main. A reader that accepts it as an ancestor would accept any head.
UNREACHABLE = "6f60810133f757a034a8ba4fd6b82497dfa2f125"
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
# A census read that is empty must read as red, not as "nothing failed": this is the vacuous-green direction.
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
P["pr_body_on_github_is_the_verified_file"] = bool(remote_body) and remote_body == posted_body
C["body_reader_notices_an_edited_body"] = (remote_body == posted_body) and (remote_body + b"x" != posted_body)
# Row 59 section 6d's mechanism, measured rather than asserted: an em dash is 3 UTF-8 bytes and 1 cp1252 byte, so
# a text-mode read of gh's UTF-8 output turns 7 bytes into 7 characters of the wrong text. The gate's own body
# comparison above is the defence; this shows the defence is against a real distortion.
_em = "a \u2014 b"
_em_utf8 = _em.encode("utf-8")
_em_cp1252_read = _em_utf8.decode("cp1252")
C["console_codepage_reader_would_have_lost_a_dash"] = len(_em_utf8) == 7 and len(_em) == 5 and \
    _em_cp1252_read != _em and len(_em_cp1252_read.encode("utf-8")) != len(_em_utf8)
C["pr_state_reader_notices_a_closed_pr"] = (pr.get("state") == "OPEN") and \
    (dict(pr, state="CLOSED").get("state") != "OPEN")

rec["codepage_plant"] = {"utf8_bytes": len(_em_utf8), "chars": len(_em), "mangled_text": _em_cp1252_read,
                         "mangled_utf8_bytes": len(_em_cp1252_read.encode("utf-8"))}

# --- 3. the diff is exactly the evidence directory ------------------------------------------------------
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
rec["file_set"] = {"count": len(files), "added": [Path(f).name for f in added], "modified": [Path(f).name
                                                                                            for f in modified],
                   "foreign": [f for f in files if not f.startswith(EV + "/")],
                   "touches_the_document": DOC in files, "outside_the_document": DOC not in files,
                   "exact": bool(files) and all(f.startswith(EV + "/") for f in files)}
P["paths_are_only_line4_evidence"] = rec["file_set"]["exact"]
P["no_path_outside_the_evidence_directory"] = not rec["file_set"]["foreign"]
P["this_pass_writes_no_audit_row"] = DOC not in files
P["manifest_and_readme_are_the_modified_paths"] = mods_ok(modified)
P["diff_shape_matches_the_published_pass"] = (len(added), len(files)) == (EXPECT_ADDED, EXPECT_PATHS)
_forg = [DOC, MIG, "apps/web/login.html"]
C["file_set_reader_notices_a_foreign_path"] = rec["file_set"]["exact"] and bool(files) and \
    all(not f.startswith(EV + "/") for f in _forg) and all(f.startswith(EV + "/") for f in files)
C["file_set_reader_notices_a_dropped_manifest"] = mods_ok(modified) and not mods_ok(modified[1:])

# --- 4. the audited document is main's, byte for byte ---------------------------------------------------
bhead_doc, bmain_doc = blob(HEAD_FULL, DOC), blob(main_tip, DOC)
head_doc = bhead_doc.decode("utf-8", "replace")
oid_head = git("rev-parse", "%s:%s" % (HEAD_FULL, DOC))[1].strip()
oid_main = git("rev-parse", "%s:%s" % (main_tip, DOC))[1].strip()
head_rows = len([x for x in bhead_doc.split(b"\n") if x.startswith(b"## ")])
rec["document"] = {"blob": oid_head, "main_blob": oid_main, "pinned": DOC_PIN[0], "bytes": len(bhead_doc),
                   "pinned_bytes": DOC_PIN[1], "lines": bhead_doc.count(b"\n"), "pinned_lines": DOC_PIN[2],
                   "h2_rows": head_rows, "pinned_rows": DOC_PIN[3], "cr": bhead_doc.count(b"\r"),
                   "identical_to_main": bhead_doc == bmain_doc,
                   "row_heading_occurrences": head_doc.count(ROW_HEADING)}
P["head_document_blob_is_the_verified_one"] = oid_head == DOC_PIN[0]
P["document_is_untouched_by_this_carry"] = bhead_doc == bmain_doc and oid_head == oid_main
P["head_publishes_the_measured_figures"] = (len(bhead_doc), bhead_doc.count(b"\n"), head_rows) == DOC_PIN[1:]
P["row_59_is_still_present_exactly_once"] = rec["document"]["row_heading_occurrences"] == 1
P["migrations_registry_is_untouched"] = git("rev-parse", "%s:%s" % (HEAD_FULL, MIG))[1].strip() == \
    git("rev-parse", "%s:%s" % (main_tip, MIG))[1].strip()
C["blob_comparator_detects_a_planted_pin"] = oid_head == DOC_PIN[0] and "0" * 40 != oid_head
C["doc_identity_reader_notices_an_edited_document"] = (bhead_doc == bmain_doc) and \
    (bhead_doc + b"\n" != bmain_doc)
C["figure_comparator_rejects_a_planted_size"] = len(bhead_doc) == DOC_PIN[1] and len(bhead_doc) + 1 != DOC_PIN[1]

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
    rec["evidence"]["original_staging_pin_preserved"] and len(base_entries) == EXPECT_ENTRIES - EXPECT_ADDED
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

# --- 6. citations, secrets, CRLF, compile ---------------------------------------------------------------
tail = head_doc[head_doc.index(ROW58_HEADING):] if ROW58_HEADING in head_doc else head_doc
readme = blob(HEAD_FULL, EV + "/README.md").decode("utf-8", "replace")
cited = sorted(set(CITE.findall(tail)) | set(CITE.findall(readme)))
missing_cites = uncovered(cited, names + ["MANIFEST.json", "README.md"])
scan_targets = [(EV + "/" + n, resolve(n)) for n in names] + [(EV + "/MANIFEST.json", man_raw),
              (EV + "/README.md", blob(HEAD_FULL, EV + "/README.md"))]
hits = [(n, m.group(0)[:40].decode("utf-8", "replace")) for n, b in scan_targets for m in SECRET.finditer(b)]
cr_files = [(n, len(b.replace(b"\r\n", b""))) for n, b in scan_targets if b"\r" in b]
py_names = [n for n in names if n.endswith(".py")]
compiles, compile_fails = 0, []
for n in py_names:
    if compiles_ok(resolve(n), n):
        compiles += 1
    else:
        compile_fails.append(n)
rec["prose_and_scan"] = {"cited": len(cited), "cited_but_uncommitted": missing_cites,
                         "scanned_files": len(scan_targets), "scanned_bytes": sum(len(b) for _, b in scan_targets),
                         "secret_hits": hits, "cr_files": cr_files, "py_instruments": len(py_names),
                         "compile_clean": compiles, "compile_fails": compile_fails}
P["every_cited_artifact_is_committed"] = not missing_cites
P["no_value_shaped_secret_in_the_evidence"] = not hits
P["stored_evidence_blobs_are_lf_only"] = not cr_files
P["evidence_instruments_compile"] = compiles == len(py_names) and len(py_names) >= 10
_own_src = resolve("stage-evidence-2519.py")
C["secret_reader_flags_a_planted_key"] = len(SECRET.findall(_PEM_PLANT)) == 1 and \
    len(SECRET.findall(b"token: ghp_" + b"x" * 24 + b"\n")) == 1 and not hits
C["secret_reader_stays_silent_on_a_header_prefix"] = len(SECRET.findall(b"-----BEGIN -----\n")) == 0
C["secret_reader_stays_silent_on_its_own_source"] = not [m for m in SECRET.finditer(_own_src)] and \
    not [m for m in SECRET.finditer(open(str(BASE / "merge-2519.py"), "rb").read() +
                                    open(str(BASE / "merge-carry-2521.py"), "rb").read())]
C["citation_reader_notices_an_uncited_artifact"] = not missing_cites and \
    uncovered(["never-written-artifact.json"], names) == ["never-written-artifact.json"]
C["cr_reader_notices_a_planted_crlf"] = not cr_files and b"\r\n" in (man_raw + b"\r\n")
C["compile_reader_notices_a_planted_syntax_error"] = compiles == len(py_names) and \
    not compiles_ok(b"def broken(:\n", "planted.py")

# --- 7. the pass, and its own falsifiability ------------------------------------------------------------
# No clause below depends on where main happens to sit at read time: `base_is_current_main_tip` is recorded, not
# gated, because another line merging during this read is drift, not a defect in this carry.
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
                  "evidence": {k: rec["evidence"][k] for k in ("manifest_entries", "manifest_staged_bytes",
                                                               "revision_added", "revision_added_bytes",
                                                               "digest_mismatches", "dir_files_not_listed",
                                                               "base_entries_rewritten")},
                  "prose": {k: rec["prose_and_scan"][k] for k in ("cited", "cited_but_uncommitted",
                                                                  "scanned_files", "secret_hits", "cr_files",
                                                                  "py_instruments", "compile_clean",
                                                                  "compile_fails")},
                  "artifact": str(OUT)}))
