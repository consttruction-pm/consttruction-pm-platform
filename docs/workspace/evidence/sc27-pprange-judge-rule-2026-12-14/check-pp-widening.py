"""SC-27 gate: the plural rule adds the citations it names and changes nothing else, and it can still fail.

A judge rule that only ever adds rows proves nothing about correctness, and a comparator that reports "no existing
row moved" could report that because it never read a verdict. So this gate has three parts, each with its own
control, and it exits non-zero if any claim comes out wrong.

1. strict-superset proof at the pattern level: over a list of cite spellings, every position the committed `CITE`
   matches, `CITE_PP` matches with the same span and the same groups, and `pp.24-25` is matched by the new pattern
   only. A rule that re-wrote a `p.` row while adding a plural row would be caught here, before any file is walked.
2. tree measurement: run both rules over the same checkout and the same corpus, and require that the added rows are
   exactly the plural mentions an independent enumeration finds (`measure` below re-walks the same file list with a
   third pattern), that no row is dropped, and that no row the committed rule already reached changes verdict.
3. planted fixture: a page-true sentence cited with a range that contains its printed page (must agree), the same
   sentence cited with a range that excludes it (must be convicted), a singular citation (same verdict under both
   rules), and a plural mention inside a markdown code span (must stay a mention, not a citation).

Usage: py -3 check-pp-widening.py <worktree-root> [--probe dir]
"""
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("cite_pp", os.path.join(HERE, "enumerate-cites-pp.py"))
pp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pp)

ck = pp.load_checker()
SPELLINGS = [
    ("see p.24 for the merge notice", "singular"),
    ("Help pp.24-25 states both shapes", "plural range"),
    ("Help pp.24-pp.25 states both shapes", "plural both sides"),
    ("pages 281-284 of the other booklet", "spelled-out plural, not claimed"),
    ("up.20 is not a cite", "word tail, must not match"),
    ("the file pages.txt has no cite", "extension, must not match"),
    ("p. 7 alone", "spaced singular"),
]

fails = []


def want(cond, label, detail=""):
    print("%-58s %s %s" % (label, "PASS" if cond else "FAIL", detail))
    if not cond:
        fails.append(label)


# --- 1. the pattern is a strict superset, measured spelling by spelling -------------------------------
print("=== control 1: strict superset over spelled forms ===")
superset, only_new, same_groups = True, [], True
for text, note in SPELLINGS:
    b = [(m.start(), m.end(), m.group(1), m.group(2)) for m in ck.CITE.finditer(text)]
    n = [(m.start(), m.end(), m.group(1), m.group(2)) for m in pp.CITE_PP.finditer(text)]
    if any(x not in n for x in b):
        superset = False
    if "pp." in text and not n:
        same_groups = False
    if n and not b:
        only_new.append(text)
    print("  %-40s committed %d | plural %d | %s" % (text[:40], len(b), len(n), note))
want(superset, "every committed match is still matched identically")
want(same_groups, "every pp. spelling is matched by the plural rule")
want(only_new and all("pp." in t for t in only_new), "the newly matched spellings are exactly the plural ones",
     str(only_new))
want(not any(m for m in pp.CITE_PP.finditer("up.20 is not a cite")), "a word ending in p is not read as a cite")
want(not any(m for m in pp.CITE_PP.finditer("the file pages.txt has no cite")), "pages.txt is not read as a cite")

# --- 2. the tree: 19 added, 0 dropped, 0 re-verdicted, and an independent count of the same 19 --------
print("\n=== tree measurement: committed rule vs plural rule ===")
root = os.path.abspath(sys.argv[1])
corpus_path = pp.DEFAULT_CORPUS
if "--corpus" in sys.argv:
    corpus_path = sys.argv[sys.argv.index("--corpus") + 1]
corpus = ck.Corpus(corpus_path)
f0, rows0, skip0 = pp.census(ck, corpus, root, False)
f1, rows1, skip1 = pp.census(ck, corpus, root, True)
added, dropped, moved = pp.diff(rows0, rows1)
print("committed %d files | %d rows | %d skipped" % (len(f0), len(rows0), skip0))
print("plural    %d files | %d rows | %d skipped" % (len(f1), len(rows1), skip1))
want(len(f0) == len(f1) == 34, "the walked surface is the census population", "%d/%d files" % (len(f0), len(f1)))
want(not dropped, "no citation the committed rule reached is lost", str(dropped[:3]))
want(not moved, "no verdict of the 509 existing rows moves", str(moved[:3]))

# Independent enumeration: the same file list, a plural-only pattern, the code-span skip applied by hand.
PLURAL_ONLY = re.compile(r"\bpp\.\s?(\d{1,3})(?:\s?-\s?(?:pp\.\s?)?(\d{1,3}))?\b")
indep = []
for path in f1:
    rel = os.path.relpath(path, root).replace(chr(92), "/")
    text = ck.read_text(path)
    for idx, line in enumerate(text.split("\n"), 1):
        for m in PLURAL_ONLY.finditer(line):
            if rel.endswith(".md") and ck.in_code_span(line, m.start()):
                continue
            indep.append((rel, idx, int(m.group(1)), int(m.group(2) or m.group(1))))
added_keys = sorted((r["rel"], r["line"], r["cited"], r["cited_to"]) for r in added)
indep = sorted(indep)
want(len(indep) == len(added_keys), "the rows the new rule adds equal the plural mentions found independently",
     "independent %d | rows %d" % (len(indep), len(added_keys)))
want(indep == added_keys, "and they are the same positions, per file and line",
     str(sorted(set(indep) ^ set(added_keys))[:4]))
files_new = sorted({r["rel"] for r in added})
print("added rows land in %d files: %s" % (len(files_new), ", ".join(os.path.basename(f) for f in files_new)))

# --- 3. the fixture: the widened rule must be able to agree, convict, leave alone, and skip -----------
print("\n=== planted fixture: can the plural rule judge the form it now sees? ===")
probe = sys.argv[sys.argv.index("--probe") + 1] if "--probe" in sys.argv else \
    os.path.join(os.environ.get("LOCALAPPDATA", HERE), "cubi-gates", "sc27-build", "widening-probe")
if os.path.isdir(probe):
    shutil.rmtree(probe)


def pick_sentence():
    """A corpus line printed on exactly one page, so a range either contains the truth or excludes it."""
    for i, line in enumerate(corpus.lines, 1):
        s = line.strip()
        if not (60 <= len(s) <= 180) or '"' in s or "“" in s:
            continue
        occ = corpus.occurrences(s)
        pages = {o[1] for o in occ if o[1]}
        if len(occ) == 1 and len(pages) == 1 and 5 <= occ[0][1] <= 150:
            return s, occ[0][1], i
    return None, None, None


phrase, page, cl = pick_sentence()
if phrase is None:
    print("ABORT no single-page corpus sentence found - the fixture would prove nothing")
    sys.exit(1)
true_lo, true_hi = page, page + 1
false_lo, false_hi = page + 40, page + 41
print("sentence: corpus line %d, printed on p.%d" % (cl, page))
print("  cited as pp.%d-%d (contains the truth) and pp.%d-%d (excludes it)" % (true_lo, true_hi, false_lo, false_hi))

body = []
for i in range(20):  # the committed checker aborts below 20 selected files, so the fixture carries its own surface
    body.append('"""scenario control %d cites p.%d of the same booklet."""\n# see "%%s" which prints on p.%%d\n\n'
                % (i, true_lo))
fixtures = {
    "src/construction_pm/scenario-pp-agree.py":
        '"""plural cite whose range contains the printed page."""\n'
        '// Help pp.%d-%d states: "%s"\n' % (true_lo, true_hi, phrase),
    "src/construction_pm/scenario-pp-convict.py":
        '"""plural cite whose range excludes the printed page."""\n'
        '// Help pp.%d-%d states: "%s"\n' % (false_lo, false_hi, phrase),
    "src/construction_pm/scenario-pp-singular.py":
        '"""singular cite, unchanged by this unit."""\n'
        '// Help p.%d states: "%s"\n' % (page, phrase),
    "src/construction_pm/scenario-pp-codespan.md":
        '# a plural mention inside a code span\n\nthe log tabulates `pp.%d-%d` as a string, not a citation\n'
        % (true_lo, true_hi),
}
for rel in fixtures:
    d = os.path.join(probe, *rel.split("/")[:-1])
    os.makedirs(d, exist_ok=True)
    open(os.path.join(probe, rel), "w", encoding="utf-8").write(fixtures[rel])
for i in range(20):
    rel = "src/construction_pm/scenario-ctl-%02d.py" % i
    d = os.path.join(probe, *rel.split("/")[:-1])
    os.makedirs(d, exist_ok=True)
    open(os.path.join(probe, rel), "w", encoding="utf-8").write(body[i] % (phrase, page))

fA, rowsA, skipA = pp.census(ck, corpus, probe, False)
fB, rowsB, skipB = pp.census(ck, corpus, probe, True)
byfile = {}
for r in rowsB:
    byfile.setdefault(os.path.basename(r["rel"]), []).append(r)
for f in sorted(byfile):
    print("  %-32s rows under the plural rule: %s"
          % (f, [(x["kind"], "pp.%d-%d" % (x["cited"], x["cited_to"])) for x in byfile[f]]))
commA = {os.path.basename(r["rel"]) for r in rowsA}
want(not commA.intersection({"scenario-pp-agree.py", "scenario-pp-convict.py"}),
     "the committed rule sees neither planted plural cite", str(sorted(commA)))
agree = byfile.get("scenario-pp-agree.py", [])
convict = byfile.get("scenario-pp-convict.py", [])
want(len(agree) == 1 and agree[0]["kind"] in ("AGREE", "ANCHOR-AGREE"),
     "a plural cite whose range contains the truth agrees", str([(a["kind"]) for a in agree]))
want(len(convict) == 1 and convict[0]["kind"] in ("DISAGREE", "ANCHOR-DISAGREE"),
     "a plural cite whose range excludes the truth is convicted", str([(a["kind"]) for a in convict]))
singA = [r for r in rowsA if os.path.basename(r["rel"]) == "scenario-pp-singular.py"]
singB = [r for r in rowsB if os.path.basename(r["rel"]) == "scenario-pp-singular.py"]
want([r["kind"] for r in singA] and [r["kind"] for r in singA] == [r["kind"] for r in singB],
     "the singular citation keeps its verdict under both rules",
     "%s -> %s" % ([r["kind"] for r in singA], [r["kind"] for r in singB]))
want(not any(os.path.basename(r["rel"]) == "scenario-pp-codespan.md" for r in rowsB),
     "a plural mention inside a code span stays a mention")
want(skipB > skipA, "and it is counted where it belongs: the skipped-mention tally",
     "%d -> %d" % (skipA, skipB))

print("\nfixture rows: committed %d | plural %d | skipped %d -> %d" % (len(rowsA), len(rowsB), skipA, skipB))
print("FAILURES:", fails or "none")
sys.exit(1 if fails else 0)
