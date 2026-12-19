"""Cross-check every path:line coordinate the six swept cells claim against the sweep transcript.

The cells were drafted from `row-sweep-main.txt`; this instrument makes that dependence a test rather
than a habit. For each path token and each `:N` / `:N-M` number that follows it inside one of the six
committed cell files, it asks: does the transcript contain a claim line for that same path whose text
carries that number? A range's endpoints count, its interior does not, so a cell citing `:4121-4122`
needs both 4121 and 4122 printed.

Ownership is positional: a path token becomes the owner of the numbers after it - attached
(`main.ts:473`), slashed (`main.ts:473/:6352`) or standing alone in the same sentence (``:222``) - and a
number further than OWNER_WINDOW characters past its path is reported as UNOWNED rather than guessed at.

Paths the sweep legitimately does not read are waived from an explicit list and printed with their
reason, so a reviewer can see everything that was not measured.

Usage: py -3 sweep-claim-check.py [repo-root] [transcript]
"""
import io
import os
import re
import sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

REPO = sys.argv[1] if len(sys.argv) > 1 else "C:/Users/SAAM FF/Documents/GitHub/cubi-line3-tools003"
EV = os.path.join(REPO, "docs", "workspace", "evidence", "line3-row-sweep-2026-12-19")
CELLS = ["sweep-cell-ref001.txt", "sweep-cell-ref002.txt", "sweep-cell-tools007.txt",
         "sweep-cell-trk003.txt", "sweep-cell-ws011.txt", "sweep-cell-pub001.txt"]
# The six dated section-2.1 rows repeat the same claims in shorter form; they are graded too, so a row
# cannot cite a coordinate the cell-level sweep never printed.
ROWS = ["sweep-21-rows.txt", "sweep-row-ws011.txt"]

# A path token, or a bare ":N" / ":N-M" continuation of the path before it.
TOK = re.compile(r"([A-Za-z0-9_./-]+\.(?:ts|py|md|txt))|:(\d+)(?:-(\d+))?")
OWNER_WINDOW = 320

# Citations that are not product coordinates, so the sweep never printed them. Keyed by path fragment.
WAIVE = {
    "docs/audit/fix-log-scenario.md": "journey register cited by name, outside the sweep's file list",
    "docs/workspace/evidence": "this unit's own transcript path",
}


def waived(path):
    for key, reason in WAIVE.items():
        if key in path:
            return reason
    return None


TRANSRIPT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(EV, "row-sweep-main.txt")
tl = open(TRANSRIPT, encoding="utf-8").read().replace("\r\n", "\n").split("\n")


def credit(path, n):
    """True when the transcript carries a claim line naming this path and this line number."""
    return any(re.search(r"(?<!\d)" + n + r"(?!\d)", l) for l in tl if path in l)


def grade(name, text):
    """The one grading loop: the shipped cells and the planted mutant both pass through here."""
    out = {"checked": 0, "credited": 0, "waived": [], "uncited": [], "unowned": []}
    owner, owner_at = None, -1
    for m in TOK.finditer(text):
        if m.group(1):
            owner, owner_at = m.group(1), m.start()
            continue
        if owner is None:
            out["unowned"].append((name, m.group(0), "no path token before it"))
            continue
        if m.start() - owner_at > OWNER_WINDOW:
            out["unowned"].append((name, m.group(0), "%d chars past the last path %s"
                                   % (m.start() - owner_at, owner)))
            continue
        for n in (m.group(2), m.group(3) or ""):
            if not n:
                continue
            out["checked"] += 1
            if credit(owner, n):
                out["credited"] += 1
            elif waived(owner):
                out["waived"].append((name, owner + ":" + n, waived(owner)))
            else:
                out["uncited"].append((name, owner + ":" + n, "transcript has %d lines for this path"
                                       % len([l for l in tl if owner in l])))
    return out


tot = {"checked": 0, "credited": 0, "waived": [], "uncited": [], "unowned": []}
for f in CELLS + ROWS:
    g = grade(f, open(os.path.join(EV, f), encoding="utf-8").read())
    for k in ("checked", "credited"):
        tot[k] += g[k]
    for k in ("waived", "uncited", "unowned"):
        tot[k] += g[k]

rows = open(os.path.join(EV, "sweep-21-rows.txt"), encoding="utf-8").read()
row_paths = sorted({m.group(0) for m in re.finditer(
    r"[A-Za-z0-9_./-]+\.(?:ts|py|md|txt)", rows)})

print("transcript: %s" % TRANSRIPT)
print("cell files graded: %d, row files graded: %d" % (len(CELLS), len(ROWS)))
print("coordinates graded: %d, credited from the transcript: %d" % (tot["checked"], tot["credited"]))
for f, c, why in tot["waived"]:
    print("WAIVED %s %s (%s)" % (f, c, why))
for f, c, why in tot["uncited"]:
    print("UNCREDITED %s %s (%s)" % (f, c, why))
for f, c, why in tot["unowned"]:
    print("UNOWNED %s %s (%s)" % (f, c, why))
print("paths named by the section 2.1 rows: %d" % len(row_paths))

# Controls, driven through the same grade() the cells are graded by.
red = len(tot["uncited"]) + len(tot["unowned"])

# 1. A coordinate the transcript never printed must come back UNCREDITED.
mut = grade("mutant:bogus-coordinate",
            "the cell cites `apps/web/src/workspace-view.ts:4121` and `apps/web/src/workspace-view.ts:999999`")
print("control 1: a planted coordinate is refused -> %s (uncited=%d)"
      % (len(mut["uncited"]) == 1 and mut["uncited"][0][1].endswith(":999999"), len(mut["uncited"])))
if not (len(mut["uncited"]) == 1 and mut["uncited"][0][1].endswith(":999999")):
    red += 1

# 2. A slashed continuation and a detached bare token must be attributed to the same owner, and the
#    bogus one inside that shape must still be refused.
mut2 = grade("mutant:continuations",
             "`apps/web/src/main.ts:473/:999998` owns the prefetch, `:999997` hands it over")
got = sorted(c for _, c, _ in mut2["uncited"])
print("control 2: bare continuations inherit the path and both fakes are refused -> %s (%s)"
      % (got == ["apps/web/src/main.ts:999997", "apps/web/src/main.ts:999998"], ", ".join(got)))
if got != ["apps/web/src/main.ts:999997", "apps/web/src/main.ts:999998"]:
    red += 1

# 3. A number too far from its path is reported, not silently borrowed.
mut3 = grade("mutant:far-token", "cites `apps/web/src/main.ts:473` " + "x" * 400 + " and later `:6352`")
print("control 3: an owner beyond the window is reported -> %s (unowned=%d)"
      % (len(mut3["unowned"]) == 1, len(mut3["unowned"])))
if len(mut3["unowned"]) != 1:
    red += 1

# 4. The real shape must pass, so the controls above cannot be a broken tokenizer reading everything red.
mut4 = grade("mutant:real", "cites `apps/web/src/workspace-view.ts:4121-4122` and `:3260` types it")
print("control 4: a genuine range plus a bare continuation grade clean -> %s (checked=%d credited=%d)"
      % (mut4["checked"] == 3 and mut4["credited"] == 3 and not mut4["uncited"] and not mut4["unowned"],
         mut4["checked"], mut4["credited"]))
if not (mut4["checked"] == 3 and mut4["credited"] == 3 and not mut4["uncited"] and not mut4["unowned"]):
    red += 1

print("CLAIM CHECK red=%d" % red)
sys.exit(1 if red else 0)
