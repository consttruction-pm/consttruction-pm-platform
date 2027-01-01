"""WT-002: a run's own death is not a scenario, and it is still a red.

`apps/web/e2e/witness-boot.mjs` is the one stamp every line-5 harness writes its artifact through, and until this
unit the crash of the walk went into the same array as the product legs. Twenty-four harnesses push that record
(census in `apps/web/e2e/witness-boot.test.mjs`, measured at main `d882de7fb`), each shaped like

    scenarios.push({ id: "<spec>-aborted", name: "the run reaches its teardown without throwing", status: "fail" })

so an artifact published a scenario no Help page and no contract request has ever named, and the register booked
it: `administration-v26` still carries "ids 01,administration-aborted" inside its quoted history, `exchange-v26`
carries "ids 01,exchange-aborted", and `tools005-summary-periods-v26` carries
"ids S1,S2,tools005-summary-periods-aborted" (all three read out of
`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv` on this tree). A reader chasing those rows hunts a product
leg that does not exist, and the `scenarios`/`first_failure` cells stop being a map of the walk.

Moving the record out of `scenarios` is only half of it, and the half that was found second. Both instruments that
read the artifact decided red from the *leg list*: `scenario-register-row-sync.mjs`'s `verdictOf` set
`clean = fail === 0 && !problems.length`, and every leg of an aborted run that crashed late does pass. Had only
the stamp changed, the booking instrument would have written a VERIFIED row over a walk that never reached its
teardown - a greener lie than the one being fixed. So `verdictOf` now reads the harness's verdict and the abort
list beside it, `ci-witness-verdict.mjs` refuses an artifact that publishes aborts, and the sync's control mode
carries the twentieth planted falsification (`aborted_run_is_not_a_witness`), which also pins the other direction:
a green report with an empty abort list still books.

These tests drive the real stamp and the two real instruments over an artifact built the way a harness builds one,
so the contract is checked end to end rather than against a fixture that only looks like the shape.
"""

from __future__ import annotations

import csv
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
BOOT = REPO / "apps" / "web" / "e2e" / "witness-boot.mjs"
TOOLS = REPO / "docs" / "qa" / "tools" / "v26-help-parity-audit"
VERDICT = TOOLS / "ci-witness-verdict.mjs"
SYNC = TOOLS / "scenario-register-row-sync.mjs"
REGISTER = REPO / "docs" / "qa" / "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"

HEAD = "1234567890abcdef1234567890abcdef12345678"
SPEC = "edit-replace-v26"  # a name the booking instrument accepts through --only and that has a live register row
DEATH_ID = f"{SPEC}-aborted"

# The register's live claims name no abort today, and this is the count of clauses the sentence is asserted over - a
# detector that read zero clauses would "pass" the same way a stamp that dropped the record would.
LIVE_ID_CLAUSES = 124
LIVE_CLAUSE = re.compile(r"\bids ([^.;\n]+)")
# The id the harnesses give their own death: `<spec>-aborted` (twenty-four of them, counted at `d882de7fb`). The
# trailing `-abort` spelling is accepted too, because it says the same thing; a leg merely named "abort" is not it.
ABORT_ID = re.compile(r"-aborted?$")

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None,
    reason="the witness stamp and both booking instruments are node tools",
)


DRIVER = """
import { writeFileSync } from "node:fs";
import { stampWitnessReport } from %(boot)s;

const [out, mode, head, spec] = process.argv.slice(2);
const scenarios = [
  { id: "01", name: "the find bar opens", status: "pass" },
  { id: "02", name: "the query repaints", status: "pass" },
];
if (mode === "aborted") {
  // Exactly what the twenty-four harnesses hand the stamp: the crash in the same list as the legs.
  scenarios.push({
    id: spec + "-aborted",
    name: "the run reaches its teardown without throwing",
    status: "fail",
    error: "PAGE_CRASHED: target closed",
  });
}
const report = {
  contract: "wt-002",
  gitHead: head,
  testedCodeSha: head,
  exceptions: [],
  consoleErrors: [],
  apiFailures: [],
  scenarios,
};
stampWitnessReport(report, scenarios);
writeFileSync(out, JSON.stringify(report, null, 2));
"""


def stamped(tmp_path: pathlib.Path, mode: str) -> dict:
    """Run the shared stamp over a harness-shaped scenario list and return the artifact it serialised."""
    script = tmp_path / "stamp-driver.mjs"
    script.write_text(DRIVER % {"boot": json.dumps(BOOT.as_uri())}, encoding="utf-8")
    out = tmp_path / f"artifact-{mode}.json"
    proc = subprocess.run(
        ["node", str(script), str(out), mode, HEAD, SPEC],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    assert proc.returncode == 0, (proc.returncode, proc.stdout[-500:], proc.stderr[-500:])
    assert out.is_file(), proc.stdout[-500:] + proc.stderr[-500:]
    return json.loads(out.read_text(encoding="utf-8"))


def live_ids_offenders(rows: list[dict]) -> tuple[int, list[tuple[str, str, list[str]]]]:
    """How many live `ids` clauses the register claims, and which of them book a harness's death as a scenario."""
    clauses = 0
    offenders: list[tuple[str, str, list[str]]] = []
    for row in rows:
        note = (row.get("note") or "").split(" Previously: ")[0]
        for found in LIVE_CLAUSE.finditer(note):
            clauses += 1
            ids = [part.strip() for part in found.group(1).split(",") if part.strip()]
            bad = [ident for ident in ids if ABORT_ID.search(ident.rstrip("."))]
            if bad:
                offenders.append((row["spec"], found.group(1).strip(), bad))
    return clauses, offenders


def test_the_stamp_publishes_the_death_apart_from_the_legs(tmp_path):
    """The artifact's leg list is the walk, and the death is published where a reader can still see it."""
    artifact = stamped(tmp_path, "aborted")
    assert [s["id"] for s in artifact["scenarios"]] == ["01", "02"], artifact["scenarios"]
    assert [a["id"] for a in artifact["aborts"]] == [DEATH_ID], artifact.get("aborts")
    assert artifact["aborts"][0]["phase"] == "teardown", "the moved record lost the reason it was moved"
    assert artifact["aborted"] == 1
    # The counters describe the leg list, because `ci-witness-verdict.mjs` recomputes them from that list and
    # refuses any other reading; and the verdict itself is the harness's, which says the walk did not finish.
    assert (artifact["passed"], artifact["failed"], artifact["status"]) == (2, 0, "failed")


def test_the_ci_verdict_gate_reads_an_aborted_run_as_red_and_a_green_one_as_green(tmp_path):
    """Both directions: the crash is refused for the reason it happened, and a clean witness still certifies."""
    stamped(tmp_path, "aborted")
    stamped(tmp_path, "green")
    out_dir = tmp_path / "aborted"
    out_dir.mkdir()
    shutil.copyfile(tmp_path / "artifact-aborted.json", out_dir / f"{SPEC}.json")
    red = subprocess.run(
        ["node", str(VERDICT), str(out_dir), f"--expect={HEAD}"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    assert red.returncode != 0, red.stdout[-600:]
    assert "aborts=1" in red.stdout, red.stdout[-600:]
    assert "status=failed" in red.stdout, red.stdout[-600:]
    assert "counter_mismatch" not in red.stdout, f"the counters stopped agreeing with the leg list: {red.stdout[-600:]}"

    green_dir = tmp_path / "green"
    green_dir.mkdir()
    shutil.copyfile(tmp_path / "artifact-green.json", green_dir / f"{SPEC}.json")
    green = subprocess.run(
        ["node", str(VERDICT), str(green_dir), f"--expect={HEAD}"],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
    )
    assert green.returncode == 0, green.stdout[-600:]
    assert "VERDICT ok" in green.stdout, green.stdout[-600:]


def test_the_booking_instrument_refuses_an_aborted_artifact_and_books_a_clean_one(tmp_path):
    """`verdictOf` used to decide from the leg list alone; over a stamped abort that was the loophole."""
    for mode in ("aborted", "green"):
        stamped(tmp_path, mode)
        lay = tmp_path / f"sync-{mode}" / f"{SPEC}-x"
        lay.mkdir(parents=True)
        shutil.copyfile(tmp_path / f"artifact-{mode}.json", lay / f"{SPEC}.json")
        proc = subprocess.run(
            ["node", str(SYNC), f"--artifacts={tmp_path / f'sync-{mode}'}", f"--register={REGISTER}",
             f"--head={HEAD}", "--run=99999999999", f"--only={SPEC}"],
            cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
            env={**os.environ, "CI": "true"},
        )
        out = proc.stdout + proc.stderr
        refusal = next((line for line in out.splitlines() if f"REFUSE {SPEC}" in line), "")
        if mode == "aborted":
            assert refusal, out[-700:]
            assert "run abort" in refusal, refusal
            assert "stamped failed" in refusal, refusal
        else:
            assert not refusal, out[-700:]
            assert f"ROW {SPEC} " in out, out[-700:]


def test_no_live_register_claim_names_an_abort():
    """The ledger is the reader's map: a live `ids` clause may only name a leg the harness actually observed.

    The three bookings quoted in this file's header put an abort in the clause, and all three survive in the row -
    inside " Previously: ", which is quoted history rather than the claim. So the rule reads the live claim only,
    and the quoted history is left alone: rewriting a row's history to make a guard green is the edit this repo
    refuses everywhere else. A clause whose tail is the register's own `+N` truncation marker is not this guard's
    business either - it names nothing at all, and HS-016's citation gate is what reads those rows.
    """
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    clauses, offenders = live_ids_offenders(rows)
    assert clauses >= LIVE_ID_CLAUSES, (
        f"only {clauses} live `ids` clauses were found, below the {LIVE_ID_CLAUSES} this rule is asserted over; "
        "the register's note column changed shape and this guard is reading nothing"
    )
    assert offenders == [], f"rows book a scenario the harness never walked: {offenders}"


def test_the_register_detector_is_not_vacuous(tmp_path):
    """A guard that cannot go red certifies nothing, so the exact defect is planted into a copy of the register."""
    text = REGISTER.read_text(encoding="utf-8")
    line = next((l for l in text.splitlines() if l.startswith(SPEC + "\t")), None)
    assert line, f"the register has no {SPEC} row to plant into"
    clause = re.search(r"\bids [^.;\n]+", line.split(" Previously: ")[0])
    assert clause, f"{SPEC}'s live claim carries no `ids` clause to plant into"
    planted_row = line.replace(clause.group(0), clause.group(0) + f",{SPEC}-aborted", 1)
    assert planted_row != line
    copy = tmp_path / "register.tsv"
    copy.write_text(text.replace(line, planted_row, 1), encoding="utf-8", newline="")
    with copy.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    clauses, offenders = live_ids_offenders(rows)
    assert [spec for spec, _clause, _bad in offenders] == [SPEC], offenders
    assert clauses >= LIVE_ID_CLAUSES, "the planted copy stopped reading as a register at all"


def test_the_stamp_is_still_the_one_choke_point_every_harness_writes_through():
    """The separation only holds because no artifact can be serialised without the stamp.

    `witness-boot.test.mjs` proves every converted harness imports and calls it; this proves the stamp itself did
    not stop publishing the fields those two instruments read, so a later edit that moves the verdict somewhere
    else is caught here as well as in CI.
    """
    source = BOOT.read_text(encoding="utf-8")
    for field in ("report.scenarios", "report.passed", "report.failed", "report.status", "report.aborts", "report.aborted"):
        assert re.search(rf"^\s*{re.escape(field)}\s*=", source, re.M), f"the stamp no longer writes {field}"
    assert re.search(r"stampWitnessReport\(report, scenarios\)", source), (
        "the stamp's signature moved; harness-selectors.test.mjs:2764 and witness-boot.test.mjs:390 pin it literally"
    )
