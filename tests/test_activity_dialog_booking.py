"""HS-025 - the two remaining prose rows book from CI artifacts, and a VERIFIED row with a PRODUCT:(fixed)
cause is never scope-held.

Rows 18 (`activity-shortcuts-v26`) and 36 (`dialog-open-state-v26`) were the register's last prose summary cells,
each VERIFIED against a 2026-12-15/16 browser witness on a non-ancestor head. HS-024's scopeHeld opened a
regression for exactly their shape: both causes open with `PRODUCT:` (and carry the register's own `(fixed)`
vocabulary), so the landed sync's clean-witness booking printed `status=PARTIAL` with a Scope-held note over row
18 - a silent downgrade of a verified row, the mirror image of the HS-024 damage. The fix requires the row to be
PARTIAL *now*: status is what carries the decision. The fourteenth falsification `verified_scope_not_held` pins
it, and the booking here rides fresh CI witnesses on the landed HS-024 squash:

- row 18: run 51747994893 green (9 scenarios, 9 pass / 0 fail, gitHead == testedCodeSha == the landed squash, a
  main ancestor so the certificate needs no ancestry caveat) - books VERIFIED 9+0-9 with the cause untouched.
- row 36: run 51748344195 red - the served head paints no element bound to `dialog.resource-codes` (the harness's
  scenario 1 assertion; the sibling activity-shortcuts run on the same infra passed, so this is product drift, not
  environment). `status "harness-error"` is the artifact's shape, refused by the verdict gate's whitelist, so the
  row books PARTIAL through `--allow-red` with the acceptance reason naming the finding for the shell owner.

Offline pins here, plus two live legs that re-book the landed rows over the tracked corpus and require no byte
change (the idempotence contract the earlier booking tests carry for their own rows)."""

import json
import os
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOLS = REPO / "docs/qa/tools/v26-help-parity-audit"
SYNC = TOOLS / "scenario-register-row-sync.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
EVIDENCE = REPO / "docs/workspace/evidence"
HEAD = "a377b993a972a1fd2213114a4aa847e39ffdae6e"
RUN18 = "51747994893"
RUN36 = "51748344195"
# Byte-identical re-booking of the red row requires the same acceptance string the landed booking used.
ALLOW_RED = (
    "line3 HS-025: the red is the row's current honest state - the served head paints no element bound to "
    "dialog.resource-codes; the binding's removal is a workspace-shell finding to explain, not an environment failure"
)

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
        return {r["spec"]: r for r in csv_dictreader(handle) if r.get("spec")}


def csv_dictreader(handle):
    import csv
    return csv.DictReader(handle, delimiter="\t")


def clean_report(head):
    return {
        "scenarios": [{"id": "S1", "status": "pass"}, {"id": "S2", "status": "pass"}],
        "status": "passed",
        "passed": 2,
        "failed": 0,
        "gitHead": head,
        "testedCodeSha": head,
    }


def verified_product_row():
    """A register row shaped like row 18 - VERIFIED with a PRODUCT:(fixed) cause - over the register's own header."""
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        header = handle.readline().rstrip("\r\n").split("\t")
    row = ["activity-shortcuts-v26", "VERIFIED", "2", "0", "2 scenarios, 2 pass / 0 fail",
           "docs/workspace/evidence/activity-shortcuts-v26-old", "2/2", "2/2",
           "PRODUCT:shortcut-search-monolingual (fixed); PRODUCT:shortcut-search-query-lost-on-repaint-and-dismissal (fixed)",
           "browser witness on an older head", ""]
    return header, row


def row_line(out, spec):
    lines = out.splitlines()
    for i, l in enumerate(lines):
        if l.startswith("ROW %s " % spec):
            assert lines[i + 1].startswith("    "), out[:400]
            return lines[i + 1][4:].split("\t")
    raise AssertionError("no ROW %s line in:\n%s" % (spec, out[:600]))


def test_a_verified_product_cause_row_books_verified_not_held(tmp_path):
    head = "0" * 40
    artifacts = tmp_path / "activity-shortcuts-v26-ci-0"
    artifacts.mkdir()
    (artifacts / "activity-shortcuts-v26.json").write_text(json.dumps(clean_report(head)), encoding="utf-8")
    header, row = verified_product_row()
    reg = tmp_path / "register.tsv"
    reg.write_text("\n".join(["\t".join(header), "\t".join(row)]) + "\n", encoding="utf-8", newline="")

    out = run_sync("--artifacts=%s" % artifacts.as_posix(), "--register=%s" % reg.as_posix(),
                   "--head=%s" % head, "--run=0", "--only=activity-shortcuts-v26")
    assert out.returncode == 0, (out.returncode, out.stdout[-700:], out.stderr[-400:])
    booked = row_line(out.stdout, "activity-shortcuts-v26")
    cause = ("PRODUCT:shortcut-search-monolingual (fixed); "
             "PRODUCT:shortcut-search-query-lost-on-repaint-and-dismissal (fixed)")
    assert booked[1] == "VERIFIED", booked[:3]
    assert booked[4] == "2+0-2", booked[4]
    assert booked[6] == "2/2" and booked[7] == "2/2", (booked[6], booked[7])
    assert booked[8] == cause, booked[8]
    assert " Scope held: " not in booked[9], booked[9][:200]
    assert " Previously: " in booked[9], booked[9][:200]


def test_a_sync_that_regresses_the_guard_is_caught(tmp_path):
    """Negative control: the same inputs, scored by the sync with HS-025's status guard surgically removed
    (the HS-024 predicate), must go red - that exact shape measured the row-18 downgrade."""
    head = "0" * 40
    artifacts = tmp_path / "activity-shortcuts-v26-ci-0"
    artifacts.mkdir()
    (artifacts / "activity-shortcuts-v26.json").write_text(json.dumps(clean_report(head)), encoding="utf-8")
    header, row = verified_product_row()
    reg = tmp_path / "register.tsv"
    reg.write_text("\n".join(["\t".join(header), "\t".join(row)]) + "\n", encoding="utf-8", newline="")

    src = SYNC.read_text(encoding="utf-8")
    anchor = ('return String(existing[1] ?? "").trim() === "PARTIAL"\n'
              '    && /^PRODUCT:/.test(String(existing[8] ?? "").trim());')
    assert src.count(anchor) == 1, "the guard's anchor is no longer unique in the instrument"
    mutant = tmp_path / "sync-mutant-hs025.py.mjs"
    mutant.write_text(src.replace(anchor, 'return /^PRODUCT:/.test(String(existing[8] ?? "").trim());', 1),
                      encoding="utf-8")
    # The instrument's tree guard resolves `apps/web/e2e` from its own location, so the mutant must sit in the
    # tools directory to be a faithful negative control - a scratch copy aborts before it reaches the falsification.
    planted = TOOLS / "sync-mutant-hs025.mjs"
    planted.write_text(mutant.read_text(encoding="utf-8"), encoding="utf-8", newline="")
    try:
        env = dict(os.environ)
        env["CI"] = "true"
        env["CB53_SYNC_CONTROL"] = "1"
        done = subprocess.run(
            ["node", str(planted), "--artifacts=%s" % artifacts.as_posix(),
             "--register=%s" % reg.as_posix(), "--head=%s" % head, "--run=0", "--only=activity-shortcuts-v26"],
            cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, env=env,
        )
    finally:
        planted.unlink(missing_ok=True)
    assert done.returncode != 0, done.stdout[-500:]
    assert "CONTROL verified_scope_not_held caught=false" in done.stdout, done.stdout[-700:]
    assert "CONTROL FAIL" in done.stdout, done.stdout[-700:]


def test_the_shipped_control_refuses_the_verified_downgrade(tmp_path):
    head = "0" * 40
    artifacts = tmp_path / "activity-shortcuts-v26-ci-0"
    artifacts.mkdir()
    (artifacts / "activity-shortcuts-v26.json").write_text(json.dumps(clean_report(head)), encoding="utf-8")
    out = run_sync("--artifacts=%s" % artifacts.as_posix(), "--register=%s" % REGISTER,
                   "--head=%s" % head, "--run=0", "--only=activity-shortcuts-v26", control=True)
    assert out.returncode == 0, (out.returncode, out.stdout[-700:])
    assert "CONTROL verified_scope_not_held caught=true" in out.stdout, out.stdout[-800:]
    # HS-027 raised this instrument's floor from fourteen falsifications to nineteen; the count is asserted because
    # the sentence and the exit are the same claim (HS-013's guard is what keeps them that way).
    assert "CONTROL PASS: all 19 planted falsifications were refused" in out.stdout, out.stdout[-800:]


def test_row_18_re_books_from_its_tracked_artifact_without_a_byte_change(tmp_path):
    row, run, payload, report = tracked_artifact("activity-shortcuts-v26", RUN18)
    reg_copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, reg_copy)
    out = run_sync("--artifacts=%s" % report.parent.as_posix(), "--register=%s" % reg_copy.as_posix(),
                   "--head=%s" % payload["gitHead"], "--run=%s" % run, "--only=activity-shortcuts-v26", "--apply")
    assert out.returncode == 0, (out.returncode, out.stdout[-700:])
    assert "APPLIED 1 rows" in out.stdout and "(no byte change)" in out.stdout, out.stdout[:500]
    booked = row_line(out.stdout, "activity-shortcuts-v26")
    assert booked[1] == "VERIFIED", booked[:3]
    assert booked[4] == "9+0-9", booked[4]
    assert booked[8].startswith("PRODUCT:") and booked[8].count("(fixed)") == 2, booked[8][:120]
    assert " Scope held: " not in booked[9], booked[9][:160]


def test_row_36_re_books_from_its_tracked_red_artifact_without_a_byte_change(tmp_path):
    row, run, payload, report = tracked_artifact("dialog-open-state-v26", RUN36)
    reg_copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, reg_copy)
    out = run_sync("--artifacts=%s" % report.parent.as_posix(), "--register=%s" % reg_copy.as_posix(),
                   "--head=%s" % payload["gitHead"], "--run=%s" % run, "--only=dialog-open-state-v26",
                   "--allow-red=%s" % ALLOW_RED, "--apply")
    assert out.returncode == 0, (out.returncode, out.stdout[-700:])
    assert "APPLIED 1 rows" in out.stdout and "(no byte change)" in out.stdout, out.stdout[:500]
    booked = row_line(out.stdout, "dialog-open-state-v26")
    assert booked[1] == "PARTIAL", booked[:3]
    assert booked[4] == "0+1-1", booked[4]
    assert "Red because" in booked[9] and ALLOW_RED in booked[9], booked[9][:200]


def test_row_18_keeps_the_verified_shape_the_unit_booked():
    row, run, payload, report = tracked_artifact("activity-shortcuts-v26", RUN18)
    assert payload["gitHead"] == payload["testedCodeSha"] == HEAD
    assert payload["status"] == "passed" and payload["passed"] == 9 and payload["failed"] == 0
    assert len(payload["scenarios"]) == 9
    assert run == RUN18
    assert row["status"] == "VERIFIED"
    assert row["scenarios"] == "9+0-9", row["scenarios"]
    assert row["batch"] == "9/9" and row["isolated"] == "9/9", (row["batch"], row["isolated"])
    assert row["evidence_source"] == "github-actions run 51747994893 (line5-browser-witness)", row["evidence_source"]
    assert row["first_failure"] == "", row["first_failure"]
    assert row["root_cause"].startswith("PRODUCT:") and row["root_cause"].count("(fixed)") == 2
    assert row["note"].startswith("Scenario conversion witnessed in CI on a377b993a:")
    assert "ids 01,02,02b,03,04,05,06,07,+1" in row["note"], row["note"][:200]
    assert " Previously: browser witness run 13 on b20b1b475" in row["note"], "the superseded witness must stay named"
    assert " Scope held: " not in row["note"], row["note"][:200]
    assert row["note"].count(" Previously: ") == 1, row["note"][:200]


def test_row_36_keeps_the_partial_shape_the_unit_booked():
    row, run, payload, report = tracked_artifact("dialog-open-state-v26", RUN36)
    assert payload["gitHead"] == payload["testedCodeSha"] == HEAD
    assert payload["status"] == "harness-error"
    assert len(payload["scenarios"]) == 1 and payload["scenarios"][0]["status"] == "fail"
    assert run == RUN36
    assert row["status"] == "PARTIAL"
    assert row["scenarios"] == "0+1-1", row["scenarios"]
    assert row["batch"] == "1/1" and row["isolated"] == "1/1", (row["batch"], row["isolated"])
    assert row["evidence_source"] == "github-actions run 51748344195 (line5-browser-witness)", row["evidence_source"]
    assert row["first_failure"] == "1: ASSERTION_FAILED: dialog.resource-codes: no element bound to the command"
    assert row["root_cause"].startswith("PRODUCT: ") and "(fixed by the per-family *ReadResult rules, CB-37)" in row["root_cause"]
    assert "Red because" in row["note"], row["note"][:200]
    assert 'status "harness-error" is not one the verdict gate accepts' in row["note"], row["note"][:300]
    assert ALLOW_RED in row["note"], row["note"][:300]
    assert " Previously: browser witness on dc88c495e" in row["note"], "the superseded green witness must stay named"
    assert row["note"].count(" Previously: ") == 1, row["note"][:200]


def tracked_artifact(spec, run):
    """The tracked CI artifact a row cites, with the run id and the head it was captured on."""
    row = rows().get(spec)
    assert row, "the register has no %s row" % spec
    citation = "github-actions run %s (line5-browser-witness)" % run
    assert row["evidence_source"] == citation, row["evidence_source"]
    art = EVIDENCE / ("%s-ci-%s" % (spec, run))
    report = art / ("%s.json" % spec)
    assert report.is_file(), "the row cites run %s but %s is not tracked" % (run, report)
    payload = json.loads(report.read_text(encoding="utf-8"))
    return row, run, payload, report
