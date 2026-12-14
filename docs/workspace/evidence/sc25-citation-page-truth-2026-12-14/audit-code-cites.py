#!/usr/bin/env python3
"""SC-25 sweep: every page claim the scenario code makes, and what the sheet prints.

Three passes, all derived from the tree so the script can be run against any checkout and re-run later:

1. Cites the checker can already see. Runs SC-22's committed checker (v3) over the tree and prints every row in
   a code file (`.py`, `.ts`, `.mjs`) whose verdict is a conviction (DISAGREE, ANCHOR-DISAGREE, ANCHOR-OUTSIDE,
   AMBIGUOUS). These sites are guarded today.

2. Page claims the checker cannot see. A comment that *names* a Help sentence in its own words, without quoting
   it, pairs with nothing: the checker reads the page token, finds no phrase, and the row lands in NO-QUOTE or
   NOT-IN-CORPUS, where a wrong page is invisible. Each site below is (file, a marker inside the comment, which
   occurrence, the Help sentence the comment is talking about). Each marker is a fragment that survives the SC-25
   rewording, so the same table runs against the base tree (where it reports the drift) and the patched one (where it
   reports OK), and the two outputs differ only in what the tree says. The script reads the page the comment cites from
   the comment's own bytes, reads the page the sentence prints from the sheet's `Page N of M` footers, and prints
   OK / DRIFT / UNANCHORED. A site is UNANCHORED when the comment cites a page without naming the corpus band it
   measured, which is what makes the claim unrepeatable; it is ANCHOR-MISMATCH when the band it does name lands
   on a different page than its own cite.

3. Quoted wording inside code, found without a table. Where a code line carries a real quotation of at least 20
   characters, the quotation is looked up in the corpus and paired with the last cite that precedes it on that same
   line. A paraphrase resolves to no corpus sentence and is counted, not judged; a quotation that resolves and
   disagrees with its cite prints QUOTE-DRIFT. This pass needs no curation, so it also covers the operator-visible
   clause strings that pass 2's comments deliberately leave unanchored.

Usage: py -3 audit-code-cites.py [root]      (root defaults to this file's repository)
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
CHECKER = os.path.join(ROOT, "docs", "workspace", "evidence",
                       "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
CORPUS = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")

if not os.path.isfile(CHECKER):
    raise SystemExit("ABORT no committed checker under %s" % ROOT)
spec = importlib.util.spec_from_file_location("enumerate_cites3", CHECKER)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)

corpus = ck.Corpus(CORPUS)
files, rows, skipped = ck.scan(corpus, ROOT, "v3")
CODE = (".py", ".ts", ".tsx", ".mjs")
code_rows = [r for r in rows if r["rel"].endswith(CODE)]

print("root", ROOT)
print("scanned files %d | cites %d | code-file cites %d | prose cites %d | code-span mentions skipped %d"
      % (len(files), len(rows), len(code_rows), len(rows) - len(code_rows), skipped))
tally = ck.tally(rows)
print("tally: " + "  ".join("%s=%d" % (k, tally[k]) for k in sorted(tally)))
print("code-file tally: " + "  ".join("%s=%d" % (k, v) for k, v in sorted(ck.tally(code_rows).items())))
print()

print("=== 1. code-file cites the checker convicts today ===")
bad = [r for r in code_rows if r["kind"] in ("DISAGREE", "ANCHOR-DISAGREE", "ANCHOR-OUTSIDE", "AMBIGUOUS")]
for r in bad:
    print("%-15s %s:%d cites p.%d%s | %s | hits %s"
          % (r["kind"], r["rel"], r["line"], r["cited"],
             ("-" + str(r["cited_to"])) if r["cited_to"] != r["cited"] else "",
             ck.show(r["phrase"]), ", ".join("l%d:p%s/%s" % h for h in r["hits"][:4])))
print("convicting code rows: %d of %d code cites" % (len(bad), len(code_rows)))
print("blind cites (NO-QUOTE or NOT-IN-CORPUS in code files): %d"
      % sum(1 for r in code_rows if r["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS")))
print()

SITES = [
    ("src/construction_pm/scenario_merge.py", "is hidden unless the project carries", 0,
     "The selected project contains a source project field value, but it does not have a what-if", "SCENARIO_NOT_A_REFLECTION guard"),
    ("src/construction_pm/scenario_merge.py", "says a merge leaves to the user", 0,
     "What happens when there are duplicate records for resources", "grid line for a whole-record row"),
    ("src/construction_pm/scenario_merge.py", "hides them all", 0,
     "Scheduling related date fields are not shown in the preview", "rows that hide all their details"),
    ("src/construction_pm/scenario_merge.py", "deleting the source removes the link", 0,
     "What happens to the reflection when I delete the source project", "orphaned source link"),
    ("src/construction_pm/scenario_merge.py", 'EPS node" (p.24', 0,
     "disabled when you do not have access to create", "EPS-node create authority"),
    ("src/construction_pm/scenario_merge.py", "not resolved automatically by a merge", 0,
     "The resources will not be updated", "DUPLICATE_REASON message (operator-visible, carries no band)"),
    ("src/construction_pm/scenario_merge.py", "The source project has been checked out", 0,
     "The source project has been checked out", "checkout refusal"),
    ("src/construction_pm/scenario_merge.py", "Scheduling related date fields are not shown", 0,
     "Scheduling related date fields are not shown in the preview", "hidden date fields"),
    ("apps/web/src/scenario-merge-dialog.ts", "a whole-record row the user cannot mark", 0,
     "What happens when there are duplicate records for resources", "band box anchor"),
    ("src/construction_pm/scenario_api.py", "makes it a read-only field of the", 0,
     "displaying the name of the Project ID in the Source", "module docstring, Source Project column"),
    ("src/construction_pm/scenario_api.py", "register-wide Source Project read", 0,
     "displaying the name of the Project ID in the Source", "SCENARIO_SOURCE_LINKS_VERSION"),
    ("src/construction_pm/scenario_api.py", "p.24's create procedure", 0,
     "assigning it to the appropriate OBS", "OBS carried from the source"),
    ("src/construction_pm/scenario_api.py", "G57535-02 p.24's FAQ", 0,
     "displaying the name of the Project ID in the Source", "source_links docstring"),
    ("src/construction_pm/scenario_api.py", "deleting the source project", 0,
     "What happens to the reflection when I delete the source project", "orphaned link in source_links"),
    ("src/construction_pm/scenario_api.py", "a different statement from", 0,
     "displaying the name of the Project ID in the Source", "unlinked vs no answer"),
]

CITE = ck.CITE
ANCHOR = re.compile(r"\b(?:corpus(?:\s+lines?)?|at(?:\s+lines?)?)\s+\**(\d{4,5})(?:\s*[-\u2013\u2014]\s*\**(\d{4,5}))?\**")

print("=== 2. page claims in code the checker cannot see ===")
drift = unanchored = mismatch = ok = missing = 0
for rel, marker, idx, needle, what in SITES:
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        print("ABORT no file %s under %s" % (rel, ROOT))
        sys.exit(1)
    lines = ck.read_text(path).split(chr(10))
    hits = [i for i, t in enumerate(lines, 1) if marker in t]
    if len(hits) <= idx:
        print("NOT-FOUND   %s marker %r (occurrence %d of %d) | %s" % (rel, marker[:40], idx, len(hits), what))
        missing += 1
        continue
    ln = hits[idx]
    window = " ".join(lines[ln - 1:ln + 2])
    cites = [m for m in CITE.finditer(window)]
    if not cites:
        print("NO-CITE     %s:%d | %s" % (rel, ln, what))
        missing += 1
        continue
    cited = int(cites[0].group(1))
    band = None
    for m in ANCHOR.finditer(window):
        if m.start() >= cites[0].end():
            a = int(m.group(1))
            b = int(m.group(2)) if m.group(2) else a
            band = (a, b)
            break
    occ = corpus.occurrences(needle)
    pages = sorted({o[1] for o in occ if o[1]})
    if not occ:
        print("NO-SENTENCE %s:%d cites p.%d | %r is not printed in the corpus" % (rel, ln, cited, needle[:50]))
        missing += 1
        continue
    label = "%s:%d cites p.%-3s truth p.%-4s at %s" % (rel.split("/")[-1], ln, cited, ",".join(map(str, pages)),
                                                       ", ".join("l%d" % o[0] for o in occ[:2]))
    if cited not in pages:
        print("DRIFT        %s | %s" % (label, what))
        drift += 1
    elif band is None:
        print("UNANCHORED   %s | %s" % (label, what))
        unanchored += 1
    else:
        band_pages = sorted({corpus.page_of_line(n)[0] for n in band if corpus.page_of_line(n)})
        if band_pages and band_pages != [cited]:
            print("BAND-MISMATCH %s band %d-%d prints p.%s | %s"
                  % (label, band[0], band[1], ",".join(map(str, band_pages)), what))
            mismatch += 1
        else:
            print("OK           %s band %d-%d | %s" % (label, band[0], band[1], what))
            ok += 1

print()
print("sites: %d  ok=%d drift=%d unanchored=%d band-mismatch=%d not-found=%d"
      % (len(SITES), ok, drift, unanchored, mismatch, missing))
print()

QUOTED = re.compile('"([^"\\n]{20,220})"')
print("=== 3. quoted Help wording inside code, paired with the cite that precedes it on the line ===")
resolved = dropped = qdrift = 0
_cache = {}
for r in code_rows:
    if r["kind"] not in ("NO-QUOTE", "NOT-IN-CORPUS"):
        continue
    if r["rel"] not in _cache:
        _cache[r["rel"]] = ck.read_text(os.path.join(ROOT, r["rel"])).split(chr(10))
    line = _cache[r["rel"]][r["line"] - 1]
    cites = list(CITE.finditer(line))
    if not cites:
        continue
    for q in QUOTED.finditer(line):
        before = [ct for ct in cites if ct.end() <= q.start()]
        if not before:
            continue
        cited = int(max(before, key=lambda ct: ct.end()).group(1))
        occ = corpus.occurrences(q.group(1))
        if not occ:
            dropped += 1
            continue
        pages = sorted({o[1] for o in occ if o[1]})
        if not pages:
            dropped += 1
            continue
        resolved += 1
        if cited not in pages:
            qdrift += 1
            print("QUOTE-DRIFT   %s:%d cites p.%-3s truth p.%-4s | %r"
                  % (r["rel"], r["line"], cited, ",".join(map(str, pages)), q.group(1)[:70]))
print("quoted fragments that resolve in the corpus: %d | paraphrases with no corpus sentence: %d | drifting cites: %d"
      % (resolved, dropped, qdrift))
sys.exit(0)
