r"""The Help coverage ledger must be checkable, and its check must be able to fail.

Why this file exists: ``build-help-coverage-matrix.mjs`` derives
``help-coverage-matrix.tsv`` (one row per Help topic, 974 of them) from the Help outline, the two
committed parity matrices, the toolbar table, the topic verdicts and the E2E register. For the whole
life of that instrument nothing in the tracked suite ran it, so when HS-020 (#2812) booked
``activity-relationships-v26`` as a CI row and HS-021 (#2814) did the same for
``activity-network-v26``, nobody re-ran the generator and main carried a red ``--check`` from those
merges: 22 derived rows went on saying ``activity-relationships-v26:PARTIAL`` against a register that
had moved the row to VERIFIED. This unit regenerates the ledger (``docs/qa/CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md``
was already current) and books the guard, in the shape ``tests/test_toolbar_parity_check.py``
established for the sibling tool: run the instrument the way a contributor would, over a throwaway
copy of its own inputs, so a drift or a silently ignored flag fails in CI rather than in someone's
next rebase.

Four things are pinned, plus the invariant the drift broke:

- the committed tree passes, and passing writes nothing - a check that "verifies" by regenerating is
  the defect, not the fix;
- an argument the tool does not know exits 2 *before an input is read*, instead of falling through to
  the write path with exit code 0. Measured on the pre-COV-03 tree: ``--checkk`` printed "wrote ..."
  and exited 0. ``tests/test_cubi_command_register_check.py`` booked that class for one sibling and
  ``test_toolbar_parity_check.py`` for the other; this instrument had the same hole open;
- hand-writing a cell in the generated table reddens the check - the direction a tempting "quick fix"
  takes, and invisible in a verdict diff;
- the derived status follows the register, so a booking that does not re-run the generator turns this
  file red instead of quietly contradicting the ledger it claims to summarise.

The probe skips only when ``node`` is absent. A non-zero probe is a hard failure rather than a skip:
on a clean main this check has exactly one legitimate reason to be red, and it is the one this file
is here to catch.
"""

import hashlib
import pathlib
import re
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
AUDIT = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit"
TOOL_REL = AUDIT / "build-help-coverage-matrix.mjs"
MATRIX_REL = AUDIT / "help-coverage-matrix.tsv"
LEDGER_REL = pathlib.Path("docs") / "qa" / "CUBI_V26_HELP_COVERAGE_MATRIX_2026-12-02.md"
SUITE_REL = pathlib.Path("docs") / "qa" / "CUBI_V26_E2E_SUITE_STATUS_2026-12-01.tsv"

INPUTS = (
    TOOL_REL,
    AUDIT / "help-toolbar-parity.tsv",
    AUDIT / "help-topic-verdicts.tsv",
    pathlib.Path("docs") / "reference" / "help" / "engineering-v26" / "outline.json",
    pathlib.Path("docs") / "qa" / "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md",
    pathlib.Path("docs") / "qa" / "CUBI_V26_CONTEXT_MENU_MATRIX_2026-12-01.md",
    SUITE_REL,
    MATRIX_REL,
    LEDGER_REL,
)

#: A row the instrument derives rather than copies: "Add activities in the Activity Network", whose
#: audit_evidence cell is assembled from the register statuses of the three relationship specs. Row
#: identity is asserted before anything edits it, so the table growing by a row cannot silently move
#: a planted edit onto a different topic.
DRIFT_ROW = 307
DRIFT_TITLE = "Add activities in the Activity Network"
CITED_SPECS = ("activity-network-v26", "activity-relationships-v26", "relationships-v26")

STATUS_TOKEN = re.compile(r"([a-z0-9][a-z0-9\-]*-v26):([A-Z][A-Z _]*)")


def _run(root: pathlib.Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["node", str(root / TOOL_REL), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(root),
    )


def _lines(path: pathlib.Path) -> list[str]:
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n").split("\n")


def _rows(path: pathlib.Path) -> list[list[str]]:
    return [line.split("\t") for line in _lines(path) if line.strip()]


def _write_rows(path: pathlib.Path, rows: list[list[str]]) -> None:
    path.write_bytes(("\n".join("\t".join(row) for row in rows) + "\n").encode("utf-8"))


def _snapshot(root: pathlib.Path) -> dict[str, str]:
    return {
        rel.as_posix(): hashlib.sha256((root / rel).read_bytes()).hexdigest()[:16]
        for rel in INPUTS
        if (root / rel).exists()
    }


def _register_statuses(root: pathlib.Path) -> dict[str, str]:
    rows = _rows(root / SUITE_REL)
    header = rows[0]
    return {r[0]: r[header.index("status")].strip() for r in rows[1:] if r and r[0]}


def _status_disagreements(root: pathlib.Path) -> list[tuple[int, str, str, str]]:
    """Every ``<spec>:<STATUS>`` the derived ledger prints that its register row does not carry."""

    statuses = _register_statuses(root)
    out: list[tuple[int, str, str, str]] = []
    for number, line in enumerate(_lines(root / MATRIX_REL), 1):
        for match in STATUS_TOKEN.finditer(line):
            spec, cited = match.group(1), match.group(2).strip()
            if spec in statuses and statuses[spec] != cited:
                out.append((number, spec, cited, statuses[spec]))
    return out


@pytest.fixture()
def tree(tmp_path):
    """The tool and its six inputs plus its two outputs, at the relative depths it resolves."""

    if shutil.which("node") is None:
        pytest.skip("node is not on PATH, so the coverage instrument cannot be exercised here")
    for rel in INPUTS:
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / rel, dst)
    probe = _run(tmp_path, "--check")
    assert probe.returncode == 0, (
        "the committed tree does not pass its own coverage check, so every gate in this file is moot: "
        "%s" % ((probe.stderr or probe.stdout).strip()[:400])
    )
    return tmp_path


def test_the_check_passes_on_the_committed_tree_and_writes_nothing(tree) -> None:
    before = _snapshot(tree)

    result = _run(tree, "--check")

    assert result.returncode == 0, result.stderr[:600]
    assert "matches its inputs" in result.stdout, result.stdout[:400]
    assert _snapshot(tree) == before, "a read-only check rewrote one of its own inputs or outputs"


def test_an_unknown_argument_refuses_before_an_input_is_read(tree) -> None:
    """A mistyped --check must not fall through to the write path, which is what it used to do."""

    before = _snapshot(tree)
    (tree / SUITE_REL).unlink()  # any fall-through to a read now raises ENOENT, not the refusal

    result = _run(tree, "--checkk")

    assert result.returncode == 2, (result.stdout + result.stderr)[:600]
    assert "unknown arguments" in result.stderr, result.stderr[:400]
    assert "ENOENT" not in result.stderr, (
        "the refusal arrived after the tool had already started reading inputs, so an argument it "
        "does not know is still treated as a request to do something"
    )
    (tree / SUITE_REL).write_bytes((REPO / SUITE_REL).read_bytes())
    assert _snapshot(tree) == before, "the refusal still reached a write"


def test_a_hand_written_cell_in_the_generated_ledger_reddens_the_check(tree) -> None:
    """The generated side is generated: enriching it by hand is the drift, not the fix."""

    rows = _rows(tree / MATRIX_REL)
    assert rows[0][2] == "help_title", rows[0]
    assert rows[DRIFT_ROW - 1][2] == DRIFT_TITLE, rows[DRIFT_ROW - 1][:3]

    sentence = " Hand-enriched on the generated side, which no source row carries."
    rows[DRIFT_ROW - 1][7] = rows[DRIFT_ROW - 1][7] + sentence
    _write_rows(tree / MATRIX_REL, rows)

    drifted = _run(tree, "--check")

    assert drifted.returncode == 1, "a hand-written cell in the generated ledger did not redden the check"
    assert MATRIX_REL.name in drifted.stderr, drifted.stderr[:400]


def test_the_derived_status_follows_the_register_it_summarises(tree) -> None:
    """Book a row back to PARTIAL in the register and the ledger has to say PARTIAL on re-run.

    This is the exact move HS-020 made in the other direction: it changed a register row and left the
    derived table alone. Here the change is planted, so the gate must follow it rather than the commit.
    """

    statuses = _register_statuses(tree)
    assert statuses["activity-relationships-v26"] == "VERIFIED", statuses["activity-relationships-v26"]
    assert not _status_disagreements(tree), _status_disagreements(tree)[:4]

    rows = _rows(tree / SUITE_REL)
    header = rows[0]
    column = header.index("status")
    for row in rows[1:]:
        if row and row[0] == "activity-relationships-v26":
            row[column] = "PARTIAL"
    _write_rows(tree / SUITE_REL, rows)

    regenerate = _run(tree)
    assert regenerate.returncode == 0, regenerate.stderr[:600]
    checked = _run(tree, "--check")
    assert checked.returncode == 0, checked.stderr[:600]

    cell = _rows(tree / MATRIX_REL)[DRIFT_ROW - 1][7]
    for spec in CITED_SPECS:
        assert f"{spec}:" in cell, cell[:400]
    assert "activity-relationships-v26:PARTIAL" in cell, (
        "the derived ledger stopped following the register, so a booking can no longer move it and "
        "this file has become a transcription: " + cell[:400]
    )
    assert "activity-relationships-v26:VERIFIED" not in cell, cell[:400]
    assert not _status_disagreements(tree), _status_disagreements(tree)[:4]


def test_the_committed_ledger_agrees_with_the_committed_register() -> None:
    """The invariant #2812 and #2814 broke, measured over the whole tree rather than one row.

    ``help-coverage-matrix.tsv`` cites 71 distinct harnesses across its 974 rows. Every ``<spec>:<STATUS>``
    it prints has to be the status that register row carries today - on the pre-COV-03 tree this found 22
    rows still reading ``activity-relationships-v26:PARTIAL`` after that row had been booked VERIFIED.
    """

    disagreements = _status_disagreements(REPO)
    assert not disagreements, (
        "the derived coverage ledger contradicts the register it summarises (row, spec, cited, actual): "
        + str(disagreements[:6])
        + " - re-run build-help-coverage-matrix.mjs without --check"
    )
