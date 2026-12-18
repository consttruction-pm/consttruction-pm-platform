"""Control for refresh-sc35-ledger-figures.py: the patterns must be specific, not merely satisfied.

A finder that matched anything would let the refresher "succeed" against a doctored row. Each state below is planted
in memory, and the run refuses if any pattern is looser or tighter than the claim printed beside it.

Run from the repository root:
  python -X utf8 -B docs/workspace/evidence/sc35-flyout-retry-2026-12-18/scripts/control-refresh-sc35.py
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, *[os.pardir] * 5))   # scripts -> bundle -> evidence -> workspace -> docs -> repo
spec = importlib.util.spec_from_file_location("refresh", os.path.join(HERE, "refresh-sc35-ledger-figures.py"))
rf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rf)
kinds = dict(mb=r"[0-9a-f]{9}", bundles=r"(\d+|\w+)")
text = open(os.path.join(ROOT, rf.LEDGER), "rb").read().decode("utf-8").replace("\r\n", "\n")

pf1, pf2 = rf.pattern(rf.S1, kinds), rf.pattern(rf.S2, kinds)
ps1, ps2 = rf.pattern(rf.S1_SHIP, kinds), rf.pattern(rf.S2_SHIP, kinds)
fails = []


def check(name, got, want):
    print("%-64s %s  got %s, want %s" % (name, "OK" if got == want else "FAIL", got, want))
    if got != want:
        fails.append(name)


check("finder 1 matches the shipped row once", len(pf1.findall(text)), 1)
check("finder 2 matches the shipped row once", len(pf2.findall(text)), 1)
check("ship 1 does not yet match (the old shape is still there)", len(ps1.findall(text)), 0)
check("ship 2 does not yet match", len(ps2.findall(text)), 0)
# A row whose counts were replaced by prose must not be read as this unit's sentence.
check("finder 1 refuses a row with a non-numeric path count", len(pf1.findall(text.replace("14 files", "many files"))), 0)
check("finder 1 refuses a row with no merge base", len(pf1.findall(text.replace("`e7d5876f0`", "everywhere"))), 0)
check("finder 2 refuses a row whose commit count is a word",
      len(pf2.findall(text.replace("6 commits", "six commits"))), 0)
check("finder 1 refuses a row that dropped its closing colon", len(pf1.findall(text.replace("bundles:", "bundles"))), 0)
# And the ship shape must be found by the ship pattern once substituted, which is what makes a rerun a no-op.
fills = dict(paths="99", mb="012345678", ins="1", dele="2", prod="3", docs="4", bundles="two", commits="5")
rendered = text
rendered = pf1.sub(lambda _x: rf.wrap(rf.S1_SHIP.format(**fills)), rendered, count=1)
rendered = pf2.sub(lambda _x: rf.wrap(rf.S2_SHIP.format(**fills)), rendered, count=1)
check("after substitution, ship 1 matches once", len(ps1.findall(rendered)), 1)
check("after substitution, ship 2 matches once", len(ps2.findall(rendered)), 1)
check("after substitution, finder 1 matches nothing", len(pf1.findall(rendered)), 0)
check("a second substitution is a no-op (idempotent)",
      ps1.sub(lambda _x: rf.wrap(rf.S1_SHIP.format(**fills)), rendered, count=1) == rendered, True)
print("VERDICT: %s" % ("CONTROLS HOLD" if not fails else "CONTROL BROKEN: %s" % ", ".join(fails)))
raise SystemExit(0 if not fails else 1)
