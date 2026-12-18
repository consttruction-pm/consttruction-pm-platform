"""Merge gate for the section 2.4 unit: seven legs, each with its own verdict line.

    compile      every python file the unit reads or ships parses
    shape        the matrix at the measured ref is well-shaped and its status census reads the totals
                 the unit claims: 104 requirement rows, 120 history rows, seven VERIFIED, 94 open
    determinism  the census is byte-reproducible at the published ref, matches the committed artifacts,
                 and still prints the figures the landed-ref transcript records
    splice       the committed matrix equals the base matrix with this bundle's block swapped in, and a
                 second insert run refuses itself
    prose        every number written into section 2.4 is a number the census printed at the ref it is
                 claimed for, including the landing-parent pair and section 2.3's four carry-forward
                 readings
    scope        the scope guard passes in replace mode and each of its nine planted mutants is caught
    digest       the changed paths are the matrix and this bundle only, with per-file digests

Round one of this unit inserted section 2.4 on top of `274d1f50cc` and merged as `fd23c4890`. This file
is round two: the block is replaced rather than inserted, no section 2.1 row is added, and the figures the
subsection now publishes are read at three refs instead of one. The four legs that measure an edit -
splice, prose's own-insert check, scope and digest - are diffed against the commit the follow-up lands on
top of, taken from `--parent`, because `main` moved after `fd23c4890` and another unit's matrix lines came
with it. The published pins stay pinned to the historical refs whose figures section 2.4 prints.

Usage:
    py -3 ledger-rowpointer-gate.py                          # all legs, parent = origin/main
    py -3 ledger-rowpointer-gate.py --legs compile,shape
    py -3 ledger-rowpointer-gate.py --parent <sha>            # measure against a named landing parent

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
PUB = "274d1f50cc"          # the ref whose figures section 2.4 publishes
PARENT = "10936dc0b"        # the commit #2514 merged on top of
BASE = "fd23c4890"          # the round-1 landed squash, whose census the landed transcript records
CENSUS = "ledger-rowpointer-reach.py"
SPLICE = "ledger-rowpointer-splice.py"
SCOPE = "ledger-rowpointer-scope.py"
RECONCILE = os.path.join("docs", "workspace", "evidence", "line3-ledger-reconcile-2026-12-16",
                         "ledger-verify-matrix.py")
PREV = os.path.join("docs", "workspace", "evidence", "line3-witness-reachability-2026-12-16")
PY_FILES = [os.path.join(REL, CENSUS), os.path.join(REL, SPLICE), os.path.join(REL, SCOPE),
            os.path.join(REL, "ledger-rowpointer-gate.py"),
            os.path.join(REL, "ledger-rowpointer-landing-proof.py"),
            os.path.join(REL, "ledger-rowpointer-census-landed.py"),
            os.path.join(REL, "ledger-rowpointer-ci-transcript.py"),
            os.path.join(PREV, "ledger-witness-reach.py"),
            os.path.join(PREV, "ledger-witness-landing-proof.py"), RECONCILE]
EXPECT_SHAPE = ["main_rows=104 main_shape_problems=0", "history_rows=120 history_shape_problems=0",
                "VERIFIED:7", "TOTALS status_rows=104 open=94"]
# (phrase written into section 2.4, census line that has to carry it, ref it was read at)
CLAIMS = [
    ("104 requirement rows", "requirement_rows=", PUB),
    ("37 status cells hold", "rows_with_pointer_in_status_cell=", PUB),
    ("89 tokens", "tokens=", PUB),
    ("70 distinct strings", "distinct_objects=", PUB),
    ("66 after the short and long forms", "prefix_merged_groups=", PUB),
    ("Eighteen of the 37 rows", "rows_fully_reachable_on_ref=", PUB),
    ("have no pointer the ref can resolve", "rows_with_no_pointer_on_main=", PUB),
    ("three of those ten are stamped", "VERIFIED_rows=", PUB),
    ("31 tokens whose nearest cue word", "commit_cued_pointers=", PUB),
    ("18 status cells", "rows_naming_block_language=", PUB),
    ("all 18 are stamped", "block_language_status_histogram=", PUB),
    ("Section 1 defines 8 status tokens", "vocabulary_tokens=", PUB),
    ("appears zero times", "unused=", PUB),
    ("20 hex-shaped tokens", "tokens_outside_the_two_tables=", PUB),
    ("matches 19 rows, not 7", "naive_verified_mentions_in_six_cell_rows=", PUB),
    ("all 15 of those mentions", "verified_mentions_outside_the_token=", PUB),
]
# (phrase in section 2.4, ref, census line that has to read exactly that way there)
PAIRED = [
    ("the same 104 requirement rows", "requirement_rows=104", PARENT),
    ("the same 37 rows with a pointer", "rows_with_pointer_in_status_cell=37", PARENT),
    ("the same 108 tokens", "tokens=108", PARENT),
    ("the same 43/51/2/12 classes", "on main=43 branch commit off main=51 not a commit object=2 "
                                    "absent from this clone=12", PARENT),
    ("17 rows fully reachable", "rows_fully_reachable_on_ref=17", PARENT),
    ("the same 104 requirement rows", "requirement_rows=104", BASE),
    ("the same 108 tokens", "tokens=108", BASE),
    ("the same 43/51/2/12 classes", "on main=43 branch commit off main=51 not a commit object=2 "
                                    "absent from this clone=12", BASE),
    ("17 rows fully reachable", "rows_fully_reachable_on_ref=17", BASE),
    ("goes from 119 to 120", "section_2.1_rows_at_ref=119", PARENT),
    ("goes from 119 to 120", "section_2.1_rows_at_ref=120", BASE),
    ("goes from 20 to 21", "tokens_outside_the_two_tables=20", PARENT),
    ("goes from 20 to 21", "tokens_outside_the_two_tables=21", BASE),
    ("10 with 7 at", "prev:10/7", PARENT),
    ("10 with 7 at", "prev:10/7", BASE),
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
PREV_READINGS = [(PUB, "10", "7"), (PARENT, "10", "7"), (BASE, "10", "7"), ("98d224a50", "9", "7")]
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
    rc1, out1 = census(top, PUB)
    rc2, out2 = census(top, PUB)
    tmp = tempfile.mkdtemp()
    jt = os.path.join(tmp, "c.json")
    at = os.path.join(tmp, "t.md")
    st = os.path.join(tmp, "s.md")
    rc3, _ = census(top, PUB, ("--json", jt, "--emit", at, "--emit-summary", st))
    pairs = [("rowpointer-census-main.txt", norm(out1)),
             ("rowpointer-table.md", norm(io.open(at, encoding="utf-8", newline="").read())),
             ("rowpointer-summary.md", norm(io.open(st, encoding="utf-8", newline="").read()))]
    same = {}
    for name, gen in pairs:
        committed = norm(show(top, "HEAD", "%s/%s" % (REL, name)))
        same[name] = gen == committed
    # the landed-ref transcript is generator output too, so the figures it recorded as SAME must still
    # be what the instrument prints at that ref
    rc4, out4 = census(top, BASE)
    landed = norm(show(top, "HEAD", "%s/rowpointer-census-landed.txt" % REL))
    stale = []
    for l in landed.split("\n"):
        if l.startswith("SAME    "):
            want = l[len("SAME    "):]
            # the bracket group names the fields that share the line; it is annotation, not census text
            want = re.split(r"\s{2}\[", want, maxsplit=1)[0]
            if want not in out4.split("\n"):
                stale.append(want[:48])
        if l.startswith("MOVED   "):
            right = l[len("MOVED   "):].split("  [", 1)[0].split(" -> ")[1]
            if right not in out4.split("\n"):
                stale.append("moved_right_not_in_landed:%s" % right[:36])
    # the transcript's own verdict lines: two must not appear, four must
    selfred = [x for x in ("CENSUS_LANDED=RED", "<absent>") if x in landed]
    selfred += [x for x in ("CENSUS_LANDED=GREEN", "absent_fields=none", "unexpected_moved=none",
                            "movers_that_did_not_move=none") if x not in landed]
    results.append(("determinism", rc1 == 0 and rc2 == 0 and rc3 == 0 and rc4 == 0 and out1 == out2 and
                    all(same.values()) and not stale and not selfred,
                    "twice_identical=%s matches_committed=%s landed_transcript_stale=%s "
                    "landed_transcript_selfred=%s sha256_16=%s" % (
                        out1 == out2, all(same.values()), stale or "none", selfred or "none", sha(out1))))


def leg_splice(results, top, parent):
    tmp = os.path.join(tempfile.mkdtemp(), "matrix.md")
    io.open(tmp, "w", encoding="utf-8", newline="").write(
        norm(show(top, parent, MATRIX_REL)).replace("\n", "\r\n"))
    rc, out = run(top, sys.executable, os.path.join(top, *REL.split("/"), SPLICE),
                  "--replace", "--write", "--matrix", tmp)
    wrote = norm(io.open(tmp, encoding="utf-8", newline="").read())
    head = norm(show(top, "HEAD", MATRIX_REL))
    # a second replace over the result is a no-op, and the insert mode still refuses a document
    # that already carries the subsection
    rc2, out2 = run(top, sys.executable, os.path.join(top, *REL.split("/"), SPLICE),
                    "--replace", "--write", "--matrix", tmp)
    stable = norm(io.open(tmp, encoding="utf-8", newline="").read()) == wrote
    rc3, out3 = run(top, sys.executable, os.path.join(top, *REL.split("/"), SPLICE), "--check")
    refused = rc3 == 1 and "VERDICT=REFUSED" in norm(out3)
    results.append(("splice", rc == 0 and wrote == head and rc2 == 0 and stable and refused,
                    "exit=%1d idempotent=%s insert_refused=%s identical_to_head=%s out=%s" % (
                        rc, stable, refused, wrote == head,
                        [l for l in norm(out3).split("\n") if "VERDICT" in l][:1])))


def leg_prose(results, top, parent):
    prose = norm(show(top, "HEAD", "%s/section-24-prose.md" % REL))
    # the block is hard-wrapped, so a claim that spans a wrap is present but not contiguous in the file
    flat = re.sub(r"\s+", " ", prose)
    cache = {}
    for ref in (PUB, PARENT, BASE, parent):
        crc, cout = census(top, ref)
        cache[ref] = (crc, norm(cout))
        if crc != 0:
            results.append(("prose", False, "census_exit=%d at %s" % (crc, ref[:9])))
            return
    rc, out = cache[PUB]
    lines = out.split("\n")
    bad = []
    for needle, prefix, ref in CLAIMS:
        if needle not in flat:
            bad.append("absent_from_prose:%s" % needle[:30])
        elif not field(cache[ref][1].split("\n"), prefix):
            bad.append("absent_from_census_at_%s:%s" % (ref[:9], prefix))
    prev_reads = []
    prevmap = {}
    for ref, cit, off in PREV_READINGS:
        prc, pout = run(top, sys.executable,
                        os.path.join(top, *PREV.split("/"), "ledger-witness-reach.py"),
                        "--ref", ref, "--scope", "VERIFIED")
        t = norm(pout)
        got = [next(iter(re.findall(r"(?<![A-Za-z0-9_])commit_citations=(\d+)", t)), "?"),
               next(iter(re.findall(r"commit_citations_not_on_[0-9a-f]+=(\d+)", t)), "?")]
        prev_reads.append((ref[:9], got[0], got[1]))
        # the same "/" form the prev: wants are written in; a separator drift here reads as a moved figure
        prevmap[ref] = "/".join(got)
        if prc != 0 or got != [cit, off]:
            bad.append("carryforward_moved_at_%s:%s_want=%s/%s" % (ref[:9], "/".join(got), cit, off))
    for needle, want, ref in PAIRED:
        if needle not in flat:
            bad.append("absent_from_prose:%s" % needle[:30])
        elif want.startswith("prev:"):
            # a figure that lives in section 2.3's instrument rather than in this unit's census
            if ref not in prevmap:
                bad.append("prev_claim_without_reading_at_%s:%s" % (ref[:9], want[5:]))
            elif prevmap[ref] != want[5:]:
                bad.append("prev_reading_at_%s=%s_want=%s" % (ref[:9], prevmap[ref], want[5:]))
        elif want not in cache[ref][1]:
            bad.append("not_read_at_%s:%s" % (ref[:9], want[:40]))
    for prefix, needle in NUMERIC:
        src = field(lines, prefix)
        m = re.search(r"(?<![A-Za-z0-9_.])" + re.escape(prefix) + r"(\S+)", src)
        val = m.group(1) if m else ""
        if not val or not re.search(r"(?<![0-9A-Za-z])" + re.escape(val) + r"(?![0-9]).{0,80}"
                                    + re.escape(needle), flat, re.DOTALL):
            bad.append("value_not_beside_claim:%s=%s" % (prefix, val))
    # the parent-to-landed pair: exactly two lines move, and by one each
    pl = cache[PARENT][1].split("\n")
    bl = cache[BASE][1].split("\n")
    pair = [(x, y) for x, y in zip(pl, bl) if x != y and not x.startswith("ref=")]
    pair_names = sorted({x.split("=")[0] for x, _ in pair})
    want_pair = ["section_2.1_rows_at_ref", "tokens_outside_the_two_tables"]
    if pair_names != want_pair:
        bad.append("landed_pair_moved_on_%s" % (",".join(pair_names) or "nothing"))
    for x, y in pair:
        mx = re.match(r"^[\w.]+=(\d+)", x)
        my = re.match(r"^[\w.]+=(\d+)", y)
        if not (mx and my) or int(my.group(1)) - int(mx.group(1)) != 1:
            bad.append("landed_pair_not_plus_one:%s->%s" % (x[:34], y[:34]))
    # this round's own swap: nothing but the ref moves between the landing parent and the committed head
    pl2 = cache[parent][1].split("\n")
    rc3, head_out = census(top, "HEAD")
    moved = [(x, y) for x, y in zip(pl2, norm(head_out).split("\n")) if x != y]
    unexpected = [x for x, _ in moved if not x.startswith("ref=")]
    # and what main's own drift did to the published figures between the round-1 squash and this parent
    drift = [(x, y) for x, y in zip(bl, pl2) if x != y and not x.startswith("ref=")]
    results.append(("prose", rc == 0 and not bad and not unexpected,
                    "claims=%d paired=%d unverified=%s ref_invariant=%s carryforward=%s "
                    "landed_pair=%s parent_drift=%d" % (
                        len(CLAIMS), len(PAIRED), bad or "none", not unexpected,
                        " ".join("%s:%s/%s" % r for r in prev_reads),
                        "; ".join("%s:%s->%s" % (x.split("=")[0], x.split("=")[1].split()[0],
                                                 y.split("=")[1].split()[0]) for x, y in pair)
                        or "none", len(drift))))


def leg_scope(results, top, parent):
    args = ("--ref", "HEAD", "--base", parent, "--mode", "replace", "--delta-rows", "0",
            "--delta-outside", "0")
    rc, out = run(top, sys.executable, os.path.join(top, *REL.split("/"), SCOPE), *args)
    rc2, out2 = run(top, sys.executable, os.path.join(top, *REL.split("/"), SCOPE), *args,
                    "--selftest")
    m = re.search(r"planted=(\d+) uncaught=(\d+)", norm(out2))
    ok = (rc == 0 and "SCOPE=GREEN" in norm(out) and rc2 == 0 and m and
          int(m.group(1)) == MUTANTS_PLANTED and m.group(2) == "0")
    results.append(("scope", ok, "scope_exit=%d selftest_exit=%d %s" % (
        rc, rc2, m.group(0) if m else "selftest_line_absent")))


def leg_digest(results, top, parent):
    _, listing = run(top, "git", "diff", "--name-only", "%s..HEAD" % parent)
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
    ap.add_argument("--parent", default="origin/main",
                    help="the commit this round lands on top of; the measured delta base")
    args = ap.parse_args()
    top = repo()
    parent = subprocess.run(["git", "rev-parse", args.parent], capture_output=True,
                            text=True).stdout.strip() or args.parent
    print("ref=%s parent=%s published=%s round1_parent=%s round1_base=%s" % (
        args.ref, parent[:11], PUB, PARENT, BASE))
    want = [x for x in args.legs.split(",") if x] if args.legs else None
    results = []
    legs = [("compile", leg_compile), ("shape", lambda r: leg_shape(r, top, args.ref)),
            ("determinism", lambda r: leg_determinism(r, top)),
            ("splice", lambda r: leg_splice(r, top, parent)),
            ("prose", lambda r: leg_prose(r, top, parent)),
            ("scope", lambda r: leg_scope(r, top, parent)),
            ("digest", lambda r: leg_digest(r, top, parent))]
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
