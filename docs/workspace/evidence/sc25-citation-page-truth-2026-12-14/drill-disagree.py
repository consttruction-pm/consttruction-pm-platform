#!/usr/bin/env python3
"""SC-25 drill: what the corpus actually says about every DISAGREE cite.

Runs SC-22's committed checker (v3, the rule the census block prints) over this tree, takes every row whose
verdict is DISAGREE, and asks the sheet a second question the row itself does not answer: for the exact phrase
that was quoted, list EVERY corpus line it is printed on with that line's own footer page and booklet size.
The row says "the cite disagrees"; this says "the sentence prints here, here and here" — which is the only
evidence that can either correct a cite or record why the cite stands.

Section 2 re-checks the two sites SC-09's fix-log entry left in `src/construction_pm/scenario_merge.py` with the
words "recorded here for the next unit that touches that file", by reading the file's own bytes and asking the
sheet which page the FAQ answer it quotes prints on.

Nothing here judges; it prints measured addresses only.
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(
    os.path.join(HERE, "..", "..", "..", ".."))  # argv[1]: a second tree to drill, e.g. the base commit
CHECKER = os.path.join(ROOT, "docs", "workspace", "evidence",
                       "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")

spec = importlib.util.spec_from_file_location("enumerate_cites3", CHECKER)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)

corpus = ck.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))
files, rows, skipped = ck.scan(corpus, ROOT, "v3")
tally = ck.tally(rows)

print("root", ROOT)
print("checker blob", CHECKER)
print("scanned files %d | cites %d | code-span mentions skipped %d" % (len(files), len(rows), skipped))
for k in sorted(tally, key=lambda x: -tally[x]):
    print("  %-14s %d" % (k, tally[k]))
print()

disagree = [r for r in rows if r["kind"] == "DISAGREE"]
print("=== 1. every DISAGREE row, with the phrase's full corpus address ===")
print("rows: %d" % len(disagree))
for i, r in enumerate(disagree, 1):
    print()
    print("[%d] %s:%d  cites p.%d%s  hint=%s"
          % (i, r["rel"], r["line"], r["cited"],
             ("-" + str(r["cited_to"])) if r["cited_to"] != r["cited"] else "", r["hint"]))
    src = ck.read_text(os.path.join(ROOT, r["rel"])).split(chr(10))[r["line"] - 1]
    print("    source line: %s" % src.strip()[:300])
    print("    phrase       : %r" % (r["phrase"],))
    occ = corpus.occurrences(r["phrase"])
    print("    printed on   : %s" % ", ".join("l%d = p.%s of %s" % o for o in occ))
    pages = sorted({o[1] for o in occ if o[1]})
    print("    pages        : %s   (cite says p.%d%s)"
          % (pages, r["cited"], ("-" + str(r["cited_to"])) if r["cited_to"] != r["cited"] else ""))

print()
print("=== 2. the two scenario_merge.py sites SC-09 recorded for the next unit ===")
sm = os.path.join(ROOT, "src", "construction_pm", "scenario_merge.py")
lines = ck.read_text(sm).split(chr(10))
for i, line in enumerate(lines, 1):
    if re.search(r"p\.\s?(24|25)\b", line) or "Duplicate Record is not resolved" in line:
        print("    %s:%d  %s" % ("scenario_merge.py", i, line.strip()[:240]))
        for q in ck.QUOTE.findall(line):
            occ = corpus.occurrences(q)
            print("        quote %r -> %s" % (q[:70], ", ".join("l%d = p.%s of %s" % o for o in occ)))

print()
print("=== 3. the FAQ answers the note names, read off the sheet ===")
for needle in ("The source project has been checked out",
               "A Duplicate Record is not resolved automatically by a merge",
               "You will also need superuser access to the source project",
               "you will have to manually delete them from the source project",
               "Mark the Keep reflection checkbox if you want to keep a record",
               "By default, if there are any activities with changes",
               "A reflection is a copy of a project",
               "Since all check boxes are selected by default",
               "We suggest opening and scheduling the source project after merging",
               "need superuser access to the source project"):
    occ = corpus.occurrences(needle)
    print("    %-72r -> %s" % (needle, ", ".join("l%d = p.%s of %s" % o for o in occ) or "NOT FOUND"))
    for o in occ[:4]:
        print("        l%d: %s" % (o[0], corpus.lines[o[0] - 1].strip()[:160]))
