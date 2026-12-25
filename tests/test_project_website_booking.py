"""ADM-005 witness-refresh - the project-website row re-books from the fresh CI witness, byte-identically.

The ledger's CI-witness residual (D-724) existed because ADM-005c changed the product (the
notebook's editable row body gained `data-website-field`) after the row's standing witness (run
51040820389 on cc22f619d, 2026-12-22). Run 51757465925 re-walked the same six scenarios on the
main tip 26cb0e4b4, which contains that change; the booking moves the citation and carries the
old witness through the note's single `Previously:` level. Offline pins here, plus the idempotence
leg the other booking tests carry for their own rows."""

import json
import pathlib
import shutil
import subprocess
import os

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOLS = REPO / "docs/qa/tools/v26-help-parity-audit"
SYNC = TOOLS / "scenario-register-row-sync.mjs"
REGISTER = REPO / "docs/qa/CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"
EVIDENCE = REPO / "docs/workspace/evidence"
HEAD = "26cb0e4b449cca89cde1defd3ff8f9a2c8587ad2"
RUN = "51757465925"
OLD_HEAD = "cc22f619d"
OLD_RUN = "51040820389"

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="the register's booking instrument is a node tool",
)


def run_sync(*args, timeout=900):
    env = dict(os.environ)
    env["CI"] = "true"
    return subprocess.run(
        ["node", str(SYNC), *[str(a) for a in args]],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
    )


def rows():
    with REGISTER.open(encoding="utf-8", newline="") as handle:
        import csv
        return {r["spec"]: r for r in csv.DictReader(handle, delimiter="\t") if r.get("spec")}


def row_line(out, spec):
    lines = out.splitlines()
    for i, l in enumerate(lines):
        if l.startswith("ROW %s " % spec):
            assert lines[i + 1].startswith("    "), out[:400]
            return lines[i + 1][4:].split("\t")
    raise AssertionError("no ROW %s line in:\n%s" % (spec, out[:600]))


def tracked_artifact():
    row = rows().get("project-website-v26")
    assert row, "the register has no project-website-v26 row"
    art = EVIDENCE / ("project-website-v26-ci-%s" % RUN)
    report = art / "witness.json"
    assert report.is_file(), "the row cites run %s but %s is not tracked" % (RUN, report)
    return row, report, json.loads(report.read_text(encoding="utf-8"))


def test_row_86_re_books_from_its_tracked_artifact_without_a_byte_change(tmp_path):
    row, report, payload = tracked_artifact()
    assert payload["gitHead"] == payload["testedCodeSha"] == HEAD
    reg_copy = tmp_path / "register.tsv"
    shutil.copyfile(REGISTER, reg_copy)
    out = run_sync("--artifacts=%s" % report.parent.as_posix(), "--register=%s" % reg_copy.as_posix(),
                   "--head=%s" % payload["gitHead"], "--run=%s" % RUN, "--only=project-website-v26", "--apply")
    assert out.returncode == 0, (out.returncode, out.stdout[-700:])
    assert "APPLIED 1 rows" in out.stdout and "(no byte change)" in out.stdout, out.stdout[:500]


def test_row_86_keeps_the_verified_shape_the_unit_booked():
    row, report, payload = tracked_artifact()
    assert payload["status"] == "passed" and payload["passed"] == 6 and payload["failed"] == 0
    assert len(payload["scenarios"]) == 6
    assert payload["scenarios"][0]["id"] == "01"
    assert row["status"] == "VERIFIED"
    assert row["scenarios"] == "6+0-6", row["scenarios"]
    assert row["batch"] == "6/6" and row["isolated"] == "6/6", (row["batch"], row["isolated"])
    assert row["evidence_source"] == "github-actions run 51757465925 (line5-browser-witness)", row["evidence_source"]
    assert row["first_failure"] == "", row["first_failure"]
    assert row["root_cause"] == "verified-ci-witness", row["root_cause"]
    assert row["note"].startswith("Scenario conversion witnessed in CI on 26cb0e4b4:"), row["note"][:120]
    assert " Previously: New harness witnessed in CI on cc22f619d" in row["note"], "the superseded witness must stay named"
    assert row["note"].count(" Previously: ") == 1, row["note"][:300]


def test_the_artifact_the_row_cites_is_the_fresh_witness():
    row, report, payload = tracked_artifact()
    names = sorted(p.name for p in report.parent.iterdir())
    assert names == ["01-publisher-dialog.png", "02-site-published.png", "03-site-edited.png",
                     "04-scheme-lifecycle.png", "05-site-deleted.png", "witness.json"], names
    ids = ",".join(s["id"] for s in payload["scenarios"])
    assert ids == "01,02,03,04,05,06", ids
    assert OLD_RUN not in row["evidence_source"], row["evidence_source"]
