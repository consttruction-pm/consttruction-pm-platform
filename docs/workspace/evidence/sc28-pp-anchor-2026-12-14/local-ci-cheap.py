"""SC-28 local CI legs that cost no RAM window.

Comment-only edits still have to compile, still have to import, and the two test files whose banners and docstrings
were re-anchored still have to pass — an anchor that breaks an f-string or a decorator is a real defect that a
"it's only a comment" claim would hide. `compile()` is used rather than `ast.parse` because the merged-tree lesson on
this lane is that ast accepts constructs the compiler rejects. Node gets a parse check on the .mjs and the corpus
page dump is re-read to prove the committed artifacts are not empty placeholders.

Usage: py -3 local-ci-cheap.py <worktree> <out.txt> [base-ref]

The unit's file set comes from `git diff --name-only <base-ref>`, and after this unit is committed that ref has to be
the pristine base rather than HEAD: with HEAD as the basis the diff is empty, the three code files drop out of the
compile gate, the .mjs leaves the node check, and the two pytest legs disappear while the script still prints PASS.
That is the silent-failure mode this script had once; the ref argument is what keeps the recorded legs honest.
"""
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

WT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
REF = sys.argv[3] if len(sys.argv) > 3 else "HEAD"
o = []
w = o.append
fails = 0

touched = subprocess.run(["git", "-C", WT, "diff", "--name-only", REF], capture_output=True, text=True).stdout.split()
ev = os.path.join("docs", "workspace", "evidence", "sc28-pp-anchor-2026-12-14")
ev_py = sorted(os.path.join(ev, f) for f in os.listdir(os.path.join(WT, ev)) if f.endswith(".py"))
# the evidence scripts are inside the unit's diff once the base ref is the pristine tree, so they are swept by the
# ev_py walk alone — listing them twice would make the compile gate look like it had more inputs than it has
py_files = [f for f in touched if f.endswith(".py") and not f.replace("/", os.sep).startswith(ev + os.sep)]

w("compile gate — every Python file this unit touches or adds (diff basis: %s)" % REF)
for rel in py_files + ev_py:
    src = open(os.path.join(WT, rel.replace("/", os.sep)), encoding="utf-8").read()
    try:
        compile(src, rel, "exec")
        w("  %-72s compiles" % rel)
    except SyntaxError as e:
        fails += 1
        w("  %-72s SyntaxError line %s: %s" % (rel, e.lineno, e.msg))

mjs = [f for f in touched if f.endswith(".mjs")]
w("")
w("node parse check")
for rel in mjs:
    p = subprocess.run(["node", "--check", os.path.join(WT, rel.replace("/", os.sep))], capture_output=True, text=True)
    w("  %-72s rc=%d %s" % (rel, p.returncode, p.stderr.strip()[:90]))
    fails += 1 if p.returncode else 0

w("")
w("pytest legs on the two touched Python test files (PYTHONPATH pinned to this checkout's src)")
env = dict(os.environ, PYTHONPATH=os.path.join(WT, "src"), PYTHONDONTWRITEBYTECODE="1")
for rel in [f for f in py_files if f.startswith("tests" + os.sep) or f.startswith("tests/")]:
    p = subprocess.run([sys.executable, "-m", "pytest", rel, "-q", "-p", "no:cacheprovider", "--no-header"],
                       cwd=WT, env=env, capture_output=True, text=True, timeout=1800)
    tail = [l for l in p.stdout.strip().splitlines() if l.strip()][-1:] or ["(no output)"]
    ok = p.returncode == 0
    w("  %-72s rc=%d | %s" % (rel, p.returncode, tail[0][:110]))
    if not ok:
        fails += 1
        w("      %s" % p.stdout[-400:].replace("\n", " | "))
    for m in re.findall(r"^\s*(FAILED|ERROR)\s.*$", p.stdout, re.M)[:6]:
        w("      %s" % m.strip()[:160])

w("")
w("committed artifacts are real: sizes and the verdict lines they carry")
for f in sorted(os.listdir(os.path.join(WT, ev))):
    path = os.path.join(WT, ev, f)
    txt = open(path, encoding="utf-8", errors="replace").read()
    v = re.findall(r"VERDICT \w+|rows only the widened rule reaches: \d+|selection identical: \w+", txt)
    w("  %-34s %6d B %s" % (f, len(txt.encode("utf-8")), "; ".join(dict.fromkeys(v)) if v else ""))
    if len(txt) < 8:
        fails += 1

w("")
w("failures: %d" % fails)
w("VERDICT %s" % ("PASS" if fails == 0 else "FAIL"))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
sys.exit(0 if fails == 0 else 1)
