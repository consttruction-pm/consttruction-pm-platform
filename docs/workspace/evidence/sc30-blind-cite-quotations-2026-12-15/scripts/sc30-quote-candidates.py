"""SC-30 step 2 — turn the 268 blind code rows into a reviewable worklist of candidate Help sentences.

A row is blind because the checker finds no sentence, or finds one the sheet does not print. Fixing either case needs
the *sheet's own words* for the page the comment claims, so this pass indexes the corpus by printed page and, for each
blind row, scores the sentences on that page against the words of the comment itself. Nothing is written to any source
file here: the output is a worklist with a confidence bucket per row, because a quotation must be read and chosen by a
person before it becomes a comment — and because the count per bucket is what prices the unit.

Scoring is deliberately dumb and auditable: shared content words (length >= 4, no stopword list beyond the ten most
common English function words), the best sentence on the page, and the corpus line number so the row can alternatively
be repaired with an anchor instead of a quotation.

Usage: py -3 sc30-quote-candidates.py <worktree-root> <out.txt> [--limit N]
"""
import collections
import importlib.util
import os
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
LIMIT = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else 40
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
ENG = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")
STOP = {"the", "and", "for", "that", "this", "with", "are", "have", "from", "must"}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    # register before exec: @dataclass resolves sys.modules[cls.__module__] during class creation (py 3.13)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ck = load("cks30c", CK)
hb = load("hb30c", os.path.join(ROOT, "tools", "help_booklets.py"))
corpus = ck.Corpus(ENG)

# page -> [(line_no, sentence_text)] for the Engineering sheet, taken from the footer that closes each page
FOOT = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b")
pages = collections.defaultdict(list)
carry = None
for i, line in enumerate(corpus.lines, 1):
    m = FOOT.search(line)
    if m:
        carry = (int(m.group(1)), int(m.group(2)))
    s = line.strip()
    if carry and len(s) > 20 and "Copyright" not in s and not m:
        pages[carry].append((i, s))

words = re.compile(r"[a-z0-9]{4,}")


def claim_lines(rel, line):
    text = ck.read_text(os.path.join(ROOT, rel)).split(chr(10))
    out = []
    for idx in range(max(0, line - 3), min(len(text), line + 2)):
        out.append(text[idx])
    return " ".join(out)


HELP = pathlib.Path(ROOT, "docs", "reference", "help")
docs = hb.booklets(HELP)
cits = {}
for cit in hb.citations(pathlib.Path(ROOT)):
    if not cit.is_mention:
        cits.setdefault((cit.rel, cit.line, min(cit.page, cit.page_to)), cit)

files, rows, skipped = ck.scan(corpus, ROOT, "v3")
blind = [r for r in rows if not r["rel"].endswith(".md") and r["kind"] in BLIND]
buckets = collections.Counter()
per_file = collections.defaultdict(collections.Counter)
worklist = []
for r in blind:
    cit = cits.get((r["rel"], r["line"], min(r["cited"], r["cited_to"])))
    info = hb.classify(cit, docs) if cit else {}
    targets = []
    for size in (info.get("series") or []):
        for page in {min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"])}:
            targets.extend(pages.get((page, size), []))
    claim = set(words.findall(claim_lines(r["rel"], r["line"]).lower())) - STOP
    best, score = "", 0
    for ln, s in targets:
        sw = set(words.findall(s.lower())) - STOP
        n = len(claim & sw)
        if n > score:
            best, score = s, n
    if score >= 6:
        bucket = "strong"
    elif score >= 3:
        bucket = "weak"
    else:
        bucket = "none"
    buckets[bucket] += 1
    per_file[r["rel"]][bucket] += 1
    worklist.append((bucket, score, r, info.get("sheet"), info.get("status"), best))

o = []
w = o.append
w("blind code rows %d | candidates scored against the sheet's own sentences" % len(blind))
w("buckets: %s" % dict(buckets))
w("")
w("per file (strong / weak / none)")
for rel, c in sorted(per_file.items(), key=lambda x: -sum(x[1].values())):
    w("   %-52s %2d / %2d / %2d" % (rel, c["strong"], c["weak"], c["none"]))
w("")
w("=== worklist, strong candidates first (limit %d)" % LIMIT)
for bucket, score, r, sheet, status, best in sorted(worklist, key=lambda x: (-x[1], x[2]["rel"], x[2]["line"])):
    if bucket != "strong":
        continue
    if len([1 for x in o if x.startswith("  [")]) >= LIMIT:
        break
    w("  [%s %2d] %s:%d p.%s-%s %s sheet=%s read=%s" % (bucket, score, r["rel"], r["line"], r["cited"],
                                                       r["cited_to"], r["kind"], sheet, status))
    w("        sheet says: %s" % best[:150])
w("")
w("VERDICT PASS candidates | strong %d | weak %d | none %d | rows %d" % (buckets["strong"], buckets["weak"],
                                                                       buckets["none"], len(blind)))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
print("written", OUT)
