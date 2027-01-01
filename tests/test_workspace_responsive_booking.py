"""HS-022: `workspace-responsive-v26` is booked from a CI leg, and a closed cause stops gaining a second "(fixed)".

The row read PARTIAL / 1 passed / 0 failed / `0+1-1` on `evidence_source spec re-run (isolated runtime)` while its own
note said *"Scenarios: 11 passed, 0 failed"*. No tracked leg produced that reading. Measured against every artifact
this harness has ever committed: two December-1 legs record `0 pass / 1 fail of 1` - a real red scenario,
`ASSERTION_FAILED: 1280x720 should not need a workspace scroller` - which is what the `0+1-1` cell transcribes; four
legs (November-13, both December-2 walks, and this unit's CI run) record 11/0 of 11, which is what the note quotes; and
none of the six records one passing scenario. So the `passed` column's `1` is the number nothing says, the cell belongs
to a leg the columns call clean, and the cause - `needs-review (fixed) — env-blocked: headless Chrome refuses the
full-screen transition` - describes a failure that scenario 07 records as `pass` in every artifact that ran it.

Two fixes and a booking:

* `record()` in this harness now refuses a scenario body that returns one of its reserved keys, which is the shape that
  turned HS-020's edge ids into scenario ids. The instrument gained the matching refusal (`a scenario body returned
  the recorder's own `status` key`), plus an eleventh control falsification for it.
* `rootCauseFor` tested the closure word as a suffix, so a cause that closes mid-sentence - `… (fixed) — env-blocked:
  …` - read as open and gained a dangling second ` (fixed)`. Two landed rows have that shape and this is one of them;
  the rule now looks for `(fixed` anywhere, and an eleventh falsification holds it.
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
GATE = TOOLS / "register-run-claims.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
BASELINE = TOOLS / "register-evidence-kinds.json"
RUN_MAP = TOOLS / "register-run-claims.json"
HARNESS = REPO / "apps/web/e2e/workspace-responsive-v26.mjs"
EVIDENCE = REPO / "docs/workspace/evidence"
SPEC = "workspace-responsive-v26"
RESERVED = ("id", "name", "status", "at")
# The two December-1 legs whose single red scenario the row's `0+1-1` cell transcribes, and the 11-scenario legs the
# note quotes. Named rather than globbed so a reader can open each one and check the census below.
RED_LEGS = (
    EVIDENCE / "workspace-responsive-v26-audit-2026-12-01-qoder" / f"{SPEC}.json",
    EVIDENCE / "workspace-responsive-v26-audit-2026-12-01-qoder-iso" / f"{SPEC}.json",
)
GREEN_LEGS = (
    EVIDENCE / "workspace-responsive-v26-2026-11-13" / f"{SPEC}.json",
    EVIDENCE / "workspace-responsive-v26-audit-2026-12-02-qoder-headcheck" / f"{SPEC}.json",
    EVIDENCE / "workspace-responsive-v26-audit-2026-12-02-qoder-stage70" / f"{SPEC}.json",
)

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="the register's booking instrument and the run-claim gate are node tools",
)


def raw(path):
    """The register's bytes, line endings normalised to LF.

    `Path.read_text(newline=…)` is 3.13+; this suite also runs on 3.11 and 3.12, so the newline-off read goes
    through the handle.
    """
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read().replace("\r\n", "\n")


def rows(path=REGISTER):
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["spec"]: r for r in csv.DictReader(handle, delimiter="\t") if r.get("spec")}


def run_sync(*args, timeout=900, control=False):
    env = {**os.environ, "CB53_SYNC_CONTROL": "1"} if control else None
    return subprocess.run(
        ["node", str(SYNC), *[str(a) for a in args]],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
    )


def booked():
    """The row and the artifact it claims, resolved from the register rather than from a constant here."""
    row = rows()[SPEC]
    found = re.search(r"github-actions run (\d+)", row["evidence_source"])
    assert found, (row["evidence_source"], "the row no longer books a CI leg, which is the claim this file keeps")
    run = found.group(1)
    artifact = EVIDENCE / f"{SPEC}-ci-{run}" / f"{SPEC}.json"
    assert artifact.is_file(), f"the row books run {run} and nothing is tracked for it at {artifact}"
    return row, run, json.loads(artifact.read_text(encoding="utf-8")), artifact


def test_the_cells_the_row_carried_match_no_leg_this_harness_committed():
    """`1 / 0 / 0+1-1` is not a reading of anything: each half comes from a different leg and neither is the column.

    This is the measurement that makes the row a booking case rather than a typo. The red legs are tracked, so a
    reviewer can open them and see the cell's `0+1-1` is honest about a leg the same row calls `failed 0`.
    """
    for path in RED_LEGS + GREEN_LEGS:
        assert path.is_file(), path
    red = [json.loads(p.read_text(encoding="utf-8")) for p in RED_LEGS]
    green = [json.loads(p.read_text(encoding="utf-8")) for p in GREEN_LEGS]
    assert all(d["passed"] == 0 and d["failed"] == 1 and len(d["scenarios"]) == 1 for d in red), [
        (d["passed"], d["failed"], len(d["scenarios"])) for d in red
    ]
    assert all("workspace scroller" in d["scenarios"][0]["error"] for d in red)
    assert all(d["passed"] == 11 and d["failed"] == 0 and len(d["scenarios"]) == 11 for d in green)
    _row, _run, ci, _artifact = booked()
    assert ci["passed"] == 11 and ci["failed"] == 0
    # Nothing any leg published was "one scenario, passing" - the number the stale `passed` column carried.
    for d in red + green + [ci]:
        assert not (d["passed"] == 1 and len(d["scenarios"]) == 1), d["capturedAt"]
    # And the cause this row carried describes a scenario that passed on every 11-scenario leg, including the
    # local ones - the Full Screen transition was blocked in the environment that typed the cause, not in the product.
    for d in green + [ci]:
        full = [s for s in d["scenarios"] if s["id"] == "07"]
        assert full and full[0]["status"] == "pass", (d["capturedAt"], full[0]["status"] if full else "no scenario 07")


def test_the_instrument_refuses_a_shadowed_status_and_a_stacked_cause():
    """Both new refusals run against the committed witness, in the instrument's own control mode.

    A planted mutant is the right evidence here: no tracked artifact of this harness has a shadowed status, which is
    why the booking was reachable at all. The control asks the question the artifact cannot - would a sync that lost
    the guard accept this report?
    """
    _row, run, payload, artifact = booked()
    proc = run_sync(
        f"--artifacts={artifact.parent.as_posix()}", f"--register={REGISTER.as_posix()}",
        f"--head={payload['gitHead']}", f"--run={run}", f"--only={SPEC}", control=True,
    )
    assert proc.returncode == 0, (proc.returncode, proc.stdout[-700:])
    # HS-027 raised this instrument's floor from fourteen falsifications to nineteen, WT-002's one plus HS-028's three took it
    # to twenty-three, and WT-003's three pre-stamp readings take it to twenty-six; the sentence and the verdict list below
    # are the same claim, so both move with it.
    assert "all 26 planted falsifications were refused" in proc.stdout, proc.stdout[-700:]
    verdicts = {l.split()[1]: l for l in proc.stdout.splitlines() if l.startswith("CONTROL ") and "caught=" in l}
    assert len(verdicts) == 26, sorted(verdicts)
    for tag in ("shadowed_scenario_status", "dangling_fixed_suffix"):
        assert verdicts[tag].endswith("caught=true") or " caught=true " in verdicts[tag], verdicts[tag]


def test_the_booked_row_reproduces_from_the_tracked_artifact(tmp_path):
    """Eleven scenarios, eleven pass, zero fail - the artifact's numbers, not the note's and not the cell's."""
    row, run, payload, artifact = booked()
    assert payload["gitHead"] == payload["testedCodeSha"], payload["gitHead"]
    ids = [s["id"] for s in payload["scenarios"]]
    assert ids == ["%02d" % n for n in range(1, 12)], ids
    assert all(s["status"] in ("pass", "fail") for s in payload["scenarios"])
    assert not (payload["exceptions"] or payload["consoleErrors"] or payload["apiFailures"])
    tracked = subprocess.run(["git", "ls-files", "--", artifact.relative_to(REPO).as_posix()],
                             cwd=str(REPO), capture_output=True, text=True).stdout.strip()
    assert tracked == artifact.relative_to(REPO).as_posix(), "the witness is not tracked, so a reader cannot open it"

    copy = tmp_path / "register.tsv"
    copy.write_text(raw(REGISTER), encoding="utf-8", newline="")
    proc = run_sync(
        f"--artifacts={artifact.parent.as_posix()}", f"--register={copy.as_posix()}",
        f"--head={payload['gitHead']}", f"--run={run}", f"--only={SPEC}", "--apply",
    )
    assert proc.returncode == 0, proc.stdout[-900:] + proc.stderr[-400:]
    assert "APPLIED 1 rows" in proc.stdout and "no byte change" in proc.stdout, proc.stdout[-500:]
    assert rows(copy)[SPEC] == row, {
        k: (rows(copy)[SPEC][k][:200], row[k][:200]) for k in row if rows(copy)[SPEC][k] != row[k]
    }
    assert row["status"] == "VERIFIED" and row["passed"] == "11" and row["failed"] == "0", row
    assert row["scenarios"] == "11+0-11", row["scenarios"]


def test_a_cause_closed_mid_sentence_gains_no_second_fixed(tmp_path):
    """The HS-022 rule itself: `(fixed)` inside the cell closes it, and an open cause still gains exactly one.

    Both halves are needed. A test of the closed half alone passes if the suffix test comes back and simply stops
    matching anything; the open half proves the closure rule is still being applied.
    """
    _row, run, payload, artifact = booked()
    closed = "needs-review (fixed) — env-blocked: something the environment refused; other scenarios pass."
    for cause, expect in ((closed, closed), ("needs-review: triage by hand", "needs-review: triage by hand (fixed)")):
        copy = tmp_path / ("register-%s.tsv" % abs(hash(cause)))
        lines = raw(REGISTER).split("\n")
        cols = lines[0].split("\t")
        idx = next(i for i, line in enumerate(lines) if line.startswith(SPEC + "\t"))
        cells = lines[idx].split("\t")
        cells[cols.index("root_cause")] = cause
        lines[idx] = "\t".join(cells)
        copy.write_text("\n".join(lines), encoding="utf-8", newline="")
        proc = run_sync(
            f"--artifacts={artifact.parent.as_posix()}", f"--register={copy.as_posix()}",
            f"--head={payload['gitHead']}", f"--run={run}", f"--only={SPEC}", "--apply",
        )
        assert proc.returncode == 0, proc.stdout[-600:]
        got = rows(copy)[SPEC]["root_cause"]
        assert got == expect, (cause, got)
        assert got.count("(fixed)") <= 1, got


def test_the_harness_cannot_shadow_a_reserved_key_silently():
    """The recorder is the last place a body can overwrite the register's own fields, so it has to refuse."""
    text = HARNESS.read_text(encoding="utf-8")
    assert "RESERVED_SCENARIO_KEYS" in text and "REPORT_SHAPE" in text, "the record() guard is gone"
    guard = re.search(r"const shadow = RESERVED_SCENARIO_KEYS\.filter\(.*?\n", text, re.S)
    assert guard and "scenarios.push" in text[guard.end():guard.end() + 400], "the guard no longer precedes the push"
    bodies = re.findall(r'await scenario\("(\d+)",\s*"(?:[^"\\]|\\.)*",\s*async \(\) => \{(.*?)\n    \}\);', text, re.S)
    assert len(bodies) == 11, len(bodies)
    for sid, body in bodies:
        for ret in re.findall(r"\n      return \{(.*?)\};", body, re.S):
            keys = re.findall(r"(?<![\w.])([A-Za-z_][A-Za-z0-9_]*)\s*:", ret)
            shadow = [k for k in keys if k in RESERVED]
            assert not shadow, (sid, shadow, ret.strip()[:160])


def test_the_row_is_a_ci_witness_now_and_the_gate_reads_it_green():
    """The census describes the register it judges, the run map sees the leg, and the gate reads the row green."""
    row, run, payload, _artifact = booked()
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert SPEC not in baseline["phrase_only_specs"], "the baseline still pins a row this unit witnessed"
    assert baseline["kinds"]["phrase-only"] == len(baseline["phrase_only_specs"]), baseline["kinds"]
    assert baseline["rows"] == len(rows()), (baseline["rows"], len(rows()))
    citing = sum(1 for r in rows().values() if "github-actions run" in r["evidence_source"])
    assert baseline["kinds"]["ci"] == citing, (baseline["kinds"], citing)
    map_runs = json.loads(RUN_MAP.read_text(encoding="utf-8"))["runs"]
    assert run in map_runs, "the row books a run the captured map cannot see"
    assert map_runs[run]["conclusion"] == "success", map_runs[run]
    assert payload["gitHead"][:9] in row["note"], (row["note"][:200], payload["gitHead"])
    assert re.search(r"github-actions run \d+ \(line5-browser-witness\)", row["evidence_source"]), row["evidence_source"]
    proc = subprocess.run(["node", str(GATE), "--check"], cwd=str(REPO),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    assert proc.returncode == 0, proc.stdout[-900:] + proc.stderr[-400:]
    assert "0 rows refusing" in proc.stdout, proc.stdout[-500:]
