"""SC-30 step 12 — emit the pinned literals for `tests/test_help_quote_pairing.py` from the two row dumps.

The test must pin what this unit achieved without re-deriving it from a diff (a test that reads the diff cannot fail on
a bad splice). So this pass computes, from the frozen baseline dump and the post-splice dump:

* `PAIRS` — per touched (file, cited range) the exact blind/green row counts before and after the splice, which is the
  ratchet the test enforces by re-running the committed checker on the tree;
* `SENTENCES` — the Help sentence each repaired row arrived `AGREE` with, plus the corpus line and printed page that
  occurrence resolves to, so a future corpus re-extract that loses or moves the sentence fails loudly.

Output is Python literal blocks printed for pasting into the test file, so the numbers in the test are the numbers the
gate measured rather than a hand copy of them.

Usage: py -3 sc30-emit-repairs.py <before.json> <after.json>
"""
import collections
import json
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

b = json.load(open(sys.argv[1], encoding="utf-8"))["rows"]
a = json.load(open(sys.argv[2], encoding="utf-8"))["rows"]
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")
GREEN = ("AGREE", "ANCHOR-AGREE")


def key(r):
    return (r["rel"], min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"]))


bc = collections.Counter((key(r), r["kind"]) for r in b)
ac = collections.Counter((key(r), r["kind"]) for r in a)


def cnt(counter, k, kinds):
    return sum(counter[(k, kind)] for kind in kinds)


keys = sorted({key(r) for r in b} | {key(r) for r in a})
repaired_keys = []
for k in keys:
    moved = min(cnt(bc, k, BLIND), cnt(ac, k, GREEN) - cnt(bc, k, GREEN))
    if moved > 0:
        repaired_keys.append((k, moved))

def file_total(counter, rel, kinds):
    return sum(n for ((r, _lo, _hi), kind), n in counter.items() if r == rel and kind in kinds)


files = sorted({k[0] for k, _ in repaired_keys})

print("BLIND_BEFORE / BLIND_AFTER per touched file")
for rel in files:
    print("   %-50s %3d -> %3d" % (rel, file_total(bc, rel, BLIND), file_total(ac, rel, BLIND)))
print()

print("PAIRS = [")
for (rel, lo, hi), moved in repaired_keys:
    k = (rel, lo, hi)
    print('    ("%s", %d, %d, %d, %d, %d, %d),' % (
        rel, lo, hi, cnt(bc, k, BLIND), cnt(ac, k, BLIND), cnt(bc, k, GREEN), cnt(ac, k, GREEN)))
print("]")
print("repaired keys:", len(repaired_keys), "| rows moved:", sum(m for _, m in repaired_keys))
print()

print("BLIND_AFTER = {")
for rel in files:
    print('    "%s": %d,' % (rel, file_total(ac, rel, BLIND)))
print("}")
print()

rows_a = {}
for r in a:
    rows_a.setdefault(key(r), []).append(r)
seen = set()
print("SENTENCES = [")
for (rel, lo, hi), _ in repaired_keys:
    for r in rows_a.get((rel, lo, hi), []):
        if r["kind"] != "AGREE" or not r["hits"]:
            continue
        line, page, size = r["hits"][0]
        sig = (rel, r["phrase"])
        if sig in seen:
            continue
        seen.add(sig)
        print('    ("%s", %d, %d, %r, %d, %d, %d),' % (rel, lo, hi, r["phrase"], line, page, size))
print("]")
print("sentences:", len(seen))
