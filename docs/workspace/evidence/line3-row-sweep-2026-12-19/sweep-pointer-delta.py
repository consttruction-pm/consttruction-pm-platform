"""Compare the section 2.4 pointer census read at origin/main and at this unit's head.

The sweep rewrites six status cells and prepends six dated history rows, so the census must move on the
fields the sweep touches and nowhere else. Both readings are published verbatim alongside this script;
this file asserts the delta the prose relies on:

  * requirement_rows unchanged at 105 (no section 1 row was added or removed);
  * the histogram moved by exactly the two intended statuses (REF-001 MISSING -> WIRED_READ,
    TRK-003 MISSING -> WIRED_WRITE) and nothing else;
  * every hex token the sweep wrote into a status cell of the six target rows resolves on main, and the
    census prints exactly one such line per pointer the six shipped cell files write - the expectation
    is derived from those files with the census's own token pattern and prefix-merge rule, because a
    hand-pinned count went stale the moment the WS-011 repair named the measured main head;
  * all_negated stays True, i.e. the word VERIFIED appears in the table only behind a negation;
  * not_in_vocabulary stays none, i.e. no cell leads with a word section 1 does not define;
  * section_2.1_rows_at_ref grew by exactly six.

Non-vacuity control: the same census run classifies tokens into four reachability classes and this tree
still reports "not a commit object" and "absent from this clone" hits, so an "on main" verdict is a
discriminated answer rather than the only answer the classifier can produce. The comparison itself is
driven red with planted values (the PLANTED CONTROL lines) to show it can report a mismatch.

Usage: py -3 sweep-pointer-delta.py [main-transcript] [head-transcript]
Exit 0 only when every claim holds.
"""
import io
import os
import re
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

main_f = sys.argv[1] if len(sys.argv) > 1 else "sweep-pointer-main.txt"
head_f = sys.argv[2] if len(sys.argv) > 2 else "sweep-pointer-head.txt"
TARGETS = ("REF-001", "REF-002", "TOOLS-007", "TRK-003", "WS-011", "PUB-001")
# The six cell files this sweep shipped, keyed by the section 1 row each one rewrote. Their hex tokens are
# the expectation for the census's per-row pointer lines, so the count follows the prose instead of a
# number somebody had to remember to bump - the literal 8 went stale the moment the WS-011 repair named
# the measured main head inside its own status cell.
CELL_FILES = {"REF-001": "sweep-cell-ref001.txt", "REF-002": "sweep-cell-ref002.txt",
              "TOOLS-007": "sweep-cell-tools007.txt", "TRK-003": "sweep-cell-trk003.txt",
              "WS-011": "sweep-cell-ws011.txt", "PUB-001": "sweep-cell-pub001.txt"}
# The same pattern and the same prefix-merge rule as ledger-rowpointer-reach.py, so "expected" means what
# that census counts rather than what a looser scanner would find.
HEX = re.compile(r"\b(?=[0-9a-f]{7,40}\b)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
DATED = "1a18a26e"


def merge_prefix(tokens):
    groups = []
    for x in sorted(set(tokens), key=len):
        if not any(g.startswith(x) or x.startswith(g) for g in groups):
            groups.append(x)
    return groups


def cell_tokens(rid, drop=()):
    """The distinct commit pointers one shipped cell file writes, after prefix-merging its own shas."""
    text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), CELL_FILES[rid]),
                encoding="utf-8").read()
    return [g for g in merge_prefix(HEX.findall(text)) if g not in drop]


def pred_pointers(expect, got):
    return expect == got and expect > 0


def pred_dated(rows_, rids):
    seen = [re.match(r"^\s+(\S+)\s", l).group(1) for l in rows_]
    return sorted(seen) == sorted(rids) and all("on main" in l for l in rows_)


def read(path):
    return open(path, encoding="utf-8").read().replace("\r\n", "\n").split("\n")


def grab(lines, key, pat=r"(\S+)"):
    for l in lines:
        if l.startswith(" "):
            continue
        m = re.search(re.escape(key) + r"=" + pat, l)
        if m:
            return m.group(1).strip()
    return None


def hist(s):
    return dict((k, int(v)) for k, v in re.findall(r"([A-Z_]+):(\d+)", s or ""))


a, b = read(main_f), read(head_f)
print("readings: %s %d lines, %s %d lines" % (main_f, len(a), head_f, len(b)))

fails = 0


def claim(ok, label, detail=""):
    global fails
    print(("ok  " if ok else "RED ") + label + ("  " + detail if detail else ""))
    if not ok:
        fails += 1


def pred_rows(ra_, rb_, want="105"):
    return ra_ == rb_ == want


def pred_hist(ha_, hb_):
    g = {k: hb_.get(k, 0) - ha_.get(k, 0) for k in set(ha_) | set(hb_)}
    return {k: v for k, v in g.items() if v} == {"MISSING": -2, "WIRED_READ": 1, "WIRED_WRITE": 1}


def pred_neg(flag):
    return flag == "True"


def pred_rows_added(sa_, sb_):
    return sb_ - sa_ == 6


# 1. section 1 row count and vocabulary legality.
ra, rb = grab(a, "requirement_rows"), grab(b, "requirement_rows")
claim(pred_rows(ra, rb), "requirement_rows unchanged at 105", "main=%s head=%s" % (ra, rb))
va, vb = grab(a, "not_in_vocabulary"), grab(b, "not_in_vocabulary")
claim(va == vb == "none", "no status cell leads outside the section 1 vocabulary", "head=%s" % vb)

# 2. the histogram delta is exactly the two movers.
ha, hb = hist(grab(a, "status_histogram", r"(.*)")), hist(grab(b, "status_histogram", r"(.*)"))
got = {k: hb.get(k, 0) - ha.get(k, 0) for k in set(ha) | set(hb)}
moved = {k: v for k, v in got.items() if v}
claim(pred_hist(ha, hb),
      "histogram moved only on the two intended rows", "delta=%s" % moved)

# 3. every pointer the sweep wrote resolves on main.
rows = [l for l in b if re.match(r"^\s+(?:%s)\s" % "|".join(TARGETS), l)]
expect = sum(len(cell_tokens(r)) for r in TARGETS)
claim(pred_pointers(expect, len(rows)),
      "one census pointer line per token the six shipped cells write",
      "cells=%d census=%d" % (expect, len(rows)))
bad = [l.strip() for l in rows if "on main" not in l]
claim(not bad, "no target row holds an unreachable pointer", "; ".join(bad[:3]))
sweep = [l for l in rows if DATED in l]
claim(pred_dated(sweep, TARGETS),
      "the six sweep-dated pointers name the measured main head and resolve on main",
      "%d of six, rows %s" % (len(sweep), ",".join(sorted({re.match(r"^\s+(\S+)\s", l).group(1) for l in sweep}))))

# 4. VERIFIED is still only ever behind a negation.
na, nb = grab(a, "all_negated"), grab(b, "all_negated")
claim(pred_neg(nb), "every VERIFIED mention outside the token stays negated", "head all_negated=%s" % nb)

# 5. six dated rows landed.
sa, sb = int(grab(a, "section_2.1_rows_at_ref")), int(grab(b, "section_2.1_rows_at_ref"))
claim(pred_rows_added(sa, sb), "section 2.1 grew by exactly six rows", "main=%d head=%d" % (sa, sb))

# 6. non-vacuity of the reachability classifier on this very tree.
pbc = grab(b, "pointers_by_class", r"(.*)") or ""
cls = dict((k.strip(), int(v)) for k, v in re.findall(r"([a-z ]+?)\s*=\s*(\d+)", pbc))
unreachable = sum(v for k, v in cls.items() if k != "on main")
claim(unreachable >= 10, "classifier discriminates: unreachable classes stay populated on this tree",
      "classes=%s unreachable=%d" % (cls, unreachable))

# 7. planted controls - each mutant is pushed back through the same predicate the real claim used, so a
# claim that cannot go red is caught here rather than trusted.
mutants = (
    ("requirement_rows faked to 104 at the head", pred_rows(ra, "104"), False),
    ("histogram faked to MISSING -1 (one mover missing)",
     pred_hist(ha, dict(hb, MISSING=ha.get("MISSING", 0) - 1)), False),
    ("all_negated flipped to False", pred_neg("False"), False),
    ("only five dated rows inserted", pred_rows_added(sa, sa + 5), False),
    ("one cell-written token missing from the census", pred_pointers(expect - 1, len(rows)), False),
    ("a census that prints nothing for the target rows", pred_pointers(0, 0), False),
    ("the WS-011 row no longer carries the dated pointer",
     pred_dated([l for l in sweep if "WS-011" not in l], TARGETS), False),
    ("control: the unmutated readings still satisfy every predicate",
     pred_rows(ra, rb) and pred_hist(ha, hb) and pred_neg(nb) and pred_rows_added(sa, sb)
     and pred_pointers(expect, len(rows)) and pred_dated(sweep, TARGETS), True),
)
for label, verdict, want in mutants:
    claim(verdict == want,
          "PLANTED CONTROL %s: %s" % ("red as required" if not want else "green as required", label),
          "predicate=%s expected=%s" % (verdict, want))


print("DELTA VERDICT red=%d" % fails)
sys.exit(1 if fails else 0)
