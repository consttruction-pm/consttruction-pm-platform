"""HS-023: a witness is booked to the harness its own name states, never to a shorter name contained in it.

`pickReports` used to take the first harness in `HARNESS` order that merely *started* a report's basename or
*contained* its directory name, and `HARNESS` is hand-listed names first and then the tree's names sorted - so the
order decided ownership and a short name listed early claimed a longer name's artifact. That is not hypothetical; both
mis-books below were measured as dry runs against tracked artifacts before the fix:

* `--artifacts=docs/workspace/evidence/monitor-thresholds-v26-2026-12-16 --only=thresholds-v26` printed
  `ROW thresholds-v26 … scenarios=15+0-15 … source=monitor-thresholds-v26.json` over a row that reads `17+0-17`, then
  `GREEN: every rewritten row traces to an artifact whose gitHead equals the witnessed head`.
* A copy of `register-context-menus-v26-2026-11-13/contract.json` with its declared counters made truthful
  (`passed 65 -> 9`) booked `ROW context-menus-v26 … scenarios=9+0-9` over a row reading `95+0-95`.

Six such substring pairs exist in the tree today and four of them were safe only because of list order, so a hand-list
edit or a new tree-only harness flips them. The rule is now: a report belongs to the longest harness its file name
equals or prefixes with `-`, or the longest its directory name does, and where the two disagree the report is
contested and never booked. The instrument's control mode carries a twelfth falsification planting both misfiled
layouts, and the floor moved 11 -> 12 with it.

These tests read the tracked corpus rather than planted fixtures alone, so the pair census and the rows that must keep
booking are re-measured on whatever tree the reader has.
"""

import csv
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOLS = REPO / "docs/qa/tools/v26-help-parity-audit"
SYNC = TOOLS / "scenario-register-row-sync.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
EVIDENCE = REPO / "docs/workspace/evidence"
# The rows this unit must not cost: each books from a tracked CI artifact whose head the register names, and the
# booking is the instrument's own output (`APPLIED 1 rows … (no byte change)`), so a regression here is loud.
STILL_BOOK = ("workspace-responsive-v26", "activity-network-v26", "edit-replace-v26")

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="the register's booking instrument is a node tool",
)


def run_sync(*args, control=False, timeout=900):
    env = dict(os.environ)
    env["CI"] = "true"
    if control:
        env["CB53_SYNC_CONTROL"] = "1"
    return subprocess.run(
        ["node", str(SYNC), *[str(a) for a in args]],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
    )


def harness_names():
    """The universe the instrument itself books: its hand list plus `apps/web/e2e/*-v26.mjs`."""
    tree = {p.name[: -len("-v26.mjs")] + "-v26" for p in (REPO / "apps/web/e2e").glob("*-v26.mjs")}
    src = SYNC.read_text(encoding="utf-8", errors="replace")
    listed = set()
    block = src.split("HARNESS_NAMED", 1)
    if len(block) == 2:
        listed = set(re.findall(r'"([a-z0-9][a-z0-9-]*-v26)"', block[1].split("];", 1)[0]))
    return tree | listed


def tracked_dirs():
    """The first path segment under docs/workspace/evidence for every tracked file - the directories a report can live in."""
    out = subprocess.run(
        ["git", "-C", str(REPO), "ls-files", "docs/workspace/evidence"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    names = set()
    for line in out.stdout.splitlines():
        parts = pathlib.PurePosixPath(line).parts
        if len(parts) > 3:
            names.add(parts[3])
    return names


def rows():
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        return {r["spec"]: r for r in csv.DictReader(handle, delimiter="\t") if r.get("spec")}


def ci_artifact(spec):
    """The tracked CI artifact the row cites, with the head it was captured on - or None when the tree has none."""
    row = rows().get(spec)
    if not row:
        return None
    found = re.search(r"github-actions run (\d+)", row["evidence_source"])
    if not found:
        return None
    art = EVIDENCE / f"{spec}-ci-{found.group(1)}"
    report = art / f"{spec}.json"
    if not report.is_file():
        return None
    return art, json.loads(report.read_text(encoding="utf-8")), report


def test_no_substring_pair_claims_a_witness_it_does_not_own(tmp_path):
    """Every name collision in the universe resolves to the owner its own artifact names.

    The census is recomputed here rather than quoted, because harnesses land every week and the pair set moves with
    them; a pair with no tracked artifact is still asserted against a synthetic report by
    `test_a_report_named_for_one_harness_inside_another_harness_directory_is_contested`.
    """
    names = harness_names()
    pairs = sorted((a, b) for a in names for b in names if a != b and a in b)
    assert pairs, "the tree is expected to still carry substring collisions this rule has to survive"
    dirs = tracked_dirs()
    checked = 0
    for short, long in pairs:
        found = None
        for d in sorted(dirs):
            if d == long or d.startswith(long + "-"):
                report = EVIDENCE / d / f"{long}.json"
                if report.is_file():
                    try:
                        data = json.loads(report.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    if isinstance(data.get("scenarios"), list) and data["scenarios"]:
                        found = report
                        break
        if not found:
            continue
        checked += 1
        lay = tmp_path / f"{short}-{checked}" / f"{short}-x"
        lay.mkdir(parents=True)
        shutil.copyfile(found, lay / f"{long}.json")
        head = json.loads(found.read_text(encoding="utf-8")).get("gitHead") or "0" * 40
        r = run_sync(f"--artifacts={lay.parent}", f"--register={REGISTER}", f"--only={short}", f"--head={head}", "--run=1")
        out = r.stdout + r.stderr
        # A directory the short name can claim turns the whole layout contested - booked for nobody, short or long.
        assert f"ROW {short} " not in out and f"ROW {long} " not in out, (short, long, out[:400])
        assert f"REFUSE {short}" in out, (short, long, out[:400])
        # And the correctly-filed twin must reach the long name's own checks instead of vanishing with the refusal.
        twin = tmp_path / f"{short}-{checked}" / f"{long}-x"
        twin.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(found, twin / f"{long}.json")
        r2 = run_sync(f"--artifacts={twin.parent}", f"--register={REGISTER}", f"--only={short}", f"--head={head}", "--run=1")
        out2 = r2.stdout + r2.stderr
        assert f"ROW {short} " not in out2 and f"the reports here belong to {long}" in out2, (short, long, out2[:400])
    assert checked, "no collision pair had a tracked artifact to plant against; the census above is the tree's"


def test_a_report_named_for_one_harness_inside_another_harness_directory_is_contested(tmp_path):
    """File names the long harness, directory names the short one: neither reading can be booked."""
    names = sorted(harness_names())
    pair = next(((a, b) for a in names for b in names if a != b and a in b), None)
    assert pair, "the tree carries no collision to plant against"
    short, long = pair
    lay = tmp_path / short / (short + "-x")
    lay.mkdir(parents=True)
    (lay / f"{long}.json").write_text(
        json.dumps({
            "gitHead": "1" * 40, "testedCodeSha": "1" * 40, "status": "passed",
            "passed": 1, "failed": 0,
            "scenarios": [{"id": "01", "name": "n", "status": "pass"}],
        }),
        encoding="utf-8",
    )
    r = run_sync(f"--artifacts={tmp_path / short}", f"--register={REGISTER}", f"--only={short}", "--head=" + "1" * 40, "--run=1")
    out = r.stdout + r.stderr
    assert f"ROW {short} " not in out and f"ROW {long} " not in out, out[:400]
    assert f"REFUSE {short}" in out and "the reports here belong to" not in out, out[:400]


def test_the_rows_that_book_from_a_tracked_artifact_still_book(tmp_path):
    """The fix must not cost a single bookable row: each books as `APPLIED 1 rows … (no byte change)` onto a copy."""
    reg_copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, reg_copy)
    booked_any = False
    for spec in STILL_BOOK:
        found = ci_artifact(spec)
        if not found:
            continue
        art, data, _report = found
        booked_any = True
        run_id = re.search(r"ci-(\d+)", str(art)).group(1)
        r = run_sync(f"--artifacts={art}", f"--register={reg_copy}", f"--head={data['gitHead']}",
                     f"--run={run_id}", f"--only={spec}", "--apply")
        out = r.stdout + r.stderr
        assert "APPLIED 1 rows" in out and "(no byte change)" in out, (spec, out[:400])
        assert "the reports here belong to" not in out, (spec, out[:400])
    assert booked_any, f"none of {STILL_BOOK} has a tracked CI artifact on this tree"


def test_both_tree_mis_books_refuse_and_the_owner_keeps_its_own_check(tmp_path):
    """The two measured mis-books, re-run against whatever the tree carries.

    (a) `thresholds-v26` must not read `monitor-thresholds-v26`'s 17-scenario artifact. (b) the truthful-counter
    fixture - a copy of the tracked `contract.json` whose declared counters are made to agree with its own scenario
    list, the only state that once let the wrong name book it - must be unreachable from `context-menus-v26` and must
    reach `register-context-menus-v26`'s own checks instead.
    """
    mon = EVIDENCE / "monitor-thresholds-v26-2026-12-16"
    if (mon / "monitor-thresholds-v26.json").is_file():
        r = run_sync(f"--artifacts={mon}", f"--register={REGISTER}", "--only=thresholds-v26",
                     "--head=" + "0" * 40, "--run=1")
        out = r.stdout + r.stderr
        assert f"ROW thresholds-v26 " not in out, out[:400]
        assert "the reports here belong to monitor-thresholds-v26" in out, out[:400]
    reg_dir = EVIDENCE / "register-context-menus-v26-2026-11-13"
    src = reg_dir / "contract.json"
    assert src.is_file(), src
    data = json.loads(src.read_text(encoding="utf-8"))
    scen = data.get("scenarios") or []
    assert scen, "the fixture is expected to carry a scenario list"
    lay = tmp_path / "register-context-menus-v26-faithful"
    lay.mkdir()
    faithful = dict(data)
    faithful["passed"] = sum(1 for s in scen if s.get("status") == "pass")
    faithful["failed"] = sum(1 for s in scen if s.get("status") == "fail")
    (lay / "contract.json").write_text(json.dumps(faithful), encoding="utf-8")
    r = run_sync(f"--artifacts={lay}", f"--register={REGISTER}", "--only=context-menus-v26",
                 f"--head={data.get('gitHead') or '0' * 40}", "--run=1")
    out = r.stdout + r.stderr
    assert f"ROW context-menus-v26 " not in out, out[:400]
    assert "the reports here belong to register-context-menus-v26" in out, out[:400]
    r2 = run_sync(f"--artifacts={lay}", f"--register={REGISTER}", "--only=register-context-menus-v26",
                  f"--head={data.get('gitHead') or '0' * 40}", "--run=1")
    out2 = r2.stdout + r2.stderr
    assert "the reports here belong to" not in out2, out2[:400]


def test_control_refuses_the_sibling_collision_layout():
    """The twelfth planted falsification: both misfiled layouts book nobody, the filed twin books its own name."""
    found = None
    for spec in STILL_BOOK:
        got = ci_artifact(spec)
        if got:
            found = got
            break
    assert found, "control mode needs one tracked CI artifact to plant against"
    art, _data, _report = found
    r = run_sync(f"--artifacts={art}", f"--register={REGISTER}", f"--only={art.name.rsplit('-ci-', 1)[0]}",
                 "--head=" + "0" * 40, "--run=1", control=True)
    out = r.stdout + r.stderr
    assert "CONTROL sibling_collision_layout caught=true" in out, out[:800]
    # HS-027 raised this instrument's floor from fourteen falsifications to nineteen, WT-002's one plus
    # HS-028's three took it to twenty-three, and WT-003's three pre-stamp readings take it to twenty-six; the
    # count is asserted because the sentence and the exit are the same claim (HS-013's guard keeps them that way).
    assert "CONTROL PASS: all 26 planted falsifications were refused" in out, out[-800:]
