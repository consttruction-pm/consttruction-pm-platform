"""SC-33 — which of this unit's own lines became blind cites, and why.

Run as:  python -B sc33-blind-rows.py <worktree-root>

The tree census moved from the pinned 527 rows / 307 blind / 135 NOT-IN-CORPUS to 540 / 318 / 144 once this unit's
prose went in. A blind row is not automatically a defect — the checker calls a cite NO-QUOTE when there is no quotation
mark within its pairing window, which is the ordinary shape of a cite inside a table cell or a sentence that paraphrases
Help instead of quoting it. But NOT-IN-CORPUS means a quotation *is* there and the corpus does not print it, and that is
a claim this line cannot carry. So the rows are listed here per added line, from the committed checker, and each one gets
either the corpus's own wording or the non-cite form before the unit is committed.

Nothing is invented: the diff ranges come from `git diff -U0 HEAD`, the rows from `enumerate-cites3.scan` at v3.
"""
import collections
import importlib.util
import os
import re
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
ROOT = os.path.abspath(sys.argv[1])
CHECKER = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13",
                       "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("cks33", CHECKER)
mod = importlib.util.module_from_spec(spec)
sys.modules["cks33"] = mod
spec.loader.exec_module(mod)

# Added line numbers per file, from the unit's own diff. A row outside these ranges is inherited from main and is not
# this unit's to answer for.
diff = subprocess.run(("git", "diff", "-U0", "HEAD"), cwd=ROOT, capture_output=True).stdout.decode("utf-8", "replace")
added = collections.defaultdict(set)
rel = None
for line in diff.splitlines():
    if line.startswith("+++ b/"):
        rel = line[6:]
    m = re.match(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", line)
    if m and rel:
        start = int(m.group(1))
        count = int(m.group(2) or 1)
        for n in range(start, start + max(count, 1)):
            added[rel].add(n)
print("added lines by file:", {k: len(v) for k, v in sorted(added.items())})

corpus = mod.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))
files, rows, skipped = mod.scan(corpus, ROOT, "v3")
mine = [r for r in rows if r["line"] in added.get(r["rel"], ())]
print("cites this unit added: %d of %d rows in the tree" % (len(mine), len(rows)))
print("kinds:", dict(sorted(collections.Counter(r["kind"] for r in mine).items())))
print()
for kind in ("NOT-IN-CORPUS", "NO-QUOTE", "DISAGREE", "ANCHOR-DISAGREE", "ANCHOR-OUTSIDE", "OTHER-DOC", "AMBIGUOUS",
             "GROUP"):
    sel = [r for r in mine if r["kind"] == kind]
    if not sel:
        continue
    print("--- %s (%d)" % (kind, len(sel)))
    for r in sel:
        print("  %s:%d cites p.%s%s | hint %s | %s | hits %s"
              % (r["rel"], r["line"], r["cited"],
                 ("-" + str(r["cited_to"])) if r["cited_to"] != r["cited"] else "",
                 r["hint"], mod.show(r["phrase"])[:130],
                 ", ".join("l%d:p%s/%s" % h for h in r["hits"][:3])))
