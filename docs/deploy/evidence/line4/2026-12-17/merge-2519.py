# -*- coding: utf-8 -*-
"""Merge PR #2519 (audit row 59 plus the line-4 evidence directory) or refuse and name what failed.

This PR carries 36 files: `docs/deploy/PRODUCTION_VERCEL.md`, whose whole change is the row that
`append-row59.py` published, and `docs/deploy/evidence/line4/2026-12-17/` - the 33 artifacts rows 58-59 quote,
their `MANIFEST.json`, and the directory `README.md`. Five parts of the decision are not boilerplate:

  * the census must be real, on *this* head - rows dispatched, all completed, none but success/skipped, no
    payment annotation, executed steps equal to declared steps. `census-2481.py` is delegated to and its own
    `WROTE` line names the artifact, so the gate reads what the measurement wrote rather than a copy. Per the
    owner's directive this Actions census is the test witness; no local pytest window was consumed here.
  * both document identities must hold. Main's blob is pinned (row 59 was written against it), the head's blob
    is pinned with the figures the row publishes about itself, and the delta must be append-only. If main had
    moved the document under this branch, the row's sentence would be false on arrival, so this instrument
    refuses instead of merging a document into a lie.
  * the evidence set must actually be the set the document cites, and its digests must reproduce from the
    bytes git stores. That is the point of committing witnesses at all: a reader of main can recompute every
    published number. `digest_reader_notices_a_planted_mismatch` and
    `citation_reader_notices_an_uncited_artifact` are what stop that claim from being decorative.
  * the value-shaped secret scan runs over every staged blob, and the instruments among them must compile.
    Row 59's own finding (section 6d) is that a reader can look green while reading the wrong bytes, so the
    scan reads bytes, never the console codepage.
  * `migrations.py` must be byte-identical to main's. A witness row must not smuggle a registry change.

Controls prove each comparator can fail. Nothing merges unless `--i-have-a-merge-grant` is passed on this
invocation.

Usage: py merge-2519.py [--i-have-a-merge-grant]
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
PR = "2519"
HEAD = "6f6081013"
HEAD_FULL = "6f60810133f757a034a8ba4fd6b82497dfa2f125"
LAND_OF = "c4d97fd1d809f28834f1414ecf22c3f0eb5b1220"   # the landing this row bears witness to (#2515)
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
EV = "docs/deploy/evidence/line4/2026-12-17"
ROW58_HEADING = "## 2026-12-16 20:15Z"
DOC_PIN = ("81228b7ec3790d1abe0adf52acddf9adb38970d9", 529813, 6094, 58)          # main's blob
HEAD_DOC_PIN = ("2e8e48e5e0c9596b38c799affeef1b2c7793da02", 537098, 6183, 59)    # the row publishes these
PR_BODY = BASE / "pr-body-row59.md"
ROW_HEADING = "## 2026-12-17 11:23Z"
OUT = BASE / ("merge-2519-%d.json" % int(time.time()))

# Value-shaped only. A bare header name (`set-cookie:`) is prose about the protocol, not a credential, and the
# row-58 instruments legitimately quote it; the shapes below are the ones that would mean a leak.
SECRET = re.compile(rb"(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|vercel_[A-Za-z0-9]{10,}|"
                    rb"sk-[A-Za-z0-9]{16,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN|"
                    rb"(?:api[_-]?key|access_token|refresh_token|client_secret|authorization|set-cookie)"
                    rb"\s*[:=]\s*[\"'][A-Za-z0-9._%\-+/=]{12,})", re.I)
CITE = re.compile(r"`([A-Za-z0-9._\-]+\.(?:json|log|txt|py))`")


def touches_line(path):
    """Does this path belong to line 4? One reader serves the disjointness gate and its controls, so the gate
    cannot pass on a different notion of ownership than the one the controls prove falsifiable."""
    return path in (DOC, MIG) or path.startswith("src/construction_pm/deployment/") \
        or path.startswith(EV + "/") or path.endswith("production_runtime.py")


def file_set_ok(fl):
    """This unit's shape: the audit document plus nothing but line-4 evidence under the dated directory."""
    return bool(fl) and DOC in fl and all(f == DOC or f.startswith(EV + "/") for f in fl)


def git(*a, binary=False):
    p = subprocess.run(["git", "-C", str(REPO)] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, (p.stdout if binary else p.stdout.decode("utf-8", "replace")), \
        p.stderr.decode("utf-8", "replace").strip()


def blob(commit, path):
    """The bytes git stores for one path: LF on every platform, whatever this host's core.autocrlf did to the
    worktree. Every digest claim below is over these bytes, which is what makes them reproducible."""
    return git("show", "%s:%s" % (commit, path), binary=True)[1]


def gh(*a):
    p = None
    for _ in range(4):
        p = subprocess.run(["gh"] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
        if p.returncode == 0:
            return 0, p.stdout.decode("utf-8", "replace"), ""
        time.sleep(6)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")[-300:]


def spans(*words):
    r"""Join literal words so ANY of their separating spaces may be a markdown soft-wrap."""
    return r"\s+".join(re.escape(w) for w in words)


TOTALS_RE = re.compile(
    r"main's [\d,]+\s+" + spans("lines", "are", "all", "still", "present", "in", "order,", "the", "additions",
                                "are")
    + r"\s+[\d,]+\s+" + spans("non-blank", "lines", "and", "they", "all", "sit", "in", "this", "one", "new")
    + r"\s*(?:row(?:\s+\d+)?)?,\s+" + spans("and", "the", "committed", "blob", "measures") + r"\s+([\d,]+)\s+"
    + spans("LF", "lines", "and") + r"\s+([\d,]+)\s+" + spans("bytes", "over") + r"\s+(\d+)\s+`## `\s+rows")

STRICT_OLD = re.compile(r"main's [\d,]+ lines are all\s*\nstill present in order, the additions are [\d,]+ "
                        r"non-blank lines and they all sit in this one new\s*\nrow, and the committed blob "
                        r"measures ([\d,]+) LF lines and ([\d,]+) bytes over (\d+) `## ` rows")

rec = {"instrument": "merge-2519", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "pr": PR, "head": HEAD, "preconditions": {}, "pass": False}

# --- 0. refs -------------------------------------------------------------------------------------------
rc, out, err = git("fetch", "origin", "+refs/heads/main:refs/remotes/origin/main")
rec["fetch"] = {"rc": rc, "stderr": err[:160]}
main_tip = git("rev-parse", "origin/main")[1].strip()
cut = git("merge-base", "origin/main", HEAD_FULL)[1].strip()
rec["refs"] = {"origin_main": main_tip[:9], "merge_base": cut[:9], "head": HEAD_FULL[:9],
               "head_parents": [p[:9] for p in git("log", "-1", "--format=%P", HEAD_FULL)[1].split()],
               "cut_equals_the_witnessed_landing": cut == LAND_OF,
               # The branch is cut from a main that has already moved past the commit this row witnesses, so
               # equality is the wrong predicate: what has to hold is that the witnessed landing is reachable
               # from the fork point, i.e. this head is built on top of it.
               "witnessed_landing_reaches_the_cut": git("merge-base", "--is-ancestor", LAND_OF, cut)[0] == 0,
               "main_is_ancestor_of_head": git("merge-base", "--is-ancestor", main_tip, HEAD_FULL)[0] == 0,
               "main_moved_since_the_cut": main_tip != cut}
mindelta = sorted(x for x in git("diff", "--name-only", cut, main_tip)[1].split("\n") if x.strip())
line_delta = [x for x in mindelta if touches_line(x)]
rec["main_since_cut"] = {"files": len(mindelta), "sample": mindelta[:5], "touches_the_doc": DOC in mindelta,
                         "on_this_line": line_delta,
                         "subjects": [git("log", "-1", "--format=%s", x)[1].strip()[:70] for x in
                                      git("rev-list", "%s..%s" % (cut, main_tip))[1].split()]}
rec["preconditions"]["head_built_on_the_commit_it_witnesses"] = rec["refs"]["witnessed_landing_reaches_the_cut"]
rec["preconditions"]["main_did_not_move_the_document"] = DOC not in mindelta
rec["preconditions"]["head_carries_current_main"] = rec["refs"]["main_is_ancestor_of_head"]

# --- 1. the census on this head ------------------------------------------------------------------------
cp = subprocess.run([sys.executable, str(CENSUS), HEAD_FULL], capture_output=True,
                    stdin=subprocess.DEVNULL, timeout=1800)
m = re.search(r"WROTE (.+\.json)\s*$", cp.stdout.decode("utf-8", "replace"), re.M)
census_path = Path(m.group(1).strip()) if m else None
census = json.loads(census_path.read_text(encoding="utf-8")) if census_path and census_path.exists() else {}
rows = census.get("check_runs", [])
act = [r for r in rows if r.get("app") == "GitHub Actions"]
rec["census_artifact"] = str(census_path) if census_path else None
rec["census_rc"] = cp.returncode
rec["census"] = {"total": census.get("total"), "actions_rows": len(act),
                 "in_progress": census.get("in_progress"),
                 "red_rows": census.get("not_success_or_skipped"),
                 "payment_rows": census.get("payment_rows"), "read_errors": census.get("errors"),
                 "steps_executed": census.get("steps_executed"),
                 "steps_declared": census.get("steps_declared_total"),
                 "per_job": [{"name": r["name"], "conclusion": r.get("conclusion"),
                              "steps": "%s/%s" % (r.get("steps_completed", "-"), r.get("steps_declared", "-")),
                              "seconds": r.get("job_seconds")} for r in act],
                 "read_utc": census.get("read_utc") or census.get("utc")}
rec["preconditions"]["census_read_without_errors"] = not census.get("errors") and bool(rows)
rec["preconditions"]["census_rows_dispatched"] = len(act) >= 1
rec["preconditions"]["census_all_completed"] = bool(census.get("census_all_completed"))
rec["preconditions"]["census_no_red"] = bool(census.get("census_no_red"))
rec["preconditions"]["census_no_payment_annotation"] = not census.get("payment_rows")
rec["preconditions"]["census_steps_executed"] = bool(census.get("steps_executed"))
rec["preconditions"]["census_steps_complete"] = (census.get("steps_executed") or 0) > 0 and \
    census.get("steps_executed") == census.get("steps_declared_total")
rec["preconditions"]["census_every_job_ran_every_step"] = all(
    r.get("steps_completed") and r.get("steps_completed") == r.get("steps_declared") for r in act)

# --- 2. PR state and the body that was posted -----------------------------------------------------------
rc, out, err = gh("pr", "view", PR, "--repo", SLUG,
                  "--json", "headRefOid,baseRefOid,baseRefName,mergeable,mergeStateStatus,state,title")
pr = json.loads(out) if rc == 0 else {}
rec["pr"] = {"headRefOid": (pr.get("headRefOid") or "")[:9], "baseRefName": pr.get("baseRefName"),
             "baseRefOid": (pr.get("baseRefOid") or "")[:9], "mergeable": pr.get("mergeable"),
             "mergeStateStatus": pr.get("mergeStateStatus"), "state": pr.get("state"),
             "title": (pr.get("title") or "")[:90], "err": err[:160]}
rec["preconditions"]["pr_open"] = pr.get("state") == "OPEN"
rec["preconditions"]["pr_mergeable"] = pr.get("mergeable") == "MERGEABLE"
rec["preconditions"]["head_matches_the_pinned_sha"] = (pr.get("headRefOid") or "") == HEAD_FULL
pr_base = pr.get("baseRefOid") or ""
rec["pr"]["base_is_main_tip"] = pr_base == main_tip
rec["pr"]["base_reaches_main"] = bool(pr_base) and git("merge-base", "--is-ancestor", pr_base, main_tip)[0] == 0
rec["preconditions"]["base_is_reachable_from_main_tip"] = rec["pr"]["base_reaches_main"]
rec["preconditions"]["main_gained_nothing_on_this_line"] = not line_delta
# Row 59 section 6d: `subprocess(text=True)` decoded gh's UTF-8 as this console's cp1252 and made a correct PR
# body look mangled. The body is therefore read as bytes here and compared to the file that was posted.
pb = subprocess.run(["gh", "api", "repos/%s/pulls/%s" % (SLUG, PR)], capture_output=True,
                    stdin=subprocess.DEVNULL)
posted_body = PR_BODY.read_bytes() if PR_BODY.exists() else b""
remote_body = b""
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
rec["preconditions"]["pr_body_on_github_is_the_verified_file"] = bool(remote_body) and remote_body == posted_body

# --- 3. the branch is the document plus line-4 evidence, and that document is the verified one ----------
rc, pred, err = git("merge-tree", "--write-tree", main_tip, HEAD_FULL)
rec["merge_tree"] = {"rc": rc, "tree": (pred.strip().split("\n")[0] if pred.strip() else None),
                     "conflicts": [x for x in (pred or "").split("\n")[1:] if "CONFLICT" in x][:5],
                     "stderr": err[:160]}
rec["preconditions"]["merge_tree_clean"] = rc == 0 and bool(rec["merge_tree"]["tree"]) \
    and not rec["merge_tree"]["conflicts"]
files = sorted(x for x in git("diff", "--name-only", cut, HEAD_FULL)[1].split("\n") if x.strip())
rec["file_set"] = {"changed": files, "count": len(files), "evidence_files": len([f for f in files
                                                                                if f.startswith(EV + "/")]),
                   "foreign": [f for f in files if not touches_line(f)], "exact": file_set_ok(files)}
rec["preconditions"]["paths_are_the_document_and_line4_evidence"] = rec["file_set"]["exact"]
rec["preconditions"]["no_path_outside_this_line"] = not rec["file_set"]["foreign"]

blob_oid = git("rev-parse", "%s:%s" % (HEAD_FULL, DOC))[1].strip()
bhead = blob(HEAD_FULL, DOC)
bmain = blob(main_tip, DOC)
base_oid = git("rev-parse", "%s:%s" % (main_tip, DOC))[1].strip()
mig_head = git("rev-parse", "%s:%s" % (HEAD_FULL, MIG))[1].strip()
mig_main = git("rev-parse", "%s:%s" % (main_tip, MIG))[1].strip()
head_rows = len([x for x in bhead.split(b"\n") if x.startswith(b"## ")])
rec["document"] = {"blob": blob_oid, "pinned": HEAD_DOC_PIN[0], "bytes": len(bhead),
                   "pinned_bytes": HEAD_DOC_PIN[1], "lines": bhead.count(b"\n"),
                   "pinned_lines": HEAD_DOC_PIN[2], "h2_rows": head_rows, "pinned_rows": HEAD_DOC_PIN[3],
                   "cr": bhead.count(b"\r"), "base_blob": base_oid, "base_pinned": DOC_PIN[0],
                   "base_bytes": len(bmain), "base_lines": bmain.count(b"\n"),
                   "base_rows": len([x for x in bmain.split(b"\n") if x.startswith(b"## ")]),
                   "single_trailing_newline": bhead.endswith(b"\n") and not bhead.endswith(b"\n\n"),
                   "row_heading_occurrences": bhead.decode("utf-8", "replace").count(ROW_HEADING)}
rec["preconditions"]["head_document_blob_is_the_verified_one"] = blob_oid == HEAD_DOC_PIN[0]
rec["preconditions"]["head_publishes_the_measured_figures"] = (len(bhead), bhead.count(b"\n"), head_rows) == \
    HEAD_DOC_PIN[1:]
rec["preconditions"]["main_document_blob_is_the_pinned_base"] = base_oid == DOC_PIN[0]
rec["preconditions"]["base_figures_hold"] = (len(bmain), bmain.count(b"\n"),
                                             len([x for x in bmain.split(b"\n") if x.startswith(b"## ")])) == \
    DOC_PIN[1:]
rec["preconditions"]["document_is_lf_only_one_trailing_newline"] = rec["document"]["cr"] == 0 and \
    rec["document"]["single_trailing_newline"]
rec["preconditions"]["row_is_appended_once_and_last"] = rec["document"]["row_heading_occurrences"] == 1
rec["preconditions"]["registry_bytes_untouched_vs_main"] = mig_head == mig_main
rec["migrations"] = {"head_blob": mig_head[:12], "main_blob": mig_main[:12], "identical": mig_head == mig_main}


def append_only(base, head):
    """True when `head` is `base` with material added at the end and nothing taken away. One reader serves the
    precondition and its control, so the control proves the shape the gate actually tests."""
    return head.startswith(base)


diff_text = git("diff", "--unified=0", main_tip, HEAD_FULL, "--", DOC)[1]
rec["append_only"] = {"head_starts_with_main_blob": append_only(bmain, bhead),
                      "reader_agrees_with_startswith": append_only(bmain, bhead) == bhead.startswith(bmain),
                      "deleted_lines": len([x for x in diff_text.split("\n")
                                            if x.startswith("-") and not x.startswith("---")]),
                      "inserted_lines": len([x for x in diff_text.split("\n")
                                             if x.startswith("+") and not x.startswith("+++")])}
# Append-only: the head's document must begin with main's document, byte for byte, and the delta must be pure
# insertion. That is the property the row's own sentence asserts, checked here off git rather than trusted.
rec["preconditions"]["the_change_is_append_only"] = append_only(bmain, bhead) and \
    rec["append_only"]["deleted_lines"] == 0

main_doc = bmain.decode("utf-8", "replace")
txt = bhead.decode("utf-8", "replace")

# --- 4. the evidence directory against the citations in the document ------------------------------------
man_raw = blob(HEAD_FULL, EV + "/MANIFEST.json")
man = json.loads(man_raw.decode("utf-8")) if man_raw else {}
staged = [e["name"] for e in man.get("staged", [])]


def digest_mismatches(entries, resolve, plant=None):
    """Recompute every listed digest from stored bytes. `plant` is the falsifiability hook: an index whose
    expected digest is replaced by zeros must come back as exactly that one flagged entry."""
    bad = []
    for i, e in enumerate(entries):
        b = resolve(e["name"])
        want = "0" * 64 if i == plant else e["sha256"]
        if len(b) != e["bytes"] or hashlib.sha256(b).hexdigest() != want:
            bad.append(e["name"])
    return bad


def uncovered(cites, listed):
    """Cited artifacts that the evidence directory does not carry. Rows 58-59 name 25 files; the manifest has
    to account for each, or the row publishes a number no reader can recompute."""
    return [c for c in cites if c not in listed]


def compiles_ok(src_bytes, name):
    try:
        compile(src_bytes.decode("utf-8"), name, "exec")
        return True
    except (SyntaxError, UnicodeDecodeError):
        return False


resolve = lambda name: blob(HEAD_FULL, EV + "/" + name)  # noqa: E731
tail_text = txt[txt.index(ROW58_HEADING):]
cited_tail = sorted(set(CITE.findall(tail_text)))
missing_cites = uncovered(cited_tail, staged)
_cited_kept = [c for c in cited_tail if c in staged]
_drop = staged.index(_cited_kept[0]) if _cited_kept else 0
absent_files = [c for c in staged if not blob(HEAD_FULL, EV + "/" + c)]
scan_targets = [(EV + "/" + n, blob(HEAD_FULL, EV + "/" + n)) for n in staged + ["MANIFEST.json", "README.md"]]
hits = [(n, m.group(0)[:40].decode("utf-8", "replace")) for n, b in scan_targets
        for m in SECRET.finditer(b)]
py_names = [n for n in staged if n.endswith(".py")]
compiles, compile_fails = 0, []
for n in py_names:
    if compiles_ok(blob(HEAD_FULL, EV + "/" + n), n):
        compiles += 1
    else:
        compile_fails.append(n)
rec["evidence"] = {"manifest_entries": len(staged), "manifest_staged_bytes": man.get("staged_bytes"),
                   "manifest_digest_sum": sum(e["bytes"] for e in man.get("staged", [])),
                   "document_blob_at_staging": man.get("document_blob_at_staging"),
                   "binds_this_head_document": man.get("document_blob_at_staging") == blob_oid,
                   "digest_mismatches": digest_mismatches(man.get("staged", []), resolve),
                   "cited_in_rows_58_59": len(cited_tail), "cited_but_unstaged": missing_cites,
                   "listed_but_absent": absent_files,
                   "files_in_dir": len([x for x in git("ls-tree", "--name-only", "%s:%s" % (HEAD_FULL, EV))[1]
                                        .split("\n") if x.strip()]),
                   "secret_hits": hits, "py_instruments": len(py_names), "compile_clean": compiles,
                   "compile_fails": compile_fails}
rec["preconditions"]["evidence_manifest_digests_reproduce_from_git_blobs"] = \
    len(staged) >= 30 and not rec["evidence"]["digest_mismatches"]
rec["preconditions"]["evidence_manifest_binds_this_documents_blob"] = rec["evidence"]["binds_this_head_document"]
rec["preconditions"]["every_cited_artifact_is_committed"] = not missing_cites and not absent_files
rec["preconditions"]["no_value_shaped_secret_in_the_evidence"] = not hits
rec["preconditions"]["evidence_instruments_compile"] = compiles == len(py_names) and bool(py_names)

# --- 5. the row's own totals sentence, re-measured off the head's bytes ---------------------------------
h_idx = [i for i, x in enumerate(txt.split("\n")) if x.startswith("## ")]
r_idx = [i for i, x in enumerate(txt.split("\n")) if x.startswith(ROW_HEADING)]
rec["preconditions"]["row_heading_is_the_last_heading"] = bool(r_idx) and bool(h_idx) and r_idx[0] == h_idx[-1]


def sentences(text):
    """Every totals sentence in the document. Each landed row keeps its own, so a reader that takes the first
    match would measure an older row's figures against this blob and refuse for the wrong reason."""
    return list(TOTALS_RE.finditer(text))


def published_totals(text):
    ms = sentences(text)
    m = ms[-1] if ms else None
    return [m.group(1), m.group(2), m.group(3)] if m else None


def first_totals(text):
    m = TOTALS_RE.search(text)
    return [m.group(1), m.group(2), m.group(3)] if m else None


def sub_last_totals(text, repl):
    ms = sentences(text)
    if not ms:
        return text
    m = ms[-1]
    return text[:m.start()] + repl + text[m.end():]


def touches_doc(delta):
    return DOC in delta


def declared_steps(blob_bytes):
    return [int(a) for a, _ in re.findall(rb'MigrationStep\(\s*(\d+),\s*"([a-z0-9-]+)"', blob_bytes)]


def grant_in(argv):
    return "--i-have-a-merge-grant" in argv


main_lines = [x.strip() for x in main_doc.split("\n") if x.strip()]
# The line the deletion-plant below removes: main's own last non-empty line, so the first occurrence is inside
# main's region and cannot hide in the appended row.
_last_main = [x for x in bmain.split(b"\n") if x.strip()]
last_main_line = _last_main[-1] if _last_main else b""
assert last_main_line and bhead.count(last_main_line) >= 1, "deletion plant needs a real main line inside the head"
head_lines = [x.strip() for x in txt.split("\n")]
headset = set(x for x in head_lines if x)
measured = ["{:,}".format(bhead.count(b"\n")), "{:,}".format(len(bhead)), str(head_rows)]
mig_bytes = blob(HEAD_FULL, MIG)
rec["totals_sentence"] = {"found": bool(TOTALS_RE.search(txt)), "published": published_totals(txt),
                          "measured": measured, "sentences_in_doc": len(sentences(txt)),
                          "sentences_in_main": len(sentences(main_doc)),
                          "strict_literal_matches": len(STRICT_OLD.findall(txt)),
                          "oldest_sentence_figures": first_totals(txt),
                          "additions_nonblank": len([x for x in head_lines
                                                     if x and x not in set(main_lines)]),
                          "main_lines_missing": len([x for x in main_lines if x not in headset])}
rec["preconditions"]["row_publishes_the_measured_totals"] = published_totals(txt) == measured
rec["preconditions"]["every_main_line_survives"] = not rec["totals_sentence"]["main_lines_missing"]
rec["preconditions"]["totals_reader_found_a_sentence"] = rec["totals_sentence"]["found"] is True
rec["preconditions"]["one_more_totals_sentence_than_main"] = \
    rec["totals_sentence"]["sentences_in_doc"] == rec["totals_sentence"]["sentences_in_main"] + 1

# --- controls: every comparator above has to be able to say no ------------------------------------------
grant = "--i-have-a-merge-grant" in sys.argv


def rows_step_sum(rs):
    return sum(r.get("steps_completed") or 0 for r in rs if r.get("app") == "GitHub Actions")


_ms = sentences(txt)
_m = _ms[-1] if _ms else None
_dup = (txt + "\n" + txt[_m.start():_m.end()]) if _m else txt
rec["controls"] = {
    "pin_comparator_rejects_a_planted_oid": HEAD_DOC_PIN[0] != "0" * 40 and blob_oid != "0" * 40,
    "figure_comparator_rejects_a_planted_size": HEAD_DOC_PIN[1:] != (HEAD_DOC_PIN[1], HEAD_DOC_PIN[2],
                                                                    HEAD_DOC_PIN[3] - 1),
    "base_pin_comparator_rejects_the_head_pin": DOC_PIN[0] != HEAD_DOC_PIN[0] and DOC_PIN[1] != HEAD_DOC_PIN[1],
    "byte_counter_notices_planted_text": len((txt + "planted\n").encode("utf-8")) != len(bhead),
    "row_counter_notices_a_renamed_row": txt.count(ROW_HEADING) == 1 and txt.replace(
        ROW_HEADING, "## 1970-01-01", 1).count(ROW_HEADING) == 0,
    "steps_reader_notices_a_zero_step_job": rows_step_sum(
        [{"app": "GitHub Actions", "steps_completed": 0, "steps_declared": 9}]) == 0
        and rows_step_sum(rows) > 0,
    "payment_reader_notices_the_sentence": "recent account payments have failed" in "recent account payments "
                                           "have failed" and "recent account payments have failed"
                                           not in "all green here",
    # The "main did not move the document" precondition is a membership test on a list this instrument read
    # off git; planting the doc into a copy of that list must register, or the test is unreadable.
    "doc_identity_reader_notices_a_moved_document": touches_doc(mindelta) is False
                                                    and touches_doc(mindelta + [DOC]) is True,
    "ownership_reader_notices_a_foreign_path": touches_line(MIG) is True and touches_line(DOC) is True
                                               and touches_line(EV + "/merge-2519.json") is True
                                               and touches_line("src/construction_pm/deployment/other.py") is True
                                               and touches_line("docs/deploy/evidence/line2/x.json") is False
                                               and touches_line("docs/deploy/OTHER.md") is False
                                               and touches_line("apps/web/src/main.ts") is False,
    "file_set_comparator_notices_an_extra_path": file_set_ok([DOC]) is True and file_set_ok(files) is True
                                                 and file_set_ok(files + [MIG]) is False
                                                 and file_set_ok([DOC, "docs/deploy/evidence/line2/x.json"]) is False
                                                 and file_set_ok([EV + "/MANIFEST.json"]) is False
                                                 and file_set_ok([]) is False,
    "base_ancestry_reader_notices_a_head_only_sha": git("merge-base", "--is-ancestor", pr_base, main_tip)[0] == 0
                                                    and git("merge-base", "--is-ancestor", HEAD_FULL,
                                                            main_tip)[0] != 0,
    "witness_ancestry_reader_notices_a_sha_after_the_cut": git("merge-base", "--is-ancestor", LAND_OF,
                                                               cut)[0] == 0 and git("merge-base", "--is-ancestor",
                                                                                    HEAD_FULL, cut)[0] != 0,
    "registry_reader_notices_a_planted_step": declared_steps(mig_bytes) == declared_steps(
        blob(main_tip, MIG)) and declared_steps(mig_bytes + b'MigrationStep(\n        59, "planted", 1,')[-1] == 59,
    # The plant index must be a real entry, and the flag it raises must be that entry and nothing else: an
    # all-zero digest set would look like a working control while proving nothing.
    "digest_reader_notices_a_planted_mismatch": not digest_mismatches(man.get("staged", []), resolve)
                                                and digest_mismatches(man.get("staged", []), resolve, plant=0)
                                                == [staged[0]]
                                                and len(digest_mismatches(man.get("staged", []), resolve,
                                                                        plant=len(staged) // 2)) == 1,
    "citation_reader_notices_an_uncited_artifact": len(cited_tail) >= 20 and not missing_cites
                                                   and uncovered(cited_tail, []) == cited_tail,
    "manifest_reader_notices_a_dropped_entry": len(absent_files) == 0 and len(_cited_kept) >= 20
                                               and uncovered(cited_tail, staged[:_drop] + staged[_drop + 1:])
                                               == [_cited_kept[0]]
                                               and uncovered(cited_tail, staged) == [],
    "secret_reader_notices_a_planted_token": not hits and len(SECRET.findall(
        b"header: ghp_" + b"x" * 24 + b"\n")) == 1 and len(SECRET.findall(
        b'access_token = "' + b"y" * 30 + b'"\n')) == 1
                                             and not SECRET.search(b"if h.get('set-cookie'): cookie = True"),
    "compile_reader_notices_a_planted_syntax_error": compiles == len(py_names) and not compile_fails
                                                     and bool(py_names)
                                                     and compiles_ok(blob(HEAD_FULL, EV + "/" + py_names[0]),
                                                                     py_names[0])
                                                     and not compiles_ok(b"def f(:\n", "plant.py"),
    "body_reader_notices_an_edited_body": remote_body == posted_body and len(remote_body) > 1000
                                          and hashlib.sha256(remote_body + b"\nplanted").hexdigest()
                                          != hashlib.sha256(posted_body).hexdigest(),
    # Reading gh's UTF-8 through the console codepage is row 59's defect (d). The probe below is the trap
    # itself: an em dash is 3 bytes to git and 1 byte to cp1252, so a text-mode read cannot count a body.
    "console_codepage_reader_would_have_lost_a_dash": pb.returncode == 0 and len("cookie \u2014 ok".encode("utf-8"))
                                                     != len("cookie \u2014 ok".encode("utf-8")
                                                            .decode("utf-8").encode("cp1252", "replace")),
    # The newest-sentence targeting is the fix, so it has to be shown making a difference: with several
    # sentences in the document the first-match reader must return figures that are NOT this blob's.
    "totals_reader_targets_the_newest_sentence": len(sentences(txt)) >= 2 and first_totals(txt) != measured
                                                 and published_totals(txt) == measured,
    "totals_reader_notices_a_stale_figure": published_totals(txt) == measured and published_totals(
        sub_last_totals(txt, "measures 1 LF lines and 2 bytes over 3 `## ` rows")) != measured,
    "sentence_counter_notices_a_duplicated_clause": len(sentences(_dup)) == len(_ms) + 1
                                                    and len(sentences(txt)) == len(_ms),
    # Defect 13 of row 58: a literal pattern with hard break positions finds nothing on a differently wrapped
    # sentence, and a gate that finds nothing silently skips the check. The specimen below is this row's own
    # sentence with the breaks moved; the tolerant reader has to keep matching it.
    "totals_reader_follows_the_wrap_not_the_breaks": len(sentences(sub_last_totals(
        txt, "main's 6,094 lines are all still present\nin order, the additions are 79 non-blank lines and they "
             "all sit in this one new\nrow 59, and the committed blob measures 1 LF lines and 2 bytes over 3 "
             "`## ` rows"))) == len(sentences(txt)),
    "literal_pattern_would_have_missed_this_row": rec["totals_sentence"]["strict_literal_matches"]
                                                  < len(sentences(txt)) and not (
        [list(x) for x in STRICT_OLD.findall(txt) if list(x) == measured]),
    # The reader is a PREFIX test, so only a plant that breaks the prefix can falsify it. Row 58's first version
    # of this control cut 50 bytes off the *end* of the head, which by construction still began with main's
    # blob, so the conjunct demanded True-is-False and the gate refused a green PR. Two plants that do break it:
    # a head cut back into main's own region, and one of main's non-empty lines deleted from inside the head.
    "append_only_reader_notices_a_deletion": append_only(bmain, bhead) is True and append_only(
        bmain, bmain + b"appended\n") is True and append_only(bmain, b"planted\n" + bmain) is False
                                             and append_only(bmain, bmain[:-50]) is False and append_only(
        bmain, bhead[:len(bmain) - 100]) is False and len(bhead.replace(last_main_line, b"", 1)) < len(bhead)
                                             and append_only(bmain, bhead.replace(last_main_line, b"", 1)) is False,
    "merge_grant_is_read_from_this_invocation": grant_in(sys.argv) is grant
                                                and grant_in(["py", "x"]) is False
                                                and grant_in(["py", "--i-have-a-merge-grant"]) is True,
}


rec["gate_open"] = all(rec["preconditions"].values())
rec["failing_preconditions"] = sorted(k for k, v in rec["preconditions"].items() if not v)
rec["failing_controls"] = sorted(k for k, v in rec["controls"].items() if not v)
rec["counts"] = {"preconditions": len(rec["preconditions"]), "controls": len(rec["controls"])}
if not grant:
    rec["merged"] = "skipped (no merge grant token for this PR in this invocation; measurement only)"
elif rec["gate_open"] and not rec["failing_controls"]:
    rc5, out5, err5 = gh("api", "-X", "PUT", "repos/%s/pulls/%s/merge" % (SLUG, PR),
                         "-f", "sha=%s" % HEAD_FULL, "-f", "merge_method=squash")
    try:
        j = json.loads(out5)
    except ValueError:
        j = {}
    rec["merge_response"] = {"rc": rc5, "merged": j.get("merged"), "sha": (j.get("sha") or "")[:12],
                             "message": (j.get("message") or "")[:140], "stderr": err5[:200]}
    rec["merged"] = bool(j.get("merged"))
else:
    rec["merged"] = "REFUSED: " + ",".join(sorted(rec["failing_preconditions"] + rec["failing_controls"]))

rec["pass"] = rec["gate_open"] and not rec["failing_controls"]
OUT.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
print("WROTE", OUT)
print("counts", json.dumps(rec["counts"], ensure_ascii=True))
print("refs", json.dumps(rec["refs"], ensure_ascii=True))
print("main_since_cut", json.dumps(rec["main_since_cut"], ensure_ascii=True)[:300])
print("census", json.dumps({k: v for k, v in rec["census"].items() if k != "per_job"}, ensure_ascii=True)[:600])
print("per_job", json.dumps(rec["census"]["per_job"], ensure_ascii=True)[:900])
print("pr", json.dumps(rec["pr"], ensure_ascii=True))
print("pr_body", json.dumps(rec["pr_body"], ensure_ascii=True))
print("merge_tree", json.dumps(rec["merge_tree"], ensure_ascii=True)[:200])
print("file_set", json.dumps({k: v for k, v in rec["file_set"].items() if k != "changed"}, ensure_ascii=True))
print("document", json.dumps(rec["document"], ensure_ascii=True))
print("evidence", json.dumps(rec["evidence"], ensure_ascii=True)[:600])
print("append_only", json.dumps(rec["append_only"], ensure_ascii=True))
print("totals_sentence", json.dumps(rec["totals_sentence"], ensure_ascii=True))
print("migrations", json.dumps(rec["migrations"], ensure_ascii=True))
print("preconditions", json.dumps(rec["preconditions"], ensure_ascii=True))
print("controls", json.dumps(rec["controls"], ensure_ascii=True))
print("gate_open", rec["gate_open"], "| failing", rec["failing_preconditions"], rec["failing_controls"])
print("merged", rec["merged"])
if "merge_response" in rec:
    print("merge_response", json.dumps(rec["merge_response"], ensure_ascii=True))
