"""SC-30 step 1 — inventory the blind code citations, do not fix them yet.

The shipped checker calls a cite *blind* when nothing quotable sits near it (`NO-QUOTE`) or when the sentence it
finds is not the sheet's own words (`NOT-IN-CORPUS`). SC-29 proved a booklet scope does not repair them (92 rows
re-scoped, 0 verdicts moved), so the unit's work is quotations. Before writing any, this pass measures the
population the fix-log must quote:

* how many blind rows sit in code (the 268 figure, re-measured here rather than inherited);
* which files hold them, so the unit can be cut along owned paths;
* for each row, the sheet and reading the register gives it — that decides *which* booklet a quotation must come from;
* how many distinct defects hide behind the rows: rows with no neighbour sentence at all need a quote written,
  rows with a neighbour the corpus does not print need a wording repaired, and one sentence serving eight sites is
  one work item.

Usage: py -3 sc30-blind-inventory.py <worktree-root> <out.txt>
"""
import collections
import importlib.util
import os
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
ENG = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")

spec = importlib.util.spec_from_file_location("cks30", CK)
ck = importlib.util.module_from_spec(spec)
sys.modules["cks30"] = ck
spec.loader.exec_module(ck)
hb_spec = importlib.util.spec_from_file_location("hb30", os.path.join(ROOT, "tools", "help_booklets.py"))
hb = importlib.util.module_from_spec(hb_spec)
sys.modules["hb30"] = hb
hb_spec.loader.exec_module(hb)

corpus = ck.Corpus(ENG)
files, rows, skipped = ck.scan(corpus, ROOT, "v3")
code = [r for r in rows if not r["rel"].endswith(".md")]
blind = [r for r in code if r["kind"] in BLIND]

# Register view of the same rows: pair by (file, line, lo, hi) so each blind row is asked of the sheet it cites.
docs = hb.booklets(pathlib.Path(ROOT) / "docs" / "reference" / "help")
reg = {}
for cit in hb.citations(pathlib.Path(ROOT)):
    if cit.is_mention:
        continue
    reg.setdefault((cit.rel, cit.line, min(cit.page, cit.page_to), max(cit.page, cit.page_to)), cit)
paired = 0
scope_of_blind = collections.Counter()
sheet_of_blind = collections.Counter()
status_of_blind = collections.Counter()
for r in blind:
    lo, hi = min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"])
    cit = reg.get((r["rel"], r["line"], lo, hi))
    if cit is None:
        continue
    paired += 1
    info = hb.classify(cit, docs)
    scope_of_blind[info["scope"]] += 1
    sheet_of_blind[info["sheet"] or "-"] += 1
    status_of_blind[info["status"]] += 1

o = []
w = o.append
w("tree files %d | rows %d | skipped mentions %d" % (len(files), len(rows), skipped))
w("code rows %d | blind %d | %s" % (len(code), len(blind), dict(collections.Counter(r["kind"] for r in blind))))
md = [r for r in rows if r["rel"].endswith(".md")]
w("md rows %d | blind %d | %s" % (len(md), len([r for r in md if r["kind"] in BLIND]),
                                 dict(collections.Counter(r["kind"] for r in md if r["kind"] in BLIND))))
w("")
w("=== blind rows per file")
for rel, n in collections.Counter(r["rel"] for r in blind).most_common():
    w("   %-58s %3d" % (rel, n))
w("")
w("=== register view of the blind rows")
w("   paired with a register citation: %d of %d" % (paired, len(blind)))
w("   scoped by   : %s" % dict(scope_of_blind))
w("   sheet named : %s" % dict(sheet_of_blind))
w("   reading     : %s" % dict(status_of_blind))
w("")
# The checker returns phrase=None for both blind classes (line 513), so the classes themselves are the defect split:
# NO-QUOTE means no quoted sentence sits within reach, NOT-IN-CORPUS means one does and the sheet does not print it.
no_phrase = [r for r in blind if r["kind"] == "NO-QUOTE"]
phrased = [r for r in blind if r["kind"] == "NOT-IN-CORPUS"]


def nearby_quote(rel, line):
    """The sentence the checker was reaching for, read from the file the same way the checker reads it."""
    path = os.path.join(ROOT, rel)
    lines = ck.read_text(path).split(chr(10))
    for off in (0, -1, 1, -2, 2):
        idx = line + off - 1
        if 0 <= idx < len(lines):
            m = ck.QUOTE.search(lines[idx])
            if m:
                return m.group(1).strip()
    return ""


w("   the sentence a NOT-IN-CORPUS row reached for, per row (that wording is what must be repaired):")
for r in sorted(phrased, key=lambda x: (x["rel"], x["line"]))[:16]:
    w("     %-46s:%-6d p.%s  %s" % (r["rel"], r["line"], r["cited"], nearby_quote(r["rel"], r["line"])[:74]))

w("=== two different defects wear the same blind label")
w("   rows with no neighbour sentence at all (a quotation must be written) : %d" % len(no_phrase))
w("   rows whose neighbour the corpus does not print (a wording must be repaired): %d" % len(phrased))
kinds = collections.Counter((r["kind"], "no-phrase" if not r.get("phrase") else "misquote") for r in blind)
for (k, d), n in sorted(kinds.items()):
    w("     %-14s %-10s %3d" % (k, d, n))
w("")
w("   repeated near-miss wordings (one repair serves several rows):")
for ph, n in collections.Counter(nearby_quote(r["rel"], r["line"])[:70] for r in phrased).most_common(12):
    w("     %2d x %s" % (n, ph))
w("")
w("=== distinct pages the blind rows claim, and the booklet that must answer them")
by_page = collections.Counter(r["cited"] for r in blind)
w("   distinct cited pages %d | range %s" % (len(by_page), (min(by_page), max(by_page)) if by_page else "-"))
w("   most claimed pages: %s" % by_page.most_common(12))
w("")
w("=== sample rows, first three per file")
seen = collections.Counter()
for r in sorted(blind, key=lambda x: (x["rel"], x["line"])):
    if seen[r["rel"]] >= 3:
        continue
    seen[r["rel"]] += 1
    lo, hi = min(r["cited"], r["cited_to"]), max(r["cited"], r["cited_to"])
    cit = reg.get((r["rel"], r["line"], lo, hi))
    info = hb.classify(cit, docs) if cit else {}
    w("   %-50s:%-6d p.%s-%s %-13s sheet=%-20s read=%-12s quote-neighbour=%s" % (
        r["rel"], r["line"], r["cited"], r["cited_to"], r["kind"], info.get("sheet", "-"),
        info.get("status", "-"), ("yes" if r["kind"] == "NOT-IN-CORPUS" else "no")))
w("")
w("VERDICT PASS inventory | blind code rows %d | write-a-quote %d | repair-a-wording %d | files %d | paired %d/%d"
  % (len(blind), len(no_phrase), len(phrased), len(set(r["rel"] for r in blind)), paired, len(blind)))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
print("written", OUT)
