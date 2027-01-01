"""ENG-KEY-K023b - the dissolve row's VERIFIED claim belongs to the CI artifact, and this file keeps it there.

The harness `apps/web/e2e/dissolve-v26.mjs` walked its eight §6 scenarios locally on 2026-12-31, and the census
pinned its name in `UNREGISTERED_BASELINE` rather than letting a local transcript become a register row: the
ledger's rows are scored by `docs/qa/tools/v26-help-parity-audit/scenario-register-row-sync.mjs` from a retained
`line5-browser-witness` artifact, and a number typed from a developer machine is the claim that instrument exists to
refuse. The owner then approved the dispatch, so run 52977935628 tested the branch head the harness landed on
(`0bef0fc1d`) through that workflow's `sha` input, and its report is committed beside this row. The pin shrank in the
same commit that wrote the row.

What is pinned offline here is the chain, not the arithmetic:

  * the pack the row cites is the CI witness, stamped `gitHead` == `testedCodeSha` == the landed head, and clean on
    every counter the sync reads (scenario list, declared passed/failed, `status`, and the three noise lists plus
    their unclaimed halves);
  * re-scoring that pack over the register's own bytes changes nothing, so the row is the artifact's output rather
    than a transcription of it;
  * the local rehearsal cannot book the row - pointed at the CI head it is refused - while still agreeing with the
    CI leg scenario-for-scenario, which is what makes the two packs one measurement rather than two different tests;
  * the run id in the row resolves in the captured map HS-016 keeps, with the workflow's own name and a `success`
    conclusion, and the map's `head_sha` is stated for what it is: the dispatched ref's tip, not the tested code;
  * the harness the row certifies is still the byte that run executed;
  * and the instrument's own nineteen falsifications still refuse over this artifact.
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
RUN_MAP = TOOLS / "register-run-claims.json"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
EVIDENCE = REPO / "docs/workspace/evidence"
HARNESS = REPO / "apps" / "web" / "e2e" / "dissolve-v26.mjs"
SPEC = "dissolve-v26"
# The head this unit's witness was dispatched at: the branch commit that landed the harness.
HEAD = "0bef0fc1dceed8b760357560da431359f700fdad"
RUN = "52977935628"
# The main tip the branch carried, stamped on the local rehearsal pack. Pinned because the difference between these
# two heads is the whole reason the rehearsal was not bookable.
REHEARSAL_HEAD = "3aefe9b1c38bd8ca57aafd8c7518c2c20f1c9c1a"
PACK = EVIDENCE / ("%s-ci-%s" % (SPEC, RUN))
REHEARSAL = EVIDENCE / ("%s-2026-12-31" % SPEC)
FRAMES = [
    "01-edit-dissolve-reach.png",
    "02-alt-e-o-confirm.png",
    "03-precondition-enabled-disabled.png",
    "04-refusal-with-help-reason.png",
    "05-dissolved-network.png",
    "07-persisted-dissolve.png",
    "08-fa-rtl-dissolve.png",
]
# Scenario 06 reads the durable audit trail out of the served store, so it has no screenshot; the seven frames are
# what the harness's own `screenshots` list publishes, and leg 2 checks the list against the files on disk.
SCENARIO_IDS = ["01", "02", "03", "04", "05", "06", "07", "08"]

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


def rows(path=REGISTER):
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["spec"]: r for r in csv.DictReader(handle, delimiter="\t") if r.get("spec")}


def row_line(out, spec):
    """The full tab-joined row the sync prints under its ROW banner."""
    lines = out.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("ROW %s " % spec):
            assert lines[i + 1].startswith("    "), out[:400]
            return lines[i + 1][4:].split("\t")
    raise AssertionError("no ROW %s line in:\n%s" % (spec, out[:600]))


def git(*args):
    return subprocess.run(
        ["git", "-C", str(REPO), *[str(a) for a in args]],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def ci_report():
    report = PACK / "report.json"
    assert report.is_file(), "the row cites run %s and no artifact is tracked at %s" % (RUN, report)
    return json.loads(report.read_text(encoding="utf-8"))


def test_the_pack_the_row_cites_is_a_clean_ci_witness_on_the_landed_head():
    payload = ci_report()
    assert payload["gitHead"] == payload["testedCodeSha"] == HEAD, (
        payload["gitHead"], payload["testedCodeSha"])
    assert payload["kind"] == SPEC and payload["registerKey"] == "K023", payload["registerKey"]
    assert payload["status"] == "passed" and payload["passed"] == 8 and payload["failed"] == 0
    assert [s["id"] for s in payload["scenarios"]] == SCENARIO_IDS
    assert all(s["status"] == "pass" for s in payload["scenarios"])
    # The counters the sync reads, and the noise the verdict gate reads: empty on every collector, claimed or not.
    for key in ("exceptions", "consoleErrors", "apiFailures"):
        assert payload[key] == [], "%s carries %d entries" % (key, len(payload[key]))
    for key in ("unclaimedApiFailures", "unclaimedConsoleErrors", "unclaimedExceptions"):
        assert payload[key] == [], "%s is not empty" % key
    assert payload["noiseAttribution"]["apiFailures"]["unclaimed"] == 0
    assert payload["noiseAttribution"]["consoleErrors"]["unclaimed"] == 0
    assert payload["noiseAttribution"]["exceptions"]["unclaimed"] == 0
    # Two API failures did happen and both are the harness's own refusals, claimed by name: scenario 04 asks the
    # served route to dissolve an activity Help says cannot be dissolved, and presses GET on a POST-only family.
    assert len(payload["rawApiFailures"]) == len(payload["claimedApiFailures"]) == 2
    assert payload["screenshots"] == FRAMES, payload["screenshots"]
    assert sorted(p.name for p in PACK.iterdir()) == sorted(FRAMES + ["report.json"]), sorted(
        p.name for p in PACK.iterdir())


def test_the_row_is_the_sync_output_over_that_pack_and_not_a_typing_of_it(tmp_path):
    row = rows()[SPEC]
    assert row["status"] == "VERIFIED"
    assert row["scenarios"] == "8+0-8", row["scenarios"]
    assert row["passed"] == "8" and row["failed"] == "0", (row["passed"], row["failed"])
    assert row["batch"] == "8/8" and row["isolated"] == "8/8", (row["batch"], row["isolated"])
    assert row["evidence_source"] == "github-actions run %s (line5-browser-witness)" % RUN
    assert row["note"].startswith("New harness witnessed in CI on 0bef0fc1d: 8 scenarios, 8 pass / 0 fail")
    assert "ids 01,02,03,04,05,06,07,08" in row["note"], row["note"]
    assert " Previously: " not in row["note"], "this is the row's first booking, so it supersedes nothing"
    assert row["first_failure"] == "", row["first_failure"]
    assert row["root_cause"] == "verified-ci-witness", row["root_cause"]

    copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, copy)
    out = run_sync(
        "--artifacts=%s" % PACK.as_posix(), "--register=%s" % copy.as_posix(),
        "--head=%s" % HEAD, "--run=%s" % RUN, "--only=%s" % SPEC, "--apply",
    )
    assert out.returncode == 0, (out.returncode, out.stdout[-700:], out.stderr[-300:])
    assert "APPLIED 1 rows" in out.stdout and "(no byte change)" in out.stdout, out.stdout[-500:]
    assert rows(copy)[SPEC] == row, {
        k: (rows(copy)[SPEC][k][:200], row[k][:200]) for k in row if rows(copy)[SPEC][k] != row[k]
    }


def test_the_local_rehearsal_cannot_book_the_row(tmp_path):
    """The defect the census pin existed for, demonstrated on this row: a green local run is not a CI witness.

    Pointed at the rehearsal pack with the head this unit landed on, the sync has to refuse rather than score 8/8
    off bytes the CI never ran. `--run` is unchanged, which is the shape that would have let a transcript pass:
    only the head pin stands between the two packs, so the pin is what this leg tests.
    """
    rehearsal = json.loads((REHEARSAL / "report.json").read_text(encoding="utf-8"))
    assert rehearsal["gitHead"] == rehearsal["testedCodeSha"] == REHEARSAL_HEAD
    copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, copy)
    out = run_sync(
        "--artifacts=%s" % REHEARSAL.as_posix(), "--register=%s" % copy.as_posix(),
        "--head=%s" % HEAD, "--run=%s" % RUN, "--only=%s" % SPEC, "--apply",
    )
    assert out.returncode == 1, (out.returncode, out.stdout[-700:])
    assert "REFUSE" in out.stdout and "is not the witnessed head" in out.stdout, out.stdout[-700:]
    assert "SYNC FAIL refusing to write 0 row(s)" in out.stdout, out.stdout[-400:]
    assert rows(copy)[SPEC] == rows()[SPEC], "a refused sync must leave the register alone"


def without_clock(value):
    """A leg's claim with the wall clock taken out: `at` and `occurred_at` are host facts, not findings."""
    if isinstance(value, dict):
        return {k: without_clock(v) for k, v in value.items() if k not in ("at", "occurred_at")}
    if isinstance(value, list):
        return [without_clock(v) for v in value]
    return value


def test_the_ci_leg_and_the_rehearsal_agree_leg_for_leg():
    """One measurement, two hosts: the CI run reproduced the local walk rather than running a different test."""
    ci = ci_report()
    local = json.loads((REHEARSAL / "report.json").read_text(encoding="utf-8"))
    assert [s["name"] for s in ci["scenarios"]] == [s["name"] for s in local["scenarios"]]
    assert [s["status"] for s in ci["scenarios"]] == [s["status"] for s in local["scenarios"]]
    # The claims each leg records, minus the host facts that cannot match (ports, timestamps, commit ids).
    for a, b in zip(ci["scenarios"], local["scenarios"]):
        assert without_clock(a) == without_clock(b), a["id"]
    for key in ("subject", "unlinkable", "initial", "afterReload", "final", "scope", "contract", "help", "command"):
        assert ci[key] == local[key], key
    # The durable trail both legs read, and the write each leg asked for: the port and the replay uuid are host
    # facts, so the paths, the scenario each belongs to and the dialog texts are what has to agree.
    assert [w["scenario"] for w in ci["writes"]] == [w["scenario"] for w in local["writes"]], "writes"
    assert [w["url"].split("/api/", 1)[1] for w in ci["writes"]] == [
        w["url"].split("/api/", 1)[1] for w in local["writes"]
    ], "write paths"
    assert [d["message"] for d in ci["dialogs"]] == [d["message"] for d in local["dialogs"]], "dialogs"
    assert [d["accept"] for d in ci["dialogs"]] == [d["accept"] for d in local["dialogs"]], "dialog answers"
    assert ci["generatedAt"] != local["generatedAt"], "the two packs are the same file, not two runs"


def test_the_run_the_row_cites_resolves_in_the_captured_map():
    payload = json.loads(RUN_MAP.read_text(encoding="utf-8"))
    entry = payload["runs"].get(RUN)
    assert entry, "the row cites run %s, which HS-016's map does not resolve" % RUN
    assert entry["status"] == "completed" and entry["conclusion"] == "success", entry
    assert entry["name"] == "Line 5 browser witness (full-stack preview)", entry["name"]
    assert entry["event"] == "workflow_dispatch", entry["event"]
    # Stated rather than smoothed over: for a dispatch the API's head_sha is the ref the workflow file came from
    # (main's tip), while the code under test is the `sha` input, which is what the report stamps as `gitHead` and
    # `testedCodeSha` from the runner's own checkout. The row cites the head the report names, and the map entry is
    # what proves the run exists and ended green.
    assert entry["head_sha"] == REHEARSAL_HEAD, entry["head_sha"]
    assert ci_report()["gitHead"] == HEAD != entry["head_sha"], (
        "the row's head claim has to come from the report's stamp, not from the map's dispatch ref")


def test_the_harness_the_row_certifies_is_the_byte_the_run_witnessed():
    """HS-016's harvest reading, taken on this row's own head even though the run is green."""
    assert HARNESS.is_file(), "the harness the row is named for is gone from the tree"
    exists = git("cat-file", "-e", "%s^{commit}" % HEAD)
    if exists.returncode != 0:
        pytest.skip("this clone cannot open %s, so byte-identity has no subject to diff here" % HEAD[:9])
    moved = git("diff", "--quiet", HEAD, "--", "apps/web/e2e/dissolve-v26.mjs")
    assert moved.returncode == 0, (
        "apps/web/e2e/dissolve-v26.mjs has moved off the head run %s tested, so the row needs a fresh dispatch "
        "rather than a re-typed number: %s" % (RUN, moved.stdout[:300]))


def test_the_census_pin_shrank_in_the_same_move_that_wrote_the_row():
    from test_e2e_harness_register_census import UNREGISTERED_BASELINE

    assert SPEC not in UNREGISTERED_BASELINE, (
        "%s is registered now, so the census pin must not name it: the pin is the list of harnesses with no row"
        % SPEC)
    assert SPEC in rows(), "the pin is empty for this name but the register has no row to replace it"
    # The other direction of the same ratchet, stated for this row: the harness is a file the witness workflow
    # discovers, so a deleted row would make the census red rather than quietly narrower.
    assert HARNESS.name.endswith("-v26.mjs")
    assert len(UNREGISTERED_BASELINE) == 3, (
        "the residue this file booked by name changed shape: %s" % UNREGISTERED_BASELINE)


def test_the_instruments_own_falsifications_still_refuse_over_this_artifact(tmp_path):
    out = run_sync(
        "--artifacts=%s" % PACK.as_posix(), "--register=%s" % REGISTER.as_posix(),
        "--head=%s" % HEAD, "--run=%s" % RUN, "--only=%s" % SPEC, control=True,
    )
    assert out.returncode == 0, (out.returncode, out.stdout[-900:], out.stderr[-300:])
    assert "CONTROL PASS: all 20 planted falsifications were refused" in out.stdout, out.stdout[-900:]
    # The artifact this row rests on is the one the falsifications are planted into, so a control that skipped it
    # for want of a report would read as a pass it never measured.
    assert "CONTROL foreign_gitHead caught=true" in out.stdout, out.stdout[-900:]


def test_the_row_is_one_line_of_the_headers_own_shape():
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        header = handle.readline().rstrip("\r\n").split("\t")
        lines = [l for l in handle.read().replace("\r\n", "\n").split("\n") if l.strip()]
    booked = [l for l in lines if l.split("\t")[0] == SPEC]
    assert len(booked) == 1, "the register carries %d rows for %s" % (len(booked), SPEC)
    cells = booked[0].split("\t")
    assert len(cells) == len(header) == 11, (len(cells), len(header))
    assert re.fullmatch(r"\d+\+\d+-\d+", cells[4]), cells[4]
    assert cells[4] == "%s+%s-%s" % (cells[2], cells[3], int(cells[2]) + int(cells[3])), cells[4]
