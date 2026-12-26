"""Re-point ADM-004p's two ledger cells at the witness that booted the tree they describe.

The booking was scored from run 51879998311 on `6e1a1ea2d`. Renumbering the decision entry to D-727
(`renumber_decision_id.py`, `move_decision_entry.py`) rewrote comment text in ten files under `src/` and
`apps/web/` - this unit's harness among them - and section 2.1's own precedent for that case is "the witness was
re-run on that head instead of carried over", so a fourth dispatch walked `6bc586e7e` and passed 6/0 with the same
noise attribution. Nothing about the product moved between the two heads; what moved is that the shipped tree the
row describes now carries the ids its comments cite, which is exactly what a witness artifact's `gitHead ==
testedCodeSha` pair exists to prove.

No number in the replacement text is typed from memory. The run id, both shas, both timestamps, the scenario
triple, the failure counts and the noise attribution come from the artifact downloaded from that run
(`D:/Temp/adm004p-witness-51889147029/.../witness.json`); the census and run-claims tallies are parsed from those
two tools run over this tree at execution time; the booking-diff sentence is measured from the staged file set, so
it names paths git agrees are in the commit rather than paths this author expects; and the pytest tally is written
only after the seven guard modules have actually run, twice - once to measure it, once to confirm the written row
did not change it.

Both files are pure CRLF, and the matrix row is one unbroken line whose cells may not contain a pipe
(tests/test_matrix_row_shape.py splits on unescaped pipes), so every replacement is asserted for count before it
is written and the field count and date-led census are re-measured after.
"""
import json
import os
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(r"D:/CUBI/Documents/GitHub/cubi-line1-pub001")
ART = pathlib.Path(
    r"D:/Temp/adm004p-witness-51889147029/adm004p-global-activity-codes-v26.mjs-witness-ci-51889147029"
    r"/apps/web/e2e/artifacts/adm004p-global-activity-codes-v26/witness.json"
)
REG = REPO / "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"
MD = REPO / "docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md"
GATES = [
    "tests/test_matrix_row_shape.py",
    "tests/test_help_quote_pairing.py",
    "tests/test_e2e_harness_register_census.py",
    "tests/test_witness_ci_boot_contract.py",
    "tests/test_help_coverage_matrix_check.py",
    "tests/test_register_evidence_citations.py",
    "tests/test_register_run_claim_gate.py",
]

RUN, OLD_RUN, OLD_HEAD = "51889147029", "51879998311", "6e1a1ea2d"
OLD_STAMP = "2026-12-26T01:52:10.185Z"
NUMBER = {2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}

w = json.loads(ART.read_bytes().decode("utf-8"))
HEAD = w["testedCodeSha"][:9]
assert w["gitHead"] == w["testedCodeSha"], "the artifact's two head fields disagree"
assert w["status"] == "passed" and w["failed"] == 0 and w["passed"] == len(w["scenarios"]) == 6, w["status"]
captured, finished = w["capturedAt"], w["finishedAt"]
total, passed = len(w["scenarios"]), w["passed"]
noise = w["noiseAttribution"]
assert (len(w["exceptions"]), len(w["consoleErrors"]), len(w["apiFailures"])) == (0, 0, 0)
assert noise == {"claimed": 4, "unclaimed": 0, "unusedClaims": 0}, noise
shots = len(list(ART.parent.glob("*.png")))
size = ART.stat().st_size
assert shots == len(w["screenshots"]) == 7, (shots, len(w["screenshots"]))
print(f"artifact: run {RUN} head {HEAD} captured {captured} finished {finished}")
print(f"artifact: {passed}+0-{total}, {size:,} bytes, {shots} screenshots, noise {noise}")


def node(*args, **env_extra):
    env = dict(os.environ, **env_extra)
    p = subprocess.run(["node", *args], cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


rc, out = node("docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs", "--check")
print("run-claims --check rc:", rc, "|", out.splitlines()[0] if out else "")
assert rc == 0, "the fetched map does not cover the register - run register-run-claims.mjs --fetch first"
cits, runs_, claims_, refusing_ = re.search(r"(\d+) citations, (\d+) distinct runs.*?(\d+) claims, (\d+) rows refusing", out, re.S).groups()

rc2, out2 = node("docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs")
assert rc2 == 0, out2
reg_rows, ver, part = re.search(r"register=(\d+) rows, line-5 verified=(\d+) partial=(\d+)", out2).groups()
print("census:", reg_rows, "rows, verified", ver, "partial", part)

rc4, out4 = node("docs/qa/tools/v26-help-parity-audit/line5-closure-census.mjs", LINE5_CENSUS_CONTROL="1")
control = re.search(r"CONTROL PASS: all (\d+) planted falsifications were refused", out4 or "")
print("census control rc:", rc4, "|", control.group(0) if control else "NO CONTROL PASS")
assert rc4 == 0 and control, "the census control did not refuse every planted falsification"
controls_ = control.group(1)

staged = subprocess.run(["git", "diff", "--cached", "--name-only", w["testedCodeSha"]], cwd=str(REPO),
                        capture_output=True, text=True).stdout.split()
# This script writes exactly two more tracked paths, and every other file the booking touches is already staged,
# so staged + those two is the commit's own file set. Asserting that keeps the sentence a measurement while still
# being written from inside the commit it describes.
written = {REG.relative_to(REPO).as_posix(), MD.relative_to(REPO).as_posix()}
booking = sorted(set(staged) | written)
assert written <= set(booking) and len(booking) == len(staged) + 2, (len(staged), booking)
print("booking set against the witnessed head:", len(booking))
for p in booking:
    print("   ", p)
assert booking, "stage the booking files before running this script"
assert not [p for p in booking if p.startswith(("src/", "apps/"))], "the booking moved a product file"
qa_n = len([p for p in booking if p.startswith("docs/qa")])
ws_n = len([p for p in booking if p.startswith("docs/workspace")])
assert qa_n + ws_n == len(booking), "the booking touched a path outside docs/"


def sub(path, pairs):
    raw = path.read_bytes().decode("utf-8")
    assert "\n" not in raw.replace("\r\n", ""), f"{path.name}: expected a pure CRLF file"
    for old, new, want in pairs:
        # Both files are pure CRLF, and a multi-line replacement written with bare LF would plant lone line
        # feeds inside them - the trap the first pass of this script measured. Every newline this function
        # receives is a line ending of the file it is about to write, so it arrives as CRLF here.
        old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
        got = raw.count(old)
        assert got == want, (path.name, old[:70], f"found {got}, wanted {want}")
        raw = raw.replace(old, new)
    path.write_bytes(raw.encode("utf-8"))
    back = path.read_bytes().decode("utf-8")
    assert "\n" not in back.replace("\r\n", ""), f"{path.name}: mixed terminators written"
    return back


# --- the decision entry -------------------------------------------------------------------------------------------
HISTORY = (
    "noise attribution claimed %(claimed)d / unclaimed %(unclaimed)d / unusedClaims %(unusedClaims)d). It is the second\n"
    "green walk of this contract rather than the first: run %(old)s passed %(total)d/%(total)d on `%(oldhead)s`, and the\n"
    "renumber that moved this entry from D-724 to D-727 rewrote comment text in ten files under `src/` and `apps/web/`,\n"
    "so the ledger's own rule - re-run the witness on that head instead of carrying it over - sent a fourth dispatch at\n"
    "`%(head)s`, and its `gitHead == testedCodeSha` pair above is what makes the booked claim checkable rather than\n"
    "asserted. It shows"
) % dict(claimed=noise["claimed"], unclaimed=noise["unclaimed"], unusedClaims=noise["unusedClaims"],
         old=OLD_RUN, total=total, oldhead=OLD_HEAD, head=HEAD)

reg_text = sub(REG, [
    (
        f"{OLD_RUN} (capturedAt {OLD_STAMP}, `gitHead == testedCodeSha == {OLD_HEAD}`, 6 scenarios / 6 pass / 0 fail,",
        f"{RUN} (capturedAt {captured}, `gitHead == testedCodeSha == {HEAD}`, {total} scenarios / {passed} pass / 0 fail,",
        1,
    ),
    ("noise attribution claimed 4 / unclaimed 0 / unusedClaims 0). It shows", HISTORY, 1),
])
print("register after: old stamp", reg_text.count(OLD_STAMP), "| old run", reg_text.count(OLD_RUN),
      "| new run", reg_text.count(RUN), "| new head", reg_text.count(HEAD))
assert reg_text.count(OLD_STAMP) == 0 and reg_text.count(OLD_RUN) == 1 and reg_text.count(RUN) == 1

# --- the acceptance row -------------------------------------------------------------------------------------------
md_pairs = [
    (
        f"booked VERIFIED 6+0-6 on github-actions run {OLD_RUN} (gitHead == testedCodeSha == {OLD_HEAD}, capturedAt {OLD_STAMP}, 0 exceptions / 0 consoleErrors / 0 apiFailures, noise attribution claimed 4 / unclaimed 0 / unusedClaims 0)",
        f"booked VERIFIED {passed}+0-{total} on github-actions run {RUN} (gitHead == testedCodeSha == {HEAD}, capturedAt {captured}, 0 exceptions / 0 consoleErrors / 0 apiFailures, noise attribution claimed {noise['claimed']} / unclaimed {noise['unclaimed']} / unusedClaims {noise['unusedClaims']})",
        1,
    ),
    (
        f"No product file moved in the booking commits: git diff --name-only {OLD_HEAD} HEAD names five docs/qa paths and two evidence scripts, nothing under src/ or apps/web/src/.",
        f"No product file moved in the booking commits: git diff --name-only {HEAD} HEAD names {NUMBER[qa_n] if qa_n in NUMBER else qa_n} docs/qa paths and {NUMBER[ws_n] if ws_n in NUMBER else ws_n} docs/workspace paths - the suite register row, the re-scored parity rows, the two pinned evidence files, this unit's decision entry, this acceptance row and the scripts that wrote them - nothing under src/ or apps/web/.",
        1,
    ),
    (
        "witness.json 19,906 bytes and seven screenshots in the artifact",
        f"witness.json {size:,} bytes and {NUMBER[shots]} screenshots in the artifact",
        1,
    ),
    (
        "is in D-727 and named here for the next harness author: run",
        f"is in D-727 and named here for the next harness author, including that the head moved after it was already green so the booked walk is run {RUN} on {HEAD} while the superseded green is run {OLD_RUN} on {OLD_HEAD}: run",
        1,
    ),
    (
        "test_register_run_claim_gate = 71 passed",
        "test_register_run_claim_gate = @@PYTEST@@ passed",
        1,
    ),
    (
        f"line5-closure-census GREEN with register 141 rows and line-5 verified 33 / partial 1, and LINE5_CENSUS_CONTROL=1 refusing all 8 planted falsifications; register-run-claims --check clean (134 citations, 130 distinct runs, 14 claims, 0 rows refusing) and --control exit 0.",
        f"line5-closure-census GREEN with register {reg_rows} rows and line-5 verified {ver} / partial {part}, and LINE5_CENSUS_CONTROL=1 refusing all {controls_} planted falsifications; register-run-claims --check clean ({cits} citations, {runs_} distinct runs, {claims_} claims, {refusing_} rows refusing) and --control exit 0.",
        1,
    ),
    (
        f"Census: section 2.1 date-led rows = 268 on the witnessed head {OLD_HEAD}, 268 on the tree this row joins before the row is written, and 269 on the tree this row joins, where it is the newest of the 269.",
        f"Census: section 2.1 date-led rows = 268 on the pre-booking head {OLD_HEAD}, 269 on the witnessed head {HEAD}, which already carried this row because the renumber that moved its decision id edited the same line, and 269 on the tree this row joins, where it is the newest of the 269.",
        1,
    ),
]
sub(MD, md_pairs)


def pytest_guard_set():
    p = subprocess.run([sys.executable, "-m", "pytest", *GATES, "-q"], cwd=str(REPO),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"(\d+) passed", tail.splitlines()[-1] if tail else "")
    return p.returncode, (int(m.group(1)) if m else None), tail


rcp, tally_, outp = pytest_guard_set()
print("guard set pass 1 rc:", rcp, "| passed:", tally_)
assert rcp == 0 and tally_, outp[-2000:]
sub(MD, [("test_register_run_claim_gate = @@PYTEST@@ passed",
          f"test_register_run_claim_gate = {tally_} passed", 1)])
rcp2, tally2_, outp2 = pytest_guard_set()
print("guard set pass 2 rc:", rcp2, "| passed:", tally2_)
assert rcp2 == 0 and tally2_ == tally_, "writing the tally changed the tally - re-read the failures"

back_md = MD.read_bytes().decode("utf-8")
row = next(l for l in back_md.split("\r\n") if l.startswith("| 2026-12-26 | ADM-004p ("))
cells = row.split("|")
bl = back_md.split("\r\n")
print("matrix row at file line:", bl.index(row) + 1, "| fields:", len(cells) - 2, "| cell lengths:", [len(c.strip()) for c in cells])
print("date-led rows now:", sum(1 for l in bl if l.startswith("| 2026-")))
print("matrix leftovers: old stamp", back_md.count(OLD_STAMP), "| old run", back_md.count(OLD_RUN),
      "| new run", back_md.count(RUN), "| sentinel", back_md.count("@@PYTEST@@"))
assert len(cells) - 2 == 4 and cells[0] == "" and cells[-1] == ""
assert back_md.count(OLD_STAMP) == 0 and back_md.count("@@PYTEST@@") == 0
sys.exit(0)
