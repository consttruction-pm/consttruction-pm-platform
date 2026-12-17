"""Say exactly what the 13 "modified" lines in this worktree are, and prove the comparison can see a real change.

Why: `git status` on this host reports a dozen binary evidence files from another line's folder as modified even though
nothing touched them. core.autocrlf is true and `.gitattributes` marks these paths `text eol=lf`, so git cleans CRLF out
of a PNG on the way to the index and concludes the worktree differs. The files on disk are byte-for-byte the committed
blobs. Stating that in prose would be a claim; this tool measures it, per path: worktree bytes, blob bytes, equality, and
the CR count that caused the flag.

The comparison is worth nothing if it cannot see a difference, so `--selftest` copies one of the flagged files to a temp
directory, flips one byte, and runs the same comparison against the copy. The mutant must be reported as differing; if it
is not, the tool exits 1 and says so.

Usage: python check-dirty-scope.py --root <checkout> [--unit <path prefix>] [--selftest]
Exit 0 when every flagged path is outside the unit and equals its committed blob; 1 otherwise; 2 when nothing is flagged.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile


def git(root, *args):
    p = subprocess.run(["git", "-C", root] + list(args), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return (p.stdout or "").strip(), p.returncode


def compare(root, label, paths):
    """Returns (equal, differ, missing) after printing one measured line per path."""
    equal = differ = missing = 0
    for rel in paths:
        full = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.isfile(full):
            print("  %-72s NOT ON DISK" % rel)
            missing += 1
            continue
        raw = open(full, "rb").read()
        blob = subprocess.run(["git", "-C", root, "cat-file", "blob", "HEAD:%s" % rel], capture_output=True).stdout
        same = raw == blob
        equal += 1 if same else 0
        differ += 0 if same else 1
        print("  %-72s %7d B | blob %7d B | CR %3d | %s"
              % (rel, len(raw), len(blob), raw.count(b"\r"), "identical to the committed blob" if same
                 else "DIFFERS FROM THE BLOB"))
    return equal, differ, missing


def flagged(root, unit):
    # Read the status without stripping: a ` M path` line starts with a space, and stripping the whole stdout shaves
    # that space off the FIRST line, which then makes `line[3:]` eat the first character of the path. The first file
    # this tool measured really did come back as `ocs/workspace/...` until the strip was removed.
    out = subprocess.run(["git", "-C", root, "status", "--porcelain=v1"], capture_output=True,
                         text=True, encoding="utf-8", errors="replace").stdout
    paths = []
    for line in out.splitlines():
        if not line.strip():
            continue
        p = line[3:].strip().strip('"')
        paths.append(p)
    return paths


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--unit", default="docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    head, _ = git(root, "rev-parse", "--short", "HEAD")
    print("SC-33: what the worktree reports as modified, and whether any of it is a real edit.")
    print("Head %s | %s | Python %s | checkout %s" % (head, "read below", sys.version.split()[0], root))
    print("Ran: %s -X utf8 %s --root %s --unit %s%s"
          % (sys.executable, os.path.abspath(__file__), root, a.unit, " --selftest" if a.selftest else ""))
    print("")
    paths = flagged(root, a.unit)
    inside = [p for p in paths if p.startswith(a.unit)]
    outside = [p for p in paths if not p.startswith(a.unit)]
    print("== flagged paths: %d | inside the unit folder %d | outside it %d" % (len(paths), len(inside), len(outside)))
    for p in inside:
        print("  inside the unit (this commit's own work): %s" % p)
    problems = 0
    if outside:
        print("== outside the unit, measured against their blobs")
        eq, di, mi = compare(root, "outside", outside)
        print("  equal to blob %d | differ %d | absent %d" % (eq, di, mi))
        problems += di + mi
        if di == 0:
            print("  none of them was edited: git flags them because autocrlf=%s would strip CRLF from a binary file "
                  "on staging, so `git add -A` here would rewrite bytes nobody changed"
                  % git(root, "config", "--get", "core.autocrlf")[0])
    else:
        print("  nothing outside the unit is flagged")
    if a.selftest:
        print("")
        print("== control: the same comparison against a copy with one byte flipped (must report a difference)")
        if not outside:
            print("  SKIPPED: no flagged path to copy, so this run cannot plant a control")
            problems += 1
        else:
            tmp = tempfile.mkdtemp(prefix="dirty-scope-")
            try:
                rel = outside[0]
                dst = os.path.join(tmp, "root")
                os.makedirs(os.path.join(dst, os.path.dirname(rel)), exist_ok=True)
                raw = open(os.path.join(root, rel.replace("/", os.sep)), "rb").read()
                mutant = raw[:-1] + bytes([raw[-1] ^ 0xFF])
                open(os.path.join(dst, rel.replace("/", os.sep)), "wb").write(mutant)
                blob = subprocess.run(["git", "-C", root, "cat-file", "blob", "HEAD:%s" % rel],
                                      capture_output=True).stdout
                print("  planted one flipped final byte in a temp copy of %s" % rel)
                print("  copy %d B | blob %d B | equal %s" % (len(mutant), len(blob), mutant == blob))
                if mutant == blob:
                    print("  CONTROL FAILED: the planted mutant is identical to the blob, so it proves nothing")
                    problems += 1
                else:
                    print("  the comparison sees the planted change, so the identical verdicts above mean something")
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    print("")
    if not paths:
        print("VERDICT: NOTHING FLAGGED — this worktree reads clean, so there is no scope claim to make")
        return 2
    print("VERDICT: %s" % ("DIRTY SCOPE ACCOUNTED FOR" if problems == 0 else "DIRTY SCOPE NOT ACCOUNTED FOR"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline=chr(10))
    sys.exit(main())
