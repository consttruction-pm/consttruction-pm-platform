"""SC-28 merge gate: does the unit still hold on the tree that main + this branch actually produce?

Main moved three commits after this branch was cut (`1cbb18702` -> `37eee7752`), so the recorded green witnesses are
all against a tree that is no longer the base. Rather than merge first and measure after, this script computes the
combined tree without touching any branch: `git merge-tree --write-tree origin/main HEAD` writes the same tree a
merge commit would carry, and every check below runs against that OID.

Three claims, in the order their failure would matter:

1. **attribution** — for each of this branch's files the combined tree carries *this branch's* blob, and for each of
   main's files it carries *main's* blob. That is the merge-equivalence statement, and it is what lets the recorded
   gate runs be carried instead of re-taken: if every input the checker reads has an identical blob in the combined
   tree, the checker's verdict is a property of those blobs, not of the merge.
2. **non-vacuity** — a comparator that reports "all identical" has to be shown to notice a difference. The control
   asks the same function whether `main`'s changed register equals *this branch's* version of it, which must be false;
   if the comparison were vacuous the control comes back true and the script fails.
3. **the census other lanes quote** — the committed checker is run for real over the combined tree (its in-scope
   selection materialised outside the checkout), and against the pristine base and the branch tip as well, so the
   register's 509-row figure is read off this run rather than remembered.

Usage: py -3 combined-gates.py <worktree> <out.txt> [base-ref] [other-ref]
"""
import importlib.util
import os
import shutil
import subprocess
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

WT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
BASE = sys.argv[3] if len(sys.argv) > 3 else "1cbb18702"
OTHER = sys.argv[4] if len(sys.argv) > 4 else "origin/main"
GATES = os.environ.get("SC28_SCRATCH") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "cubi-gates", "sc28-build")
CK_NAME = os.path.join("docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS_REL = "docs/reference/help/engineering-v26/pages.txt"


def git(*args, binary=False):
    p = subprocess.run(["git", "-C", WT] + list(args), capture_output=True)
    if p.returncode:
        raise SystemExit("ABORT git %s: %s" % (" ".join(args), p.stderr[:200]))
    return p.stdout if binary else p.stdout.decode("utf-8", "replace").strip()


def blob(ref, rel):
    """Blob OID of one path in one tree, or '' when the path does not exist there."""
    p = subprocess.run(["git", "-C", WT, "rev-parse", "--verify", "-q", "%s:%s" % (ref, rel)], capture_output=True)
    return p.stdout.decode().strip() if p.returncode == 0 else ""


def names(*args):
    return sorted(git("diff", "--name-only", *args).splitlines())


combined = git("merge-tree", "--write-tree", OTHER, "HEAD")
_head_ck_spec = importlib.util.spec_from_file_location("ckhead", os.path.join(WT, CK_NAME))
_ck_head = importlib.util.module_from_spec(_head_ck_spec)
_head_ck_spec.loader.exec_module(_ck_head)
mine = names(BASE, "HEAD")
theirs = names(BASE, OTHER)
o = []
w = o.append
w("base %s | other %s | branch HEAD %s" % (git("rev-parse", "--short", BASE), git("rev-parse", "--short", OTHER),
                                           git("rev-parse", "--short", "HEAD")))
w("combined tree (merge-tree, no branch touched): %s" % combined)
w("checker SUBS: %s" % ", ".join(_ck_head.SUBS))
w("this branch's files: %d | main's files since base: %d | overlap: %d"
  % (len(mine), len(theirs), len(set(mine) & set(theirs))))
w("main's delta by extension: %s" % dict(Counter(os.path.splitext(p)[1] or "no-extension" for p in theirs)))
w("")

bad = [p for p in mine if blob(combined, p) != blob("HEAD", p)]
w("combined-tree blobs equal to this branch for all %d branch files: %s%s"
  % (len(mine), not bad, "" if not bad else " | mismatches: %s" % bad[:6]))
bad_theirs = [p for p in theirs if blob(combined, p) != blob(OTHER, p)]
w("combined-tree blobs equal to main for all %d main files: %s%s"
  % (len(theirs), not bad_theirs, "" if not bad_theirs else " | mismatches: %s" % bad_theirs[:6]))

# negative control: the comparator must be able to say "different"
ctrl_path = next((p for p in theirs if blob("HEAD", p) and blob(OTHER, p) and blob("HEAD", p) != blob(OTHER, p)), "")
ctrl = bool(ctrl_path) and blob(combined, ctrl_path) != blob("HEAD", ctrl_path)
w("control: %s is changed by main and the combined tree does NOT match this branch's version of it: %s"
  % (ctrl_path or "<no shared changed file>", ctrl))
w("")

# --- run the committed checker for real on the combined tree ---
tree_dirs = {}
for label, ref in (("combined", combined), ("pristine base", BASE), ("branch tip", "HEAD")):
    dest = os.path.join(GATES, "census-%s" % label.replace(" ", "-"))
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    # The checker walks its own SUBS with its own name rule, so materialise exactly that selection plus the corpus it
    # reads. Anything else in the repository cannot influence its count.
    spec = importlib.util.spec_from_file_location("ckh", os.path.join(WT, CK_NAME))
    ck = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ck)
    keep = []
    ck_fwd = CK_NAME.replace(os.sep, "/")
    for rel in git("ls-tree", "-r", "--name-only", ref).splitlines():
        # The checker is not in its own SUBS list, and the corpus is not either; both are needed on disk for a scan,
        # so they are carried explicitly rather than by a prefix that would silently drop them.
        if rel in (ck_fwd, CORPUS_REL):
            keep.append(rel)
            continue
        if not rel.startswith(tuple(s.rstrip("/") + "/" for s in ck.SUBS)):
            continue
        base_name = os.path.basename(rel)
        if not base_name.endswith((".py", ".ts", ".tsx", ".mjs", ".md")):
            continue
        if "scenario" not in base_name and "e2e" not in base_name and "reflection" not in base_name:
            continue
        if rel.startswith("docs/audit/") and base_name != "fix-log-scenario.md":
            continue
        keep.append(rel)
    proc = subprocess.run(["git", "-C", WT, "archive", ref] + keep, capture_output=True)
    if proc.returncode:
        raise SystemExit("ABORT git archive %s: %s" % (ref, proc.stderr[:200]))
    tar = subprocess.run(["tar", "-x", "-C", dest], input=proc.stdout, capture_output=True)
    if tar.returncode:
        raise SystemExit("ABORT tar extract: %s" % tar.stderr[:200])
    tree_dirs[label] = (dest, len(keep))

for label, (dest, nkeep) in tree_dirs.items():
    spec = importlib.util.spec_from_file_location("ck_%s" % label.replace(" ", "_"), os.path.join(dest, CK_NAME))
    ck = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ck)
    files, rows, skipped = ck.scan(ck.Corpus(os.path.join(dest, CORPUS_REL)), dest, "v3")
    w("%-14s | %d paths archived | shipped rule: %d files | %d rows | %d skipped mentions | kinds %s"
      % (label, nkeep, len(files), len(rows), skipped, dict(Counter(r["kind"] for r in rows))))
    if label == "combined":
        reg = [r for r in rows if r["rel"].endswith("fix-log-scenario.md")]
        w("               register rows on the combined tree: %d | this unit's SC-28 section rows: %s"
          % (len(reg), len([r for r in reg if r["cited"] in (22, 24)])))
        comb_rows, comb_skipped = len(rows), skipped
    if label == "branch tip":
        same = (len(rows) == comb_rows and skipped == comb_skipped)
        w("               combined tree == branch tip for the shipped rule: %s" % same)

txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
sys.exit(0 if (not bad and not bad_theirs and ctrl) else 1)
