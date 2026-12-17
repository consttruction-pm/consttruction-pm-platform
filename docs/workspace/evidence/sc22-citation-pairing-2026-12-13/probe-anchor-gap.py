"""Measure whether the two anchor shapes exist in the real tree before changing the checker.

SC-22's `anchor_for` searches the cite's own line. Two shapes then lose their anchor: the anchor text wraps
across a line break, and the anchor sits on an earlier line of the same paragraph. This probe does not fix
anything — it counts how many real cites lose an anchor for each reason, so the next change is made against a
measured population and not against a hypothesis. Every number comes from the committed checker's own regexes.
"""
import importlib.util
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
ROOT = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(ROOT, os.pardir, os.pardir, os.pardir, os.pardir))
if len(sys.argv) > 1:
    ROOT = os.path.abspath(sys.argv[1])
MOD = os.path.join(ROOT, "docs", "workspace", "evidence", "sc22-citation-pairing-2026-12-13", "enumerate-cites3.py")
spec = importlib.util.spec_from_file_location("cites3", MOD)
c3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c3)

files = []
for sub in c3.SUBS:
    d = os.path.join(ROOT, sub)
    if not os.path.isdir(d):
        continue
    for dirpath, dirnames, filenames in os.walk(d):
        for name in sorted(filenames):
            if not name.endswith((".py", ".ts", ".tsx", ".mjs", ".md")):
                continue
            if "scenario" not in name and "e2e" not in name and "reflection" not in name:
                continue
            if sub == "docs/audit" and name != "fix-log-scenario.md":
                continue
            files.append(os.path.join(dirpath, name))

PATTERNS = (c3.ANCHOR, c3.ANCHOR_MD)
same_line = same_refused = split_range = prev_line = later_line = cites_total = 0
prev_hist = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0}   # bucket 6 means six lines or further
after_hist = {0: 0, 1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0}
examples = []

for path in files:
    rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
    text = open(path, "rb").read().decode("utf-8", "replace")
    lines = text.split("\n")
    for idx, line in enumerate(lines, 1):
        if rel.endswith(".md") and idx < 2:
            continue
        cites = [m for m in c3.CITE.finditer(line)
                 if not (rel.endswith(".md") and c3.in_code_span(line, m.start()))]
        for m in cites:
            if not (1 <= int(m.group(1)) <= 400):
                continue
            cites_total += 1
            own = c3.anchor_for(line, m.start(), cites, PATTERNS)
            if own is not None:
                same_line += 1
                continue
            # the paragraph: consecutive non-blank lines around the cite's own line (1-based idx, 0-based c)
            c = idx - 1
            lo = hi = c
            while lo > 0 and lines[lo - 1].strip():
                lo -= 1
            while hi + 1 < len(lines) and lines[hi + 1].strip():
                hi += 1
            para = lines[lo:hi + 1]
            best = None
            for offset, pl in enumerate(para):
                for p in PATTERNS:
                    for hit in p.finditer(pl):
                        src_line = lo + offset + 1
                        cand = (abs(src_line - idx), src_line, hit.group(0))
                        if best is None or cand[0] < best[0]:
                            best = cand
            if best is None:
                # one more shape: the anchor's own text is cut by the break ("33852-\n33854", "corpus\n33852")
                for start in (c - 1, c):
                    if start < 0 or start + 1 >= len(lines):
                        continue
                    pair = lines[start].rstrip() + " " + lines[start + 1].lstrip()
                    edge = len(lines[start].rstrip())
                    cut = None
                    for p in PATTERNS:
                        cut = next((x for x in p.finditer(pair) if x.start() < edge <= x.end()), None)
                        if cut:
                            break
                    if cut is None:
                        continue
                    split_range += 1
                    if len(examples) < 14:
                        examples.append(("split-range", rel, idx, cut.group(0),
                                         lines[start][-46:].strip(), lines[start + 1][:46].strip()))
                    break
                continue
            dist, src_line, text0 = best
            if dist == 0:
                same_refused += 1
                if len(examples) < 14:
                    examples.append(("same-line-anchor-refused", rel, idx, text0, line[:60].strip(), "cites on line %d" % len(cites)))
            elif src_line < idx:
                prev_line += 1
                prev_hist[min(dist, 6)] += 1
                if len(examples) < 14:
                    examples.append(("anchor-earlier-line", rel, idx, text0, line[:60].strip(), "anchor on line %d" % src_line))
            else:
                later_line += 1
                after_hist[min(dist, 6)] += 1

print("files in scope", len(files), "| cites", cites_total)
print("anchor on the cite's own line (today's rule finds it) :", same_line)
print("anchor on the cite's own line, refused by the rule    :", same_refused)
print("anchor on an earlier line of the same paragraph       :", prev_line)
print("anchor on a later line of the same paragraph          :", later_line)
print("anchor text split across a line break                 :", split_range)
print()
for row in examples:
    print("  ", row[0], "%s:%d" % (row[1], row[2]), "|", row[3], "|", row[4][:60], "|", row[5][:60])
print("distance histogram (lines from the cite to its nearest paragraph anchor)")
print("  earlier line :", " ".join(("%d-line:%d" % (d, prev_hist[d])) for d in sorted(prev_hist)))
print("  later line   :", " ".join(("%d-line:%d" % (d, after_hist[d])) for d in sorted(after_hist)))
print("  adjacent either way :", prev_hist[1] + after_hist[1], "| same-line-but-refused:", prev_hist[0] + after_hist[0])
