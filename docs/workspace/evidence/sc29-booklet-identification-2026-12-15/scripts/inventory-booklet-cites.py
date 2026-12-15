"""Who cites which booklet, measured with the checker's own selection and its own rows.

SC-28 left one row NOT-IN-CORPUS because the line names a *different* Oracle document (`G57530-01 §5 pp.43-51`), and it
listed 38 plural cites written in the singular range form of which 14 name a page the 61-page scenario booklet cannot
contain. Both populations are booklet questions, so both are measured here from one run:

1. the shipped rule's rows are re-taken on this tree (509 rows expected — the self-check that the same selection is
   being read), and each row's own line text is scanned for `G#####-##` ids;
2. the id -> corpus mapping is derived from each corpus's bytes, not from prose: the id printed inside its pages.txt;
3. every cited page is resolved twice over against the named document — as a footer page (does some `Page N of M`
   series reach it?) and as a PDF position (does the sheet have that many `\\f` chunks?) — which is the distinction the
   administration guide needs, since it prints no footer above 25 but carries 85 chunks;
4. for the singular-range rows, the engineering sheet's own series decide whether the range names exactly one booklet.

Controls: a planted unregistered id and a planted page past both readings must be classified, or the classifier is a
comparator that always says yes.

Usage: py -3 inventory-booklet-cites.py <worktree-root> <out.txt>
"""
import collections
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1])
OUT = sys.argv[2]
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
HELP = os.path.join(ROOT, "docs", "reference", "help")
GID = re.compile(r"\bG\d{5}-\d{2}\b")
FOOT = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b")
o = []
w = o.append


def read(path):
    return open(path, "rb").read().replace(b"\r\n", b"\n").decode("utf-8", "replace")


# ---------- 1. the booklet register, derived from each corpus's own text ----------
class Sheet:
    def __init__(self, slug, path):
        self.slug = slug
        text = read(path)
        self.lines = text.split("\n")
        self.chunks = text.count("\f") + (0 if text.endswith("\f") else 1)
        self.ids = sorted({m.group(0) for m in GID.finditer(text)})
        self.series = {}
        for i, l in enumerate(self.lines, 1):
            m = FOOT.search(l)
            if m:
                n, tot = int(m.group(1)), int(m.group(2))
                s = self.series.setdefault(tot, set())
                s.add(n)

    def footer_reaches(self, page):
        return sorted(t for t, pages in self.series.items() if page in pages)

    def footer_max(self):
        return max((max(p) for p in self.series.values()), default=0)

    def as_pdf_position(self, page):
        return 1 <= page <= self.chunks


SHEETS = {}
for d in sorted(os.listdir(HELP)):
    p = os.path.join(HELP, d, "pages.txt")
    if os.path.isfile(p):
        SHEETS[d] = Sheet(d, p)

ID2SLUG = collections.defaultdict(list)
for s in SHEETS.values():
    for i in s.ids:
        ID2SLUG[i].append(s.slug)

w("booklet register derived from corpus bytes")
for s in sorted(SHEETS.values(), key=lambda x: x.slug):
    w("  %-24s ids in text %-12s | footer series %s" % (s.slug, ",".join(s.ids) or "-",
                                                        sorted(s.series) or "-"))
    w("  %-24s max footer page %3d | \\f chunks %4d | lines %d" % ("", s.footer_max(), s.chunks, len(s.lines)))
w("id -> slug: %s" % dict(ID2SLUG))
dupes = {i: v for i, v in ID2SLUG.items() if len(v) > 1}
w("ids naming more than one corpus: %s" % (dupes or "none"))
w("")

# ---------- 2. the shipped rule's rows on this tree ----------
spec = importlib.util.spec_from_file_location("cks", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
ENG = os.path.join(HELP, "engineering-v26", "pages.txt")
corpus = ck.Corpus(ENG)
files, rows, skipped = ck.scan(corpus, ROOT, "v3")
w("shipped rule: %d files | %d rows | %d skipped mentions" % (len(files), len(rows), skipped))

lines_cache = {}


def line_of(rel, ln):
    if rel not in lines_cache:
        lines_cache[rel] = read(os.path.join(ROOT, rel.replace("/", os.sep))).split("\n")
    return lines_cache[rel][ln - 1] if 0 <= ln - 1 < len(lines_cache[rel]) else ""


def resolve(sheet, page, page_to):
    """Two readings of a bare page number in one document: a printed footer, or a position in the PDF."""
    series = [set(sheet.footer_reaches(x)) for x in (page, page_to) if x]
    both = set(series[0]) if series else set()
    for s in series[1:]:
        both &= s
    if both:
        return "footer", sorted(both)
    if sheet.as_pdf_position(page) and sheet.as_pdf_position(page_to):
        return "pdf-position", []
    return "unresolvable", []


named = {"eng": 0, "cross": 0, "none": 0}
cross_rows = []
for r in rows:
    ids = [m.group(0) for m in GID.finditer(line_of(r["rel"], r["line"]))]
    r["ids"] = sorted(set(ids))
    if not ids:
        named["none"] += 1
        continue
    others = [i for i in r["ids"] if ID2SLUG.get(i, []) and ID2SLUG[i] != ["engineering-v26"]]
    if others:
        named["cross"] += 1
        slug = ID2SLUG[others[0]][0]
        how, ser = resolve(SHEETS[slug], r["cited"], r["cited_to"])
        cross_rows.append((r, others[0], slug, how, ser))
    else:
        named["eng"] += 1

w("rows by the document their own line names: engineering-named %d | cross-document %d | no id on the line %d"
  % (named["eng"], named["cross"], named["none"]))
w("")
w("=== cross-document rows, read against the document they name (%d)" % len(cross_rows))
by = collections.Counter((rel, slug, how) for rel, slug, how in
                         ((r["rel"], slug, how) for r, gid, slug, how, ser in cross_rows))
for (f, slug, how), n in sorted(by.items()):
    w("  %-52s %-22s %-12s %d rows" % (f, slug, how, n))
w("")
for r, gid, slug, how, ser in sorted(cross_rows, key=lambda x: (x[2], x[0]["rel"], x[0]["line"])):
    w("  %-50s:%-6d p.%s-%s %s | names %s -> %s | %s%s | verdict-under-shipped-rule %s"
      % (r["rel"], r["line"], r["cited"], r["cited_to"] if r["cited_to"] != r["cited"] else "",
         "pp" if r["cited_to"] != r["cited"] else "p", gid, slug, how,
         ("series %s" % ser) if ser else ("chunks<=%d" % SHEETS[slug].chunks if how == "pdf-position" else ""),
         r["kind"]))
w("")

# ---------- 3. the singular-range population and which booklet it names ----------
ranges = [r for r in rows if r["cited_to"] and r["cited_to"] != r["cited"]]
code = [r for r in ranges if not r["rel"].endswith(".md")]
eng = SHEETS["engineering-v26"]
w("=== rows citing a range (shipped rule): %d total, %d in code" % (len(ranges), len(code)))
uniq = amb = none = 0
amb_detail = collections.Counter()
for r in code:
    lo = [t for t, pages in eng.series.items() if r["cited"] in pages and r["cited_to"] in pages]
    if len(lo) == 1:
        uniq += 1
    elif len(lo) > 1:
        amb += 1
        amb_detail[(r["cited"], r["cited_to"], tuple(lo))] += 1
    else:
        none += 1
w("ranges that name exactly one engineering booklet by their page pair: %d | more than one: %d | neither: %d"
  % (uniq, amb, none))
for (a, b, ser), n in sorted(amb_detail.items(), key=lambda x: -x[1])[:10]:
    w("   p.%d-%d -> candidate series %s  (%d rows)" % (a, b, list(ser), n))
w("ranges whose only candidate is the 187-page region: %d"
  % len([r for r in code if [t for t, p in eng.series.items() if r["cited"] in p and r["cited_to"] in p] == [187]]))
w("rows whose cited page exceeds the 61-page booklet: %d" % len([r for r in code if r["cited"] > 61]))
w("")

# ---------- 4. controls ----------
w("=== controls")
fake = Sheet.__new__(Sheet)
w("  unregistered id G99999-99 known to the register: %s (must be False)" % ("G99999-99" in ID2SLUG))
probe = [(gid, page, expect) for gid, page, expect in [
    ("G57530-01", 43, "pdf-position"), ("G57530-01", 7, "footer"), ("G57530-01", 900, "unresolvable"),
    ("G57535-02", 112, "footer"), ("G57535-02", 815, "pdf-position"), ("G57535-02", 9000, "unresolvable"),
    ("G57536-01", 30, "footer"), ("G57536-01", 40, "pdf-position")]]
ctrl_fail = []
for gid, page, expect in probe:
    slug = ID2SLUG.get(gid, [None])[0]
    got, ser = resolve(SHEETS[slug], page, page)
    ok = got == expect
    w("  %-12s p.%-5d -> %-13s %s (expect %s, series %s)" % (gid, page, got, "ok" if ok else "MISMATCH", expect, ser))
    if not ok:
        ctrl_fail.append((gid, page, got, expect))
w("  mapping is not vacuous: administration ids never resolve to engineering: %s"
  % (ID2SLUG["G57530-01"] != ID2SLUG["G57535-02"]))
w("")
w("VERDICT %s" % ("PASS" if not ctrl_fail and len(rows) == 509 else
                  "CHECK | rows=%d (509 expected) | ctrl_fail=%s" % (len(rows), ctrl_fail)))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt[-1500:])
print("written", OUT)
