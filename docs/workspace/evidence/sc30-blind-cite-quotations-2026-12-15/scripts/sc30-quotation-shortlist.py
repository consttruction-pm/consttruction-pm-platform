"""SC-30 step 4 — for each of the 28 quotable rows, list the sentences the sheet prints *only* on the claimed page.

A quotation repairs a blind row only if the committed checker can use it: the paired sentence must be found by the
corpus (`Corpus.occurrences`), must not be printed on two different booklets (else `AMBIGUOUS`, which is not a pass),
and must sit within the checker's reach — same line after the cite, else the nearest quote on that line, else within
two lines above or below. This pass pre-computes exactly that shortlist so the edits are choices, not guesses:

* the claimed page and the booklet size(s) the register infers for the row;
* sentences on that page containing the row's title;
* whether the sentence is corpus-unique to that (page, size) pair — the only kind that can turn a row green;
* the normalized length, which must land inside the checker's 25..220 quote window.

Nothing is edited here. Usage: py -3 sc30-quotation-shortlist.py <worktree-root> <out.txt>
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
ITAL = re.compile(r"\*([A-Z][^*|/\\]{3,60}?)\*")
TITLES = ("Create Reflection", "Merge Reflection into Source Project", "Preview Changes to Project",
          "Copy Baselines", "Reflection Differences", "Source Project", "Activity", "Subject Area")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ck = load("cks30q", CK)
hb = load("hb30q", os.path.join(ROOT, "tools", "help_booklets.py"))
corpus = ck.Corpus(ENG)
docs = hb.booklets(pathlib.Path(ROOT, "docs", "reference", "help"))
cits = {}
for cit in hb.citations(pathlib.Path(ROOT)):
    if not cit.is_mention:
        cits.setdefault((cit.rel, cit.line, min(cit.page, cit.page_to)), cit)

# A footer closes the page it prints on, so a line belongs to the *next* footer at or after it — the checker's own
# convention (`Corpus.next_foot`). Reading it from the previous footer shifts every page by one booklet page.
at_page = collections.defaultdict(list)
for i, line in enumerate(corpus.lines, 1):
    f = corpus.next_foot[i - 1]
    if f and line.strip() and "Copyright" not in line:
        at_page[f].append((i, line.strip()))

files, rows, skipped = ck.scan(corpus, ROOT, "v3")
blind = [r for r in rows if not r["rel"].endswith(".md") and r["kind"] in BLIND]

o = []
w = o.append
count = 0
for r in blind:
    text = ck.read_text(os.path.join(ROOT, r["rel"])).split(chr(10))
    window = " ".join(text[max(0, r["line"] - 3):min(len(text), r["line"] + 1)])
    names = sorted({m.group(1).strip() for m in ITAL.finditer(window)} | {t for t in TITLES if t in window})
    if not names:
        continue
    cit = cits.get((r["rel"], r["line"], min(r["cited"], r["cited_to"])))
    info = hb.classify(cit, docs) if cit else {}
    sizes = info.get("series") or []
    pages = sorted({min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"])})
    cands = []
    for size in sizes:
        for pg in pages:
            for ln, s in at_page.get((pg, size), ()):
                if not any(n.lower() in s.lower() for n in names):
                    continue
                if len(s) < 25 or len(s) > 220:
                    continue
                occ = corpus.occurrences(s)
                homes = sorted({(p[1], p[2]) for p in occ if p[1]})
                uniq = homes == [(pg, size)]
                cands.append((uniq, ln, pg, size, s, homes, len(occ)))
    uniq_cands = [c for c in cands if c[0]]
    if not uniq_cands:
        continue
    count += 1
    w("%s:%d  p.%s-%s  %s  sheet=%s read=%s series=%s names=%s" % (
        r["rel"], r["line"], r["cited"], r["cited_to"], r["kind"], info.get("sheet"), info.get("status"),
        sizes, names[:2]))
    for uniq, ln, pg, size, s, homes, n in uniq_cands[:3]:
        w("   [UNIQUE p.%d of %d | corpus %d | %d occurrences] %s" % (pg, size, ln, n, s))
    for uniq, ln, pg, size, s, homes, n in [c for c in cands if not c[0]][:1]:
        w("   (rejected, prints at %s) %s" % (homes, s[:110]))
    w("")
w("rows with a corpus-unique quotable sentence on the claimed page: %d of %d blind" % (count, len(blind)))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt[-6000:])
print("written", OUT, "rows", count)
