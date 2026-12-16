"""Whole-unit gate for the witness-pointer reachability audit (line 3, 2026-12-16).

Runs the legs that prove this unit is what it claims to be and prints one verdict per leg:

  compile     every python file in the bundle compiles with the builtin compile(), as ASCII source;
  shape       the shipped matrix shape verifier is green on the head's matrix and still reports 104
            requirement rows, 118 section 2.1 rows, 7 VERIFIED stamps and open=94;
  determinism re-emitting the table at the pinned ref reproduces the committed table byte for byte,
            and emitting twice at that ref is identical;
  splice      the splice tool refuses to apply section 2.3 a second time;
  prose       every integer the new prose quotes is read back out of a committed measurement file, so
            the note cannot drift from the run it describes;
  scope       ledger-witness-scope.py is green and each of its planted mutants is caught;
  digest      sha256 of every path this unit authored at the head, for the landing proof.

Usage:
    py -3 ledger-witness-gate.py [--ref HEAD]

Exit 0 only when every leg is green; a leg that cannot run counts as red, not as a pass.
"""
import argparse
import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MATRIX_REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
PINNED_REF = "98d224a50"
SHAPE_TOOL = os.path.join("docs", "workspace", "evidence", "line3-ledger-reconcile-2026-12-16",
                          "ledger-verify-matrix.py")
EXPECT_SHAPE = ["main_rows=104 main_shape_problems=0", "history_rows=118 history_shape_problems=0",
                "VERIFIED:7", "TOTALS status_rows=104 open=94"]
ENV = dict(os.environ, PYTHONIOENCODING="utf8")
NUMWORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
            "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11",
            "twelve": "12"}
DETAIL = re.compile(r"^\s+([A-Z][A-Z0-9]*-\d{3})\s+line=\d+\s+([0-9a-f]{7,40})\s")


def repo():
    return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                          text=True).stdout.strip()


def run(cwd, *a):
    r = subprocess.run(list(a), cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=ENV)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def merge_base(root_dir):
    return run(root_dir, "git", "merge-base", "origin/main", "HEAD")[1].strip() or "origin/main"


def matrix_at(root_dir, ref):
    rc, out = run(root_dir, "git", "show", "%s:%s" % (ref, MATRIX_REL))
    if rc != 0 or not out:
        raise RuntimeError("cannot read the matrix at %s" % ref)
    return out


def read_bundle(name):
    return io.open(os.path.join(HERE, name), encoding="utf-8", newline="").read().replace("\r\n", "\n")


def num(text, pattern):
    m = re.search(pattern, text)
    return int(m.group(1)) if m else None


def digits_prose(text):
    low = text.replace("\n", " ")
    for w, d in NUMWORDS.items():
        low = re.sub(r"\b%s\b" % w, d, low, flags=re.I)
    return re.sub(r"\s+", " ", low)


def distinct_objects(reading):
    """Objects in a census reading after merging prefix forms, ignoring which row cited them."""
    toks = [m.group(2) for m in (DETAIL.match(l) for l in reading.split("\n")) if m]
    groups = []
    for t in sorted(set(toks), key=len):
        if not any(g.startswith(t) or t.startswith(g) for g in groups):
            groups.append(t)
    return len(groups), len(set(toks))


def leg_compile(results):
    files = sorted(f for f in os.listdir(HERE) if f.endswith(".py"))
    bad = []
    for f in files:
        src = read_bundle(f)
        try:
            compile(src, f, "exec")
        except SyntaxError as e:
            bad.append("%s:%s" % (f, e.msg))
        if any(ord(c) > 127 for c in src):
            bad.append("%s:non_ascii_source" % f)
    results.append(("compile", not bad, "files=%d %s" % (len(files), "all_parse" if not bad else bad)))


def leg_shape(results, ref):
    root_dir = repo()
    tmp = os.path.join(tempfile.mkdtemp(), "matrix.md")
    io.open(tmp, "w", encoding="utf-8", newline="").write(
        matrix_at(root_dir, ref).replace("\n", "\r\n"))
    rc, out = run(root_dir, sys.executable, SHAPE_TOOL, tmp)
    missing = [e for e in EXPECT_SHAPE if e not in out]
    results.append(("shape", rc == 0 and not missing, "exit=%d missing=%s" % (rc, missing or "none")))


def leg_determinism(results):
    root_dir = repo()
    d = tempfile.mkdtemp()
    a, b = os.path.join(d, "one.md"), os.path.join(d, "two.md")
    rc1, _ = run(root_dir, sys.executable, os.path.join(HERE, "ledger-witness-reach.py"),
                 "--ref", PINNED_REF, "--emit", a)
    rc2, _ = run(root_dir, sys.executable, os.path.join(HERE, "ledger-witness-reach.py"),
                 "--ref", PINNED_REF, "--emit", b)
    if rc1 or rc2:
        results.append(("determinism", False, "emit_exit=%d/%d" % (rc1, rc2)))
        return
    fa = io.open(a, "rb").read()
    fb = io.open(b, "rb").read()
    committed = io.open(os.path.join(HERE, "witness-table.md"), "rb").read()
    results.append(("determinism", fa == fb == committed,
                    "twice_identical=%s matches_committed=%s sha256_16=%s" %
                    (fa == fb, fa == committed, sha(fa.decode("utf-8", "replace"))[:16])))


def leg_splice(results):
    root_dir = repo()
    tmp = os.path.join(tempfile.mkdtemp(), "matrix.md")
    io.open(tmp, "w", encoding="utf-8", newline="").write(
        matrix_at(root_dir, "HEAD").replace("\n", "\r\n"))
    rc, out = run(root_dir, sys.executable, os.path.join(HERE, "ledger-witness-splice.py"),
                  "--check", "--matrix", tmp)
    refused = "VERDICT=REFUSED reason=section_2.3_already_present" in out
    results.append(("splice", rc == 1 and refused, "exit=%d refused=%s out=%s"
                    % (rc, refused, out.strip().splitlines()[-1:])))


def noncommit_kinds():
    """(commit-cued tokens that are not commits, trees, blobs, distinct such objects)."""
    import json
    data = json.loads(read_bundle("witness-census-all.json"))
    types, commit_cued = {}, set()
    for hits in data["per_row"].values():
        for h in hits:
            if h["class"] == "not a commit object":
                types[h["token"]] = h["info"]
                if h.get("cite") in ("commit", "bare"):
                    commit_cued.add(h["token"])
    vals = list(types.values())
    return len(commit_cued), vals.count("tree"), vals.count("blob"), len(types)


def leg_prose(results):
    ver = read_bundle("witness-census-verified.txt")
    allt = read_bundle("witness-census-all.txt")
    head = read_bundle("witness-census-head.txt")
    ahead = read_bundle("witness-census-all-head.txt")
    prose = digits_prose(read_bundle("section-23-prose.md") + "\n" + read_bundle("history-row.md"))

    v_ptr = num(ver, r"pointers=(\d+) ")
    v_obj = num(ver, r"distinct_objects_cited=(\d+)")
    v_com = num(ver, r"commit_citations=(\d+)")
    v_idt = num(ver, r"identifier_citations=(\d+)")
    v_off = num(ver, r"commit_citations_not_on_[^=]*=(\d+)")
    v_rows = num(ver, r"history_rows_matched=(\d+)")
    v_bun = num(ver, r"distinct_cited_bundles=(\d+)")
    v_branch = num(ver, r"=\d+ \(branch commit off main=(\d+)")
    v_absent = num(ver, r"absent from this clone=(\d+)\)")
    groups = v_obj  # the tool's own count is per row: a shared pointer is counted once per row
    distinct, _seen = distinct_objects(ver)  # merged across rows, so ACT-018/ACT-019 count once
    a_ptr = num(allt, r"pointers=(\d+) ")
    a_rows = num(allt, r"history_rows_matched=(\d+)")
    a_obj = num(allt, r"distinct_objects_cited=(\d+)")
    a_com = num(allt, r"commit_citations=(\d+)")
    a_off = num(allt, r"commit_citations_not_on_[^=]*=(\d+)")
    a_aff = num(allt, r"rows_in_scope_holding_an_off_main_commit_pointer=(\d+) of")
    a_branch = num(allt, r"=\d+ \(branch commit off main=(\d+)")
    a_notcommit = num(allt, r"not a commit object=(\d+),")
    a_absent = num(allt, r"absent from this clone=(\d+)\)")
    a_cue = dict(re.findall(r"(commit|identifier|bare)=(\d+)",
                            re.search(r"citations_by_nearest_cue_word=(.*)", allt).group(1)))
    a_nc_tokens = num(allt, r"pointers=\d+ on main=\d+ branch commit off main=\d+ "
                           r"not a commit object=(\d+)")
    nc_cued, trees, blobs, nc_distinct = noncommit_kinds()
    h_ptr = num(ahead, r"pointers=(\d+) ")
    h_rows = num(ahead, r"history_rows_matched=(\d+)")
    h_com = num(ahead, r"commit_citations=(\d+)")
    h_off = num(ahead, r"commit_citations_not_on_[^=]*=(\d+)")
    h_aff = num(ahead, r"rows_in_scope_holding_an_off_main_commit_pointer=(\d+)")
    hc_com = num(head, r"commit_citations=(\d+)")
    hc_off = num(head, r"commit_citations_not_on_[^=]*=(\d+)")

    claims = [
        ("%d section 2.1 rows carry %d pointer citations resolving to %d row-level groups over %d "
         "distinct objects" % (v_rows, v_ptr, groups, distinct), "VERIFIED rows/pointers/groups"),
        ("%d cited as commits and %d as content digests" % (v_com, v_idt),
         "commit=%d identifier=%d" % (v_com, v_idt)),
        ("only %d are ancestors of" % (v_com - v_off), "on_main_groups=%d off_main=%d"
         % (v_com - v_off, v_off)),
        ("The other %d are not: %d resolve as commits that" % (v_off, v_branch),
         "para-2 class split"),
        ("and %d are not in this clone at all" % v_absent, "para-2 absent"),
        ("%d of the %d are commit objects this clone holds" % (v_branch, v_off),
         "para-3 branch count"),
        ("the other %d groups" % v_absent, "absent_groups=%d branch+absent=%d of off=%d"
         % (v_absent, v_branch + v_absent, v_off)),
        ("All %d evidence bundles those rows name do exist at the ref" % v_bun,
         "bundles=%d missing=0" % v_bun),
        ("the same run reads %d citations in %d rows, %d distinct objects" % (a_ptr, a_rows, a_obj),
         "all: pointers=%d rows=%d groups=%d" % (a_ptr, a_rows, a_obj)),
        ("cue split %s commit / %s identifier / %s bare" % (a_cue["commit"], a_cue["identifier"],
                                                            a_cue["bare"]), "cue=%s" % a_cue),
        ("%d of the %d commit-cited objects are not ancestors" % (a_off, a_com),
         "base off=%d of commit-cited=%d" % (a_off, a_com)),
        ("%d branch commits, %d objects missing from this clone, and %d tokens that resolve to a git "
         "object which is not a commit" % (a_branch, a_absent, a_notcommit),
         "aggregate class split sums to %d" % a_off),
        ("%d of the %d rows hold at least one such pointer" % (a_aff, a_rows),
         "affected=%d of matched=%d" % (a_aff, a_rows)),
        ("over all %d section 2.1 rows - %d citations, %d commit citations, %d of them not ancestors"
         % (a_rows, a_ptr, a_com, a_off), "history-row aggregate"),
        ("%d rows affected" % a_aff, "history-row affected"),
        ("%d tokens resolve to non-commit git objects (%d trees and %d blobs)"
         % (a_nc_tokens, trees, blobs), "non-commit tokens=%d objects=%d trees=%d blobs=%d"
         % (a_nc_tokens, nc_distinct, trees, blobs)),
        ("The %d counted among the commit citations" % nc_cued, "cue-mislabelled=%d" % nc_cued),
        ("reads %d citations in %d rows, %d of them commit citations, still %d not ancestors of"
         % (h_ptr, h_rows, h_com, h_off), "landed aggregate"),
        ("still %d rows affected" % h_aff, "landed_affected=%d" % h_aff),
        ("is the %d" % (a_rows + 1), "own row index=%d" % (a_rows + 1)),
        ("of the %d commit citations in the section 2.1 rows" % v_com, "history-row VERIFIED count"),
        ("%d name commits that" % (v_com - v_off), "history-row on-main"),
        ("the %d further hex-shaped tokens" % v_idt, "history-row digest tokens"),
    ]
    missing = ["%s <- %r" % (lbl, n[:64]) for n, lbl in claims if digits_prose(n) not in prose]
    ints = [v_ptr, v_obj, v_com, v_idt, v_off, v_rows, v_bun, v_branch, v_absent, a_ptr, a_rows,
            a_obj, a_com, a_off, a_aff, a_branch, a_absent, a_notcommit, a_nc_tokens, h_ptr, h_rows,
            h_com, h_off, h_aff, hc_com, hc_off, groups, distinct, trees, blobs, nc_cued,
            nc_distinct]
    sane = all(x is not None for x in ints)
    coherent = (v_branch + v_absent == v_off and groups == v_obj and distinct <= groups
                and a_branch + a_absent + a_notcommit == a_off
                and trees + blobs == nc_distinct and nc_cued <= a_notcommit)
    # the repair must add a resolvable pointer without creating a broken one
    effect = (hc_com - v_com == 1 and hc_off == v_off and h_off == a_off and h_aff == a_aff
              and h_ptr - a_ptr == 1 and h_rows - a_rows == 1)
    results.append(("prose", sane and coherent and not missing and effect,
                    "claims=%d unverified=%s coherent=%s repair_effect=%s"
                    % (len(claims), missing or "none", coherent, effect)))


def leg_scope(results):
    root_dir = repo()
    tool = os.path.join(HERE, "ledger-witness-scope.py")
    rc, out = run(root_dir, sys.executable, tool)
    rc2, out2 = run(root_dir, sys.executable, tool, "--selftest")
    uncaught = num(out2, r"uncaught=(\d+)")
    planted = num(out2, r"planted=(\d+)")
    for line in out.splitlines():
        if line.startswith(("base=", "SCOPE=", "  note", "  fail")):
            print("   ", line)
    for line in out2.splitlines():
        if line.startswith(("clean=", "mutant", "restored=", "SELFTEST=")):
            print("   ", line)
    results.append(("scope", rc == 0 and rc2 == 0 and uncaught == 0 and (planted or 0) >= 6,
                    "scope_exit=%d selftest_exit=%d planted=%s uncaught=%s"
                    % (rc, rc2, planted, uncaught)))


def leg_digest(results):
    root_dir = repo()
    base = merge_base(root_dir)
    rc, out = run(root_dir, "git", "diff", "--name-only", "%s..HEAD" % base)
    names = sorted(n.strip() for n in out.splitlines() if n.strip())
    outside = [n for n in names if not (n == MATRIX_REL or n.startswith(
        "docs/workspace/evidence/line3-witness-reachability-2026-12-16/"))]
    print("  merge_base=%s authored=%d" % (base[:11], len(names)))
    for n in names:
        rc2, blob = run(root_dir, "git", "show", "%s:%s" % ("HEAD", n))
        if rc2 != 0:
            print("  MISSING %s" % n)
            continue
        print("  %s  %5d B  %s" % (sha(blob)[:16], len(blob), n.replace(
            "docs/workspace/evidence/line3-witness-reachability-2026-12-16/", "e/")))
    results.append(("digest", rc == 0 and not outside and len(names) >= 10,
                    "files=%d out_of_scope=%s" % (len(names), outside or "none")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="HEAD")
    args = ap.parse_args()
    results = []
    legs = [("compile", leg_compile), ("shape", lambda r: leg_shape(r, args.ref)),
            ("determinism", leg_determinism), ("splice", leg_splice), ("prose", leg_prose),
            ("scope", leg_scope), ("digest", leg_digest)]
    for name, fn in legs:
        try:
            fn(results)
        except Exception as e:
            results.append((name, False, "%s: %s" % (type(e).__name__, str(e)[:120])))
        for r in results:
            if r[0] == name:
                print("%-12s %s" % (name, "GREEN" if r[1] else "RED"))
    print("")
    red = sum(0 if ok else 1 for _, ok, _ in results)
    for name, ok, detail in results:
        print("%-12s %-5s %s" % (name, "GREEN" if ok else "RED", detail))
    print("GATE=%s legs=%d red=%d" % ("GREEN" if red == 0 else "RED", len(results), red))
    return 0 if red == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
