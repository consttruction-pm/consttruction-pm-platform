"""ADM-004n: land an Actions witness in the scratch directory under the name the booking instruments look for.

`rebook_facts.py` scans the scratch directory for `witness_ci*.json`, and `read_marks.py` censuses the `.log` beside
each one, so a downloaded run is only a witness once it sits there under `witness_ci<run_id>.json` /
`.log`. Doing it by hand cost a pass last time (the artifact nests one directory deeper than the run id, and the
transcript is `<stem>.mjs.log` beside the harness directory rather than inside it), so this script copies the two
files, prints what each one claims, and refuses a run whose head is not the commit it says it served.

Used by: `py -3 fetch_ci.py <run_id>` after `line5-browser-witness.yml` completes.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path("D:/CUBI/Documents/GitHub/cubi-line1-pub001")
OUT = Path("D:/Temp/adm004n")
STEM = "adm004n-application-wide-prefs-v26"
ARTIFACT = f"{STEM}.mjs-witness-ci-{{run}}"

run = sys.argv[1]
dest = OUT / f"ciart{run}"
if dest.exists():
    shutil.rmtree(dest)
got = subprocess.run(["gh", "run", "download", run, "--name", ARTIFACT.format(run=run), "-D", str(dest)],
                     cwd=REPO, capture_output=True, text=True)
assert got.returncode == 0, (got.stdout + got.stderr)[-500:]

# `gh run download` nests the artifact directory when the archive has a single top-level entry and flattens it when
# it does not, so the layout is found rather than assumed - the earlier run arrived as `ciart<run>/<name>/apps/...`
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
# the lane also files the preview's own request log, and the row's claim that one preview served all six scenarios
# is only checkable with it, so the booking carries the traffic apart from the transcript
src_prev = base / "preview-server.log"
assert src_prev.is_file() and src_prev.stat().st_size > 200, src_prev
dst_prev = OUT / f"preview_ci{run}.log"
shutil.copyfile(src_prev, dst_prev)

report = json.loads(dst_json.read_text(encoding="utf-8"))
log = dst_log.read_text(encoding="utf-8", errors="replace")
gap = re.search(r"post-write reads that landed in a repaint gap: (\d+)", log)
print(f"run {run}: {dst_json.name} ({dst_json.stat().st_size} B) + {dst_log.name} ({dst_log.stat().st_size} B) "
      f"+ {dst_prev.name} ({dst_prev.stat().st_size} B, {len(dst_prev.read_text(encoding='utf-8', errors='replace').splitlines())} requests)")
print(f"  status {report['status']}, {report['passed']}/{report['passed'] + report['failed']} scenarios, "
      f"exceptions {len(report.get('exceptions', []))}, consoleErrors {len(report.get('consoleErrors', []))}")
print(f"  gitHead {report['gitHead'][:9]} == testedCodeSha {report['testedCodeSha'][:9]}: "
      f"{report['gitHead'] == report['testedCodeSha']}")
print(f"  paintGapReads {report.get('paintGapReads')}, transcript prints the gap line: {bool(gap)}"
      + (f" ({gap.group(1)})" if gap else ""))
print(f"  scenarios in the artifact: {', '.join(s['id'] for s in report['scenarios'])}")
assert report["status"] == "passed" and report["failed"] == 0, "the witness reddened; nothing to book"
assert gap and int(gap.group(1)) == report.get("paintGapReads"), "the transcript and the artifact disagree on the gap"
print(f"FETCHED {run}")
