"""ADM-004o: land the Actions witness in THIS unit's scratch directory under the names the booking tools read.

The artifact arrives as `<harness>-witness-ci-<run_id>` (line5-browser-witness.yml:384-391), and `gh run download`
nests or flattens it depending on how many top-level entries the archive carries, so the layout is found rather than
assumed. The report the verdict step judged lives at `apps/web/e2e/artifacts/<stem>/witness.json` and the transcript
beside it as `<stem>.mjs.log`; both are copied here as `witness_ci<run>.json` / `.log`, together with the preview's own
request log, because the row's claim that one preview served all six scenarios is only checkable with the traffic.

This file began as a copy of ADM-004n's instrument and carried that unit's identity - its directory, its stem, and an
assertion about a repaint-gap figure this harness never prints. Everything below is measured against this unit's own
report: what it refuses is a head that does not match, a transcript that disagrees with the artifact about which legs
ran, and a red walk it would otherwise book as green.

Used by: `py -3 fetch_ci.py <run_id>` after line5-browser-witness.yml completes.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004o")
STEM = "adm004o-user-prefs-email-wizard-startup-v26"

run = sys.argv[1]
artifact = f"{STEM}.mjs-witness-ci-{run}"
dest = OUT / f"ciart{run}"
if dest.exists():
    shutil.rmtree(dest)
OUT.mkdir(parents=True, exist_ok=True)
got = subprocess.run(["gh", "run", "download", run, "--name", artifact, "-D", str(dest)],
                     cwd=REPO, capture_output=True, text=True)
assert got.returncode == 0, (got.stdout + got.stderr)[-600:]

base = next((p for p in [dest, *sorted(dest.iterdir())] if (p / "apps/web/e2e/artifacts").is_dir()), None)
assert base, sorted(str(p.relative_to(dest)) for p in dest.rglob("*"))[:20]
base = base / "apps/web/e2e/artifacts"
src_json = base / STEM / "witness.json"
src_log = base / f"{STEM}.mjs.log"
assert src_json.is_file(), sorted(str(p.relative_to(base)) for p in base.rglob("*"))[:20]
assert src_log.is_file() and src_log.stat().st_size > 200, src_log

dst_json, dst_log = OUT / f"witness_ci{run}.json", OUT / f"witness_ci{run}.log"
shutil.copyfile(src_json, dst_json)
shutil.copyfile(src_log, dst_log)
src_prev = base / "preview-server.log"
assert src_prev.is_file() and src_prev.stat().st_size > 200, src_prev
dst_prev = OUT / f"preview_ci{run}.log"
shutil.copyfile(src_prev, dst_prev)

report = json.loads(dst_json.read_text(encoding="utf-8"))
log = dst_log.read_text(encoding="utf-8", errors="replace")
marks = re.findall(r"^\s*(PASS|FAIL)\s+(\S+)\.\s", log, re.M)
total = report["passed"] + report["failed"]
print(f"run {run}: {dst_json.name} ({dst_json.stat().st_size} B) + {dst_log.name} ({dst_log.stat().st_size} B) "
      f"+ {dst_prev.name} ({len(dst_prev.read_text(encoding='utf-8', errors='replace').splitlines())} preview lines)")
print(f"  status {report['status']}, passed {report['passed']} failed {report['failed']} of {total}, "
      f"exceptions {len(report.get('exceptions', []))}, consoleErrors {len(report.get('consoleErrors', []))}, "
      f"apiFailures {len(report.get('apiFailures', []))}")
print(f"  gitHead {report['gitHead'][:9]} == testedCodeSha {report['testedCodeSha'][:9]}: "
      f"{report['gitHead'] == report['testedCodeSha']}")
print(f"  scenario ids in the artifact: {', '.join(s['id'] for s in report.get('scenarios', []))}")
print(f"  transcript marks {len(marks)}: {', '.join(f'{s}{i}' for s, i in marks)}")
for field in ("prefWrites", "prefReads", "otherWrites", "sessionWrites", "screenshots"):
    value = report.get(field)
    print(f"  {field}: {len(value) if isinstance(value, list) else value}")
for field in ("registerKeys", "wireMarkerHits", "registerCarryingWrites", "dialogsDismissedByEscape", "counters"):
    if field in report:
        print(f"  {field}: {json.dumps(report[field])[:220]}")
print(f"  noise attribution: {json.dumps(report.get('attribution', report.get('noise', {})))[:300]}")
assert report["status"] == "passed" and report["failed"] == 0, "the witness reddened; nothing to book"
assert report["gitHead"] == report["testedCodeSha"], "the walk served a preview whose head is not the tested sha"
assert len(marks) == total, f"the transcript marks {len(marks)} legs but the report holds {total}"
assert sorted(i for _, i in marks) == sorted(s["id"] for s in report["scenarios"]), \
    "transcript and artifact disagree on which scenario ids ran"
assert not report.get("exceptions") and not report.get("consoleErrors"), "the walk carried runtime noise"
print(f"FETCHED {run}")
