"""SC-30 — negative control for `tests/test_help_quote_pairing.py`.

A pinned test that cannot fail is decoration. This pass writes temporary copies of the pinned test file, each with one
deliberate corruption, and reports whether the assertion meant to catch it actually goes red:

* a reworded quotation (one word of a Help sentence changed) must fail the sentence-prints test;
* a raised green count for one pinned cite range must fail the verdict-table test;
* a page moved outside its cited range must fail the sentence-prints test.

The copies live under `tests/` only for the duration of each run (their basenames stay outside the citation checker's
scope filter, so they cannot change the census) and are deleted afterwards.

Usage: py -3 sc30-negative-control.py <worktree-root>
"""
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
SRC = os.path.join(ROOT, "tests", "test_help_quote_pairing.py")
text = open(SRC, encoding="utf-8", newline="").read()

QUOTED = "Use the Preview Changes to Project dialog box to choose which changes made to a reflection should be merged into the source project."
REWORDED = QUOTED.replace("which changes made to a reflection", "which edits made to a reflection")
PAIR_LINE = '("apps/web/e2e/projects-scenario-e2e.mjs", 24, 24, 1, 0, 0, 1),'
PAIR_HIJACK = '("apps/web/e2e/projects-scenario-e2e.mjs", 24, 24, 1, 0, 0, 7),'
SENT_PREFIX = '("apps/web/e2e/projects-scenario-e2e.mjs", 22, 22, \'By'
SENT_HIJACK = '("apps/web/e2e/projects-scenario-e2e.mjs", 31, 31, \'By'

CASES = [
    ("reworded-quotation", "test_quotations_are_printed_on_the_page_they_are_cited_as",
     lambda t: (t.replace(QUOTED, REWORDED, 1), QUOTED in t)),
    ("inflated-green-count", "test_repaired_ranges_keep_their_verdicts",
     lambda t: (t.replace(PAIR_LINE, PAIR_HIJACK, 1), PAIR_LINE in t)),
    ("page-outside-range", "test_quotations_are_printed_on_the_page_they_are_cited_as",
     lambda t: (t.replace(SENT_PREFIX, SENT_HIJACK, 1), SENT_PREFIX in t)),
]

results = []
for name, target, mutate in CASES:
    mutated, applied = mutate(text)
    assert applied, "corruption %s found no anchor" % name
    assert mutated != text, "corruption %s changed nothing" % name
    dst = os.path.join(ROOT, "tests", "test_sc30_probe_%s.py" % name.replace("-", "_"))
    open(dst, "wb").write(mutated.encode("utf-8"))
    env = dict(os.environ, PYTHONPATH=os.path.join(ROOT, "src"))
    r = subprocess.run([sys.executable, "-m", "pytest", os.path.join("tests", os.path.basename(dst)),
                        "-q", "-k", target], cwd=ROOT, env=env, capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    failed = r.returncode != 0 and "1 failed" in out
    passed = "1 passed" in out
    results.append((name, r.returncode, failed, passed))
    print("%-22s rc=%d  target failed: %s  target passed: %s" % (name, r.returncode, failed, passed))
    if not failed:
        print(out[-1500:])
    os.remove(dst)
    print("  probe copy removed:", not os.path.exists(dst))

bad = [n for n, _rc, f, _p in results if not f]
print("NEGATIVE CONTROL:", "OK — every corruption was caught" if not bad else "FAILED %s" % bad)
sys.exit(1 if bad else 0)
