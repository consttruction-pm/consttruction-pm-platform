"""Run the branch's own census instrument over two commits, and print the delta with both shas named.

Why this exists: the fix-log draft quotes a census (rows / blind / ANCHOR-AGREE) measured at an earlier head, and the
CI repair changes one row's kind — a `NOT-IN-CORPUS` becomes an `ANCHOR-AGREE`. Saying so in prose is worth nothing
unless both sides are read in one run with the same checker, so this tool exports each ref's scanned subtrees plus the
corpus into a temp tree, calls the committed `census-on.py` on each, and prints what moved and what did not. It also
prints the row total: if rows changed when only a kind was expected to change, the repair reached further than claimed.

Usage: python census-two-trees.py --root <checkout> --before <sha> --after <sha>
"""
import argparse
import datetime
import os
import re
import shutil
import subprocess
import sys
import tempfile

PATHS = ["src/construction_pm", "tests", "apps/web/src", "apps/web/e2e", "docs/audit",
         "docs/reference/help/engineering-v26/pages.txt"]
CENSUS = os.path.join("docs", "workspace", "evidence", "sc33-merge-warning-surface-2026-12-16", "scripts",
                      "census-on.py")
SUMMARY = re.compile(r"rows (\d+) files (\d+) skipped (\d+) (.*?) blind (\d+)")


def full(root, ref):
    out = subprocess.run(["git", "-C", root, "rev-parse", "--verify", "%s^{commit}" % ref],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("ABORT cannot resolve %s to a commit" % ref)
    return out.stdout.strip()


def census(root, sha, label):
    tmp = tempfile.mkdtemp(prefix="census-tree-")
    try:
        arc = subprocess.run(["git", "-C", root, "archive", sha] + PATHS, capture_output=True)
        if arc.returncode != 0:
            raise SystemExit("ABORT git archive failed for %s: %s" % (sha, arc.stderr.decode("utf-8", "replace")[:200]))
        tar = subprocess.run(["tar", "-x", "-C", tmp], input=arc.stdout, capture_output=True)
        if tar.returncode != 0:
            raise SystemExit("ABORT could not unpack the export of %s" % sha)
        run = subprocess.run([sys.executable, "-B", "-X", "utf8", CENSUS, root, tmp, label],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=root)
        if run.returncode != 0:
            raise SystemExit("ABORT census-on.py exited %d for %s\n%s" % (run.returncode, sha, run.stdout + run.stderr))
        first = run.stdout.splitlines()[0]
        m = SUMMARY.search(first)
        if not m:
            raise SystemExit("ABORT the census line does not carry the numbers: %r" % first[:200])
        kinds = dict((k, int(v)) for k, v in re.findall(r"'([A-Z-]+)': (\d+)", m.group(4)))
        return {"label": label, "sha": sha, "rows": int(m.group(1)), "files": int(m.group(2)),
                "skipped": int(m.group(3)), "kinds": kinds, "blind": int(m.group(5)), "line": first}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


sys.stdout.reconfigure(encoding='utf-8', newline=chr(10))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    before, after = full(root, a.before), full(root, a.after)
    if not os.path.isfile(os.path.join(root, CENSUS)):
        raise SystemExit("ABORT no committed census instrument at %s" % CENSUS)
    b = census(root, before, "pre-repair-%s" % before[:9])
    f = census(root, after, "repaired-%s" % after[:9])
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print("SC-33 CI repair: the whole-tree citation census on both sides of the repair, %s." % stamp)
    print("Both trees are `git archive` exports of exactly the scanned paths plus the corpus, measured by the committed")
    print("census-on.py through the one pinned checker, so the two lines are the same measurement on two commits.")
    print("")
    print("  %s" % b["line"])
    print("  %s" % f["line"])
    print("")
    moved = [(k, b["kinds"].get(k, 0), f["kinds"].get(k, 0)) for k in sorted(set(b["kinds"]) | set(f["kinds"]))
             if b["kinds"].get(k, 0) != f["kinds"].get(k, 0)]
    same = [k for k in sorted(set(b["kinds"]) | set(f["kinds"])) if k not in dict((m[0], 1) for m in moved)]
    print("  rows %d -> %d | files %d -> %d | skipped %d -> %d | blind %d -> %d"
          % (b["rows"], f["rows"], b["files"], f["files"], b["skipped"], f["skipped"], b["blind"], f["blind"]))
    print("  kinds that moved: %d -> %s" % (len(moved), "; ".join("%s %d -> %d" % m for m in moved) or "none"))
    print("  kinds unchanged: %s" % ", ".join("%s %d" % (k, b["kinds"].get(k, 0)) for k in same))
    print("")
    print("  The repair was supposed to change one row's kind and nothing else: a cite that had no sentence on its line")
    print("  gained the corpus band that proves it, so one NOT-IN-CORPUS became one ANCHOR-AGREE. Rows, files, skipped")
    print("  mentions and AGREE are the control here — if any of them moved, the repair reached past its claim.")
    ok = (b["rows"] == f["rows"] and b["files"] == f["files"] and b["skipped"] == f["skipped"]
          and moved == [("ANCHOR-AGREE", b["kinds"].get("ANCHOR-AGREE", 0), f["kinds"].get("ANCHOR-AGREE", 0)),
                        ("NOT-IN-CORPUS", b["kinds"].get("NOT-IN-CORPUS", 0), f["kinds"].get("NOT-IN-CORPUS", 0))]
          and f["blind"] == b["blind"] - 1
          and f["kinds"]["ANCHOR-AGREE"] - b["kinds"]["ANCHOR-AGREE"] == 1
          and b["kinds"]["NOT-IN-CORPUS"] - f["kinds"]["NOT-IN-CORPUS"] == 1)
    print("VERDICT: %s" % ("CENSUS MOVED EXACTLY ONE ROW'S KIND" if ok
                           else "CENSUS MOVED PAST THE CLAIM — re-read the lines above"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
