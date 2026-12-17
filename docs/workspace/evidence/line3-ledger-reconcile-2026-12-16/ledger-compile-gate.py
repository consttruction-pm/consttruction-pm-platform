"""compile() gate for the python instruments committed with the reconcile bundle.

Uses builtin compile(), not ast.parse: a merged tree can parse and still not
compile, and py_compile on Windows reports every file as a failure when the cfile
is os.devnull.
"""
import glob
import io
import sys

files = sorted(glob.glob("docs/workspace/evidence/line3-ledger-reconcile-2026-12-16/*.py"))
scanned = failed = 0
for p in files:
    src = io.open(p, encoding="utf-8").read()
    scanned += 1
    try:
        compile(src, p, "exec")
    except SyntaxError as e:
        failed += 1
        print("COMPILE_FAIL %s: %s" % (p, e))
print("COMPILE_SCANNED=%d COMPILE_FAILED=%d" % (scanned, failed))
try:
    compile("def f(:\n  pass", "planted", "exec")
    blind = True
except SyntaxError:
    blind = False
print("negative_control_planted_syntax_error_detected=%s" % (not blind))
if blind:
    raise SystemExit("ABORT: the gate cannot see a broken file")
print("VERDICT=" + ("GREEN" if failed == 0 and scanned == len(files) else "RED"))
raise SystemExit(0 if failed == 0 else 1)
