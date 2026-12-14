"""SC-28 inventory: every plural `pp.N-M` cite the widened rule now reaches, with the sheet's own verdict.

SC-27 landed the pattern change and, deliberately, no anchors: nineteen mentions became visible and each one is a
row that the judge reads but cannot check (NO-QUOTE / NOT-IN-CORPUS). This script is the starting state for
SC-28. It runs the committed `scan()`/`classify()` from the checkout with the same one-pattern widening SC-27
proved, so the inventory is what the shipped checker sees, not a re-implementation of it. For each site it prints
the file, the line, the plural range, the verdict, the booklet ID named on the line when present, and whether the
mention sits inside a double-quoted string (which changes what "anchoring" can even mean).

Usage: py -3 inventory-pp-sites.py <checkout> <out.txt>
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = sys.argv[1]
OUT = sys.argv[2]
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
for p in (CK, CORPUS):
    if not os.path.isfile(p):
        raise SystemExit("ABORT missing %s" % p)

# identical to the pattern SC-27 shipped in its register row and probe; the checkout's own CITE stays singular.
CITE_PP = re.compile(r"\bp{1,2}\.\s?(\d{1,3})(?:\s?-\s?(?:p{1,2}\.\s?)?(\d{1,3}))?\b")
DOCID = re.compile(r"\bG(\d{5})-(\d{2})\b")

spec = importlib.util.spec_from_file_location("ck", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
ck.CITE = CITE_PP

corpus = ck.Corpus(CORPUS)
files, rows, skipped = ck.scan(corpus, ROOT, "v3")

out = []
w = out.append
w("checkout: %s" % ROOT)
w("scan: %d files walked | %d rows | %d code-span skips" % (len(files), len(rows), skipped))
w("")

# the widened rule's own contribution: rows this pattern reaches that the shipped singular CITE does not.
base_mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(base_mod)
bfiles, brows, bskip = base_mod.scan(ck.Corpus(CORPUS), ROOT, "v3")
bkeys = {(x["rel"], x["line"], x["cited"], x["cited_to"]) for x in brows}
newly = [r for r in rows if (r["rel"], r["line"], r["cited"], r["cited_to"]) not in bkeys]
w("shipped rule: %d files | %d rows | %d skipped" % (len(bfiles), len(brows), bskip))
w("widened rule: %d files | %d rows | %d skipped" % (len(files), len(rows), skipped))
w("rows only the widened rule reaches: %d" % len(newly))
w("")
w("--- newly reached ---")
for r in sorted(newly, key=lambda x: (x["rel"], x["line"])):
    w("  %s:%d cites pp.%d-%d -> %s" % (r["rel"], r["line"], r["cited"], r["cited_to"], r["kind"]))
w("")
plural = [r for r in rows if r.get("cited_to") and r["cited_to"] != r["cited"]]
w("plural pp.N-M sites: %d" % len(plural))
w("")
byfile = {}
for r in plural:
    byfile.setdefault(r["rel"], []).append(r)

for rel in sorted(byfile):
    w("=== %s" % rel)
    for r in sorted(byfile[rel], key=lambda x: x["line"]):
        text = r.get("text") or ""
        if not text:
            lp = os.path.join(ROOT, rel)
            if os.path.isfile(lp):
                text = open(lp, encoding="utf-8", errors="replace").read().splitlines()[r["line"] - 1]
        ids = sorted({m.group(0) for m in DOCID.finditer(text)})
        form = "pp" if re.search(r"pp\.\s?%d" % r["cited"], text) else "p"
        quoted = bool(re.search(r'["“][^"”]*\bp{1,2}\.\s?\d', text))
        w("  line %-5d cite %s.%d-%d | verdict %-14s | booklet %s | in-double-quote %s"
          % (r["line"], form, r["cited"], r["cited_to"], r.get("kind", "?"), ",".join(ids) or "(none on line)", quoted))
        w("        %s" % text.strip()[:200])
        w("        phrase: %s" % str(r.get("phrase") or "")[:170])
        if r.get("hits"):
            w("        hits: %s" % ", ".join("l%d:p%s/%s" % h for h in r["hits"][:4]))
    w("")

# the non-Engineering booklet site is reported apart: it cites a different document, so the Engineering sheet
# cannot adjudicate it and it needs the administration corpus instead.
# the sites naming another booklet are reported apart: the Engineering sheet cannot adjudicate them, they need the
# administration corpus, and only the document ID on the line says so.
def src_line(r):
    lp = os.path.join(ROOT, r["rel"])
    return open(lp, encoding="utf-8", errors="replace").read().splitlines()[r["line"] - 1]


w("newly reached rows naming a non-Engineering booklet ID: %d"
  % sum(1 for r in newly if "G57530" in src_line(r)))
for r in sorted(newly, key=lambda x: (x["rel"], x["line"])):
    if "G57530" in src_line(r):
        w("  %s:%d %s" % (r["rel"], r["line"], src_line(r).strip()[:150]))
w("")
w("newly reached rows naming G57535-02 on the cite line: %d"
  % sum(1 for r in newly if "G57535-02" in src_line(r)))

txt = "\n".join(out) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
print("wrote %s (%d B, %d plural sites)" % (OUT, len(txt.encode("utf-8")), len(plural)))
