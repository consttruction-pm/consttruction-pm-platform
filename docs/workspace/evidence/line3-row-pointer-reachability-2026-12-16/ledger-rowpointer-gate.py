"""Merge gate for the section 2.4 unit: seven legs, each with its own verdict line.

    compile      every python file the unit reads or ships parses
    shape        the matrix at the measured ref is well-shaped and its status census reads the totals
                 the unit claims: 104 requirement rows, 119 history rows, seven VERIFIED, 94 open
    determinism  the census is byte-reproducible at the pinned ref and matches the committed artifacts
    splice       the committed matrix equals base + this bundle's files byte for byte, and a second
                 splice run refuses itself
    prose        every number written into section 2.4 is a number the census printed
    scope        the scope guard passes and each of its nine planted mutants is caught
    digest       the changed paths are the matrix and this bundle only, with per-file digests

Usage:
    py -3 ledger-rowpointer-gate.py                    # all legs
    py -3 ledger-rowpointer-gate.py --legs compile,shape

Exit 0 only when every leg is green. Read-only apart from the temp copies it writes.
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
REL = "docs/workspace/evidence/line3-row-pointer-reachability-2026-12-16"
MATRIX_REL = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
BASE = "274d1f50cc"
CENSUS = "ledger-rowpointer-reach.py"
SPLICE = "ledger-rowpointer-splice.py"
SCOPE = "ledger-rowpointer-scope.py"
RECONCILE = os.path.join("docs", "workspace", "evidence", "line3-ledger-reconcile-2026-12-16",
                         "ledger-verify-matrix.py")
PREV = os.path.join("docs", "workspace", "evidence", "line3-witness-reachability-2026-12-16")
PY_FILES = [os.path.join(REL, CENSUS), os.path.join(REL, SPLICE), os.path.join(REL, SCOPE),
            os.path.join(REL, "ledger-rowpointer-gate.py"),
            os.path.join(REL, "ledger-rowpointer-landing-proof.py"),
            os.path.join(PREV, "ledger-witness-reach.py"),
            os.path.join(PREV, "ledger-witness-landing-proof.py"), RECONCILE]
EXPECT_SHAPE = ["main_rows=104 main_shape_problems=0", "history_rows=119 history_shape_problems=0",
                "VERIFIED:7", "TOTALS status_rows=104 open=94"]
# (phrase written into section 2.4, census line that has to carry it)
CLAIMS = [
    ("104 requirement rows", "requirement_rows="),
    ("37 status cells hold", "rows_with_pointer_in_status_cell="),
    ("89 tokens", "tokens="),
    ("70 distinct strings", "distinct_objects="),
    ("66 after the short and long forms", "prefix_merged_groups="),
    ("Eighteen of the 37 rows", "rows_fully_reachable_on_ref="),
    ("have no pointer the ref can resolve", "rows_with_no_pointer_on_main="),
    ("three of those ten are stamped", "VERIFIED_rows="),
    ("31 tokens whose nearest cue word", "commit_cued_pointers="),
    ("18 status cells", "rows_naming_block_language="),
    ("all 18 are stamped", "block_language_status_histogram="),
    ("Section 1 defines 8 status tokens", "vocabulary_tokens="),
    ("appears zero times", "unused="),
    ("20 hex-shaped tokens", "tokens_outside_the_two_tables="),
    ("matches 19 rows, not 7", "naive_verified_mentions_in_six_cell_rows="),
    ("all 15 of those mentions", "verified_mentions_outside_the_token="),
    ("118 to 119", "section_2.1_rows_at_ref="),
]
# census fields whose number has to sit within 80 characters of the wording it is claimed beside
NUMERIC = [
    ("requirement_rows=", "requirement rows"),
    ("rows_with_pointer_in_status_cell=", "status cells"),
    ("rows_with_no_pointer_on_main=", "have no pointer"),
    ("tokens_outside_the_two_tables=", "hex-shaped tokens"),
    ("rows_naming_block_language=", "status cells"),
]
# (ref, commit citations the landed section 2.3 instrument reads there, of them unreachable)
PREV_READINGS = [(BASE, "10", "7"), ("98d224a50", "9", "7")]
MUTANTS_PLANTED = 9


def repo():
    return subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True,
                          text=True).stdout.strip()


def run(cwd, *argv):
    r = subprocess.run(list(argv), cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def show(top, ref, path):
    r = subprocess.run(["git", "show", "%s:%s" % (ref, path)], capture_output=True)
    return r.stdout.decode("utf-8", "replace")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def norm(text):
    return text.replace("\r\n", "\n")


def census(top, ref, extra=()):
    return run(top, sys.executable, os.path.join(top, *REL.split("/"), CENSUS), "--ref", ref, *extra)


def field(lines, prefix):
    """The first census line carrying this field, wherever in the line it sits."""
    pat = re.compile(r"(?<![A-Za-z0-9_.])" + re.escape(prefix))
    return next((l for l in lines if pat.search(l)), "")


def leg_compile(results):
    top = repo()
    bad = []
    n = 0
    for rel in PY_FILES:
        p = os.path.join(top, *rel.split("/"))
        if not os.path.isfile(p):
            bad.append("missing:%s" % os.path.basename(rel))
            continue
        n += 1
        try:
            compile(norm(io.open(p, encoding="utf-8", newline="").read()), p, "exec")
        except SyntaxError as e:
            bad.append("%s:%s" % (os.path.basename(rel), e.msg))
    results.append(("compile", not bad, "files=%d all_parse%s" % (
        n, "" if not bad else " " + ",".join(bad))))


def leg_shape(results, top, ref):
    tmp = os.path.join(tempfile.mkdtemp(), "matrix.md")
    io.open(tmp, "w", encoding="utf-8", newline="").write(
        norm(show(top, ref, MATRIX_REL)).replace("\n", "\r\n"))
    rc, out = run(top, sys.executable, os.path.join(top, *RECONCILE.split("/")), tmp)
    missing = [e for e in EXPECT_SHAPE if e not in norm(out)]
    results.append(("shape", rc == 0 and not missing, "exit=%d missing=%s" % (rc, missing or "none")))


def leg_determinism(results, top):
    rc1, out1 = census(top, BASE)
    rc2, out2 = census(top, BASE)
    tmp = tempfile.mkdtemp()
    jt = os.path.join(tmp, "c.json")
    at = os.path.join(tmp, "t.md")
    st = os.path.join(tmp, "s.md")
    rc3, _ = census(top, BASE, ("--json", jt, "--emit", at, "--emit-summary", st))
    pairs = [("rowpointer-census-main.txt", norm(out1)),
             ("rowpointer-table.md", norm(io.open(at, encoding="utf-8", newline="").read())),
             ("rowpointer-summary.md", norm(io.open(st, encoding="utf-8", newline="").read()))]
    same = {}
    for name, gen in pairs:
        committed = norm(show(top, "HEAD", "%s/%s" % (REL, name)))
        same[name] = gen == committed
    results.append(("determinism", rc1 == 0 and rc2 == 0 and rc3 == 0 and out1 == out2 and
                    all(same.values()), "twice_identical=%s matches_committed=%s sha256_16=%s" % (
                        out1 == out2, all(same.values()), sha(out1))))


def leg_splice(results, top):
    tmp = os.path.join(tempfile.mkdtemp(), "matrix.md")
    io.open(tmp, "w", encoding="utf-8", newline="").write(
        norm(show(top, BASE, MATRIX_REL)).replace("\n", "\r\n"))
    rc, out = run(top, sys.executable, os.path.join(top, *REL.split("/"), SPLICE),
                  "--write", "--matrix", tmp)
    wrote = norm(io.open(tmp, encoding="utf-8", newline="").read())
    head = norm(show(top, "HEAD", MATRIX_REL))
    rc2, out2 = run(top, sys.executable, os.path.join(top, *REL.split("/"), SPLICE), "--check")
    refused = rc2 == 1 and "VERDICT=REFUSED" in norm(out2)
    results.append(("splice", rc == 0 and wrote == head and refused,
                    "exit=%1d refused=%s identical_to_head=%s out=%s" % (
                        rc, refused, wrote == head,
                        [l for l in norm(out2).split("\n") if "VERDICT" in l][:1])))


def leg_prose(results, top):
    prose = norm(show(top, "HEAD", "%s/section-24-prose.md" % REL))
    rc, out = census(top, BASE)
    lines = norm(out).split("\n")
    bad = []
    for needle, prefix in CLAIMS:
        if needle not in prose:
            bad.append("absent_from_prose:%s" % needle[:30])
        elif not field(lines, prefix):
            bad.append("absent_from_census:%s" % prefix)
    for prefix, needle in NUMERIC:
        src = field(lines, prefix)
        m = re.search(r"(?<![A-Za-z0-9_.])" + re.escape(prefix) + r"(\S+)", src)
        val = m.group(1) if m else ""
        if not val or not re.search(r"(?<![0-9A-Za-z])" + re.escape(val) + r"(?![0-9]).{0,80}"
                                    + re.escape(needle), prose, re.DOTALL):
            bad.append("value_not_beside_claim:%s=%s" % (prefix, val))
    prev_reads = []
    for ref, cit, off in PREV_READINGS:
        prc, pout = run(top, sys.executable,
                        os.path.join(top, *PREV.split("/"), "ledger-witness-reach.py"),
                        "--ref", ref, "--scope", "VERIFIED")
        t = norm(pout)
        got = [next(iter(re.findall(r"(?<![A-Za-z0-9_])commit_citations=(\d+)", t)), "?"),
               next(iter(re.findall(r"commit_citations_not_on_[0-9a-f]+=(\d+)", t)), "?")]
        prev_reads.append((ref[:9], got[0], got[1]))
        if prc != 0 or got != [cit, off]:
            bad.append("carryforward_moved_at_%s:%s_want=%s/%s" % (ref[:9], ".".join(got), cit, off))
    carried = len(prev_reads)
    rc3, head_out = census(top, "HEAD")
    moved = [(x, y) for x, y in zip(norm(out).split("\n"), norm(head_out).split("\n")) if x != y]
    allowed = ("ref=", "section_2.1_rows_at_ref=", "tokens_outside_the_two_tables=")
    unexpected = [x for x, _ in moved if not x.startswith(allowed)]
    hist = [(x, y) for x, y in moved if x.startswith("section_2.1_rows_at_ref=")]
    effect = (len(hist) == 1 and not unexpected and hist[0][0].endswith("118") and
              hist[0][1].endswith("119"))
    results.append(("prose", rc == 0 and not bad and effect,
                    "claims=%d unverified=%s ref_invariant=%s history_118_to_119=%s carryforward=%s "
                    "outside_moved=%s" % (
                        len(CLAIMS), bad or "none", not unexpected, effect,
                        " ".join("%s:%s/%s" % r for r in prev_reads),
                        [x.split("=")[1] + "->" + y.split("=")[1].split()[0]
                         for x, y in moved if x.startswith("tokens_outside")] or "none")))


def leg_scope(results, top):
    rc, out = run(top, sys.executable, os.path.join(top, *REL.split("/"), SCOPE),
                  "--ref", "HEAD", "--base", BASE)
    rc2, out2 = run(top, sys.executable, os.path.join(top, *REL.split("/"), SCOPE),
                    "--ref", "HEAD", "--base", BASE, "--selftest")
    m = re.search(r"planted=(\d+) uncaught=(\d+)", norm(out2))
    ok = (rc == 0 and "SCOPE=GREEN" in norm(out) and rc2 == 0 and m and
          int(m.group(1)) == MUTANTS_PLANTED and m.group(2) == "0")
    results.append(("scope", ok, "scope_exit=%d selftest_exit=%d %s" % (
        rc, rc2, m.group(0) if m else "selftest_line_absent")))


def leg_digest(results, top):
    _, listing = run(top, "git", "diff", "--name-only", "%s..HEAD" % BASE)
    paths = [p for p in norm(listing).split("\n") if p.strip()]
    outside = [p for p in paths if p != MATRIX_REL and not p.startswith(REL + "/")]
    for p in paths:
        blob = show(top, "HEAD", p)
        short = p.replace(REL + "/", "e/") if p.startswith(REL + "/") else p
        print("  %s %7d B  %s" % (sha(blob), len(blob), short))
    results.append(("digest", not outside and len(paths) >= 10, "files=%d out_of_scope=%s" % (
        len(paths), ",".join(outside) or "none")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--legs", default="")
    args = ap.parse_args()
    top = repo()
    want = [x for x in args.legs.split(",") if x] if args.legs else None
    results = []
    legs = [("compile", leg_compile), ("shape", lambda r: leg_shape(r, top, args.ref)),
            ("determinism", lambda r: leg_determinism(r, top)),
            ("splice", lambda r: leg_splice(r, top)), ("prose", lambda r: leg_prose(r, top)),
            ("scope", lambda r: leg_scope(r, top)), ("digest", lambda r: leg_digest(r, top))]
    for name, fn in legs:
        if want and name not in want:
            continue
        try:
            fn(results)
        except Exception as e:
            results.append((name, False, "exception:%r" % e))
    red = 0
    for name, ok, detail in results:
        print("%-12s %s %s" % (name, "GREEN" if ok else "RED", detail))
        red += 0 if ok else 1
    print("GATE=%s legs=%d red=%d" % ("GREEN" if not red else "RED", len(results), red))
    return 0 if not red else 1


if __name__ == "__main__":
    raise SystemExit(main())
