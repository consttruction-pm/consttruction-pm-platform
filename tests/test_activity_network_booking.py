"""HS-021: `activity-network-v26`'s row stops claiming a tally nothing can reproduce.

The row read VERIFIED / 4 passed / 0 failed / `4+1-5` with `root_cause needs-review (fixed)` and
`evidence_source spec re-run (isolated runtime)`, while its own note said *"9/9 scenarios passed"* at head `1cc7b4d`.
Three different numbers in one row, and no committed artifact decides between them: the only artifacts this harness
ever produced that are tracked are six November-and-December local legs, and every one of them is unusable as a
witness for the same reason HS-020 found on its sibling - `record()` spread the scenario's return value after the
record's own fields, and two bodies return the edge they had just opened, so scenarios 04 and 05 published
`REL-RPS-100` as their id. Read straight out of `activity-network-v26-2026-11-13`, the id list is
`01, 02, 03, REL-RPS-100, REL-RPS-100, 06, 07, 08, 09`: nine scenarios, two of them sharing one address.

This unit fixes the recorder the way HS-020 fixed its own, witnesses the fixed harness on a CI leg, and books the row
from that artifact. Five tests, all offline: the instrument refuses the *committed* colliding artifact rather than a
planted one (1); a typo is still refused while a tree harness is bookable (2); the booked row reproduces byte-for-byte
from the tracked artifact and its tally is the artifact's, not the note's (3); `needs-review (fixed)` survives a clean
re-score unchanged, which is what stops the closure rule from stacking text onto a row that is already closed (4); and
the harness cannot shadow a reserved key silently any more (5).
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
HARNESS = REPO / "apps/web/e2e/activity-network-v26.mjs"
EVIDENCE = REPO / "docs/workspace/evidence"
SPEC = "activity-network-v26"
COLLIDING = EVIDENCE / "activity-network-v26-2026-11-13"
COLLIDING_HEAD = "a9776bb9ed8d16a2f5752b5b0909f74f002a5c2a"
RESERVED = ("id", "name", "status", "at")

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


def run_sync(*args, timeout=600):
    return subprocess.run(
        ["node", str(SYNC), *[str(a) for a in args]],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )


def booked():
    """The row and the artifact it claims, resolved from the register itself rather than from a constant here."""
    row = rows()[SPEC]
    found = re.search(r"github-actions run (\d+)", row["evidence_source"])
    assert found, (row["evidence_source"], "the row no longer books a CI leg, which is the claim this file exists to keep")
    run = found.group(1)
    artifact = EVIDENCE / f"{SPEC}-ci-{run}" / f"{SPEC}.json"
    assert artifact.is_file(), f"the row books run {run} and no artifact is tracked for it at {artifact}"
    return row, run, json.loads(artifact.read_text(encoding="utf-8")), artifact


def test_the_instrument_refuses_the_committed_colliding_artifact():
    """The refusal is demonstrated on a witness this repository already tracks, not on a mutant.

    `activity-network-v26-2026-11-13` is green on its face - 9 passed, 0 failed, no exceptions, console errors or API
    failures - and its `gitHead` equals its `testedCodeSha`, so the only thing standing between it and a booked row is
    the id collision. If the sync ever stops refusing that, this test is the tripwire.
    """
    artifact = COLLIDING / f"{SPEC}.json"
    assert artifact.is_file(), "the November leg this test refuses is gone, so the refusal below proves nothing"
    payload = json.loads(artifact.read_text(encoding="utf-8"))
    ids = [s["id"] for s in payload["scenarios"]]
    assert ids.count("REL-RPS-100") == 2, ids
    assert payload["gitHead"] == payload["testedCodeSha"] == COLLIDING_HEAD, payload["gitHead"]
    assert not (payload["exceptions"] or payload["consoleErrors"] or payload["apiFailures"])

    proc = run_sync(
        f"--artifacts={COLLIDING.as_posix()}", f"--register={REGISTER.as_posix()}",
        f"--head={COLLIDING_HEAD}", "--run=1", f"--only={SPEC}",
    )
    assert proc.returncode == 1, (proc.returncode, proc.stdout[-500:])
    assert "duplicate scenario ids in the artifact" in proc.stdout, proc.stdout[-500:]
    assert "APPLIED" not in proc.stdout, proc.stdout[-300:]


def test_a_name_that_is_not_a_harness_is_still_refused(tmp_path):
    """The derived universe is what makes this row bookable at all, and it must not become a spell checker."""
    empty = tmp_path / "no-artifacts"
    empty.mkdir()
    for typo in ("activity-network-v26-typo", "apps/web/e2e/activity-scale-v26"):
        proc = run_sync(
            f"--artifacts={empty.as_posix()}", f"--register={REGISTER.as_posix()}",
            "--head=" + "1" * 40, "--run=1", f"--only={typo}",
        )
        assert proc.returncode == 2, (typo, proc.returncode, proc.stdout[-400:])
        assert "cannot book: " + typo + " -" in proc.stdout, (typo, proc.stdout[-400:])
        assert "listed witnesses" in proc.stdout and "apps/web/e2e/*-v26.mjs" in proc.stdout, proc.stdout[-400:]


def test_the_booked_row_reproduces_from_the_tracked_artifact(tmp_path):
    """The tally comes from the artifact: nine scenarios, nine pass, zero fail - not `4+1-5`, not "9/9" prose.

    The copy is a temp register, so the instrument is exercised for real (read, score, write) without this test
    touching the tree it judges.
    """
    row, run, payload, artifact = booked()
    assert payload["gitHead"] == payload["testedCodeSha"], payload["gitHead"]
    ids = [s["id"] for s in payload["scenarios"]]
    assert len(ids) == len(set(ids)) == 9, ids
    assert ids == ["%02d" % n for n in range(1, 10)], ids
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
    assert "APPLIED 1 rows" in proc.stdout, proc.stdout[-500:]
    assert rows(copy)[SPEC] == row, {
        k: (rows(copy)[SPEC][k][:200], row[k][:200]) for k in row if rows(copy)[SPEC][k] != row[k]
    }
    assert row["status"] == "VERIFIED" and row["failed"] == "0" and row["passed"] == "9", row
    assert row["scenarios"] == "9+0-9", row["scenarios"]
    assert all(i in row["note"] for i in ids[:4]), row["note"][:300]


def test_a_closed_root_cause_survives_a_clean_re_score_byte_identical(tmp_path):
    """`needs-review (fixed)` must not become `needs-review (fixed) (fixed)`.

    HS-020 added the closure rule with this row's defect in mind; this is the other half - a cause that is already
    closed, on a harness that is genuinely re-witnessed, leaves the column exactly as it found it.
    """
    _row, run, payload, artifact = booked()
    copy = tmp_path / "register.tsv"
    lines = raw(REGISTER).split("\n")
    cols = lines[0].split("\t")
    idx = next(i for i, line in enumerate(lines) if line.startswith(SPEC + "\t"))
    cells = lines[idx].split("\t")
    assert cells[cols.index("root_cause")].endswith("(fixed)"), cells[cols.index("root_cause")]
    cells[cols.index("root_cause")] = "needs-review (fixed)"
    lines[idx] = "\t".join(cells)
    copy.write_text("\n".join(lines), encoding="utf-8", newline="")
    proc = run_sync(
        f"--artifacts={artifact.parent.as_posix()}", f"--register={copy.as_posix()}",
        f"--head={payload['gitHead']}", f"--run={run}", f"--only={SPEC}", "--apply",
    )
    assert proc.returncode == 0, proc.stdout[-700:]
    assert rows(copy)[SPEC]["root_cause"] == "needs-review (fixed)", rows(copy)[SPEC]["root_cause"]


def test_the_harness_cannot_shadow_a_reserved_key_silently():
    """`id` is the register's address for a scenario; this harness wrote over it twice and now cannot do it quietly."""
    text = HARNESS.read_text(encoding="utf-8")
    assert "RESERVED_SCENARIO_KEYS" in text and "REPORT_SHAPE" in text, "the record() guard is gone"
    assert "return { id: edge.id" not in text, "a scenario body returns an edge id as `id` again"
    assert "edgeId: edge.id" in text, "where did the edge ids go?"
    bodies = re.findall(r'await scenario\("(\d+)",\s*"(?:[^"\\]|\\.)*",\s*async \(\) => \{(.*?)\n    \}\);', text, re.S)
    assert len(bodies) == 9, len(bodies)
    for sid, body in bodies:
        for ret in re.findall(r"\n      return \{(.*?)\};", body, re.S):
            keys = re.findall(r"(?<![\w.])([A-Za-z_][A-Za-z0-9_]*)\s*:", ret)
            shadow = [k for k in keys if k in RESERVED]
            assert not shadow, (sid, shadow, ret.strip()[:160])


def test_the_row_is_a_ci_witness_now_and_the_gate_reads_it_green():
    """Two of the register's 89 CI rows have a committed artifact; this harness is one of them by construction.

    Re-pinning is what the gate demands rather than accepts: the census has to describe the register it judges, and the
    run map has to see the leg the row books.
    """
    row, run, payload, _artifact = booked()
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert SPEC not in baseline["phrase_only_specs"], "the baseline still pins a row this unit witnessed"
    assert baseline["kinds"]["phrase-only"] == len(baseline["phrase_only_specs"]), baseline["kinds"]
    assert baseline["rows"] == len(rows()), (baseline["rows"], len(rows()))
    assert baseline["kinds"]["ci"] == sum(
        1 for r in rows().values() if "github-actions run" in r["evidence_source"]
    ), (baseline["kinds"], sum(1 for r in rows().values() if "github-actions run" in r["evidence_source"]))
    map_runs = json.loads(RUN_MAP.read_text(encoding="utf-8"))["runs"]
    assert run in map_runs, "the row books a run the captured map cannot see"
    assert map_runs[run]["conclusion"] == "success", map_runs[run]
    assert payload["gitHead"][:9] in row["note"], (row["note"][:200], payload["gitHead"])
    assert re.search(r"github-actions run \d+ \(line5-browser-witness\)", row["evidence_source"]), row["evidence_source"]
    proc = subprocess.run(["node", str(GATE), "--check"], cwd=str(REPO),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    assert proc.returncode == 0, proc.stdout[-900:] + proc.stderr[-400:]
    assert "0 rows refusing" in proc.stdout, proc.stdout[-500:]
