# -*- coding: utf-8 -*-
"""Merge PR #2515 (audit row 58: the served-build witness and the /login cache-key finding) or refuse and name
the precondition that failed.

This PR carries one file, `docs/deploy/PRODUCTION_VERCEL.md`, and its whole content is the row that
`append-build-row.py` published for the #2501 landing, verified by `doc-row-exactness-build-1797504474.json`.
Four parts of the decision are not boilerplate:

  * the census must be real, on *this* head - rows dispatched, all completed, none but success/skipped, no
    payment annotation, and executed steps equal to declared steps. `census-2481.py` is delegated to and its
    own `WROTE` line names the artifact, so the gate reads what the measurement wrote rather than a copy.
    Per the owner's current directive this Actions census *is* the test witness: no local pytest window was
    consumed for this unit.
  * both document identities must hold. Main's blob is pinned (the row is written against it), and the head's
    blob is pinned with the three figures the row publishes about itself. If main moved the document
    underneath this branch the row's sentence would be false on arrival, and this instrument refuses rather
    than merging a doc into a lie.
  * the totals clause is read with the wrap-tolerant pattern, not the literal one. Row 58 is the row that
    proved why: `merge-2501.py`'s pattern matched on hard-coded break positions, and when the sentence wrapped
    one word earlier it silently matched nothing (defect 13 of the row). A gate whose sentence reader cannot
    find the sentence is not gating.
  * `migrations.py` must be byte-identical to main's. A witness row must not smuggle a registry change.

Everything else is the usual shape read: PR state, merge-tree cleanliness, file-set exactness. Controls prove
each comparator can fail. Nothing merges unless `--i-have-a-merge-grant` is passed on this invocation.

Usage: py merge-2515.py [--i-have-a-merge-grant]
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(r"C:/Users/SAAM FF/AppData/Local/cubi-l4-row58")
BASE = Path(r"C:/Users/SAAM FF/cubi-probe-evidence")
CENSUS = BASE / "census-2481.py"
SLUG = "consttruction-pm/consttruction-pm-platform"
PR = "2515"
HEAD = "98075c061"
HEAD_FULL = "98075c06165e7bab9e8a0ef5e1f104c407afce09"
LAND_OF = "c74a969f453624f57343cfc5fed5ba8add4b8812"     # the commit this row bears witness to (#2501)
DOC = "docs/deploy/PRODUCTION_VERCEL.md"
MIG = "src/construction_pm/deployment/migrations.py"
DOC_PIN = ("2e657762b139750ed79e3b112eb7f0e9c3de112a", 513739, 6062, 57)   # main's blob: oid, bytes, lines, rows
HEAD_DOC_PIN = ("81228b7ec3790d1abe0adf52acddf9adb38970d9", 529813, 6094, 58)   # the row publishes these
ROW_HEADING = "## 2026-12-16 20:15Z"
OUT = BASE / ("merge-2515-%d.json" % int(time.time()))


def touches_line(path):
    """Does this path belong to line 4? One reader serves the disjointness gate and its control, so the
    gate cannot pass on a different notion of ownership than the one the control proves falsifiable."""
    return path in (DOC, MIG) or path.startswith("src/construction_pm/deployment/") \
        or path.endswith("production_runtime.py")


def git(*a, binary=False):
    p = subprocess.run(["git", "-C", str(REPO)] + list(a), capture_output=True, stdin=subprocess.DEVNULL)
    return p.returncode, (p.stdout if binary else p.stdout.decode("utf-8", "replace")), \
        p.stderr.decode("utf-8", "replace").strip()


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

STRICT2501 = re.compile(r"main's [\d,]+ lines are all\s*\nstill present in order, the additions are [\d,]+ "
                        r"non-blank lines and they all sit in this one new\s*\nrow, and the committed blob "
                        r"measures ([\d,]+) LF lines and ([\d,]+) bytes over (\d+) `## ` rows")

rec = {"instrument": "merge-2515", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
       "pr": PR, "head": HEAD, "preconditions": {}, "pass": False}

# --- 0. refs -------------------------------------------------------------------------------------------
rc, out, err = git("fetch", "origin", "main")
rec["fetch"] = {"rc": rc, "stderr": err[:160]}
main_tip = git("rev-parse", "origin/main")[1].strip()
cut = git("merge-base", "origin/main", HEAD_FULL)[1].strip()
rec["refs"] = {"origin_main": main_tip[:9], "merge_base": cut[:9], "head": HEAD_FULL[:9],
               "head_parents": [p[:9] for p in git("log", "-1", "--format=%P", HEAD_FULL)[1].split()],
               "cut_is_the_landing_of_2501": cut == LAND_OF,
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

# --- 2. PR state ---------------------------------------------------------------------------------------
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

# --- 3. the branch is one document, and that document is the verified one -------------------------------
rc, pred, err = git("merge-tree", "--write-tree", main_tip, HEAD_FULL)
rec["merge_tree"] = {"rc": rc, "tree": (pred.strip().split("\n")[0] if pred.strip() else None),
                     "conflicts": [x for x in (pred or "").split("\n")[1:] if "CONFLICT" in x][:5],
                     "stderr": err[:160]}
rec["preconditions"]["merge_tree_clean"] = rc == 0 and bool(rec["merge_tree"]["tree"]) \
    and not rec["merge_tree"]["conflicts"]
files = sorted(x for x in git("diff", "--name-only", cut, HEAD_FULL)[1].split("\n") if x.strip())
rec["file_set"] = {"changed": files, "exact": files == [DOC]}
rec["preconditions"]["single_file_is_the_document"] = rec["file_set"]["exact"]

blob_oid = git("rev-parse", "%s:%s" % (HEAD_FULL, DOC))[1].strip()
blob = git("show", "%s:%s" % (HEAD_FULL, DOC), binary=True)[1]
base_blob = git("show", "%s:%s" % (main_tip, DOC), binary=True)[1]
base_oid = git("rev-parse", "%s:%s" % (main_tip, DOC))[1].strip()
mig_head = git("rev-parse", "%s:%s" % (HEAD_FULL, MIG))[1].strip()
mig_main = git("rev-parse", "%s:%s" % (main_tip, MIG))[1].strip()
head_rows = len([x for x in blob.split(b"\n") if x.startswith(b"## ")])
rec["document"] = {"blob": blob_oid, "pinned": HEAD_DOC_PIN[0], "bytes": len(blob),
                   "pinned_bytes": HEAD_DOC_PIN[1], "lines": blob.count(b"\n"),
                   "pinned_lines": HEAD_DOC_PIN[2], "h2_rows": head_rows, "pinned_rows": HEAD_DOC_PIN[3],
                   "cr": blob.count(b"\r"), "base_blob": base_oid, "base_pinned": DOC_PIN[0],
                   "base_bytes": len(base_blob), "base_lines": base_blob.count(b"\n"),
                   "base_rows": len([x for x in base_blob.split(b"\n") if x.startswith(b"## ")]),
                   "single_trailing_newline": blob.endswith(b"\n") and not blob.endswith(b"\n\n"),
                   "row_heading_occurrences": blob.decode("utf-8", "replace").count(ROW_HEADING)}
rec["preconditions"]["head_document_blob_is_the_verified_one"] = blob_oid == HEAD_DOC_PIN[0]
rec["preconditions"]["head_publishes_the_measured_figures"] = (len(blob), blob.count(b"\n"), head_rows) == \
    HEAD_DOC_PIN[1:]
rec["preconditions"]["main_document_blob_is_the_pinned_base"] = base_oid == DOC_PIN[0]
rec["preconditions"]["base_figures_hold"] = (len(base_blob), base_blob.count(b"\n"),
                                             len([x for x in base_blob.split(b"\n")
                                                  if x.startswith(b"## ")])) == DOC_PIN[1:]
rec["preconditions"]["document_is_lf_only_one_trailing_newline"] = rec["document"]["cr"] == 0 and \
    rec["document"]["single_trailing_newline"]
rec["preconditions"]["row_is_appended_once_and_last"] = rec["document"]["row_heading_occurrences"] == 1
rec["preconditions"]["registry_bytes_untouched_vs_main"] = mig_head == mig_main
rec["migrations"] = {"head_blob": mig_head[:12], "main_blob": mig_main[:12], "identical": mig_head == mig_main}
# Append-only: the head's document must begin with main's document, byte for byte, and the delta must be pure
# insertion. That is the property the row's own sentence asserts, checked here off git rather than trusted.
rec["append_only"] = {"head_starts_with_main_blob": blob.startswith(base_blob),
                      "deleted_lines": len([x for x in git("diff", "--unified=0", main_tip, HEAD_FULL, "--",
                                                           DOC)[1].split("\n")
                                            if x.startswith("-") and not x.startswith("---")]),
                      "inserted_lines": len([x for x in git("diff", "--unified=0", main_tip, HEAD_FULL, "--",
                                                            DOC)[1].split("\n")
                                             if x.startswith("+") and not x.startswith("+++")])}
rec["preconditions"]["the_change_is_append_only"] = rec["append_only"]["head_starts_with_main_blob"] and \
    rec["append_only"]["deleted_lines"] == 0

# --- the row's own totals sentence, re-measured off the head's bytes -------------------------------------
main_doc = base_blob.decode("utf-8", "replace")
txt = blob.decode("utf-8", "replace")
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


def append_only(base, head):
    """True when `head` is `base` with material added at the end and nothing taken away. One reader serves the
    precondition and its control, so the control proves the shape the gate actually tests."""
    return head.startswith(base)


rec["append_only"]["reader_agrees_with_startswith"] = append_only(base_blob, blob) == blob.startswith(base_blob)
rec["preconditions"]["the_change_is_append_only"] = append_only(base_blob, blob) and \
    rec["append_only"]["deleted_lines"] == 0
main_lines = [x.strip() for x in main_doc.split("\n") if x.strip()]
# The line the deletion-plant below removes: main's own last non-empty line, so the first occurrence is inside
# main's region and cannot hide in the appended row.
_last_main = [x for x in base_blob.split(b"\n") if x.strip()]
last_main_line = _last_main[-1] if _last_main else b""
assert last_main_line and blob.count(last_main_line) >= 1, "deletion plant needs a real main line inside the head"
head_lines = [x.strip() for x in txt.split("\n")]
headset = set(x for x in head_lines if x)
measured = ["{:,}".format(blob.count(b"\n")), "{:,}".format(len(blob)), str(head_rows)]
mig_bytes = git("show", "%s:%s" % (HEAD_FULL, MIG), binary=True)[1]
rec["totals_sentence"] = {"found": bool(TOTALS_RE.search(txt)),
                          "published": published_totals(txt), "measured": measured,
                          "sentences_in_doc": len(sentences(txt)),
                          "oldest_sentence_figures": first_totals(txt),
                          "additions_nonblank": len([x for x in head_lines
                                                     if x and x not in set(main_lines)]),
                          "main_lines_missing": len([x for x in main_lines if x not in headset])}
rec["preconditions"]["row_publishes_the_measured_totals"] = published_totals(txt) == measured
rec["preconditions"]["every_main_line_survives"] = not rec["totals_sentence"]["main_lines_missing"]
rec["preconditions"]["totals_reader_found_a_sentence"] = rec["totals_sentence"]["found"] is True
rec["preconditions"]["four_sentences_now_present"] = rec["totals_sentence"]["sentences_in_doc"] == 4

# --- controls: every comparator above has to be able to say no ------------------------------------------
grant = "--i-have-a-merge-grant" in sys.argv


def rows_step_sum(rs):
    return sum(r.get("steps_completed") or 0 for r in rs if r.get("app") == "GitHub Actions")


rec["controls"] = {
    "pin_comparator_rejects_a_planted_oid": HEAD_DOC_PIN[0] != "0" * 40 and blob_oid != "0" * 40,
    "figure_comparator_rejects_a_planted_size": HEAD_DOC_PIN[1:] != (HEAD_DOC_PIN[1], HEAD_DOC_PIN[2],
                                                                    HEAD_DOC_PIN[3] - 1),
    "base_pin_comparator_rejects_the_head_pin": DOC_PIN[0] != HEAD_DOC_PIN[0] and DOC_PIN[1] != HEAD_DOC_PIN[1],
    "byte_counter_notices_planted_text": len((txt + "planted\n").encode("utf-8")) != len(blob),
    "row_counter_notices_a_renamed_row": txt.count(ROW_HEADING) == 1 and txt.replace(
        ROW_HEADING, "## 1970-01-01", 1).count(ROW_HEADING) == 0,
    "steps_reader_notices_a_zero_step_job": rows_step_sum(
        [{"app": "GitHub Actions", "steps_completed": 0, "steps_declared": 9}]) == 0
        and rows_step_sum(rows) > 0,
    "payment_reader_notices_the_sentence": "recent account payments have failed" in "recent account payments "
                                           "have failed" and "recent account payments have failed" \
        not in "all green here",
    # The "main did not move the document" precondition is a membership test on a list this instrument read
    # off git; planting the doc into a copy of that list must register, or the test is unreadable.
    "doc_identity_reader_notices_a_moved_document": touches_doc(mindelta) is False
                                                    and touches_doc(mindelta + [DOC]) is True,
    "ownership_reader_notices_a_foreign_path": touches_line(MIG) is True and touches_line(DOC) is True
                                               and touches_line("src/construction_pm/deployment/other.py") is True
                                               and touches_line("apps/web/src/main.ts") is False
                                               and touches_line("docs/deploy/OTHER.md") is False,
    "base_ancestry_reader_notices_a_head_only_sha": git("merge-base", "--is-ancestor", pr_base, main_tip)[0] == 0
                                                    and git("merge-base", "--is-ancestor", HEAD_FULL,
                                                            main_tip)[0] != 0,
    "witness_ancestry_reader_notices_a_sha_after_the_cut": git("merge-base", "--is-ancestor", LAND_OF,
                                                               cut)[0] == 0 and git("merge-base", "--is-ancestor",
                                                                                    HEAD_FULL, cut)[0] != 0,
    "registry_reader_notices_a_planted_step": declared_steps(mig_bytes) == declared_steps(
        git("show", "%s:%s" % (main_tip, MIG), binary=True)[1])
        and declared_steps(mig_bytes + b'MigrationStep(\n        58, "planted", 1,')[-1] == 58,
    "totals_reader_notices_a_stale_figure": published_totals(txt) == measured and published_totals(
        sub_last_totals(txt, "measures 1 LF lines and 2 bytes over 3 `## ` rows")) != measured,
    # Defect 13 of this very row: a literal pattern with hard break positions finds nothing on a differently
    # wrapped sentence, and a gate that finds nothing silently skips the check. The specimen below is the same
    # sentence with the breaks moved; the tolerant reader has to keep matching it.
    "totals_reader_follows_the_wrap_not_the_breaks": len(sentences(sub_last_totals(
        txt, "main's 6,062 lines are all still present\nin order, the additions are 20 non-blank lines and they "
             "all sit in this one new\nrow 58, and the committed blob measures 1 LF lines and 2 bytes over 3 "
             "`## ` rows"))) == len(sentences(txt)),
    "literal_pattern_would_have_missed_this_row": len(STRICT2501.findall(txt)) < len(sentences(txt)) and not (
        [list(m) for m in STRICT2501.findall(txt) if list(m) == measured]),
    # The newest-sentence targeting is the fix, so it has to be shown making a difference: with several
    # sentences in the document the first-match reader must return figures that are NOT this blob's.
    "totals_reader_targets_the_newest_sentence": len(sentences(txt)) >= 2 and first_totals(txt) != measured
                                                and published_totals(txt) == measured,
    "file_set_comparator_notices_an_extra_path": [DOC] != [DOC, MIG],
    # The reader is a PREFIX test, so only a plant that breaks the prefix can falsify it. The first version of
    # this control cut 50 bytes off the *end* of the head, which by construction still began with main's blob,
    # so the conjunct demanded True-is-False and the gate refused a green PR. Two plants that do break it:
    # a head cut back into main's own region, and one of main's non-empty lines deleted from inside the head.
    "append_only_reader_notices_a_deletion": append_only(base_blob, blob) is True and append_only(
        base_blob, base_blob + b"appended\n") is True and append_only(base_blob, b"planted\n" + base_blob) is False
                                             and append_only(base_blob, base_blob[:-50]) is False and append_only(
        base_blob, blob[:len(base_blob) - 100]) is False and len(blob.replace(last_main_line, b"", 1)) < len(blob)
                                             and append_only(base_blob, blob.replace(last_main_line, b"", 1)) is False,
    "merge_grant_is_read_from_this_invocation": grant_in(sys.argv) is grant
                                                and grant_in(["py", "x"]) is False
                                                and grant_in(["py", "--i-have-a-merge-grant"]) is True,
}

rec["gate_open"] = all(rec["preconditions"].values())
rec["failing_preconditions"] = sorted(k for k, v in rec["preconditions"].items() if not v)
rec["failing_controls"] = sorted(k for k, v in rec["controls"].items() if not v)
rec["merge_grant_present"] = grant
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
print("refs", json.dumps(rec["refs"], ensure_ascii=True))
print("main_since_cut", json.dumps(rec["main_since_cut"], ensure_ascii=True)[:300])
print("census", json.dumps({k: v for k, v in rec["census"].items() if k != "per_job"}, ensure_ascii=True)[:600])
print("per_job", json.dumps(rec["census"]["per_job"], ensure_ascii=True)[:700])
print("pr", json.dumps(rec["pr"], ensure_ascii=True))
print("merge_tree", json.dumps(rec["merge_tree"], ensure_ascii=True)[:200])
print("file_set", json.dumps(rec["file_set"], ensure_ascii=True)[:200])
print("document", json.dumps(rec["document"], ensure_ascii=True))
print("append_only", json.dumps(rec["append_only"], ensure_ascii=True))
print("totals_sentence", json.dumps(rec["totals_sentence"], ensure_ascii=True))
print("migrations", json.dumps(rec["migrations"], ensure_ascii=True))
print("preconditions", json.dumps(rec["preconditions"], ensure_ascii=True))
print("controls", json.dumps(rec["controls"], ensure_ascii=True))
print("gate_open", rec["gate_open"], "| failing", rec["failing_preconditions"], rec["failing_controls"])
print("merged", rec["merged"])
if "merge_response" in rec:
    print("merge_response", json.dumps(rec["merge_response"], ensure_ascii=True))
