"""Trace one cite's anchor decisions through the committed checker instead of guessing from the census.

The v3 -> v4 delta printed rows whose anchor could not be explained by reading the source by eye, so this prints
what the checker itself sees: the cites and anchors on the cite's line, on the line above, on the line below, and
what `anchor_for` answers for each of the three texts. Every value comes from the committed module.
"""
import importlib.util
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
ROOT = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(ROOT, os.pardir, os.pardir, os.pardir, os.pardir))
if len(sys.argv) > 1:
    ROOT = os.path.abspath(sys.argv[1])
MOD = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("cites3", MOD)
c3 = importlib.util.module_from_spec(spec)
sys.argv = [MOD]
spec.loader.exec_module(c3)
PAT = (c3.ANCHOR, c3.ANCHOR_MD)

TARGETS = [
    ("docs/audit/fix-log-scenario.md", 453, 24),
    ("docs/audit/fix-log-scenario.md", 459, 24),
    ("docs/audit/fix-log-scenario.md", 968, 25),
    ("docs/audit/fix-log-scenario.md", 1008, 25),
    ("docs/audit/fix-log-scenario.md", 1307, 22),
    ("docs/audit/fix-log-scenario.md", 1082, 24),
    ("tests/test_scenario_http_routes.py", 626, 22),
    ("apps/web/src/scenario-merge-dialog.ts", 384, 113),
    ("src/construction_pm/scenario_diff.py", 254, 25),
    ("src/construction_pm/scenario_diff.py", 112, 22),
]

corpus = c3.Corpus(os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt"))
for rel, want_line, want_page in TARGETS:
    path = os.path.join(ROOT, rel)
    text = open(path, "rb").read().decode("utf-8", "replace")
    lines = text.split("\n")
    idx = want_line
    own = lines[idx - 1]
    print("=== %s:%d (looking for p.%d) ===" % (rel, idx, want_page))
    for j in (idx - 2, idx - 1, idx):
        if 0 <= j < len(lines):
            print("  line %3d | %s" % (j + 1, lines[j][:118].strip()))
    cites = list(c3.CITE.finditer(own))
    print("  own-line cites:", ", ".join("p.%s@%d" % (m.group(1), m.start()) for m in cites))
    for j, tag in ((idx - 2, "above"), (idx - 1, "own"), (idx, "below")):
        if 0 <= j < len(lines):
            hits = [m.group(0) for p in PAT for m in p.finditer(lines[j])]
            print("  %s anchors: %s" % (tag, hits))
    for m in cites:
        if int(m.group(1)) != want_page:
            continue
        own_am = c3.anchor_for(own, m.start(), cites, PAT)
        print("  cite@%d own-line anchor_for -> %r" % (m.start(), own_am.group(0) if own_am else None))
        print("  cite@%d anchors-in-window: %s" % (m.start(), [x.group(0) for pp in PAT for x in pp.finditer(" ".join(x.strip() for x in lines[max(0, idx - 2):min(len(lines), idx + 1)]))]))
        am = c3.anchor_for_v4(lines, idx, m, PAT, corpus, not rel.endswith(".md"))
        print("  cite@%d v4 windowed -> %r" % (m.start(), am.group(0) if am else None))
        kind, phrase, hits, _ = c3.classify(corpus, lines, c3.quote_records(lines), idx, m, None, "v4", PAT,
                                            require_resolve=not rel.endswith(".md"))
        print("  cite@%d classify(v4) -> %s %r %s" % (m.start(), kind, phrase, hits[:2]))
    print()
