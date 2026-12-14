#!/usr/bin/env python3
"""SC-26: compile() every Python file the merge moved, and prove the sweep is not vacuous.

A merge that touches a hundred files cannot be cleared by a test suite alone: `ast.parse` accepts a call with a
duplicate keyword argument, and only `compile()` rejects it. So this script walks exactly the paths the merge
brought in, plus the unit's own scripts, and compiles each one in memory. `py_compile` is not used because
pointing it at `os.devnull` raises FileExistsError on Windows.

The control is part of the result line: a sweep that reports "0 failures" would also report "0 failures" if it
never read a file, so the script compiles two sources it knows the answer to first — a valid snippet that must
pass and a duplicate-kwarg call that must fail — and refuses to report success unless both come out right.

Usage: py -3 compile-sweep.py <root>      (file list from `git diff --name-only HEAD^1..HEAD^2`)
"""
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))

GOOD = "def f(a, b):\n    return a + b\n"
BAD = "f(1, a=2, a=3)\n"          # ast.parse accepts this, compile() must not


def check(src, path):
    try:
        compile(src, path, "exec")
        return None
    except Exception as exc:                        # noqa: BLE001 - the point is to name the failure
        return "%s: %s" % (type(exc).__name__, str(exc)[:160])


g, b = check(GOOD, "<control-good>"), check(BAD, "<control-bad>")
print("controls | valid source passes: %s | duplicate-kwarg call rejected: %s (%s)"
      % (g is None, b is not None, (b or "").split(":")[0]))
if g is not None or b is None:
    print("CONTROL FAILED - the sweep cannot see the defect it exists to catch")
    sys.exit(1)

paths = subprocess.run(["git", "-C", ROOT, "diff", "--name-only", "HEAD^1..HEAD^2", "--", "*.py"],
                       capture_output=True, text=True).stdout.split()
mine = subprocess.run(["git", "-C", ROOT, "diff", "--name-only", "HEAD^1^..HEAD^1", "--", "*.py"],
                      capture_output=True, text=True).stdout.split()
seen, bad, read = set(), [], 0
for rel in paths + mine:
    if rel in seen:
        continue
    seen.add(rel)
    full = os.path.join(ROOT, rel.replace("/", os.sep))
    if not os.path.isfile(full):
        print("  absent (deleted by the merge): %s" % rel)
        continue
    try:
        src = open(full, encoding="utf-8").read()
    except UnicodeDecodeError:
        src = open(full, encoding="utf-8", errors="replace").read()
    read += 1
    err = check(src, full)
    if err:
        bad.append(rel)
        print("  FAIL %s | %s" % (rel, err))
print("merge-side python files %d | unit-side %d | compiled %d | failures %d"
      % (len(paths), len(mine), read, len(bad)))
sys.exit(1 if bad else 0)
