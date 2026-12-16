"""SC-30 — how much of this unit's repair depends on the typographic marks?

The fix-log says the first pass used straight quotes and the census hid real sheet text. That mechanism is pinned as a
pure-function control in `tests/test_help_quote_pairing.py`, and this pass measures it on the *tree*: every curly
quotation mark in the thirteen files this unit quoted is flipped to a straight `"`, the committed checker is re-run, and
the verdicts are compared with the pinned table. The files are restored afterwards from HEAD, so the worktree ends
exactly where it started.

Usage: py -3 sc30-straight-replay.py <worktree-root>
"""
import collections
import importlib.util
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
FILES = [
    "src/construction_pm/http/scenario_routes.py", "src/construction_pm/scenario_merge.py",
    "src/construction_pm/scenario_diff.py", "apps/web/src/scenario-api.ts", "apps/web/src/scenario-merge-dialog.ts",
    "apps/web/src/scenario-api.test.ts", "apps/web/src/scenario-difference-report.test.ts",
    "apps/web/e2e/projects-scenario-e2e.mjs", "apps/web/e2e/projects-scenario-menu-state-e2e.mjs",
    "tests/test_scenario_merge.py", "tests/test_scenario_diff.py", "tests/test_scenario_http_routes.py",
    "tests/test_scenario_service.py"]
missing = [f for f in FILES if not os.path.exists(os.path.join(ROOT, f))]
assert not missing, "the unit's files are not in this tree: %s" % missing

spec = importlib.util.spec_from_file_location(
    "cks30r", os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py"))
ck = importlib.util.module_from_spec(spec)
sys.modules["cks30r"] = ck
spec.loader.exec_module(ck)
corpus = ck.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))


def census(tag):
    files, rows, skipped = ck.scan(corpus, ROOT, "v3")
    c = collections.Counter(r["kind"] for r in rows)
    blind = {k: v for k, v in c.items() if k in ("NO-QUOTE", "NOT-IN-CORPUS")}
    print("%-9s rows %d files %d %s | blind %d" % (tag, len(rows), len(files), dict(c), sum(blind.values())))
    return {(r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"])): r["kind"] for r in rows}, c


def flip(to_straight):
    n = 0
    for rel in FILES:
        path = os.path.join(ROOT, rel)
        text = ck.read_text(path)
        if to_straight:
            new = text.replace("“", '"').replace("”", '"')
        else:
            new = None
        if new is not None and new != text:
            open(path, "wb").write(new.replace("\r\n", "\n").encode("utf-8"))
            n += sum(text.count(m) for m in "“”")
    print("marks flipped:", n, "| files rewritten:", len(FILES))


baseline_rows, baseline_counts = census("curly")
flip(True)
straight_rows, straight_counts = census("straight")
subprocess.run(["git", "-C", ROOT, "checkout", "--", "."], check=True)
back_rows, back_counts = census("restored")

GREEN = ("AGREE", "ANCHOR-AGREE")
lost = [k for k in straight_rows if straight_rows[k] not in GREEN and baseline_rows.get(k) in GREEN]
gained = [k for k in straight_rows if straight_rows[k] in GREEN and baseline_rows.get(k) not in GREEN]
print("ranges that lose their green row when the marks go straight: %d" % len(lost))
for k in sorted(lost)[:12]:
    print("   ", k[0], "p.%s-%s" % (k[1], k[2]), baseline_rows[k], "->", straight_rows[k])
if gained:
    print("ranges that gain green (unexpected):", gained[:5])
print("restored tree matches the pinned census:", back_rows == baseline_rows, back_counts == baseline_counts)
