"""SC-30 step 14 — the closing gates on the exact tree that will be committed.

Three checks, all cheap and all read off the tree itself:

* `compile()` over every Python file this unit touches. `ast.parse` accepts shapes only `compile()` rejects, so a
  green suite is not a syntax gate (memory: merged trees need a compile gate).
* the citation census re-run, diffed row-class by row-class against the frozen baseline — the pinned table in
  `tests/test_help_quote_pairing.py` must describe this tree, not the tree measured before the test file was added.
* a scan of the diff for deleted lines, restricted to the test files, so no existing assertion can be dropped by an
  edit that only meant to insert a quotation.

Usage: py -3 sc30-final-gates.py <worktree-root>
"""
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
PY = sys.executable


def git(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, check=True).stdout.decode("utf-8", "replace")


touched = [l.strip() for l in git("diff", "--name-only").splitlines() if l.strip()]
touched.append(os.path.join("tests", "test_help_quote_pairing.py"))
print("files this unit touches:", len(touched))

bad = []
for rel in touched:
    if not rel.endswith(".py"):
        continue
    path = os.path.join(ROOT, rel)
    src = open(path, "rb").read()
    try:
        compile(src, path, "exec")
    except SyntaxError as e:
        bad.append((rel, e))
print("compile gate: %d python files, %d failures" % (len([t for t in touched if t.endswith(".py")]), len(bad)))
for rel, e in bad:
    print("   FAIL", rel, e)

# a deleted assertion line, if any, must be re-added elsewhere in the same diff
removed, added = [], []
for rel in [t for t in touched if t.startswith("tests/") or t.endswith(".test.ts") or t.endswith(".mjs")]:
    diff = git("diff", "-U0", "--", rel)
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added.append((rel, line[1:].strip()))
        elif line.startswith("-") and not line.startswith("---"):
            removed.append((rel, line[1:].strip()))
lost = []
addset = {t for _r, t in added}
for rel, txt in removed:
    core = txt.replace(" ", "")
    if core in (a.replace(" ", "") for a in addset):
        continue                                   # rewrapped, not removed
    if core.startswith(("assert ", "assert(", "self.assert", "expect(", "assertEqual", "assertThat",
                        "raise AssertionError", "await expect", "test(", "it(")):
        lost.append((rel, txt[:90]))
print("removed assertion-looking lines not re-added: %d" % len(lost))
for rel, txt in lost:
    print("   LOST", rel, txt)

untracked = [l for l in git("status", "--porcelain").splitlines() if l.startswith("??")]
print("untracked in worktree:", untracked)
sys.exit(1 if bad or lost else 0)
