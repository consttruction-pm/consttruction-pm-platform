"""SC-30 step 3 — price the unit by how much of the blind population names a *title* the sheet prints.

Word-overlap scoring (step 2) recovered a sentence for only 2 of 268 rows, which says the blind rows do not paraphrase
the sheet — they *name a thing* and cite where it prints: "*Create Reflection* ... (printed p.19-20 of 61)",
"the *Preview Changes to Project* dialog ... p.112-114 of 187". The sheet prints those titles verbatim, so the
quotation a row needs is retrievable: find the title in the corpus, take the sentence the title governs, and check
that it prints on the page the row claims. That is the shape this unit's work takes, and its cost is measurable here:

* how many blind rows carry a nameable title in their own window;
* of those, how many titles the corpus prints **on the claimed page** (fixable by quoting that sentence);
* how many print it on a *different* page (a page claim to investigate, not a quotation to paste);
* how many carry no title at all (need a human to read the claim).

Usage: py -3 sc30-title-anchors.py <worktree-root> <out.txt>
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
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
ENG = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")
FOOT = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b")
# an em-italic name (`*Create Reflection*`) or a Title-Case run of 2-5 words inside the citing window
ITAL = re.compile(r"\*([A-Z][^*|/\\]{3,60}?)\*")
TITLES = ("Create Reflection", "Merge Reflection into Source Project", "Preview Changes to Project",
          "Copy Baselines", "Reflection Differences", "Source Project", "Activity", "Subject Area")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod          # py3.13: @dataclass needs the module registered before exec
    spec.loader.exec_module(mod)
    return mod


ck = load("cks30t", CK)
hb = load("hb30t", os.path.join(ROOT, "tools", "help_booklets.py"))
corpus = ck.Corpus(ENG)
docs = hb.booklets(pathlib.Path(ROOT, "docs", "reference", "help"))
cits = {}
for cit in hb.citations(pathlib.Path(ROOT)):
    if not cit.is_mention:
        cits.setdefault((cit.rel, cit.line, min(cit.page, cit.page_to)), cit)

# page -> corpus lines that the footer places there, for every booklet size the sheet reaches
at_page = collections.defaultdict(list)
carry = None
for i, line in enumerate(corpus.lines, 1):
    m = FOOT.search(line)
    if m:
        carry = (int(m.group(1)), int(m.group(2)))
        continue
    if carry:
        at_page[carry].append((i, line.strip()))

files, rows, skipped = ck.scan(corpus, ROOT, "v3")
blind = [r for r in rows if not r["rel"].endswith(".md") and r["kind"] in BLIND]

buckets = collections.Counter()
per_file = collections.defaultdict(collections.Counter)
samples = []
for r in blind:
    text = ck.read_text(os.path.join(ROOT, r["rel"])).split(chr(10))
    window = " ".join(text[max(0, r["line"] - 3):min(len(text), r["line"] + 1)])
    names = sorted({m.group(1).strip() for m in ITAL.finditer(window)} |
                   {t for t in TITLES if t in window})
    if not names:
        buckets["no-title"] += 1
        per_file[r["rel"]]["no-title"] += 1
        continue
    cit = cits.get((r["rel"], r["line"], min(r["cited"], r["cited_to"])))
    info = hb.classify(cit, docs) if cit else {}
    sizes = info.get("series") or []
    pages = {min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"])}
    on_claim = on_other = 0
    hit_line = None
    for size in sizes:
        for pg in pages:
            for ln, s in at_page.get((pg, size), ()):
                if any(n.lower() in s.lower() for n in names):
                    on_claim += 1
                    hit_line = hit_line or (pg, size, ln, s)
    if not on_claim:
        for (pg, size), lines in at_page.items():
            if any(any(n.lower() in s.lower() for n in names) for _, s in lines):
                on_other += 1
                break
    if on_claim:
        buckets["title-on-claimed-page"] += 1
        per_file[r["rel"]]["title-on-claimed-page"] += 1
        if len(samples) < 18:
            samples.append((r, names, hit_line))
    elif on_other:
        buckets["title-elsewhere"] += 1
        per_file[r["rel"]]["title-elsewhere"] += 1
    else:
        buckets["title-not-printed"] += 1
        per_file[r["rel"]]["title-not-printed"] += 1

o = []
w = o.append
w("blind code rows %d" % len(blind))
w("buckets: %s" % dict(buckets))
w("")
w("per file (title-on-claimed-page / title-elsewhere / title-not-printed / no-title)")
for rel, c in sorted(per_file.items(), key=lambda x: -sum(x[1].values())):
    w("   %-52s %2d / %2d / %2d / %2d" % (rel, c["title-on-claimed-page"], c["title-elsewhere"],
                                       c["title-not-printed"], c["no-title"]))
w("")
w("=== rows whose title the sheet prints on the page the row claims (quotable now)")
for r, names, hit in samples:
    w("   %s:%d p.%s-%s %s names=%s" % (r["rel"], r["line"], r["cited"], r["cited_to"], r["kind"], names[:2]))
    w("      sheet p.%d of %d line %d: %s" % (hit[0], hit[1], hit[2], hit[3][:120]))
w("")
fixable = buckets["title-on-claimed-page"]
w("VERDICT PASS pricing | quotable now %d | page to investigate %d | title absent from sheet %d | needs a human %d "
  "| of %d rows" % (fixable, buckets["title-elsewhere"], buckets["title-not-printed"], buckets["no-title"], len(blind)))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
print("written", OUT)
