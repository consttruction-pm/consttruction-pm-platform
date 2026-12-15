"""Measure what a booklet-aware judge would decide, without touching the committed checker.

The shipped rule scopes a cite to a booklet only when the cite's own line writes `of NNN` after it (`hint_for`). Most
cites do not, so a page number is matched against *every* booklet in the sheet that prints it, and a range like
`p.112-114` — which only the 187-page reference region can contain — is scored as if any of the fifteen booklets could
answer it. This run replaces only the hint function, with the inference the unit proposes: when the sheet's own footer
series leave exactly one booklet that can contain both endpoints, that booklet *is* the cite's claim, and when more than
one can, the cite stays unscoped (no silent pick).

Rows are keyed by (file, line, cited, cited_to, occurrence order) so a row is compared with the same row, not a
neighbour. The planted control proves the inference can move a verdict in both directions.

Usage: py -3 measure-booklet-rule.py <worktree-root> <out.txt>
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
ENG = os.path.join(ROOT, "docs", "reference", "help", "engineering-v26", "pages.txt")
spec = importlib.util.spec_from_file_location("cks", CK)
ck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ck)
shipped_hint = ck.hint_for
o = []
w = o.append

corpus = ck.Corpus(ENG)
# which booklets print each page number, straight off the sheet's own footers
series_of_page = collections.defaultdict(set)
FOOT = re.compile(r"\bPage\s+(\d+)\s+of\s+(\d+)\b")
for line in corpus.lines:
    m = FOOT.search(line)
    if m:
        series_of_page[int(m.group(1))].add(int(m.group(2)))


def inferred_hint(mapping, cited, cited_to):
    """The booklet the cited page pair alone can name, or None when the sheet leaves the choice open."""
    both = mapping.get(cited, set()) & mapping.get(cited_to, set())
    return list(both)[0] if len(both) == 1 else None


def key(rows):
    seen = collections.Counter()
    out = []
    for r in rows:
        k = (r["rel"], r["cited"], r["cited_to"])
        seen[k] += 1
        out.append((r["rel"], r["line"], k[1], k[2], seen[k]))
    return out


def run(rule, hint):
    ck.hint_for = hint
    files, rows, skipped = ck.scan(corpus, ROOT, rule)
    return files, rows, skipped


base_files, base_rows, base_skip = run("v3", shipped_hint)
import subprocess
hb = subprocess.run(["git", "-C", ROOT, "hash-object", CK], capture_output=True, text=True)
w("checker untouched | hash-object %s" % (hb.stdout.strip() or "FAILED " + hb.stderr.strip()[:80]))
w("shipped rule : %d files | %d rows | %d skipped mentions" % (len(base_files), len(base_rows), base_skip))


def aware(sizes, lines, idx, cite_end):
    # scan() passes (corpus.sizes, lines, idx, m.end()); the cited numbers are re-read from the line at cite_end
    m = list(ck.CITE.finditer(lines[idx - 1]))
    last = None
    for c in m:
        if c.end() == cite_end:
            last = c
    if last is None:
        return shipped_hint(sizes, lines, idx, cite_end)
    got = shipped_hint(sizes, lines, idx, cite_end)
    if got is not None:
        return got
    return inferred_hint(series_of_page, int(last.group(1)),
                         int(last.group(2)) if last.group(2) else int(last.group(1)))


new_files, new_rows, new_skip = run("v3", aware)
w("booklet-aware  : %d files | %d rows | %d skipped mentions" % (len(new_files), len(new_rows), new_skip))
bk, nk = key(base_rows), key(new_rows)
bmap, nmap = dict(zip(bk, base_rows)), dict(zip(nk, new_rows))
assert set(bmap) == set(nmap), "row population moved: %d vs %d" % (len(bmap), len(nmap))
moved = [(k, bmap[k]["kind"], nmap[k]["kind"], bmap[k]["hint"], nmap[k]["hint"]) for k in bmap if bmap[k]["kind"] != nmap[k]["kind"]]
hinted = [(k, bmap[k]["hint"], nmap[k]["hint"]) for k in bmap if bmap[k]["hint"] != nmap[k]["hint"]]
w("rows gaining a booklet scope: %d | rows whose verdict moved: %d" % (len(hinted), len(moved)))
w("")
w("kind transitions")
for (a, b), n in sorted(collections.Counter((x[1], x[2]) for x in moved).items(), key=lambda x: -x[1]):
    w("   %-14s -> %-14s %d rows" % (a, b, n))
w("")
w("blind population (NO-QUOTE + NOT-IN-CORPUS in code files)")
for name, rows in (("shipped", base_rows), ("aware", new_rows)):
    code = [r for r in rows if not r["rel"].endswith(".md")]
    blind = [r for r in code if r["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS")]
    w("   %-8s code rows %d | blind %d | %s" % (name, len(code), len(blind),
                                                dict(collections.Counter(r["kind"] for r in blind))))
w("")
w("which booklet the gained scopes name, and how many of those rows are still blind")
gain = collections.Counter()
gain_blind = collections.Counter()
for k in bmap:
    if nmap[k]["hint"] != bmap[k]["hint"] or (bmap[k]["hint"] and nmap[k]["hint"]):
        if bmap[k]["hint"] is None and nmap[k]["hint"] is not None:
            gain[nmap[k]["hint"]] += 1
            if nmap[k]["kind"] in ("NO-QUOTE", "NOT-IN-CORPUS"):
                gain_blind[nmap[k]["hint"]] += 1
for t in sorted(gain):
    w("   of %3d : %3d rows newly scoped, %3d of them still blind" % (t, gain[t], gain_blind[t]))
w("")
w("rows whose cited page exceeds the 61-page booklet and can only be the 187-page region")
over = [k for k in bmap if k[2] > 61 and nmap[k]["hint"] == 187]
w("   %d rows (ranges among them: %d)" % (len(over), len([k for k in over if k[2] != k[3]])))
for k in sorted(over)[:14]:
    w("   %-50s:%-5d p.%d-%d %s(phrase: %s) -> %s hint %s->%s" % (k[0], k[1], k[2], k[3], bmap[k]["kind"],
                                                                 "yes" if bmap[k]["phrase"] else "no",
                                                                 nmap[k]["kind"], bmap[k]["hint"], nmap[k]["hint"]))
w("")
w("ambiguous-by-design rows (inference refused, hint stays None): %d"
  % len([k for k in bmap if nmap[k]["hint"] is None and bmap[k]["cited_to"] != bmap[k]["cited"]]))
w("")

# ---------- controls: the inference must discriminate, not just agree ----------
w("=== controls")
ck.hint_for = shipped_hint
# (a) the pair-unique rule on synthetic sheets, so an ambiguous case provably returns no booklet
SAMPLE = {112: {187}, 113: {187}, 114: {187}, 19: {93, 66, 61, 187}, 20: {93, 66, 187}, 5: {3, 5, 6}}
cases = [(112, 114, 187), (19, 20, None), (112, 113, 187), (19, 19, None), (5, 6, None), (113, 113, 187),
         (999, 999, None)]
bad = []
for lo, hi, want in cases:
    got = inferred_hint(SAMPLE, lo, hi)
    w("  synthetic pair p.%d-%d -> %s (expect %s)%s" % (lo, hi, got, want, "" if got == want else "  MISMATCH"))
    if got != want:
        bad.append((lo, hi, got, want))

# (b) a planted real sentence, so the verdict movement is shown on text the sheet actually prints. Pick a line from the
# 187-page region's p.112 whose wording is also printed in another booklet: unscoped, the two copies let an out-of-range
# claim settle as AMBIGUOUS; scoped to the one booklet the pair can belong to, the same claim is DISAGREE.
prev_foot = None
region = []
for i, l in enumerate(corpus.lines, 1):
    m = FOOT.search(l)
    if m and m.group(2) == "187":
        if m.group(1) == "112":
            region = corpus.lines[max(0, i - 55):i - 1]
            break
pick = None
for l in region:
    s = l.strip()
    if len(s) < 70 or "Copyright" in s or "Page " in s:
        continue
    occ = corpus.occurrences(s)
    sizes = {p[2] for p in occ if p[2]}
    if len(occ) > 1 and len(sizes) > 1:
        pick = (s, occ)
        break
w("  duplicated sentence found: %s" % ("yes" if pick else "no"))
ctrl_kinds = {}
if pick:
    s, occ = pick
    w("    printed at %s" % [(p[0], "%s of %s" % (p[1], p[2])) for p in occ])
    planted = ["# control line: a real sentence with a page claim outside where it prints.",
               'CTRL = "%s"  # p.113-114' % s]
    rec = ck.quote_records(planted)
    mm = list(ck.CITE.finditer(planted[1]))[0]
    for label, fn in (("shipped", shipped_hint), ("aware", aware)):
        h = fn(corpus.sizes, planted, 2, mm.end())
        k, ph, hits, _ = ck.classify(corpus, planted, rec, 2, mm, h, "v3", (ck.ANCHOR, ck.ANCHOR_MD), True)
        ctrl_kinds[label] = (h, k, len(hits))
        w("  control under %-8s: hint %s -> %s (%d hits)" % (label, h, k, len(hits)))
    if ctrl_kinds.get("shipped", (None,))[1] == ctrl_kinds.get("aware", (None,))[1]:
        bad.append(("planted control did not move the verdict", ctrl_kinds))
else:
    bad.append(("no duplicated sentence",))

# (c) the outline-derived chapter span must reject a planted range, or the identification claim is vacuous
import json
ol = json.load(open(os.path.join(ROOT, "docs", "reference", "help", "administration-v26", "outline.json"),
                    encoding="utf-8"))["entries"]
tops = [e for e in ol if e.get("depth") == 0]
starts = sorted((int(e["page"]), e["title"]) for e in tops)


def span_of(chapter):
    for i, (pg, title) in enumerate(starts):
        if title.startswith("%d " % chapter):
            nxt = starts[i + 1][0] if i + 1 < len(starts) else len(corpus.lines)
            return (pg, nxt - 1)
    return None


real5 = span_of(5)
w("  chapter 5 span derived from outline: %s (must be (43, 51))" % (real5,))
for probe, want in [((43, 51), True), ((44, 52), False), ((43, 50), False)]:
    got = probe == real5
    w("  planted cite §5 pp.%d-%d matches the derived span: %s (expect %s)%s"
      % (probe[0], probe[1], got, want, "" if got == want else "  MISMATCH"))
    if got != want:
        bad.append(("span", probe))
w("")
uniq_ok = len(hinted) >= 14 and not bad
w("VERDICT %s | population stable %s | rows newly scoped %d | verdicts moved in the tree %d | "
  "planted control %s->%s | control failures %s"
  % ("PASS" if uniq_ok and set(bmap) == set(nmap) else "FAIL", set(bmap) == set(nmap), len(hinted), len(moved),
     ctrl_kinds.get("shipped", (None, "n/a"))[1], ctrl_kinds.get("aware", (None, "n/a"))[1], bad or "none"))
txt = "\n".join(o) + "\n"
open(OUT, "w", encoding="utf-8", newline="\n").write(txt)
print(txt)
print("written", OUT)
