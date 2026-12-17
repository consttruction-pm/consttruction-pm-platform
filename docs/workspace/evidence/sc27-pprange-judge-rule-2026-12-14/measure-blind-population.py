"""SC-27 measurement: what the plural rule does to the blind code-cite backlog.

SC-26's entry closes with 268 code cites still blind after its anchoring pass. That figure was measured on the
SC-26 tree with the committed pattern, and a rule change is exactly the kind of event that moves it, so it is
re-measured here on this tree under both rules rather than carried over.

Blind, in this script's words and only these: a row in a code file (not `docs/audit/fix-log-scenario.md`) whose
verdict is NO-QUOTE or NOT-IN-CORPUS - the checker sees the citation and cannot reach wording in the sheet to pair
it with. Agreement rows, group rows and anchor rows are excluded because they were already answered.
"""
import os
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
BLIND = ("NO-QUOTE", "NOT-IN-CORPUS")

seen = {}
for plural in (False, True):
    files, rows, skipped = pp.census(ck, corpus, root, plural)
    code = [r for r in rows if not r["rel"].endswith(".md")]
    blind = [r for r in code if r["kind"] in BLIND]
    per = {}
    for r in blind:
        per[r["kind"]] = per.get(r["kind"], 0) + 1
    seen[plural] = {(r["rel"], r["line"], r["cited"], r["cited_to"]) for r in blind}
    print("%-9s files %d | all rows %d | code-file rows %d | blind %d %s"
          % ("plural" if plural else "committed", len(files), len(rows), len(code), len(blind), per))

added = sorted(seen[True] - seen[False])
gone = sorted(seen[False] - seen[True])
print("blind positions added by the plural form: %d across %d files" % (len(added), len({a[0] for a in added})))
for a in added:
    print("   %s:%d  pp.%d-%d" % a)
print("blind positions lost: %d %s" % (len(gone), gone[:3]))
sys.exit(0 if len(added) == 19 and not gone else 1)
