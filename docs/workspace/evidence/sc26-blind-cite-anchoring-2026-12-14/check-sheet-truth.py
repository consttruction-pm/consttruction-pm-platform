#!/usr/bin/env python3
"""SC-26: the sheet's own text, read out for every phrase this unit's prose quotes or deleted.

`check-quote-presence.py` measures the whole Help-facing quotation population and exits non-zero on a fabrication.
That is the gate. This script is the narrower witness that belongs beside a correction: it names the seventeen phrases
the unit either put into a comment, took out of one, or shortened, and asks the corpus twice — is the deleted phrase
printed anywhere, and is the replacement phrase printed where the comment now says it is?

The pair matters because of `Corpus.occurrences`, which returns an empty list for any needle whose normalised form is
shorter than 25 characters. For those needles "no occurrences" and "not printed" are different statements, and a
witness that conflates them can prove a fabrication out of its own measurement limit. So this script searches the
normalised corpus text directly (`hits`) and reports the normalised length next to each result, and it checks the
page the comment claims against the footer of the line the phrase was found on (`expected`).

Rows are read as: DELETED — wording committed before this unit that the sheet never prints, which is what makes it a
fabricated attribution rather than a paraphrase. QUOTED — the sheet's wording the corrected comments now carry, with
the printed page and corpus band the comment states. TRUNCATED — a phrase the sheet does print, but which the old
comment quoted down to a bare fragment beside `p.25` with no band; it is listed because the fix restored the printed
clause rather than deleting a claim.

Exit code: 1 if any expectation fails, 0 if every deleted phrase is unprinted and every quoted phrase prints on the
page its comment cites.

Usage: py -3 check-sheet-truth.py [root]
"""
import bisect
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else
                       r"C:\Users\SAAM FF\Documents\GitHub\cubi-line2-sc26")
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("enumerate_cites3_sc26truth", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
corpus = ck.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))


def hits(phrase):
    """Every (corpus line, printed page) the normalised phrase occurs on, with no minimum length."""
    needle = ck.norm(phrase)
    out, i = [], corpus.joined.find(needle)
    while i >= 0 and len(out) < 12:
        lineno = corpus.ln_of[bisect.bisect_right(corpus.offs, i) - 1]
        pg = corpus.page_of_line(lineno)
        out.append((lineno, pg[0] if pg else None))
        i = corpus.joined.find(needle, i + len(needle))
    return out, len(needle)


# (expectation, phrase, printed page the comment cites or None, corpus band the comment cites or None)
CASES = [
    ("DELETED", "About reflection projects", None, None),
    ("DELETED", "Merge with source project", None, None),
    ("DELETED", "is linked to the source project", None, None),
    ("DELETED", "copies changes from the reflection project into the source project", None, None),
    ("DELETED", "Review the merge log to see which activities were not merged", None, None),
    ("TRUNCATED", "the merge process failed", 25, (15694, 15695)),
    ("QUOTED", "Creating and Using Reflections", 19, None),
    ("QUOTED", "A reflection is a copy of a project", 19, (15355, 15355)),
    ("QUOTED", "contains a link to the source project", 19, (15357, 15357)),
    ("QUOTED", "merge selected changes into the source project", 21, (15462, 15462)),
    ("QUOTED", "creating the prmReflectionMerge.log file", 25, (15694, 15695)),
    ("QUOTED", "notifying of log file's location", 25, (15694, 15695)),
    ("QUOTED", "a message that the merge process failed", 25, (15694, 15695)),
    ("QUOTED", "The Activity ID appears as a band", 113, (33851, 33852)),
    ("QUOTED", "Shows all changes made to the project by table", 113, (33849, 33849)),
    ("QUOTED", "Create a Reflection", 19, None),
    ("QUOTED", "Merging a Reflection with the Source project", 21, None),
]

bad = []
print("corpus %s | lines %d" % ("docs/reference/help/engineering-v26/pages.txt", len(corpus.lines)))
print()
for want, phrase, page, band in CASES:
    found, nlen = hits(phrase)
    guard = "under occurrences()' 25-char guard" if nlen < 25 else "reachable by occurrences()"
    if want == "DELETED":
        ok = not found
        print("%-9s norm %3d %-64r -> %s  [%s]"
              % (want, nlen, phrase[:62], found if found else "not printed", guard))
    else:
        pages = {p for _, p in found}
        lines = sorted(l for l, _ in found)
        ok = bool(found) and (page in pages)
        if ok and band:
            ok = all(band[0] <= l <= band[1] for l in lines) or any(band[0] <= l <= band[1] for l in lines)
        print("%-9s norm %3d %-64r -> lines %s pages %s  cited p.%s%s  [%s]"
              % (want, nlen, phrase[:62], lines[:6], sorted(x for x in pages if x), page,
                 "" if not band else ", corpus %d-%d" % band, guard))
    if not ok:
        bad.append((want, phrase))
print()
print("cases %d | failures %d" % (len(CASES), len(bad)))
for want, phrase in bad:
    print("  FAIL %s %r" % (want, phrase[:70]))
print("guard-sensitive needles (norm < 25, where occurrences() cannot answer): %d"
      % sum(1 for _, p, _, _ in CASES if len(ck.norm(p)) < 25))
sys.exit(1 if bad else 0)
