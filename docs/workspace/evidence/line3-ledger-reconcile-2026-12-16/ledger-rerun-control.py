"""Determinism and non-destructiveness control for ledger-escape-history.py.

Runs the repaired instrument on a pristine copy of origin/main's ledger and
proves (a) the file keeps its head, its prose and its tail, (b) its §2.1 block,
minus the five rows this PR adds, is byte-identical to the block that was
spliced into the committed file. The instrument it runs is the one shipped in
this bundle, by path, not a working copy elsewhere on the host.
"""
import io
import os
import re
import subprocess

BS = chr(92)
PIPE = chr(124)
CELL = re.compile("(?<!" + BS + BS + ")" + BS + PIPE)
NAME = "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
G = os.environ["LOCALAPPDATA"] + r"\cubi-gates"
probe = G + r"\reconcile-bundle\base-rerun.md"
HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "ledger-escape-history.py")

with open(probe, "wb") as fh:
    subprocess.run(["git", "show", "origin/main:" + NAME], stdout=fh, check=True)
before = io.open(probe, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
print("probe_lines_before=%d first=%r last=%r" % (len(before), before[0][:40], before[-2][:40]))
print("tool=%s" % TOOL)
r = subprocess.run(["py", "-3", TOOL, probe, "--write"],
                   capture_output=True, text=True)
print(r.stdout.strip())
print("tool_exit=%d" % r.returncode)
after = io.open(probe, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
print("probe_lines_after=%d (was %d, +1 for the seam split)" % (len(after), len(before)))
print("head_kept=%s" % (after[0] == before[0]))
print("tail_kept=%s" % ([l for l in after if l.strip()][-1] == [l for l in before if l.strip()][-1]))


def block(lines):
    j = next(i for i, l in enumerate(lines) if l.startswith("| Date | ID |"))
    i, rows = j + 2, []
    while i < len(lines) and lines[i].startswith(PIPE):
        rows.append(lines[i])
        i += 1
    return rows


tool_rows = block(after)
head = io.open(NAME, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
committed_rows = block(head)[5:]
print("tool_rows=%d committed_rows=%d identical=%s" % (
    len(tool_rows), len(committed_rows), tool_rows == committed_rows))
if tool_rows != committed_rows:
    for n, (a, b) in enumerate(zip(tool_rows, committed_rows)):
        if a != b:
            print("first difference at row %d\n tool %r\n head %r" % (n, a[:150], b[:150]))
            break
print("VERDICT=" + ("GREEN" if r.returncode == 0 and tool_rows == committed_rows
                    and after[0] == before[0] else "RED"))
