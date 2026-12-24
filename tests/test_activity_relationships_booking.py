"""HS-020: activity-relationships-v26's row is booked from a CI leg, and the booking instrument no longer needs asking.

The row read PARTIAL / 1 passed / 1 failed on `root_cause test-side:runtime-start`, `evidence_source isolated-log`,
`note managed preview runtime never became healthy on its port`. That is a true sentence about a local run in
November and nothing at all about the tree, and the register's own instrument could not correct it:
`scenario-register-row-sync.mjs` kept a hand-written universe of 81 harness names against the 140 harnesses in
`apps/web/e2e`, so `--only=activity-relationships-v26` answered *"harnesses this sync does not know"*. Measured on
this head, 56 of the register's 138 rows named a harness file that exists and could not be re-scored by the tool that
scores rows - the road that ends in hand-typed numbers, which is the shape CB-65b refused to leave in the register
and HS-019 found in the keyboard matrix's carry file.

Re-witnessing then found a second defect, on the harness side. Run 51546048968 was green (11 scenarios, 11 pass,
0 exceptions/console errors/API failures) and the sync still refused it: **duplicate scenario ids in the artifact**.
Eight of the eleven scenario bodies return the relationship they had just drawn, and `record()` spread those details
after the record's own fields, so scenario `02` was published as `REL-MY1AZOA8-W5B2OT` and `07` - which edits that
same relationship - published the identical id again. A row whose ids are different on every run cannot be re-scored
against anything, so the harness now returns `relationshipId`, and `record()` fails loudly naming the scenario if a
reserved key is shadowed again.

Seven tests, all offline: the universe accepts an unlisted tree harness and still aborts on a typo (1, 2); the booked
row reproduces byte-for-byte from the tracked artifact rather than from typing (3); the instrument's own control mode
refuses the shadowed-id shape that produced this finding (4); the harness cannot shadow a reserved key silently (5);
a stale root cause closes on a clean re-score and a closed one stays closed (6); and the row left HS-018's
phrase-only class with the baseline re-pinned to follow it (7).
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
HARNESS = REPO / "apps/web/e2e/activity-relationships-v26.mjs"
E2E_DIR = REPO / "apps/web/e2e"
SPEC = "activity-relationships-v26"
RESERVED = ("id", "name", "status", "at")

pytestmark = pytest.mark.skipif(
    shutil.which("node") is None or shutil.which("git") is None,
    reason="the register's booking instrument and the run-claim gate are node tools",
)


def raw(path):
    """The register's bytes with its own line endings preserved, then normalised to LF.

    `Path.read_text(newline=…)` only exists on 3.13+, and this suite runs on 3.11 and 3.12 too, so the
    newline-off read goes through the handle rather than the convenience method.
    """
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read().replace("\r\n", "\n")


def rows(path=REGISTER):
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["spec"]: r for r in csv.DictReader(handle, delimiter="\t") if r.get("spec")}


def run_sync(*args, control=False, timeout=600):
    env = {**os.environ, "CB53_SYNC_CONTROL": "1"} if control else None
    return subprocess.run(
        ["node", str(SYNC), *[str(a) for a in args]],
        cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, env=env,
    )


def listed_names():
    """The hand-annotated half of the instrument's universe, read out of the tool that uses it."""
    text = SYNC.read_text(encoding="utf-8")
    block = re.search(r"const HARNESS_NAMED = \[(.*?)\n\];", text, re.S)
    assert block, "scenario-register-row-sync.mjs no longer holds its annotated harness list in one block"
    return {n[:-4] if n.endswith(".mjs") else n for n in re.findall(r'"([a-z0-9\-\.]+)"', block.group(1))}


def tree_harnesses():
    return {p.name[: -len(".mjs")] for p in E2E_DIR.glob("*-v26.mjs")}


def booked():
    """The row and the artifact it claims, resolved from the register itself rather than from a constant here."""
    row = rows()[SPEC]
    found = re.search(r"github-actions run (\d+)", row["evidence_source"])
    assert found, (row["evidence_source"], "the row no longer books a CI leg, which is the claim this file exists to keep")
    run = found.group(1)
    artifact = TOOLS.parent.parent.parent / "workspace/evidence" / f"{SPEC}-ci-{run}" / f"{SPEC}.json"
    assert artifact.is_file(), f"the row books run {run} and no artifact is tracked for it at {artifact}"
    return row, run, json.loads(artifact.read_text(encoding="utf-8")), artifact


def test_an_unlisted_harness_that_exists_on_disk_is_bookable(tmp_path):
    """The universe is derived, so a harness nobody remembered to list reaches the artifact check instead of aborting.

    Before this unit the answer was exit 2 - `harnesses this sync does not know` - which is a refusal to look. An
    empty artifact directory now produces the honest refusal (exit 1, nothing under this path) for a harness that has
    a register row and a harness file but no witness yet.
    """
    candidates = sorted(
        spec for spec in rows() if spec != SPEC and spec in tree_harnesses() and spec not in listed_names()
    )
    assert candidates, "every registered harness is now listed, so this test would be proving the old shape"
    empty = tmp_path / "no-artifacts"
    empty.mkdir()
    for spec in candidates[:3]:
        proc = run_sync(
            f"--artifacts={empty.as_posix()}", f"--register={REGISTER.as_posix()}",
            "--head=" + "1" * 40, "--run=1", f"--only={spec}",
        )
        assert proc.returncode == 1, (spec, proc.returncode, proc.stdout[-400:])
        assert "does not know" not in proc.stdout + proc.stderr, (spec, proc.stdout[-300:])
        assert "no scenario-bearing report found" in proc.stdout, (spec, proc.stdout[-300:])
    universe = next((l for l in proc.stdout.splitlines() if l.startswith("UNIVERSE ")), "")
    assert "tree=%d" % len(tree_harnesses()) in universe, (universe, len(tree_harnesses()))


def test_a_name_that_is_not_a_harness_still_aborts(tmp_path):
    """Derivation widens what is bookable, not what is accepted: a typo has to fail loudly, and say what it checked."""
    empty = tmp_path / "no-artifacts"
    empty.mkdir()
    for typo in ("activity-scale-v26-typo", "apps/web/e2e/activity-scale-v26"):
        proc = run_sync(
            f"--artifacts={empty.as_posix()}", f"--register={REGISTER.as_posix()}",
            "--head=" + "1" * 40, "--run=1", f"--only={typo}",
        )
        assert proc.returncode == 2, (typo, proc.returncode, proc.stdout[-400:])
        assert "cannot book" in proc.stdout, (typo, proc.stdout[-300:])
        assert "listed witnesses" in proc.stdout and "apps/web/e2e/*-v26.mjs" in proc.stdout, proc.stdout[-400:]


def test_the_booked_row_reproduces_from_the_tracked_artifact(tmp_path):
    """No hand-typed numbers: re-scoring the committed artifact rewrites the row to exactly what is committed.

    The copy is a temp register, so the instrument is exercised for real (read, score, write) without this test
    touching the tree it judges.
    """
    row, run, payload, artifact = booked()
    assert payload["gitHead"] == payload["testedCodeSha"], payload["gitHead"]
    head = payload["gitHead"]
    tracked = subprocess.run(["git", "ls-files", "--", artifact.relative_to(REPO).as_posix()],
                             cwd=str(REPO), capture_output=True, text=True).stdout.strip()
    assert tracked == artifact.relative_to(REPO).as_posix(), "the witness is not tracked, so a reader cannot open it"

    copy = tmp_path / "register.tsv"
    copy.write_text(raw(REGISTER), encoding="utf-8", newline="")
    proc = run_sync(
        f"--artifacts={artifact.parent.as_posix()}", f"--register={copy.as_posix()}",
        f"--head={head}", f"--run={run}", f"--only={SPEC}", "--apply",
    )
    assert proc.returncode == 0, proc.stdout[-900:] + proc.stderr[-400:]
    assert "APPLIED 1 rows" in proc.stdout, proc.stdout[-500:]
    assert rows(copy)[SPEC] == row, {
        k: (rows(copy)[SPEC][k][:200], row[k][:200]) for k in row if rows(copy)[SPEC][k] != row[k]
    }


def test_the_control_mode_refuses_a_shadowed_scenario_id(tmp_path):
    """The shape that made this unit is now one of the instrument's own falsifications.

    A control run over the booked artifact must refuse a report whose scenario ids collide, and the closing sentence
    has to agree with the number of verdicts printed - the drift HS-013 caught in this file's exit code.
    """
    _row, run, payload, artifact = booked()
    proc = run_sync(
        f"--artifacts={artifact.parent.as_posix()}", f"--register={REGISTER.as_posix()}",
        f"--head={payload['gitHead']}", f"--run={run}", f"--only={SPEC}", control=True,
    )
    assert proc.returncode == 0, proc.stdout[-900:] + proc.stderr[-400:]
    verdicts = [l for l in proc.stdout.splitlines() if l.startswith("CONTROL ") and "caught=" in l]
    assert len(verdicts) >= 9, [l[:60] for l in verdicts]
    shadow = [l for l in verdicts if l.startswith("CONTROL shadowed_scenario_id")]
    assert shadow and "caught=true" in shadow[0], shadow
    closing = [l for l in proc.stdout.splitlines() if l.startswith(("CONTROL PASS", "CONTROL FAIL"))]
    assert len(closing) == 1 and closing[0].startswith("CONTROL PASS: all "), closing
    assert int(closing[0].split("CONTROL PASS: all ")[1].split(" planted")[0]) == len(verdicts), (closing, len(verdicts))


def test_the_harness_cannot_shadow_a_reserved_key_silently():
    """`id` is the register's address for a scenario; a body may not overwrite it, and now cannot do it quietly."""
    text = HARNESS.read_text(encoding="utf-8")
    assert "RESERVED_SCENARIO_KEYS" in text and "REPORT_SHAPE" in text, "the record() guard is gone"
    bodies = re.findall(r'await scenario\("(\d+)",\s*"(?:[^"\\]|\\.)*",\s*async \(\) => \{(.*?)\n    \}\);', text, re.S)
    assert len(bodies) >= 11, len(bodies)
    for sid, body in bodies:
        for ret in re.findall(r"\n      return \{(.*?)\};", body, re.S):
            keys = re.findall(r"(?<![\w.])([A-Za-z_][A-Za-z0-9_]*)\s*:", ret)
            shadow = [k for k in keys if k in RESERVED]
            assert not shadow, (sid, shadow, ret.strip()[:160])
    assert "relationshipId: created.id" in text or "relationshipId: doomed.id" in text, "where did the ids go?"


def test_a_clean_re_score_closes_a_stale_root_cause_and_leaves_a_closed_one(tmp_path):
    """root_cause used to be copied through, so a VERIFIED row could advertise an unfixed defect.

    Two halves, both run through the real instrument: a bare cause gains the register's own `(fixed)` suffix, and a
    cause that already says so - or already speaks the green vocabulary - is byte-identical after a re-score, which is
    what keeps a lane that re-scores as artifacts arrive from stacking text into the column.
    """
    row, run, payload, artifact = booked()
    assert row["root_cause"].endswith("(fixed)") and "runtime-start" in row["root_cause"], row["root_cause"]

    def rescore(cause):
        copy = tmp_path / f"register-{cause[:12]}.tsv"
        lines = raw(REGISTER).split("\n")
        cols = lines[0].split("\t")
        idx = next(i for i, l in enumerate(lines) if l.startswith(SPEC + "\t"))
        cells = lines[idx].split("\t")
        cells[cols.index("root_cause")] = cause
        lines[idx] = "\t".join(cells)
        copy.write_text("\n".join(lines), encoding="utf-8", newline="")
        proc = run_sync(
            f"--artifacts={artifact.parent.as_posix()}", f"--register={copy.as_posix()}",
            f"--head={payload['gitHead']}", f"--run={run}", f"--only={SPEC}", "--apply",
        )
        assert proc.returncode == 0, proc.stdout[-700:]
        return rows(copy)[SPEC]["root_cause"]

    assert rescore("test-side:runtime-start") == "test-side:runtime-start (fixed)"
    assert rescore("test-side:runtime-start (fixed)") == "test-side:runtime-start (fixed)"
    assert rescore("verified-ci-witness") == "verified-ci-witness"


def test_the_row_left_the_phrase_only_class_and_the_gate_reads_it_green():
    """The only honest way down from HS-018's 24 is a real witness, and the baseline has to follow it.

    Re-pinning is what the gate demands rather than accepts: a stale-high floor would let the class refill to 24
    without anyone re-reading the register.
    """
    row, run, payload, _artifact = booked()
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert SPEC not in baseline["phrase_only_specs"], "the baseline still pins a row this unit witnessed"
    assert baseline["kinds"]["phrase-only"] == len(baseline["phrase_only_specs"]), baseline["kinds"]
    assert baseline["rows"] == len(rows()), (baseline["rows"], len(rows()))
    map_runs = json.loads(RUN_MAP.read_text(encoding="utf-8"))["runs"]
    assert run in map_runs, "the row books a run the captured map cannot see"
    assert map_runs[run]["conclusion"] == "success", map_runs[run]
    assert row["status"] == "VERIFIED" and row["failed"] == "0" and int(row["passed"]) == len(payload["scenarios"])
    ids = [s["id"] for s in payload["scenarios"]]
    assert len(ids) == len(set(ids)), ids
    assert all(i in row["note"] for i in ids[:4]), row["note"][:300]

    proc = subprocess.run(["node", str(GATE), "--check"], cwd=str(REPO),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    assert proc.returncode == 0, proc.stdout[-900:] + proc.stderr[-400:]
    assert "0 rows refusing" in proc.stdout, proc.stdout[-500:]
