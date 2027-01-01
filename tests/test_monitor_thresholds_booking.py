"""HS-024 - monitor-thresholds-v26's booking holds a documented product-scope PARTIAL through a clean witness.

The register's row 56 is PARTIAL by decision: its root_cause opens with `PRODUCT:` and names the scope boundary
(the shipped monitor endpoint takes no date arguments; layers 2-3 of cb39-plan.md are backend work outside line 5's
declared scope). Its CI artifact is clean - 15 scenarios, 15 pass / 0 fail, run 51735996078 on the landed HS-023
squash `287c8796e` (a main ancestor, so the certificate needs no ancestry caveat). A sync that maps "clean" straight
to VERIFIED would silently delete the decision - the inverse of HS-022's finding, where the witness AGREED with the
row's `(fixed)`. HS-024 teaches the sync to hold: status stays PARTIAL, the cause stays byte-identical (no
" (fixed)" - the cause never claimed a reproducible defect), the note states the hold, and the artifact's tally,
ids, batch/isolated and citation still follow the witness.

Offline pins here, plus one live leg that re-books the landed row over the tracked corpus and requires no byte
change (the idempotence contract HS-022's booking test already carries for its own rows).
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
SPEC = "monitor-thresholds-v26"
# The decision this unit must not let a clean witness erase (pinned verbatim where it decides the row).
SCOPE_CLAUSE = "layers 2-3 of cb39-plan.md are backend work outside line 5's declared scope"
HOLD = " Scope held: "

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


def rows():
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        return {r["spec"]: r for r in csv.DictReader(handle, delimiter="\t") if r.get("spec")}


def clean_report(head):
    """A fully valid clean artifact on `head` - the same shape the control's own synthetic uses."""
    # Two scenarios: the control's shadowed-id falsification needs a second one to shadow.
    return {
        "scenarios": [{"id": "S1", "status": "pass"}, {"id": "S2", "status": "pass"}],
        "status": "passed",
        "passed": 2,
        "failed": 0,
        "gitHead": head,
        "testedCodeSha": head,
    }


def product_scoped_row():
    """A register row shaped like row 56, over the register's own header."""
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        header = handle.readline().rstrip("\r\n").split("\t")
    cause = (
        "PRODUCT: layer 1 is delivered and the bulk fan-out is real, but Help's chosen window cannot reach the "
        "engine; " + SCOPE_CLAUSE + "."
    )
    row = [SPEC, "PARTIAL", "1", "0", "1 scenario, 1 pass / 0 fail",
           "docs/workspace/evidence/%s-somewhere" % SPEC, "1/1", "1/1", cause,
           "browser witness on an older head captured 15 pass / 0 fail; evidence docs/workspace/evidence/%s-old" % SPEC,
           "1 1"]
    return header, row


def row_line(out, spec):
    """The full tab-joined row the sync prints under its ROW banner."""
    lines = out.splitlines()
    for i, l in enumerate(lines):
        if l.startswith("ROW %s " % spec):
            assert lines[i + 1].startswith("    "), out[:400]
            return lines[i + 1][4:].split("\t")
    raise AssertionError("no ROW %s line in:\n%s" % (spec, out[:600]))


def test_a_clean_artifact_over_a_product_scoped_row_is_held_not_promoted(tmp_path):
    head = "0" * 40
    artifacts = tmp_path / ("%s-ci-%s" % (SPEC, "51735996078"))
    artifacts.mkdir()
    (artifacts / ("%s.json" % SPEC)).write_text(json.dumps(clean_report(head)), encoding="utf-8")
    header, row = product_scoped_row()
    reg = tmp_path / "register.tsv"
    reg.write_text("\n".join(["\t".join(header), "\t".join(row)]) + "\n", encoding="utf-8", newline="")

    out = run_sync(
        "--artifacts=%s" % artifacts.as_posix(), "--register=%s" % reg.as_posix(),
        "--head=%s" % head, "--run=51735996078", "--only=%s" % SPEC,
    )
    assert out.returncode == 0, (out.returncode, out.stdout[-700:], out.stderr[-400:])
    booked = row_line(out.stdout, SPEC)
    cause = "PRODUCT: layer 1 is delivered and the bulk fan-out is real, but Help's chosen window cannot reach the engine; %s." % SCOPE_CLAUSE
    assert booked[1] == "PARTIAL", booked[:3]
    assert booked[4] == "2+0-2", booked[4]
    assert booked[5] == "github-actions run 51735996078 (line5-browser-witness)", booked[5]
    assert booked[6] == "2/2" and booked[7] == "2/2", (booked[6], booked[7])
    assert booked[8] == cause, booked[8]
    assert booked[9].startswith("Scenario conversion witnessed in CI on 000000000:")
    assert HOLD in booked[9], booked[9]
    assert booked[9].count(" Previously: ") == 1, booked[9]
    assert booked[10] == "", booked[10]


def test_a_sync_that_drops_the_hold_is_caught(tmp_path):
    """Negative control: the same inputs, scored by the sync with its hold surgically removed, must go red."""
    head = "0" * 40
    artifacts = tmp_path / ("%s-ci-%s" % (SPEC, "51735996078"))
    artifacts.mkdir()
    (artifacts / ("%s.json" % SPEC)).write_text(json.dumps(clean_report(head)), encoding="utf-8")
    header, row = product_scoped_row()
    reg = tmp_path / "register.tsv"
    reg.write_text("\n".join(["\t".join(header), "\t".join(row)]) + "\n", encoding="utf-8", newline="")

    src = SYNC.read_text(encoding="utf-8")
    anchor = "const held = scopeHeld(existing) && v.clean;"
    assert src.count(anchor) == 1, "the hold's anchor is no longer unique in the instrument"
    mutant = tmp_path / "sync-mutant.mjs"
    mutant.write_text(src.replace(anchor, "const held = false;", 1), encoding="utf-8")
    # The instrument's tree guard resolves `apps/web/e2e` from its own location, so the mutant must sit in the
    # tools directory to be a faithful negative control - a scratch copy aborts before it reaches the falsification.
    planted = TOOLS / "sync-mutant-hs024.mjs"
    planted.write_text(mutant.read_text(encoding="utf-8"), encoding="utf-8", newline="")
    try:
        env = dict(os.environ)
        env["CI"] = "true"
        env["CB53_SYNC_CONTROL"] = "1"
        done = subprocess.run(
            ["node", str(planted), "--artifacts=%s" % artifacts.as_posix(),
             "--register=%s" % reg.as_posix(), "--head=%s" % head, "--run=51735996078", "--only=%s" % SPEC],
            cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, env=env,
        )
    finally:
        planted.unlink(missing_ok=True)
    assert done.returncode != 0, done.stdout[-500:]
    assert "CONTROL product_scope_hold caught=false" in done.stdout, done.stdout[-700:]
    assert "CONTROL FAIL" in done.stdout, done.stdout[-700:]


def test_the_shipped_control_refuses_the_silent_promotion(tmp_path):
    head = "0" * 40
    artifacts = tmp_path / ("%s-ci-%s" % (SPEC, "51735996078"))
    artifacts.mkdir()
    (artifacts / ("%s.json" % SPEC)).write_text(json.dumps(clean_report(head)), encoding="utf-8")
    out = run_sync(
        "--artifacts=%s" % artifacts.as_posix(), "--register=%s" % REGISTER,
        "--head=%s" % head, "--run=51735996078", "--only=%s" % SPEC, control=True,
    )
    assert out.returncode == 0, (out.returncode, out.stdout[-700:])
    assert "CONTROL product_scope_hold caught=true" in out.stdout, out.stdout[-800:]
    # HS-027 raised this instrument's floor from fourteen falsifications to nineteen, WT-002's one plus
    # HS-028's three took it to twenty-three, and WT-003's three pre-stamp readings take it to twenty-six; the
    # count is asserted because the sentence and the exit are the same claim (HS-013's guard keeps them that way).
    assert "CONTROL PASS: all 26 planted falsifications were refused" in out.stdout, out.stdout[-800:]


def booked_artifact():
    """The tracked CI artifact row 56 cites, with the run id and the head it was captured on."""
    row = rows().get(SPEC)
    assert row, "the register has no %s row" % SPEC
    found = re.search(r"github-actions run (\d+)", row["evidence_source"])
    assert found, row["evidence_source"]
    art = EVIDENCE / ("%s-ci-%s" % (SPEC, found.group(1)))
    report = art / ("%s.json" % SPEC)
    assert report.is_file(), "the row cites run %s but %s is not tracked" % (found.group(1), report)
    payload = json.loads(report.read_text(encoding="utf-8"))
    return row, found.group(1), payload, report


def test_the_landed_row_re_books_from_the_tracked_artifact_without_a_byte_change(tmp_path):
    # Scoped to the row's own ci-<run> directory: the corpus also carries the row's 2026-12-16 legacy artifact
    # (head b96c379cb), and pickReports takes the largest report per name - on the whole corpus that is the legacy
    # one, which refuses against this run's head. The row cites one run; the booking scores that run's artifact,
    # --applied onto a copy of the register, where an already-booked row must come out byte-identical.
    row, run, payload, report = booked_artifact()
    reg_copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, reg_copy)
    out = run_sync(
        "--artifacts=%s" % report.parent.as_posix(), "--register=%s" % reg_copy.as_posix(),
        "--head=%s" % payload["gitHead"], "--run=%s" % run, "--only=%s" % SPEC, "--apply",
    )
    assert out.returncode == 0, (out.returncode, out.stdout[-700:])
    assert "APPLIED 1 rows" in out.stdout and "(no byte change)" in out.stdout, out.stdout[:500]
    booked = row_line(out.stdout, SPEC)
    assert booked[1] == "PARTIAL", booked[:3]
    assert booked[4] == "15+0-15", booked[4]
    assert booked[8].startswith("PRODUCT:") and SCOPE_CLAUSE in booked[8], booked[8][:120]
    assert HOLD in booked[9], booked[9][:160]


def test_row_56_keeps_the_decision_shape_the_unit_booked():
    row, run, payload, report = booked_artifact()
    assert payload["gitHead"] == payload["testedCodeSha"] == "287c8796ef3b68d2697ac72eb602162257464486"
    assert payload["status"] == "passed" and payload["passed"] == 15 and payload["failed"] == 0
    assert run == "51735996078"
    assert row["status"] == "PARTIAL"
    assert row["scenarios"] == "15+0-15", row["scenarios"]
    assert row["batch"] == "15/15" and row["isolated"] == "15/15", (row["batch"], row["isolated"])
    assert row["evidence_source"] == "github-actions run 51735996078 (line5-browser-witness)", row["evidence_source"]
    assert row["first_failure"] == "", row["first_failure"]
    assert row["root_cause"].startswith("PRODUCT:"), row["root_cause"][:80]
    assert "(fixed)" not in row["root_cause"], row["root_cause"][-160:]
    assert SCOPE_CLAUSE in row["root_cause"], row["root_cause"][:120]
    assert HOLD in row["note"], row["note"][:200]
    assert "ids 1,2,3,4,5,6,7,8,+7" in row["note"], row["note"][:200]
    assert " Previously: browser witness on b96c379cb" in row["note"], "the superseded witness must stay named"
    assert "DOCUMENTED DIVERGENCE" in row["note"], "the divergence sentence rides the history, still visible"
    assert row["note"].count(" Previously: ") == 1, row["note"][:200]
