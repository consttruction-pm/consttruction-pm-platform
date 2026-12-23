r"""The toolbar-parity check must be able to fail, and must refuse to pretend otherwise.

Why this file exists: ``build-toolbar-parity.mjs --check`` has always reddened when a row of the
generated ``help-toolbar-parity.tsv`` is not what ``toolbar-verdicts.tsv`` produces, yet PR #2643
landed a hand-enriched sentence in row 104 of the generated table - the side the generator overwrites -
and main carried a red check from that merge until line 5 reported it on 2026-12-22. Nothing in the
tracked suite ran the instrument, so the one guard that existed was a guard nobody invoked. Line 3
owns this tooling, so the repair is not only the row (that verdict reason now carries the measured
sentence) but the gate: these legs run the check the way a contributor would, over a throwaway copy of
the five inputs, so a drift or a silently ignored flag fails in CI rather than in someone's next
rebase.

Four things are pinned:

- the committed tree passes, and passing writes nothing - a check that "verifies" by regenerating is
  the defect, not the fix;
- an argument the tool does not know exits 2 before an input is read, instead of falling through to
  the write path with exit code 0. ``tests/test_cubi_command_register_check.py`` booked that class for
  the sibling tool; the same trap was open here;
- enriching the generated table's ``note`` by hand reddens the check - the direction PR #2643 took,
  which costs one string to plant and is invisible in a verdict diff;
- the same sentence carried in the verdict table's ``reason`` regenerates green, and the derived note
  then equals the verdict reason byte for byte, which is what "the verdict owns the prose" has to mean.

The probe skips only when ``node`` is absent. A non-zero probe is a hard failure rather than a skip:
on a clean main the check has exactly one legitimate reason to be red, and it is the one this file is
here to catch.
"""

import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
AUDIT = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit"
TOOL_REL = AUDIT / "build-toolbar-parity.mjs"
VERDICTS_REL = AUDIT / "toolbar-verdicts.tsv"
PARITY_REL = AUDIT / "help-toolbar-parity.tsv"

INPUTS = (
    TOOL_REL,
    VERDICTS_REL,
    PARITY_REL,
    AUDIT / "help-toolbar-register.tsv",
    pathlib.Path("apps") / "web" / "src" / "workspace-toolbar-registry.ts",
    pathlib.Path("apps") / "web" / "src" / "workspace-desktop-shell.ts",
    pathlib.Path("apps") / "web" / "src" / "workspace-model.ts",
)

#: Project > Maintain Baselines, the row PR #2643 enriched on the generated side. Row identity, not
#: the number, is asserted before any leg edits it, so the file growing by one row cannot silently
#: move a planted edit onto a different command.
DRIFT_ROW = 104
DRIFT_LABEL = "Maintain Baselines"


def _run(root: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["node", str(root / TOOL_REL), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(root),
    )


def _rows(path: pathlib.Path) -> list[list[str]]:
    text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    return [line.split("\t") for line in text.rstrip("\n").split("\n")]


def _write_rows(path: pathlib.Path, rows: list[list[str]]) -> None:
    path.write_bytes(("\n".join("\t".join(row) for row in rows) + "\n").encode("utf-8"))


def _snapshot(root: pathlib.Path) -> dict[str, bytes]:
    return {rel.as_posix(): (root / rel).read_bytes() for rel in (VERDICTS_REL, PARITY_REL)}


@pytest.fixture()
def tree(tmp_path):
    """The tool and its four inputs plus the three sources, at the relative depths it resolves."""

    if shutil.which("node") is None:
        pytest.skip("node is not on PATH, so the parity instrument cannot be exercised here")
    for rel in INPUTS:
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, dst)
    probe = _run(tmp_path, "--check")
    assert probe.returncode == 0, (
        "the committed tree does not pass its own parity check, so every gate in this file is moot: "
        "%s" % ((probe.stderr or probe.stdout).strip()[:400])
    )
    return tmp_path


def test_the_check_passes_on_the_committed_tree_and_writes_nothing(tree) -> None:
    before = _snapshot(tree)

    result = _run(tree, "--check")

    assert result.returncode == 0, result.stderr[:600]
    assert "matches the register" in result.stdout, result.stdout[:400]
    assert _snapshot(tree) == before, "a read-only check rewrote one of its own inputs"


def test_an_unknown_argument_refuses_instead_of_taking_the_write_path(tree) -> None:
    before = _snapshot(tree)

    result = _run(tree, "--checkk")

    assert result.returncode == 2, (result.stdout + result.stderr)[:600]
    assert "unknown arguments" in result.stderr, result.stderr[:400]
    assert _snapshot(tree) == before, (
        "the refusal still reached a write, so a mistyped --check keeps reporting success over a "
        "tree it quietly regenerated"
    )


def test_the_generated_note_column_belongs_to_the_verdict_reason(tree) -> None:
    """Drift the derived row: red. Carry it in the verdict: green, with the note copied verbatim."""

    parity = _rows(tree / PARITY_REL)
    assert parity[0][-1] == "note", parity[0][-1]
    assert parity[DRIFT_ROW - 1][3] == DRIFT_LABEL, parity[DRIFT_ROW - 1][:4]

    sentence = " Hand-enriched on the generated side, which no verdict row carries."
    parity[DRIFT_ROW - 1][-1] = parity[DRIFT_ROW - 1][-1] + sentence
    _write_rows(tree / PARITY_REL, parity)

    drifted = _run(tree, "--check")
    assert drifted.returncode == 1, "a hand-written note in the generated table did not redden the check"
    assert PARITY_REL.name in drifted.stderr, drifted.stderr[:400]

    verdicts = _rows(tree / VERDICTS_REL)
    assert verdicts[0] == ["toolbar", "leaf", "status", "cubi_command", "reason"], verdicts[0]
    assert verdicts[DRIFT_ROW - 1][1] == DRIFT_LABEL, verdicts[DRIFT_ROW - 1][:2]
    verdicts[DRIFT_ROW - 1][4] = verdicts[DRIFT_ROW - 1][4] + sentence
    _write_rows(tree / VERDICTS_REL, verdicts)

    regenerate = _run(tree)
    assert regenerate.returncode == 0, regenerate.stderr[:600]
    checked = _run(tree, "--check")
    assert checked.returncode == 0, checked.stderr[:600]

    note = _rows(tree / PARITY_REL)[DRIFT_ROW - 1][-1]
    reason = _rows(tree / VERDICTS_REL)[DRIFT_ROW - 1][4]
    assert note.endswith(sentence) and note == reason, (
        "the derived note stopped being the verdict reason verbatim, so the two tables disagree "
        "about what the audit claimed"
    )


def test_landed_baseline_delete_evidence_lives_in_the_verdict_table() -> None:
    """The row 104 sentence this unit moved: present once, and on the side that survives regeneration."""

    reason = _rows(REPO / VERDICTS_REL)[DRIFT_ROW - 1][4]
    note = _rows(REPO / PARITY_REL)[DRIFT_ROW - 1][-1]

    assert reason == note, "the committed verdict and the committed derived note disagree on row 104"
    for claim in (
        "p6-baseline-delete.v1",
        "Permission.PROJECT_WRITE",
        "renderBaselineMaintainDialog",
        "BASELINE_ACTIVE_NOTE",
        "BASELINE_PROJECT_SLOT_NOTE",
        "Rename is the missing part",
        "slot assignment already exists",
    ):
        assert claim in reason, (claim, reason[:400])
    assert "rename-plus-slot-assignment" not in reason, (
        "the stale wording returned: slot assignment is shipped, so calling it missing under-scores "
        "the surface the register itself points at"
    )
