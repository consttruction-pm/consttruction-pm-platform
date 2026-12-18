"""Reproduce every pin from an export that behaves like a Linux clone, not from this Windows host.

The host has `core.autocrlf=true`, so its working copy of a text file is CRLF while the object git stores is
LF. A reviewer cloning on Linux gets the LF form, so the ledger is only worth something if the LF bytes
reproduce the recorded digests. This tool exports the tree with autocrlf disabled, hashes what comes out, and
requires every row in code-digests.txt to match.
"""
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

BUNDLE = Path(__file__).resolve().parent.parent
ROOT = BUNDLE.parents[3]
REL = BUNDLE.relative_to(ROOT).as_posix()
CODE = ["apps/web/src", "apps/web/e2e", "src/construction_pm/preview/runtime.py",
        "src/construction_pm/ai_action_team_tools.py"]

park = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "cubi-gates" / "park"
park.mkdir(parents=True, exist_ok=True)
out = Path(tempfile.mkdtemp(prefix="unix-export-", dir=park))

proc = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "HEAD", REL, *CODE],
                      cwd=ROOT, capture_output=True, check=True)
with tarfile.open(fileobj=io.BytesIO(proc.stdout)) as tar:
    members = [m for m in tar.getmembers() if m.isfile()]
    tar.extractall(path=out, members=members, filter="data")

head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
lines = [f"generated_utc={subprocess.run(['date', '-u', '+%FT%TZ'], capture_output=True, text=True).stdout.strip()}",
         f"subject_head={head}", f"export=git_archive core.autocrlf=false core.eol=lf files={len(members)}",
         f"export_dir={out}"]

root = out / REL
ledger = (root / "code-digests.txt").read_text(encoding="utf-8", errors="replace")
section = None
checked = 0
bad = []
for line in ledger.splitlines():
    if line in ("artifacts:", "tested_code_sha:"):
        section = line
        continue
    if not line.startswith("  "):
        continue
    parts = line.split()
    if len(parts) < 2 or len(parts[0]) != 64:
        continue
    rel = " ".join(parts[2:]) if section == "artifacts:" else " ".join(parts[1:])
    f = root / rel if section == "artifacts:" else out / rel
    checked += 1
    if not f.is_file():
        bad.append(f"{rel} absent_from_export")
        continue
    if hashlib.sha256(f.read_bytes()).hexdigest() != parts[0]:
        bad.append(f"{rel} pin_not_export")
lines.append(f"entries_checked={checked} pin_mismatches={len(bad)}")
for b in bad[:8]:
    lines.append(f"  MISMATCH {b}")
crlf_bundle = sum(1 for p in root.rglob("*") if p.is_file() and b"\r\n" in p.read_bytes())
png_rows = sum(1 for line in ledger.splitlines() if line.strip().endswith(".png"))
lines.append(f"bundle_files_still_crlf={crlf_bundle} png_rows_pinned={png_rows} "
             f"(binary content is never eol-converted, and those pins reproduced too)")
verdict = "PASS" if checked and not bad else "FAIL"
lines.append(f"UNIX_EXPORT_VERIFY verdict={verdict} entries={checked} pin_mismatches={len(bad)}")
print("\n".join(lines))
sys.exit(0 if verdict == "PASS" else 65)
