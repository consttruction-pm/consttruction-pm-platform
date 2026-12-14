#!/usr/bin/env python3
"""SC-26 row movement: which cites changed verdict between the base tree and this one, and none other.

`classify-blind-cites.py` measures the population; this proves the edit. A comment unit is only honest if it can
show that exactly the rows it meant to move moved, and that the reflow did not disturb a neighbour's pairing -- the
checker reads a whole file at once (its quote records are built over every line, quotes and code alike), so editing
one comment can in principle change another cite's verdict. SC-26 saw that happen on the first attempt: lengthening
the p.25 quotation at `scenario_merge.py:33-35` pushed its closing quote mark two lines above the p.22 cite of the
next bullet, `candidates_v3` lent the sentence to it, and two rows went red as DISAGREE. The fix was not to shrink
the quotation but to give the neighbouring cites bands of their own, which is what the register has always asked
for; the run of this script is the evidence that the borrowed-quote conviction is gone.

Matching is by (path, line, cited page pair). That is only valid because both edited files kept their exact line
count, which this script checks rather than assumes: a reflow that added or removed a line would silently
re-label every row below it, and every `file:NNN` reference in the register, the fix-log and the e2e comments.

Usage: py -3 diff-kinds.py <base-root> <this-root>
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

BASE, HEAD = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
CHECKER = os.path.join(HEAD, "docs", "workspace", "evidence",
                       "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("enumerate_cites3_sc26diff", CHECKER)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
CODE = (".py", ".ts", ".tsx", ".mjs")
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")
CONVICTIONS = ("DISAGREE", "ANCHOR-DISAGREE", "ANCHOR-OUTSIDE", "AMBIGUOUS", "GROUP")


def measure(root):
    corpus = ck.Corpus(os.path.join(root, "docs", "reference", "help", "engineering-v26", "pages.txt"))
    files, rows, skipped = ck.scan(corpus, root, "v3")
    out = {}
    for r in rows:
        out.setdefault(r["rel"], []).append((r["line"], r["cited"], r["cited_to"], r["kind"]))
    code = [r for r in rows if r["rel"].endswith(CODE)]
    return corpus, files, rows, skipped, out, code


b_corpus, b_files, b_rows, b_skip, b_map, b_code = measure(BASE)
h_corpus, h_files, h_rows, h_skip, h_map, h_code = measure(HEAD)
print("base %s | head %s" % (BASE, HEAD))
print("files %d/%d | cites %d/%d | skipped code-span mentions %d/%d"
      % (len(b_files), len(h_files), len(b_rows), len(h_rows), b_skip, h_skip))

# --- line-count parity over every path the two trees differ in, so (line) matching is legitimate -------------
diff_paths = sorted({p for p in set(b_map) | set(h_map) if sorted(b_map.get(p, [])) != sorted(h_map.get(p, []))})
moved = []
for rel in diff_paths:
    bl = len(ck.read_text(os.path.join(BASE, rel)).split(chr(10)))
    hl = len(ck.read_text(os.path.join(HEAD, rel)).split(chr(10)))
    before = {(l, c, d): k for l, c, d, k in b_map.get(rel, [])}
    after = {(l, c, d): k for l, c, d, k in h_map.get(rel, [])}
    same_lines = bl == hl
    print("PATH %s | lines base=%d head=%d equal=%s" % (rel, bl, hl, same_lines))
    for key in sorted(set(before) | set(after)):
        if before.get(key) != after.get(key):
            moved.append((rel, key, before.get(key), after.get(key)))
            print("   %-14s -> %-14s  p.%s%s at line %d"
                  % (before.get(key) or "-", after.get(key) or "-", key[1],
                     "" if key[1] == key[2] else "-%d" % key[2], key[0]))

print()
print("rows that moved: %d" % len(moved))
print("blind -> paired: %d | paired -> blind: %d"
      % (sum(1 for _, _, b, a in moved if b in BLIND and a not in BLIND),
         sum(1 for _, _, b, a in moved if a in BLIND and b not in BLIND)))
print("code-file blind cites: base %d -> head %d"
      % (sum(1 for r in b_code if r["kind"] in BLIND), sum(1 for r in h_code if r["kind"] in BLIND)))
print("convicting code rows: base %d -> head %d"
      % (sum(1 for r in b_code if r["kind"] in CONVICTIONS[:4]),
         sum(1 for r in h_code if r["kind"] in CONVICTIONS[:4])))
for side, code in (("base", b_code), ("head", h_code)):
    tally = {}
    for r in code:
        tally[r["kind"]] = tally.get(r["kind"], 0) + 1
    print("%-4s by kind: %s" % (side, "  ".join("%s=%d" % (k, v) for k, v in sorted(tally.items()))))
bad = [m for m in moved if m[3] in CONVICTIONS[:4]]
print("moved rows that are convictions: %d (must be 0)" % len(bad))
sys.exit(1 if bad or not moved else 0)
