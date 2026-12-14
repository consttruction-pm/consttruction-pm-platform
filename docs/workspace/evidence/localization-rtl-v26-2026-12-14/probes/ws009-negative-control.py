# -*- coding: utf-8 -*-
"""WS-009 negative control for the new CSS pin test.

A test that passes can be vacuous. Each mutation breaks exactly one property the test claims to
guard, the run must turn red on the named assertion, and the byte-restore must return the original
md5. If any mutation still reads green, the pin test proves nothing and must be rewritten.
"""
import hashlib, io, subprocess, sys

REPO = r"C:/Users/SAAM FF/Documents/GitHub/cubi-util002c"
CSS = REPO + "/apps/web/styles.css"
NODE = r"C:/Program Files/nodejs/node.exe"
TEST = "src/workspace-presentation-css.test.ts"

MUTATIONS = [
    ("column widths no longer sum to 100", 'td:nth-child(1) { width: 42%; }', 'td:nth-child(1) { width: 40%; }'),
    ("a physical edge appears in the scoped block",
     '.cp-desktop-dialog[data-desktop-dialog="shortcuts"] .cp-shortcut-actions { white-space: normal; }',
     '.cp-desktop-dialog[data-desktop-dialog="shortcuts"] .cp-shortcut-actions { white-space: normal; padding-left: 6px; }'),
    ("the fixed layout rule is gone",
     '.cp-desktop-dialog[data-desktop-dialog="shortcuts"] table { table-layout: fixed; }',
     '.cp-desktop-dialog[data-desktop-dialog="other"] table { table-layout: fixed; }'),
]

original = io.open(CSS, "rb").read()
base_md5 = hashlib.md5(original).hexdigest()
public_md5 = hashlib.md5(io.open(REPO + "/apps/web/public/styles.css", "rb").read()).hexdigest()
print("before: styles.css %s public/styles.css %s equal=%s" % (base_md5[:12], public_md5[:12], base_md5 == public_md5))
assert base_md5 == public_md5, "the two copies already differ, nothing is proven"

def run_test():
    p = subprocess.run([NODE, "node_modules/tsx/dist/cli.mjs", "--test", TEST],
                       cwd=REPO + "/apps/web", capture_output=True)
    out = p.stdout.decode("utf-8", "replace") + p.stderr.decode("utf-8", "replace")
    fails = [l.strip() for l in out.splitlines() if l.startswith("✖") or "AssertionError" in l]
    return p.returncode, fails[:4]

results = []
try:
    for name, old, new in MUTATIONS:
        hit = original.decode("utf-8").count(old)
        if hit != 1:
            raise SystemExit("mutation anchor %r occurs %d times - control aborted, nothing written" % (old[:40], hit))
        mutated = original.decode("utf-8").replace(old, new, 1).encode("utf-8")
        io.open(CSS, "wb").write(mutated)
        rc, fails = run_test()
        results.append((name, rc, fails))
        print("MUTANT %-46s rc=%d %s" % (name, rc, "RED (test caught it)" if rc != 0 else "GREEN (VACUOUS!)"))
        for f in fails:
            print("      ", f[:160])
finally:
    io.open(CSS, "wb").write(original)

after = hashlib.md5(io.open(CSS, "rb").read()).hexdigest()
print("restore: styles.css %s == original %s" % (after[:12], base_md5[:12]))
assert after == base_md5, "RESTORE FAILED - the stylesheet is not the patched bytes"
green = [r for r in results if r[1] == 0]
print("controls: %d/%d mutants turned the test red" % (len(results) - len(green), len(results)))
sys.exit(1 if green else 0)
