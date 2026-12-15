"""SC-27 measurement: of the 19 plural citations, how many sit where a reader can see them?

SC-25's audit separates blind cites by *where* the notation lives, because the fix differs: a page number in a
comment is corrected by writing the sentence the sheet prints, while a page number inside an executable string
literal is product-visible text and cannot be edited without changing behaviour. The same split is measured here
for the newly visible plural population, mechanically: the cite position is compared against the double-quoted
spans of its own line, and a line with no quote is read against its comment marker.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "cite_pp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "enumerate-cites-pp.py"))
pp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pp)

ck = pp.load_checker()
root = os.path.abspath(sys.argv[1])
corpus = ck.Corpus(pp.DEFAULT_CORPUS)
_, rows0, _ = pp.census(ck, corpus, root, False)
_, rows1, _ = pp.census(ck, corpus, root, True)
k0 = {pp.key(r) for r in rows0}
added = [r for r in rows1 if pp.key(r) not in k0]

DQ = re.compile(r'"([^"\n]*)"')
MARK = ck.MARKER
cls = {}
for r in sorted(added, key=lambda r: (r["rel"], r["line"])):
    line = ck.read_text(os.path.join(root, r["rel"].replace("/", os.sep))).split("\n")[r["line"] - 1]
    m = pp.CITE_PP.search(line)
    inside = [d.span(1) for d in DQ.finditer(line) if d.start(1) <= m.start() < d.end(1)]
    if inside:
        kind = "inside-a-quoted-string"
    elif MARK.search(line):
        kind = "comment-line"
    elif "/*" in line or "*" == line.strip()[:1] or "//" in line:
        kind = "comment-block-or-inline"
    else:
        kind = "bare-code-line"
    cls[kind] = cls.get(kind, 0) + 1
    print("  %-52s:%-5d %-28s %s" % (r["rel"], r["line"], kind, line.strip()[:78]))
print("\nsplit of the 19 newly visible plural citations:", cls)
print("sum:", sum(cls.values()))
