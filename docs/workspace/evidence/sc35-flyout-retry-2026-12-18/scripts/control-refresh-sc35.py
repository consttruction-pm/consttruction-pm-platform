"""Control for refresh-sc35-ledger-figures.py: the patterns must be specific, not merely satisfied.

A finder that matched anything would let the refresher "succeed" against a doctored row, and a tool that only works
before its own first run cannot be re-checked afterwards. So every state below is judged against whichever shape the
row currently holds, and each planted damage must make that shape fail.

Run from the repository root:
  python -X utf8 -B docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/control-refresh-sc35.py
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, *[os.pardir] * 5))  # scripts > bundle > evidence > workspace > docs > repo
spec = importlib.util.spec_from_file_location("refresh", os.path.join(HERE, "refresh-sc35-ledger-figures.py"))
rf = importlib.util.module_from_spec(spec)
sys.modules["refresh"] = rf
spec.loader.exec_module(rf)
kinds = dict(mb=r"[0-9a-f]{9}", bundles=r"(\d+|\w+)")
text = open(os.path.join(ROOT, rf.LEDGER), "rb").read().decode("utf-8").replace("\r\n", "\n")
PAIRS = [(rf.pattern(rf.S1, kinds), rf.pattern(rf.S1_SHIP, kinds), rf.S1_SHIP),
         (rf.pattern(rf.S2, kinds), rf.pattern(rf.S2_SHIP, kinds), rf.S2_SHIP)]
FILLS = dict(paths="99", mb="012345678", ins="1", dele="2", prod="3", docs="4", bundles="two", commits="5")
# Per-row damage: a phrase only that row's own sentence contains, replaced by text the pattern must reject. The merge
# base is read out of the row rather than named here, because carrying main moves that figure and a remembered needle
# would make this control refuse for the wrong reason.
STATIC = [["3 product or test paths"], ["over the merge base,"]]


def row_needles(live, t, idx):
    m = live.search(t)
    if not m:
        return []
    sha = re.search(r"[0-9a-f]{9}(?![0-9a-f])", m.group(0))
    return ([sha.group(0)] if sha else []) + STATIC[idx]


fails = []


def check(name, got, want):
    def short(v):
        r = repr(v)
        return r if len(r) <= 90 else r[:87] + "...[trimmed]"
    ok = got == want
    print("%-64s %s  got %s, want %s" % (name, "OK" if ok else "FAIL", short(got), short(want)))
    if not ok:
        fails.append(name)


def hits(which, t):
    return len(which.findall(t))


for idx, (pf, ps, ship) in enumerate(PAIRS, 1):
    old, fresh = hits(pf, text), hits(ps, text)
    check("row %d is present in exactly one shape" % idx, old + fresh, 1)
    live = pf if old else ps
    needles = row_needles(live, text, idx - 1)
    check("row %d yields a damage needle from the live row" % idx, bool(needles), True)
    for needle in needles:
        # A damage that is not present would make the refusal vacuous, so its presence is itself a check.
        check("row %d damages a phrase the row contains" % idx, needle in text, True)
        check("row %d refuses damaged %r" % (idx, needle[:22]), hits(live, text.replace(needle, "elsewhere")), 0)
    rendered = live.sub(lambda _x: rf.wrap(ship.format(**FILLS)), text, count=1)
    check("row %d substitutes into the ship shape once" % idx, hits(ps, rendered), 1)
    check("row %d leaves no finder behind" % idx, hits(pf, rendered), 0)
    check("row %d re-substitution is a no-op" % idx,
          ps.sub(lambda _x, b=rf.wrap(ship.format(**FILLS)): b, rendered, count=1) == rendered, True)

# The byte rebuild, planted: a file's trailing newlines are its own, and a rewrite that would add one must refuse.
check("rebuild keeps a single trailing newline", rf.rebuild("a\nb\n", b"a\r\nb\r\n"), b"a\r\nb\r\n")
check("rebuild keeps two trailing newlines (the ledger's shape)",
      rf.rebuild("a\nb\n\n", b"a\r\nb\r\n\r\n"), b"a\r\nb\r\n\r\n")
check("rebuild keeps a file with no final newline", rf.rebuild("a\nb", b"a\r\nb"), b"a\r\nb")
try:
    rf.rebuild("a\n\n", b"a\r\n")                     # would add a blank line the file never had
    planted_refusal = False
except SystemExit:
    planted_refusal = True
check("rebuild refuses a rewrite that adds a trailing newline", planted_refusal, True)
live_bytes = open(os.path.join(ROOT, rf.LEDGER), "rb").read()
check("the live ledger is CRLF-only before any write",
      [len(re.findall(rb"(?<!\r)\n", live_bytes)), len(re.findall(rb"\r(?!\n)", live_bytes))], [0, 0])
print("VERDICT: %s" % ("CONTROLS HOLD" if not fails else "CONTROL BROKEN: %s" % ", ".join(fails)))
raise SystemExit(0 if not fails else 1)
