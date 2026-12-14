"""Witness for one sentence in the SC-22 entry: widening the `ANCHOR` keyword moves exactly one row under v3.

That claim compares two checkers, so it is measured by running both over the same tree rather than by reading the
diff of their source. The earlier checker is taken from git — the blob committed at `082069f41`, the first SC-22
commit — so this file needs nothing but the checkout it is stored in. The assertion is exact: if the tree moves and
a second row changes verdict, this gate goes red instead of quietly disagreeing with the log.

Run:  py -3 check-anchor-widening.py > check-anchor-widening.out
"""
import importlib.util
import os
import subprocess
import sys
import tempfile

# Redirected stdout on Windows is the console codepage with CRLF translation; the committed artifact is UTF-8/LF.
sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
REL = "docs/workspace/evidence/sc22-citation-pairing-2026-12-13/enumerate-cites3.py"
BEFORE = "082069f41"
CORPUS = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
# The row the entry says is the only one the widening moves, and the verdicts on each side of it.
EXPECTED = ("docs/audit/fix-log-scenario.md", 451, 25, "NOT-IN-CORPUS", "ANCHOR-AGREE")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    argv = sys.argv
    sys.argv = [path]
    spec.loader.exec_module(mod)
    sys.argv = argv
    return mod


def keyed(rows):
    """Row identity, in order of appearance: a page can be cited twice on one line."""
    seen, out = {}, {}
    for r in rows:
        k = (r["rel"], r["line"], r["cited"], r["cited_to"])
        seen[k] = seen.get(k, 0) + 1
        out[k + (seen[k],)] = r
    return out


tmp = tempfile.mkdtemp(prefix="sc22-previous-checker-")
old_path = os.path.join(tmp, "enumerate-cites3-before.py")
with open(old_path, "wb") as fh:
    fh.write(subprocess.check_output(["git", "-C", ROOT, "show", "%s:%s" % (BEFORE, REL)]))

before = load(old_path, "checker_before")
after = load(os.path.join(HERE, "enumerate-cites3.py"), "checker_after")
before_rows = keyed(before.scan(before.Corpus(CORPUS), ROOT, "v3")[1])
after_rows = keyed(after.scan(after.Corpus(CORPUS), ROOT, "v3")[1])

print("previous checker %s | working checker %s | same tree, same corpus" % (BEFORE, "working copy"))
print("rows under the previous checker %d | rows under this checker %d" % (len(before_rows), len(after_rows)))
moved = []
for k in sorted(set(before_rows) | set(after_rows)):
    kb = (before_rows.get(k) or {}).get("kind")
    ka = (after_rows.get(k) or {}).get("kind")
    if kb != ka:
        moved.append((k, kb, ka))
        print("  %-16s -> %-16s %s:%d cites p.%s%s | evidence under this checker %r"
              % (kb, ka, k[0], k[1], k[2], ("-" + str(k[3])) if k[3] != k[2] else "",
                 (after_rows.get(k) or {}).get("phrase")))
print("rows that move under v3 between the two checkers: %d" % len(moved))

got = (moved[0][0][0], moved[0][0][1], moved[0][0][2], moved[0][1], moved[0][2]) if len(moved) == 1 else None
if got != EXPECTED:
    print("FAIL expected exactly %r, got %d moving rows" % (EXPECTED, len(moved)))
    raise SystemExit(1)
print("OK the widening moves exactly the one row the SC-22 entry claims, and no other")
