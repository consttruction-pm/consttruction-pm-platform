r"""``build-key-matrix.mjs --check`` must compare, not regenerate - and must be able to fail.

Why this file exists: until CB-65a the keyboard-parity generator had no ``--check`` at all. Measured on
pristine ``origin/main 073fad7ce``, ``node docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs
--check`` was accepted as an unknown argument, fell through to the plain generate path, rewrote both
committed matrices (TSV 185017 -> 149142 bytes, MD 62731 -> 62883/62731 -> 54470) and still exited 0. So
the one instrument that could have reported keyboard-matrix drift reported success *while causing it*,
and it dirtied the checkout it was meant to audit. ``tests/test_toolbar_parity_check.py`` booked exactly
this class for the sibling tool; the trap was still open here.

Sixteen things are pinned:

- an argument the tool does not know exits 2 before any input is read or any row is classified;
- a ``KEY_MATRIX_OUT_DIR`` that does not exist is refused the same way, instead of failing later mid-write;
- generating with the redirect produces the three versioned artefacts and leaves the committed copies
  byte-for-byte untouched - the test never makes the checkout its bench, which is why the redirect exists;
- ``--check`` over that redirected output is GREEN, so the verdict is derived from the comparison rather
  than printed because the tool ran;
- the same output rewritten with CRLF is still GREEN and is reported as ``eol_only``, because
  ``core.autocrlf`` is true here with no ``.gitattributes`` to say otherwise: LF blobs arrive as CRLF
  while git calls the worktree clean, and a raw compare would read that as drift at line 1 forever;
- one planted character in the CRLF copy reddens it, naming the file and the first differing line - so
  normalisation cannot become a way to lose a real change;
- ``--dry`` writes nothing, and in-place ``--check`` on the real checkout leaves both committed
  matrices byte-identical whatever its verdict is;
- the carry file CB-65b introduced is a *validated* input: a malformed row aborts with exit 1 before a
  single byte is written, because a silently skipped carry reads to a reviewer as a repaired register;
- a well-formed carry reaches the register exactly once, and applied / already-matching / premise-moved
  are counted from the comparison rather than inferred from the length of the file;
- ``KEY_MATRIX_NO_OVERRIDES=1`` emits what the evidence alone says, which is what keeps a carried cell
  auditable instead of permanent;
- the committed carry file and the committed register agree cell-for-cell without running anything, and
  ``key-matrix-drift-provenance.mjs --verify`` re-proves each carried cell against the commit it names - and names
  the two ways that proof can be hollow (a commit this clone lacks, a commit it cannot reach), which KB-04b planted
  twice to show the refusals still bite on a carry file that otherwise verifies;
- a row held open for want of an operational witness stays held, in the tool and in the artefact, so no future
  regeneration can publish a VERIFIED that nobody probed (``ENG-KEY-K037``, the rule the inventory states for the queue).

KB-05 adds the four legs the collision work needs, because a register whose verdicts are right can still be a register
whose sentences are wrong:

- the twelve ``BLOCKED_LETTER_COLLISION`` rows are exactly the rows the claims file and the committed adjudication
  table cover, every one of them BLOCKED, and a planted promotion of one to VERIFIED is what proves that pin bites
  rather than reading as a description of today's file;
- no row publishes a bare ``STATIC`` basis while its own evidence column names a runtime dump, with the same
  plant-then-refuse proof that the rule is not certifying an empty set;
- ``ENG-KEY-K026``'s cells are re-derived from the two dumps it cites - the flyout read, the sibling sweep, the
  measured precondition and the Persian locale it warns about - rather than asserted from the published prose, which
  is the defect class KB-05 was opened for;
- ``key-letter-collision-audit.mjs --check`` is green on the committed artefact and ``KEY_COLL_CONTROL=1`` catches
  all 19 of its planted shapes, so the refusal list above is an instrument and not a comment.

COV-04 adds the two legs the file-cite guard needs - the twin of KB-07's commit-cite guard, one level further down the
same sentence, because a cell can name a commit a reader can open and still point at a file that does not exist:

- ``register-path-claims.mjs --check`` is green on the committed table, and the repairs it attests are read back out of
  that table rather than quoted from this file: the keyboard row that cited ``shell.ts:2004`` - a file the repository
  has never carried, three lines from where its menu row actually sits - resolves to
  ``apps/web/src/workspace-desktop-shell.ts:2007``, the ``Tools Toolbar`` route cite moved off the blank line it was
  resting on and onto ``_parse_scope``, and every keyboard cite that abbreviated ``pages.txt`` is ``cell-qualified`` to
  a corpus the same cell names;
- ``KEY_PATH_CONTROL=1`` plants all four refusals plus four negative controls outside the checkout, so a plant that
  stops biting shows up as its own tag rather than as a green line count;
- and this pair deliberately carries no ``fetch-depth`` skip, unlike every head leg in this file. The guard reads the
  working tree, so it scores the same on a one-commit clone as on a full history. That is the difference between the
  two instruments and the reason a register needs both.

The in-place check is GREEN on this head: CB-65b reconciled the drift it used to report, so the register
regenerates from the committed stage-41 evidence plus the tracked carry file. The leg still pins the
*invariant* - no writes - and accepts either verdict, so a later unit that moves the register cannot turn
this file into a stale assertion. Every pass writes into a temporary directory and restores the checkout's
bytes in a ``finally``.
"""

import hashlib
import io
import json
import os
import pathlib
import re
import subprocess
import tempfile

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TOOL_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "build-key-matrix.mjs"
TOOL = str(TOOL_REL)

#: The three artefacts the generator owns in the repository. The search register joined them in CB-65b: its
#: passes live in stage34, one below the cascade stage the header cites, and the older-stage fallback is what
#: finally lets a clean checkout derive them.
SEARCH_TSV = pathlib.Path("docs") / "workspace" / "evidence" / "v26-keyboard-parity-2026-12-01" / "key-audit-v26" / "search-matrix.tsv"
MATRIX_TSV = pathlib.Path("docs") / "qa" / "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.tsv"
MATRIX_MD = pathlib.Path("docs") / "qa" / "CUBI_V26_KEYBOARD_PARITY_MATRIX_2026-12-01.md"
VERSIONED = (MATRIX_TSV, MATRIX_MD, SEARCH_TSV)


def _read_matrix(path: pathlib.Path) -> dict[str, dict[str, str]]:
    """The register keyed by row_id, so a test can ask for a cell by name instead of by column offset."""

    lines = io.open(path, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
    cols = lines[0].split("\t")
    out = {}
    for line in lines[1:]:
        if line.strip():
            cells = line.split("\t")
            out[cells[0]] = dict(zip(cols, cells))
    return out


def _read_carry(path: pathlib.Path, cols: tuple[str, ...]) -> dict[tuple[str, str], str]:
    lines = io.open(path, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
    assert lines[0].split("\t") == list(cols), lines[0]
    out: dict[tuple[str, str], str] = {}
    for line in lines[1:]:
        if not line.strip():
            continue
        f = line.split("\t")
        assert len(f) == len(cols), line[:60]
        assert (f[0], f[1]) not in out, "duplicate carry for %s.%s" % (f[0], f[1])
        out[(f[0], f[1])] = f[2]
    return out


#: Column order of the register, read from the committed artefact for the tests that plant a named cell.
MATRIX_COLS = list(next(iter(_read_matrix(REPO / MATRIX_TSV).values())).keys())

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


def _run(*args: str, out_dir: str | None = None, **env_extra: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if out_dir:
        env["KEY_MATRIX_OUT_DIR"] = out_dir.replace("\\", "/")
    for key, value in env_extra.items():
        env[key.upper()] = str(value).replace("\\", "/")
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
    assert [pathlib.Path(n).name for n in names] == [MATRIX_MD.name, MATRIX_TSV.name, SEARCH_TSV.name], (
        "the redirect wrote a different set of artefacts than the generator owns: " + repr(names)
    )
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
    assert "compared=3" in result.stdout, (
        "the check reported a green verdict over fewer files than the generator emits, so an artefact "
        "escaped the comparison: " + result.stdout[-400:]
    )
    assert {n: (pathlib.Path(stage) / n).read_bytes() for n in files} == files, (
        "--check modified the artefacts it was comparing, which makes its own green meaningless"
    )


def test_line_ending_normalisation_is_not_drift(generated) -> None:
    """core.autocrlf turns these LF artefacts into CRLF on disk; the check must see through that."""

    stage, files = generated
    tsv = pathlib.Path(stage) / MATRIX_TSV.name
    md = pathlib.Path(stage) / MATRIX_MD.name
    search = pathlib.Path(stage) / SEARCH_TSV.name
    crlf = {p: p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n") for p in (tsv, md, search)}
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
        assert len(notes) == 3, result.stdout[-800:]
        assert "eol_only=3" in result.stdout, result.stdout[-400:]

        planted = crlf[tsv].replace(PLANT_ROW_ID, PLANTED_ID, 1)
        assert planted != crlf[tsv], "%s is not in the generated matrix, so the plant tests nothing" % PLANT_ROW_ID
        tsv.write_bytes(planted)
        red = _run("--check", out_dir=stage)
        drift = [l for l in red.stdout.splitlines() if "DIFFERS" in l]
        assert red.returncode == 1, "one planted character in a CRLF artefact did not redden the check"
        assert "CHECK RESULT RED" in red.stdout and "written=0" in red.stdout
        assert len(drift) == 1, red.stdout[-800:]
        assert MATRIX_TSV.name in drift[0] and MATRIX_MD.name not in drift[0], drift
        assert SEARCH_TSV.name not in drift[0], "the plant reddened an artefact it did not touch"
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
        assert result.stdout.count("  - ") >= 1, result.stdout[-800:]
    else:
        assert "CHECK RESULT GREEN" in result.stdout, verdict[0]


# --------------------------------------------------------------------------- CB-65b: the carry file

#: The two tracked hand inputs and the tool that keeps them honest.
CARRY_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "key-matrix-overrides.tsv"
NOTES_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "key-matrix-notes.md"
PROVENANCE_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "key-matrix-drift-provenance.mjs"
CARRY_COLS = ("row_id", "field", "text", "source_commit", "source_note", "prior_hash")
HEADER = "\t".join(CARRY_COLS)
#: A commit the register itself cites (merged PR #2351), so a well-formed carry names something real.
REAL_COMMIT = "18f32bd14"


def _cell(row_id="ENG-KEY-K001", field="actual", text="CB-65B PLANTED CARRY", source=REAL_COMMIT,
          note="planted by tests/test_key_matrix_check.py", prior="sha1:000000000000") -> str:
    return "\t".join([row_id, field, text, source, note, prior])


def _carry(tmp_path: pathlib.Path, lines: list[str], header: str = HEADER) -> str:
    """Write a carry file outside the checkout and return its path for KEY_MATRIX_OVERRIDES."""

    p = tmp_path / "carry.tsv"
    p.write_text("\n".join([header, *lines]) + "\n", encoding="utf-8", newline="")
    return str(p)


#: (tag, carry rows, header override, substring the refusal must print). A tab inside the text column is
#: listed because it arrives as the same field_count shape rather than as a quietly corrupted cell.
MALFORMED_CARRY = [
    ("bad_header", [_cell()], "row_id\tfield\ttext\tsource\tnote\thash", "OVERRIDE_ERROR bad_header"),
    ("field_count", [_cell() + "\textra"], None, "OVERRIDE_ERROR field_count"),
    ("tab_in_text", [_cell(text="two\tparts")], None, "OVERRIDE_ERROR field_count"),
    ("unknown_row", [_cell(row_id="ENG-KEY-KZZZ")], None, "OVERRIDE_ERROR unknown_row"),
    ("unknown_field", [_cell(field="made_up_column")], None, "OVERRIDE_ERROR unknown_field"),
    ("row_id_is_not_carryable", [_cell(field="row_id")], None, "OVERRIDE_ERROR unknown_field"),
    ("empty_text", [_cell(text="   ")], None, "OVERRIDE_ERROR empty_text"),
    ("bad_source_commit", [_cell(source="HEAD")], None, "OVERRIDE_ERROR bad_source_commit"),
    ("duplicate_pair", [_cell(text="first"), _cell(text="second")], None, "OVERRIDE_ERROR duplicate"),
]


@pytest.mark.parametrize("tag,lines,bad_header,expected", MALFORMED_CARRY, ids=[m[0] for m in MALFORMED_CARRY])
def test_a_malformed_carry_file_stops_the_generator_before_it_writes(
    tag: str, lines: list[str], bad_header: str | None, expected: str, tmp_path
) -> None:
    """A carry that cannot be honoured must abort: a skipped row would leave the register looking repaired."""

    _require_node()
    stage = _stage_dir(tmp_path)
    carry = _carry(tmp_path, lines, header=bad_header or HEADER)
    before = _committed_state()

    result = _run(out_dir=stage, KEY_MATRIX_OVERRIDES=carry)

    assert result.returncode == 1, (result.stdout + result.stderr)[-700:]
    assert expected in result.stderr, (tag, result.stderr[-500:])
    assert os.listdir(stage) == [], tag + ": the refused run wrote the register anyway"
    assert _committed_state() == before, tag + ": the refused run touched the committed matrices"


def test_a_carried_cell_is_applied_once_and_says_what_it_overwrote(tmp_path) -> None:
    _require_node()
    stage = _stage_dir(tmp_path)
    planted = "CB-65B PLANTED CARRY - this replaces the measured cell"
    carry = _carry(tmp_path, [_cell(text=planted)])

    result = _run(out_dir=stage, KEY_MATRIX_OVERRIDES=carry)

    assert result.returncode == 0, (result.stdout + result.stderr)[-700:]
    assert "(applied 1, already matching 0, premise moved 1)" in result.stdout, result.stdout[-500:]
    out = result.stdout
    assert out.count("OVERRIDE PREMISE_MOVED ENG-KEY-K001.actual") == 1, out[-500:]
    assert out.index("OVERRIDE PREMISE_MOVED") < out.index("(applied 1,"), (
        "the moved-premise warning arrived after the tally that reports it, so a reader scanning the "
        "summary would never see which cell it lost"
    )
    tsv = (pathlib.Path(stage) / MATRIX_TSV.name).read_text(encoding="utf-8")
    row = [l for l in tsv.splitlines() if l.startswith("ENG-KEY-K001\t")][0].split("\t")
    assert row[MATRIX_COLS.index("actual")] == planted, row[:2]


def test_a_carry_that_matches_the_evidence_is_counted_not_double_applied(tmp_path) -> None:
    """Carrying what the generator already derives must be inert, and must report itself as inert.

    The baseline is a run with no carry file at all: comparing against the module fixture instead would
    be comparing 1 carried cell against 77, which is a difference the tool is supposed to produce.
    """

    _require_node()
    absent = str(tmp_path / "no-carry.tsv")
    baseline = _stage_dir(tmp_path / "baseline")
    raw = _run(out_dir=baseline, KEY_MATRIX_OVERRIDES=absent)
    assert raw.returncode == 0, (raw.stdout + raw.stderr)[-600:]
    assert "overrides: none - " in raw.stdout, raw.stdout[-400:]

    generated_tsv = (pathlib.Path(baseline) / MATRIX_TSV.name).read_text(encoding="utf-8")
    row = [l for l in generated_tsv.splitlines() if l.startswith("ENG-KEY-K002\t")][0]
    value = row.split("\t")[MATRIX_COLS.index("actual")]
    carry = _carry(tmp_path, [_cell(row_id="ENG-KEY-K002", text=value, prior="")])
    probe = _stage_dir(tmp_path / "probe")

    result = _run(out_dir=probe, KEY_MATRIX_OVERRIDES=carry)

    assert result.returncode == 0, (result.stdout + result.stderr)[-700:]
    assert "(applied 0, already matching 1, premise moved 0)" in result.stdout, result.stdout[-500:]
    norm = lambda p: p.read_bytes().replace(b"\r\n", b"\n")
    assert norm(pathlib.Path(probe) / MATRIX_TSV.name) == norm(pathlib.Path(baseline) / MATRIX_TSV.name), (
        "an inert carry moved a cell, so 'already matching' is not the identity it claims to be"
    )


def test_raw_mode_drops_every_carry_and_says_so(tmp_path, generated) -> None:
    """KEY_MATRIX_NO_OVERRIDES=1 is how the drift is re-measured; it may not half-apply the file."""

    _require_node()
    stage, files = generated
    carry = _carry(tmp_path, [_cell(text="CB-65B PLANTED CARRY - raw mode must not show this")])
    probe = _stage_dir(tmp_path)

    result = _run(out_dir=probe, KEY_MATRIX_OVERRIDES=carry, KEY_MATRIX_NO_OVERRIDES="1")

    assert result.returncode == 0, (result.stdout + result.stderr)[-700:]
    assert "overrides: disabled (KEY_MATRIX_NO_OVERRIDES=1)" in result.stdout, result.stdout[-500:]
    assert "CB-65B PLANTED CARRY" not in (pathlib.Path(probe) / MATRIX_TSV.name).read_text(encoding="utf-8"), (
        "raw mode applied the carry it was told to ignore"
    )
    assert "Post-stage corrections:" not in (pathlib.Path(probe) / MATRIX_MD.name).read_text(encoding="utf-8"), (
        "raw mode printed the header describing the carries it skipped"
    )


def test_a_missing_carry_file_is_reported_rather_than_invented(tmp_path) -> None:
    _require_node()
    stage = _stage_dir(tmp_path)
    absent = str(tmp_path / "no-such-carry.tsv")

    result = _run(out_dir=stage, KEY_MATRIX_OVERRIDES=absent, KEY_MATRIX_NOTES=str(tmp_path / "no-notes.md"))

    assert result.returncode == 0, (result.stdout + result.stderr)[-700:]
    assert "overrides: none - " in result.stdout, result.stdout[-500:]
    assert "notes: none - " in result.stdout, result.stdout[-500:]
    assert "Post-stage corrections:" not in (pathlib.Path(stage) / MATRIX_MD.name).read_text(encoding="utf-8")


def test_the_committed_carry_file_matches_the_committed_register() -> None:
    """The node-free invariant: every carried cell is present in the deliverable it claims to correct."""

    cells = _read_carry(REPO / CARRY_REL, CARRY_COLS)
    register = _read_matrix(REPO / MATRIX_TSV)
    assert len(cells) >= 1, "the committed carry file is empty, so the register is not reproducible"
    for (row_id, field), text in cells.items():
        assert row_id in register, "%s is not a row of the committed register" % row_id
        assert field in register[row_id], "%s is not a column of the committed register" % field
        assert register[row_id][field] == text, (
            "%s.%s is carried as %r but the register holds %r - the artefact was not regenerated after "
            "the carry was edited, so --check will report it forever"
            % (row_id, field, text[:50], register[row_id][field][:50])
        )


def test_the_register_hand_paragraphs_are_tracked() -> None:
    """Prose that lives only in the deliverable is drift waiting to happen."""

    notes = io.open(REPO / NOTES_REL, encoding="utf-8").read()
    md = io.open(REPO / MATRIX_MD, encoding="utf-8").read()
    flat = re.sub(r"\s+", " ", md)
    paragraphs = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", notes) if p.strip()]
    assert len(paragraphs) >= 2, NOTES_REL + " should carry the CB-42 record and the CB-65b explanation"
    for p in paragraphs:
        assert p in flat, p[:70] + " is not in the deliverable"
    assert "Post-stage corrections:" in md, "the register does not say that it carries hand cells"


def test_the_provenance_tool_verifies_the_committed_carry_file() -> None:
    """--verify asks git whether each named commit exists, touched the register, introduced the cell, and dated itself.

    KB-07 made the third of those per cell. Row-level blame used to credit every cell on a TSV line to whichever
    commit last rewrote any of them, which is why a re-emit followed each of the five register landings from #2775
    on: a squash rewrites the branch commit, and thirty-odd untouched cells end up naming it. So this leg also reads
    the file it is attesting, and requires the tool to have looked at every commit the cells actually name - a
    verification that quietly skipped a commit would under-report here even while it printed VERIFIED.
    """

    _require_node()
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], capture_output=True, text=True,
                             cwd=str(REPO)).stdout.strip()
    if shallow == "true":
        pytest.skip("actions/checkout defaults to fetch-depth 1, and provenance needs the register's history")
    result = subprocess.run(["node", str(PROVENANCE_REL), "--verify"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), timeout=1800)
    assert result.returncode == 0, (result.stdout + result.stderr)[-900:]
    assert "PROVENANCE VERIFIED" in result.stdout, result.stdout[-700:]
    assert "carried cells across" in result.stdout, result.stdout[-700:]
    # The sentence that made the leg worth running: a build that says VERIFIED without naming what it proved.
    assert "PROVENANCE REACHABLE" in result.stdout, result.stdout[-700:]
    cells = [l.split("\t") for l in io.open(REPO / CARRY_REL, encoding="utf-8").read().splitlines()
             if l.startswith("ENG-KEY-")]
    commits = {f[3].strip() for f in cells if len(f) > 3 and f[3].strip()}
    m = re.search(r"PROVENANCE REACHABLE (\d+) named commits", result.stdout)
    assert m and int(m.group(1)) == len(commits), (
        "the tool audited %s commits but the carry file names %d: %s"
        % (m and m.group(1), len(commits), sorted(commits)))
    assert "PROVENANCE_NOT_INTRODUCED" not in result.stdout + result.stderr, "the committed carry is not its own proof"
    assert len(commits) > 1, "every cell naming the same commit means attribution collapsed back onto the row line"


def test_the_provenance_tool_refuses_a_carry_named_to_a_commit_this_head_cannot_reach() -> None:
    """KB-04b's reachability refusals and KB-07's introducer refusal, planted against on the real carry file.

    Why the class needed a gate at all: #2878 squash-landed KB-04 as ``a405608dd``, which rewrote the branch commit
    ``31c3a145e`` that 36 carried cells had been emitted against. Those cells were published on main naming a commit
    no reader could open, and every CI leg stayed green doing it - the repro leg ran no ``--verify`` at all, and the
    leg that does skip on a shallow clone. The tool now refuses that shape by name, and ``KEY_PROV_CONTROL=1``
    builds the shape twice (an unreachable object, an absent one) plus a control that must stay silent, so
    a later edit that deletes the audit cannot turn this file into a passing test.

    KB-07 added the third plant because reachability was not the whole lie. Attribution used to be computed per row
    line, so repairing one cell of ENG-KEY-K037 re-credited that row's five untouched cells to the branch head, and a
    file built that way passed every check above. ``not_the_introducer`` plants exactly that shape - a commit whose
    parent already carries the cell's text - using this repository's own history rather than an invented commit, and
    the refusal has to name the parent clause, which is the clause the old emit violated. The silent control is the
    tracked file's own attribution: after this unit that value is the introducer, and before it the same plant would
    be refused.

    The plants are written outside the checkout and passed in through ``KEY_PROV_OVERRIDES``, which is what keeps a
    falsification run from dirtying the tree the register is attested on.
    """

    _require_node()
    shallow = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], capture_output=True, text=True,
                             cwd=str(REPO)).stdout.strip()
    if shallow == "true":
        pytest.skip("a one-commit clone cannot distinguish an unreachable carry from an unfetched one")
    env = dict(os.environ, KEY_PROV_CONTROL="1")
    result = subprocess.run(["node", str(PROVENANCE_REL), "--verify"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), env=env, timeout=3600)
    out = result.stdout + result.stderr
    assert result.returncode == 0, out[-1200:]
    assert "PROVENANCE CONTROL PASS" in out, out[-1200:]
    for line in out.splitlines():
        if line.startswith("CONTROL "):
            assert "caught=true" in line, "a planted carry escaped the tool: " + line
    # Names, not counts: a plant that got renamed while the count stayed at three would still pass a count-only pin.
    assert "CONTROL unreachable_commit caught=true" in out, out[-1200:]
    assert "CONTROL absent_commit caught=true" in out, out[-1200:]
    assert "CONTROL not_the_introducer caught=true PROVENANCE_NOT_INTRODUCED parent-carries" in out, out[-1200:]
    assert "CONTROL tracked_introducer_not_accused caught=true" in out, out[-1200:]


EVIDENCE_PATH = re.compile(r"docs/workspace/evidence/[A-Za-z0-9._/\-]+")


def _unmet_witness_citations(register: dict[str, dict[str, str]]) -> list[tuple[str, str]]:
    """Every VERIFIED row that cites a committed witness artifact which is not in the tree.

    This is the shape CB-65b refused to publish on ENG-KEY-K037: code and tests merged, and a `VERIFIED` written
    against a probe that predates them. A committed artifact directory is what makes that claim re-openable, so the
    register is checked against the filesystem rather than against anyone's memory of a run.
    """

    unmet: list[tuple[str, str]] = []
    for row_id, cells in sorted(register.items()):
        if cells["status"] != "VERIFIED":
            continue
        for cite in EVIDENCE_PATH.findall(cells["evidence"] + " " + cells["divergence"]):
            if not (REPO / cite.rstrip(".,;)")).exists():
                unmet.append((row_id, cite))
    return unmet


def test_a_verified_row_cannot_cite_an_artifact_that_is_not_in_the_tree() -> None:
    """The rule, its non-vacuity, and one live negative control.

    Without the planted row this test would pass on a register that cites nothing at all, which is exactly the
    failure mode the keyboard pass keeps hitting.
    """

    register = _read_matrix(REPO / MATRIX_TSV)
    unmet = _unmet_witness_citations(register)
    assert not unmet, "VERIFIED rows cite artefacts that are not in the tree: %s" % unmet[:6]

    witnessed = [rid for rid, cells in register.items()
                 if cells["status"] == "VERIFIED" and EVIDENCE_PATH.search(cells["evidence"])]
    assert witnessed, "no VERIFIED row cites a committed witness artefact, so the rule above certifies nothing"
    probed = [rid for rid in witnessed
              if register[rid]["evidence_basis"].startswith("PROBED")]
    assert probed, "no PROBED row points at committed evidence: %s" % witnessed[:6]

    victim = "ENG-KEY-K037"
    assert victim in register and register[victim]["status"] == "VERIFIED", victim
    planted = {rid: dict(cells) for rid, cells in register.items()}
    planted[victim]["evidence"] = "docs/workspace/evidence/cb66-plant-has-no-directory/report.json"
    assert _unmet_witness_citations(planted) == [(victim, "docs/workspace/evidence/cb66-plant-has-no-directory/report.json")], (
        "the missing-artefact rule did not fire on the planted row, or fired on rows it should have left alone"
    )


def test_a_row_held_for_a_witness_is_held_by_the_tool_and_the_artefact(tmp_path) -> None:
    """Regeneration must not be able to publish an un-witnessed VERIFIED, and must not lose a witnessed one.

    ``ENG-KEY-K037`` is where that rule was born: `3cbc94f79` (PR #2372) re-statused the row to VERIFIED inside
    `ROW_DISPOSITIONS` on merged code and tests, while the blocked-and-divergence inventory states that a row leaves
    BLOCKED only with implementation, test *and* operational witness, and the probe the row cited (stage41 on
    `203ea5cfa`, 2026-12-02) predated the feature by a week. CB-65b held the row open and named CB-66 as the unit
    that owns the run. CB-66 delivered it - github-actions run 51322411837 on `e6338947e`, 8 scenarios / 8 pass /
    0 fail, committed under `docs/workspace/evidence/edit-replace-v26-ci-51322411837/` - so the hold is discharged
    here rather than in the artefact: the generator publishes the verdict, and `key-matrix-overrides.tsv` carries the
    five cells this unit measured on the served build, which no stage JSON reproduces.

    ``ENG-KEY-K026`` keeps the other half of the guard. KB-04 released K107 - `304449405` (#2277) made the Security
    Profiles register and privilege matrix editable and applied, with security-profile-write-v26 and
    admin-privilege-v26 booked VERIFIED - so the held row is now Edit > Assign > Resources by Role: the stage47
    flyout opens with 5 rows, answers R and O, and reads L as NESTED_LETTER_UNBOUND against inventory row 42 still
    Missing. A regeneration that could flip that row would show the tool publishing a verdict it cannot evidence.
    KB-05 left that verdict alone and repaired the sentences under it, which were the ones the guard could not see:
    the row was filed ``STATIC`` while naming two runtime dumps, and it claimed a precondition-controlled re-run whose
    artifact holds five records for *other* letters and none for L. The cells are now re-derived from those dumps in
    ``test_k026_states_what_the_dumps_it_cites_actually_hold`` rather than asserted here.
    """

    _require_node()
    committed = _read_matrix(REPO / MATRIX_TSV)
    k037 = committed["ENG-KEY-K037"]
    assert k037["status"] == "VERIFIED", k037["status"]
    assert k037["divergence"].startswith("RESOLVED_BY_CB66"), k037["divergence"][:60]
    assert "CB-66" in k037["divergence"], "the row does not name the unit that witnessed it"
    assert "51322411837" in k037["divergence"], "the row does not name the CI run it rests on"
    assert "18f32bd14" in k037["divergence"], "the row does not credit the merged implementation"
    assert (REPO / "docs" / "workspace" / "evidence" / "edit-replace-v26-ci-51322411837" / "report.json").is_file(), (
        "the verdict this row carries has no committed artifact to re-open"
    )
    k026 = committed["ENG-KEY-K026"]
    assert k026["status"] == "BLOCKED", k026["status"]
    assert k026["divergence"].startswith("BLOCKED_MISSING_SURFACE"), k026["divergence"][:60]

    stage = _stage_dir(tmp_path / "hold")
    result = _run(out_dir=stage)
    assert result.returncode == 0, (result.stdout + result.stderr)[-700:]
    regen = _read_matrix(pathlib.Path(stage) / MATRIX_TSV.name)
    for row_id in ("ENG-KEY-K037", "ENG-KEY-K026"):
        for field in ("status", "divergence", "actual", "evidence"):
            assert regen[row_id][field] == committed[row_id][field], (
                "%s.%s differs between the committed register and a clean regeneration, so the verdict or the "
                "measurement is written into the artefact rather than derived from the tool and its carry file"
                % (row_id, field)
            )

    # and the tally the census pins is the tally this row is part of
    statuses: dict[str, int] = {}
    for row in regen.values():
        statuses[row["status"]] = statuses.get(row["status"], 0) + 1
    # KB-04 re-stages the 103 cascade rows onto stage47 (gitHead 19dfd040b, bundle 6,721,684 bytes) and the
    # tally moves both ways: six rows are released by the commits that shipped their surfaces (K011/K012 by
    # 4223ae865 #2398, K092 by fd5588c5f #2601, K094 by 36cb5372b #2301, K106 by 03d2ccd31 #2279, K107 by
    # 304449405 #2277), K026 newly blocks on the stage47 flyout read, and twelve rows leave VERIFIED for
    # BLOCKED_LETTER_COLLISION because KB-04 found that helpMatch() rule 3 matched a row's command against
    # itself whenever the row carried no command. Same figure as line5-closure-census.mjs pins.
    # K023's flip (RESOLVED_BY_2920) moves the tally once more: the served dissolve family answered on
    # 3aefe9b1c, so the row leaves BLOCKED for VERIFIED and the census's blocked list loses it. Both figures
    # move together here and in line5-closure-census.mjs, never one alone.
    assert statuses == {"VERIFIED": 92, "BLOCKED": 20, "DOCUMENTED DIVERGENCE": 24}, statuses


# ------------------------------------------------------------------------------ KB-05: the collision adjudication

#: The audit that re-derives the twelve collision cells from the dumps, the hand-authored claims it reads, and the
#: decision table it writes. All three are tracked, so a register drifting from its own adjudication is drift CI sees.
AUDIT_DIR_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit"
COLLISION_AUDIT = REPO / AUDIT_DIR_REL / "key-letter-collision-audit.mjs"
COLLISION_CLAIMS = REPO / AUDIT_DIR_REL / "key-collision-claims.tsv"
COLLISION_ARTIFACT = REPO / AUDIT_DIR_REL / "key-collision-adjudication.tsv"
EVIDENCE_ROOT = REPO / "docs" / "workspace" / "evidence" / "v26-keyboard-parity-2026-12-01"
COLLISION_TOKEN = "BLOCKED_LETTER_COLLISION"

#: A runtime artifact, named the way the register's evidence column names it. A browser produced it, so a row that
#: files its basis as bare STATIC over it is describing a reading nobody took.
RUNTIME_CITED = re.compile(r"(?:stage\d+|reach|context)/[A-Za-z0-9._-]+\.json")

#: Arabic-block codepoints (Persian sits inside them). The register states a locale limit on one row's re-run, and a
#: character-range test is what turns that sentence back into a measurement; "non-ASCII" would be wrong, because the
#: English model labels carry a trailing ellipsis too.
PERSIAN_SCRIPT = re.compile(r"[\u0600-\u06FF\uFB8D\uFEFC\uFEFF]")

#: The set KB-04 opened and KB-05 adjudicated - pinned by identity rather than by count, because the register's own
#: cells make it. A thirteenth collision arrives the moment a re-stage binds one letter to two rows, and it has to
#: arrive as a decision rather than as a silent VERIFIED.
COLLISION_IDS = ["ENG-KEY-K009", "ENG-KEY-K034", "ENG-KEY-K038", "ENG-KEY-K039", "ENG-KEY-K040", "ENG-KEY-K047",
                 "ENG-KEY-K049", "ENG-KEY-K050", "ENG-KEY-K052", "ENG-KEY-K058", "ENG-KEY-K086", "ENG-KEY-K110"]


def _read_table(path: pathlib.Path) -> dict[str, dict[str, str]]:
    """Any tracked TSV keyed by its first column, so a leg can ask for a cell by name instead of by offset."""

    lines = io.open(path, encoding="utf-8", newline="").read().replace("\r\n", "\n").strip().split("\n")
    cols = lines[0].split("\t")
    return {parts[0]: dict(zip(cols, parts)) for parts in (l.split("\t") for l in lines[1:]) if parts[0]}


def _collision_ids(register: dict[str, dict[str, str]]) -> list[str]:
    return sorted(rid for rid, cells in register.items() if COLLISION_TOKEN in cells["divergence"])


def _static_over_runtime(register: dict[str, dict[str, str]]) -> list[str]:
    return sorted(rid for rid, cells in register.items()
                  if cells["evidence_basis"].strip() == "STATIC" and RUNTIME_CITED.search(cells["evidence"]))


def test_the_twelve_collisions_are_the_twelve_the_adjudication_holds() -> None:
    """Coverage exclusion in both directions, plus the plant that shows the pin is not decoration.

    The instruction for KB-05 was that an unresolved collision stays out of VERIFIED coverage. That is a sentence
    until something refuses a register that breaks it, so the set is pinned three ways: the register's own cells, the
    claims the audit refuses to run without, and the table the audit derives from the stage dump.
    """

    register = _read_matrix(REPO / MATRIX_TSV)
    collision = _collision_ids(register)
    assert collision == COLLISION_IDS, collision
    for rid in collision:
        assert register[rid]["status"] == "BLOCKED", "%s carries %s and publishes %s" % (
            rid, COLLISION_TOKEN, register[rid]["status"])

    claims = sorted("ENG-KEY-" + k for k in _read_table(COLLISION_CLAIMS))
    adjudicated = sorted("ENG-KEY-" + k for k in _read_table(COLLISION_ARTIFACT))
    assert claims == collision, "the claims cover %s while the register is blocked on %s" % (claims, collision)
    assert adjudicated == collision, "the decision table covers %s while the register is blocked on %s" % (
        adjudicated, collision)

    victim = collision[0]
    planted = {rid: dict(cells) for rid, cells in register.items()}
    planted[victim]["status"] = "VERIFIED"
    promoted = [rid for rid, cells in planted.items()
                if COLLISION_TOKEN in cells["divergence"] and cells["status"] != "BLOCKED"]
    assert promoted == [victim], (
        "the rule above would not notice a collision promoted out of BLOCKED, so it certifies nothing: %s" % promoted
    )


def test_the_decision_table_answers_the_question_the_register_asks() -> None:
    """Every adjudicated row carries its blocked letter, the row that holds it, the free letters and the persona read.

    The table is what the owner decides from, so a blank cell is not a gap in a report - it is an unresolved decision
    presented as a settled one, which is the shape this line keeps meeting.
    """

    register = _read_matrix(REPO / MATRIX_TSV)
    table = _read_table(COLLISION_ARTIFACT)
    assert sorted("ENG-KEY-" + k for k in table) == COLLISION_IDS, sorted(table)
    for rid, row in sorted(table.items()):
        full = "ENG-KEY-" + rid
        assert row["status"] == register[full]["status"] == "BLOCKED", rid
        assert row["pressed"] and row["pressed"] not in row["free_letters"], (
            "%s offers %s as a free letter while that is the blocked one" % (rid, row["pressed"]))
        assert len(row["free_letters"]) == int(row["free_letters_count"]), rid
        assert row["personas_agree"] in ("yes", "n/a"), "%s personas_agree=%r is not a settled read" % (
            rid, row["personas_agree"])
        assert row["occupant_id"] in register[full]["divergence"], (
            "%s is blocked on %s holding the letter and the register cell never names it" % (rid, row["occupant_id"]))
        assert (EVIDENCE_ROOT / row["dump"]).is_file(), "%s cites %s, which is not in the checkout" % (
            rid, row["dump"])
        for field in ("help_command", "sequence", "target_state", "decision"):
            assert row[field].strip(), "%s states no %s" % (rid, field)
        assert row["sequence"].rstrip().upper().endswith(row["pressed"].upper()), (
            "%s: the table says %s is blocked on %s, Help's sequence says otherwise" % (rid, row["sequence"], row["pressed"]))


def test_no_row_publishes_a_bare_static_basis_over_runtime_evidence() -> None:
    """KB-04 left eight rows (K026 among them) filed STATIC while citing cascade, reach and probe dumps.

    The generator now derives the basis from the artifacts a row carries and the publish guard refuses the
    contradiction, so the register is not allowed to state a kind of evidence its own row refutes.
    """

    register = _read_matrix(REPO / MATRIX_TSV)
    contradicting = _static_over_runtime(register)
    assert contradicting == [], (
        "these rows name a runtime dump in `evidence` while filing `evidence_basis` as bare STATIC: %s"
        % contradicting[:6])

    runtime_rows = sorted(rid for rid, cells in register.items() if RUNTIME_CITED.search(cells["evidence"]))
    assert len(runtime_rows) >= 60, (
        "only %d rows cite a runtime dump, so the rule above is close to vacuous - check that the register still "
        "carries the staged evidence" % len(runtime_rows))

    victim = runtime_rows[0]
    planted = {rid: dict(cells) for rid, cells in register.items()}
    planted[victim]["evidence_basis"] = "STATIC"
    assert _static_over_runtime(planted) == [victim], (
        "planting a bare STATIC basis over %s's runtime evidence did not single it out, so the check above is "
        "reading nothing: %s" % (victim, _static_over_runtime(planted)[:4]))


def test_k026_states_what_the_dumps_it_cites_actually_hold() -> None:
    """The independent look the owner asked for: this row's cells against its own measured evidence.

    KB-05 found four defects in K026 and fixed them in the generator rather than in the artefact. The basis was filed
    STATIC over two runtime dumps; it claimed a precondition-controlled re-run that the re-run sweep has no record of
    for L; it credited the flyout's own opening channels to a parent row without checking that row exists on that
    sequence; and it described a precondition the probe never measured. Reading the JSON here rather than the prose is
    the point of the leg - an assertion copied from the published cell passed on all four.
    """

    register = _read_matrix(REPO / MATRIX_TSV)
    row = register["ENG-KEY-K026"]
    cited = [p.strip() for p in row["evidence"].split(",") if p.strip().endswith(".json")]
    assert len(cited) == 2, cited
    dumps = {rel: json.load(io.open(EVIDENCE_ROOT / rel, encoding="utf-8")) for rel in cited}
    cascade_rel = next(rel for rel in cited if "cascades" in rel)
    assign_rel = next(rel for rel in cited if "assign" in rel)

    entries = [e for e in dumps[cascade_rel]["cascades_by_letter"] if e["row"] in ("K026", "ENG-KEY-K026")]
    assert len(entries) == 1, [e["row"] for e in entries]
    entry = entries[0]
    probe = entry["nested_probe"]
    assert probe["sequence"] == row["help_key"], (probe["sequence"], row["help_key"])
    assert probe["flyout_opened_by_second_key"] is True, "the cell says the flyout opened; the dump decides"
    assert probe["rows_for_nested_key"] == [], probe["rows_for_nested_key"]
    assert probe["nested_key_record"][0]["prevented"] is False, probe["nested_key_record"]
    assert probe["activation"], "the press recorded no channel, so the cell's channels are not measured"
    for channel in probe["activation"]:
        assert channel in row["divergence"], "%s was measured and the cell never names it" % channel

    # The channels are credited to a row: that row has to exist and hold the parent sequence.
    credited = re.search(r"already credited to (K\d+)", row["divergence"])
    assert credited, "the cell credits the parent channels to a row it does not name"
    parent_id = "ENG-KEY-" + credited.group(1)
    assert parent_id in register, "%s is not a row of the register" % parent_id
    assert register[parent_id]["help_key"] == entry["sequence"], (
        "%s is credited with the channels of %s but holds %s" % (parent_id, entry["sequence"],
                                                                 register[parent_id]["help_key"]))

    parent_seq = ", ".join(p.strip() for p in entry["sequence"].split(","))
    records = [r for r in dumps[assign_rel]["records"]
               if ", ".join(p.strip() for p in r["sequence"].split(",")[:2]) == parent_seq]
    assert records, "no record of the sweep shares this row's parent sequence %r" % parent_seq
    letters = sorted(r["sequence"].rsplit(",", 1)[-1].strip().upper() for r in records)
    assert letters == ["C", "O", "P", "R", "S"], letters
    assert "L" not in letters, "the sweep pressed this row's own letter, so the row is not blocked on an absent one"
    assert "%d record(s)" % len(records) in row["actual"], row["actual"][-200:]
    assert "(%d records for %s on R/O/C/P/S, none for L)" % (len(records), entry["sequence"]) in row["evidence_basis"], (
        "the basis states a record count or letter set the dump disagrees with: " + row["evidence_basis"][:220])
    assert row["evidence_basis"].startswith("PROBED"), row["evidence_basis"][:80]
    for rel in (cascade_rel, assign_rel):
        assert rel in row["evidence_basis"], "the basis claims %s without naming it" % rel

    # What the sweep says each letter answers, letter by letter, against the published cell.
    for rec in records:
        letter = rec["sequence"].rsplit(",", 1)[-1].strip().upper()
        held = rec["row_for_letter"]["id"]
        assert "%s=%s" % (letter, held) in row["actual"], "%s: the dump answers %s with %s, the cell does not say so" % (
            letter, held, letter)

    # The locale limit the cell states is a measurement, not a hedge: the sweep ran in Persian, the model is English.
    boot = json.load(io.open(EVIDENCE_ROOT / pathlib.Path(cascade_rel).parent / "boot-state.json", encoding="utf-8"))
    assert (boot["lang"], boot["dir"]) == ("fa", "rtl"), boot
    model_labels: dict[str, str] = {}
    for blk in dumps[cascade_rel].get("items") or []:
        for sub in blk.get("submenus") or []:
            for r in sub.get("items") or []:
                if r and r.get("id"):
                    model_labels.setdefault(r["id"], r.get("label") or "")
    for rec in records:
        held = rec["row_for_letter"]["id"]
        assert held in model_labels, "%s is in the sweep and not in the model dump" % held
        # Script, not ASCII: both label sets carry a trailing ellipsis, which is not the difference the cell states.
        assert not PERSIAN_SCRIPT.search(model_labels[held]), "%s is not English in the model dump" % held
        assert PERSIAN_SCRIPT.search(rec["row_for_letter"]["label"]), (
            "the cell warns the re-run swept Persian labels; %s came back without them, so that limit is stale" % held)

    win = probe["selection_precondition"]["window_precondition"]
    assert win["already"] is False and win["clicked"] == "project" and win["before"] == "assignments", win
    assert win["grid_visible"] is False, win
    for token in ("active_window=project", "grid_visible=false", "window clicked to project from assignments"):
        assert token in row["precondition"], "the probe measured %r and the precondition cell does not state it" % token


def _run_collision_audit(*args: str, **env_extra: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    for key, value in env_extra.items():
        env[key.upper()] = str(value)
    return subprocess.run(
        ["node", str(COLLISION_AUDIT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(REPO),
        env=env,
        timeout=1800,
    )


def test_the_committed_decision_table_is_what_the_evidence_derives() -> None:
    """The table the owner decides from is a derived artefact, so it is gated like one.

    Without this leg a hand edit to key-collision-adjudication.tsv would read as a fresh measurement: the file is
    tracked, the claims are hand-authored, and nothing else in CI opens the pair together.
    """

    _require_node()
    result = _run_collision_audit("--check")
    assert result.returncode == 0, (result.stdout + result.stderr)[-900:]
    assert "COLLISION AUDIT GREEN" in result.stdout, result.stdout[-600:]
    assert "12 adjudicated rows" in result.stdout, result.stdout[-600:]


def test_every_collision_refusal_is_proven_to_bite() -> None:
    """``KEY_COLL_CONTROL=1`` breaks one fact per plant and demands the refusal that covers it.

    The two plants worth naming here are the ones KB-05 had to build machinery for: ``persona_unstable`` measures the
    dump rather than prose, so the control copies the evidence root and blanks an access key in the other persona's
    blocks, and ``evidence_copied_clean`` runs the same copy untouched and must stay green, which is what makes the
    first one a proof instead of a coincidence.
    """

    _require_node()
    result = _run_collision_audit(KEY_COLL_CONTROL="1")
    out = result.stdout + result.stderr
    assert result.returncode == 0, out[-1200:]
    assert "COLLISION CONTROL PASS" in out, out[-1200:]
    assert "0 refusals" in out, "the unmodified claims and register do not pass, so a plant catching anything proves nothing"
    for name in ("persona_unstable", "evidence_copied_clean", "ambiguous_with_one_candidate",
                 "rerun_of_an_unpressed_letter", "rerun_record_count_wrong", "planted_rerun", "reworded_only"):
        assert "CONTROL %s caught=true" % name in out, "plant %s is not reported as caught: %s" % (name, out[-800:])


# ------------------------------------------------------- KB-06: the Enterprise absence adjudication

#: The audit that re-derives the seventeen Enterprise cells from the dumps and from git, the hand-authored claims it
#: reads, the decision table it writes, and the controls that prove each refusal bites. All four are tracked, so a
#: register that drifts from its own adjudication is drift CI sees rather than a sentence in a note file.
ENTERPRISE_AUDIT = REPO / AUDIT_DIR_REL / "key-enterprise-absence-audit.mjs"
ENTERPRISE_CLAIMS = REPO / AUDIT_DIR_REL / "key-enterprise-claims.tsv"
ENTERPRISE_ADJUDICATION = REPO / AUDIT_DIR_REL / "key-enterprise-adjudication.tsv"
ENTERPRISE_TOKEN = "MENU_ABSENT_BY_PRODUCT_DECISION"
SHELL_SRC = REPO / "apps" / "web" / "src" / "workspace-desktop-shell.ts"
BLUEPRINT_DOC = REPO / "docs" / "workspace" / "architecture" / "p6-to-cubi-mapping-matrix.md"
CASCADE_DUMP = EVIDENCE_ROOT / "stage47" / "en-cascades.json"
REACH_DUMP = EVIDENCE_ROOT / "reach" / "reach-cascades.json"

#: The family KB-06 opened: Help's Enterprise menu, seventeen rows, pinned by identity for the same reason KB-05
#: pinned its twelve - a new row in this class arrives as a decision to adjudicate, not as a verdict to carry.
ENTERPRISE_IDS = ["ENG-KEY-K0%d" % n for n in range(68, 85)]

#: What the register's basis column has to name for a leg to count as located: an artefact, a CI run, or an e2e
#: harness on one side, and a head the evidence root actually records on the other.
ARTIFACT_TOKEN = re.compile(r"(?:[A-Za-z0-9._@-]+[/\\])+[A-Za-z0-9._@-]+\.(?:json|tsv|md|mjs|py|ts)\b"
                            r"|[A-Za-z0-9_-]+\.(?:json|tsv|md)\b")
HEAD_TOKEN = re.compile(r"(?:gitHead|testedCodeSha|evidenceCommitSha|commit|head|sha|main)\s+(?:main\s+)?[0-9a-f]{7,40}\b"
                        r"|\bon\s+(?:main\s+)?[0-9a-f]{7,40}\b|\brun\s+\d{8,}\b", re.I)
HEAD_VALUE = re.compile(r"(?:gitHead|testedCodeSha|evidenceCommitSha|commit|head|sha|main)\s+(?:main\s+)?([0-9a-f]{7,40})"
                        r"|\bon\s+(?:main\s+)?([0-9a-f]{7,40})", re.I)
RUN_TOKEN = re.compile(r"github-actions run \d|apps/web/e2e/[a-z0-9._-]+|e2e S\d|LOCAL_RUNTIME|run \d{8,}", re.I)
STATIC_DOC_TOKEN = re.compile(r"docs/|apps/|engineering-v26|pages\.txt|cubi-shortcut-catalogue|catalogue|scan|table"
                              r"|inventory|:\d|\brow \d|\blines? \d", re.I)
SHORTCUT_HINT = re.compile(r"(?:shift|ctrl|alt|win|cmd)\+[a-z0-9]+", re.I)
LABEL_PUNCT = re.compile(r"[\",':;!?()\u00b7\u203a\u2039`|>]")


def _norm_label(text: str) -> str:
    """The auditor's own folding, in Python: ellipsis, shortcut hints, quotes and Persian script are not differences.

    Re-implemented rather than imported on purpose - a leg that calls the same function the audited tool calls proves
    the tool agrees with itself, which is not the question KB-06 was opened for.
    """

    s = str(text or "").replace("\u22ef", " ")
    s = SHORTCUT_HINT.sub(" ", s)
    s = LABEL_PUNCT.sub(" ", s)
    s = PERSIAN_SCRIPT.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def _stage_dump() -> dict:
    return json.load(io.open(CASCADE_DUMP, encoding="utf-8"))


def _measured_items(dump: dict) -> list[dict]:
    out = []
    for block in dump.get("items") or []:
        for item in block.get("items") or []:
            if item and item.get("id"):
                out.append({
                    "id": item["id"],
                    "menu": block.get("menu"),
                    "persona": "planner" if block.get("persona") == "planner" else "admin",
                    "label": item.get("label") or "",
                    "access": item.get("access"),
                    "disabled": bool(item.get("disabled")),
                    "window": item.get("window"),
                })
    return out


def _alt_n_records(dump: dict) -> list[dict]:
    return [c for c in dump.get("cascades") or [] if re.sub(r"[^A-Z0-9]", "", str(c.get("sequence") or "").upper()).startswith("ALTN")]


def _heads_recorded() -> set[str]:
    """Every head any dump under the evidence root states, seven digits as the register writes them."""

    found = set()
    pattern = re.compile(r'"(?:gitHead|testedCodeSha|evidenceCommitSha|head_sha|codeHead)"\s*:\s*"([0-9a-f]{7,40})"')
    for path in EVIDENCE_ROOT.rglob("*.json"):
        found.update(m.group(1)[:7] for m in pattern.finditer(io.open(path, encoding="utf-8", errors="replace").read()))
    return found


def _history_available() -> bool:
    """Whether this clone can resolve commits older than its own tip.

    ``actions/checkout`` defaults to ``fetch-depth: 1``, so every CI test leg runs on a one-commit clone where
    ``git cat-file -e <sha>^{commit}`` answers 128 for any pre-merge commit and ``git log -S`` answers with an empty
    success (KB-02 measured that on run 51929614526). An assertion that needs history is therefore measured where
    history exists and named as unmeasurable where it does not - the same rule
    ``test_the_provenance_tool_verifies_the_committed_carry_file`` already applies to the carry leg - never quietly
    converted into a pass.
    """

    return subprocess.run(["git", "rev-parse", "--is-shallow-repository"], capture_output=True, text=True,
                          cwd=str(REPO)).stdout.strip() != "true"


def _probed_rows_without_head(register: dict[str, dict[str, str]]) -> list[str]:
    return sorted(rid for rid, cells in register.items()
                  if re.search(r"PROBED", cells["evidence_basis"], re.I)
                  and not HEAD_TOKEN.search(cells["evidence_basis"] + "\t" + cells["evidence"]))


def _unlocated_heads(register: dict[str, dict[str, str]], recorded: set[str]) -> list[str]:
    """Rows that name a head nothing under the evidence root records.

    Two things locate a head, exactly as ``BASIS_HEAD_NOT_RECORDED`` counts them: a dump that carries it, or git
    resolving it in this checkout - the auditor accepts either, because the refusal is about a measurement nobody
    can point at rather than about a sha the repository has never seen. A CI run id counts as located too: the
    runner is the head, and its artifact is the record.
    """

    out = []
    resolved: dict[str, bool] = {}
    for rid, cells in register.items():
        if not re.search(r"PROBED", cells["evidence_basis"], re.I):
            continue
        for m in HEAD_TOKEN.finditer(cells["evidence_basis"] + "\t" + cells["evidence"]):
            if re.search(r"\brun\s+\d{8,}", m.group(0)):
                continue
            value = re.search(r"([0-9a-f]{7,40})", m.group(0))
            if not value:
                continue
            head = value.group(1)[:7]
            if head in recorded:
                continue
            if head not in resolved:
                resolved[head] = subprocess.run(
                    ["git", "rev-parse", "--verify", "--quiet", head + "^{commit}"],
                    cwd=str(REPO), capture_output=True, text=True).returncode == 0
            if resolved[head]:
                continue
            out.append(rid)
            break
    return sorted(out)


def _reach_orphans(register: dict[str, dict[str, str]], reach: dict) -> list[str]:
    seqs = {re.sub(r"[^A-Z0-9]", "", str(c.get("sequence") or "").upper()) for c in reach.get("cascades") or []}
    rows = {str(c.get("row") or "").replace("ENG-KEY-", "") for c in reach.get("cascades") or []}
    out = []
    for rid, cells in register.items():
        if "reach/reach-cascades.json" not in cells["evidence"]:
            continue
        key = re.sub(r"[^A-Z0-9]", "", str(cells["help_key"] or "").upper())
        if key not in seqs and rid.replace("ENG-KEY-", "") not in rows:
            out.append(rid)
    return sorted(out)


def test_the_seventeen_absences_are_the_seventeen_the_adjudication_holds() -> None:
    """The class, its claims and its decision table cover each other, and no verdict moved.

    Seventeen rows carried one shared sentence - "no CUBI counterpart on Alt+N" - which was true of the menu and false
    of the commands. The adjudication now owns those cells, so the same set has to appear in all three places, each row
    has to stay DOCUMENTED DIVERGENCE, and the negative the class rests on has to be measurable in the dump rather than
    quotable from the prose: neither persona's menu model may carry access key "n".
    """

    register = _read_matrix(REPO / MATRIX_TSV)
    absent = sorted(rid for rid, cells in register.items() if ENTERPRISE_TOKEN in cells["divergence"])
    assert absent == ENTERPRISE_IDS, absent
    for rid in absent:
        assert register[rid]["status"] == "DOCUMENTED DIVERGENCE", "%s is %s and publishes %s" % (
            rid, ENTERPRISE_TOKEN, register[rid]["status"])

    claims = sorted("ENG-KEY-" + k for k in _read_table(ENTERPRISE_CLAIMS))
    adjudicated = sorted("ENG-KEY-" + k for k in _read_table(ENTERPRISE_ADJUDICATION))
    assert claims == absent, "the claims cover %s while the register carries %s on %d rows" % (claims, absent, len(absent))
    assert adjudicated == absent, "the decision table covers %s while the register carries %s" % (adjudicated, absent)

    dump = _stage_dump()
    for persona_key in ("menu_model", "menu_model_admin"):
        letters = "".join(sorted(str(b.get("accesskey") or "") for b in dump.get(persona_key) or []))
        assert "n" not in letters, "%s exposes Alt+N (%s), which the class sentence denies" % (persona_key, letters)
        assert "o" in letters, "%s has no Alt+O, so the successor the adjudication names is not the live menu" % persona_key
    for record in _alt_n_records(dump):
        assert record["menu_opened_by_first_key"] is False, record["sequence"]
        assert not (record.get("item_rows_for_second_key") or []), record["sequence"]

    victim = absent[3]
    planted = {rid: dict(cells) for rid, cells in register.items()}
    planted[victim]["status"] = "VERIFIED"
    promoted = [rid for rid, cells in planted.items()
                if ENTERPRISE_TOKEN in cells["divergence"] and cells["status"] != "DOCUMENTED DIVERGENCE"]
    assert promoted == [victim], (
        "the rule above would not notice an absence row promoted into coverage, so it certifies nothing: %s" % promoted)


def test_the_adjudication_cells_are_re_derived_from_the_dumps_and_git() -> None:
    """Every derived column, asked of the evidence that produced it rather than of the table's own prose.

    The table is what the owner decides from, so a cell that reads well and measures nothing is the defect this line
    keeps meeting. Below, the successor class, reference, chord, label, state, near-miss and persona list are recomputed
    from ``stage47/en-cascades.json`` with this file's own folding and grouping rules; the shell line numbers are looked
    up in the tracked source; the blueprint cites are read from the tracked document; and the two decision commits are
    resolved and diffed through git once, then required to be the same pair on all seventeen rows - a table whose rows
    cite different commits is a table someone edited.
    """

    table = _read_table(ENTERPRISE_ADJUDICATION)
    register = _read_matrix(REPO / MATRIX_TSV)
    dump = _stage_dump()
    items = _measured_items(dump)
    records = {re.sub(r"[^A-Z0-9]", "", str(r.get("sequence") or "").upper()): r for r in _alt_n_records(dump)}
    block_lines = io.open(SHELL_SRC, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
    doc_lines = io.open(BLUEPRINT_DOC, encoding="utf-8", errors="replace").read().replace("\r\n", "\n").split("\n")

    # Groups exactly as the audit builds them: by menu + row id, with the letters, personas, states and labels it sees.
    groups: dict[str, dict[str, object]] = {}
    for item in items:
        ref = "%s.%s" % (item["menu"], item["id"])
        group = groups.setdefault(ref, {"letters": [], "personas": [], "disabled": [], "labels": [], "windows": []})
        for key, value in (("letters", item["access"] or "-"), ("personas", item["persona"]),
                           ("disabled", "Y" if item["disabled"] else "N"), ("labels", item["label"]),
                           ("windows", item["window"])):
            if value and value not in group[key]:
                group[key].append(value)
    for group in groups.values():
        group["lettered"] = any(l != "-" for l in group["letters"]) and "N" in group["disabled"]

    def strengths(command: str) -> tuple[list[str], list[str]]:
        """Refs that answer Help's text at strong and at weak strength, on the same three tests the audit states."""

        target = _norm_label(command)
        words = [stem_word(w) for w in target.split(" ") if len(w) >= 5]
        words = [w for w in words if len(w) >= 4]
        strong: list[str] = []
        token: list[str] = []
        for item in items:
            label = _norm_label(item["label"])
            if not label:
                continue
            ref = "%s.%s" % (item["menu"], item["id"])
            if label == target or label.startswith(target) or (len(words) >= 2 and all(w in label for w in words)):
                if ref not in strong:
                    strong.append(ref)
            elif any(w in label for w in words):
                if ref not in token:
                    token.append(ref)
        return strong, token

    def class_of(strong: list[str]) -> tuple[str, str]:
        org = [r for r in strong if r.startswith("organization.")]
        for ref in org:
            if groups[ref]["lettered"]:
                return "ALT_O_LETTERED", ref
        for ref in org:
            if not groups[ref]["lettered"]:
                return "ALT_O_BLOCKED", ref
        for ref in strong:
            if not ref.startswith("organization.") and groups[ref]["lettered"]:
                return "OTHER_MENU_CANDIDATE", ref
        return "NOT_MODELLED", "-"

    for rid, row in sorted(table.items()):
        full = "ENG-KEY-" + rid
        assert row["help_sequence"] == register[full]["help_key"], (rid, row["help_sequence"])
        record = records.get(re.sub(r"[^A-Z0-9]", "", row["help_sequence"].upper()))
        assert record is not None, "%s cites %s, which the Alt-N sweep never pressed" % (rid, row["help_sequence"])
        assert row["probe_record"] == "%s (%s)" % (record["sequence"], record["persona"]), row["probe_record"]
        assert row["menu_opened_by_first_key"] == str(record["menu_opened_by_first_key"]).lower() == "false", rid
        assert row["second_key_consumed"] == str(record.get("second_key_consumed")).lower(), rid
        assert row["probe_verdict"] == record.get("verdict"), rid
        channels = list((record.get("second_key_order_B_alt_held") or {}).get("activation") or [])
        channels += list(record.get("activation") or [])
        switches = [c for c in channels if str(c).startswith("menu-switch:")]
        assert row["second_key_effect"] == (switches[0] if switches else "no-switch"), (rid, channels)

        strong, token = strengths(row["help_command"])
        cls, ref = class_of(strong)
        assert row["successor_class"] == cls, "%s: the dump supports %s, the table publishes %s" % (rid, cls, row["successor_class"])
        assert row["successor_ref"] == ref, "%s: the strong match is %s, the table names %s" % (rid, ref, row["successor_ref"])
        if cls == "NOT_MODELLED":
            assert row["successor_chord"] == row["successor_line"] == row["successor_label"] == "-", rid
            assert row["successor_state"] == row["measured_personas"] == "-", rid
            assert row["near_miss"] == (token[0] if token else "-"), (
                "%s: the near miss the dump offers is %s, the table says %s" % (rid, token[:1], row["near_miss"]))
        else:
            group = groups[ref]
            assert row["measured_personas"] == "+".join(sorted(group["personas"])), rid
            assert row["successor_label"] == str(group["labels"][0])[:64], (rid, row["successor_label"])
            assert row["successor_state"] == "%s; window %s" % (
                "disabled" if "Y" in group["disabled"] else "enabled", (group["windows"] or ["-"])[0]), (
                rid, row["successor_state"])
            assert row["near_miss"] == "-", rid
            # successor_ref is "menu.id" and the shell's item ids already carry their own menu prefix
            # ("organization" + "org.resources", "view" + "view.tracking-layouts"), so the needle is the
            # reference without its first segment - not its last, which is what a leaf looks like at a glance.
            leaf = ref.split(".", 1)[1]
            line_no = int(row["successor_line"].rsplit(":", 1)[-1])
            assert 'id: "%s"' % leaf in block_lines[line_no - 1], (
                "%s puts %s at %s, which reads %r" % (rid, leaf, row["successor_line"], block_lines[line_no - 1][:60]))
            if cls == "ALT_O_BLOCKED":
                assert row["successor_chord"] == "-", (rid, row["successor_chord"])
            else:
                menu_letter, own_letter = re.match(r"ALT\+([A-Z]), ([A-Z])", row["successor_chord"]).groups()
                blocks = dump.get("menu_model") or []
                block = next((b for b in blocks if b.get("id") == ref.split(".")[0]), None) or next(
                    (b for b in (dump.get("menu_model_admin") or []) if b.get("id") == ref.split(".")[0]), None)
                assert block and str(block.get("accesskey", "")).lower() == menu_letter.lower(), (
                    "%s: the chord says Alt+%s, the model puts %s on Alt+%s" % (
                        rid, menu_letter, ref.split(".")[0], (block or {}).get("accesskey")))
                assert own_letter.lower() in [str(l).lower() for l in group["letters"]], (
                    "%s: the model binds %s, the chord says %s" % (rid, group["letters"], own_letter.lower()))

        for kind, marker in (("block", 'id: "organization",'), ("menus", "getDesktopMenus")):
            field = "shell_%s_line" % kind
            line_no = int(row[field].rsplit(":", 1)[-1])
            assert marker in block_lines[line_no - 1], "%s: %s is %r" % (rid, field, block_lines[line_no - 1][:60])

        cites = list(re.finditer(r":(\d+)\s*\(([^)]*)\)", row["blueprint_cite"]))
        if not cites:
            assert row["blueprint_cite"].lower().startswith("none"), (rid, row["blueprint_cite"])
            hits = [n for n, line in enumerate(doc_lines, 1) if _norm_label(row["help_command"]) in _norm_label(line)]
            assert not hits, "%s claims the blueprint names no counterpart and line %d does" % (rid, hits[0])
        for m in cites:
            line = _norm_label(doc_lines[int(m.group(1)) - 1])
            for field in m.group(2).split("|"):
                field = _norm_label(re.sub(r"^[A-Za-z][A-Za-z ]*:\s*", "", field.split(" - ")[0].strip()))
                if len(field) <= 2:
                    continue
                assert field in line, "%s cites :%s for %r, which reads %r" % (rid, m.group(1), field, line[:90])
        assert row["decision_asked"].strip(), "%s asks the owner nothing" % rid
        assert register[full]["divergence"].count(ENTERPRISE_TOKEN) == 1, rid

    # The pair is required of every row here; resolving what it points at is git's half, in the leg below.
    removals = {row["decision_removal"] for row in table.values()}
    restores = {row["decision_restore"] for row in table.values()}
    assert len(removals) == len(restores) == 1, "the seventeen rows cite different commits: %s / %s" % (removals, restores)


def test_the_decision_pair_the_adjudication_cites_is_the_pair_git_resolves() -> None:
    """The git half of the decision cells: two real commits, ancestors of HEAD, one removing and one restoring.

    Split out of the derivation leg because it is the only part of that leg that needs history: the CI checkout is
    ``fetch-depth: 1`` (see ``_history_available``), where the same commands answer "no such object" for commits the
    repository certainly has. Locally, and in the ``fetch-depth: 0`` witness legs, this is where a table that cites a
    invented pair, a pair in the wrong sign, or a cell whose PR list the commit subject does not carry, gets refused.
    """

    if not _history_available():
        pytest.skip("a fetch-depth 1 clone cannot resolve a commit predating its own tip, so this half measures nothing")

    table = _read_table(ENTERPRISE_ADJUDICATION)
    removals = {row["decision_removal"] for row in table.values()}
    restores = {row["decision_restore"] for row in table.values()}
    assert len(removals) == len(restores) == 1, "the seventeen rows cite different commits: %s / %s" % (removals, restores)
    for field, value, sign in (("decision_removal", removals.pop(), "-"), ("decision_restore", restores.pop(), "+")):
        sha = value.split(" ")[0]
        assert re.fullmatch(r"[0-9a-f]{7,40}", sha), (field, sha)
        assert subprocess.run(["git", "cat-file", "-e", sha + "^{commit}"], cwd=str(REPO)).returncode == 0, (field, sha)
        assert subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=str(REPO)).returncode == 0, (
            "%s: %s is not an ancestor of HEAD" % (field, sha))
        shown = subprocess.run(["git", "show", "--format=", sha, "--", "apps/web/src/workspace-desktop-shell.ts"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               cwd=str(REPO)).stdout
        moved = [l for l in shown.split("\n") if 'id: "organization",' in l and l[:1] in ("+", "-")]
        assert moved, "%s: commit %s changes no organization block in the shell" % (field, sha)
        assert any(l.startswith(sign) for l in moved), (
            "%s calls %s the %s commit and git shows %s" % (field, sha, field.split("_")[1], sorted({l[0] for l in moved})))
        subject = subprocess.run(["git", "show", "-s", "--format=%s", sha], capture_output=True, text=True,
                                 encoding="utf-8", errors="replace", cwd=str(REPO)).stdout.strip()
        cited = re.findall(r"#(\d+)", value)
        assert cited or not re.findall(r"#(\d+)", subject), (
            "%s: the subject names PR %s and the cell cites none of them" % (field, re.findall(r"#\d+", subject)))
        assert set("#" + c for c in re.findall(r"#(\d+)", subject)[:3]) >= set("#" + c for c in cited), (
            "%s cites %s, which the commit subject does not carry" % (field, cited))


def stem_word(word: str) -> str:
    """The same suffix rule the auditor applies, so a plural in Help's text is not a mismatch here."""

    if word.endswith("ies"):
        return word[:-3] + "y"
    return word[:-2] if word.endswith(("es", "s")) and len(word) > 4 else word


def command_in_line(command: str, line: str) -> bool:
    """Whether Help's command text reads the same as a blueprint row once both are folded."""

    return _norm_label(command) in _norm_label(line)


def test_no_probed_row_rests_on_an_unnamed_artifact() -> None:
    """KB-06c's register-wide rule, read from the dumps rather than from the sentences about them.

    Three shapes were live in the published register before this unit: 79 rows whose basis said PROBED without ever
    naming the artifact or the head it was measured on, 73 rows citing ``reach/reach-cascades.json`` - a six-record
    dump - for a sequence that dump never pressed, and carried prose that dropped a leg its own basis still named. All
    three are computed here from the JSON and the register cells; each detector is planted on one row before it is
    allowed to report zero, because an empty result and a blind check look identical from here. Whether a named head is
    locatable at all is the next leg's question, because half of it is git.
    """

    register = _read_matrix(REPO / MATRIX_TSV)
    reach = json.load(io.open(REACH_DUMP, encoding="utf-8"))

    cite_reach = sorted(rid for rid, cells in register.items() if "reach/reach-cascades.json" in cells["evidence"])
    assert _reach_orphans(register, reach) == [], (
        "these rows cite the reach dump for a sequence its %d records never pressed: %s" % (
            len(reach.get("cascades") or []), _reach_orphans(register, reach)[:6]))
    assert len(cite_reach) == len(reach.get("cascades") or []), (
        "%d rows cite a dump that holds %d records - a citation count that diverges from the dump is how the "
        "pre-KB-06c register read as evidence" % (len(cite_reach), len(reach.get("cascades") or [])))

    probed = sorted(rid for rid, cells in register.items() if re.search(r"PROBED", cells["evidence_basis"], re.I))
    assert len(probed) >= 100, "only %d rows file a PROBED basis; check the register is still the staged one" % len(probed)
    assert _probed_rows_without_head(register) == [], (
        "PROBED legs with no head anywhere on the row: %s" % _probed_rows_without_head(register)[:6])
    no_artifact = sorted(rid for rid in probed
                         if not (ARTIFACT_TOKEN.search(register[rid]["evidence_basis"] + "\t" + register[rid]["evidence"])
                                 or RUN_TOKEN.search(register[rid]["evidence_basis"] + "\t" + register[rid]["evidence"])))
    assert no_artifact == [], "PROBED legs that name no artifact, harness or run: %s" % no_artifact[:6]
    statics = sorted(rid for rid, cells in register.items() if re.search(r"STATIC", cells["evidence_basis"], re.I))
    assert [rid for rid in statics if not STATIC_DOC_TOKEN.search(register[rid]["evidence_basis"])] == [], (
        "STATIC legs that name nothing they read: %s"
        % [rid for rid in statics if not STATIC_DOC_TOKEN.search(register[rid]["evidence_basis"])][:6])
    # Whether each remaining head is actually locatable is git's half, in the leg below; everything asserted above is
    # readable from the tracked dumps and the register cells alone.

    # The detectors, planted. A check that reports zero on its own output is only a check if it can report one.
    victim = probed[0]
    planted = {rid: dict(cells) for rid, cells in register.items()}
    planted[victim]["evidence_basis"] = re.sub(
        r"(gitHead|testedCodeSha|evidenceCommitSha|main)\s+[0-9a-f]{7,40}", r"\1 ", planted[victim]["evidence_basis"])
    planted[victim]["evidence"] = re.sub(r"run \d{8,}", "run", planted[victim]["evidence"])
    assert _probed_rows_without_head(planted) == [victim], (
        "stripping %s's head did not single it out, so the head rule above reads nothing: %s" % (
            victim, _probed_rows_without_head(planted)[:6]))

    # The plant has to pick a row that does not already cite the dump: on a register whose six citations all match
    # their sequences, re-citing an existing one is a no-op and proves nothing.
    other = sorted(set(register) - set(cite_reach))[0]
    planted = {rid: dict(cells) for rid, cells in register.items()}
    planted[other]["evidence"] = (planted[other]["evidence"] + ", reach/reach-cascades.json").replace(", ,", ",")
    orphans = _reach_orphans(planted, reach)
    assert other in orphans, "citing the reach dump on %s did not register as an orphan: %s" % (other, orphans[:6])

    # And the head locator itself is planted in the leg below, where the clone can actually resolve a commit.


def test_a_probed_head_must_be_recorded_by_an_artifact_or_resolved_by_git() -> None:
    """KB-06c's second locator: a head no dump records and no full clone resolves is a head nobody can point at.

    Twelve rows rest on git alone in the published register - K013, K023, K051, K090, K091, K098-K101, K104, K105 and
    K134 name a head their evidence sentence carries and no stage dump repeats. That is legal, and it is only legal
    because history resolves it, so the leg that measures it has to be a leg with history: in a ``fetch-depth: 1``
    checkout the same call reports all twelve as unlocated, which is a statement about the clone rather than about the
    register. The stray-head plant lives here for the same reason - it has to be distinguishable from an unfetched
    commit, and a one-commit clone cannot tell.
    """

    if not _history_available():
        pytest.skip("a fetch-depth 1 clone reports every carried head as unlocated, which proves nothing either way")

    register = _read_matrix(REPO / MATRIX_TSV)
    recorded = _heads_recorded()
    unlocated = _unlocated_heads(register, recorded)
    assert unlocated == [], (
        "heads no dump under the evidence root records and git would have to resolve: %s" % unlocated[:6])

    probed = sorted(rid for rid, cells in register.items() if re.search(r"PROBED", cells["evidence_basis"], re.I))
    stray = probed[0]
    planted = {rid: dict(cells) for rid, cells in register.items()}
    planted[stray]["evidence_basis"] = re.sub(r"[0-9a-f]{7,40}", "0b0b0b0b0b0b0", planted[stray]["evidence_basis"], count=1)
    assert _unlocated_heads(planted, recorded) == [stray], (
        "replacing one head on %s with an unknown one did not single it out: %s" % (
            stray, _unlocated_heads(planted, recorded)[:6]))



HEADCLAIMS_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "key-head-claims.mjs"
HEADTABLE_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "key-head-claims.tsv"


def test_the_head_claims_table_matches_the_committed_register() -> None:
    """KB-07: every commit the register names is one a reader can open, and the derived table says how.

    ``--check`` re-derives ``key-head-claims.tsv`` from ``HEAD:`` the register, the booked-run map and git, and
    refuses two things at once: a table that has drifted from that derivation, and any cite whose commit cannot be
    reached from main, from a ref, or from a booked run that the same cell names. The class is the one that has
    cost this line four landings (``#2775`` right here), so the register's own prose is now measured, not assumed.

    The leg deliberately does not set ``KEY_HEAD_REPO``. That omission is half the test: every path the tool reads is
    joined onto that root, so a default that resolves three levels above ``docs/qa/tools/v26-help-parity-audit``
    looks for the register under ``<repo>/docs`` and dies on ENOENT - which is what the first version of the
    instrument did, green in a control run that always passed the knob and broken in exactly this leg.
    """

    _require_node()
    if not _history_available():
        pytest.skip("a fetch-depth 1 clone holds neither the objects nor the remote refs a head cite is judged on")
    result = subprocess.run(["node", str(HEADCLAIMS_REL), "--check"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), timeout=1800)
    out = result.stdout + result.stderr
    assert result.returncode == 0, out[-1400:]
    assert "HEADCHECK GREEN" in out, out[-700:]
    assert "REFUSED" not in out, out[-700:]
    # The repair itself, read out of the table the leg just attested: the landed commit carries the product claim.
    rows = {l.split("\t")[0]: l for l in io.open(REPO / HEADTABLE_REL, encoding="utf-8").read().splitlines()[1:]}
    assert rows["155118944"].split("\t")[3] == "main", "the commit K037 now rests its authority on is not main's"
    assert rows["155118944"].split("\t")[-1] == "ACCEPTED", rows["155118944"]
    # 4a37680e4 stays published, but only because the cell names the booked run that carries it.
    assert rows["4a37680e4"].split("\t")[3] == "run-ancestor", rows["4a37680e4"]
    assert "51322411837" in rows["4a37680e4"], rows["4a37680e4"]


def test_the_head_guard_refuses_a_cite_the_reader_cannot_open() -> None:
    """``KEY_HEAD_CONTROL=1`` plants all twelve shapes in one register written outside the checkout.

    Seven plants must be accused by name - a blob printed as ``testedCodeSha``, an absent object, a witness head on
    no ref, an authority head main does not carry, a run-only head whose cell names no run, a head tied to a run the
    map books elsewhere, and a row resting its verdict on a moved harness. Five must stay silent: a landed main
    commit, a branch head named as a measurement head, a booked head tied to its own run, a lifeline the cell does
    state, and a bundle fingerprint with its run ids. Reading them back by tag is what stops the leg passing on a
    count after somebody renames a plant.
    """

    _require_node()
    if not _history_available():
        pytest.skip("the plants hang commits off HEAD's tree, which a one-commit clone cannot see either way")
    env = dict(os.environ, KEY_HEAD_CONTROL="1")
    result = subprocess.run(["node", str(HEADCLAIMS_REL), "--check"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), env=env, timeout=3600)
    out = result.stdout + result.stderr
    assert result.returncode == 0, out[-1400:]
    assert "HEADCHECK CONTROL PASS" in out, out[-1400:]
    for line in out.splitlines():
        if line.startswith("CONTROL "):
            assert "caught=true" in line, "a planted cite escaped the guard: " + line
    for tag in ("blob-as-head", "absent-as-head", "witness-unlocatable", "authority-off-main", "lifeline-unstated",
                "tie-disagrees", "harness-moved", "main-authority", "branch-witness", "booked-head-plain",
                "lifeline-stated", "fingerprint-mention"):
        line = re.search(r"^CONTROL %s want=(\S+) caught=(\w+)" % re.escape(tag), out, re.M)
        assert line, "no verdict line for the %s plant" % tag
        assert line.group(2) == "true", "the %s plant escaped the guard: %s" % (tag, line.group(0))


PATHCLAIMS_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "register-path-claims.mjs"
PATHTABLE_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "register-path-claims.tsv"
MDTABLE_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "markdown-path-claims.tsv"
PATH_ACCEPTED = ("full-path", "suffix-unique", "basename-unique", "cell-qualified")
PATH_REFUSALS = ("PATH_NOT_TRACKED", "PATH_AMBIGUOUS", "LINE_OUT_OF_RANGE", "LINE_BLANK")


def _path_claims() -> list[list[str]]:
    """The committed derived table, as rows of its ten columns. Read back, never recomputed here."""

    return [l.split("\t") for l in io.open(REPO / PATHTABLE_REL, encoding="utf-8").read().splitlines()[1:]]


def _md_claims() -> list[list[str]]:
    """COV-05's prose table, as rows of its nine columns. Same rule as above: read back, never recomputed here."""

    return [l.split("\t") for l in io.open(REPO / MDTABLE_REL, encoding="utf-8").read().splitlines()[1:]]


def test_the_path_claims_table_matches_the_committed_register() -> None:
    """COV-04: every file a ledger names is one a reader can open, and the table says how it was settled.

    ``--check`` re-scans the five source ledgers cell by cell, resolves each of the 396 cites the published registers
    print against ``git ls-files``, and refuses two things at once: a table that has drifted from that derivation, and
    any cite in a state outside full-path / suffix-unique / basename-unique / cell-qualified. Before this unit the
    measurement was 22 refuses - 18 bare ``pages.txt`` cites in cells that name none of the six corpora that file is
    named in, 3 cites of a ``shell.ts`` the repository has never carried, and 1 landing on a blank line.

    No ``_history_available()`` guard appears in this leg, and that is the point rather than an oversight. KB-07's
    legs skip on a ``fetch-depth: 1`` checkout because reachability is a statement about a clone; this one needs only
    the working tree, so a one-commit CI checkout runs it for real. Skipping here would be the leg lying about itself.

    The leg also refuses to pass on an empty scan. A guard whose input list silently goes quiet reads as green, so the
    ledgers that name files today, the number of cites found, and the three areas those cites reach are all pinned -
    the same anti-vacuity the census legs give the register's shape.
    """

    _require_node()
    result = subprocess.run(["node", str(PATHCLAIMS_REL), "--check"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), timeout=1800)
    out = result.stdout + result.stderr
    assert result.returncode == 0, out[-1400:]
    assert "PATHCHECK GREEN" in out, out[-700:]
    assert "REFUSED" not in out, out[-700:]

    rows = _path_claims()
    assert len(rows) >= 390, "the scan found %d cites; it printed GREEN, so either the regex or the ledger list moved" % len(rows)
    by_ledger = {}
    for r in rows:
        by_ledger[r[0]] = by_ledger.get(r[0], 0) + 1
    assert set(by_ledger) <= {"keyboard", "context", "search", "toolbar", "register"}, sorted(by_ledger)
    for tag in ("keyboard", "toolbar", "register", "context"):
        assert by_ledger.get(tag), "ledger %s contributed no cite at all - the scan stopped reading it" % tag
    assert {r[7] for r in rows} >= {"web", "help", "server"}, sorted({r[7] for r in rows})
    assert all(r[5] in PATH_ACCEPTED for r in rows), [r[5] for r in rows if r[5] not in PATH_ACCEPTED][:6]
    assert all(r[5] not in PATH_REFUSALS for r in rows), [r for r in rows if r[5] in PATH_REFUSALS][:3]

    cell = {(r[0], r[1], r[4]): r for r in rows}
    # K133's three cites named a file that has never existed, and were three lines short besides.
    for cite, needle in (("apps/web/src/workspace-desktop-shell.ts:2007", "project.schedule-options"),
                         ("apps/web/src/workspace-desktop-shell.ts:2069", "tools.level-resources"),
                         ("apps/web/src/workspace-desktop-shell.ts:2369", "toolbar.schedule-options")):
        row = cell[("keyboard", "ENG-KEY-K133", cite)]
        assert row[5] == "full-path", row
        assert needle in row[9], "the cite resolves but not to the row it claims: %s" % row[-1]
    assert not [r for r in rows if re.search(r"(^|/)shell\.ts:", r[4])], "a bare shell.ts cite is published again"
    # The shared basename is allowed only where the same cell says which corpus it means.
    k023 = [r for r in rows if r[1] == "ENG-KEY-K023" and r[4].startswith("pages.txt:")]
    assert k023, "the dissolve row's help cites left the table entirely"
    assert all(r[5] == "cell-qualified" and r[6] == "docs/reference/help/engineering-v26/pages.txt" for r in k023), k023
    assert "Alt-E, O" in cell[("keyboard", "ENG-KEY-K023", "pages.txt:2077")][9]
    # The route cite that landed on a blank line now lands on the function that decides the path.
    js = cell[("toolbar", "Tools Toolbar", "src/construction_pm/http/job_services_routes.py:553")]
    assert js[5] == "full-path" and "_parse_scope" in js[9], js
    assert not [r for r in rows if r[4].endswith("job_services_routes.py:175")], "the blank-line cite is back"
    # A cite can stay resolvable and still name the wrong file. The toolbar register's row 124 said
    # ``preview-e2e.mjs:5358`` dispatched a press without scrolling; the dispatch is ``press()``'s ``realClick`` in the
    # global-change harness, and main's #2904 moving that other file is what made the difference visible. The repaired
    # cite has to publish and the mis-pointed one has to stay gone - the exact form, so a correct cite of that same
    # harness remains legal.
    gc = cell[("toolbar", "Tools Toolbar", "apps/web/e2e/global-change-v26.mjs:496")]
    assert gc[5] == "full-path" and "realClick" in gc[9], gc
    assert not [r for r in rows if r[4] == "apps/web/e2e/preview-e2e.mjs:5358"], \
        "the row 124 cite that named the wrong harness is published again"


def test_the_path_guard_refuses_a_file_the_reader_cannot_open() -> None:
    """``KEY_PATH_CONTROL=1`` plants four refusals and four controls in a ledger copy, five refusals and four
    controls in a markdown copy, and seven refusals and three controls in a claims register written outside the checkout.

    Each plant is judged by the findings attributed to its own row id (ledgers) or its own ``doc:line cite`` (prose), so
    the published sources can neither mask a plant nor condemn one. The negative plants - a full tracked path, the same
    path abbreviated under the cell's own corpus name, the bare corpus token, and a range that starts on a blank and
    ends on the field, and in prose the heading that vouches for the paragraph under it - are pre-checked against the
    real tree before the child runs, which is what makes their silence mean the rule works rather than that the target
    line happens to be blank today. The prose set is where COV-05's unit rules get their proof: a ledger plant cannot
    show that a bullet boundary ends a corpus's authority, or that a table cell cannot borrow its neighbour's.

    COV-06 adds the claims set, and its three controls are chosen from things this repository publishes on purpose.
    ``claim-range-blank-inside`` is the tools README's own worked example of a window that crosses a blank line, so an
    over-accusing classifier trips on a cite that is correct; ``claim-window-after-blank`` is the repaired
    ``assignmentDocument`` window quoted above the function it names; ``claim-held`` is the coordinate D-742 quotes.
    """

    _require_node()
    env = dict(os.environ, KEY_PATH_CONTROL="1")
    result = subprocess.run(["node", str(PATHCLAIMS_REL), "--check"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), env=env, timeout=3600)
    out = result.stdout + result.stderr
    assert result.returncode == 0, out[-1400:]
    assert "PATHCHECK CONTROL PASS" in out, out[-1400:]
    for line in out.splitlines():
        if line.startswith("CONTROL "):
            assert "caught=true" in line, "a planted cite escaped the guard: " + line
    wanted = {"no-such-file": "PATH_NOT_TRACKED", "bare-corpus": "PATH_AMBIGUOUS",
              "line-past-end": "LINE_OUT_OF_RANGE", "blank-line": "LINE_BLANK", "full-path": "no-refusal",
              "cell-qualified": "no-refusal", "corpus-token": "no-refusal", "range-over-blank": "no-refusal",
              "md-dead-name": "PATH_NOT_TRACKED", "md-bare-corpus": "PATH_AMBIGUOUS",
              "md-past-end": "LINE_OUT_OF_RANGE", "md-blank-line": "LINE_BLANK",
              "md-cell-alone": "PATH_AMBIGUOUS", "md-bullet-split": "PATH_AMBIGUOUS",
              "md-full-path": "no-refusal", "md-corpus-token": "no-refusal",
              "md-heading-vouches": "no-refusal",
              "claim-dead-doc": "DOC_NOT_TRACKED", "claim-not-printed": "CITE_NOT_IN_DOC",
              "claim-no-line": "CITE_NOT_IN_DOC", "claim-ambiguous": "PATH_AMBIGUOUS",
              "claim-blank": "LINE_BLANK", "claim-moved": "LITERAL_MOVED", "claim-absent": "LITERAL_ABSENT",
              "claim-held": "no-refusal", "claim-range-blank-inside": "no-refusal",
              "claim-window-after-blank": "no-refusal"}
    for tag, want in wanted.items():
        verdict = re.search(r"^CONTROL %s want=(\S+) caught=(\w+)" % re.escape(tag), out, re.M)
        assert verdict, "no verdict line for the %s plant" % tag
        assert verdict.group(1) == want, "plant %s now expects %s, not %s" % (tag, verdict.group(1), want)
        assert verdict.group(2) == "true", "the %s plant escaped the guard: %s" % (tag, verdict.group(0))
    assert "all 27 plants behaved as the guard claims" in out, out[-700:]
    # COV-06g: an unknown flag used to be ignored, which silently redirected a check at the default paths.
    stray = subprocess.run(["node", str(PATHCLAIMS_REL), "--check", "--claims-out=x.tsv"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=str(REPO), timeout=600)
    stray_out = stray.stdout + stray.stderr
    assert stray.returncode == 2, stray_out[-700:]
    assert "PATHCHECK ARGS refuses unknown flag" in stray_out, stray_out[-700:]
    # And two scope flags, which used to be legal and quietly measured only the last one.
    two = subprocess.run(["node", str(PATHCLAIMS_REL), "--check", "--md", "--claims"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace",
                         cwd=str(REPO), timeout=600)
    two_out = two.stdout + two.stderr
    assert two.returncode == 2, two_out[-700:]
    assert "PATHCHECK ARGS refuses 2 scope flags" in two_out, two_out[-700:]



def test_the_markdown_path_claims_table_matches_the_committed_prose() -> None:
    """COV-05: the same rule applied to line 5's own markdown, because a reviewer cannot tell a cell from a sentence.

    ``--md --check`` re-scans every tracked ``.md`` under ``docs/qa`` unit by unit - a table cell or a paragraph, with a
    list item counting as its own paragraph - and refuses both a table that has drifted from that derivation and any of
    the 778 cites outside full-path / suffix-unique / basename-unique / cell-qualified. The measurement this unit landed
    with was 90 refused cites of the 770 the fourteen prose documents printed at ``11244cb0e`` - 33 naming no tracked
    file at all, 33 abbreviating a shared basename with nothing in the same unit to say which, 24 landing on a blank
    line, across twelve documents; the single biggest cause was not a typo but ``build-key-matrix.mjs`` shortening
    ``apps/web/src/workspace-desktop-shell.ts`` to ``shell.ts`` and then clipping the cell, so the derived keyboard
    document published 23 cites of a file the repository has never carried.

    Anti-vacuity, because a scan of prose can go quiet in ways a scan of a ledger cannot: the number of cites, the
    number of documents, the fact that three documents carry 50 cites each, and the four areas they reach are all
    pinned, so a regex or a file-glob regression reads as a failure here rather than as a green empty set. The leg
    then reads the repairs back out of the table - resolved path and the cited line's own text - instead of restating
    the prose, and pins the dead forms at zero so they cannot come back behind a passing count.

    One of those pins found a defect the guard itself cannot see. ``workspace-view.ts:5448`` was published in the
    toolbar parity note as "the measured context sentence" CB-32 substituted for ``edit.dissolve``'s unconditional
    disabled reason; the cite resolves to a non-blank line today, so ``--check`` accepts it, but 5448 is now the
    calendar-register table and the dissolve sentence sits at 7207. Rewritten to name both, the drifted number kept as
    history rather than as a coordinate. That class - openable and still aiming elsewhere - is what COV-06 is for.
    """

    _require_node()
    result = subprocess.run(["node", str(PATHCLAIMS_REL), "--md", "--check"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), timeout=1800)
    out = result.stdout + result.stderr
    assert result.returncode == 0, out[-1400:]
    assert "PATHCHECK GREEN" in out, out[-700:]
    assert "REFUSED" not in out and "STALE" not in out, out[-700:]

    rows = _md_claims()
    assert len(rows) >= 700, "the prose scan found %d cites; it printed GREEN, so the regex or the doc list moved" % len(rows)
    docs = {}
    for r in rows:
        assert r[0].startswith("docs/qa/") and r[0].endswith(".md"), r[0]
        docs[r[0]] = docs.get(r[0], 0) + 1
    assert len(docs) >= 12, sorted(docs)
    assert len([d for d, n in docs.items() if n >= 50]) >= 3, sorted(docs.items(), key=lambda kv: -kv[1])[:6]
    assert all(r[4] in PATH_ACCEPTED for r in rows), [r[4] for r in rows if r[4] not in PATH_ACCEPTED][:6]
    assert not [r for r in rows if r[4] in PATH_REFUSALS], [r for r in rows if r[4] in PATH_REFUSALS][:3]
    assert {r[6] for r in rows} >= {"web", "server", "help", "doc"}, sorted({r[6] for r in rows})
    # Every blank-line refusal the audit found sat in one of these four documents, so their cites must stay open.
    for doc in ("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
                "docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md",
                "docs/qa/CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md",
                "docs/qa/CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md"):
        assert docs.get(doc), "the scan stopped reading %s" % doc

    cell = {(r[0], r[3]): r for r in rows}
    # A corpus named in the same unit may abbreviate; one named in the previous bullet may not. Both states publish.
    cq = cell[("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md", "pages.txt:8070")]
    assert cq[4] == "cell-qualified" and cq[5] == "docs/reference/help/engineering-v26/pages.txt", cq
    assert cq[7] == "6", "abbreviated against %s corpora, not the six the guard had to choose between" % cq[7]
    fp = cell[("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md", "docs/reference/help/engineering-v26/pages.txt:22841")]
    assert fp[4] == "full-path" and "Reports tab" in fp[8], fp
    # The two coordinates D-727 published wrong, read back as the lines that actually carry the claim.
    # Re-pinned by matched text at every carry: the claim is the boot-time schema report, and every
    # superseded number stays refused so a stale cite cannot pass.
    pr = cell[("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md", "production_runtime.py:2924")]
    assert pr[4] == "basename-unique" and pr[5] == "src/construction_pm/deployment/production_runtime.py", pr
    assert "initialize_production_schema" in pr[8], pr
    for stale_runtime in (
        "production_runtime.py:2670",
        "production_runtime.py:2705",
        "production_runtime.py:2706",
        "production_runtime.py:2710",
        "production_runtime.py:2711",
        "production_runtime.py:2774",
        "production_runtime.py:2780",
        "production_runtime.py:2834",
        "production_runtime.py:2841",
        "production_runtime.py:2855",
        "production_runtime.py:2856",
        "production_runtime.py:2861",
    ):
        assert not [r for r in rows if r[3] == stale_runtime], (
            "the mis-pointed runtime cite is published again"
        )
    fmt = cell[("docs/qa/CUBI_V26_ADMIN_GUIDE_G57530-01_CLOSURE_2026-12-04.md", "apps/web/src/workspace-formats.ts:127-130")]
    assert fmt[4] == "full-path" and "unitLabel" in fmt[8], fmt
    assert not [r for r in rows if r[3].startswith("workspace-view.ts:5448")], \
        "the dissolve cite that rested on a drifted line is back"
    reset = cell[("docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md", "apps/web/src/workspace-toolbar-view.ts:744-749")]
    assert reset[4] == "full-path" and "reset-rename" in reset[8], reset
    main = cell[("docs/qa/CUBI_V26_USER_PREFERENCES_PARITY_2026-12-03.md", "apps/web/src/main.ts:8321")]
    assert main[4] == "full-path" and "updateWorkspaceResourcesPage" in main[8], main
    # Forms that were refused, not merely moved: a clipped path and a cite resting on whitespace.
    assert not [r for r in rows if re.search(r"(^|/)shell\.ts:", r[3])], "a clipped shell.ts cite is published again"
    assert not [r for r in rows if r[3].endswith("job_services_routes.py:175")], "the blank-line route cite is back"
    assert not [r for r in rows if r[3].endswith("tests/test_key_matrix_check.py:482")], "the blank-line leg cite is back"

    # What merging 4e74a0cc4 exposed: a landing that rewrites a file moves every coordinate the prose below it names,
    # and it moves them quietly, because the displaced line still holds code. Each superseded form stays refused here,
    # and each repaired one reads back with the sentence the register quotes at it.
    for gone in ("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md:3368",
                 "docs/qa/tools/v26-help-parity-audit/README.md:196",
                 "docs/qa/tools/v26-help-parity-audit/README.md:204-208",
                 "tests/test_key_matrix_check.py:469-472"):
        assert not [r for r in rows if r[3].endswith(gone)], "the drifted cite %s is published again" % gone
    # `lf-needle-audit.py:345` is the one superseded form a row has to keep printing: D-750's whole subject is that a
    # moved coordinate stays openable, and that sentence cannot be written without naming where the cite used to point.
    # So the ban becomes a carrier list plus a pairing rule, which is stricter than the silence it replaces. The stale
    # form lives in exactly three files - the register row that narrates the drift, the table derived from that row,
    # and this pin - and every register line that prints it must print the repaired `:358` within the same paragraph,
    # so a row can never cite the wrong window again without also publishing the right one beside it.
    stale = [r for r in rows if r[3].endswith("lf-needle-audit.py:345")]
    assert {r[0] for r in stale} == {"docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md"}, \
        "a document beside the register publishes the superseded fence cite: %s" % [[r[0], r[1]] for r in stale]
    carriers = subprocess.run(["git", "grep", "-l", "-F", "lf-needle-audit.py:345"], capture_output=True,
                              text=True, encoding="utf-8", errors="replace", cwd=str(REPO), timeout=600)
    assert sorted(carriers.stdout.split()) == [
        "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
        "docs/qa/tools/v26-help-parity-audit/markdown-path-claims.tsv",
        "tests/test_key_matrix_check.py",
    ], carriers.stdout
    for r in stale:
        assert [x for x in rows if x[0] == r[0] and abs(int(x[1]) - int(r[1])) <= 8
                and x[3].endswith("lf-needle-audit.py:358")], \
            "register line %s names the drifted fence cite without the repaired one beside it" % r[1]
    needle = cell[("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md", "lf-needle-audit.py:358")]
    assert needle[4] == "basename-unique", needle
    assert "endswith" in needle[8], "the fence's .py filter is no longer the line D-742 names, so that row needs re-measuring"
    idem = cell[("docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md", "docs/qa/tools/v26-help-parity-audit/README.md:208-213")]
    assert "idempotent" in idem[8], idem


QUOTEDAUTH_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "quoted-claims.tsv"
QUOTEDLIVE_REL = pathlib.Path("docs") / "qa" / "tools" / "v26-help-parity-audit" / "quoted-claims-live.tsv"
CLAIM_REFUSALS = ("DOC_NOT_TRACKED", "CITE_NOT_IN_DOC", "LITERAL_MOVED", "LITERAL_ABSENT")


def _quoted_claims() -> list[list[str]]:
    """COV-06's derived claims table, as rows of its eight columns. Read back, never recomputed here."""

    return [l.split("\t") for l in io.open(REPO / QUOTEDLIVE_REL, encoding="utf-8").read().splitlines()[1:]]


def _claim_holds(row: list[str]) -> bool:
    """Re-read the cited window from the resolved file and look for the literal, independently of the table.

    The derived ``window`` column is capped at 90 characters, so a leg that judged containment there would fail on a
    correct row whose sentence starts late - which is exactly what JOBSERV-ROUTE is. This reads the file instead.
    """

    span = re.search(r":(\d+)(?:-(\d+))?$", row[2])
    if not span or not row[5]:
        return False
    a, b = int(span.group(1)), int(span.group(2) or span.group(1))
    lines = io.open(REPO / row[5], encoding="utf-8", errors="replace").read().replace("\r\n", "\n").split("\n")
    window = " ".join(" ".join(lines[a - 1:b]).split())
    return " ".join(row[3].split()) in window



def test_the_quoted_claims_register_holds_the_sentences_the_documents_quote() -> None:
    """COV-06: the cite that opens and aims elsewhere, which no positional scan can see.

    ``--claims --check`` re-reads ``quoted-claims.tsv`` - the rows line 5 wrote down, each naming a document, the
    coordinate that document prints, and the sentence it quotes from it - and for every row resolves the path, checks
    the coordinate is really in that document, and looks for the sentence inside the cited window. A row can therefore
    fail four ways: ``DOC_NOT_TRACKED``, ``CITE_NOT_IN_DOC``, ``LITERAL_MOVED`` (the sentence exists in the file but not
    at those lines) and ``LITERAL_ABSENT``. Today 24 rows across 10 documents all read ``held``, and the leg refuses a
    table that has drifted from that derivation.

    The register exists because the automatic version of this test measured unusable. Sweeping every cite in every
    ledger for its own surrounding text produced 57 dead coordinates in four tables, but the pilot also flagged rows
    that are correct: a register cell that quotes a whole procedure spanning six lines, a closure that names a page
    range rather than a literal, a corpus step whose sentence is paraphrased in the cell that cites it. An always-on
    gate that cries wolf gets switched off, so containment is asserted only where a human wrote down the exact
    sentence - which is also what makes each row readable as a claim rather than as a line number.

    Anti-vacuity, in the same spirit as the two tables above: the number of rows, the number of documents, the fact
    that the two summarize corpora and the code surfaces are all represented, and that every row carries a reason.
    Then the repairs this unit made are read back rather than restated - the ``assignmentDocument`` window that three
    documents published six lines high, the route coordinate that landed on a blank, the summarize docstring that
    quoted page 6 text under a page 5 label - and each superseded form is pinned absent, including with a repository
    grep, because a drifted cite stays openable and so stays green in the two positional tables forever.
    """

    _require_node()
    result = subprocess.run(["node", str(PATHCLAIMS_REL), "--claims", "--check"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), timeout=1800)
    out = result.stdout + result.stderr
    assert result.returncode == 0, out[-1400:]
    assert "PATHCHECK GREEN claims table" in out, out[-700:]
    assert "PATHCLAIM" not in out, out[-700:]
    # COV-06g: the run has to say which tree it measured, because a lagging checkout reports what a stale table reports.
    assert re.search(r"PATHCHECK MEASURED head=[0-9a-f]{10} scopes=claims", out), out[-700:]

    rows = _quoted_claims()
    authored = [l.split("\t") for l in io.open(REPO / QUOTEDAUTH_REL, encoding="utf-8").read().splitlines()[1:]]
    assert len(rows) >= 20, "the claims scope resolved %d rows; it printed GREEN, so the register or the loader moved" % len(rows)
    assert len(rows) == len(authored), (len(rows), len(authored))
    assert {r[0] for r in rows} == {a[0] for a in authored}, "derived ids and authored ids disagree"
    assert all(len(a) == 5 for a in authored), [a[:2] for a in authored if len(a) != 5]
    assert all(len(a[4]) > 40 for a in authored), [a[0] for a in authored if len(a[4]) <= 40]
    assert all(r[4] == "held" for r in rows), [(r[0], r[4]) for r in rows if r[4] != "held"]
    assert not [r for r in rows if r[4] in CLAIM_REFUSALS], [r[:6] for r in rows if r[4] in CLAIM_REFUSALS][:3]
    by_doc = {}
    for r in rows:
        assert (REPO / r[5]).exists(), r[:6]
        by_doc[r[1]] = by_doc.get(r[1], 0) + 1
    assert len(by_doc) >= 8, sorted(by_doc.items(), key=lambda kv: -kv[1])
    assert len([d for d in by_doc if d.endswith(".md")]) >= 4, sorted(by_doc)
    assert len([d for d in by_doc if d.endswith(".tsv")]) >= 2, sorted(by_doc)
    assert len([d for d in by_doc if d.endswith(".py")]) >= 1, sorted(by_doc)
    # A single-line literal has to name its line; a multi-line one may not, and that is the row, not a bug.
    for r in rows:
        assert r[6] == "" or r[6].isdigit(), r[:7]
        if r[6]:
            span = re.search(r":(\d+)(?:-(\d+))?$", r[2])
            assert span, r[2]
            assert int(span.group(1)) <= int(r[6]) <= int(span.group(2) or span.group(1)), r[:7]
        assert _claim_holds(r), "the table says held, the file says otherwise: %s" % r[:4]

    by_id = {r[0]: r for r in rows}
    needle = by_id["HS037-PY-FILTER"]
    assert needle[5] == "docs/qa/tools/v26-help-parity-audit/lf-needle-audit.py", needle
    assert needle[6] == "358" and "endswith" in needle[7], needle
    assert by_id["HS037-PY-FILTER-README"][6] == "358", by_id["HS037-PY-FILTER-README"]
    assert "idempotent" in by_id["IDEMPOTENT-CLAIM"][7], by_id["IDEMPOTENT-CLAIM"][7][:90]
    js = by_id["JOBSERV-ROUTE"]
    assert js[5] == "src/construction_pm/http/job_services_routes.py" and js[6] == "554", js
    assert js[7].startswith("def _parse_scope") and _claim_holds(js), js[7][:90]
    # The window CB-66's K037 cell quotes. It published :307-318, which is a blank plus conditionDocument, and the
    # positional tables accepted that for three units because both ranges open.
    for tag in ("ASSIGNMENT-PAIR-LEDGER", "ASSIGNMENT-PAIR-CLOSURE"):
        row = by_id[tag]
        assert row[5] == "apps/web/src/global-change-contract.ts", row
        assert row[6] == "324" and row[7].startswith("export function assignmentDocument"), row[7][:90]
        assert _claim_holds(row), row[:4]
    # The superseded coordinate survives only where a reader is being told about it, not where one is being
    # instructed: two append-only records (the fix-log entry that first mis-read the window, and the CI evidence
    # summary as landed), the register row that names it superseded, the tools README's worked example of a range
    # that opens on a blank, the guard that plants it, the table derived from those two documents, and this test.
    hits = subprocess.run(["git", "grep", "-l", "-F", "global-change-contract.ts:307-318"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", cwd=str(REPO), timeout=600)
    assert sorted(l.strip() for l in hits.stdout.splitlines() if l.strip()) == [
        "docs/audit/fix-log-commandbar.md",
        "docs/qa/CUBI_V26_HELP_DECISION_REGISTER.md",
        "docs/qa/tools/v26-help-parity-audit/README.md",
        "docs/qa/tools/v26-help-parity-audit/markdown-path-claims.tsv",
        "docs/qa/tools/v26-help-parity-audit/register-path-claims.mjs",
        "docs/workspace/evidence/edit-replace-v26-ci-51322411837/summary.md",
        "tests/test_key_matrix_check.py",
    ], hits.stdout
    # The summarize docstring's five superseded windows, and the blank route cite, stay out of the tree.
    src = io.open(REPO / "tests" / "test_summarize_spread_removal_v26.py", encoding="utf-8").read()
    for gone in (":2115-2135", ":2158-2168", "pages.txt:23899-23906", "pages.txt:25434-25441",
                 "pages.txt:34224-34239", "job_services_routes.py:175"):
        assert gone not in src, "the superseded summarize cite %s is back in the docstring" % gone
    for r in rows:
        assert not r[2].endswith("job_services_routes.py:175"), "the blank-line route cite is claimed again: %s" % r[0]
        assert "global-change-contract.ts:307" not in r[2], "the mis-aimed assignmentDocument cite is back: %s" % r[0]


def test_the_claims_guard_refuses_a_quotation_the_coordinate_no_longer_holds(tmp_path) -> None:
    """The claims scope bites on each of its refusals, and leaves a correct quotation alone.

    Rows are planted in a register written outside the checkout, so the committed table can neither mask them nor be
    accused by them. ``PLANT-held`` is a sentence this repository really quotes at the real lines; if it were accused
    the scope would be over-accusing, which is exactly how the automatic sweep measured in COV-06 behaved and why it
    was dropped. ``PLANT-moved`` re-uses the route window this unit repaired: the sentence is in the file, four lines
    up, so only containment notices that K037's authority drifted. ``PLANT-dead-path`` is a cite a published ledger
    still prints - one of the two ``config.ts`` coordinates booked for COV-07 - so the plant rests on a real dead
    surface rather than on an invented one.
    """

    _require_node()
    header = "id\tdoc\tprinted\tliteral\tbasis"
    rows = [header,
            "\t".join(["PLANT-dead-doc", "docs/qa/tools/v26-help-parity-audit/quoted-claims-ghost.tsv",
                       "apps/web/src/main.ts:1", "function main", "control"]),
            "\t".join(["PLANT-dead-path", "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
                       "config.ts:455", "function main", "control"]),
            "\t".join(["PLANT-not-printed", "docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md",
                       "apps/web/src/main.ts:9999999", "function main", "control"]),
            "\t".join(["PLANT-moved", "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
                       "src/construction_pm/http/job_services_routes.py:553-554", "def owns(self, path: str)",
                       "control"]),
            "\t".join(["PLANT-absent", "docs/qa/tools/v26-help-parity-audit/help-topic-verdicts.tsv",
                       "src/construction_pm/http/job_services_routes.py:553-554",
                       "no checkout carries this sentence anywhere", "control"]),
            "\t".join(["PLANT-held", "docs/qa/CUBI_V26_LINE5_CLOSURE_2026-12-20.md",
                       "apps/web/src/global-change-contract.ts:317-328",
                       'value: assignment.replacement ?? { find: "", replace: "" }', "control"])]
    claims = tmp_path / "quoted-claims.tsv"
    claims.write_text("\n".join(rows) + "\n", encoding="utf-8")
    env = dict(os.environ, KEY_PATH_CLAIMS=str(claims), KEY_PATH_CLAIMS_OUT=str(tmp_path / "out.tsv"))
    result = subprocess.run(["node", str(PATHCLAIMS_REL), "--claims", "--check"], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", cwd=str(REPO), env=env, timeout=1800)
    out = result.stdout + result.stderr
    assert result.returncode == 1, out[-1400:]
    for tag, want in (("PLANT-dead-doc", "DOC_NOT_TRACKED"), ("PLANT-dead-path", "PATH_NOT_TRACKED"),
                      ("PLANT-not-printed", "CITE_NOT_IN_DOC"), ("PLANT-moved", "LITERAL_MOVED"),
                      ("PLANT-absent", "LITERAL_ABSENT")):
        hit = [l for l in out.splitlines() if l.startswith("PATHCLAIM " + want) and tag in l]
        assert hit, "plant %s escaped the %s refusal:\n%s" % (tag, want, out[-900:])

    assert not [l for l in out.splitlines() if "PLANT-held" in l], \
        "the claims scope accused a quotation that holds: " + "\n".join(
            l for l in out.splitlines() if "PLANT-held" in l)[:400]

