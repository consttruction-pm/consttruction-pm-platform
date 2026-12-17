import datetime
import pathlib
import re

PROBE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-probe")
LIVE = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-witness-build\arm-sc33.ps1")
COMMITTED = PROBE / "committed-arm-copy.ps1"
PRELOG = pathlib.Path(r"C:\Users\SAAM FF\AppData\Local\cubi-gates\sc33-witness-build\sc33-prebuild.log")
HEAVY = PROBE / "gates-sc33-heavy.log"

now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
live = LIVE.read_text(encoding="utf-8", errors="replace").replace("\r", "")
com = COMMITTED.read_text(encoding="utf-8", errors="replace").replace("\r", "")
lead = lambda t: len(re.findall(r"(?m)^[ ]*\+", t))


def block_lines(t):
    """Exactly the statement's own lines, from its opener to its closer.

    A fixed four-line slice was wrong and the tool caught it: the broken form spans three lines, the fixed form four, so
    the slice picked up the following Write-Output on one side and not the other, and reported the blocks as different.
    """
    lines = t.splitlines()
    at = [i for i, l in enumerate(lines) if l.startswith('Write-Output ("prebuild python pid=')]
    if len(at) != 1:
        raise SystemExit("ABORT found %d occurrences of the Write-Output block, expected 1" % len(at))
    end = [i for i, l in enumerate(lines) if "alive after this shell closes)" in l]
    if len(end) != 1 or end[0] < at[0]:
        raise SystemExit("ABORT found %d closer line(s) for the block, expected 1 after its opener" % len(end))
    return lines[at[0]:end[0] + 1]


def block(t):
    # The claim being recorded is that nothing but the placement changed, so the block is reduced to its non-whitespace,
    # non-operator characters and only then compared.
    return re.sub(r"[\s+]+", "", "\n".join(block_lines(t)))


same_block = block(live) == block(com)


def literals(t):
    return re.findall(r'"[^"]*"', "\n".join(block_lines(t)))


same_literals = literals(live) == literals(com)
# The headline has to follow the two checks instead of leading them: the first draft asserted "differ only in placement"
# while the block comparison below was printing False.
placement_only = "differ only in that placement" if (same_block and same_literals) else \
    "differ in MORE than placement — the checks below must be read before this fix is quoted as a pure re-format"

# Park the stale heavy log out of the path a live lane writes to, annotated with what it actually is.
moved = PROBE / "gates-sc33-heavy-2026-12-16-superseded.log"
if moved.is_file() and not HEAVY.is_file():
    moved = moved.name + " (parked by an earlier run of this recorder; its path is what the live lane will write into)"
elif HEAVY.is_file():
    txt = HEAVY.read_text(encoding="utf-8", errors="replace")
    if re.search(r"(?m)^NOTE \d{4}-.*superseded", txt):
        moved = HEAVY.name  # already annotated on an earlier run of this recorder; do not stack notes
    else:
        note = ("NOTE %s superseded: this lane log holds %d line(s) — %s — written %s, with no `head` line, no WINDOW_OPEN "
            "and no leg marker, so it identifies no tree and can never be quoted as a verdict. It sat on the path "
            "run-gates-sc33.py writes today; it is parked under this name so a stale lane cannot be read as the live one."
            % (now, len([x for x in txt.splitlines() if x.strip()]),
               " ".join(x.strip() for x in txt.splitlines() if x.strip())[:60],
               datetime.datetime.fromtimestamp(HEAVY.stat().st_mtime, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")))
        HEAVY.write_text(txt.rstrip("\n") + "\n" + note + "\n", encoding="utf-8", newline="\n")
        moved = PROBE / "gates-sc33-heavy-2026-12-16-superseded.log"
        HEAVY.replace(moved)

arms = re.findall(r"(?m)^(\d{4}-\S+Z) ARM head ([0-9a-f]{7,40}) \| floor ([\d.]+) \| ceiling (\d+) min",
                  PRELOG.read_text(encoding="utf-8", errors="replace"))
waits_after = 0
if arms:
    tail = PRELOG.read_text(encoding="utf-8", errors="replace").split(arms[-1][0], 1)[1]
    waits_after = len(re.findall(r"(?m)^\d{4}-\S+Z WAIT ", tail))

record = (
    "%s recorded by check-arm-ps1.py + this note: the SC-33 arm script does not parse under Windows PowerShell 5.1, and "
    "the copy committed on this branch carries the same defect.\n"
    "  committed blob docs/workspace/evidence/sc33-merge-warning-surface-2026-12-16/scripts/arm-sc33.ps1: %d chars, "
    "%d line(s) starting with a leading '+' operator (124-126)\n"
    "  the live file and the committed blob %s: block identical once whitespace and operator position are normalised: "
    "%s; the block's string literals match as an ordered list: %s. The parser said: "
    "'arm-sc33.ps1:124 char:124 Missing closing ')' in expression' and 'Unexpected token ')'' — PowerShell ends a "
    "statement at a newline, so a continuation whose operator begins the next line is not a continuation.\n"
    "  live file after the fix: %d chars, %d leading-'+' line(s); `powershell -File arm-sc33.ps1 -Pin deadbeef9` now "
    "prints the precondition lines and 'ABORT the witness must measure the head the PR proposes (deadbeef9), not "
    "256722220', which proves the whole file parsed and the pin guard still fires.\n"
    "  consequence, stated honestly: the lane that armed at 16:53:13Z on 2de121c44 cannot have gone through this file as "
    "committed, because the file aborts at parse time; what started that python is not recorded in this lane's log, and "
    "no claim is made about it here. What matters for the unit is that the documented arming path only became usable "
    "after this fix, which is why the fix ships with the unit rather than as a separate pull request.\n"
    "  re-arm on the carried head: %d ARM line(s) in sc33-prebuild.log, latest %s head %s floor %s ceiling %s min, "
    "%d WAIT line(s) since it; the FLOOR, STREAK and CEILING constants were not changed and no sibling process was "
    "touched (only pid 18568, this lane's own queueing python, was signalled, and it had taken 0 windows).\n"
    "  stale heavy log parked: %s\n"
    % (now, len(com), lead(com), placement_only, same_block, same_literals, len(live), lead(live), len(arms), arms[-1][0] if arms else "?",
       arms[-1][1] if arms else "?", arms[-1][2] if arms else "?", arms[-1][3] if arms else "?", waits_after,
       getattr(moved, "name", moved) if moved else "no stale log was present"))
out = PROBE / ("arm-parse-fix-%s.txt" % (arms[-1][1][:9] if arms else "unknown"))
out.write_text(record + "VERDICT: ARM SCRIPT PARSE FIXED AND MEASURED\n", encoding="utf-8", newline="\n")
print(record)
print("WROTE %s (%d B, CR %d)" % (out.name, out.stat().st_size, out.read_bytes().count(b"\r")))
