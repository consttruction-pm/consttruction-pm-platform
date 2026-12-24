"""ADM-004n: resolve a `scenario-register-row-sync.mjs` hunk by union, which is what that list always needs.

Both lines add harness names to the same array, so the conflict is never a choice: dropping main's entries would
un-register another line's harnesses and fail the census, dropping this unit's would leave the register row unsyncable
by `--only`. The resolution is therefore the two sides concatenated in the order they appear, with three checks rather
than one: the list holds no duplicate entry (a union that duplicated a name would score that harness twice), every
name still sits inside the array it was added to, and `node --check` still parses the file. The last is the cheap
proof that deleting three marker lines left valid JavaScript behind.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
REL = "docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs"


def resolve(path: Path) -> int:
    raw = path.read_bytes().decode("utf-8")
    assert "\r\n" in raw, "the tool is booked CRLF; a lone-LF copy would mean the checkout drifted"
    lines = raw.replace("\r\n", "\n").split("\n")
    hunks = 0
    while any(l.startswith("<<<<<<<") for l in lines):
        a = next(i for i, l in enumerate(lines) if l.startswith("<<<<<<<"))
        m = next(k for k in range(a, len(lines)) if lines[k].startswith("======="))
        z = next(k for k in range(m, len(lines)) if lines[k].startswith(">>>>>>>"))
        lines[a:z + 1] = lines[a + 1:m] + lines[m + 1:z]
        hunks += 1
    names = re.findall(r'^\s+"([a-z0-9-]+)",$', "\n".join(lines), re.M)
    dupes = {n for n in names if names.count(n) > 1}
    assert not dupes, f"the union duplicated list entries: {dupes}"
    body = "\n".join(lines)
    assert re.search(r"^const HARNESS = \[\n(?:.*\n)*?\];", body, re.M), "the union broke the array's shape"
    path.write_bytes(body.replace("\n", "\r\n").encode("utf-8"))
    text = path.read_bytes().decode("utf-8", "replace")
    assert text.count("\n") == text.count("\r\n"), path.name
    check = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True, encoding="utf-8")
    print(f"{path.name}: {hunks} hunk(s) taken as a union, {len(names)} harness names, no duplicates, "
          f"node --check exit {check.returncode}")
    print((check.stdout + check.stderr).strip()[-300:])
    assert check.returncode == 0
    assert "adm004n-application-wide-prefs-v26" in names, "this unit's harness left the list"
    return hunks


if __name__ == "__main__":
    raise SystemExit(0 if resolve(REPO / REL if len(sys.argv) < 2 else Path(sys.argv[1])) else 1)
