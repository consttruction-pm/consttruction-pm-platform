#!/usr/bin/env python3
"""Re-union the chunk transcripts with the repaired instrument and append the corrected record to suite.log.

The driver appended a union that reported zeros and "NO SUMMARY LINE" for all 23 chunks. That block stays in the
log untouched: it is the evidence for the instrument defect, and overwriting it would erase the thing being
documented. This script appends the revision-3 union after it, with the cause, the independent recount, and the
negative controls that show the new numbers are not vacuous.
"""

import json
import pathlib
import re
import subprocess
import sys
import datetime

ROOT = pathlib.Path("C:/Users/SAAM FF/Documents/GitHub/cubi-util002c")
BUNDLE = ROOT / "docs/workspace/evidence/tools005-summary-periods-2026-12-16"
SUITE = BUNDLE / "suite"
LOG = SUITE / "suite.log"
TOOL = BUNDLE / "tools/tools005-suite-sum.mjs"
CONTROL = ROOT / "e2e-tmp/control-suite-sum-rev3.mjs"
GATES = BUNDLE / "gates"

if not LOG.exists():
    print("REFUSE no suite log")
    sys.exit(66)
existing = LOG.read_text(encoding="utf8", errors="replace")
if "instrument revision 3 re-union" in existing:
    print("REFUSE the corrected union is already appended")
    sys.exit(65)
if "SUITE_FINISHED failed=0" not in (SUITE / "suite.runner.out").read_text(encoding="utf8", errors="replace"):
    print("REFUSE the runner stdout has no green terminal marker")
    sys.exit(65)
if len(re.findall(r"^chunk=\d+_exit=0$", existing, re.M)) != 23:
    print("REFUSE the log does not carry 23 green chunk exits")
    sys.exit(65)

# 1. the union itself, run from the repo root so the instrument can read the test sources it must vouch for
proc = subprocess.run(["node", str(TOOL), str(SUITE).replace("\\", "/")], cwd=ROOT, capture_output=True, text=True)
if proc.returncode != 0:
    print("REFUSE union exited", proc.returncode, proc.stderr[:400])
    sys.exit(65)
union = proc.stdout
verdict = (re.search(r"SUITE_SUM_VERDICT=(\w+)", union) or [None, "missing"])[1]
data = json.loads(union[: union.rindex("SUITE_SUM_VERDICT")])
if verdict != "partition_ok":
    print("REFUSE verdict", verdict)
    sys.exit(65)

# 2. an independent recount: read the per-chunk tally lines again without the instrument's parser
recount = {"passed": 0, "skipped": 0, "failed": 0}
for name in sorted(p.name for p in (SUITE / "logs").glob("chunk-*.txt")):
    text = (SUITE / "logs" / name).read_text(encoding="utf8", errors="replace")
    lines = [l for l in text.splitlines() if re.match(r"^\d[\d,]* (passed|failed|error)", l) or re.match(r"^\d[\d,]* passed, ", l)]
    if not lines:
        print("REFUSE no tally line in", name)
        sys.exit(65)
    t = lines[-1]
    for key in recount:
        m = re.search(rf"(\d[\d,]*) {key}", t)
        recount[key] += int(m.group(1).replace(",", "")) if m else 0
if recount != {"passed": data["passed"], "skipped": data["skipped"], "failed": data["failed"]}:
    print("REFUSE independent recount disagrees", recount, {k: data[k] for k in recount})
    sys.exit(65)

# 3. the negative controls for the repaired parser
ctrl = subprocess.run(["node", str(CONTROL)], cwd=ROOT, capture_output=True, text=True)
ctrl_text = ctrl.stdout + ctrl.stderr
if "controls_failed=0" not in ctrl_text or ctrl.returncode != 0:
    print("REFUSE controls did not pass")
    print(ctrl_text[-1500:])
    sys.exit(65)
(GATES / "tools005-suite-sum-control.txt").write_text(
    f"# negative control for tools005-suite-sum.mjs revision 3, run {datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
    f"# the instrument is driven against throwaway copies of the real transcripts; the copies are deleted by the control itself\n"
    + ctrl_text,
    encoding="utf8",
)

now = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
block = []
block.append("")
block.append(f"=== instrument revision 3 re-union, appended {now} ===")
block.append(
    "cause: the driver's own union call used tools005-suite-sum.mjs, whose summary regex matched only pytest's "
    "decorated '==== N passed in Xs ====' line. The partition runner invokes pytest with -q, which prints the tally "
    "bare, so all 23 transcripts reported NO SUMMARY LINE and the union printed zeros with errors=23 and sum_exit=0. "
    "The zeros were the symptom; the assumption about pytest's output form was the defect."
)
block.append(
    f"independent_recount: passed={recount['passed']} skipped={recount['skipped']} failed={recount['failed']} "
    "read from the per-chunk tally lines by a second parser (python, this script) instead of the instrument's own."
)
block.append(
    f"partition: collected={data['collected_total']} node ids in lists/ids-from-tree.txt + "
    f"module_level_skips={data['module_skip_files']} files that yield no node id = executed={data['reported_total']}. "
    "The 40 module-level skips are 39 tests/integration/*_postgres_live / *_postgres_* files that skip at import for "
    "want of a DSN plus tests/validation/test_pmcontrols_oracle.py, which calls pytest.importorskip('pmcontrols') and "
    "the package is not installed here. The instrument proves each of the 40 carries a module-level skip and refuses "
    "the union if any unlisted file lacks one."
)
block.append(
    "controls: gates/tools005-suite-sum-control.txt — decorated rewrite reproduces the same pass total (so both tally "
    "forms parse), a planted extra pass in chunk-06 is refused as partition_bad, and a planted uncollected file "
    "(tests/conftest.py) is refused instead of being absorbed as a module skip. Without those two reds the green "
    "verdict would be vacuous."
)
block.append(union.strip())
block.append(
    "SUITE_FINISHED failed=0"
)
block.append(
    "note: that marker is the driver's stdout terminal line, captured in suite/suite.runner.out; the log's own final "
    "measurement line is suite_end= with failed=0 above. It is repeated here so a reader of this file sees the "
    "terminal verdict and its provenance together."
)
with LOG.open("a", encoding="utf8", newline="\n") as fh:
    fh.write("\n".join(block) + "\n")
(SUITE / "union-rev3.json").write_text(union, encoding="utf8", newline="\n")

print(f"appended=1 union_verdict={verdict} passed={data['passed']} skipped={data['skipped']} failed={data['failed']} "
      f"subtests={data.get('subtests')} collected={data['collected_total']} module_skips={data['module_skip_files']} "
      f"executed={data['reported_total']} wallclock={data['wallclock']}")
print(f"control_written={GATES / 'tools005-suite-sum-control.txt'}")
print("SUITE_SUM_CLOSE_EXIT=0")
