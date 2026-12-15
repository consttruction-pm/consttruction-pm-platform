"""Line-ending and NUL hygiene for every path SC-32 touched.

The repo normalises nothing: the checked-in files are CRLF, so a mixed file is a diff that grows on
every later edit, and a stray U+0000 (which the Edit tool refused outright once) is invisible in a
terminal. Run from the repository root; prints one row per path plus the verdict.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", newline="\n")
# Run against the checkout being measured (argv, else this file's own repo root), so a merged scratch worktree
# reports its own hygiene rather than the lane the unit was authored in.
ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[5]

out = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], capture_output=True, text=True,
                     encoding="utf-8", check=True).stdout
paths = [line[3:].strip().strip('"') for line in out.splitlines() if line[3:].strip()]
print("changed paths", len(paths))
bad = 0
for rel in paths:
    p = ROOT / rel
    if not p.is_file():
        print(f"{rel:60s}  skipped (not a file)")
        continue
    raw = p.read_bytes()
    nul = raw.count(b"\x00")
    crlf = raw.count(b"\r\n")
    lf_only = raw.count(b"\n") - crlf
    cr_only = raw.count(b"\r") - crlf
    bom = raw.startswith(b"\xef\xbb\xbf")
    rows = len(raw.splitlines())
    flags = []
    if nul:
        flags.append(f"NUL x{nul}")
    if cr_only:
        flags.append(f"CR-only x{cr_only}")
    if lf_only:
        flags.append(f"LF-only x{lf_only}")
    if bom:
        flags.append("BOM")
    if flags:
        bad += 1
    print(f"{rel:60s}  lines {rows:5d}  crlf {crlf:5d}  lf {lf_only:4d}  nul {nul}  {' '.join(flags) or 'clean'}")
print("paths", len(paths), "needing repair", bad)
print("VERDICT:", "HYGIENE RED" if bad else "HYGIENE CLEAN")
sys.exit(1 if bad else 0)
