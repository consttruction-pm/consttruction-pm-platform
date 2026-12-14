"""SC-27 measurement: what each of the 19 newly visible plural citations actually points at.

Adding a notation to a judge rule is only half of a rule change. The other half is whether the rows it produces
mean what the tally says they mean, because a citation to *another* document looks identical to an unsupported
citation to this one: `NOT-IN-CORPUS` reads as "the sheet never printed this", and for a line that names
G57530-01 that reading would be wrong.

So for every row the plural rule adds, this prints the source line with the document ids it names, the booklet
size hint it carries (the sheet's own footer form is `p.N of 61`), and the verdict the checker gives. It is the
list the register entry is written from, not a summary of it.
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
DOC = re.compile(r"\bG\d{5}-\d{2}\b")
SIZE = re.compile(r"\bof\s+(\d{1,3})\b")

_, rows0, _ = pp.census(ck, corpus, root, False)
_, rows1, _ = pp.census(ck, corpus, root, True)
k0 = {pp.key(r) for r in rows0}
added = [r for r in rows1 if pp.key(r) not in k0]
print("rows added by the plural rule: %d" % len(added))

other_doc = []
for r in sorted(added, key=lambda r: (r["rel"], r["line"])):
    text = ck.read_text(os.path.join(root, r["rel"].replace("/", os.sep))).split("\n")
    line = text[r["line"] - 1].strip()
    docs = sorted(set(DOC.findall(line)))
    sizes = sorted(set(SIZE.findall(line)))
    if docs and "G57535-02" not in docs:
        other_doc.append((r["rel"], r["line"], ",".join(docs)))
    print("  %-52s:%-5d pp.%d-%d  %-13s docs=%-12s of=%-5s | %s"
          % (r["rel"], r["line"], r["cited"], r["cited_to"], r["kind"],
             "/".join(docs) or "-", "/".join(sizes) or "-", line[:96]))

print("\nranges claimed:", sorted({"pp.%d-%d" % (r["cited"], r["cited_to"]) for r in added}))
print("lines naming a document other than the Engineering scenario sheet (G57535-02): %d" % len(other_doc))
for rel, ln, docs in other_doc:
    print("   %s:%d  %s" % (rel, ln, docs))
print("so the blind backlog grows by %d real Engineering sites and %d cross-document lines"
      % (len(added) - len(other_doc), len(other_doc)))
