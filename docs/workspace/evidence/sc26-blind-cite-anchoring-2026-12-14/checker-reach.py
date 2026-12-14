#!/usr/bin/env python3
"""SC-26: what the committed checker itself says about the six sites, and why none of them convicts.

`check-quote-presence.py` asserts that the sheet does not print these quotations. This script answers the other half of
the finding — that the gate a reviewer trusts cannot see it. It runs SC-22's committed checker over a tree and prints
every census row at or near the six corrected sites, then feeds each quoted string through the checker's own `QUOTE`
pattern and `occurrences()` and prints the raw and normalised lengths beside the verdict.

Read off the base tree, one of the six sites is a census row in its own right: `scenario_repository.py:5`, and its
verdict is NOT-IN-CORPUS — a blind class that no gate turns red on, so a Help topic the sheet never prints can sit in
committed code for five units without any control noticing. `scenario_api.py:8` reports NO-QUOTE for the same claim
written in italics. The other quotations produce no row at their own line: the nearest cite is past the ±2-line pairing
window (`scenario_repository.py:8`, `:13`, `:209`) or the string is under the 25-character floor
(`scenario_merge.py:505`, `:34`).

Only `scenario_merge.py:34` and `apps/web/src/scenario-difference-report.ts:62` fall in the two actionable blind classes
SC-25's classifier names — QUOTE-BELOW-FLOOR and QUOTE-PARITY — and this unit clears both of them to zero; see
`classify-blind-cites-base.out` and `classify-blind-cites.out`.

Usage: py -3 checker-reach.py [root]        (default: the SC-26 base tree)
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", newline="\n")

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                       else r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc26-base")
CK = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("enumerate_cites3_sc26reach", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
corpus = ck.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))
files, rows, skipped = ck.scan(corpus, ROOT, "v3")

NEED = {
    "src/construction_pm/scenario_repository.py": (4, 5, 6, 7, 8, 9, 12, 13, 14, 15, 208, 209, 210, 211, 212),
    "src/construction_pm/scenario_api.py": (5, 6, 7, 8, 9, 10),
    "src/construction_pm/scenario_merge.py": (31, 32, 33, 34, 35, 36, 505, 506, 507),
    "apps/web/src/scenario-difference-report.ts": (60, 61, 62, 63, 64),
}
PHRASES = ("About reflection projects", "Merge with source project", "is linked to the source project",
           "copies changes from the reflection project into the source project",
           "Review the merge log to see which activities were not merged", "review the merge log",
           "the merge process failed")

print("root %s" % ROOT)
print("=== census rows at or near the six sites SC-26 corrected")
for r in rows:
    if r["rel"] in NEED and r["line"] in NEED[r["rel"]]:
        rng = "" if r["cited"] == r["cited_to"] else "-%d" % r["cited_to"]
        print("  %s:%d p.%s%s %-14s quote=%r" % (r["rel"], r["line"], r["cited"], rng, r["kind"],
                                                 (r.get("phrase") or "")[:44]))
for rel in sorted(NEED):
    have = {r["line"] for r in rows if r["rel"] == rel and r["line"] in NEED[rel]}
    print("  no row at any of %s: %s" % (rel, [n for n in NEED[rel] if n not in have] or "none (all listed above)"))
print("=== the checker's own regexes applied to each quoted string")
for q in PHRASES:
    m = ck.QUOTE.search("x \"%s\" y" % q)
    occ = corpus.occurrences(q)
    print("  raw %2d norm %2d | ck.QUOTE matches: %-5s | occurrences(): %-12s | in corpus text: %s"
          % (len(q), len(ck.norm(q)), bool(m), "hits" if occ else "[]",
             "yes" if ck.norm(q) in corpus.joined else "not printed"))
print("total cites in this tree: %d | files %d | skipped code-span mentions %d" % (len(rows), len(files), skipped))
