"""Gate for the evidence-bundle traceability unit (line 3, 2026-12-16).

Runs every control this unit claims, in one transcript, and returns non-zero unless all of them
hold. Nothing here edits the matrix: the splice is a separate tool, and this gate reads the result.

  1. compile sweep over the bundle's own instruments (builtin compile, not py_compile, which
     reports every file as a failure on Windows),
  2. the matrix shape verifier from the reconcile bundle, which must stay GREEN at 104 rows,
  3. this unit's additive-only scope control, including its five planted mutations,
  4. the reconcile bundle's own scope control, which is expected to report CHECK against a later
     PR; the run is captured and the drift is explained in ledger-scope-drift.txt,
  5. the before/after census pair that makes the self-counting disclosure checkable,
  6. the determinism control: re-emit the appendix against origin/main, compare byte for byte, then
     plant a one-byte mutation and prove the comparator is not blind,
  7. glyph hygiene over the files this unit authors, separating hand-written prose from generated
     transcripts that quote repository text,
  8. ownership: every changed path must be the matrix or this bundle.

  py -3 ledger-map-gate.py
"""
import hashlib
import io
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, *[os.pardir] * 4))
NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
MATRIX = os.path.join(ROOT, NAME)
REL = "docs/workspace/evidence/line3-evidence-bundle-map-2026-12-16"
SHAPE = os.path.join(ROOT, "docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/ledger-verify-matrix.py")
OLD_SCOPE = os.path.join(ROOT, "docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/ledger-matrix-scope.py")
AUTHORED = ("ledger-bundle-map.py", "ledger-appendix-splice.py", "ledger-map-scope.py",
            "ledger-map-gate.py", "bundle-appendix.md", "history-row.md", "ledger-scope-drift.txt",
            "ledger-bundle-map-audit.md")
PROSE = ("bundle-appendix.md", "history-row.md", "ledger-scope-drift.txt",
         "ledger-bundle-map-audit.md")
SCRIPT = re.compile(u"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\u3000-\u303f\u4e00-\u9fff\ufffb-\uffff]")
INDIC = re.compile(u"[\u0660-\u0669\u06f0-\u06f9]")
BACKSLASH_U = re.compile(chr(92) + chr(92) + "u[0-9a-fA-F]{4}")


class Tee:
    def __init__(self, fh, stream):
        self.fh, self.stream = fh, stream

    def write(self, s):
        self.fh.write(s)
        self.stream.write(s)

    def flush(self):
        self.fh.flush()
        self.stream.flush()


def run(args, cwd=ROOT):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.returncode, ((r.stdout or "") + (r.stderr or ""))


def paths(args, cwd=ROOT):
    """Line-per-path from a git command's stdout only, with the trailing newline removed."""
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return [l.strip() for l in (r.stdout or "").splitlines() if l.strip()]


def needle(out, want):
    for l in out.splitlines():
        if want in l:
            return l.strip()
    return "(missing: %s)" % want


def main():
    fh = io.open(os.path.join(HERE, "ledger-map-gate.txt"), "w", encoding="utf-8", newline="\n")
    sys.stdout = Tee(fh, sys.__stdout__)
    ok = True
    py = sys.executable

    print("gate head=%s" % run(["git", "rev-parse", "--short", "HEAD"])[1])
    print("origin_main=%s" % run(["git", "rev-parse", "--short", "origin/main"])[1])

    print("\n[1] compile sweep over this bundle")
    scanned = failed = 0
    for f in sorted(os.listdir(HERE)):
        if not f.endswith(".py"):
            continue
        scanned += 1
        src = io.open(os.path.join(HERE, f), encoding="utf-8").read()
        try:
            compile(src, f, "exec")
        except SyntaxError as e:
            failed += 1
            print("  COMPILE_FAIL %s: %s" % (f, e))
    print("COMPILE_SCANNED=%d COMPILE_FAILED=%d" % (scanned, failed))
    ok &= failed == 0

    print("\n[2] matrix shape verifier (from the reconcile bundle)")
    rc, out = run([py, SHAPE, MATRIX])
    for want in ("main_rows=", "history_rows=", "histogram=", "TOTALS", "VERDICT="):
        print("  " + needle(out, want))
    print("  shape_exit=%d" % rc)
    ok &= rc == 0 and "VERDICT=GREEN" in out

    print("\n[3] additive-only scope control for this unit")
    rc, out3 = run([py, os.path.join(HERE, "ledger-map-scope.py"),
                    os.path.join(HERE, "ledger-map-scope.txt")])
    out = out3
    for want in ("requirement_rows=", "history_rows base=", "appendix_data_rows=", "insertion_runs=",
                 "deleted_or_replace_regions=", "git_numstat=", "negative_controls_caught=",
                 "matrix_untouched_by_controls=", "arabic_or_cjk_lines base=", "VERDICT="):
        print("  " + needle(out, want))
    print("  map_scope_exit=%d" % rc)
    ok &= rc == 0 and "VERDICT=GREEN" in out and "negative_controls_caught=5 of 5" in out

    print("\n[4] the reconcile bundle's scope control, expected CHECK and explained")
    rc, out = run([py, OLD_SCOPE])
    io.open(os.path.join(HERE, "ledger-reconcile-scope-rerun.txt"), "w",
            encoding="utf-8", newline="\n").write(out)
    for want in ("main_rows base=", "main_rows_touched=", "history_new_rows=", "history_tail=",
                 "history_content_preserved=", "outside_tables_identical=", "VERDICT="):
        print("  " + needle(out, want))
    drift = "VERDICT=CHECK" in out and "main_rows_touched=0" in out
    print("  drift_as_documented=%s (exit is %d even at CHECK; the verdict string is the signal)"
          % (drift, rc))
    ok &= drift

    print("\n[5] before/after census pair")
    rc_a, out_a = run([py, os.path.join(HERE, "ledger-bundle-map.py"),
                       os.path.join(HERE, "ledger-bundle-map-main.txt"), "--ref", "origin/main"])
    rc_b, out_b = run([py, os.path.join(HERE, "ledger-bundle-map.py"),
                       os.path.join(HERE, "ledger-bundle-map-worktree.txt")])
    print("  at origin/main:  " + needle(out_a, "named="))
    print("  in worktree:     " + needle(out_b, "named="))
    print("  owner split at origin/main: " + needle(out_a, "absent_by_owner="))
    print("  exits=%d/%d" % (rc_a, rc_b))
    pair = "absent=29" in out_a and "absent=0" in out_b and "VERDICT=MEASURED" in out_a + out_b
    print("  self_counting_pair_holds=%s" % pair)
    ok &= pair and rc_a == 0 and rc_b == 0

    print("\n[6] determinism control on the emitted table")
    tmp = os.path.join(HERE, "bundle-appendix.reemit.md")
    run([py, os.path.join(HERE, "ledger-bundle-map.py"),
         os.path.join(HERE, "ledger-bundle-map-reemit-control.txt"),
         "--ref", "origin/main", "--emit", tmp])
    a = io.open(os.path.join(HERE, "bundle-appendix.md"), "rb").read()
    b = io.open(tmp, "rb").read()
    same = a == b
    plant = b[:20] + b"x" + b[21:]
    os.remove(tmp)
    print("  reemit_matches_committed=%s bytes=%d" % (same, len(b)))
    print("  planted_mutation_detected=%s (the comparator is not blind)" % (a != plant))
    ok &= same and a != plant

    print("\n[7] glyph hygiene")
    for f in AUTHORED:
        t = io.open(os.path.join(HERE, f), encoding="utf-8").read()
        hits = len(SCRIPT.findall(t)) + len(INDIC.findall(t))
        esc = len(BACKSLASH_U.findall(t)) if f in PROSE else 0
        print("  %-28s script_or_indic_codepoints=%d literal_backslash_u_in_prose=%d" % (f, hits, esc))
        ok &= hits == 0 and esc == 0
    gen = [f for f in sorted(os.listdir(HERE))
           if f.endswith(".txt") and f not in ("ledger-scope-drift.txt",)]
    for f in gen:
        t = io.open(os.path.join(HERE, f), encoding="utf-8").read()
        n = len(SCRIPT.findall(t)) + len(INDIC.findall(t))
        if n:
            print("  %-28s quoted_script_codepoints=%d (transcript reproducing repository text)" % (f, n))
    line = needle(out3, "arabic_or_cjk_lines")
    print("  scope control: %s" % line)
    ok &= "newly_added=0" in line

    print("\n[8] ownership of the touched paths")
    mb = paths(["git", "merge-base", "origin/main", "HEAD"])[0]
    print("  merge_base=%s (main moved since this branch was cut, so the ownership census runs from "
          "the merge-base; origin/main's newer commits are not this branch's edits)" % mb[:9])
    committed = paths(["git", "diff", "--name-only", mb, "HEAD", "--"])
    dirty = paths(["git", "diff", "--name-only", "HEAD", "--"])
    untracked = paths(["git", "ls-files", "--others", "--exclude-standard", "--", REL])
    changed = committed + [d for d in dirty if d not in committed]
    print("  committed_by_this_branch=%d dirty_now=%d" % (len(committed), len(dirty)))
    allowed = (NAME, REL)
    stray = [p for p in changed + untracked if not any(p.startswith(a) for a in allowed)]
    print("  changed_total=%d untracked_in_bundle=%d" % (len(changed), len(untracked)))
    for p in committed:
        print("    M %s" % p)
    print("  outside_line3_ownership=%s" % (stray or "none"))
    ok &= not stray

    print("\n[9] digests of the gated content (so a later reader can prove the commit is what was run)")
    print("  matrix sha256=%s" % hashlib.sha256(io.open(MATRIX, "rb").read()).hexdigest()[:16])
    for f in sorted(os.listdir(HERE)):
        p2 = os.path.join(HERE, f)
        if not os.path.isfile(p2) or f == "ledger-map-gate.txt":
            continue
        print("  %-34s %s" % (f, hashlib.sha256(io.open(p2, "rb").read()).hexdigest()[:16]))

    print("\nfiles in bundle=%d" % len(os.listdir(HERE)))
    print("VERDICT=" + ("GREEN" if ok else "RED"))
    fh.flush()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
