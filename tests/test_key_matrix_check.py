r"""``build-key-matrix.mjs --check`` must compare, not regenerate - and must be able to fail.

Why this file exists: until CB-65a the keyboard-parity generator had no ``--check`` at all. Measured on
pristine ``origin/main 073fad7ce``, ``node docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs
--check`` was accepted as an unknown argument, fell through to the plain generate path, rewrote both
committed matrices (TSV 185017 -> 149142 bytes, MD 62731 -> 62883/62731 -> 54470) and still exited 0. So
the one instrument that could have reported keyboard-matrix drift reported success *while causing it*,
and it dirtied the checkout it was meant to audit. ``tests/test_toolbar_parity_check.py`` booked exactly
this class for the sibling tool; the trap was still open here.

Seven things are pinned:

- an argument the tool does not know exits 2 before any input is read or any row is classified;
- a ``KEY_MATRIX_OUT_DIR`` that does not exist is refused the same way, instead of failing later mid-write;
- generating with the redirect produces the two versioned artefacts and leaves the committed matrices
  byte-for-byte untouched - the test never makes the checkout its bench, which is why the redirect exists;
- ``--check`` over that redirected output is GREEN, so the verdict is derived from the comparison rather
  than printed because the tool ran;
- the same output rewritten with CRLF is still GREEN and is reported as ``eol_only``, because
  ``core.autocrlf`` is true here with no ``.gitattributes`` to say otherwise: LF blobs arrive as CRLF
  while git calls the worktree clean, and a raw compare would read that as drift at line 1 forever;
- one planted character in the CRLF copy reddens it, naming the file and the first differing line - so
  normalisation cannot become a way to lose a real change;
- ``--dry`` writes nothing, and in-place ``--check`` on the real checkout leaves both committed
  matrices byte-identical whatever its verdict is.

The in-place check is red on this head, and this file does not pretend otherwise: CB-65b owns
reconciling that drift (the committed matrix carries stage-41 evidence labels and 36 kB more per-row
text than the generator now derives from the committed stage). The leg therefore pins the *invariant* -
no writes - and accepts either verdict, so landing CB-65b turns nothing in here into a stale assertion.
Every pass writes into a temporary directory and restores the checkout's bytes in a ``finally``.
"""

import hashlib
import os
import pathlib
import subprocess
import tempfile

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "build-key-matrix.mjs"
TOOL = str(TOOL_REL)

#: The two artefacts the generator owns in the repository.
MATRIX_TSV = pathlib.Path("docs") / "qa" / "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv"
MATRIX_MD = pathlib.Path("docs") / "qa" / "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md"
VERSIONED = (MATRIX_TSV, MATRIX_MD)

#: Row identity, not position: the planted edit is placed on a row that exists so a matrix that grows
#: by one row cannot silently move the plant onto a different key.
PLANT_ROW_ID = b"ENG-KEY-K001"
PLANTED_ID = b"ENG-KEY-K00X"


def node_missing() -> bool:
    import shutil

    return shutil.which("node") is None


def _require_node() -> None:
    if node_missing():
        pytest.skip("node is not on PATH, so the generator cannot be exercised here")


def _run(*args: str, out_dir: str | None = None) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if out_dir:
        env["KEY_MATRIX_OUT_DIR"] = out_dir.replace("\\", "/")
    return subprocess.run(
        ["node", TOOL, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(REPO),
        env=env,
        timeout=900,
    )


def _committed_state() -> dict[str, str]:
    return {
        rel.as_posix(): hashlib.sha256((REPO / rel).read_bytes()).hexdigest()
        for rel in VERSIONED
    }


def _stage_dir(tmp_path: pathlib.Path) -> str:
    d = tmp_path / "stage"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)


@pytest.fixture(scope="module")
def generated(tmp_path_factory) -> tuple[str, dict[str, bytes]]:
    """One generator pass, redirected outside the checkout, held for the comparison legs."""

    _require_node()
    stage = _stage_dir(tmp_path_factory.mktemp("keymatrix"))
    before = _committed_state()
    result = _run(out_dir=stage)
    assert result.returncode == 0, (result.stdout + result.stderr)[-800:]
    assert _committed_state() == before, "a redirected generate still touched the committed matrices"
    names = sorted(os.listdir(stage))
    assert [pathlib.Path(n).name for n in names] == [MATRIX_MD.name, MATRIX_TSV.name], names
    files = {n: (pathlib.Path(stage) / n).read_bytes() for n in names}
    return stage, files


def test_unknown_argument_is_refused_before_any_work_is_done(tmp_path) -> None:
    _require_node()
    stage = _stage_dir(tmp_path)
    before = _committed_state()

    result = _run("--chech", out_dir=stage)

    assert result.returncode == 2, (result.stdout + result.stderr)[:600]
    assert "USAGE_ERROR unknown_arguments --chech" in result.stderr, result.stderr[:400]
    assert "matrix rows" not in result.stdout, (
        "the refusal classified the register before rejecting the flag, so a typo still reaches the "
        "code path that writes"
    )
    assert os.listdir(stage) == [], "the refused call wrote into the redirect directory"
    assert _committed_state() == before


def test_a_missing_redirect_directory_is_refused(tmp_path) -> None:
    _require_node()
    missing = str(tmp_path / "not-created")

    result = _run(out_dir=missing)

    assert result.returncode == 2, (result.stdout + result.stderr)[:600]
    assert "USAGE_ERROR out_dir_missing" in result.stderr, result.stderr[:400]


def test_the_verdict_is_derived_from_the_comparison(generated) -> None:
    stage, files = generated
    result = _run("--check", out_dir=stage)

    assert result.returncode == 0, (result.stdout + result.stderr)[-800:]
    assert "CHECK RESULT GREEN" in result.stdout, result.stdout[-600:]
    assert "written=0" in result.stdout, result.stdout[-400:]
    assert {n: (pathlib.Path(stage) / n).read_bytes() for n in files} == files, (
        "--check modified the artefacts it was comparing, which makes its own green meaningless"
    )


def test_line_ending_normalisation_is_not_drift(generated) -> None:
    """core.autocrlf turns these LF artefacts into CRLF on disk; the check must see through that."""

    stage, files = generated
    tsv = pathlib.Path(stage) / MATRIX_TSV.name
    md = pathlib.Path(stage) / MATRIX_MD.name
    crlf = {p: p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n") for p in (tsv, md)}
    for p, b in crlf.items():
        p.write_bytes(b)
    try:
        result = _run("--check", out_dir=stage)
        assert result.returncode == 0, (
            "an identical matrix checked out with CRLF read as drift; the raw compare is the bug "
            "CB-65a replaces, so this verdict has to come from normalised text: "
            + result.stdout[-800:]
        )
        notes = [l for l in result.stdout.splitlines() if "CHECK NOTE eol_only" in l]
        assert len(notes) == 2, result.stdout[-800:]
        assert "eol_only=2" in result.stdout, result.stdout[-400:]

        planted = crlf[tsv].replace(PLANT_ROW_ID, PLANTED_ID, 1)
        assert planted != crlf[tsv], "%s is not in the generated matrix, so the plant tests nothing" % PLANT_ROW_ID
        tsv.write_bytes(planted)
        red = _run("--check", out_dir=stage)
        drift = [l for l in red.stdout.splitlines() if "DIFFERS" in l]
        assert red.returncode == 1, "one planted character in a CRLF artefact did not redden the check"
        assert "CHECK RESULT RED" in red.stdout and "written=0" in red.stdout
        assert len(drift) == 1, red.stdout[-800:]
        assert MATRIX_TSV.name in drift[0] and MATRIX_MD.name not in drift[0], drift
        assert "normalised from" in drift[0], drift[0]
        assert "first difference at line 2" in drift[0], drift[0]
    finally:
        for p, b in crlf.items():
            p.write_bytes(b)
    assert _run("--check", out_dir=stage).returncode == 0, "the stage was not restored after the plant"


def test_dry_writes_nothing(tmp_path) -> None:
    _require_node()
    stage = _stage_dir(tmp_path)
    before = _committed_state()

    result = _run("--dry", out_dir=stage)

    assert result.returncode == 0, (result.stdout + result.stderr)[-600:]
    assert "DRY RESULT written=0" in result.stdout, result.stdout[-400:]
    assert "CHECK RESULT" not in result.stdout, "--dry reported a comparison it did not make"
    assert os.listdir(stage) == [], "--dry wrote the versioned artefacts"
    assert _committed_state() == before


def test_in_place_check_cannot_write_the_matrix_it_audits() -> None:
    """The CB-65a defect itself: on main this exact call regenerated both committed matrices and exited 0."""

    _require_node()
    before = _committed_state()
    try:
        result = _run("--check")
    finally:
        after = _committed_state()
        for rel, digest in before.items():
            p = REPO / rel
            if hashlib.sha256(p.read_bytes()).hexdigest() != digest:
                # A regression here would leave the checkout dirty for every later leg in the session.
                original = subprocess.run(
                    ["git", "show", "HEAD:%s" % rel], capture_output=True, cwd=str(REPO), check=True
                )
                p.write_bytes(original.stdout)
    assert after == before, (
        "--check rewrote a committed matrix, so a gate built on it reports green over a tree it "
        "quietly regenerated"
    )
    verdict = [l for l in result.stdout.splitlines() if "CHECK RESULT" in l]
    assert verdict, "the check printed no verdict at all: %r" % ((result.stdout + result.stderr)[-500:],)
    assert "written=0" in verdict[0], verdict[0]
    if result.returncode == 1:
        # Booked as CB-65b: the committed matrix carries stage-41 evidence labels the generator no
        # longer derives from the committed stage. Either verdict is legal here; silently generating
        # the difference away is not.
        assert "DIFFERS" in result.stdout, verdict[0]
        assert result.stdout.count("  - ") == len(VERSIONED), result.stdout[-800:]
    else:
        assert "CHECK RESULT GREEN" in result.stdout, verdict[0]
