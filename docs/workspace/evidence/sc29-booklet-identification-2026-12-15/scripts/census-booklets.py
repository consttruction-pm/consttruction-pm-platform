"""Measure what each committed v26 corpus can actually answer about a page number.

The unit this feeds has to decide, for a citation that names an Oracle document id (`G57535-02`, `G57530-01`), which
sheet the page belongs to. That needs two things measured rather than remembered: (1) the id-to-folder mapping, taken
from the corpus's own bytes (PDF filename and the id printed in the extracted text), and (2) the footer series each
sheet prints — the set of `Page N of M` totals with the min/max N each one reaches, and whether that series is complete
(1..M all present) or a partial extraction. SC-28 measured the administration sheet as printing only booklets up to 25
pages, which is why a `pp.43-51` cite there cannot resolve; this census re-derives that from the file instead of
carrying the number forward.

Usage: py -3 census-booklets.py <worktree-root> <out.txt>
"""
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
HELP = os.path.join(ROOT, "docs", "reference", "help")
FOOT = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b")
GID = re.compile(r"\bG\d{5}-\d{2}\b")
EID = re.compile(r"\bE?PP?\d{5,6}[A-Za-z]*\b")

log = []


def w(s=""):
    log.append(s)
    print(s, flush=True)


w("booklet census | root %s" % ROOT)
slugs = sorted(d for d in os.listdir(HELP) if os.path.isdir(os.path.join(HELP, d)))
w("slugs: %d %s" % (len(slugs), slugs))
w("")

summary = {}
for slug in slugs:
    d = os.path.join(HELP, slug)
    pt = os.path.join(d, "pages.txt")
    pdfs = [f for f in os.listdir(d) if f.lower().endswith(".pdf")]
    if not os.path.isfile(pt):
        w("=== %-24s NO pages.txt (files: %s)" % (slug, sorted(os.listdir(d))))
        continue
    raw = open(pt, "rb").read()
    text = raw.replace(b"\r\n", b"\n").decode("utf-8", "replace")
    lines = text.split("\n")
    chunks = text.count("\f") + 1
    ids_in_text = sorted({m.group(0) for m in GID.finditer(text)})
    ids_in_pdfnames = sorted({g for f in pdfs for g in GID.findall(f)})
    series = {}
    for i, l in enumerate(lines, 1):
        m = FOOT.search(l)
        if m:
            n, tot = int(m.group(1)), int(m.group(2))
            s = series.setdefault(tot, {"count": 0, "pages": set(), "first": i, "last": i})
            s["count"] += 1
            s["pages"].add(n)
            s["last"] = i
    w("=== %s" % slug)
    w("    pdf: %s | pages.txt %d B | lines %d | \\f chunks %d | footers %d"
      % (", ".join(pdfs) or "none", len(raw), len(lines), chunks, sum(v["count"] for v in series.values())))
    w("    ids printed in text: %s | ids in pdf filename: %s" % (ids_in_text or "none", ids_in_pdfnames or "none"))
    rows = []
    for tot in sorted(series):
        s = series[tot]
        complete = set(range(1, tot + 1)) <= s["pages"]
        gaps = sorted(set(range(1, tot + 1)) - s["pages"])
        rows.append((tot, s))
        w("    of %3d : %3d footers, printed pages %d..%d, distinct %d, lines %d..%d, complete=%s%s"
          % (tot, s["count"], min(s["pages"]), max(s["pages"]), len(s["pages"]), s["first"], s["last"], complete,
             "" if complete else " | missing %s%s" % (gaps[:10], "…" if len(gaps) > 10 else "")))
    maxpage = max((max(v["pages"]) for v in series.values()), default=0)
    w("    largest printed page anywhere: %d | largest booklet: %s"
      % (maxpage, max(series) if series else "none"))
    summary[slug] = {"pdfs": pdfs, "ids_text": ids_in_text, "ids_filename": ids_in_pdfnames,
                     "series": {t: (min(v["pages"]), max(v["pages"]), v["count"]) for t, v in series.items()},
                     "maxpage": maxpage, "chunks": chunks, "lines": len(lines)}
    w("")

# --- the register's own claim, read out of the committed source register ---
reg = os.path.join(ROOT, "docs", "workspace", "reference", "v26-source-register.md")
w("=== v26-source-register.md")
if os.path.isfile(reg):
    t = open(reg, "rb").read().replace(b"\r\n", b"\n").decode("utf-8", "replace")
    hits = re.findall(r"(G\d{5}-\d{2})[^|\n]*\|([^|\n]*)\|\s*(\d{2,3})", t)
    w("    table rows naming a G-id and a page count: %d" % len(hits))
    for gid, title, pages in hits[:12]:
        w("      %s  %-58s %s pages" % (gid, title.strip()[:58], pages))
    pairs = sorted(set((g[0], int(g[2])) for g in hits))
    w("    distinct (id, page count): %s" % pairs)
else:
    w("    ABSENT — no committed register to cross-check the mapping against")

# --- the mapping the unit would ship, cross-checked two ways ---
w("")
w("=== mapping cross-check (register table vs corpus bytes)")
reg_pages = {g[0]: int(g[2]) for g in re.findall(r"(G\d{5}-\d{2})[^|\n]*\|([^|\n]*)\|\s*(\d{2,3})",
                                                 open(reg, encoding="utf-8", errors="replace").read())} \
    if os.path.isfile(reg) else {}
for gid, pg in sorted(reg_pages.items()):
    owners = [s for s, v in summary.items() if gid in v["ids_text"] or gid in v["ids_filename"]]
    agree = []
    for s in owners:
        sizes = set(summary[s]["series"]) | {summary[s]["maxpage"]}
        agree.append("%s:%s" % (s, "pdf-pages=%d in sizes%s" % (pg, "✓" if pg in sizes else "✗")))
    w("    %s | register says %d pages | named in corpora: %s | %s"
      % (gid, pg, owners or "NONE", "; ".join(agree) or "no corpus prints this id"))
txt = "\n".join(log) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print("written", OUT)
