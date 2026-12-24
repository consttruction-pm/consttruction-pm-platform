"""HS-016: the register's run citations are read back, and the reader is proved able to refuse.

The register (`docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv`) is the line's attestation surface, and until this
unit nothing re-read its own citations. `scenario-register-row-sync.mjs` scores an artifact it is handed; no
instrument asked whether the run a row names still exists, whether it ended green, and whether the harness it
witnessed is the harness that ships. Measured here on 2026-12-24 against the live Actions API: 106 distinct runs
cited, and six rows resting on a run that did not conclude success - five of them (`chart-box-v26`,
`reports-cascade-v26`, `resource-explorer-v26`, `summarize-v26`, `tools005-summary-periods-v26`) booked
`github-actions run 50447520244`, whose head `0051a8f64` predates CB-50's `1a18a26e1` editing every one of those five
harnesses, and one (`external-applications-v26`) on CI's own red leg 51328485595. `docs/workspace/evidence/
line3-hs016-run-claim-gate-2026-12-24/witness.md` carries the drift numbers per file.

The tool refuses on nine claims. Four tests below: the tool must fail every planted falsification (`--control`); the
register as landed must pass the census (`--check`, offline, against the captured map); flipping one booked row back
to VERIFIED must make it refuse again; and the parser must not be quietly reading nothing.
"""

import csv
import json
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
RUN_MAP = TOOL.parent / "register-run-claims.json"

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="node and git are needed to run the register gate",
)

CLAIMS = (
    "ci-claim-unrunned",
    "primary-run-missing",
    "cited-run-missing",
    "primary-run-not-green",
    "red-run-undisclosed",
    "harness-drifted-from-cited-head",
    "harvest-claim-unreadable",
    "partial-reason-missing",
    "verified-with-failures",
)


def run_gate(*args, cwd=REPO):
    proc = subprocess.run(
        ["node", str(TOOL), *args],
        cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_rows(path, rows):
    header = read_rows(REGISTER)[0].keys()
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(header), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def test_register_gate_can_fail_every_claim_it_makes():
    """--control plants one falsification per claim; a claim that cannot refuse fails this run."""
    proc = run_gate("--control")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    verdict = json.loads(proc.stdout)
    assert verdict["ok"] is True, verdict["unguarded"] + verdict["unfixed"]
    assert verdict["unguarded"] == []
    assert verdict["unfixed"] == []
    covered = {problem for case in verdict["results"] for problem in case["want"]}
    assert covered == set(CLAIMS), sorted(set(CLAIMS) - covered)
    # The exception has to be real, not just reachable: one case plants an honest retained-artifact harvest against a
    # planted git repository whose harness genuinely still matches, and requires the gate to stay silent.
    honest = [case for case in verdict["results"] if case["claim"] == "harvest-exception-holds"]
    assert honest and honest[0]["flipped"] and honest[0]["seen"] == []


def test_captured_run_map_covers_every_citation_in_the_register():
    """A run the gate cannot resolve is a claim nobody checked; the map must name every cited run."""
    payload = json.loads(RUN_MAP.read_text(encoding="utf-8"))
    runs = payload["runs"]
    assert payload.get("captured_at"), "the map must say when it was read"
    cited = set()
    for row in read_rows(REGISTER):
        blob = " ".join(filter(None, [row.get("note"), row.get("first_failure"), row.get("root_cause"), row.get("evidence_source")]))
        cited.update(re.findall(r"\bruns?\s+(\d{6,})", blob))
    assert len(cited) > 90, f"the parser found only {len(cited)} citations; it is probably not reading the register"
    missing = sorted(cited - set(runs))
    assert missing == [], f"cited runs absent from {RUN_MAP.name}: {missing[:6]}"


def test_register_as_landed_passes_the_gate():
    proc = run_gate("--check")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    summary = proc.stdout.splitlines()[0]
    assert "0 cited runs absent from the map" in summary, summary
    assert "rows refusing" in proc.stdout and "0 rows refusing" in proc.stdout, proc.stdout


def test_a_row_flipped_back_to_verified_on_a_drifted_harness_refuses_again(tmp_path):
    """The ratchet, on real rows: book one harvested row VERIFIED again and the census must refuse it."""
    rows = read_rows(REGISTER)
    target = next(row for row in rows if row["spec"] == "chart-box-v26")
    assert target["status"] == "PARTIAL", "this test only means something while the drift is booked as unattested"
    target["status"] = "VERIFIED"
    fixture = tmp_path / "register.tsv"
    write_rows(fixture, rows)
    proc = run_gate("--check", "--register", str(fixture))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    refused = [line for line in proc.stdout.splitlines() if line.startswith("  chart-box-v26 ")]
    assert refused, proc.stdout
    # A shallow clone (actions/checkout's default) cannot see 0051a8f64, so it reports the claim as unreadable
    # rather than accusing the register of a drift it has no evidence for.
    shallow = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "--is-shallow-repository"], capture_output=True, text=True
    ).stdout.strip() == "true"
    expected = "harvest-claim-unreadable" if shallow else "harness-drifted-from-cited-head"
    assert expected in refused[0], (refused[0], shallow)
    assert "primary-run-not-green" in refused[0]


def test_a_note_that_stops_naming_its_red_run_refuses(tmp_path):
    """The disclosure is the exception; remove the run id from a booked row's note and the claim has to bite."""
    rows = read_rows(REGISTER)
    target = next(row for row in rows if row["spec"] == "print-letters-v26")
    assert target["status"] == "PARTIAL"
    target["note"] = "Browser witness recorded the leg; the red reason here was written down elsewhere."
    fixture = tmp_path / "register.tsv"
    write_rows(fixture, rows)
    proc = run_gate("--check", "--register", str(fixture))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # PARTIAL is the booked state, so the census still passes; what must be visible is that the row was read at all.
    assert "booked PARTIAL on a red run: print-letters-v26" in proc.stdout, proc.stdout
    # The same note, on a VERIFIED row, is the falsification --control covers; the census refuses the pair together.
    target["status"] = "VERIFIED"
    write_rows(fixture, rows)
    proc = run_gate("--check", "--register", str(fixture))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "red-run-undisclosed" in proc.stdout and "print-letters-v26" in proc.stdout, proc.stdout
