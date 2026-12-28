r"""``build-key-matrix.mjs --check`` must compare, not regenerate - and must be able to fail.

Why this file exists: until CB-65a the keyboard-parity generator had no ``--check`` at all. Measured on
pristine ``origin/main 073fad7ce``, ``node docs/qa/tools/v26-help-parity-audit/build-key-matrix.mjs
--check`` was accepted as an unknown argument, fell through to the plain generate path, rewrote both
committed matrices (TSV 185017 -> 149142 bytes, MD 62731 -> 62883/62731 -> 54470) and still exited 0. So
the one instrument that could have reported keyboard-matrix drift reported success *while causing it*,
and it dirtied the checkout it was meant to audit. ``tests/test_toolbar_parity_check.py`` booked exactly
this class for the sibling tool; the trap was still open here.

Twelve things are pinned:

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

The in-place check is GREEN on this head: CB-65b reconciled the drift it used to report, so the register
regenerates from the committed stage-41 evidence plus the tracked carry file. The leg still pins the
*invariant* - no writes - and accepts either verdict, so a later unit that moves the register cannot turn
this file into a stale assertion. Every pass writes into a temporary directory and restores the checkout's
bytes in a ``finally``.
"""

import hashlib
import io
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
    """--verify asks git whether each named commit exists, touched the register, and carries its own date."""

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


def test_the_provenance_tool_refuses_a_carry_named_to_a_commit_this_head_cannot_reach() -> None:
    """KB-04b's two new refusals are planted against, in this checkout, on the real carry file.

    Why the class needed a gate at all: #2878 squash-landed KB-04 as ``a405608dd``, which rewrote the branch commit
    ``31c3a145e`` that 36 carried cells had been emitted against. Those cells were published on main naming a commit
    no reader could open, and every CI leg stayed green doing it - the repro leg ran no ``--verify`` at all, and the
    leg that does skip on a shallow clone. The tool now refuses that shape by name, and ``KEY_PROV_CONTROL=1``
    builds the shape twice (an unreachable object, an absent one) plus a reachable control that must stay silent, so
    a later edit that deletes the audit cannot turn this file into a passing test.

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
    assert "CONTROL reachable_commit_not_accused caught=true" in out, out[-1200:]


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
    assert statuses == {"VERIFIED": 91, "BLOCKED": 21, "DOCUMENTED DIVERGENCE": 24}, statuses
