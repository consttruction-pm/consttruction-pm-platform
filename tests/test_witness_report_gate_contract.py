"""The TOOLS-006 witness artifact has to satisfy the CI verdict gate by shape, not by transcript.

`.github/workflows/line5-browser-witness.yml` ends with a step that runs
`docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs` over the collected artifact and refuses the run
unless the report carries its own verdict. `apps/web/e2e/top-down-estimation-v26.mjs` wrote
`witness-report.json` with only a `result` field, so CI run 50529272887 (dispatched on main `2f6d441b7`)
printed `FILE top-down-estimation-v26/witness-report.json verdict=RED ... pass=12 fail=0
problems=[status_absent]` and `VERDICT refused red=1 of 1 reports` while the browser leg itself was green
(`scenarios=12 pass=12 exceptions=0 consoleErrors=0 apiFailures=0`, `witness_exit=0`).

These tests pin the contract statically, so the same class of defect cannot be re-landed silently: the
harness must stamp the report through the shared helper before it writes either copy, the field it stamps
must be a value the gate classifies, and one predicate must drive both the stamped status and the exit code.
The end-to-end proof that a stamped artifact certifies is the re-dispatched witness run, whose verdict line
is recorded in `docs/workspace/architecture/v26-window-traceability-and-acceptance-matrix.md`.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = ROOT / "apps" / "web" / "e2e" / "top-down-estimation-v26.mjs"
BOOT = ROOT / "apps" / "web" / "e2e" / "witness-boot.mjs"
INSTRUMENT = ROOT / "docs" / "qa" / "tools" / "v26-help-parity-audit" / "ci-witness-verdict.mjs"

PREDICATE = "const failed ="
STAMP_CALL = re.compile(r"stampWitnessReport\(report,\s*scenarios\)\s*;")
WRITE_LINE = re.compile(r'^\s*writeFileSync\((?:join\(outDir,\s*)?"witness-report\.json"', re.M)
OVERRIDE = 'if (failed) report.status = "failed";'


def violations(source: str) -> list[str]:
    """Every way this harness can stop producing a gate-certifiable artifact."""
    found: list[str] = []
    if 'import { stampWitnessReport } from "./witness-boot.mjs";' not in source:
        found.append("harness_does_not_import_the_shared_stamp")
    if not STAMP_CALL.search(source):
        found.append("report_never_stamped")
    lines = [line for line in source.splitlines()]
    stamp_at = next((i for i, line in enumerate(lines) if STAMP_CALL.search(line)), None)
    write_at = next((i for i, line in enumerate(lines) if WRITE_LINE.search(line)), None)
    if write_at is not None and (stamp_at is None or stamp_at > write_at):
        found.append("stamp_happens_after_the_report_is_written")
    if source.count(PREDICATE) != 1:
        found.append(f"exit_predicate_defined_{source.count(PREDICATE)}_times")
    if OVERRIDE not in source:
        found.append("status_not_overridden_on_the_failure_path")
    if "process.exit(failed ? 1 : 0)" not in source:
        found.append("exit_code_not_driven_by_the_predicate")
    return found


def test_harness_stamps_the_gate_field_before_writing() -> None:
    assert violations(HARNESS.read_text(encoding="utf-8")) == []


def test_detector_is_not_vacuous() -> None:
    """A contract test that cannot fail certifies nothing, so each repair has a planted mutant."""
    source = HARNESS.read_text(encoding="utf-8")
    unstamped = source.replace("  stampWitnessReport(report, scenarios);\n", "", 1)
    assert unstamped != source
    assert "report_never_stamped" in violations(unstamped)

    late = unstamped + "\nstampWitnessReport(report, scenarios);\n"
    assert "stamp_happens_after_the_report_is_written" in violations(late)

    unguarded = source.replace(OVERRIDE, "", 1)
    assert unguarded != source
    assert "status_not_overridden_on_the_failure_path" in violations(unguarded)

    doubled = source.replace(PREDICATE, 'const failed = report.result !== "pass";\n  ' + PREDICATE, 1)
    assert "exit_predicate_defined_2_times" in violations(doubled)


def statuses_assigned(text: str, function_name: str) -> set[str]:
    """Every status literal a `report.status = ...` statement in a function body can evaluate to."""
    start = text.index(f"function {function_name}(")
    depth, end = 0, start
    for i in range(text.index("{", start), len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    body = text[start:end]
    literals: set[str] = set()
    for match in re.finditer(r"report\.status\s*=\s*([^;]+);", body):
        literals.update(re.findall(r'"([a-z_]+)"', match.group(1)))
    return literals


def test_status_vocabulary_is_classified_by_the_gate() -> None:
    boot = BOOT.read_text(encoding="utf-8")
    instrument = INSTRUMENT.read_text(encoding="utf-8")
    emitted = statuses_assigned(boot, "stampWitnessReport") | statuses_assigned(
        HARNESS.read_text(encoding="utf-8"), "main"
    )
    assert emitted, "the stamp helper assigns no status literal, so this test has nothing to classify"
    passed = set(re.findall(r"PASS_STATUS = new Set\(\[([^\]]+)\]", instrument)[0].split(","))
    failed = set(re.findall(r"FAIL_STATUS = new Set\(\[([^\]]+)\]", instrument)[0].split(","))
    norm = {value.strip().strip('"') for value in emitted}
    classified = {value.strip().strip('"') for value in passed | failed}
    assert classified, "the verdict gate declares no status vocabulary, so this test has nothing to match"
    assert norm - {"no_scenarios"} <= classified, (
        f"statuses the gate cannot classify: {sorted(norm - {'no_scenarios'} - classified)}"
    )
    # A run that recorded no scenario at all must not be able to certify itself, so `no_scenarios` is
    # deliberately outside both vocabularies: the gate reads it as `status_unrecognised` and refuses.
    assert "no_scenarios" in norm
    assert "no_scenarios" not in classified


def test_the_harness_reports_the_field_it_is_judged_on() -> None:
    """The transcript has to show the stamped status, or a reader of the log cannot tell GREEN from RED."""
    source = HARNESS.read_text(encoding="utf-8")
    assert re.search(r"status=\$\{report\.status\}", source)
    assert re.search(r"passed=\$\{report\.passed\} failed=\$\{report\.failed\}", source)
