"""SC-30 step 5 — pick one quotation per quotable blind row and print the pairing for review.

The shortlist (step 4) shows which sentences the sheet prints *only* on the page a row claims. A sentence still has to
*be* the row's claim, so this pass prints the citing line beside its candidate and the row is decided by reading both,
not by the score. Preference order, all conditions hard:

1. the home page equals the cited page (not merely a page in the claimed range);
2. the booklet is 61 (the scenario procedure) or 187 (the dialog reference) — the two regions this area cites;
3. the sentence is unique in the corpus to that (page, booklet), so the judge can settle it;
4. the sentence's words overlap the citing window, so the pairing is not accidental.

Usage: py -3 sc30-pick-quotes.py <worktree-root> <picks.txt> [--apply]
"""
import collections
import importlib.util
import json
import os
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
APPLY = "--apply" in sys.argv
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
ENG = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")
ITAL = re.compile(r"\*([A-Z][^*|/\\]{3,60}?)\*")
TITLES = ("Create Reflection", "Merge Reflection into Source Project", "Preview Changes to Project",
          "Copy Baselines", "Reflection Differences", "Source Project", "Activity", "Subject Area")
STOP = {"the", "and", "for", "that", "this", "with", "are", "have", "from", "must", "will", "you", "your"}
WORDS = re.compile(r"[a-z0-9]{4,}")
PREFERRED = {61, 187}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ck = load("cks30p", CK)
hb = load("hb30p", os.path.join(ROOT, "tools", "help_booklets.py"))
corpus = ck.Corpus(ENG)
docs = hb.booklets(pathlib.Path(ROOT, "docs", "reference", "help"))
cits = {}
for cit in hb.citations(pathlib.Path(ROOT)):
    if not cit.is_mention:
        cits.setdefault((cit.rel, cit.line, min(cit.page, cit.page_to)), cit)

at_page = collections.defaultdict(list)
for i, line in enumerate(corpus.lines, 1):
    f = corpus.next_foot[i - 1]
    if f and line.strip() and "Copyright" not in line:
        at_page[f].append((i, line.strip()))

files, rows, skipped = ck.scan(corpus, ROOT, "v3")
blind = [r for r in rows if not r["rel"].endswith(".md") and r["kind"] in BLIND]

picks = []
for r in blind:
    text = ck.read_text(os.path.join(ROOT, r["rel"])).split(chr(10))
    window = " ".join(text[max(0, r["line"] - 3):min(len(text), r["line"] + 1)])
    names = sorted({m.group(1).strip() for m in ITAL.finditer(window)} | {t for t in TITLES if t in window})
    if not names:
        continue
    cit = cits.get((r["rel"], r["line"], min(r["cited"], r["cited_to"])))
    info = hb.classify(cit, docs) if cit else {}
    sizes = [s for s in (info.get("series") or []) if s in PREFERRED] or (info.get("series") or [])
    claim = set(WORDS.findall(window.lower())) - STOP
    best = None
    for size in sizes:
        # the cited page itself, not the other end of a range: a quotation must answer the number written
        for ln, s in at_page.get((r["cited"], size), ()):
            if not any(n.lower() in s.lower() for n in names):
                continue
            if len(s) < 25 or len(s) > 200:
                continue
            occ = corpus.occurrences(s)
            if len(occ) != 1 or occ[0][1] != r["cited"] or occ[0][2] != size:
                continue
            score = len(claim & (set(WORDS.findall(s.lower())) - STOP))
            if best is None or score > best["score"]:
                best = {"rel": r["rel"], "line": r["line"], "cited": r["cited"], "cited_to": r["cited_to"],
                        "kind": r["kind"], "size": size, "corpus": ln, "quote": s, "score": score,
                        "names": names, "site": text[r["line"] - 1].strip()}
    if best:
        picks.append(best)

picks.sort(key=lambda p: (-p["score"], p["rel"], p["line"]))
o = []
w = o.append
w("rows with a page-exact, corpus-unique candidate: %d of %d blind" % (len(picks), len(blind)))
w("")
for p in picks:
    w("%s:%d  p.%s-%s  %s  ->  p.%d of %d, corpus %d, overlap %d" % (
        p["rel"], p["line"], p["cited"], p["cited_to"], p["kind"], p["cited"], p["size"], p["corpus"], p["score"]))
    w("   site  : %s" % p["site"][:150])
    w("   quote : %s" % p["quote"][:150])
    w("")
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
json.dump(picks, open(OUT + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(txt[:5000])
print("written", OUT, "picks", len(picks))
