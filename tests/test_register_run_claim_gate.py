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

The tool refuses on fourteen claims. Eight tests below: the tool must fail every planted falsification (`--control`); the
captured map must name every run the landed register cites; the register as landed must pass the census (`--check`,
offline, against that map); HS-002's booking, replayed as a fixture row against its own stale map, must refuse again;
and a booked PARTIAL row that stops naming its red run must refuse the moment it is called VERIFIED.
"""

import csv
import json
import os
import pathlib
import re
import shlex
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

# The commit run 50447520244 tested. CB-50's 1a18a26e1 edited every harness HS-002 harvested from that run after this
# head, which is the drift the census reads with `git diff 0051a8f64 -- apps/web/e2e/<spec>.mjs`.
DRIFTED_CITED_HEAD = "0051a8f6437b278cad066a7ed515dacfbecc0688"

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
    # HS-018: the non-CI half of the register. A row that names an artifact must name one a reader can open, and the
    # rows that name nothing are pinned as a set, not waved through as prose.
    "evidence-citation-unresolvable",
    "evidence-citation-ambiguous",
    "evidence-phrase-only-grew",
    "evidence-baseline-stale",
    "evidence-baseline-missing",
)


def run_gate(*args, cwd=REPO, env=None):
    proc = subprocess.run(
        ["node", str(TOOL), *args],
        cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace",
        env={**os.environ, **(env or {})} if env else None,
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


def test_a_verified_row_on_a_drifted_harness_refuses(tmp_path):
    """The ratchet, on the row this unit re-witnessed: put HS-002's booking back and the census refuses it again.

    `chart-box-v26` is re-booked off run 51478936808, so by the time this test runs the landed register no longer
    cites the run whose harness CB-50 edited. The fixture therefore carries its own one-row map: the run, its red
    conclusion, and the head it tested (`0051a8f64`, which predates `1a18a26e1` adding 25/7 lines to that harness).
    """
    rows = read_rows(REGISTER)
    target = next(row for row in rows if row["spec"] == "chart-box-v26")
    target["status"] = "VERIFIED"
    target["evidence_source"] = "github-actions run 50447520244 (line5-browser-witness)"
    target["note"] = (
        "Harvested by HS-002 from the artifact GitHub still retains for run 50447520244 rather than from a dispatch "
        "this unit made: main's apps/web/e2e/chart-box-v26.mjs is byte-identical to the file that was witnessed."
    )
    fixture = tmp_path / "register.tsv"
    write_rows(fixture, [target])
    stale_map = tmp_path / "stale-map.json"
    stale_map.write_text(
        json.dumps(
            {
                "captured_at": "2026-12-24T00:00:00Z",
                "runs": {
                    "50447520244": {
                        "status": "completed",
                        "conclusion": "failure",
                        "head_sha": DRIFTED_CITED_HEAD,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    # The fixture is a single row, so the census is pointed at a phrase-only baseline that describes one row (empty,
    # because this row books a CI run and the evidence half skips those). Left on the register's committed baseline of
    # twenty-two, the fixture refuses on `evidence-baseline-stale` - a census fact about the fixture, not the harvest
    # claim under test. Measured 2026-12-26 in a depth-1 rehearsal clone, where that mismatch was the only refusal left.
    kinds = tmp_path / "evidence-kinds.json"
    kinds.write_text(json.dumps({"captured_at": "2026-12-26T00:00:00Z", "phrase_only_specs": []}, indent=2) + "\n",
                     encoding="utf-8")
    # A depth-1 checkout (actions/checkout's default) cannot open 0051a8f64, so the drift has no subject there. Before
    # HS-027 (row 101b) this case refused in both clone depths, the shallow one on `harvest-claim-unreadable` - which is
    # what turned PR #2847's three legs red over twelve rows whose only offence was that CI holds no history to diff a
    # witness claim against. A full clone keeps the refusal this test was written for; a shallow clone is judged by the
    # strict-history environment instead, asserted below rather than treated as an escape hatch.
    shallow = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "--is-shallow-repository"], capture_output=True, text=True
    ).stdout.strip() == "true"
    proc = run_gate("--check", "--register", str(fixture), "--runs", str(stale_map),
                    "--evidence-baseline", str(kinds))
    if not shallow:
        assert proc.returncode == 1, proc.stdout + proc.stderr
        refused = [line for line in proc.stdout.splitlines() if line.startswith("  chart-box-v26 ")]
        assert refused, proc.stdout
        assert "harness-drifted-from-cited-head" in refused[0], refused[0]
        assert "primary-run-not-green" in refused[0], refused[0]
        return
    assert proc.returncode == 0, proc.stdout + proc.stderr
    soft = [line for line in proc.stdout.splitlines() if line.startswith("harvest NOT RE-MEASURED for")]
    assert soft and "chart-box-v26" in soft[0], proc.stdout
    assert "0 rows refusing" in proc.stdout, proc.stdout
    strict = run_gate("--check", "--register", str(fixture), "--runs", str(stale_map),
                      "--evidence-baseline", str(kinds), env={"CUBI_GATE_REQUIRE_HISTORY": "1"})
    assert strict.returncode == 1, strict.stdout + strict.stderr
    refused = [line for line in strict.stdout.splitlines() if line.startswith("  chart-box-v26 ")]
    assert refused and "harvest-claim-unreadable" in refused[0], refused
    assert "harvest NOT RE-MEASURED" not in strict.stdout, strict.stdout


def test_a_shallow_checkout_names_every_claim_it_could_not_re_measure(tmp_path):
    """The soft answer on its own terms: a genuine depth-1 clone, a claim it cannot open, and a census that says so.

    `test_a_verified_row_on_a_drifted_harness_refuses` reads whatever clone it happens to run in. This one builds the CI
    shape instead of inheriting it: a two-commit scratch repository holding the harness, cloned `--depth=1 --no-local`
    so the clone is shallow for a reason rather than by a hand-written `.git/shallow`, then judged against a head that
    clone has never seen. Nothing here calls the register's claim false - it says the claim was not re-measured, names
    the row, and refuses the moment the operator asks for the history. Measured 2026-12-26 on PR #2847's legs, where
    twelve disclosed rows met exactly this and the same twelve answer `same` in a full clone.
    """
    harness = "apps/web/e2e/chart-box-v26.mjs"
    origin = tmp_path / "origin"
    (origin / "apps" / "web" / "e2e").mkdir(parents=True)
    (origin / harness).write_text(
        REPO.joinpath(*harness.split("/")).read_text(encoding="utf-8", errors="replace"), encoding="utf-8"
    )

    def git(*a):
        subprocess.run(["git", "-C", str(origin), *a], capture_output=True, text=True)

    git("init", "-q")
    git("-c", "user.email=gate@example.invalid", "-c", "user.name=register gate", "add", "-A")
    git("-c", "user.email=gate@example.invalid", "-c", "user.name=register gate", "commit", "-q", "-m", "harness as witnessed")
    git("-c", "user.email=gate@example.invalid", "-c", "user.name=register gate", "commit", "-q", "--allow-empty", "-m", "a later leg")
    shallow_dir = tmp_path / "shallow"
    clone = subprocess.run(["git", "clone", "-q", "--depth=1", "--no-local", str(origin), str(shallow_dir)],
                           capture_output=True, text=True)
    assert clone.returncode == 0, clone.stderr[-400:]
    is_shallow = subprocess.run(["git", "-C", str(shallow_dir), "rev-parse", "--is-shallow-repository"],
                                capture_output=True, text=True).stdout.strip()
    assert is_shallow == "true", "the fixture clone is not shallow, so it proves nothing about CI's depth-1 checkout"
    tip = subprocess.run(["git", "-C", str(shallow_dir), "rev-parse", "HEAD"],
                         capture_output=True, text=True).stdout.strip()
    assert DRIFTED_CITED_HEAD != tip, "the fixture must cite a commit this clone cannot see"

    target = next(row for row in read_rows(REGISTER) if row["spec"] == "chart-box-v26")
    target["status"] = "VERIFIED"
    target["evidence_source"] = "github-actions run 50447520244 (line5-browser-witness)"
    target["note"] = (
        "Harvested by HS-002 from the artifact GitHub still retains for run 50447520244 rather than from a dispatch "
        "this unit made: main's apps/web/e2e/chart-box-v26.mjs is byte-identical to the file that was witnessed."
    )
    fixture = tmp_path / "register.tsv"
    write_rows(fixture, [target])
    run_file = tmp_path / "map.json"
    run_file.write_text(json.dumps({"captured_at": "2026-12-26T00:00:00Z", "runs": {
        "50447520244": {"status": "completed", "conclusion": "failure", "head_sha": DRIFTED_CITED_HEAD}}},
        indent=2) + "\n", encoding="utf-8")
    # A one-row fixture cannot match the register-wide phrase-only baseline, so the census gets one that describes it.
    kinds = tmp_path / "evidence-kinds.json"
    kinds.write_text(json.dumps({"captured_at": "2026-12-26T00:00:00Z", "phrase_only_specs": []}, indent=2) + "\n",
                     encoding="utf-8")
    args = ["--check", "--git", str(shallow_dir), "--register", str(fixture), "--runs", str(run_file),
            "--evidence-baseline", str(kinds)]
    out = tmp_path / "verdict.json"
    soft = run_gate(*args, "--json=" + str(out))
    assert soft.returncode == 0, soft.stdout + soft.stderr
    lines = [line for line in soft.stdout.splitlines() if line.startswith("harvest NOT RE-MEASURED for")]
    assert lines and "harvest NOT RE-MEASURED for 1 disclosed row(s): chart-box-v26" in lines[0], soft.stdout
    assert "0 rows refusing" in soft.stdout, soft.stdout
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["harvest_not_remeasured"] == ["chart-box-v26"], payload["harvest_not_remeasured"]
    assert payload["green_resting_on_red"] == [], "an unmeasured claim must not be counted as a verified harvest"
    assert payload["refusing"] == 0, payload["problems"]
    strict = run_gate(*args, env={"CUBI_GATE_REQUIRE_HISTORY": "1"})
    assert strict.returncode == 1, strict.stdout + strict.stderr
    refused = [line for line in strict.stdout.splitlines() if line.startswith("  chart-box-v26 ")]
    assert refused and "harvest-claim-unreadable" in refused[0], refused
    assert "harvest NOT RE-MEASURED" not in strict.stdout, strict.stdout


# The premise this falsification needs is a booking that rests on a leg which went red. It is read from the register
# by property while any such row exists, and planted from measured history when none does: row 98's re-score on
# 2026-12-25 (`tools005-summary-periods-v26` -> `VERIFIED 9+0-9` on run 51710848652) closed the last live one, exactly
# the way HS-017's `chart-box-v26` re-booking aged the test below it. The claim being falsified lives in `judgeRow`'s
# VERIFIED branch, so an emptied class is a reason to plant the premise, not a reason to drop the guard.
PLANTED_PARTIAL = {
    "spec": "tools005-summary-periods-v26",
    "passed": "1",
    "failed": "2",
    "scenarios": "1+2-3",
    "evidence_source": "github-actions run 51484082146 (line5-browser-witness)",
    "batch": "3/3",
    "isolated": "3/3",
    "root_cause": "needs-review:options-save-click-sends-no-request",
    "note": (
        "Scenario conversion witnessed in CI on 78de3204c: 3 scenarios, 1 pass / 2 fail, and the leg booked here is "
        "run 51484082146, which ended red; the retained artifact for that run is harvested rather than restated, so a "
        "reader can open what this row scores. Two fresh line-5 legs (runs 51478989663, 51484082146) agree on the "
        "reason: the Options tab's Save click sends no request at all, the harness times out in waitFor, and the "
        "harness on 78de3204c is byte-identical to the one those runs executed."
    ),
    "first_failure": "S2: Error: WAIT_TIMEOUT: preference save past revision 0",
}
PLANTED_PRIMARY = "51484082146"
# Both ids stay named in the planted note, so both must be resolvable: 51478989663 is the first red leg, 51484082146
# the one the row books. Their tested head is 78de3204c, which predates the Save referee.
PLANTED_RED_RUNS = {
    run_id: "78de3204c1dd6ee749e9811f065a89dd4aea2b9d" for run_id in (PLANTED_PRIMARY, "51478989663")
}


def _partial_row_on_a_red_run():
    """Find the live row this falsification needs by property, not by name: PARTIAL, primary run not green.

    HS-017 moved `print-letters-v26` out of this class when S3's stale absences were rewritten and the row was
    re-booked `VERIFIED 8+0-8` on run 51490654980, so the target is read from the register and the map instead of
    hard-coded. The disclosure the test falsifies is a property of a booking, not one spec's history, and this is what
    keeps it testable while any row is still booked PARTIAL on a leg that went red. When none is, `_red_run_fixture`
    plants `PLANTED_PARTIAL` against a map that says the leg failed.
    """
    runs = json.loads(RUN_MAP.read_text(encoding="utf-8"))["runs"]
    for row in read_rows(REGISTER):
        match = re.search(r"\bruns?\s+(\d{6,})", row.get("evidence_source") or "")
        if not match or row["status"] != "PARTIAL":
            continue
        info = runs.get(match.group(1)) or {}
        if info.get("conclusion") and info["conclusion"] != "success":
            return row, match.group(1)
    return None, None


def _red_run_fixture(tmp_path):
    """(row, primary run id, --runs path or None): the live booking when one exists, the planted pair when none does.

    The returned map is None on the live path because the landed `register-run-claims.json` already resolves that run;
    the planted path carries its own so the falsification cannot age out again the next time a row is re-witnessed.
    """
    target, primary = _partial_row_on_a_red_run()
    if target is not None:
        return target, primary, None
    row = next(entry for entry in read_rows(REGISTER) if entry["spec"] == PLANTED_PARTIAL["spec"])
    row.update(PLANTED_PARTIAL)
    row["status"] = "PARTIAL"
    run_file = tmp_path / "red-run-map.json"
    run_file.write_text(
        json.dumps(
            {
                "captured_at": "2026-12-25T00:00:00Z",
                "runs": {
                    run_id: {"status": "completed", "conclusion": "failure", "head_sha": head_sha}
                    for run_id, head_sha in PLANTED_RED_RUNS.items()
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return row, PLANTED_PRIMARY, run_file


def test_a_note_that_stops_naming_its_red_run_refuses(tmp_path):
    """The disclosure is the exception; remove the red run id from a row and VERIFIED has to be refused.

    Both halves run on a one-row fixture rather than on the landed register, which `test_register_as_landed_passes_the_gate`
    judges on its own: the first books the row honestly as PARTIAL on a red leg and requires the census to pass while
    naming that row in the disclosed class, the second calls the same row VERIFIED with the leg written out of its note
    and requires the refusal. Asserting the whole line rather than a bare substring keeps the check honest about the
    other claims the row may also trip.
    """
    target, primary, run_file = _red_run_fixture(tmp_path)
    spec = target["spec"]
    fixture = tmp_path / "register.tsv"
    write_rows(fixture, [target])
    # A one-row fixture cannot match the register-wide phrase-only baseline the census pins, so the census is pointed at
    # a baseline describing the fixture: empty, because the single row books a CI run and the evidence half skips those
    # by design. Left to the committed baseline the fixture would refuse on `evidence-baseline-stale` for a reason that
    # has nothing to do with the disclosure under test.
    kinds = tmp_path / "evidence-kinds.json"
    kinds.write_text(
        json.dumps({"captured_at": "2026-12-25T00:00:00Z", "phrase_only_specs": []}, indent=2) + "\n", encoding="utf-8"
    )
    args = ["--check", "--register", str(fixture), "--evidence-baseline", str(kinds)]
    if run_file is not None:
        args += ["--runs", str(run_file)]
    proc = run_gate(*args)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # As booked, PARTIAL is honest: the census passes and the row is listed in the disclosed-red class, which is the
    # line that names every row in that class rather than only this one.
    booked = [line for line in proc.stdout.splitlines() if line.startswith("booked PARTIAL on a red run:")]
    assert booked and spec in booked[0], proc.stdout
    assert "0 rows refusing" in proc.stdout, proc.stdout
    target["status"] = "VERIFIED"
    target["failed"] = "0"
    target["note"] = "Browser witness recorded the leg; the red reason here was written down elsewhere."
    assert primary not in target["note"], "the falsification has to remove the leg the row actually rests on"
    write_rows(fixture, [target])
    proc = run_gate(*args, str(fixture))
    assert proc.returncode == 1, proc.stdout + proc.stderr
    refused = [line for line in proc.stdout.splitlines() if line.startswith(f"  {spec} ")]
    assert refused, proc.stdout
    assert "red-run-undisclosed" in refused[0], refused[0]
    assert "primary-run-not-green" in refused[0], refused[0]
    assert "1 rows refusing" in proc.stdout, proc.stdout


def test_both_flag_spellings_run_the_mode_they_name(tmp_path):
    """`--fetch=path` used to read as "flag absent" and fall through to --check, printing a census like a verdict.

    Measured on 2026-12-24 in the HS-017 park: the intended map rebuild exited 1 with `primary-run-missing`, which
    looked like the register refusing and was in fact the tool ignoring its own argument. Two spellings, one mode.
    """
    eq = tmp_path / "eq.json"
    sp = tmp_path / "sp.json"
    first = run_gate("--check", f"--json={eq}")
    assert first.returncode == 0, first.stdout + first.stderr
    assert eq.exists(), "--json=<path> wrote nothing; the flag was parsed as a bare switch"
    second = run_gate("--check", "--json", str(sp))
    assert second.returncode == 0, second.stdout + second.stderr
    a, b = json.loads(eq.read_text(encoding="utf-8")), json.loads(sp.read_text(encoding="utf-8"))
    assert a["counts"] == b["counts"], (a["counts"], b["counts"])
    assert a["rows"] == b["rows"]

def _no_api_env(tmp_path):
    """An environment where the gate has neither a token to fetch with nor a `gh` binary to fall back on.

    PATH is stripped to an empty bin dir, which on POSIX also removes `node` - the interpreter this test runs
    the gate with - because Python there resolves a subprocess executable through the *child's* PATH, so the
    run died with `FileNotFoundError: 'node'` before the tool could refuse anything (measured on CI run
    51700002724, all three legs). On Windows CreateProcess searches the *parent's* PATH and the bare name was
    always found, which is why the local rehearsal stayed green. The interpreter is not an API fallback, so it
    is re-exposed inside the stripped bin dir; `gh` stays gone.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    node = shutil.which("node")
    if not node:
        pytest.skip("node is needed to run the gate tool")
    if os.name != "nt":
        shim = bin_dir / "node"
        shim.write_text("#!/bin/sh\nexec %s \"$@\"\n" % shlex.quote(node), encoding="utf-8")
        shim.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_TOKEN", "GH_TOKEN")}
    env["PATH"] = str(bin_dir)
    return env


def test_a_fetch_that_cannot_read_the_api_leaves_the_pin_alone(tmp_path):
    """A transport failure is not a register fact, and `--fetch` refreshes the tracked map rather than a stray file.

    Measured 2026-12-24 in this park: the refetch ran through a TLS outage, wrote 115 of 119 entries as
    `status: "error"`, and the gate then refused 89 rows for something the network did. Two shapes of that are
    refused here - a bare `--fetch`, which used to write a file literally named `true` next to a pin it never
    refreshed, and any fetch whose runs came back unreadable, which now exits 2 and leaves the map byte-identical.
    `CUBI_GATE_FETCH_ALLOW_ERRORS=1` still writes, so the census stays reachable when a reader wants it.
    """
    before = RUN_MAP.read_bytes()
    proc = subprocess.run(
        ["node", str(TOOL), "--fetch", "--register", str(REGISTER)], cwd=str(tmp_path), env=_no_api_env(tmp_path),
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
    )
    assert proc.returncode == 2, (proc.returncode, proc.stderr[-400:])
    assert "FETCH ABORTED" in proc.stderr, proc.stderr[-400:]
    assert "register-run-claims.json" in proc.stderr, proc.stderr[-400:]
    assert not (tmp_path / "true").exists(), "bare --fetch still writes its own boolean as a filename"
    assert RUN_MAP.read_bytes() == before, "the tracked map changed while its fetch was being refused"

    forced = tmp_path / "raw.json"
    done = subprocess.run(
        ["node", str(TOOL), "--fetch=%s" % forced, "--register", str(REGISTER)], cwd=str(tmp_path),
        env={**_no_api_env(tmp_path), "CUBI_GATE_FETCH_ALLOW_ERRORS": "1"},
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
    )
    assert done.returncode == 0, done.stderr[-400:]
    written = json.loads(forced.read_text(encoding="utf-8"))["runs"]
    assert written and all(r["status"] == "error" for r in written.values()), sorted(
        {r["status"] for r in written.values()}
    )
