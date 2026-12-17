"""Name every skip the ten-chunk gate counted, and refuse to call the list complete otherwise.

For each chunk whose -q transcript reported skipped items, the -rs re-run transcript must exist, must report
the same skip count, and must carry one `SKIPPED [n] file:line: reason` line per skipped item. Reasons are
grouped on a normalised form (numbers, hex ids and paths removed) so a count is attributable to a mechanism
rather than to a line number. The verdict is arithmetic: itemized == counted, and any chunk that owes an
explanation and has none makes the whole pass a refusal.

PLANT_DROP=<substring> deliberately withholds one reason group; the instrument must then report INCOMPLETE,
which is what makes the real COMPLETE worth anything.

Both tally patterns accept a summary line that names only skips. The first version of the per-chunk
comparison required one of passed/failed/error to be present, so a chunk whose -rs subset contained nothing
but skipped items ("48 skipped in 15.79s") read as rs=0 and the pass refused three of its own ten chunks
while the reason table above it already itemized all 401 skips.
"""
import os
import re
import sys
from collections import Counter
from pathlib import Path

work = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
plant = os.environ.get("PLANT_DROP", "")

GATE_TALLY = re.compile(r"^=+ ([^=]*\b(?:passed|failed|error|skipped)[^=]*) =+$", re.M)
PLAIN_TALLY = re.compile(
    r"^(?!\s|=)[^\n]*\b\d[\d,]* (?:passed|failed|error|skipped)s?\b[^\n]*\bin [\d.]+s[^\n]*$", re.M
)
SKIPPED_LINE = re.compile(r"^SKIPPED \[(\d+)\] ([^:\n]+):(\d+): (.*)$")

HEX = re.compile(r"\b[0-9a-f]{6,}\b")
NUM = re.compile(r"\d+")


def normalise(reason: str) -> str:
    r = reason.strip()
    r = re.sub(r"tests/[^\s:]+\.py", "<file>", r)
    r = HEX.sub("<id>", r)
    r = NUM.sub("N", r)
    return re.sub(r"\s+", " ", r)


def tally_of(text: str):
    hits = GATE_TALLY.findall(text) or PLAIN_TALLY.findall(text)
    if not hits:
        return None
    m = re.search(r"(\d+) skipped", hits[-1])
    return int(m.group(1)) if m else 0


# 1. what the gate counted, per chunk
gate = {}
for log in sorted((work / "logs").glob("chunk-[0-9][0-9].txt")):
    idx = log.stem.replace("chunk-", "")
    n = tally_of(log.read_text(encoding="utf8", errors="replace"))
    if n is None:
        print(f"SKIP_ITEMIZATION=REFUSED chunk={idx} has no parsable summary line")
        raise SystemExit(66)
    gate[idx] = n
gate_total = sum(gate.values())
owing = sorted(i for i, n in gate.items() if n > 0)

# 2. what the -rs re-runs named
reasons = Counter()
files_by_reason: dict[str, set[str]] = {}
rs_counts: dict[str, int] = {}
lines_seen = 0
for log in sorted((work / "logs").glob("rs-chunk-[0-9][0-9].txt")):
    idx = log.stem.replace("rs-chunk-", "")
    text = log.read_text(encoding="utf8", errors="replace")
    rs_counts[idx] = tally_of(text) or 0
    for line in text.splitlines():
        m = SKIPPED_LINE.match(line.strip())
        if not m:
            continue
        count, path, _lineno, reason = int(m.group(1)), m.group(2), m.group(3), m.group(4)
        key = normalise(reason)
        reasons[key] += count
        lines_seen += count
        files_by_reason.setdefault(key, set()).add(path)

print(f"head={os.environ.get('HEADPIN', 'unstamped')}")
print(f"chunks={len(gate)} chunks_reporting_skips={len(owing)} ({', '.join(owing) or 'none'})")
print(f"gate_skips_counted={gate_total} rs_skips_lines={lines_seen} rs_transcripts={len(rs_counts)}")
missing = [i for i in owing if i not in rs_counts]
mismatch = [f"{i}:gate={gate[i]}:rs={rs_counts.get(i)}" for i in owing if i in rs_counts and rs_counts[i] != gate[i]]

print("")
print("| reason (normalised) | count | example file |")
print("|---|---|---|")
for reason, count in reasons.most_common():
    example = sorted(files_by_reason[reason])[0]
    print(f"| {reason[:160]} | {count} | `{example}` |")

shown = sum(reasons.values())
if plant:
    dropped = sum(c for r, c in reasons.items() if plant in r)
    shown -= dropped
    print(f"\nPLANT_DROP={plant!r} withheld {dropped} itemized skips from the comparison")

print("")
print(f"reason_groups={len(reasons)} itemized={shown} counted={gate_total}")
if missing:
    print(f"SKIP_ITEMIZATION=INCOMPLETE no_rs_transcript_for_chunks={','.join(missing)}")
    raise SystemExit(66)
if mismatch:
    print(f"SKIP_ITEMIZATION=INCOMPLETE count_mismatch={','.join(mismatch)}")
    raise SystemExit(66)
if shown != gate_total:
    print(f"SKIP_ITEMIZATION={'INCOMPLETE' if not plant else 'RED_AS_PLANTED'} itemized={shown} counted={gate_total}")
    raise SystemExit(66 if plant else 65)
if plant:
    print("SKIP_ITEMIZATION=COMPLETE_even_with_plant_the_control_is_VACUOUS")
    raise SystemExit(66)
print("SKIP_ITEMIZATION=COMPLETE every skip the gate counted is named by a mechanism")
raise SystemExit(0)
