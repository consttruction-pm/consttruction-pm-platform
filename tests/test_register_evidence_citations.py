"""HS-018: a register row that names an artifact has to name one a reader can open.

`register-run-claims.mjs` (HS-016) judges the 86 rows that cite an Actions run. The other 50 cite prose:
`isolated-log`, `artifact-json`, `batch-log`, `spec re-run (isolated runtime)`. Measured 2026-12-24 against the landed
register with `register-evidence-resolve.mjs`: 25 of those rows name a file, and **none of the 25 writes a path that
resolves from the repository root**. `activities-v26-scenarios` says `logs/localewave13-activities-v26-scenarios.log`;
the tracked file is `docs/qa/tools/v26-help-parity-audit/logs/localewave13-activities-v26-scenarios.log`. Nothing here
is fabricated - 23 of the 25 live under that tool directory and 2 under an evidence directory - but a citation nobody
can follow is the same hole CB-42's drift census left in the harness assertions: the book says something true in a form
that cannot be checked.

The remaining 24 rows name nothing at all. That is the finding F-CITATION-COVERAGE records, and this file pins it as a
number and a set rather than as prose: the class may shrink (by re-witnessing a row, which is the only honest way down)
and may not grow or swap - and a shrink still refuses until the baseline is re-pinned, because a stale-high floor lets
the class refill unexamined.

The 25 relocations have now been applied, so the tests that need a broken citation plant one on a copy instead of
assuming the register still has one. That keeps this file true on the commit that fixes the problem it describes.

HS-027 (row 101b) moved that line: seventeen rows that cited prose now cite an Actions run, so the census reads 115
`ci` rows and 25 prose ones, 3 of which name a path that resolves as written and 22 of which name nothing. The three
refusal tests below pick their specimen by property for that reason - the name they shipped with,
`activities-v26-scenarios`, is one of the seventeen, and `judge` answers a CI row with `kind: "ci"` and no mentions.
The hole that move widened is stated rather than hidden: a CI row's file mentions are not scanned at all, and measured
on the re-booked register 3 of the 115 CI rows name a path the index cannot find (`external-applications-v26`,
`launcher-reference-project`, `tools005-summary-periods-v26`) - none of them a row this unit touched. Widening the scan
is booked as row 101e, not slipped in here, because a scan over CI rows refuses rows this line does not own.

Nothing launches a browser. The witness for the CI half stays the register rows themselves; the witness for this half
is `git ls-files`.
"""

import csv
import json
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL = REPO / "docs/qa/tools/v26-help-parity-audit/register-evidence-resolve.mjs"
GATE = REPO / "docs/qa/tools/v26-help-parity-audit/register-run-claims.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
BASELINE = TOOL.parent / "register-evidence-kinds.json"
VERDICT_COLUMNS = ("status", "passed", "failed", "scenarios", "isolated", "root_cause")
CITATION_COLUMNS = ("evidence_source", "note", "first_failure")
CI_SOURCE = re.compile(r"\bgithub-actions|\bruns?\s+\d{6,}", re.I)
TRACKED_LOG = re.compile(r"docs/qa/tools/v26-help-parity-audit/logs/[\w.@-]+\.log")

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="node and git are needed to resolve register citations against the index",
)


def run_tool(*args):
    return subprocess.run(
        ["node", str(TOOL), *args], cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace"
    )


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def evidence_specimen(rows):
    """The row these refusal tests break: prose-cited, and naming a tracked log the resolver can scope.

    Selected by property, not by name. `register-evidence-resolve.mjs:103` sends any CI-cited row to
    `register-run-claims.mjs` with `mentions: []`, so a re-booked row cannot serve here however specific its note
    reads, and a named specimen quietly stops testing anything the day it is re-witnessed.
    """
    for row in rows:
        if CI_SOURCE.search(row["evidence_source"] or ""):
            continue
        if TRACKED_LOG.search(row["note"] or ""):
            return row
    raise AssertionError("no prose-cited row names a tracked log, so these refusal tests have nothing to mutate")


def test_named_citations_all_resolve():
    """Every file a row names must be exactly one tracked file, once the resolver has scoped it."""
    proc = run_tool()
    assert proc.returncode == 0, proc.stdout + proc.stderr
    summary = proc.stdout.splitlines()[0]
    assert "unresolvable 0 ambiguous 0" in summary, summary
    assert "GREEN: every named citation resolves to exactly one tracked file" in proc.stdout, proc.stdout


def test_the_phrase_only_class_is_pinned_as_a_set_not_a_count(tmp_path):
    """24 rows name nothing. Growing or swapping that set is the regression this unit exists to refuse."""
    payload = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert payload.get("captured_at"), "the baseline must say when it was read"
    pinned = payload["phrase_only_specs"]
    assert len(pinned) == payload["kinds"]["phrase-only"], "the count and the names must agree"
    out = tmp_path / "check.json"
    gate = subprocess.run(
        ["node", str(GATE), "--check", "--json", str(out)],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert gate.returncode == 0, gate.stdout + gate.stderr
    verdict = json.loads(out.read_text(encoding="utf-8"))
    today = verdict["evidence"]["phrase_only"]
    assert sorted(today) == sorted(pinned), (sorted(set(today) - set(pinned)), sorted(set(pinned) - set(today)))


def test_the_gate_refuses_a_citation_rewritten_to_a_missing_log(tmp_path):
    """Take a resolved row, point it at a log that is not in the index, and the census has to see it."""
    rows = read_rows(REGISTER)
    target = evidence_specimen(rows)
    full = TRACKED_LOG.search(target["note"]).group(0)
    assert full in target["note"], "the specimen row cites a tracked log"
    target["note"] = target["note"].replace(full, full.replace(".log", "-DELETED.log"))
    fixture = tmp_path / "register.tsv"
    write_rows(fixture, rows)
    proc = subprocess.run(
        ["node", str(GATE), "--check", "--register", str(fixture)],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "evidence-citation-unresolvable" in proc.stdout, proc.stdout
    assert target["spec"] in proc.stdout, proc.stdout


def test_the_gate_refuses_a_basename_that_could_mean_several_files(tmp_path):
    """`summary.md` with no directory around it is a pointer to 53 files, which is a pointer to none."""
    rows = read_rows(REGISTER)
    target = evidence_specimen(rows)
    assert "summary.md" not in target["note"], "the specimen already names a basename this test plants"
    target["note"] = target["note"] + " See summary.md for the wave."
    fixture = tmp_path / "register.tsv"
    write_rows(fixture, rows)
    proc = subprocess.run(
        ["node", str(GATE), "--check", "--register", str(fixture)],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "evidence-citation-ambiguous" in proc.stdout, proc.stdout


def test_a_phrase_only_row_leaves_the_class_only_by_naming_a_tracked_target(tmp_path):
    """The way down is a real citation. Read a pinned row into the resolvable class and the baseline must be re-pinned.

    This is the test that proves the ratchet is a floor and not a wall: it shows the legal exit from the class, and it
    shows that taking it without editing the baseline refuses, because the pinned set no longer describes the register.
    """
    payload = json.loads(BASELINE.read_text(encoding="utf-8"))
    spec = payload["phrase_only_specs"][0]
    rows = read_rows(REGISTER)
    target = next(r for r in rows if r["spec"] == spec)
    target["note"] = target["note"] + " Walk log: docs/qa/tools/v26-help-parity-audit/logs/cb45-final-gates-dee8e8ca8.log."
    fixture = tmp_path / "register.tsv"
    write_rows(fixture, rows)
    proc = subprocess.run(
        ["node", str(GATE), "--check", "--register", str(fixture)],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "evidence-baseline-stale" in proc.stdout, proc.stdout


def test_the_resolver_never_touches_a_verdict_column(tmp_path):
    """Un-resolve one landed citation, let the tool find it again, and diff every column of every row.

    The plant is what makes this test outlive the pass it shipped with: read against a register that has already been
    relocated, a bare `logs/<file>` mention is created rather than assumed, so the same assertions prove both that the
    rewrite puts the citation back and that verdict columns are untouchable.
    """
    rows = read_rows(REGISTER)
    target = evidence_specimen(rows)
    specimen = target["spec"]
    full = TRACKED_LOG.search(target["note"]).group(0)
    assert full in target["note"], "the specimen row cites the tracked path"
    # The bare half of the same path, which is what the 25 rows wrote before HS-018 scoped them: the resolver's
    # cited-directory rule has to find its own file, not one it happens to share a directory with.
    target["note"] = target["note"].replace(full, "logs/" + full.rsplit("/", 1)[1])
    copy = tmp_path / "register.tsv"
    write_rows(copy, rows)
    before = {r["spec"]: dict(r) for r in rows}
    first = run_tool("--register", str(copy), "--apply")
    assert first.returncode == 0, first.stdout + first.stderr
    assert "relocatable_rows 1" in first.stdout.splitlines()[0], first.stdout
    after = {r["spec"]: r for r in read_rows(copy)}
    assert set(before) == set(after), "the resolver must not add or drop rows"
    moved = set()
    for spec, row in before.items():
        for column in VERDICT_COLUMNS:
            assert row[column] == after[spec][column], f"{spec}.{column} changed - the resolver writes citations only"
        for column in CITATION_COLUMNS:
            if row[column] != after[spec][column]:
                moved.add((spec, column))
    assert moved == {(specimen, "note")}, sorted(moved)
    assert full in after[specimen]["note"], "the rewrite restores the tracked path"
    second = run_tool("--register", str(copy))
    assert "relocatable_rows 0" in second.stdout.splitlines()[0], second.stdout


def write_rows(path, rows):
    header = list(read_rows(REGISTER)[0].keys())
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
