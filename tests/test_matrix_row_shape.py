"""Every row of the v26 traceability matrix must carry its table's own cell count.

The matrix is machine-read: `ledger-verify-matrix.py` in the line-3 ledger-reconcile evidence bundle
splits its rows on unescaped separators. That instrument reads 305 rows across the two tables it names,
and each scan stops at the first non-row line, so the other six tables are never looked at. On the base
head `a2ed959c8` it prints `VERDICT=GREEN` while the 2026-12-20 ADM-004d row in section 2.1 - line 185
there, 186 once this unit's own row is prepended - carries four unescaped pipes where a closed row of
that table carries five, i.e. its Evidence cell was never terminated. Measured, so the claim stays
proportionate: that instrument's own split (`strip("|")`, then split on unescaped pipes) still returns
four cells for the row with the 3,256 character Evidence text intact, so nothing in the repo lost a
column today. What is true is that a reader written to the closed-row convention - dropping the outer
empty fields of `line.split("|")` - would drop it, that no committed test read this matrix before this
file, and that a whole-file census is the only thing that sees the shape.

The expected count is derived from the file rather than hardcoded: the nearest preceding separator row
fixes the cell count for every row until a blank line ends the table. That gives the requirement table
six cells, a section 2.1 evidence row four cells, and the generated witness-reach table seven cells,
across all eight tables, with no exception list and no row-count constant in this instrument.

That derivation is also why cell counting alone cannot see a misplaced row. Landed #2678 appended its
THR-001a row between the `| Date | ID | New status | Evidence |` header and the `|---|---|---|---|`
delimiter. A GitHub-Flavoured-Markdown reader stops the header block at the first line that is not the
delimiter, so it renders the header, the THR-001a row as ordinary paragraph text, and a bodyless table.
This instrument reads the same lines as `expected is None` - no separator has been seen yet - and skips
them, which is why the shape gate stayed green on that tree. The placement tests below close that hole:
the second line of every row block must be its delimiter.

Three of the four original tests are controls on the instrument itself, because a gate that cannot fail is
worse than no gate: a planted unclosed row must be reported, an escaped pipe inside a cell must not be, and
the repair path must close an unclosed row while leaving a genuinely too-wide row alone.
"""

import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[1]
MATRIX = REPO / "docs" / "workspace" / "architecture" / "v26-window-traceability-and-acceptance-matrix.md"
SEPARATOR = re.compile(r"^\|(\s*:?-{3,}:?\s*\|)+$")


def eff_pipes(line: str) -> int:
    """Separators a reader would split on; an escaped ``\\|`` inside a cell is not one."""
    return line.replace("\\|", "").count("|")


def census(lines):
    """Return (tables, violations); a violation is (line_number, expected, actual, text)."""
    expected = None
    tables = 0
    violations: list[tuple[int, int, int, str]] = []
    for number, line in enumerate(lines, start=1):
        stripped = line.strip()
        if SEPARATOR.match(stripped):
            tables += 1
            expected = stripped.count("|") - 1
            continue
        if not stripped.startswith("|"):
            if not stripped:
                expected = None
            continue
        if expected is None:
            continue
        cells = eff_pipes(line) - 1
        if cells != expected:
            violations.append((number, expected, cells, line))
    return tables, violations


def table_starts(lines) -> list[int]:
    """1-based line numbers of the first line of every contiguous block of row lines."""
    starts: list[int] = []
    previous = False
    for number, line in enumerate(lines, start=1):
        is_row = line.strip().startswith("|")
        if is_row and not previous:
            starts.append(number)
        previous = is_row
    return starts


def misplaced_delimiters(lines) -> list[tuple[int, str, str]]:
    """Row blocks whose second line is not a delimiter: (block line, that line, the one after)."""
    bad: list[tuple[int, str, str]] = []
    for number in table_starts(lines):
        following = lines[number] if number < len(lines) else ""
        if not SEPARATOR.match(following.strip()):
            bad.append((number, lines[number - 1], following))
    return bad


def _matrix_lines() -> list[str]:
    assert MATRIX.is_file(), (
        "the matrix under test was not found at %s - this checkout at %s does not carry it, so a"
        " green run here would prove nothing about the published matrix" % (MATRIX, REPO)
    )
    raw = MATRIX.read_bytes().decode("utf-8")
    return raw.split("\r\n" if "\r\n" in raw else "\n")


def test_matrix_row_shape_census() -> None:
    lines = _matrix_lines()
    tables, violations = census(lines)
    assert tables >= 8, "the instrument found %d tables; the matrix has more, so the scan is broken" % tables
    detail = "; ".join(
        "line %d carries %d cells, its table wants %d: %s" % (n, got, want, text[:70])
        for n, want, got, text in violations[:6]
    )
    assert not violations, "%d row(s) disagree with their table separator - %s" % (len(violations), detail)


def test_instrument_reports_a_planted_short_row() -> None:
    """Negative control: the gate must be able to fail on the defect it exists to catch."""
    planted = [
        "| Date | ID | New status | Evidence |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-001 | WIRED_WRITE | closed cell |",
        "| 2026-12-21 | X-002 | WIRED_WRITE | never closed",
    ]
    tables, violations = census(planted)
    assert tables == 1 and len(violations) == 1, (tables, violations)
    number, expected, actual, _ = violations[0]
    assert (number, expected, actual) == (4, 4, 3), violations


def test_escaped_pipe_inside_a_cell_is_not_a_boundary() -> None:
    """Precision control: a row that quotes a pipe must not be counted as too wide."""
    planted = [
        "| Date | ID | New status | Evidence |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-003 | WIRED_WRITE | the gate splits on unescaped \\| only |",
    ]
    tables, violations = census(planted)
    assert tables == 1 and violations == [], violations


def test_repair_only_closes_an_unclosed_last_cell() -> None:
    """The repair path is bounded: it appends one pipe and rewrites nothing else."""
    lines = [
        "| Date | ID | New status | Evidence |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-004 | WIRED_WRITE | never closed",
        "| 2026-12-21 | X-005 | WIRED_WRITE | genuinely too wide | extra |",
    ]
    tables, violations = census(lines)
    assert tables == 1 and len(violations) == 2, violations
    fixed = 0
    for number, expected, actual, text in violations:
        if actual == expected - 1 and not text.rstrip().endswith("|"):
            lines[number - 1] = text.rstrip() + " |"
            fixed += 1
    assert fixed == 1, fixed
    _, remaining = census(lines)
    assert len(remaining) == 1 and remaining[0][0] == 4, remaining


def test_every_row_block_starts_with_its_delimiter() -> None:
    """A table's body may not begin above the delimiter row.

    GFM ends the header block at the first line after the header that is not the delimiter, so a row
    written between the two is not a row at all - the reader shows it as prose and the table has no
    body. The matrix is append-only and newest-first, and its append point is directly below the
    delimiter, so this is the shape every one of its tables has always had apart from the #2678 row.
    """
    bad = misplaced_delimiters(_matrix_lines())
    detail = "; ".join(
        "line %d starts a block with %s and its second line is %s"
        % (n, head[:60], nxt[:60] if nxt.strip() else "<end of file>")
        for n, head, nxt in bad[:6]
    )
    assert not bad, "%d row block(s) have no delimiter on their second line - %s" % (len(bad), detail)


def test_instrument_reports_a_row_written_above_the_delimiter() -> None:
    """Negative control: the exact #2678 shape must be caught, and the shape gate alone does not catch it."""
    planted = [
        "| Date | ID | New status | Evidence |",
        "| 2026-12-21 | THR-001a | WIRED_WRITE | the row landed above the delimiter |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-006 | WIRED_WRITE | a body row |",
    ]
    tables, shape_violations = census(planted)
    assert shape_violations == [], "the shape gate is not what this test is about"
    bad = misplaced_delimiters(planted)
    assert len(bad) == 1, bad
    number, head, following = bad[0]
    assert (number, head.startswith("| Date"), "THR-001a" in following) == (1, True, True), bad


def test_a_well_formed_block_and_a_blank_line_are_not_reported() -> None:
    """Precision control: the rule is about the block start, not about pipes appearing near a delimiter."""
    planted = [
        "| Date | ID | New status | Evidence |",
        "|---|---|---|---|",
        "| 2026-12-21 | X-007 | WIRED_WRITE | body row |",
        "",
        "some prose between tables",
        "",
        "| Harness | Scenarios |",
        "|---|---|",
        "| thresholds-v26 | 17 |",
    ]
    assert misplaced_delimiters(planted) == [], misplaced_delimiters(planted)
    assert table_starts(planted) == [1, 7], table_starts(planted)
