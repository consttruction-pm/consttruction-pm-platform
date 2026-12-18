"""Print which chunks owe a skip explanation, read from their own transcripts.

The gate ran with -q, so a chunk transcript carries a count but no reasons. Only the chunks whose own summary
line reports skipped items need a -rs re-run; a chunk that reported zero skips has nothing to name, and
re-running it would burn a RAM window for nothing. A chunk with no parsable summary line is a refusal, not a
zero, because silence is not evidence of absence.
"""
import re
import sys
from pathlib import Path

work = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
logs = sorted((work / "logs").glob("chunk-[0-9][0-9].txt"))
if not logs:
    print("")
    raise SystemExit(66)

DECORATED = re.compile(r"^=+ ([^=]*\b(?:passed|failed|error)[^=]*) =+$", re.M)
PLAIN = re.compile(r"^(?!\s|=)[^\n]*\b\d[\d,]* (?:passed|failed|error)s?\b[^\n]*\bin [\d.]+s[^\n]*$", re.M)

wanted = []
for log in logs:
    text = log.read_text(encoding="utf8", errors="replace")
    tallies = DECORATED.findall(text) or PLAIN.findall(text)
    if not tallies:
        print("")
        print(f"selector_refusal={log.name} NO SUMMARY LINE", file=sys.stderr)
        raise SystemExit(66)
    tally = tallies[-1]
    m = re.search(r"(\d+) skipped", tally)
    if not m:
        continue
    if int(m.group(1)) > 0:
        wanted.append(log.stem.replace("chunk-", ""))

print(" ".join(wanted) if wanted else "none")
